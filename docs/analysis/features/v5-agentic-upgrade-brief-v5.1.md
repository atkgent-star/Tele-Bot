# Product Brief: V5.1 Agentic Trading Architecture & Algorithmic Upgrade
## (Bản Hoàn Thiện — Sau Phản Biện Hội Đồng Đa Ngành)

> **Version:** V5.1 | **Ngày:** 2026-06-30 | **Cập nhật Epic 0:** 2026-07-02
> **Thay thế:** `v5-agentic-upgrade-brief.md` (V5.0)
> **Thay đổi cốt lõi:** Thêm Epic 0 (Validation Gate) làm cổng bắt buộc, sửa toàn bộ metrics về dạng đo lường được, giải quyết 3 mâu thuẫn kiến trúc, siết governance vĩnh viễn thay vì tạm thời.

---

## 🔴 EPIC 0 STATUS: REVISED — CHƯA THỂ KẾT LUẬN

> **Ngày cập nhật:** 2026-07-02
> **Lý do cập nhật:** Chi-squared test chỉ chứng minh phân phối biên là đều (marginal uniformity), KHÔNG chứng minh sự vắng mặt của xác suất có điều kiện (conditional probability). ML hoàn toàn có thể tìm ra quy luật có điều kiện. Baseline V4.x chưa có vì thư mục `models_champion` đang trống.

**→ Phán quyết mới:**
- 🟢 **Khôi phục toàn bộ các Epic (3, 4, 7)** về trạng thái ban đầu.
- 🟡 **Epic 0 (Baseline):** Chuyển thành một Task trong quá trình chạy Pipeline — chỉ có thể có Baseline thật sau khi chạy backtest WFO.

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Dự án Định Số bước vào V5 với mục tiêu chuyển trọng tâm từ System Ops (OOM, Crash) sang giá trị cốt lõi: **Thuật toán Trading và Hiệu suất Sinh lời**. Bản V5.1 giữ nguyên tầm nhìn đó, nhưng bổ sung một nguyên tắc nền tảng mà V5.0 còn thiếu:

> **Không Epic nào được phép giả định "hệ thống có alpha để khai thác" mà chưa kiểm chứng. Mọi kỹ thuật nâng cao (CMA-ES, HMM Regime-Switching, Debate Swarm) chỉ được triển khai SAU KHI Epic 0 xác nhận có tín hiệu thống kê đáng kể trong dữ liệu.**

V5.1 kết hợp kiến trúc **PydanticAI** (Durable Execution), tư duy thị trường của **Polymarket LP** (Anti-Sniper Repricing) và **CloddsBot** (Divergence Scanning), nhưng mỗi kỹ thuật đi kèm một bước validate độc lập trước khi đưa vào production — thay vì giả định chúng sẽ hoạt động vì "quỹ lớn cũng dùng".

---

## 2. Nguyên Tắc Thiết Kế V5.1 (Mới)

Bốn nguyên tắc bắt buộc, áp dụng cho toàn bộ 12 Epic bên dưới:

1. **Validate-Before-Build:** Mọi giả định thống kê (có pattern, có regime, model huyền học có signal...) phải được kiểm định bằng test cụ thể trước khi Epic phụ thuộc vào nó được triển khai.
2. **Baseline-Before-Target:** Mọi metric cải thiện (%) phải đi kèm con số baseline đo được — không đặt target trên số liệu chưa biết.
3. **Weight-by-Evidence:** Khi kết hợp nhiều tín hiệu (Quant, Huyền học, đa luồng), trọng số phải dựa trên hiệu suất đã kiểm chứng qua OOS, không mặc định ngang nhau.
4. **Governance-is-Permanent:** Với quyết định ảnh hưởng vốn thật, cơ chế duyệt người phân theo mức rủi ro là vĩnh viễn — không có "thời gian tập sự rồi thả tự do".

---

## 3. Phân Tích Hiện Trạng vs. Tương Lai Nâng Cấp

### 3.1. Về Kiến Trúc Hệ Thống

| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5.1 |
|---|---|---|
| **Orchestrator** | Script Python chạy nối tiếp, crash 1 dòng là chết toàn bộ tiến trình | **Pydantic Graph State Machine**: chia Node độc lập, Durable Execution (tự khôi phục khi sập server) |
| **Quản lý RAM** | Optuna TPE tràn RAM > 4GB, tự sát bằng `os._exit(1)` | **Subagent Context Manager**: mỗi model train trong sub-process cô lập, hủy context ngay sau train |
| **Data Engine** | SQLite Merge Lock, Parquet ngốn RAM khi backtest | **Partitioned Parquet** (đã có trong WFO Data Layer Addendum) làm baseline; **ClickHouse** chỉ triển khai (Epic 8, P2) nếu benchmark thực tế chứng minh Parquet partition không đủ nhanh |

> **Thay đổi so với V5.0:** ClickHouse không còn là quyết định mặc định. Cần benchmark Parquet partitioned trước — hạ tầng đã có sẵn từ WFO Sprint, tránh thêm dependency không cần thiết.

### 3.2. Về Thuật Toán AI & Trading

| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5.1 | Điều Kiện Kích Hoạt |
|---|---|---|---|
| **Xử lý Xung đột** | Model dự báo độc lập, Meta-Learner cộng trung bình máy móc | **Expert Divergence Scanner** — nhưng chỉ tính Divergence giữa các model **đã qua Epic 0 validation** | Model phải có PR-AUC/Brier vượt baseline có ý nghĩa thống kê |
| **Phân bổ vốn** | Fractional Kelly tĩnh, bị động trước Drawdown | **Dynamic Anti-Sniper Repricing** — cắt vốn chuyên gia lệch pha 3 ngày liên tiếp | Log đầy đủ Reprice Penalty vào `_oos_audit.jsonl` |
| **Kiểm duyệt Tín hiệu** | Đầu ra là xác suất khó giải thích | **Debate Swarm (PydanticAI)** — LLM Judge giải thích, nhưng KHÔNG được thay đổi xác suất Quant | Model Huyền học phải pass Epic 0 riêng trước khi tham gia Debate |
| **Không Gian Tìm Kiếm** | Mò 1 số trong 100, dễ overfit | **Hierarchical 2-Stage** — CHỈ áp dụng cho stream đã chứng minh bằng A/B test không bị miscalibrated | Xem Epic 3 — yêu cầu reconcile với ADR-002 |
| **Hiệu Chuẩn Xác Suất** | XGBoost prob lệch thực tế | **Isotonic Regression Calibration** + đo **ECE (Expected Calibration Error)** trước khi cho phép Kelly dùng | ECE < 0.02 mới được dùng Kelly, nếu không fallback flat-bet |
| **Pha Thị Trường** | 1 bộ model quanh năm | **Markov Regime-Switching (HMM)** | Chỉ triển khai nếu Epic 0 xác nhận có autocorrelation/regime signal đáng kể |

---

## 4. Đối Tượng Người Dùng

- **Data Scientist/AI Architect:** Cần framework nghiên cứu không OOM, dễ bóc tách hiệu suất từng Expert, và **cần biết baseline hệ thống hiện tại trước khi đánh giá cải thiện**.
- **Hệ Thống Live Trading (Bot):** Cần lệnh có giải thích rõ ràng (XAI thật, không phải chỉ JSON hợp lệ) và tự ngắt cầu dao khi thị trường "Dormant" hoặc "Sniper".
- **Risk/Compliance:** Cần cơ chế duyệt phân tầng vĩnh viễn cho quyết định ảnh hưởng vốn thật — không chỉ 30 ngày đầu.

---

## 5. Mục Tiêu & Metrics (Đã Sửa Theo Baseline-Before-Target)

### 5.1 Chỉ Số Hệ Thống

| Metric | Target | Đo Lường |
|---|---|---|
| OOM Incidents | 0% (chấm dứt `os._exit()` do tràn RAM) | Đếm log crash/tuần, so với baseline hiện tại (cần đo trước Epic 1) |
| Durable Recovery | 100% tự khôi phục Inference khi gián đoạn | Test bằng cách kill process giữa chừng, đo tỷ lệ tự phục hồi |

### 5.2 Chỉ Số Trading & ML — YÊU CẦU BASELINE TRƯỚC

> ⚠️ **Chưa có target % cụ thể cho đến khi hệ thống chạy backtest và sinh Baseline Scorecard thật.**
> Bảng dưới đây là **placeholder có công thức đo**, con số cụ thể điền sau khi có baseline từ thư mục `models_champion`.

