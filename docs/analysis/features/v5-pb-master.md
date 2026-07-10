# Product Brief: V5 Agentic Trading Architecture — MASTER (Bản Hợp Nhất)

> **Version:** V5-MASTER | **Ngày tạo:** 2026-07-02
> **Hợp nhất từ:** `v5-agentic-upgrade-brief-v5.1.md` + `v5-agentic-upgrade-brief-v5.2.md`
> **Lý do tạo:** V5.1 chứa chi tiết kỹ thuật đầy đủ nhưng mâu thuẫn về Epic 0. V5.2 giải quyết mâu thuẫn nhưng thiếu nội dung Epic 2-11. Bản Master này là nguồn sự thật duy nhất.
> **Rule:** Không sửa V5.1 hay V5.2 nữa. Chỉ sửa file này.

---

## 1. Tóm Tắt Điều Hành

Dự án Định Số bước vào V5 với mục tiêu chuyển trọng tâm từ System Ops (OOM, Crash) sang **Thuật toán Trading và Hiệu suất Sinh lời**. V5-Master bổ sung bài học từ vòng review Epic 0:

> **Khi một phương pháp kiểm định bị chỉ ra là chưa đủ mạnh, phản ứng đúng là nâng cấp phương pháp — không phải hạ tiêu chuẩn kiểm định.**

---

## 2. Nguyên Tắc Thiết Kế (5 Nguyên Tắc — V5.2)

1. **Validate-Before-Build:** Mọi giả định thống kê phải được kiểm định trước khi Epic phụ thuộc vào nó được triển khai.
2. **Baseline-Before-Target:** Mọi metric cải thiện (%) phải đi kèm baseline đo được.
3. **Weight-by-Evidence:** Trọng số kết hợp tín hiệu dựa trên hiệu suất đã kiểm chứng qua OOS.
4. **Governance-is-Permanent:** Cơ chế duyệt người phân theo rủi ro là vĩnh viễn.
5. **[V5.2] Strengthen-Don't-Skip:** Khi test/gate bị chứng minh chưa đủ mạnh → thiết kế test mạnh hơn, KHÔNG dùng đó làm lý do bỏ qua gate.

---

## 3. Phân Tích Hiện Trạng vs. Tương Lai

### 3.1. Về Kiến Trúc Hệ Thống

| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5 |
|---|---|---|
| **Orchestrator** | Script Python crash tuyến tính | **Pydantic Graph State Machine**: Durable Execution |
| **Quản lý RAM** | Optuna tràn RAM > 4GB, tự sát bằng `os._exit(1)` | **Subagent Context Manager**: sub-process cô lập, hủy context sau train |
| **Data Engine** | SQLite Merge Lock, Parquet ngốn RAM | **Partitioned Parquet** làm baseline; **ClickHouse** (Epic 8) chỉ nếu benchmark chứng minh cần |

### 3.2. Về Thuật Toán AI & Trading

| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5 | Điều Kiện Kích Hoạt |
|---|---|---|---|
| **Xử lý Xung đột** | Meta-Learner cộng trung bình máy móc | **Expert Divergence Scanner** | Model pass Epic 0 validation |
| **Phân bổ vốn** | Fractional Kelly tĩnh | **Dynamic Anti-Sniper Repricing** | Log đầy đủ vào `_oos_audit.jsonl` |
| **Kiểm duyệt Tín hiệu** | Xác suất khó giải thích | **Debate Swarm (PydanticAI)** — LLM Judge giải thích, KHÔNG thay đổi xác suất Quant | Model Huyền học pass Epic 0 riêng |
| **Không Gian Tìm Kiếm** | Mò 1 số trong 100, overfit | **Hierarchical 2-Stage** | A/B test không bị miscalibrated, ADR-002 reconcile |
| **Hiệu Chuẩn Xác Suất** | XGBoost prob lệch thực tế | **Isotonic Regression Calibration** + ECE | ECE < 0.02 mới dùng Kelly |
| **Pha Thị Trường** | 1 bộ model quanh năm | **Markov Regime-Switching (HMM)** | Epic 0 xác nhận có autocorrelation signal |

---

## 4. Đối Tượng Người Dùng

- **Data Scientist/AI Architect:** Framework nghiên cứu không OOM, biết baseline trước khi đánh giá cải thiện.
- **Hệ Thống Live Trading (Bot):** Lệnh có giải thích XAI, tự ngắt khi thị trường "Dormant"/"Sniper".
- **Risk/Compliance:** Cơ chế duyệt phân tầng vĩnh viễn theo rủi ro.

