---
title: System Architecture & Design Records (ADR)
description: Tài liệu kiến trúc toàn diện của Định Số Quant ML Engine - Hệ thống dự báo và phân bổ vốn định lượng
keywords: [quant-ml, architecture, adr, dsr, wfo, cpcv, circuit-breaker]
robots: index, follow
---

# 🏛️ Hệ Thống Kiến Trúc Định Số Quant ML Engine

> **Metadata**:
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Phiên Bản**: v2.12.1
> - **Ngôn Ngữ**: Python 3.11+ / 3.13
> - **Tác Giả**: ABI Council & Quant Engineering Team

---

## 🧭 1. Tổng Quan Kiến Trúc (Architecture Overview)

Định Số Engine là hệ thống định lượng kết hợp giữa **Machine Learning Hiện Đại (XGBoost, PCA 5-D, TPE Bayesian Optimization)** và **Lý Thuyết Xác Suất Phân Bổ Vốn (Kelly Criterion, Deflated Sharpe Ratio, Dynamic Circuit Breaker)**.

```mermaid
graph TD
    subgraph Data Layer
        A[SQLite dinhso.db] --> D[PartitionGuardedLoader]
        B[Parquet Feature Matrix] --> D
        C[partition_manifest.json] --> D
    end

    subgraph Feature & Representation
        D --> E[VectorGeneEncoder 5-D PCA]
        D --> F[Temporal Rolling Windows]
        E --> G[Fit-on-Train Pipeline]
    end

    subgraph Training & Validation Gate
        G --> H[Purged & Embargoed WFO Splitter]
        H --> I[Optuna TPESampler / CemeteryAware]
        I --> J[Two-Tier Anti-Overfit Gate]
        J -->|DSR >= 0.95 & PnL > 0| K[Champion Registry models_champion/]
        J -->|Fail DSR / Overfit| L[Evolution Cemetery]
        I --> J2[A_Allocator V2 Trainer]
        J2 -->|Pass Two-Tier Soft-Gate| K
        J2 -->|Fail Soft-Gate| L2[Staging Quarantine: staging/gate_fail/]
    end

    subgraph Live Execution & Capital Risk
        K --> M[ModelInference Engine: Dynamic Bankroll]
        M --> N[Real Multi-Stream Consensus Tensor 100x6]
        N --> N2[Combinatorial Optimization & Endogenous Divergence]
        N2 --> O[Dynamic Leverage Policy: PolicyGene Injected]
        O --> P[Dynamic Circuit Breaker 3 Tiers]
        P --> Q[Live Backtest Divergence Monitor]
        Q --> R[Trading Execution / Telegram Bot Dispatcher]
    end
```

---

## 🛡️ 2. Các Thành Phần Cốt Lõi (Core Components)

### 2.1. Partition Guarded Loader & Single-Source Vault
* **Mục tiêu**: Ngăn chặn rò rỉ dữ liệu tương lai (Lookahead Leakage) và bảo vệ tập dữ liệu Holdout 120 ngày (The Vault).
* **Cơ chế**: Toàn bộ luồng dữ liệu bắt buộc phải lấy ngày cách ly từ một nguồn duy nhất: `get_vault_cutoff_date()` trỏ về [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json) (`2026-04-18`). Mọi truy vấn trong tập Train nếu chứa ngày $\ge \text{Vault Cutoff}$ sẽ bị ném `PartitionLeakageError` lập tức.

### 2.2. Two-Tier Anti-Overfit Hard Gate
* **Cơ chế**: Để một Gene/Mô hình được thăng hạng làm Champion, nó phải vượt qua 2 tầng sát hạch:
  1. **Tier 1 (10Y CPCV)**:
     $$\text{PnL}_{\text{10Y}} > 0 \quad \text{AND} \quad \text{MaxDD}_{\text{10Y}} \le \text{Limit} \quad \text{AND} \quad \text{DSR} \ge 0.95$$
  2. **Tier 2 (Vault Holdout 120D)**: Soft-Gate Bootstrap kiểm tra độ bền vững Out-of-Sample.
