---
description: ML/WFO Deep Analyze — Champion, Gene, Optuna Intelligence Report (DinhSo-specific)
---

# /ml-analyze — ML & WFO Deep Intelligence Analyst (v2.0) 🧬

## Mục Đích
Workflow chuyên biệt để **đọc não** toàn diện hệ thống Machine Learning & Optimization sau mỗi đợt huấn luyện:
- 💻 **Local + Cloud Train Check**: Kiểm tra song song tiến trình Local Scheduler (`autotrain_config.json`, Optuna DBs mtime) và 5 Shards Cloud GPU Hub (`cloud_job_state.json`).
- 📜 **Log Intelligence Engine**: Đọc và bóc tách log lỗi (Local hoặc Cloud GPU Hub) để tìm nguyên nhân thất bại (Outer Gate Rejection, Time Budget Timeout, Swarm Fallback).
- 🛡️ **Production Safety Audit**: Kiểm tra trạng thái `_audit.json` độc lập để phát hiện ngay các Champion có PnL ảo (chênh lệch > 10% hoặc FAIL).
- 📊 **OOS Trade History & Regime Decay**: Đọc mẫu 90 ngày gần nhất từ `_oos_audit.jsonl` để nhận diện sớm suy thoái phân phối (Regime Decay).
- 📈 **Trade Quality Metrics**: Đánh giá Sharpe Ratio (Annualized), Calmar Ratio, Profit Factor, DSR và chuỗi thua tối đa.
- 🧬 **Gene Anatomy & Cross-Stream Comparison**: So sánh phân phối siêu tham số giữa các phân hệ M1, M2, M3 cùng stream.
- 📉 **Optuna DB Convergence**: Đo lường tỷ lệ hội tụ và phân phối Objective trên cơ sở dữ liệu SQLite Optuna.
- 🔬 **Auto-Trigger `/ml-audit`**: Tự động phát hiện Champion mới / Champion chưa kiểm định để kích hoạt bài kiểm toán độc lập Sandbox Backtest.
- 🎯 **Action Tag Recommendation**: Gán nhãn chỉ dẫn thực thi cho từng Model (`PROMOTE`, `RETRAIN`, `QUARANTINE_AUDIT_FAIL`, `EXTEND_BUDGET`).

---

## Cú Pháp Lệnh

```bash
/ml-analyze              → Báo cáo toàn diện 9 bước (Train State, Logs, Champions, Audit, OOS, Gene, Optuna, Actions)
/ml-analyze champions    → Bảng xếp hạng Champions kèm Audit Safety & Trade Quality Metrics
/ml-analyze train-state  → Kiểm tra môi trường huấn luyện song song (Local Scheduler + Cloud GPU Hub)
/ml-analyze logs         → Phân tích Log lỗi, Time Budget Timeout và Outer Gate Rejections
/ml-analyze audit        → Kiểm tra sâu các file _audit.json, cảnh báo chênh lệch PnL
/ml-analyze oos          → Đọc lịch sử 90 ngày OOS Trade History phát hiện Regime Decay
/ml-analyze gene         → Giải phẫu và so sánh Gene chéo qua các phân hệ M1/M2/M3
/ml-analyze optuna       → Đo lường độ hội tụ và phân phối Trials trên Optuna SQLite DBs
/ml-analyze auto-audit   → Tự động kích hoạt /ml-audit cho toàn bộ Champions chưa được kiểm toán
/ml-analyze json         → Xuất toàn bộ dữ liệu phân tích dưới dạng JSON
```

---

## Quy Trình 9 Bước Chuẩn (Agentic Execution Protocol)

### BƯỚC 0: Nạp Context
```bash
# Đọc .brain -> nắm version, sprint hiện tại, key documents
# Đọc cloud_job_state.json và đối soát hub_state.db (Cloud GPU Hub) -> kiểm tra trạng thái 5 Shards Cloud
# Đọc autotrain_config.json -> kiểm tra cấu hình lịch train Local
```

### BƯỚC 1: Kiểm Tra Trạng Thái Huấn Luyện (Local + Cloud)
- **Cloud Train State**: Kiểm tra trạng thái 5 Shards Kaggle (`RUNNING`, `COMPLETED`, `REJECTED`, `FAILED`).
  - Đọc `cloud_job_state.json` và đối soát với SQLite `../Cloud GPU Hub/hub_state.db` (table `hub_jobs` theo `parent_job_id`).
  - Tất cả Shards `COMPLETED` nhưng trạng thái `RUNNING` $\to$ Webhook chưa về, chạy `download_and_promote()`.
  - Có Shard `REJECTED` / `HTTP 408` $\to$ Cảnh báo vi phạm kích thước Payload (> 500MB).
  - Có Shard `RUNNING` quá 12h $\to$ Kaggle đã ngắt, cần dọn dẹp state.