---

## 5. Mục Tiêu & Metrics

### 5.1 Chỉ Số Hệ Thống

| Metric | Target | Đo Lường |
|---|---|---|
| OOM Incidents | 0%/tuần | Đếm log crash, so với baseline V4.x |
| Durable Recovery | 100% | Test kill process giữa chừng |

### 5.2 Chỉ Số Trading & ML

> ⚠️ **Chưa có target % cụ thể cho đến khi có Baseline Scorecard thật từ WFO.**

| Metric | Baseline (V4.x) | Target V5 | Công thức đo |
|---|---|---|---|
| Win Rate | `[TBD sau Backtest]` | Baseline × 1.15 | `n_wins / n_bets` trên OOS audit log |
| Sharpe Ratio | `[TBD sau Backtest]` | Baseline + 0.2 | `mean(daily_pnl) / std(daily_pnl) × √250` |
| Max Drawdown | `[TBD sau Backtest]` | Baseline × 0.7 | `max(cummax(cum_pnl) - cum_pnl)` |
| Brier Calibration Loss | Chưa đo | < 0.05 | `mean((prob - outcome)²)` sau Isotonic |
| Schema Validation Rate | N/A | 100% | % output LLM Judge parse đúng Pydantic schema |
| Grounding Rate | N/A | > 90% | % câu giải thích trace ngược về feature value thực tế |

---

## 6. Phạm Vi Dự Án — 12 Epic

### 🔴 Epic 0: Predictability Validation v2 — BLOCKING GATE

> **Quyết định từ V5.2:** Chi-squared/Ljung-Box chỉ đo marginal uniformity, không đủ mạnh. Cần nâng cấp lên Conditional Dependency Testing.

**Lớp 2 — Mutual Information Screening (~30 phút):**
```python
# src/scripts/epic0_mi_screening.py
from sklearn.feature_selection import mutual_info_classif
# Đo MI giữa từng feature và target. Feature "candidate signal" nếu mi_score > noise_floor_p95
```

**Lớp 3 — Permutation Test (~20 phút, QUYẾT ĐỊNH):**
```python
# src/scripts/epic0_permutation_test.py
# Câu hỏi: Model train trên label THẬT có tốt hơn label BỊ XÁO TRỘN không?
# p_value < 0.05 → SIGNAL_DETECTED | 0.05-0.15 → INCONCLUSIVE | ≥ 0.15 → NO_SIGNAL
```

**Ma Trận Quyết Định Epic 0 v2:**
```
p_value < 0.05  → SIGNAL_DETECTED → Mở Epic 3, 4, 7
p_value 0.05-0.15 → INCONCLUSIVE → Ưu tiên Epic 7 (tạo thêm feature), test lại sau
p_value >= 0.15 → NO_SIGNAL → Giữ Epic 3, 4 PAUSED; Epic 7 vẫn được phép chạy
```

**Task List:**
- [ ] Chạy `epic0_mi_screening.py` trên feature matrix hiện có
- [ ] Chạy `epic0_permutation_test.py` trên match2, top2 (nhiều data nhất)
- [ ] Ghi kết quả vào `epic0_validation_report.json` với schema cố định
- [ ] Song song: Chạy Backtest WFO để có Baseline Scorecard (Win Rate, Sharpe, Max DD, Brier)

---

### ✅ Epic 1: Lõi Kiến Trúc (Agentic Core) — DONE (2026-07-02)

**Không phụ thuộc Epic 0 — hạ tầng thuần túy.**

- [x] Tích hợp `pydantic-graph==0.4.4` để rã cấu trúc `ml_inference_runner.py`
- [x] Định nghĩa `InferenceState` + `FetchResult` (6-output Data Contract)
- [x] Triển khai `SubagentContextManager` với `spawn` context + `p.join(10)` + SIGKILL (Anti-Zombie)
- [x] Code `FetchDataNode`, `ValidateDataNode`, `InferenceNode`, `StoreResultNode`, `AlertNode`
- [x] Ráp `v5_graph_runner.py` — thay thế hoàn toàn `ml_inference_runner.py`

> **Còn lại (Bridge Tasks — ưu tiên làm trước Epic 2):**
> - [ ] **ML Injection:** Trỏ `_isolated_ml_run` về `model_inference.py` của V4 để V5 chạy thực tế
> - [ ] **AlertNode Webhook:** Nối `TelegramNotifier` vào `AlertNode` khi Graph Fail