| Metric | Baseline (V4.x — chờ backtest) | Target V5.1 | Công thức đo |
|---|---|---|---|
| Win Rate | `[TBD sau Backtest]` | Baseline × 1.15 | `n_wins / n_bets` trên OOS audit log, per stream |
| Sharpe Ratio | `[TBD sau Backtest]` | Baseline + 0.2 | `mean(daily_pnl) / std(daily_pnl) × √250` |
| Max Drawdown | `[TBD sau Backtest]` | Baseline × 0.7 (giảm 30%) | `max(cummax(cum_pnl) - cum_pnl)` |
| Brier Calibration Loss | Chưa đo (model chưa calibrate) | < 0.05 | `mean((prob - outcome)²)` sau Isotonic Regression |
| **Schema Validation Rate** | N/A (feature mới) | 100% | % output LLM Judge parse đúng Pydantic schema |
| **Grounding Rate** | N/A (feature mới) | > 90% | % câu giải thích LLM trace ngược được về feature value thực tế đã dùng |

> **Ghi chú:** Metric cũ "Zero Hallucination Validation" đã đổi tên vì gây hiểu nhầm — nó chỉ đo Schema Validation, không đo việc LLM có bịa lý do hay không. Grounding Rate là metric mới đo đúng vấn đề hallucination thật.

---

## 6. Phạm Vi Dự Án (Scope & Roadmap) — 12 Epic, Ưu Tiên Đã Phân Tầng Thực Chất

### 🟡 Epic 0: Predictability & Baseline Validation Gate — **CHỜ BACKTEST**

> **Ghi chú:** Do thư mục `models_champion` hiện đang trống, chúng ta chưa có Baseline thực tế.
> Việc kiểm định ngẫu nhiên (Chi-squared) không đủ để bác bỏ khả năng ML tìm ra xác suất có điều kiện.

- [ ] Chạy Backtest WFO toàn bộ các stream để sinh ra `_oos_audit.jsonl`
- [ ] Tính Baseline Scorecard: Win Rate, Sharpe, Max DD, Brier
- [ ] Cập nhật Baseline vào tài liệu này sau khi có kết quả.

---

### 🟠 Epic 1: Lõi Kiến Trúc (Agentic Core) — P1

- [ ] Tích hợp `pydantic_graph` để rã cấu trúc `ml_inference_runner.py`
- [ ] Triển khai Subagent Context Manager cho Optuna Training (cô lập RAM)
- [ ] Thay global config bằng Dependency Injection (`RunContext`)

*Không phụ thuộc Epic 0 — có thể chạy song song vì là hạ tầng thuần túy, không tạo giả định về alpha.*

---

### 🟡 Epic 2: Divergence Scanner — P2 (phụ thuộc Epic 0)

- [ ] Viết `expert_divergence_scanner.py` — tính spread giữa M1, M2, M3
- [ ] **[MỚI]** Chỉ đưa model vào Divergence Scanner nếu đã pass Epic 0 validation với PR-AUC vượt baseline có ý nghĩa thống kê
- [ ] **[MỚI]** Weight trong Divergence Score tỷ lệ thuận với PR-AUC đã kiểm chứng của từng model, không mặc định bằng nhau
- [ ] Nâng cấp Meta-Learner Brier bằng **Dynamic Anti-Sniper Repricing** — phạt trọng số cấp số nhân khi thua chuỗi ngắn hạn

---

### 🟠 Epic 3: Hierarchical 2-Stage Model — P2

- [ ] **[BẮT BUỘC]** Làm rõ: Epic 3 áp dụng cho stream nào? Nếu Top3/Match3 → trực tiếp mâu thuẫn ADR-002 (Unified 3-Digit Ranker đã chốt), cần văn bản lý do đảo ngược quyết định.
- [ ] Nếu áp dụng cho Match2/Top2 (100→15 số): Chứng minh bằng A/B test rằng `P(Macro) × P(Micro|Macro)` không bị miscalibrated so với Direct Ranking hiện tại — do 2 tầng có thể dùng chung feature, vi phạm giả định independence.
- [ ] Chỉ được promote Champion Hierarchical nếu OOS PnL vượt Unified Ranker tương ứng trên cùng khoảng thời gian test.

---

### 🟠 Epic 4: Tiến Hóa Tham Số (Evolutionary RL Gym) — P1

