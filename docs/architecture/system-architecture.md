---
title: System Architecture & Design Records (ADR)
description: Tài liệu kiến trúc toàn diện của Định Số Quant ML Engine - Hệ thống dự báo và phân bổ vốn định lượng
keywords: [quant-ml, architecture, adr, dsr, wfo, cpcv, circuit-breaker]
robots: index, follow
---

# 🏛️ Hệ Thống Kiến Trúc Định Số Quant ML Engine

> **Metadata**:
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Phiên Bản**: v2.18.0 (Sprint 59 v5.3)
> - **Ngôn Ngữ**: Python 3.11+ / 3.13
> - **Tác Giả**: ABI Council & Quant Engineering Team

---

## 🧭 1. Tổng Quan Kiến Trúc (Architecture Overview)

Định Số Engine là hệ thống định lượng kết hợp giữa **Machine Learning Hiện Đại (Single-Stage Competition: `binary:logistic depth=2..4` vs `DailyRanker`, `VectorGeneEncoder` 5-D PCA, TPE Bayesian Optimization)** và **Lý Thuyết Xác Suất Phân Bổ Vốn (Kelly Criterion, Selection-Bias Gate `roi_lcb` / DSR / `p_perm`, `UnifiedDriftMonitor`, `Graduated Throttle`, `B1/B2/B3` Safeguards)**.

```mermaid
graph TD
    subgraph Data Layer
        A[SQLite dinhso.db] --> D[PartitionGuardedLoader + MonthlyVaultRotator 60d]
        B[Parquet v2.7_domain_clean + cs_z_*] --> D
        C[partition_manifest.json + design_cutoff_date] --> D
    end

    subgraph Feature & Representation
        D --> F[Train-only Feature Hygiene + Causal Pruning]
        F --> E[VectorGeneEncoder: StandardScaler + Clip -10..10 + 5D PCA]
        E --> G[Fit-on-Train Pipeline + df_inner_es]
    end

    subgraph Training & Validation Gate
        G --> H[Purged & Embargoed WFO + Time-Decay]
        H --> I[Single-Stage 100-Number Competition + Cemetery v2]
        I --> J[Selection-Bias Gate: roi_lcb > 0, DSR >= 0.80, p_perm < 0.05]
        J -->|Pass Vault 60d & Recency| K[Champion Registry models_champion/]
        J -->|Fail Gate| L[Versioned Cemetery v2: s59_v27_offline_single_stage]
        I --> J2[A_Allocator V2 Trainer]
        J2 -->|Pass Two-Tier Soft-Gate| K
        J2 -->|Fail Soft-Gate| L2[Staging Quarantine: staging/gate_fail/]
    end

    subgraph Live Execution & Capital Risk
        K --> M[ModelInference Engine + Legacy Grandfathering]
        M --> N[OFFLINE SSoT 23k/80k + PF_MB_pa3 Primary / PF_MB_x2 / PF_MB_x7]
        N --> N2[B1_RegimeRadar + B2_Calibrator + Throttle-at-1HD]
        N2 --> O[UnifiedDriftMonitor: CUSUM/SPRT/z_live/PSI]
        O --> P[Graduated Throttle 1.0x/0.5x/0x + B3_CircuitBreaker]
        P --> R[API :8888 / UI / Telegram Bot Dispatcher]
    end
```

---

## 🛡️ 2. Các Thành Phần Cốt Lõi (Core Components)

### 2.1. Partition Guarded Loader & Rotating 60-Day Vault
* **Mục tiêu**: Ngăn chặn rò rỉ dữ liệu tương lai (Lookahead Leakage) và bảo vệ tập dữ liệu Holdout **60 ngày** (`CPCV_VAULT_DAYS=60`).
* **Cơ chế**:
  - `MonthlyVaultRotator` xoay cửa sổ Holdout 60 ngày gần nhất theo lịch tháng, kết hợp `design_cutoff_date` cố định để phân tách lịch sử thiết kế mô hình với vùng kiểm định mới.
  - Toàn bộ luồng dữ liệu đồng bộ ngày cách ly từ nguồn chuẩn [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json) qua `get_vault_cutoff_date()`. Mọi truy vấn trong tập Train chứa ngày $\ge \text{Vault Cutoff}$ sẽ ném `PartitionLeakageError` lập tức.