- **Local Train State**: Kiểm tra cấu hình `full_train`, `background_train`, `cpu_limit_pct` và `mtime` file Optuna SQLite DB gần nhất.
  - Optuna DB có `mtime < 15 phút` $\to$ Local Train đang hoạt động tích cực.

### BƯỚC 2: Log Intelligence Engine (Local `trainer_error.log` hoặc Cloud Logs)
Quét 500 dòng log cuối cùng:
- **Nguồn Log**:
  - **Local Train**: Đọc từ `logs/trainer_error.log`.
  - **Cloud Train**: Đọc từ `../Cloud GPU Hub/registry/temp/job_*/dinh-so-xgboost-optuna-wfo-v1.log` (script `report_ml_analyze.py` tự động nhận diện và ưu tiên nguồn log mới nhất).
- **Time Budget Timeout**: Các vòng huấn luyện bị ngắt sớm do chạm trần thời gian cấp phép (`budget_per_model`):
  - **Cloud Train**: Được tính động từ job parameters: `budget_per_model = (TIMEOUT_SECONDS - 900s) × task_ratio` (với `TIMEOUT_SECONDS` là thời lượng cấu hình khi submit job, ví dụ 8h, 9h, 10h, 11h...). Shard gánh nhiều model thì mỗi model nhận ít thời gian hơn.
  - **Local Train**: Do tham số `--budget`, CPU Governor hoặc cấu hình `autotrain_config.json` chi phối.
- **Outer Gate Rejection**: Tất cả ứng viên bị loại vì không vượt qua kiểm định rủi ro (PnL âm, Max Drawdown hoặc Lose Streak vượt ngưỡng).
- **Swarm Fallback**: Không có Gene nào có `net_pnl > 0`, buộc phải fallback về `best_gene`.

### BƯỚC 3: Champion Leaderboard & Production Safety Audit
Quét toàn bộ `models_champion/*_threshold.json` kết hợp `models_champion/*_audit.json`:
- Trích xuất: OOS PnL, WinRate, n_trades, Sharpe Ratio, Calmar Ratio, Profit Factor.
- **Bắt buộc đối soát Audit**:
  - `✅ PASS`: Sai số $\le 1\%$, an toàn đưa vào Live Trade.
  - `⚠️ WARN`: Sai số $1\% - 10\%$, cần theo dõi.
  - `❌ FAIL`: Sai số $> 10\%$ (hoặc PnL ảo như Grand Champion Combo2 $47\text{M} \to 987\text{K}$) $\to$ **CÁCH LY NGAY LẬP TỨC**.
  - `🟡 UNCHECKED`: Chưa có file audit $\to$ Đưa vào hàng đợi Auto-Audit.

### BƯỚC 4: OOS Trade History & Regime Decay Analysis
Đọc mẫu 90 ngày giao dịch gần nhất từ `_oos_audit.jsonl` (cơ chế tail streaming chống tràn RAM):
- So sánh **PnL 90 ngày gần nhất** với PnL toàn bộ vòng đời.
- Nếu PnL toàn vòng đời dương nhưng PnL 90 ngày gần nhất âm $\to$ Gán cờ `⚠️ ACTION_REGIME_DECAY`.

### BƯỚC 5: Gene Anatomy & Cross-Stream Comparison
So sánh phân phối siêu tham số giữa các phân hệ của cùng 1 Stream:
- `thr_pct`: Ngưỡng xác suất thăm dò ($14\% - 99\%$).
- `kelly_fraction`: Tỷ trọng phân bổ vốn ($0.001 - 0.30$).
- `max_depth` & `lr`: Độ sâu cây và tốc độ học XGBoost.
- `max_dd_limit`: Trần sụt giảm tài khoản tối đa.

**Các Archetype Gene Điển Hình:**

| Pattern | Dấu hiệu nhận diện | Ý nghĩa & Đánh giá |
|---|---|---|
| **Sniper** | `thr_pct >= 95` & `kelly < 0.01` | Ít lệnh, căn cơ, ăn chắc mặc bền, rủi ro thấp |
| **Aggressive** | `kelly_fraction > 0.15` | Đặt cược lớn, lãi/lỗ biến động mạnh |
| **Cautious** | `max_dd_limit < 0.30` | Sợ sụt giảm vốn, có thể bỏ lỡ nhiều cơ hội tốt |
| **Penalty Sensitive** | `daily_penalty > 500` | Sợ chuỗi ngày thua, dễ bỏ cuộc sớm |
| **Timeout Victim** | `thr_pct = 97` & `kelly < 0.002` | Hậu quả khi Stream bị ngắt sớm do hết Time Budget (chưa kịp tìm kiếm không gian siêu tham số tối ưu, buộc phải co cụm vào vùng an toàn cực đoan) |