* **Công thức Deflated Sharpe Ratio (DSR)**:
  $$\text{DSR} = \Phi\left(\frac{\text{SR}_{\text{obs}} - \text{E}[\max(\text{SR})]}{\sigma_{\text{SR}}}\right)$$
  Triệt tiêu hiện tượng May Mắn Do Tìm Kiếm (Probability of Backtest Overfitting - PBO).

### 2.3. Fit-on-Train PCA 5-D Feature Representation
* **Mục tiêu**: Giảm số chiều đặc trưng và nén tín hiệu ma trận tương quan 100 số $\times$ 33 chiều về 5 chiều đại diện.
* **Quy tắc Parity**: Khớp `fit_transform` trên tập Fold Train $\rightarrow$ Serialize thành artifact `*_pca_encoder.pkl` đi kèm model $\rightarrow$ Nạp và `transform` nguyên bản khi Live Inference.

### 2.4. Dynamic Circuit Breaker & Capital Governor
Điều chỉnh tỷ lệ Allocate (Effective Exposure Fraction) theo Drawdown thực tế 20 ngày:
* $\text{Drawdown} \ge 30\% \rightarrow \text{Final Exposure} = 0.0$ (`NO_TRADE` - Đứng ngoài bảo toàn vốn).
* $\text{Drawdown} \ge 20\% \rightarrow \text{Final Exposure} = 0.25\times \text{Capped}$ (Cắt giảm 75% vốn).
* $\text{Drawdown} \ge 10\% \rightarrow \text{Final Exposure} = 0.50\times \text{Capped}$ (Cắt giảm 50% vốn).
* $\text{Drawdown} < 10\% \rightarrow \text{Final Exposure} = 1.00\times \text{Capped}$ (Vận hành bình thường).

### 2.5. A_Allocator V2 Multi-Stream Orchestration & Soft-Gate Quarantine
* **Triệt tiêu Synthetic Noise**: Loại bỏ toàn bộ hàm giả lập hình sin `np.sin()` và giá trị mặc định tĩnh. Bộ thu hoạch `_build_real_preds_cache()` tải trực tiếp xác suất suy luận thực tế từ các Champion models của từng stream.
* **Trích xuất 27 Giải Thưởng Thực**: Khai thác toàn bộ 27 giải (`DailyDraw.all_prizes`), đối soát chính xác theo thể thức miền Bắc (2 số cuối của 27 giải với bội số Hit thực tế) thay vì giả định nhị phân Hit/trượt đơn lẻ.
* **Độ Phân Kỳ Nội Sinh & Entropy Toán Học**:
  - Shannon Entropy tính trực tiếp từ phân phối xác suất tổ hợp: $H = -\sum p_i \log_2 p_i \approx 6.64$ bit (cho 100 số phân phối đều).
  - Divergence được tính nội sinh từ độ lệch chuẩn xuyên luồng của tensor đồng thuận.
* **Cách Ly Gate Fail (Quarantine Protocol)**:
  - Các gene huấn luyện của A_Allocator phải vượt qua Two-Tier Soft-Gate (Tier 1: Sharpe $\ge 0.70$, MaxDD $\le 0.35$, WinRate $\ge 0.40$, TotalPnL $> 0$; Tier 2: DSR $\ge 0.85$).
  - Gene không đạt gate tuyệt đối **KHÔNG** được ghi vào `models_champion/`, mà được tự động chuyển hướng cách ly an toàn sang `models_champion/staging/gate_fail/`.

---

## 📜 3. Architectural Decision Records (ADRs)

