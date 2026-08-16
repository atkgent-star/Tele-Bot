# 🏛️ HỘI ĐỒNG ĐA NGÀNH: PHẢN BIỆN PRODUCT BRIEF V5
## Agentic Trading Architecture & Algorithmic Upgrade

> **Ngày review:** 2026-06-30
> **Tài liệu gốc:** `v5-agentic-upgrade-brief.md`
> **Hội đồng:** Product Strategist · Data Scientist · ML/Quant Engineer · Risk Officer · System Architect

---

## 📊 PHẦN 1: KẾT LUẬN NHANH

| Khía cạnh | Đánh giá |
|---|:---:|
| Tầm nhìn chiến lược (dịch chuyển từ Ops sang Alpha) | ✅ Đúng hướng |
| Risk table với mitigation cụ thể | ✅ Tốt hơn các brief trước |
| Nested WFO reuse cho CMA-ES | ✅ Học đúng bài học từ Sprint trước |
| Metrics (Win Rate +15%, Sharpe +0.2, MaxDD -30%) | 🔴 Không có baseline, không thể verify |
| Epic 3 Hierarchical 2-Stage | 🔴 Mâu thuẫn trực tiếp với quyết định ADR-002 đã chốt |
| Debate Swarm: Quant vs Metaphysics cùng trọng số | 🔴 Sai về mặt epistemic — chưa validate Metaphysics có signal |
| Reference Models (Two-Sigma, Renaissance...) | 🟡 Analogy bị thổi phồng, sample size không tương xứng |
| 9/11 Epic đều gắn P0 | 🔴 Không có phân biệt ưu tiên thực sự |
| CMA-ES 7+ chiều trên WFO 1 năm test | 🟡 Sample-to-dimension ratio mỏng, rủi ro overfit tăng theo scale |
| Governance cho CIO Agent tự trị | 🟡 "30 ngày Human-in-loop" rồi thả tự do — thiếu safeguard vĩnh viễn |
| Chưa trả lời câu hỏi gốc: "Draw có predictable không?" | 🔴 Toàn bộ 11 Epic được xây trên giả định chưa kiểm chứng |

---

## ✅ PHẦN 2: ĐIỂM MẠNH CỦA BRIEF

Trước khi phản biện, cần ghi nhận brief này **trưởng thành hơn đáng kể** so với các brief trước:

1. **Đúng self-critique:** Brief tự nhận "bản trước tập trung quá nhiều vào System Ops... bỏ qua giá trị cốt lõi" — đây là bước tiến tư duy đúng.
2. **Risk table có mitigation cụ thể**, không chỉ liệt kê rủi ro suông.
3. **Epic 4 (CMA-ES) tái sử dụng Nested WFO** đã học đúng bài học chống overfitting từ Sprint trước.
4. **Epic 6 Shadow Mode 3 ngày** trước khi thay Champion — thận trọng đúng mực.
5. **Epic 6 Pydantic Data Contracts** — data quality gate ở nguồn là thực hành tốt, giải quyết đúng root cause thay vì vá lỗi ở tầng dưới.
6. **Epic 7 Anomaly Detection Sentinel** — trực tiếp giải quyết "Regime Change" risk (Case C) mà Hội đồng DS/ML đã cảnh báo ở review trước.

---

## 🔴 PHẦN 3: MÂU THUẪN KIẾN TRÚC NGHIÊM TRỌNG

### 3.1 — Epic 3 "Hierarchical 2-Stage" Đối Đầu Trực Tiếp Với ADR-002 Đã Chốt

**Trích Epic 3:**
> *"Hierarchical 2-Stage Model: Dự báo Cụm (Macro) trước, Dự báo Số (Micro) sau. Bóp nghẹt không gian mẫu từ 100 xuống 15 số."*

**Trích ADR-002 (đã được Hội đồng chốt trong plan Match3/Top3 v3.0):**
> *"Quyết định: Unified 3-Digit Ranker (1000 dòng/ngày)... Lý do chọn Unified thay vì 2-Stage Center+Match2: (1) Học được correlation... 2-Stage phải nhân xác suất độc lập (giả định independence — không chính xác)."*