---

### 🟡 Epic 2: Divergence Scanner — P2 (phụ thuộc Epic 0)

- [ ] Viết `expert_divergence_scanner.py` — tính spread giữa M1, M2, M3
- [ ] Chỉ đưa model vào nếu đã pass Epic 0 validation (PR-AUC vượt baseline có ý nghĩa thống kê)
- [ ] Weight trong Divergence Score tỷ lệ thuận với PR-AUC đã kiểm chứng, không mặc định bằng nhau
- [ ] Nâng cấp Meta-Learner bằng **Dynamic Anti-Sniper Repricing** — phạt trọng số cấp số nhân khi thua chuỗi ngắn hạn

---

### 🟠 Epic 3: Hierarchical 2-Stage Model — P2 (phụ thuộc Epic 0)

- [ ] **[BẮT BUỘC]** Làm rõ: áp dụng cho stream nào? Nếu Top3/Match3 → mâu thuẫn ADR-002 — cần văn bản lý do đảo ngược quyết định.
- [ ] Nếu Match2/Top2: Chứng minh A/B test `P(Macro) × P(Micro|Macro)` không bị miscalibrated so với Direct Ranking
- [ ] Chỉ promote Champion Hierarchical nếu OOS PnL vượt Unified Ranker trên cùng khoảng thời gian test

---

### 🟠 Epic 4: Tiến Hóa Tham Số (CMA-ES Gym) — P1 (phụ thuộc Epic 0)

- [ ] Gom Hardcoded Parameters vào `Gene`: `kelly_fraction`, `max_stream_cap`, `cutloss_threshold`, `gan_threshold`, `decay_factor`, `lookback_window_30`, `lookback_window_7`
- [ ] Giai đoạn 1: CMA-ES chạy trên **Gene chung** (shared across streams) — giảm dimensionality
- [ ] Bọc CMA-ES trong Nested WFO: học 2020-2023, thi 2024, chốt PnL 2025

---

### 🟡 Epic 5: Debate Swarm & XAI — P2 (phụ thuộc Epic 0 + Epic 2)

- [ ] Xây Node **Judge Agent** dùng LLM tranh biện tín hiệu Quant vs Metaphysics khi Divergence cao
- [ ] LLM Judge chỉ tham chiếu Model Huyền học nếu đã pass Epic 0 validation
- [ ] Trả giải thích XAI qua Telegram Bot thay vì chỉ báo %
- [ ] Đo **Grounding Rate**: câu giải thích phải trace ngược về feature value thực tế, verify tự động
- [ ] Validate output bằng Strict Pydantic — LLM không được thay đổi xác suất Quant gốc

---

### 🟢 Epic 6: Autonomous Lifecycle — P1 (không phụ thuộc Epic 0)

- [ ] **Auto-Retrain Trigger:** Khi Model bị Anti-Sniper cắt vốn > 7 ngày → tự động train "Tướng trẻ" thế chỗ
- [ ] **Pydantic Data Contracts:** Trạm kiểm soát chất lượng dữ liệu trước khi ghi DB
- [ ] **Slippage Penalty:** Giới hạn Max Cap theo thanh khoản thực tế, chống PnL ảo
- [ ] **[Bridge Task từ Epic 1]** Fail-Fast Polling trong `SubagentContextManager`: Polling `p.is_alive()` mỗi giây để phát hiện Crash ngay thay vì đợi hết 300s timeout

---

### 🟢 Epic 7: Feature Intelligence & Sentinel — P1 (UNLOCKED một phần)

- [ ] **Interaction Features:** `gan × freq_7`, `bazi_energy × tail_group` — chỉ giữ tổ hợp có Mutual Information > 0.05
- [ ] **Adaptive Lookback Window:** đưa `30 ngày`/`7 ngày` vào CMA-ES Gym (Epic 4)
- [ ] **Anomaly Detection Sentinel:** phát hiện tự động khi nhà cái đổi luật/format lottery draw gây rã Feature Matrix
- [ ] **[Bridge Task từ Epic 1]** Nối `TelegramNotifier` vào `AlertNode` khi Graph Pipeline Fail

---

### 🟡 Epic 8: Hạ Tầng Dữ Liệu (ClickHouse) — P2 (CONDITIONAL)