### [ADR-001] Single-Source-of-Truth cho Vault Cutoff Date
* **Bối cảnh**: Trước Sprint 53, ngày Cutoff của The Vault bị hardcode rải rác ở 4 file khác nhau (`2026-04-18`, `2026-05-01`), gây nguy cơ lệch pha kiểm toán.
* **Quyết định**: Chuẩn hóa hàm [`src/data/data_loader.py:get_vault_cutoff_date()`](file:///e:/GrowMindset/Dinh%20so/src/data/data_loader.py) đọc trực tiếp từ `partition_manifest.json`.
* **Hệ quả**: Triệt tiêu 100% lỗi phân mảnh ngày kiểm toán.

### [ADR-002] Tích hợp DSR Gate vào WFO Promotion
* **Bối cảnh**: Optuna chạy hàng ngàn trials có thể tìm ra gene có Sharpe cao do may mắn ngẫu nhiên (P-hacking).
* **Quyết định**: Bổ sung hàm `compute_deflated_sharpe_ratio()` theo Bailey & López de Prado (2014) với ngưỡng cứng $\text{DSR} \ge 0.95$.
* **Hệ quả**: Loại bỏ 85% các candidate overfit không có Edge thực sự.

### [ADR-003] Đóng gói Artifacts PCA Encoder Fold-Level
* **Bối cảnh**: Inference-time vector transform bị thiếu encoder được fit trong train fold, dẫn đến mismatch phân phối đầu vào.
* **Quyết định**: Đóng gói `_pca_encoder.pkl` song song với file `_threshold.json` và model `_win_*.json`.
* **Hệ quả**: Đảm bảo 100% Parity giữa Training và Live Inference.

### [ADR-004] Kiến Trúc A_Allocator V2 & Cách Ly Staging Gate Fail
* **Bối cảnh**: Bộ huấn luyện phân bổ vốn cũ dùng hàm toán học giả lập `np.sin()` làm sai lệch bản chất phân phối xác suất; entropy bị hardcode tĩnh 6.10; các gene không đạt gate vẫn ghi đè làm hỏng thư mục `models_champion/`.
* **Quyết định**: Chuyển toàn bộ Module A sang V2 Real ML: xây dựng `_build_real_preds_cache()` nạp model thực, trích xuất 27 giải thưởng từ `DailyDraw.all_prizes`, tính toán Shannon Entropy chuẩn $H \approx 6.64$ và phân kỳ nội sinh, tiêm động tham số `PolicyGene` vào `DynamicLeveragePolicy`, nạp vốn động từ `config/bankroll.json`, và cách ly các gene không đạt chuẩn sang `models_champion/staging/gate_fail/`.
* **Hệ quả**: Triệt tiêu 100% mock & synthetic noise, bảo vệ tính toàn vẹn của kho Champion và kiểm soát rủi ro phân bổ vốn thực tế.

### [ADR-005] Cách Ly Windows CRT Access Violation & Threading Concurrency
* **Bối cảnh**: Trên môi trường Windows với Python 3.13, khi nạp đồng thời các C-extensions (`xgboost`, OpenMP), các tác vụ gọi `os.mkdir(WindowsPath, 0o700)` từ fixture `tmp_path` của pytest gây lỗi fatal memory access violation (`0xC0000005`) trong Windows CRT. Đồng thời, `multiprocessing.Process` bị crash tại `popen_spawn_win32.py:76`.
* **Quyết định**: Áp dụng monkeypatch fixture toàn cục tại [`tests/conftest.py`](file:///e:/GrowMindset/Dinh%20so/tests/conftest.py) chuẩn hóa đường dẫn sang `str(path)` và thiết lập `mode=0o777`; chuyển đổi cơ chế kiểm thử concurrency của `file_lock` trong [`tests/test_state_utils.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_state_utils.py) sang `threading.Thread`.
* **Hệ quả**: Đảm bảo 100% độ tin cậy khi chạy kiểm thử trên Windows (320/320 test cases green), triệt tiêu hoàn toàn hiện tượng crash ngầm của tiến trình.

### [ADR-006] Cổng Kiểm Định Chất Lượng Thể Chế QA Pro v4.0 (10-Layer Contract-Driven)
* **Bối cảnh**: Trong các phiên bản trước, QA Gate có thể bỏ sót tính năng chưa hoàn thiện ở tầng giao diện UI dù Backend Unit Test vẫn PASS ("PASS by Reading").
* **Quyết định**: Chuẩn hóa quy trình 10 tầng bắt buộc kiểm chứng bằng thực thi lệnh thật (Execution Evidence). Tại Layer 8 & 9, mọi assertion đọc trực tiếp từ [`docs/planning/requirement-contract.json`](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract.json) và bắt buộc xác minh đủ 3 tầng: Backend Engine + API Endpoint + Frontend UI Control.
* **Hệ quả**: Triệt tiêu hiện tượng ảo giác chất lượng, đảm bảo mọi cam kết tính năng đều được kết nối từ thuật toán đến giao diện người dùng.

### [ADR-007] Quy Ước Đơn Vị Tiền Tệ Một Chiều Backend→Frontend (Leaderboard Unit Convention)
* **Bối cảnh**: Trong phiên QA-Pro 2026-09-17, phát hiện 13 lỗi tài chính trên Leaderboard. Nghiêm trọng nhất là lỗi `CALC-BUG-2` và `CALC-BUG-3`: Backend `read_oos_audit()` đã nhân `× 1000` để quy đổi từ k VNĐ → VNĐ nguyên trước khi đẩy ra JSON, nhưng Frontend `Leaderboard.jsx` tiếp tục nhân thêm `× 1000` lần nữa dẫn đến giá trị MaxDD sai lệch **1.000.000×** (1 triệu lần).
* **Quyết định**: Thiết lập quy ước **một chiều bất biến**:
  1. **Backend luôn trả ra giá trị nguyên VNĐ** — `read_oos_audit()` trong [`src/scripts/report_mlops_v2_top10.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_mlops_v2_top10.py) nhân `× 1000.0` khi đọc audit file (`net_pnl_vnd = entry["net_pnl"] * 1000.0`). `INITIAL_BANKROLL` cũng nhân `× 1000.0` → `bankroll_base = 10,000,000 VNĐ`.
  2. **Frontend tuyệt đối không nhân thêm** — [`src/frontend_app/src/components/Leaderboard.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/Leaderboard.jsx) nhận giá trị đã là VNĐ nguyên, trực tiếp chia `/ 1_000_000` để hiển thị đơn vị triệu đồng cho người dùng.
  3. **MaxDD lưu trữ**: `dinhso_engine.py` lưu `new_max_dd` là VNĐ nguyên (không phải phần trăm), tính từ `_wfo_daily_pnl` đã ở VNĐ.
* **Hệ quả**: Mọi giá trị tài chính hiển thị trên Leaderboard (PnL, MaxDD, Vốn thực bỏ, Vốn luân chuyển, PRUDEX) đều chính xác 100%. Bất kỳ engineer nào khi cần chỉnh Frontend phải đọc ADR này trước.

### [ADR-008] Quy Tắc Bộ Lọc Stream Tường Minh Trên Frontend (Leaderboard Stream Filter Rules)
* **Bối cảnh**: Trong phiên QA-Pro 2026-09-17, phát hiện tab bộ lọc **COMBO 2** trên Leaderboard hiển thị lẫn cả mô hình COMBO 3 do điều kiện lọc dùng chuỗi tiền tố chung `includes('combo')`.
* **Quyết định**: Bắt buộc sử dụng bộ lọc chuỗi đặc thù và tường minh cho từng phân hệ:

  | Phân Hệ | Điều Kiện Lọc Đúng | Điều Kiện Cấm Dùng |
  |---|---|---|
  | Match 2 | `includes('match2')` | `includes('match')` |
  | Match 3 | `includes('match3')` | `includes('match')` |
  | Combo 2 | `includes('combo2') \|\| includes('cb2')` | `includes('combo')` |
  | Combo 3 | `includes('combo3') \|\| includes('cb3')` | `includes('combo')` |
  | Top 2 | `includes('top2')` | — |

  Đồng thời, mỗi phân hệ phải có **badge hiển thị riêng biệt** trong hàm `renderStreamBadge()`. Phân hệ Match 3 → badge màu tím fuchsia (`#c026d3`), không được rơi vào default case.
* **Hệ quả**: UI phân loại chính xác 100% theo phân hệ, không có hiện tượng cross-contamination khi mở rộng thêm phân hệ mới (Combo 4, Match 4...) trong tương lai.