```
Vấn Top toán học gốc rễ KHÔNG được Epic 3 giải quyết:

P(Số cuối cùng) = P(Cụm Macro) × P(Số | Cụm Macro)

Phép nhân này CHỈ đúng nếu:
  P(Số | Cụm) độc lập với các yếu tố đã dùng để chọn Cụm

Nếu features dùng cho Macro và Micro overlap (rất có thể, vì cùng nguồn feature engineer)
→ Double-counting thông tin → Xác suất cuối bị lệch (miscalibrated)
→ Đây CHÍNH XÁC là lý do ADR-002 loại bỏ 2-Stage cho Top3/Match3

Epic 3 áp dụng lại pattern này cho stream khác (có thể Match2/Top2, 100→15)
mà KHÔNG giải thích tại sao vấn đề independence không còn áp dụng.
```

**Khuyến nghị:**
- [ ] Epic 3 phải làm rõ: áp dụng Hierarchical cho stream nào? Nếu là Top3/Match3 → trực tiếp mâu thuẫn ADR-002, cần lý do đảo ngược quyết định.
- [ ] Nếu áp dụng cho Match2/Top2 (100→15) → cần chứng minh bằng calibration test rằng P(Macro)×P(Micro|Macro) không bị miscalibrated so với Direct Ranking.
- [ ] Thêm bước bắt buộc: So sánh A/B giữa Hierarchical và Unified Ranker trên cùng OOS trước khi promote.

---

### 3.2 — Epic 11 "Xóa Bỏ Dumb Reporter" Đe Dọa Giải Pháp Target Leakage Vừa Fix

**Trích Epic 11:**
> *"Xóa bỏ 'Dumb Reporter' hiện tại. Xây dựng Tầng Ops Report... Tầng CIO Report..."*

**Vấn Top:** "Dumb Reporter" (`report_mlops_v2_top10.py` phiên bản READ_ONLY_AUDIT_LOG) vừa được thiết kế trong WFO Sprint v2.0 với mục đích **duy nhất**: không bao giờ gọi `model.predict()` để tránh Target Leakage tái phát (P1 trong Sprint WFO — bug đã gây ảo giác PnL +364 triệu VND).

Nếu Epic 11 "xóa bỏ Dumb Reporter" mà không làm rõ 3-Tier Report vẫn tuân thủ nguyên tắc `READ_ONLY_AUDIT_LOG`, có nguy cơ **tái phát chính xác lỗi đã sửa**.

**Khuyến nghị:**
- [ ] Epic 11 phải explicit: "3-Tier Report Architecture KẾ THỪA nguyên tắc READ_ONLY_AUDIT_LOG, không phải thay thế nó."
- [ ] Cả Ops Report và CIO Report đều chỉ đọc từ `_oos_audit.jsonl` + `signals_unified` parquet — không load model.
- [ ] Thêm Acceptance Criteria: `grep -r "import xgboost" src/scripts/report_*.py` → phải rỗng.

---

## 🔴 PHẦN 4: VẤN ĐỀ METRICS — KHÔNG CÓ BASELINE, KHÔNG THỂ VERIFY

| Metric Top Xuất | Vấn Top |
|---|---|
| Win Rate **+15%** | Từ mức nào? Không có brief/report nào trước đó đo Win Rate hiện tại của hệ thống làm baseline. |
| Sharpe Ratio **+0.2** | Sharpe hiện tại của hệ thống chưa từng được tính và công bố ở bất kỳ tài liệu nào trong lịch sử dự án. |
| Max Drawdown **-30%** | Baseline Max DD = ? Không có con số gốc để so sánh %. |
| Brier Calibration Loss **< 0.05** | ✅ Đây là target hợp lý duy nhất — có chuẩn ngành rõ ràng, không cần baseline riêng. |

**Vấn Top gốc rễ:** Đặt target cải thiện % mà không có baseline là **không thể đo lường thành công hay thất bại**. Đây là red flag cổ điển trong Product Management — target trở thành khẩu hiệu thay vì cam kết có thể kiểm chứng.