### 2.2. Single-Stage Competition, Time-Decay & Selection-Bias Gate
* **Cạnh tranh Single-Stage 100 số**: Loại bỏ pipeline 2 tầng cứng nhắc; mọi thử nghiệm cạnh tranh trực tiếp trên 100 ứng viên mỗi ngày giữa `binary:logistic` (`depth=2..4`) và `DailyRanker`.
* **Leak-Free Inner CV & Abstention**: Tách riêng `df_inner_es` (15% cuối của `df_inner_tr`) cho `eval_set` early stopping (không dùng tập kiểm định ngoài); áp dụng ngưỡng tự chủ `min_daily_z_margin` (Selective Abstention) để chủ động đứng ngoài (`NO_TRADE`) những ngày độ phân tách tín hiệu thấp.
* **Time-Decay Sample Weights**: Áp dụng trọng số suy giảm theo thời gian (`sample_decay_half_life_days`) giúp mô hình ưu tiên phân phối gần hiện tại thay vì trung bình phẳng 10 năm.
* **Selection-Bias Promotion Gate**: Để một Gene/Mô hình được thăng hạng làm Champion, ứng viên bắt buộc vượt qua cổng kiểm định đa tầng:
  1. **Tier 1 (WFO / CPCV + Selection-Bias + Survival Gate)**:
     $$\text{roi\_lcb} > 0 \quad \text{AND} \quad \text{DSR} \ge 0.80 \quad \text{AND} \quad p_{\text{perm}} < 0.05$$
     *(Có hiệu chỉnh số lượng ứng viên thử nghiệm, kiểm định hoán vị `p_perm`, và Gate 13 `require_promotion_evidence` cho luồng `v2.7` `m1_`/`m2_`/`m3_`)*.
  2. **Tier 2 (Vault Holdout 60D & Recency Check)**: Kiểm định Out-of-Sample trên Vault 60 ngày (`CPCV_VAULT_DAYS=60`) và xác minh `ROI_offline (2023–26) > 0` khi bật Time-Decay.
* **Versioned Cemetery v2**: Các ứng viên thất bại được ghi log có phân phiên bản không gian tìm kiếm (`s59_v27_offline_single_stage`) để `CemeteryAwareSampler` né vùng tham số chết mà không nhiễm chéo với các thế hệ kiến trúc cũ.
* **Công thức Deflated Sharpe Ratio (DSR)**:
  $$\text{DSR} = \Phi\left(\frac{\text{SR}_{\text{obs}} - \text{E}[\max(\text{SR})]}{\sigma_{\text{SR}}}\right)$$
  Triệt tiêu hiện tượng May Mắn Do Tìm Kiếm (Probability of Backtest Overfitting - PBO).

### 2.3. Feature Schema `v2.7_domain_clean` & Scaled 5-D PCA (`VectorGeneEncoder`)
* **Feature Schema**: Chuẩn hóa lên `v2.7_domain_clean` sau khi sửa lỗi domain M1/M2/M3; bổ sung đặc trưng chuẩn hóa nội ngày `cs_z_*` đồng bộ tuyệt đối giữa Train và Live Inference; loại bỏ cột `year` gây rò rỉ thời gian.
* **Train-only Feature Hygiene & Causal Pruning**: Thực hiện lọc phương sai (`std < 1e-12`), loại `date-constant` khỏi nhánh Ranking (giữ lại ở nhánh Binary khi qua kiểm định nhân quả), và áp dụng **Causal Pruning** (Univariate/Gain Top-K Pruning) hoàn toàn trên tập Train để chống loãng SNR.
* **Scaled 5-D PCA (`VectorGeneEncoder`)**: Chuẩn hóa `StandardScaler` và cắt biên `[-10, 10]` trước khi nén 5 chiều PCA (`fit_transform` chỉ trên Fold Train $\rightarrow$ serialize thành `*_pca_encoder.pkl` $\rightarrow$ `transform` nguyên bản khi Live Inference).

### 2.4. Live Execution, `OFFLINE` Payout SSoT & Defense Safeguards
* **Payout SSoT (`OFFLINE`)**: Toàn bộ định giá, backtest và đối soát thực chiến khóa theo bảng giá `OFFLINE` (`23k/80k`) thông qua hàm nguồn chân lý duy nhất `resolve_payout_mode()`.
* **Danh mục Thực thi (`PF_MB_pa3` Primary Vehicle)**: Thực thi tập trung trên nhóm `PF_MB_pa3` (`Primary Vehicle`), `PF_MB_x2` và `PF_MB_x7` (`m3_match2` tham gia giao thoa trong `pa_current()`, tôn trọng trạng thái `NO_TRADE` từ L1 và áp quy tắc **Throttle-at-1HD**).
* **UnifiedDriftMonitor & Graduated Throttle**: Giám sát đa chỉ báo (`CUSUM`, `SPRT`, `z_live`, `PSI`) đồng bộ cùng `B1_RegimeRadar` để điều tiết đòn bẩy theo 3 nấc **Graduated Throttle**:
  - `GREEN`: Hệ số `1.0x` (vận hành chuẩn).
  - `YELLOW`: Hệ số `0.5x` (giảm một nửa quy mô khi có cảnh báo lệch phân phối sớm).
  - `RED`: Hệ số `0x` (`NO_TRADE`, chặn phát lệnh và kích hoạt Drift-Triggered Retrain với `cooldown=7d`).