- [ ] Gom Hardcoded Parameters vào `Gene` duy nhất: `kelly_fraction`, `max_stream_cap`, `cutloss_threshold`, `gan_threshold`, `decay_factor`, `lookback_window_30`, `lookback_window_7`
- [ ] Giai đoạn 1: CMA-ES chạy trên **Gene chung** (shared across streams) — giảm dimensionality
- [ ] Bọc CMA-ES trong Nested WFO: học 2020-2023, thi 2024, chốt PnL 2025

---

### 🟡 Epic 5: Hội Đồng AI (Debate Swarm) & XAI — P2 (phụ thuộc Epic 0, Epic 2)

- [ ] Xây Node **Judge Agent** dùng LLM tranh biện tín hiệu Quant vs Metaphysics khi Divergence cao
- [ ] **[MỚI]** LLM Judge chỉ được tham chiếu Model Huyền học nếu đã pass Epic 0 validation (Phần Epic 0)
- [ ] Trả giải thích XAI qua Telegram Bot thay vì chỉ báo %
- [ ] **[MỚI]** Đo Grounding Rate: câu giải thích phải trace ngược về feature value thực tế đã dùng trong model, verify bằng script đối chiếu tự động
- [ ] Validate output bằng Strict Pydantic BaseModel — **LLM không được thay đổi xác suất Quant gốc, chỉ được giải thích**

---

### 🟠 Epic 6: Autonomous Lifecycle (Quản Trị Mô Hình Tự Trị) — P1

- [ ] **Auto-Retrain Trigger (CT):** Khi Model bị Anti-Sniper cắt vốn > 7 ngày → tự động bật Optuna train "Tướng trẻ" thế chỗ
- [ ] **Pydantic Data Contracts:** Trạm kiểm soát chất lượng dữ liệu trước khi ghi DB — thiếu giải/rỗng/sai định dạng → Drop + báo động Telegram
- [ ] **Slippage Penalty:** Giới hạn Max Cap theo thanh khoản thực tế, chống PnL ảo khi Kelly tính với vốn quá lớn
- [ ] **[MỚI]** Auto-Retrain phải tương thích với "Silent Train All Day" (Module 1, True Full Pipeline) — không tạo 2 nguồn train song song (lặp lại lỗi Trùng Lặp Trainer đã fix ở Sprint trước)

---

### 🟠 Epic 7: Feature Intelligence — P1

- [ ] **Interaction Features:** `gan × freq_7`, `bazi_energy × tail_group` — chỉ giữ tổ hợp có Mutual Information > 0.05
- [ ] **Adaptive Lookback Window:** đưa `30 ngày`/`7 ngày` vào CMA-ES Gym (Epic 4)
- [ ] **Anomaly Detection Sentinel:** phát hiện tự động khi nhà cái đổi luật/format lottery draw gây rã Feature Matrix — bảo vệ toàn hệ thống khỏi Regime Break (Case C)

---

### 🟢 Epic 8: Hạ Tầng Dữ Liệu (ClickHouse) — P2

- [ ] **[MỚI]** Chạy benchmark: Partitioned Parquet (đã có từ WFO Data Layer Addendum) vs ClickHouse trên cùng khối lượng backtest thực tế
- [ ] Chỉ triển khai ClickHouse nếu benchmark chứng minh cải thiện > 5x so với Parquet partition — tránh thêm dependency không cần thiết

---

### 🟡 Epic 9: Cross-Stream Portfolio Optimizer — P2

- [ ] **[MỚI]** Trước khi build Signal Amplifier: Tính ma trận correlation thực tế giữa Match2/Top2/M3 trên OOS data
- [ ] **Signal Amplifier (Đã Sửa):** Nếu correlation > 0.5 → KHÔNG amplify tuyến tính ×1.5. Dùng công thức điều chỉnh:
  ```
  amplify_factor = 1 + (n_agree - 1) × (1 - avg_correlation)
  ```
- [ ] **Insurance Leg:** Trích phần nhỏ lãi kỳ vọng của Match2 mua vị thế Top2 (bảo hiểm/jackpot) — yêu cầu tính EV rõ ràng trước khi trích, không mặc định trích cố định
- [ ] **Multi-Asset Kelly:** Ma trận hiệp phương sai giữa các luồng để phân bổ đa dạng hóa — đây là cơ chế CHÍNH để xử lý correlation, Signal Amplifier phải nhất quán với nó, không mâu thuẫn