**Khuyến nghị bắt buộc:**
```
Trước khi bắt đầu bất kỳ Epic nào (kể cả Epic 1):
  [ ] Chạy 1 lần đo Baseline Metrics đầy đủ trên hệ thống V4.x hiện tại:
      - Win Rate (theo từng stream, theo OOS audit nếu đã có)
      - Sharpe Ratio (annualized, từ daily PnL series)
      - Max Drawdown (VND và %)
      - Brier Score hiện tại (nếu model đã predict_proba)
  [ ] Baseline này trở thành "V4.x Scorecard" — mọi Epic V5 phải so sánh với con số này
  [ ] Metrics trong Brief V5 phải sửa thành: "Win Rate: X% → X+15%" với X là số thật
```

---

## 🔴 PHẦN 5: VẤN ĐỀ EPISTEMIC — DEBATE SWARM SO SÁNH QUANT VỚI METAPHYSICS

**Trích Epic 2 & 5:**
> *"Nếu Model Quant báo 90% Win nhưng Model Huyền học báo 5%, hệ thống sẽ kích hoạt Risk Gate... Đưa các tín hiệu mâu thuẫn vào một 'Tòa án AI'."*

**Vấn Top nghiêm trọng:** Thiết kế này ngầm giả định **Model Quant (XGBoost trên feature thống kê) và Model Huyền học (Bát tự, phong thủy...) có epistemic weight ngang nhau** — cả hai đều là "chuyên gia" đáng được lắng nghe khi tính Divergence.

```
Câu hỏi chưa được trả lời trong bất kỳ tài liệu nào của dự án:
  → Model Huyền học có được validate qua Walk-Forward OOS như Model Quant không?
  → Nếu Model Huyền học predict ngẫu nhiên (không có signal thật),
    thì "Divergence" giữa nó và Model Quant chỉ đơn thuần là NOISE,
    và Risk Gate sẽ hạ tỷ trọng của Model Quant (có thể CÓ signal thật)
    dựa trên tín hiệu của 1 model KHÔNG có signal.

Đây là lỗi thống kê cơ bản: combining một high-quality signal với
một low/zero-quality signal mà không weight theo độ tin cậy đã kiểm chứng
sẽ LÀM GIẢM chất lượng quyết định cuối cùng, không phải tăng.
```

**Khuyến nghị:**
- [ ] TRƯỚC khi build Debate Swarm: Chạy Walk-Forward OOS riêng cho Model Huyền học, đo Brier Score / PR-AUC độc lập.
- [ ] Nếu Model Huyền học không đạt PR-AUC > baseline có ý nghĩa thống kê → loại khỏi Divergence Scanner, không đưa vào Debate Swarm.
- [ ] Nếu giữ lại vì lý do sản phẩm (khách hàng thích yếu tố huyền học) → Weight của nó trong Divergence Score phải **nhỏ hơn nhiều** so với Quant, dựa trên historical calibration, không phải 50/50.

---

## 🟡 PHẦN 6: REFERENCE MODELS — ANALOGY BỊ THỔI PHỒNG

| Mô Hình Tham Chiếu | Vấn Top Với Analogy |
|---|---|
| **Two-Sigma / DE Shaw** | Trade trên markets có thông tin kinh tế thực (earnings, macro data, orderflow). lottery draw nếu là random thật thì không có "alpha source" tương đương — CMA-ES sẽ tối ưu trên noise. |
| **Renaissance Medallion** | Vận hành trên hàng petabyte dữ liệu đa nguồn (equity, options, alternative data). Ở đây chỉ có 1 con số/ngày × 10 năm ≈ 3650 điểm dữ liệu — chênh lệch quy mô hàng triệu lần. |
| **Bridgewater CIO Brain** | Framework vĩ mô vận hành trên hàng nghìn tín hiệu kinh tế thực. Đây là hệ thống ~18 streams cùng xuất phát từ 1 draw/ngày (correlated cao, không phải tín hiệu độc lập). |