### BƯỚC 6: XAI Feature Importance & Drift Detection
Đọc `_xai_importance.json` trích xuất Top 2 features có trọng số lớn nhất. So sánh giữa các thế hệ Champion để phát hiện sự dịch chuyển trọng tâm đặc trưng (Feature Drift).

### BƯỚC 7: Optuna DB Convergence & Trial Health
Truy vấn SQLite từ `models/optuna_wfo_*.db`:
- Thống kê: `COMPLETE`, `PRUNED`, `FAIL`.
- Tỷ lệ hội tụ: `Max(Last 50 Trials) / Best Overall`.
  - Nếu $\ge 0.95 \to$ Đã hội tụ tối ưu (`✅ Converged`).
  - Nếu $< 0.80 \to$ Vẫn đang trong quá trình khám phá (`⏳ Exploring`).
- Phát hiện lỗi số thực (Float Overflow `> 1e50`) trong các DB cũ.

### BƯỚC 8: Auto-Trigger `/ml-audit` cho Champion Mới & Anomaly Detection
- Khi phát hiện Champion mới hoặc Champion ở trạng thái `UNCHECKED`, AI tự động đề xuất hoặc kích hoạt:
  ```bash
  python -m src.scripts.audit_champion_gene --model [TÊN_MODEL]
  # hoặc
  python -m src.scripts.audit_champion_gene --recent 5
  ```
- **Bảng Nhận Diện Bất Thường (Anomaly Matrix):**

| Mức độ | Anomaly | Dấu hiệu | Hành động xử lý |
|---|---|---|---|
| 🔴 **Critical** | Audit FAIL / PnL Ảo | `audit.status == 'FAIL'` (Lệch > 10%) | Cách ly ngay lập tức khỏi Live Trade |
| 🔴 **Critical** | WinRate 100% nhiều lệnh | `win_rate == 100` & `n_trades > 100` | Kiểm tra rò rỉ dữ liệu (OOS Data Leak) |
| 🟡 **Warning** | Kelly Zero Trap | `kelly == 0` cho toàn bộ models | Kiểm tra Outer Gate cũ cắt Kelly sai |
| 🟡 **Warning** | Regime Decay | `recent_90d_pnl < 0` trong khi OOS dương | Lên kế hoạch Retrain với dữ liệu mới |
| 🟡 **Warning** | Time Budget Timeout | `time_budget_timeouts > 5` | Chuyển sang Cloud Train hoặc tăng budget |
| 🟡 **Warning** | Cloud Treo Lâu | `status == RUNNING` sau 12h+ | Kaggle timeout, cần dọn dẹp state |

### BƯỚC 9: Tổng Hợp Báo Cáo & Action Plan
Xuất báo cáo trực quan với Action Tags rõ ràng cho từng model:
- `🟢 ACTION_PRODUCTION_CERTIFIED`: Model vượt qua 100% các tầng kiểm định, an toàn cấp vốn.
- `🔴 ACTION_QUARANTINE_AUDIT_FAIL`: Model bị phát hiện PnL ảo, cấm phát tín hiệu.
- `🟡 ACTION_NEEDS_AUDIT`: Model mới, cần chạy Sandbox Backtest độc lập.
- `⚠️ ACTION_REGIME_DECAY`: Model đang suy yếu trong 90 ngày gần nhất, cần Retrain với dữ liệu mới.
- `🟡 ACTION_SNIPER_MICRO_STAKE`: Model bị co cụm cược quá nhỏ do Time Budget ngắn.

---

## Bảng Phân Biệt Các Phân Hệ Model Trong DinhSo

| Phân hệ | Mô tả kỹ thuật | Base Rate Kỳ Vọng | P_abs Tham Chiếu |
|---|---|---|---|
| `MB / MT / MN` | 3 Vùng (Miền Bắc, Miền Trung, Miền Nam) | - | - |
| `m1 / m2 / m3` | 3 Module Kiến Trúc (M1: Base, M2: Mở Rộng Feature, M3: Hierarchical) | - | - |
| `match2` | Dự báo 2 số khớp (2 chữ số cuối) | ~24.0% | 0.55 - 0.58 |
| `top2` | Dự báo 2 số điểm cao nhất | ~1.0% - 2.0% | 0.025 |
| `match3` | Dự báo 3 số khớp | ~2.5% | 0.003 |
| `center_match3` | Trung tâm 3 số khớp (tổ hợp đặc thù) | 100% (cách tính riêng) | N/A |
| `combo2` | Dự báo tổ hợp cặp (Xiên 2) | ~24.0% | 0.20 |
| `a_allocator` | Meta-Layer phân bổ danh mục động | N/A | N/A |
| `m8_consensus` | Voting đồng thuận đa mô hình | N/A | N/A |