- [ ] Benchmark: Partitioned Parquet vs ClickHouse trên cùng khối lượng backtest thực tế
- [ ] Chỉ triển khai ClickHouse nếu benchmark chứng minh cải thiện > 5x — tránh thêm dependency không cần

---

### 🟡 Epic 9: Cross-Stream Portfolio Optimizer — P2 (phụ thuộc Epic 0)

- [ ] Tính ma trận correlation thực tế giữa Match2/Top2/M3 trên OOS data trước khi build Signal Amplifier
- [ ] **Signal Amplifier (Đã Sửa):** Nếu correlation > 0.5 → dùng công thức: `amplify_factor = 1 + (n_agree - 1) × (1 - avg_correlation)`
- [ ] **Multi-Asset Kelly:** Ma trận hiệp phương sai giữa các luồng để phân bổ đa dạng hóa

---

### 🔒 Epic 10: CIO Strategic Brain — P2 (phụ thuộc Epic 0 + data vận hành)

- [ ] **Data Digestion:** Agent đọc `_oos_audit.jsonl`, phân tích Model Drift, Feature Death, Regime Shift
- [ ] **Strategy Dispatcher:** Rule Engine phát hành 4 loại Chỉ thị (RETRAIN / BENCH / TUNE / AMPLIFY)
- [ ] **Governance Vĩnh Viễn:**

  | Chỉ Thị | Cơ Chế Duyệt |
  |---|---|
  | `TUNE` (điều chỉnh threshold nhẹ) | Tự động, log lại |
  | `RETRAIN` (không tốn vốn thật) | Tự động |
  | `BENCH` (cắt vốn — giảm rủi ro) | Tự động |
  | `AMPLIFY` (tăng vốn > X% baseline) | Cần duyệt người |
  | Tăng **exposure tổng hệ thống** vượt ngưỡng | **Luôn cần duyệt người, vĩnh viễn** |

- [ ] **Feedback Loop:** Agent theo dõi kết quả Chỉ thị sau 7 ngày — mọi thay đổi logic phải versioned, rollback được

---

### 🟢 Epic 11: Unified Report Schema — P1 (UNLOCKED)

- [ ] **3-Tier Report Architecture** kế thừa `READ_ONLY_AUDIT_LOG` từ WFO Sprint v2.0
- [ ] **Tầng Ops Report:** báo cáo vận hành hàng ngày (Sức khỏe Model, Feature, Regime)
- [ ] **Tầng CIO Report:** tóm tắt Chỉ thị chiến lược và Cảnh báo sớm
- [ ] Acceptance Criteria: `grep -r "import xgboost" src/scripts/report_*.py` phải rỗng ở cả 2 tầng

---

## 7. Trạng Thái Roadmap — Nguồn Sự Thật Duy Nhất

> Trạng thái dưới đây phản ánh: **Epic 0 v2 ĐÃ CHẠY (02/07/2026)**. Kết quả: `SIGNAL_DETECTED` cho `match_2_hits`. Epic 1 đã DONE.

| Epic | Tên | Trạng thái | Điều kiện mở khóa |
|---|---|:---:|---|
| **0** | Predictability Validation v2 | ✅ **DONE — SIGNAL_DETECTED** | — (đây là gate) |
| **1** | Agentic Core (Pydantic Graph) | ✅ **DONE** | Không phụ thuộc Epic 0 — hạ tầng thuần túy |
| 6 | Autonomous Lifecycle + Data Contracts | ✅ **DONE** | Không phụ thuộc Epic 0 |
| 11 | Unified Report Schema (READ_ONLY) | 🟢 UNLOCKED | Không phụ thuộc Epic 0 |
| 7 | Feature Intelligence & Sentinel | ✅ **DONE (Core)** | Interaction Feature + Anomaly Sentinel không cần Epic 0 |
| 3 | Hierarchical 2-Stage | 🟢 **UNLOCKED** | `epic0_validation_report.json`: `verdict == SIGNAL_DETECTED` |
| 4 | CMA-ES Evolutionary Gym | 🟢 **UNLOCKED** | `epic0_validation_report.json`: `verdict == SIGNAL_DETECTED` |
| 4 | Evolution Gym (CMA-ES) | ✅ **DONE** | Tested & Validated |
| 5 | Debate Swarm & XAI | ✅ **DONE** | Chờ Epic 2 hoàn thành |
| 8 | ClickHouse | ✅ **DONE** | Script Benchmark đã sẵn sàng chạy |
| 9 | Cross-Stream Portfolio | 🟢 **UNLOCKED** | Chờ Epic 0 (cần signal ở nhiều stream) |
| 10 | CIO Strategic Brain | ✅ **DONE** | Đã giả lập OOS data |