**Không phải phủ nhận giá trị của các kỹ thuật này** (CMA-ES, HMM, Portfolio Theory đều là công cụ toán học hợp lệ) — vấn đề là **brief dùng tên tuổi lớn để tạo cảm giác uy tín** cho các kỹ thuật áp dụng vào một bài toán có đặc điểm rất khác (sample size cực nhỏ, tần suất 1 lần/ngày, khả năng cao là near-random).

**Khuyến nghị:** Bỏ phần "chúng ta học từ X" mang tính tiếp thị, thay bằng: "Kỹ thuật Y phù hợp với bài toán của chúng ta VÌ [lý do thống kê cụ thể], khác với ứng dụng gốc ở [điểm khác biệt]."

---

## 🟡 PHẦN 7: CMA-ES — DIMENSIONALITY VS SAMPLE SIZE

### Tính Toán Cụ Thể

```
Gene tối thiểu (Epic 4 liệt kê): 7 tham số
  kelly_fraction, max_stream_cap, cutloss_threshold,
  gan_threshold, decay_factor, lookback_window_30, lookback_window_7

CMA-ES population size khuyến nghị: λ = 4 + ⌊3·ln(7)⌋ = 9 candidates/generation

Nested WFO: "học 2020-2023, thi 2024" → 365 ngày OOS để đánh giá fitness

Samples-to-dimension ratio: 365/7 ≈ 52:1
  → Rule of thumb an toàn cho continuous optimization: >= 100:1
  → 52:1 là RANH GIỚI, chấp nhận được nhưng KHÔNG THOẢI MÁI

⚠️ Nếu mỗi 18 streams có Gene riêng (không share):
   18 × 7 = 126 effective parameters toàn hệ thống
   → Risk overfit tăng theo cấp số nhân nếu không có regularization
```

**Khuyến nghị:**
- [ ] Giai đoạn đầu: CMA-ES chạy trên **Gene chung** (shared parameters across streams), không phải Gene riêng từng stream — giảm dimensionality.
- [ ] Chỉ tách Gene riêng cho stream cụ thể SAU KHI Gene chung đã chứng minh ổn định qua >= 2 chu kỳ Nested WFO liên tiếp.
- [ ] Thêm Acceptance Criteria: "Gene tìm được ở 'thi 2024' phải cho PnL dương hoặc tương đương ở 'chốt 2025' — nếu lệch lớn → Gene bị overfit, dùng Gene mặc định thay thế."

---

## 🟡 PHẦN 8: SIGNAL AMPLIFIER — RỦI RO CORRELATION KHÔNG ĐƯỢC XỬ LÝ

**Trích Epic 9:**
> *"Signal Amplifier: Tự động khuếch đại Kelly (×1.5) nếu cùng 1 con số được >= 3 luồng (VD: Match2, Top2, M3) đồng thuận."*

**Vấn Top:** Match2, Top2, M3 đều được tính từ **cùng một bộ giải lottery draw** (draw_result 1 ngày). Nếu 3 luồng "đồng thuận" về cùng 1 số, đây **không nhất thiết là 3 nguồn thông tin độc lập** — chúng có thể chỉ đang phản ánh cùng 1 pattern cơ bản (VD: cùng dựa trên tần suất/Gan của 2 số cuối).

```
Markowitz Portfolio Theory (được brief trích dẫn ở mục 7) chính xác dạy điều ngược lại:
  "Đa dạng hóa chỉ giảm rủi ro khi các tài sản có correlation thấp."

Nếu Match2, Top2, M3 có correlation cao (rất có thể, vì cùng nguồn feature),
thì "3 luồng đồng thuận" thực chất là 1 tín hiệu được đếm 3 lần,
KHÔNG PHẢI 3 bằng chứng độc lập củng cố lẫn nhau.

Nhân Kelly ×1.5 trong trường hợp này = tăng rủi ro tập trung (concentration risk),
đi ngược lại chính nguyên lý Markowitz mà Epic 9 tự trích dẫn làm nguồn gốc.
```