---

## Quy Tắc Cốt Lõi (Golden Rules)

> **1. BẢO VỆ TÍNH ĐỘC LẬP CỦA DỮ LIỆU ĐÁNH GIÁ**
> Logic đánh giá phải đồng nhất ở cả 3 giai đoạn:
> - **Inner CV**: Hàm mục tiêu Optuna (Optuna Objective)
> - **Outer Gate**: Bộ lọc thăng hạng Champion (Champion Selection)
> - **OOS Holdout**: Kiểm định độc lập cuối cùng (Final Validation)
>
> Bắt buộc sử dụng hàm chuẩn `_evaluate_gene_on_daily_results()` với tỷ lệ Payout Offline/Online chuẩn.

> **2. ZERO DATA LEAKAGE & FIT-ON-TRAIN**
> Mọi phép biến đổi feature, PCA, Label Encoding (`pd.factorize`) bắt buộc chỉ `fit` trên `X_train` và `transform` trên `X_val`/`The Vault`.

---

## Công Cụ Thực Thi Chính

Chạy script phân tích chuẩn hóa v2.0:

```bash
# Báo cáo toàn diện 9 bước:
python -m src.scripts.report_ml_analyze --mode all

# Báo cáo Bảng xếp hạng + Audit Safety:
python -m src.scripts.report_ml_analyze --mode champions --top 10

# Báo cáo Trạng thái Train (Local + Cloud):
python -m src.scripts.report_ml_analyze --mode train-state

# Báo cáo Log Intelligence:
python -m src.scripts.report_ml_analyze --mode logs

# Báo cáo Giải phẫu Gene đa luồng:
python -m src.scripts.report_ml_analyze --mode gene

# Báo cáo Hội tụ Optuna SQLite:
python -m src.scripts.report_ml_analyze --mode optuna

# Tự động kích hoạt /ml-audit cho các model chưa kiểm định:
python -m src.scripts.report_ml_analyze --auto-audit

# Xuất toàn bộ dữ liệu dưới dạng JSON:
python -m src.scripts.report_ml_analyze --json
```

---

## Liên Kết Với Các Workflow Khác

| Tình huống phát hiện | Workflow tiếp theo |
|---|---|
| Champion mới xuất hiện / Chưa kiểm toán | $\to$ **`/ml-audit`** (Sandbox Backtest độc lập) |
| Champion có PnL ảo / Audit FAIL | $\to$ **`/debug`** (Điều tra logic tính PnL) |
| Tất cả models bị Timeout 480s / Outer Gate Reject | $\to$ **`/abi build cloud train`** (Đẩy lên Cloud GPU Hub) |
| Champions đạt chuẩn Certified | $\to$ **`/top10-experts`** hoặc **`/champion-performance`** |
| Lưu trữ tiến trình sau phiên phân tích | $\to$ **`/save-brain`** |

---

## ABI v2.4 Upgrade Block

### Skill Enrichment Map
| Khi nào | Nạp Skill | Section |
|---|---|---|
| Phân tích Anomaly sâu | `cm-deep-search` | Bước 8 |
| Viết báo cáo & Xuất bản tài liệu | `cm-dockit` | Bước 9 |

### Red Flags
- Model có `status: FAIL` trong `_audit.json` vẫn được cho phép phát lệnh Live Trading.
- Optuna DB xuất hiện giá trị Best Objective `> 1e50` (lỗi tràn số thực trong hàm mục tiêu).
- WinRate = 100% với `n_trades > 100` (dấu hiệu rò rỉ dữ liệu OOS).
- Cloud State = `RUNNING` sau 13+ giờ (Kaggle timeout, webhook không phản hồi).

### Verification Checklist
- [ ] `cloud_job_state.json` và `autotrain_config.json` đã được kiểm tra đồng bộ?
- [ ] Không có Champion nào bị vi phạm `_audit.json` lọt vào danh mục Certified?
- [ ] Toàn bộ Optuna DBs có Best PnL hợp lệ (không bị tràn số thực)?
- [ ] Tất cả các mô hình mới đã được chạy Sandbox Backtest độc lập qua `/ml-audit`?
- [ ] Không vi phạm bộ từ điển chuẩn Taxonomy Guard?

---

*ABI Framework v2.1.0 — Deep ML & Gene Intelligence Protocol v2.0*