---

### 🟡 Epic 10: CIO Strategic Brain — P2

- [ ] **Data Digestion:** Agent đọc `_oos_audit.jsonl`, phân tích Model Drift, Feature Death, Regime Shift
- [ ] **Strategy Dispatcher:** Rule Engine phát hành 4 loại Chỉ thị (RETRAIN / BENCH / TUNE / AMPLIFY)
- [ ] **[MỚI — Governance Vĩnh Viễn, Thay Thế "30 Ngày"]** Ngưỡng duyệt phân tầng theo rủi ro, áp dụng mãi mãi:

  | Chỉ Thị | Cơ Chế Duyệt |
  |---|---|
  | `TUNE` (điều chỉnh threshold nhẹ) | Tự động, log lại đầy đủ |
  | `RETRAIN` (không tốn vốn thật) | Tự động |
  | `BENCH` (cắt vốn 1 chuyên gia — giảm rủi ro) | Tự động |
  | `AMPLIFY` (tăng vốn) | Cần duyệt nếu tăng > X% so với baseline (X định nghĩa theo risk appetite) |
  | Bất kỳ chỉ thị nào tăng **exposure tổng hệ thống** vượt ngưỡng | **Luôn cần duyệt người, vĩnh viễn — không có thời hạn hết hạn** |

- [ ] **Feedback Loop:** Agent theo dõi kết quả Chỉ thị sau 7 ngày để tự sửa sai — **mọi thay đổi logic phải versioned, có thể rollback**

---

### 🟠 Epic 11: Unified Report Schema — P1

- [ ] **[MỚI — Bắt Buộc]** 3-Tier Report Architecture **KẾ THỪA** nguyên tắc `READ_ONLY_AUDIT_LOG` từ WFO Sprint v2.0, không thay thế nó. Cả Ops Report và CIO Report chỉ đọc từ `_oos_audit.jsonl` + `signals_unified` parquet.
- [ ] **Tầng Ops Report:** báo cáo vận hành hàng ngày cho Kỹ sư (Sức khỏe Model, Feature, Regime)
- [ ] **Tầng CIO Report:** tóm tắt Chỉ thị chiến lược và Cảnh báo sớm
- [ ] **[MỚI]** Acceptance Criteria: `grep -r "import xgboost" src/scripts/report_*.py` phải rỗng ở cả 2 tầng report mới

---

## 7. Rủi Ro & Mitigation (Cập Nhật)

| Rủi Ro | Mức Độ | Khắc Phục |
|---|---|---|
| Toàn bộ roadmap dựa trên giả định chưa kiểm chứng "có pattern để khai thác" | 🔴 Critical | **Epic 0 blocking gate** — không code Epic 2-10 cho đến khi có kết luận |
| LLM Judge bịa lý do không có trong data | High | Validate bằng Strict Pydantic + đo **Grounding Rate** riêng (không chỉ Schema Validation) |
| Epic 3 tái tạo lỗi independence assumption đã bị loại ở ADR-002 | High | Bắt buộc reconcile + A/B test trước khi promote bất kỳ Hierarchical Champion nào |
| Signal Amplifier khuếch đại rủi ro tập trung thay vì giảm rủi ro | High | Correlation-adjusted formula thay vì hệ số cố định ×1.5 |
| CIO Agent ra chỉ thị sai sau khi hết "30 ngày tập sự" | Medium→**Đã hạ xuống Low** | Ngưỡng giám sát phân tầng theo rủi ro, áp dụng vĩnh viễn |
| Repricing làm mất tính minh bạch WFO | Medium | Log đầy đủ hệ số Reprice Penalty vào `_oos_audit.jsonl` |
| Meta-Overfitting khi CMA-ES học trên toàn bộ data | High | Nested WFO bắt buộc + Gene chung trước khi tách riêng (giảm dimensionality) |
| Bùng nổ chiều dữ liệu khi tạo Interaction Features | Medium | Chỉ giữ tổ hợp có Mutual Information > 0.05 |
| Auto-Retrain trùng lặp với Silent Train All Day (Module 1) | Medium | Reconcile 2 cơ chế trước khi code Epic 6 |
| Auto-Retrain bật sai lúc gây mất Champion tốt | Low | Shadow Mode 3 ngày trước khi thay thế |

---