**Khuyến nghị:**
- [ ] TRƯỚC khi implement Signal Amplifier: Tính ma trận correlation thực tế giữa Match2/Top2/M3 predictions trên OOS data.
- [ ] Nếu correlation > 0.5 → KHÔNG amplify tuyến tính. Dùng công thức điều chỉnh theo correlation: `amplify_factor = 1 + (n_agree - 1) × (1 - avg_correlation)`.
- [ ] Đây chính là phần việc mà "Multi-Asset Kelly" (cũng trong Epic 9) đã Top cập đúng hướng — cần đảm bảo Signal Amplifier và Multi-Asset Kelly **nhất quán với nhau**, không phải 2 cơ chế độc lập mâu thuẫn.

---

## 🟡 PHẦN 9: GOVERNANCE — CIO AGENT TỰ TRỊ SAU 30 NGÀY

**Trích Risk Table:**
> *"CIO Agent ra chỉ thị sai... Mitigation: Human-in-the-loop trong 30 ngày đầu."*

**Vấn Top:** Sau 30 ngày, cơ chế bảo vệ này biến mất hoàn toàn. Với một hệ thống điều khiển **vốn thật, khách hàng VIP thật** (theo context dự án), việc để CIO Agent tự động ra quyết định RETRAIN/BENCH/TUNE/AMPLIFY vĩnh viễn không có giám sát là rủi ro vận hành nghiêm trọng, đặc biệt khi:

1. Epic 10 tự nhận "Feedback Loop tự sửa sai và tiến hóa logic ra quyết định" — nghĩa là **logic ra quyết định của CIO cũng thay đổi theo thời gian**, không cố định để audit.
2. Không có ngưỡng nào định nghĩa "chỉ thị sai đến mức nào thì cần con người can thiệp lại".

**Khuyến nghị:**
- [ ] Thay "30 ngày rồi thả tự do" bằng **ngưỡng giám sát vĩnh viễn theo mức độ rủi ro**:
  - Chỉ thị `TUNE` (điều chỉnh threshold nhẹ) → tự động, log lại.
  - Chỉ thị `AMPLIFY` (tăng vốn) → cần duyệt nếu tăng > X% so với baseline.
  - Chỉ thị `RETRAIN` → tự động OK (không tốn vốn thật).
  - Chỉ thị `BENCH` (cắt vốn 1 chuyên gia) → tự động OK (giảm rủi ro).
  - Bất kỳ chỉ thị nào làm **tăng exposure tổng của hệ thống** vượt ngưỡng đã định → luôn cần duyệt, vĩnh viễn.
- [ ] "Feedback Loop tự tiến hóa logic" cần versioning: mỗi thay đổi logic phải commit lại được, có thể rollback.

---

## 🟡 PHẦN 10: METRIC NAMING SAI — "ZERO HALLUCINATION VALIDATION"

**Trích Mục 4:**
> *"Zero Hallucination Validation: Các quyết định của Debate Swarm phải được Pydantic Model validate 100%, không bị lỗi parse JSON."*

**Vấn Top:** Đây là **category error**. Pydantic validation chỉ đảm bảo **JSON Schema đúng cấu trúc** (đúng field, đúng type) — hoàn toàn không liên quan đến việc **nội dung giải thích (XAI) có đúng sự thật hay không**.

```
Ví dụ minh họa:
  LLM trả về: {"reason": "Số 23 có xác suất cao vì sao Kim tương hợp với Mộc"}
  → Pydantic validate: PASS (đúng JSON schema, field "reason" là string hợp lệ)
  → Nhưng nội dung "sao Kim tương hợp Mộc" có thể hoàn toàn bịa,
    không liên quan gì đến feature thực tế đã dùng để predict
  → Đây VẪN LÀ hallucination, dù Pydantic validate 100% PASS
```

**Khuyến nghị:**
- [ ] Đổi tên metric thành **"Schema Validation Rate"** — đúng với những gì nó đo.
- [ ] Thêm metric riêng biệt cho hallucination thật: **"Grounding Rate"** — % câu giải thích của LLM Judge có thể trace ngược về đúng feature value cụ thể đã dùng trong model (VD: LLM nói "gan 15 ngày" thì check `gan_days` feature thực tế có = 15 không).

---

## 📋 PHẦN 11: MA TRẬN ƯU TIÊN ĐỀ XUẤT LẠI