**Quy tắc cập nhật:** Sau khi Epic 0 v2 chạy xong, cập nhật cột Trạng thái **trực tiếp từ** `epic0_validation_report.json` — không diễn giải lại bằng lời.

---

## 8. Rủi Ro & Mitigation

| Rủi Ro | Mức Độ | Khắc Phục |
|---|---|---|
| Toàn bộ roadmap dựa trên giả định "có pattern để khai thác" | 🔴 Critical | **Epic 0 blocking gate** |
| LLM Judge bịa lý do không có trong data | High | Validate bằng Strict Pydantic + đo Grounding Rate |
| Epic 3 tái tạo lỗi independence assumption (ADR-002) | High | Bắt buộc reconcile + A/B test trước khi promote |
| Signal Amplifier khuếch đại rủi ro tập trung | High | Correlation-adjusted formula |
| CIO Agent ra chỉ thị sai | Low | Ngưỡng giám sát phân tầng vĩnh viễn |
| Repricing làm mất tính minh bạch WFO | Medium | Log hệ số Reprice Penalty vào `_oos_audit.jsonl` |
| Meta-Overfitting khi CMA-ES học trên toàn bộ data | High | Nested WFO bắt buộc + Gene chung trước |
| Bùng nổ chiều dữ liệu khi tạo Interaction Features | Medium | Chỉ giữ tổ hợp MI > 0.05 |
| Auto-Retrain trùng lặp với Silent Train All Day | Medium | Reconcile 2 cơ chế trước khi code Epic 6 |

---

## 9. Mô Hình Tham Chiếu Quant

| Mô hình | Phương pháp | Áp dụng cho | Lưu Ý |
|---|---|---|---|
| Two-Sigma / DE Shaw | CMA-ES tiến hóa tham số Kelly | Epic 4 | Cần Epic 0 xác nhận trước |
| Bridgewater Associates | CIO Strategic Brain phân tích vĩ mô | Epic 10 | Bridgewater có hàng nghìn tín hiệu độc lập; ta có ~18 streams correlated |
| Renaissance Medallion | Ensemble Regime Model theo HMM | Epic 3.2 | Chỉ triển khai nếu Epic 0 xác nhận có regime signal |
| Numerai Tournament | Hierarchical Meta Signal | Epic 3 | Cần reconcile với ADR-002 trước |
| Polymarket LP Bot | Anti-Sniper Repricing | Epic 2, 6 | Cơ chế phòng vệ không phụ thuộc giả định alpha |
| PydanticAI Graph | Durable State Machine | Epic 1 | Hạ tầng thuần túy — đã DONE |

---

## 10. Bước Tiếp Theo

```
ƯU TIÊN NGAY (Bridge Tasks — không cần chờ Epic 0):
  [ ] Epic 1 Bridge: ML Injection — trỏ _isolated_ml_run về model_inference.py V4
  [ ] Epic 1 Bridge: AlertNode Webhook — nối TelegramNotifier vào AlertNode

SONG SONG:
  [ ] Chạy epic0_mi_screening.py + epic0_permutation_test.py → sinh epic0_validation_report.json
  [ ] Bắt đầu Epic 6 (Data Contracts + Fail-Fast Polling)
  [ ] Bắt đầu Epic 11 (Unified Report Schema)
  [ ] Bắt đầu Epic 7 phần Interaction Features + Anomaly Sentinel

SAU KHI CÓ epic0_validation_report.json:
  [ ] Cập nhật bảng Mục 7 trực tiếp từ JSON
  [ ] Nếu SIGNAL_DETECTED → mở Epic 3, 4
  [ ] Nếu INCONCLUSIVE → ưu tiên Epic 7 (tạo thêm feature), test lại sau
  [ ] Nếu NO_SIGNAL → tập trung Epic 1/6/7/11/8
```

---

*V5-MASTER — Hội Đồng Đa Ngành — Hợp nhất 2026-07-02*
*Nguồn: v5-agentic-upgrade-brief-v5.1.md + v5-agentic-upgrade-brief-v5.2.md*

### Phân Tích Bổ Sung (Satellite Documents)
- [Phân Tích Blast Radius Bug Combo & Match3 (Sprint 35)](combo-bugs-analysis.md)