* **B2_Calibrator & B3_CircuitBreaker**:
  - `B2_Calibrator`: Hiệu chỉnh xác suất Isotonic sau khi loại bỏ các ngày `NO_TRADE` khỏi tập fit và nạp `calibration_weight` động từ `*_threshold.json`.
  - `B3_CircuitBreaker`: Đọc đầy đủ trạng thái `'LOSE'` từ `table_model_signals` để tính Drawdown 20 ngày thực tế và siết mức phơi nhiễm vốn (`10%` $\rightarrow 0.50\times$, `20%` $\rightarrow 0.25\times$, `30%` $\rightarrow 0.0\times$ `NO_TRADE`).
* **Legacy Grandfathering**: Tối đa 3 Champion thế hệ trước mang cờ `legacy_grandfathered` được phép vận hành chuyển tiếp dưới sự giám sát trực tiếp của `UnifiedDriftMonitor (CUSUM/SPRT)` cho tới khi chạm Drift `RED` hoặc bị thay thế bởi Challenger `v2.7` đạt chuẩn.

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
* **Quyết định**: Bổ sung hàm `compute_deflated_sharpe_ratio()` theo Bailey & López de Prado (2014) với ngưỡng `survival_gate.min_dsr = 0.80` (`config/evolution_engine.yaml`).
* **Hệ quả**: Loại bỏ các candidate overfit không có Edge thực sự.

### [ADR-010] Parity Đa Kiến Trúc, M2 Astro Cache & Kháng Lỗi MLOps Pipeline (Sprint 60–61)
* **Mục tiêu**: Bảo đảm 100% parity Train ↔ Sandbox 90d ↔ Live cho đa họ model (`XGBoost`/`LightGBM`/`CatBoost` qua `MultiFamilyModelAdapter`), sửa 3 stub `{}` của `M2ElementRouter` bằng `load_daily_astro_records(regional_astro_cache.parquet)` và nối `turnover-ROI` (`pnl_day / stake_day`) vào `check_horizon_alignment()` mà vẫn giữ chế độ Fail-Closed.
* **Điều phối & Cô lập Staging**: `CloudDispatchCoordinator` dùng `threading.RLock()` chống deadlock + `abort_reserved_intent()`, `hub_client._package_dataset()` giữ Payload Guard (`< 500MB`, cấm `.jsonl`/`.db`), và `models_staging/` được cách ly an toàn với `AUDIT_INCONCLUSIVE` trước khi vượt PromotionGate 13 cổng.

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

### [ADR-009] Kiến Trúc Zero-Hardcode ML, Rotating 60d Vault & OFFLINE SSoT (Sprint 59 v5.3)
* **Bối cảnh**: Phiên bản cũ giữ Vault tĩnh 120 ngày, trộn bài toán 2 tầng cứng nhắc, dùng bảng giá giả định lệch với thực tế `OFFLINE` (`23k/80k`), và chưa đồng bộ tín hiệu `UnifiedDriftMonitor` với cơ chế tiết giảm vốn theo cấp độ.
* **Quyết định**:
  1. **Rotating 60d Vault**: Chuẩn hóa `CPCV_VAULT_DAYS=60` với `MonthlyVaultRotator` + `design_cutoff_date`.
  2. **Clean Features & Scaled PCA**: Schema `v2.7_domain_clean`, thêm `cs_z_*`, Train-only Feature Hygiene + Causal Pruning, `StandardScaler` + clip `[-10, 10]` trước 5D PCA (`VectorGeneEncoder`), bỏ cột `year`.
  3. **Single-Stage Competition & Selection-Bias Gate**: Cạnh tranh trực tiếp 100 số giữa `binary:logistic (depth=2..4)` và `DailyRanker` (mở rộng đa họ qua `MultiFamilyModelAdapter`), `df_inner_es`, `min_daily_z_margin`, Time-Decay sample weights, cổng kiểm định `roi_lcb > 0` + `DSR >= 0.80` + `p_perm < 0.05` + Recency `ROI_offline (2023–26) > 0`, cùng `Versioned Cemetery v2` (`s60_v27_sota_selective`).
  4. **OFFLINE SSoT & Graduated Safeguards**: Khóa bảng giá `OFFLINE` (`23k/80k` qua `resolve_payout_mode()`), đặt `PF_MB_pa3` làm `Primary Vehicle` (cùng `PF_MB_x2` / `PF_MB_x7`), đồng bộ `UnifiedDriftMonitor (CUSUM/SPRT/z_live/PSI)` + `Graduated Throttle (1.0x/0.5x/0x)` + `B1_RegimeRadar` + `B2_Calibrator` + `B3_CircuitBreaker` + `Legacy Grandfathering`.
* **Hệ quả**: Triệt tiêu hardcode, chặn rò rỉ dữ liệu ở inner ES và feature hygiene, đồng bộ 100% định giá `OFFLINE` từ backtest đến Live UI/API/Telegram.