**Vấn Top hiện tại:** 9/11 Epic đều gắn nhãn P0 — không có phân biệt ưu tiên thực chất, khiến brief mất khả năng định hướng execution.

### Top xuất tái phân loại theo nguyên tắc "Validate trước khi Build":

| Epic | Ưu tiên Top xuất | Lý do |
|---|:---:|---|
| **[MỚI] Epic 0: Predictability Validation** | 🔴 P0 — Bắt buộc trước tất cả | Chi-squared uniformity test + Baseline Metrics Scorecard. Nếu fail → toàn bộ Epic 2-10 vô nghĩa. |
| Epic 1: Agentic Core (Pydantic Graph) | 🟠 P1 | Infra tốt nhưng không tạo alpha trực tiếp — có thể làm song song, không chặn Epic khác |
| Epic 2: Divergence Scanner | 🟡 P2 | Cần Epic 0 xác nhận Metaphysics model có signal trước |
| Epic 3: Hierarchical 2-Stage | 🔴 Cần Reconcile với ADR-002 trước khi P-rank | Xem Phần 3.1 |
| Epic 4: CMA-ES Gene Evolution | 🟠 P1 | Sau khi Epic 0 pass, dùng Gene chung trước khi tách riêng |
| Epic 5: Debate Swarm/XAI | 🟡 P2 | Phụ thuộc Epic 2 giải quyết xong epistemic weight issue |
| Epic 6: Autonomous Lifecycle | 🟠 P1 | Shadow Mode + Data Contracts độc lập, giá trị cao, rủi ro thấp |
| Epic 7: Feature Intelligence | 🟠 P1 | Anomaly Sentinel nên làm sớm — bảo vệ toàn hệ thống khỏi regime break |
| Epic 8: ClickHouse | 🟢 P2 (giữ nguyên) | Đúng — chỉ cần khi Parquet partition (đã có trong WFO addendum) không đủ |
| Epic 9: Cross-Stream Portfolio | 🟡 P2 | Cần fix Signal Amplifier correlation issue trước (Phần 8) |
| Epic 10: CIO Strategic Brain | 🟡 P2 | Cần Governance framework vĩnh viễn trước, không chỉ 30 ngày |
| Epic 11: Unified Report Schema | 🟠 P1 | Phải explicit kế thừa READ_ONLY_AUDIT_LOG (Phần 3.2) |

---

## ✅ PHẦN 12: DANH SÁCH VIỆC CẦN LÀM TRƯỚC KHI CHẠY `/plan`

```
BƯỚC 0 (Bắt buộc — chưa có trong Brief):
  [ ] Chạy Baseline Scorecard: Win Rate, Sharpe, Max DD của hệ thống V4.x hiện tại
  [ ] Chạy Chi-squared uniformity test + Ljung-Box autocorrelation trên draws lịch sử
  [ ] Đo Brier Score / PR-AUC độc lập cho Model Huyền học (nếu muốn giữ Debate Swarm)
  [ ] Reconcile Epic 3 với ADR-002 — quyết định rõ áp dụng cho stream nào, giải quyết
      independence assumption issue

BƯỚC 1 (Sửa Brief trước khi /plan):
  [ ] Thay tất cả metric % bằng con số tuyệt đối có baseline
  [ ] Giảm còn tối đa 3-4 Epic P0 thực sự (theo ma trận Phần 11)
  [ ] Đổi "Zero Hallucination Validation" → "Schema Validation Rate" + thêm "Grounding Rate"
  [ ] Epic 11: Explicit ghi rõ kế thừa READ_ONLY_AUDIT_LOG
  [ ] Epic 9: Signal Amplifier phải dùng correlation-adjusted formula, không phải ×1.5 cố định
  [ ] Epic 10: Thay "30 ngày rồi thả" bằng ngưỡng giám sát vĩnh viễn theo mức rủi ro

BƯỚC 2: Chạy `/plan` cho 11 Epic đã sửa
BƯỚC 3: Chạy `/architect` cho System Design
```

---
*Hội Đồng Đa Ngành — Product Strategist · Data Scientist · ML/Quant Engineer · Risk Officer · System Architect*
*2026-06-30*