## 8. Mô Hình Tham Chiếu Quant (Đã Điều Chỉnh Với Caveat Trung Thực)

> **Lưu ý quan trọng:** Các mô hình dưới đây vận hành trên dữ liệu có quy mô và bản chất khác biệt lớn so với dự án Định Số (1 draw/ngày, dataset ~3.65M dòng cho 10 năm ở kiến trúc 3-digit, so với petabyte-scale của các quỹ này). Bảng này ghi nhận **nguồn gốc kỹ thuật**, không phải cam kết hiệu suất tương đương.

| Mô hình | Phương pháp | Áp dụng cho Định Số | Khác Biệt Cần Lưu Ý |
|---|---|---|---|
| **Two-Sigma / DE Shaw** | CMA-ES tiến hóa tham số Kelly trên WFO | Epic 4 | Two-Sigma có alpha source từ thông tin kinh tế thực; ở đây cần Epic 0 xác nhận trước |
| **Bridgewater Associates** | CIO Strategic Brain phân tích vĩ mô | Epic 10 | Bridgewater vận hành trên hàng nghìn tín hiệu độc lập; ở đây ~18 streams correlated từ cùng 1 draw |
| **Renaissance Medallion** | Ensemble Regime Model theo HMM | Regime-Switching (Epic 3.2 phần HMM) | Medallion có data đa nguồn petabyte; ở đây 3650 điểm dữ liệu/10 năm — chỉ triển khai nếu Epic 0 xác nhận có regime signal |
| **Numerai Tournament** | Hierarchical Meta Signal | Epic 3 | Cần reconcile với ADR-002 trước |
| **Polymarket LP Bot** | Anti-Sniper Repricing, Slippage Penalty | Epic 2, Epic 6 | Áp dụng hợp lý — cơ chế phòng vệ không phụ thuộc giả định "có alpha", nên rủi ro thấp hơn |
| **CloddsBot HFT** | Orderbook Divergence | Epic 2 | Chỉ tính Divergence giữa model đã qua Epic 0 validation |
| **Markowitz Portfolio Theory** | Tối ưu hiệp phương sai | Epic 9 | Signal Amplifier phải nhất quán với chính nguyên lý này — xem sửa đổi ở Epic 9 |
| **PydanticAI Graph** | Durable State Machine | Epic 1 | Áp dụng hợp lý — hạ tầng thuần túy, không phụ thuộc giả định alpha |

---

## 9. Bước Tiếp Theo

- [x] ~~**Chạy Epic 0 trước tiên**~~ → **DONE** (2026-07-02). Kết quả: Random, không có signal.
- [x] ~~Sau khi có `epic0_validation_report.md`~~: Epic 3, 4, 7 PAUSED. Epic 1, 6, 11 ACTIVE.
- [ ] **TIẾP THEO:** Chạy `/plan` để chia **3 Epic Active (1, 6, 11)** thành Task Code cụ thể
- [ ] Chạy `/architect` để vẽ System Design của Epic 1 (Pydantic Graph Migration)
- [ ] **Điều kiện tái kích hoạt Epic 3/4/7:** Mở rộng dataset sang 3-digit hoặc multi-region → chạy lại Epic 0

---

## 10. Active Roadmap

| Epic | Tên | Trạng thái | Sprint dự kiến |
|---|---|---|---|
| Epic 1 | Agentic Core (Pydantic Graph) | ✅ ACTIVE | Sprint 35 |
| Epic 6 | Autonomous Lifecycle + Data Contracts | ✅ ACTIVE | Sprint 35-36 |
| Epic 11 | Unified Report Schema (READ_ONLY) | ✅ ACTIVE | Sprint 36 |
| Epic 7 | Feature Intelligence & Sentinel | ✅ ACTIVE | Sprint 36 |
| Epic 4 | CMA-ES Evolutionary Gym | ✅ ACTIVE | Sprint 37 |
| Epic 3 | Hierarchical 2-Stage | ✅ ACTIVE | Sprint 37 |
| Epic 2, 5, 8, 9, 10 | Divergence/Swarm/ClickHouse/Portfolio/CIO | 🟡 CONDITIONAL | Sau khi Epic 1 stable |

---
*Product Brief V5.1 — Hoàn thiện bởi Hội Đồng Đa Ngành — 2026-06-30*
*Cập nhật Epic 0 Findings (Random Data) — 2026-07-02*
