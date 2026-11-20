# 🔬 BÁO CÁO PHÂN TÍCH PHÁP Y TOÀN DIỆN CÁC LỖ HỔNG & BUG ĐÃ PHÁT HIỆN
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** End-to-End System Bug & Failure Mode Forensic Report (Module M1, M2, M3, M4, Allocator & Portfolio)  
> **Thời gian hoàn thành:** 2026-11-07  
> **Đơn vị thẩm định:** ABI Architecture & Quant Risk Council  
> **Trạng thái:** ⚠️ Cập nhật lần 3 — 2026-11-07 (Đã tích hợp toàn diện 36 bugs / gaps liên tầng đã xác nhận)  

---

## Executive Summary (Tóm Tắt Điều Hành)

Sau các đợt rà soát pháp y cấp độ mã nguồn sâu nhất (Deep Code, Data & Mathematical Forensic) trên toàn bộ chuỗi mắt xích từ **Thu thập & Kỹ thuật Dữ liệu $\to$ Huấn luyện Machine Learning (XGBoost) $\to$ Biểu diễn Vector & Nhận diện Shift $\to$ Vòng lặp Tiến hóa Tự Động $\to$ Đóng gói MLOps $\to$ Logic Lọc Số Dự Đoán Live $\to$ Bộ Chỉ Huy Phân Bổ Vốn A_Allocator $\to$ Danh Mục Đầu Tư Portfolio**, Hội đồng ABI kết luận:

> **Kết quả Live sụt giảm, tình trạng tê liệt giao dịch và nguy cơ cháy tài khoản trên toàn hệ thống KHÔNG PHẢI do thị trường biến động ngẫu nhiên, mà là hệ quả trực tiếp của 36 ĐIỂM GÃY (Breaks), LỖ HỔNG (Gaps) VÀ DỊ TẬT LẬP TRÌNH ĐA TẦNG.**

### Các điểm mấu chốt theo từng phân hệ:

1. **Module M1 (Statistical Stream — 20 bugs/gaps):**
   * M1 là Match 2 (Combo 2 số), **KHÔNG PHẢI là Sniper** (Sniper là Module M4 Top 2).
   * Yêu cầu thiết kế bất biến: **Số lượng số giao dịch $k$ mỗi ngày phải là BIẾN ĐỘNG THÍCH ỨNG (Adaptive Dynamic $k$) do chính mô hình ML và Gene của Champion tự quyết định**. Không bao giờ được phép fix cứng $k=3$, cũng không được phép ép nó thành Sniper ($k=1$).
   * Tình trạng 29 ngày qua ra đúng 3 số/ngày (tần suất 86.2%) là **dị tật lập trình (Artifact Bug)** do chuỗi cắt lọc 2 tầng (Double-Filtering) và `min_k=2` tước đoạt quyền tự quyết $k$ của Champion, ép nó rơi vào bẫy rủi ro Payout $6.27 : 1$.
   * Nhận diện Regime Shift chết 77 ngày, 21 chiều vector (5 PCA + 16 Regime) đều bị ép bằng 0.0 lúc Live.

2. **Module M2 (VLTK / Astrological / Cyclical Stream — 8 bugs tử huyệt):**
   * **Tử vong kỹ thuật (Technical Brain Death):** Dữ liệu VLTK bị đứt xích 143 ngày (từ 17/06/2026) do `dinhso_engine.py` quên cập nhật `table_user_vltk_signals`. 20,610 dòng dữ liệu mang `hit_count = -1` $\implies$ 20 đặc trưng `hit_rate_3d` gán bằng 0.0 trong 5 tháng qua!
   * **Hố đen hấp dẫn tĩnh (Static Attractor):** Hơn 50% các nút phân nhánh cây (Tree Splits) bị bắn mù vào số 0.0 do thiếu file encoder và parquet chết, ép mô hình rẽ vào nhánh mặc định, ngày nào cũng nhả dàn số đuôi 4 (`04, 14, 34, 44, 74, 94`).
   * **Nghịch lý huấn luyện:** `base_stream_trainer.py` tiêm trọng số `fw = 10.0` cho Bát Tự ở M1 nhưng lại bỏ rơi M2, khiến M2 học vẹt đặc trưng rò rỉ năm `year` (Rank #5 Gain = 23.37).
   * **Bẫy Allocate cố định:** `m2_match2` bị khóa cứng $k=2$ (34/35 ngày, Win Rate 39.4% < 57.5% hòa vốn); `m2_combo2` bị đóng băng 63.8% ngày do $p\_abs = 0.5881$ bất khả thi (Win Rate chỉ 5.88%).

3. **Module M3, M4 & A_Allocator 2.0 (8 bugs liên tầng):**
   * **Module M3:** Dữ liệu VLTK autoregressive đóng băng từ 15/06/2026, Win Rate thực tế chỉ đạt 12.1%.
   * **Module M4:** Thuật toán Noisy-OR tạo xác suất ảo 99.95%, thực chiến thua 28/28 ngày liên tiếp.
   * **A_Allocator 2.0:** Tê liệt lâm sàng, **35/35 ngày liên tiếp rơi vào `NO_TRADE`** do ma trận đồng thuận (Consensus Matrix) nhận toàn vector rác và trọng số 0.
   * **Portfolio PA3:** Bị lây nhiễm chéo số `14` từ hố đen của M2 sang danh mục tổ hợp.

---

### Trạng thái các hệ thống cốt lõi toàn diện (Executive Verdict)

| Hệ thống | Phân hệ | Trạng thái thực tế | Nguyên nhân gốc |
|---|---|---|---|
| **Confidence Gate / NO_TRADE** | M1 | ❌ CHẾT — Không bao giờ kích hoạt | Bug `resolve_p_abs` đè 0.5031 |
| **Nhận diện Regime Shift** | M1 / M2 | ❌ CHẾT 77 ngày — 16 chiều = 0.0 | `regime_stats_12d_MB.parquet` max date 2026-08-21 |
| **Matrix Vector (21 chiều)** | M1 / M2 | ❌ 0% — 21/21 chiều bị NaN→0 khi Live | Mất `.pkl` encoder + parquet chết |
| **Tiến hóa / Retrain tự động** | Toàn hệ thống | ❌ 0% — Open loop, không có trigger | `AutonomousPipeline` thiếu decay detector |
| **B3 Circuit Breaker** | MLOps | ❌ Bấm còi nhưng KHÔNG phanh | `ml_inference_runner.py` L534 thiếu `return` |
| **Dữ Liệu VLTK Signals** | M2 / M3 | ❌ ĐỨT XÍCH 143 ngày (từ 17/06/2026) | `dinhso_engine.py` không cập nhật hit_count (20.6k dòng = -1) |
| **Cấu trúc Cây Quyết Định** | M2 | ❌ SỤP ĐỔ — Hố đen hấp dẫn tĩnh | >50% splits rơi vào 0.0 $\implies$ Lặp lại dàn số đuôi 4 |
| **Trọng Số Đặc Trưng (Bát Tự)**| M2 | ❌ NGHỊCH LÝ — Bị bỏ rơi | Trainer tiêm `fw=10` cho M1 nhưng quên M2 |
| **Tự Quyết $k$ ở M2** | M2 | ❌ KHÓA CỨNG $k=2$ (34/35 ngày) | Bẫy `min_k=2` ở `db_persistence.py` khi `thr_pct < 99` |
| **Confidence Gate M2 Combo 2** | M2 | ❌ ĐÓNG BĂNG 63.8% ngày (30/47 ngày) | $p\_abs = 0.5881$ bất khả thi (Win Rate 5.88%) |
| **Autoregressive Feedback** | M3 | ❌ TÊ LIỆT — Win Rate 12.1% | Dữ liệu Top D-1 rỗng |
| **Meta-Evolution Noisy-OR** | M4 | ❌ ẢO GIÁC 99.95% — Thua 28/28 ngày | Công thức tích lũy xác suất sai lệch |
| **A_Allocator 2.0 Commander** | Swarm | ❌ ĐÓNG BĂNG 35/35 ngày `NO_TRADE` | Consensus matrix nhận vector 0.0 và zero-weight |
| **Portfolio Allocation (PA3)**| Portfolio | ❌ NHIỄM ĐỘC số 14 từ M2 | Lan truyền sai lệch qua ma trận hiệp phương sai |

```mermaid
flowchart TD
    subgraph Dữ Liệu & Huấn Luyện
        A1["M1 Bug: Rò rỉ 'year' (Gain=16.45)"] --> B1["XGBoost Booster M1"]
        A2["M2 Bug: VLTK Signals chết 143 ngày"] --> B2["XGBoost Booster M2"]
        A3["M2 Bug: Nghịch lý fw=10 cho M1, bỏ M2"] --> B2
        A4["M2 Bug: Rò rỉ 'year' (Gain=23.37)"] --> B2
        A5["M3 Bug: Dữ liệu Top D-1 đóng băng"] --> B3["Markov / Autoregressive M3"]
    end

    subgraph Biểu Diễn Vector & Shift Detection
        B1 --> C1["Mù 5 chiều PCA lúc Live (Thiếu encoder)"]
        B2 --> C1
        B1 --> C2["Regime parquet CHẾT 77 ngày (max 2026-08-21)"]
        B2 --> C2
        C1 --> C3["21 chiều vector = 0.0 (M1 mù, M2 sụp đổ >50% splits)"]
        C2 --> C3
        C3 --> C4["M2 kẹt vào Static Attractor: Dàn đuôi 4 (04, 14, 34, 44, 74, 94)"]
    end

    subgraph Tầng Suy Luận & Lọc Số
        C3 --> D1["M1: resolve_p_abs đè 0.5031 + Double-Filtering → Ép 3 số"]
        C4 --> D2["M2: m2_match2 ép cứng k=2 (34/35 ngày, WR 39.4%)"]
        C3 --> D3["M2: m2_combo2 p_abs=0.5881 → Đóng băng 64% ngày"]
        B3 --> D4["M3: Win Rate 12.1% do mất tín hiệu sống"]
    end

    subgraph Tầng Chỉ Huy & Danh Mục
        D1 --> E1["A_Allocator 2.0: Nhận ma trận rác và zero-weight"]
        D2 --> E1
        D3 --> E1
        D4 --> E1
        E1 --> E2["A_Allocator ĐÓNG BĂNG: 35/35 ngày NO_TRADE"]
        D2 --> E3["Portfolio PA3: Nhiễm độc chéo số 14 từ M2"]
    end
```

---

## PHẦN 1: BÓC TÁCH CHI TIẾT "CHIẾC BẪY 3 SỐ" & TƯỚC ĐOẠT QUYỀN TỰ QUYẾT $k$

> **Nguyên lý thiết kế bất biến của Module M1:**
> * M1 là **Match 2 (Combo 2 số)**, tuyệt đối **không phải là Sniper** (Sniper là Module M4 Top 2).
> * Yêu cầu thiết kế gốc: **Số lượng số giao dịch mỗi ngày ($k$) phải do chính Champion tự quyết định** (thông qua phân vị `thr_pct` trong bộ Gene và phân phối xác suất 100 số của ngày hôm đó).
>   - Ngày thị trường biến động xấu, không tự tin $\implies k = 0$ (`NO_TRADE`).
>   - Ngày chỉ có 1 số thực sự vượt trội $\implies k = 1$.
>   - Ngày có 2, 4 hoặc 5 số đạt tiêu chuẩn $\implies k = 2, 4, 5$.
>   - **Chưa bao giờ có quy định fix cứng $k=3$, cũng không bao giờ ép M1 thành Sniper ($k=1$).**

Dữ liệu ghi nhận từ 29 ngày giao dịch thực tế gần nhất trong [`dinhso.db`](file:///h:/Other%20computers/My%20PC/Dinh%20so/dinhso.db) (`table_model_signals`):
* $k = 3$ số/ngày: **25 ngày (86.2%)**
* $k = 4$ số/ngày: **3 ngày (10.3%)**
* $k = 2$ số/ngày: **1 ngày (3.4%)**
* $k = 1$ số/ngày: **0 ngày (0%)**
* $k = 0$ số/ngày (`NO_TRADE`): **0 ngày (0%)**

Thực tế 29 ngày qua cho thấy Champion đã bị **tước đoạt hoàn toàn quyền tự quyết $k$**, biến thành cỗ máy gần như chỉ nhả đúng 3 số do chuỗi 4 bug sau:

### Bug 1.1: Bản chất giá trị `0.5746` vs `0.5031` và sự lệch pha toán học trong Confidence Gate
* **Tệp tin:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L332-L342) và [`cache/cio_confidence_thresholds.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/cio_confidence_thresholds.json#L10-L17).
* **Bản chất kỹ thuật đã xác minh:**
  1. **Con số `0.5746` KHÔNG PHẢI là Gene do Optuna học ra**:
     Trong cấu trúc Gene của Champion [`models_champion/MB_m1_match2_win_337_0392_m1_match2_threshold.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m1_match2_win_337_0392_m1_match2_threshold.json#L20-L24), trường `"p_abs_source": "cio_cache"` thể hiện rằng vào ngày **08/09/2026** (khi harvest champion), script [`candidate_harvester.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/candidate_harvester.py#L226) chỉ lưu lại một ảnh chụp (snapshot) giá trị đang có trong file cache lúc bấy giờ (`0.5746`). Trong bộ Gene của Optuna (`params`), **hoàn toàn không có tham số `p_abs`**.
  2. **Tại sao CIO Advisor lại tính ra `0.5031` (nay tính lại ra `0.5039`)?**:
     Thuật toán [`CIOConfidenceAdvisor`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/cio_confidence_advisor.py) quét các OOS audit log. Trong đó, mỗi dòng Allocate là **1 con số đơn lẻ** (Chi phí 23k, Hit nhận 80k).
     $$\text{Breakeven Win Rate (1 số)} = \frac{23,000}{68,000 + 23,000} \approx \mathbf{25.3\%}$$
     Vì xác suất thực nghiệm của các số lẻ quanh ngưỡng 0.50 có Win Rate đạt ~26.5% (> 25.3%), nên CIO Advisor tự động tính ra `p_abs = 0.5031` vì cho rằng Allocate từng số lẻ ở mức này đã có lãi kỳ vọng.
  3. **Sự lệch pha chết người:**
     Trong khi CIO Advisor tính `p_abs = 0.5031` dựa trên giả định Allocate **từng số đơn lẻ** (hòa vốn 25.3%), thì bộ ra số Live lại ép Allocate **chùm 3 số** (yêu cầu hòa vốn lên tới **86.25%**).
     Ngưỡng `0.5031` khiến ~55 con số dễ dàng lọt qua cửa ngõ sơ tuyển mỗi ngày, vô hiệu hóa hoàn toàn cơ chế bảo vệ vốn (`NO_TRADE`), ép mô hình phải vào lệnh mù quáng cả 29/29 ngày.

### Bug 1.2: Bẫy toán học "Double-Filtering" tước quyền tự quyết, ép ra đúng 3 số
* **Tệp tin:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L704) & [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L421-L456).
* **Bản chất kỹ thuật:**
  1. Tại `model_inference.py`, code tự ý cắt cụt phân phối bằng cách chỉ giữ lại các số có $p \ge 0.5031$:
     ```python
     proba_dict[model_key] = {
         num: float(p) for num, p in zip(current_numbers, preds) if float(p) >= p_abs
     }
     ```
     Vì xác suất dự báo phân bố quanh 0.50, số lượng số vượt qua 0.5031 luôn dao động từ **50 đến 60 số** (kiểm tra thực tế ngày 31/10 ghi nhận đúng `num_qualified = 55` số).
  2. Tại `db_persistence.py`, code lại tiếp tục tính phân vị trên tập con 55 số này:
     ```python
     threshold_val = float(np.percentile(probas_vals, thr_pct))  # thr_pct = 95
     ```
  3. **Hệ quả toán học:** Tính phân vị 95% trên một tập con đã bị lọc còn ~55 phần tử:
     $$\text{Số lượng số lọt qua} = 55 \times (100\% - 95\%) = 2.75 \approx \mathbf{3 \text{ số!}}$$
  * Lúc Train (`base_stream_trainer.py` L994), phân vị `thr_pct` được tính trên **đầy đủ 100 số**. 
  * Lúc Live, sự kết hợp giữa 2 tầng lọc đã biến một cơ chế phân vị động thành một phép chia cố định ra đúng 3 số.

### Bug 1.3: Xung đột cấu hình Root 95% đè bẹp Gene 98%
* **Tệp tin:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L199).
* **Bản chất kỹ thuật:**
  ```python
  raw_thr_pct = th_data.get("threshold_pct", th_data.get("thr_pct", th_data.get("best_gene", {}).get("thr_pct", 97)))
  ```
  File JSON lưu `"threshold_pct": 95.0` ở root, trong khi Optuna tìm ra `"best_gene": {"thr_pct": 98.0}`.
  Hàm `.get()` đọc trường root trước, bỏ qua hoàn toàn gene 98.0% (vốn được tối ưu để chỉ bắt 2% tinh hoa nhất trên 100 số $\approx 2$ số).

### Bug 1.4: Rào cản gán cứng `min_k = 2` triệt tiêu cửa ra 1 số và 0 số
* **Tệp tin:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L425-L432).
* **Bản chất kỹ thuật:**
  ```python
  gene_min_k = 1 if thr_pct >= 99 else 2
  min_k = max(1, gene_min_k)
  if not top_nums or len(top_nums) < min_k:
      qualified = [(n, p) for n, p in probas_items.items() if (valid_p_abs <= 0 or p >= valid_p_abs)]
      if len(qualified) >= min_k:
          top_nums = sorted(qualified, key=lambda x: x[1], reverse=True)[:min_k]
  ```
  Vì `thr_pct = 95` (< 99), code gán cứng `min_k = 2`. Nếu ngày hôm đó chỉ có duy nhất 1 số có xác suất cực cao vượt trội, fallback vẫn ép buộc bốc thêm số thứ 2. Khả năng ra 1 số duy nhất ($k=1$) bị khóa cứng 100%, vi phạm trực tiếp yêu cầu $k$ phải biến động linh hoạt theo độ tin cậy của Champion.

---

## PHẦN 2: LỖ HỔNG DỮ LIỆU & KIẾN TRÚC HỌC MÁY (DATA & ML LAYER)

### Bug 2.1: Rò rỉ thời gian tĩnh qua đặc trưng `year` (Temporal Leakage)
* **Vị trí:** Model Booster [`models_champion/MB_m1_match2_win_337_0392_m1_match2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m1_match2_win_337_0392_m1_match2.json).
* **Bản chất kỹ thuật:**
  Khảo sát cấu trúc cây quyết định của Champion M1 bằng `b.get_score(importance_type='gain')`, đặc trưng **`year` (năm)** có Gain = **16.4477** — đứng ở vị trí **#16 trong toàn bộ feature set** (xác nhận bằng thực nghiệm).
  Các cây quyết định cấp cao phân nhánh trực tiếp theo mốc thời gian: `year < 2021`, `year < 2024`...
* **Hậu quả thực tế:**
  Mô hình bị **học vẹt các chu kỳ lịch sử quá khứ**. Khi sang năm mới (2026), các nhánh rẽ theo năm cũ bị lệch phân phối hoàn toàn, biến các dự đoán OOS thành các phép thử ngẫu nhiên sai lệch.

### Bug 2.2: Méo mó nhãn mục tiêu (Multi-Hit Count bị ép thành Binary 0-1)
* **Vị trí:** [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L1120-L1140).
* **Bản chất kỹ thuật:**
  Trong giải Match Miền Bắc, Combo về 1 nháy được 80k, về 2 nháy được 160k, về 3 nháy được 240k. 
  Tại `prepare_data()` L522:
  ```python
  y = np.clip(y, 0, 1)   # ← ép Multi-Hit (0,1,2,3) thành Binary (0 hoặc 1)
  ```
  Thực tế `Match2Trainer` cũng dùng `y = (df[target_col] > 0).astype(int)`.
* **Hậu quả thực tế:**
  Mô hình xem việc nổ 1 nháy ngang bằng với nổ 3 nháy. Năng lực nhận diện các cụm số có mật độ xuất hiện cao (nổ kép/nổ tam) — yếu tố sống còn để bù đắp payout bất lợi của Match — bị loại bỏ hoàn toàn khỏi không gian tối ưu.

### Bug 2.3: Đứt gãy toàn bộ 5 chiều PCA lúc Live Inference
* **Vị trí:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L565-L586).
* **Bản chất kỹ thuật:**
  Mô hình được huấn luyện dựa trên 5 chiều PCA (`pca_dim_0` đến `pca_dim_4`). Khi chạy Live, code tìm file `*_pca_encoder.pkl`.
  Tuy nhiên, thư mục `models_champion/` hoàn toàn không có file `MB_m1_match2_win_337_0392_m1_match2_pca_encoder.pkl`.
* **Hậu quả thực tế:**
  Hệ thống kích hoạt khối bắt lỗi và gán:
  $$\text{pca\_dim\_0} = \dots = \text{pca\_dim\_4} = \mathbf{0.0}$$
  Mô hình thực tế bị "mù" 5 chiều đặc trưng không gian so với lúc huấn luyện và kiểm định trong phòng lab!

### Bug 2.4: Tê liệt mạng lưới Micro Models (Mất Hierarchical 2-Stage)
* **Vị trí:** [`src/strategy/trainers/hierarchical_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/hierarchical_trainer.py#L28-L48).
* **Bản chất kỹ thuật:**
  Kiến trúc chuẩn của M1 gồm 2 tầng: Stage 1 (Macro) và Stage 2 (Micro cho từng nhóm số). File mã nguồn cảnh báo rõ:
  > `# WARNING: Do NOT use this for saving champions! Use save_bundle() instead.`
  
  Nhưng pipeline đóng gói tự động lại chỉ lưu file `MB_m1_match2_win_337_0392_m1_match2.json` (chỉ là Macro booster). File bundle `.pkl` chứa toàn bộ Micro models không tồn tại.
* **Hậu quả thực tế:**
  Mô hình chạy live chỉ là Macro model đơn lẻ, mất hoàn toàn năng lực phân giải xác suất chi tiết cho từng nhóm số con.

### Bug 2.5: Data Leakage trong Optuna (X_val = X_test)
* **Vị trí:** [`src/strategy/auto_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/auto_trainer.py#L59).
* **Bản chất kỹ thuật:**
  ```python
  # auto_trainer.py L59 — ĐÂY LÀ BUG NGHIÊM TRỌNG
  X_val, y_val = X_test, y_test   # ← Dùng chung Test set làm Validation cho Optuna!
  ```
  Optuna tune siêu tham số bằng cách tối thiểu hóa `val_loss`. Khi `val = test`, Optuna **vô tình fit vào tập kiểm định** → siêu tham số được chọn là siêu tham số đã "nhìn thấy" test trước → Overfitting ẩn.
* **Hậu quả thực tế:**
  OOS metrics (Holdout, Backtest) trông tốt hơn thực tế. Champion được chọn dựa trên performance "giả" vì Optuna đã tối ưu cho test set. Live performance thấp hơn nhiều so với các con số báo cáo trong `holdout_results.json`.

---

## PHẦN 3: LỖ HỔNG ĐÓNG GÓI, KIỂM ĐỊNH & MLOPS (GOVERNANCE LAYER)

### Bug 3.1: Hàm `load_verification_model` coi file JSON model là "Invalid Dict"
* **Vị trí:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py#L122-L126).
* **Bản chất kỹ thuật:**
  ```python
  elif cand_file.endswith(".json"):
      with open(cand_file, "r", encoding="utf-8") as jf:
          jdata = json.load(jf)
      if isinstance(jdata, dict):
          loaded_model = None  # Raw dict không được coi là valid predict model!
  ```
  XGBoost lưu booster chính là file `.json` (khi `json.load` sẽ ra một `dict` chứa schema cây). Code kiểm định tưởng đây là file metadata JSON nên **gán `loaded_model = None`**!
* **Hậu quả thực tế:**
  Quy trình `VERIFICATION_MODE` (Stage 8) tự động từ chối và làm tê liệt kiểm định cho mọi Champion XGBoost lưu định dạng JSON.

### Bug 3.2: Phân mảnh chân lý (Split-Brain) giữa Leaderboard và Engine
* **Vị trí:** [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py#L3178-L3250) & [`src/mlops/model_registry.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/model_registry.py).
* **Bản chất kỹ thuật:**
  `ModelRegistry` chọn Champion thi đấu theo chuẩn an toàn `is_model_audit_safe` + Sandbox PnL. 
  Trong khi `dinhso_engine.py` lại chọn Champion theo điểm PRUDEX trong `cache/holdout_results.json` mà không qua audit gate.
* **Hậu quả thực tế:**
  Một model bị cách ly (Quarantined) vì âm vốn nặng nề vẫn có thể hiển thị là "Active" trên giao diện Leaderboard nếu nó từng có điểm PRUDEX cao trong quá khứ.

### Bug 3.3: Rò rỉ tín hiệu sang Champion Dự Bị (Reserve Signal Leak)
* **Vị trí:** [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py#L3242-L3291).
* **Bản chất kỹ thuật:**
  Truy vấn tìm số dự đoán trong `ModelSignal` gộp theo `model_name = s_key` (ví dụ `m1_match2`). Do đó, cả Active Champion lẫn các Reserve Champions cùng stream đều nhận chung một tập số.
* **Hậu quả thực tế:**
  Reserve Champion hiển thị số Allocate như thể đang phát lệnh ra thị trường, vi phạm nghiêm trọng nguyên tắc Reserve chỉ quan sát và không được cấp vốn.

### Bug 3.4: B3 Circuit Breaker "Bấm Còi Nhưng Không Phanh"
* **Vị trí:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py#L534-L537).
* **Bản chất kỹ thuật:**
  ```python
  # ml_inference_runner.py L534 — B3 kích hoạt nhưng KHÔNG ngắt pipeline!
  if b3_status == "TRIPPED":
      print(f"[B3] Circuit breaker TRIPPED for {model_key}!")
      # ← THIẾU: return {} hoặc raise CircuitBreakerTripped
      # Pipeline tiếp tục chạy bình thường dưới đây...
  ```
  B3 (`b3_circuit_breaker.py`) chính xác phát hiện chuỗi thua liên tiếp và cập nhật trạng thái `TRIPPED`. Nhưng caller tại `ml_inference_runner.py` chỉ `print()` cảnh báo, **không có `return` hay exception** → pipeline tiếp tục tạo ra tín hiệu giao dịch như bình thường.
* **Hậu quả thực tế:**
  Toàn bộ cơ chế bảo vệ vốn của B3 Circuit Breaker bị vô hiệu hóa hoàn toàn. Ngay cả khi mô hình đang thua 10 ngày liên tiếp, hệ thống vẫn tiếp tục đặt lệnh và bào mòn tài khoản.

### Bug 3.5: Pipeline Calibration Inversion (B2 Calibrator bị đặt sai thứ tự)
* **Vị trí:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py#L310-L720).
* **Bản chất kỹ thuật:**
  Thứ tự thực thi trong pipeline:
  1. `resolve_p_abs()` → trả về `p_abs = 0.5031` (dựa trên raw proba)
  2. `B2_Calibrator.transform(raw_proba)` → hiệu chỉnh xác suất (Platt Scaling / Isotonic)
  3. Lọc số bằng `p_abs = 0.5031` áp dụng lên calibrated proba
  
  **Vấn đề:** `p_abs` được tính toán và cached từ **raw proba** (bước 1), nhưng lại dùng để lọc **calibrated proba** (bước 3). Phân phối raw vs calibrated khác nhau đáng kể → ngưỡng lọc bị lệch pha.
* **Hậu quả thực tế:**
  B2 Calibrator điều chỉnh xác suất (ví dụ: raw 0.52 → calibrated 0.58) nhưng ngưỡng `p_abs = 0.5031` vẫn áp theo raw → không phản ánh đúng "độ tin cậy sau hiệu chỉnh".

### GAP 3.6: Open-Loop MLOps — Không có Trigger Retrain Tự Động
* **Vị trí:** [`src/mlops/autonomous_pipeline.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/autonomous_pipeline.py).
* **Bản chất kỹ thuật:**
  `AutonomousPipelineOrchestrator` định nghĩa 8 stage (Data Validation → Feature Engineering → Training → ... → Verification). Nhưng **không có stage nào** kiểm tra performance decay của Champion đang chạy live và kích hoạt retrain khi phát hiện suy thoái.
  Pipeline chỉ chạy khi được gọi thủ công hoặc theo lịch cứng (nếu có scheduler), không phản ứng với tín hiệu thị trường.
* **Hậu quả thực tế:**
  Champion hiện tại (sinh từ 08/09/2026) không được retrain suốt 60+ ngày mặc dù Win Rate thực tế chỉ ~30%. Hệ thống mù quáng tiếp tục phát tín hiệu từ một model lỗi thời.

---

## PHẦN 4B: LỖ HỔNG NHẬN DIỆN REGIME SHIFT & MATRIX VECTOR

> [!CAUTION]
> **Đây là nhóm bug có hậu quả cộng hưởng nguy hiểm nhất**: tất cả 3 hệ thống "mắt" của Champion (PCA, Regime, B1-HMM) đều TÊ LIỆT đồng thời, biến M1 thành mô hình "mù" hoàn toàn với trạng thái thị trường hiện tại.

### Bug 4B.1: Regime Vector hoàn toàn chết — 16 chiều bị gán 0.0 (77 ngày)
* **Vị trí:** [`cache/regime_stats_12d_MB.parquet`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/regime_stats_12d_MB.parquet) & [`src/strategy/feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/feature_engineer.py#L715-L760).
* **Bằng chứng thực nghiệm (xác nhận bằng Python script):**
  ```
  cache/regime_stats_12d_MB.parquet:
    max_date = 2026-08-21   ← Chết từ 77 ngày trước!
    last_modified = 2026-09-15
  ```
* **Bản chất kỹ thuật & Điểm gãy công đoạn (Pipeline Breakpoint):**
  1. **Script thực sự tạo file parquet bị bỏ quên:** Trong Sprint 49 (ngày 21/08/2026), script [`src/scripts/build_regime_stats_cache.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/build_regime_stats_cache.py) được tạo để trích xuất 16-D Market Regime Vectors cho 10 năm lịch sử và lưu vào `cache/regime_stats_12d_MB.parquet`. Script này chỉ được chạy tay đúng **một lần duy nhất** vào ngày 21/08/2026 để phục vụ đợt train lúc bấy giờ.
  2. **Gọi nhầm script trong Orchestrator hàng ngày:** Tại [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py#L129):
     ```python
     # BƯỚC 4.8: B1 Regime Radar (Phân tích bối cảnh vĩ mô HMM)
     run_subprocess(f'"{sys.executable}" -m src.scripts.run_b1_radar', "b1_regime_radar", process_tracker)
     ```
     Nhưng [`src/scripts/run_b1_radar.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/run_b1_radar.py) chỉ chạy mô hình Gaussian Mixture HMM để xuất ra một file JSON báo trạng thái thị trường (`cache/b1_regime_radar_cache.json`) phục vụ hiển thị Dashboard UI. **Nó hoàn toàn KHÔNG CÓ CODE tính toán hoặc ghi vào file `cache/regime_stats_12d_MB.parquet`!**
  3. **Hậu quả gãy mắt xích:** Vì không ai gọi `build_regime_stats_cache.py` hay cập nhật parquet này mỗi ngày, dữ liệu dừng vĩnh viễn ở ngày 21/08/2026.
* **Hậu quả thực tế khi chạy Live:**
  `feature_engineer.py` merge 16 chiều `regime_dim_0` đến `regime_dim_15` vào feature matrix từ parquet này. Khi ngày hiện tại (tháng 9, 10, 11/2026) không có trong parquet, tất cả 16 chiều đều bị `NaN → fillna(0.0)`.
  Mô hình nhận tín hiệu rỗng hoàn toàn trong khi thị trường thực tế đang ở một pha phân phối hoàn toàn khác. Ở mô hình Combo 2 (`m2_combo2`), `regime_dim_0` chính là đặc trưng đứng **Top 1 Gain toàn bộ booster**, khiến mô hình này hoàn toàn mất phương hướng!

### GAP 4B.2: B1_RegimeRadar (HMM) bị bỏ hoang ngoài Pipeline Chính
* **Vị trí:** [`src/strategy/b1_regime_radar.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/b1_regime_radar.py) & [`src/scripts/run_b1_radar.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/run_b1_radar.py).
* **Bản chất kỹ thuật:**
  `B1_RegimeRadar` sử dụng Gaussian Mixture HMM để nhận diện 4 trạng thái thị trường (Trend UP/DOWN, Range, Chaos). File `run_b1_radar.py` là script chạy tay duy nhất gọi đến module này.
  Kiểm tra `dinhso_engine.py` và `ml_inference_runner.py` đều **không import và không gọi** `B1_RegimeRadar`.
* **Hậu quả thực tế:**
  Toàn bộ cơ chế nhận diện Regime Shift bằng HMM — được thiết kế để cập nhật `regime_stats_12d_MB.parquet` — **chưa bao giờ được tích hợp vào vòng lặp inference hàng ngày**. Đây là lý do parquet bị "chết" từ 21/08/2026.

### GAP 4B.3: M1 không có Drift Sentinel (Chỉ m4_top2 có)
* **Vị trí:** [`src/strategy/top2_sniper_drift_sentinel.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/top2_sniper_drift_sentinel.py) & [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py#L1265-L1266).
* **Bản chất kỹ thuật:**
  `Top2SniperDriftSentinel` sử dụng SPRT (Sequential Probability Ratio Test) để phát hiện khi phân phối xác suất output của model thay đổi đột ngột (concept drift). Trong `dinhso_engine.py` tại L1265-1266 và L3953-3954, Drift Sentinel **chỉ được khởi tạo cho `m4_top2`**.
  M1 (`m1_match2`) không có Drift Sentinel tương đương.
* **Hậu quả thực tế:**
  M1 không có cơ chế gác thống kê nào để tự phát hiện khi output của nó bị drift. Mô hình có thể tiếp tục hoạt động sai trong nhiều tuần mà không có cảnh báo tự động nào được phát ra.

---

## PHẦN 4: LỖ HỔNG QUẢN TRỊ RỦI RO & BẪY TOÁN HỌC PAYOUT

### Bug 4.1: Bẫy Payout ngược $6.27 : 1$ phá hủy tài khoản
* **Vị trí:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L455).
* **Bản chất toán học:**
  Allocate 3 số Match 2 (Combo 5 điểm/số, 23,000 đ/điểm = 115,000 đ/số):
  - Chi phí Allocate mỗi ngày: $3 \times 115,000 = \mathbf{345,000 \text{ đ}}$.
  - **Trường hợp Hit 1 số:** Nhận $5 \times 80,000 = 400,000 \text{ đ} \implies$ **Lãi ròng: $+55,000 \text{ đ}$**.
  - **Trường hợp Trượt cả 3 số:** **Mất trắng: $-345,000 \text{ đ}$**.
  - Tỷ lệ Rủi ro / Lợi nhuận (Risk-to-Reward Ratio):
    $$\text{RRR} = \frac{345,000}{55,000} = \mathbf{6.27 : 1}$$
* **Hậu quả tàn khốc:**
  Để hòa vốn khi Allocate 3 số mỗi ngày với tỷ lệ này:
  $$\text{Breakeven Win Rate} = \frac{6.27}{6.27 + 1} = \mathbf{86.25\%}$$
  Trong thực tế, mô hình ML chỉ đạt Win Rate khoảng $28\% - 33\%$.
  Do đó: **Hệ thống thắng 6 ngày liên tiếp ($+330,000 \text{ đ}$), chỉ cần thua 1 ngày duy nhất ($-345,000 \text{ đ}$) là âm vốn sạch sẽ!** Đây là lý do cốt lõi khiến tài khoản bị bào mòn và cháy vốn cực nhanh.

### Bug 4.2: Trọng số Champion bị đóng băng 60 ngày (Thiếu Continual Learning)
* **Vị trí:** MLOps Auto-Train Cycle.
* **Bản chất kỹ thuật:**
  Champion M1 hiện tại được sinh ra từ ngày **08/09/2026** và không được tái huấn luyện (Retrain) trong suốt 2 tháng qua.
  Hệ thống thiếu cơ chế Online Learning, Weight Decay hoặc Dynamic Retraining Window.
* **Hậu quả thực tế:**
  Thị trường Match dịch chuyển pha liên tục (Regime Shift). Mô hình tiếp tục phát tín hiệu theo quy luật của tháng 8 vào thị trường tháng 10-11, dẫn đến tỷ lệ trượt dốc không phanh.

---

## PHẦN 5: PHÂN TÍCH PHÁP Y ĐỘC QUYỀN VỀ MODULE M2 (VLTK, BÁT TỰ & CYCLICAL STREAM)

Module M2 là trụ cột **VLTK Personal / Astrological / Cyclical Stream**, được thiết kế để khai phá các chu kỳ thiên văn, Bát Tự (Bazi), Kỳ Môn Độn Giáp (Qimen), Mai Hoa Dịch Số và Mệnh VLTK cá nhân kết hợp cùng máy học XGBoost. Hai mô hình thi đấu Live gồm:
1. **`m2_match2`** (Champion `MB_m2_match2_win_15_0129_m2_match2`) — Luồng Allocate Combo 2 số.
2. **`m2_combo2`** (Champion `MB_m2_combo2_win_1410_0318_m2_combo2`) — Luồng Allocate Combo 2.

> [!CAUTION]
> **Kết luận pháp y M2:** Module M2 hiện đang ở trạng thái **TỬ VONG KỸ THUẬT (Technical Brain Death)**. Cả hai mô hình của M2 hoàn toàn KHÔNG CÒN phản ứng với dữ liệu thị trường thực tế mà bị kẹt trong một **"Hố Đen Hấp Dẫn Tĩnh" (Static Attractor State)** do chuỗi 8 điểm gãy tử huyệt sau:

### Bug M2-1 (P0 Critical): Dữ liệu VLTK bị đứt xích 143 ngày (từ 17/06/2026)
* **Vị trí:** [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py#L3100-L3300) & [`docs/data/table_user_vltk_signals.parquet`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/data/table_user_vltk_signals.parquet).
* **Bản chất kỹ thuật & Điểm gãy công đoạn (Broken Pipeline Stage):**
  ```mermaid
  flowchart LR
      A["18:40 bulk_scrape<br/>(Cào Match nạp DailyDraw)"] -->|✅ Chạy tốt| B["DailyDraw DB<br/>(Đầy đủ kết quả đến nay)"]
      B -.->|❌ GÃY MẮT XÍCH:<br/>Thiếu Settlement Updater| C["table_user_vltk_signals<br/>(26,085 dòng hit_count = -1)"]
      C -->|Dump mù quáng| D["export_to_parquet.py"]
      D --> E["table_user_vltk_signals.parquet<br/>(20 đặc trưng = 0.0)"]
  ```
  1. **Thiết kế "Sinh trước 11 năm" (Pre-generation Design):**
     * Ngày 17/06/2026, script [`src/scripts/backfill_vltk_signals.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/backfill_vltk_signals.py) được chạy thủ công để sinh dữ liệu lịch sử từ 2016 đến tận 2027 (293,235 dòng) dựa trên bảng thiên văn `RegionalAstroCache`.
     * Tại thời điểm đó, kết quả quay thưởng Match (`DailyDraw`) chỉ mới có đến ngày **17/06/2026**.
     * Với tất cả các ngày trong tương lai (từ 18/06/2026 đến 07/11/2026), biến `actual_2d = None`, nên code gán:
       ```python
       hit_count = sum(actual_2d.count(num) for num in sig_list) if actual_2d is not None else -1
       ```
       Do đó, toàn bộ **26,085 dòng dữ liệu từ 18/06/2026 đến 07/11/2026** đều bị gắn nhãn mặc định là **`-1`**.
  2. **Gãy mắt xích trong chu trình tự động hóa hàng ngày (Orchestration Break):**
     * Nhìn vào quy trình hàng ngày trong [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py#L85-L95):
       - **Bước 1 (18:40):** Chạy `bulk_scrape` cào kết quả Match mới $\to$ Nạp vào bảng `DailyDraw`.
       - **Bước 2 (18:45):** Chạy `astro_aggregator` cào thiên văn $\to$ Nạp vào `RegionalAstroCache`.
       - **Bước 3 (18:50):** Chạy `export_to_parquet.py` $\to$ **DUMP TRỰC TIẾP TỪ SQLITE RA PARQUET (`docs/data/table_user_vltk_signals.parquet`)**.
       - **Bước 4 & 5 (19:00):** Chạy `ml_inference_runner.py` $\to$ Đọc `table_user_vltk_signals.parquet`.
     * **ĐIỂM GÃY CỐT TỬ (THE MISSING STEP):**
       - Giữa **Bước 1** (nạp kết quả `DailyDraw` mới) và **Bước 3** (export ra parquet), **HOÀN TOÀN THIẾU MỘT CÔNG ĐOẠN: ĐỐI SOÁT & CẬP NHẬT `hit_count` CHO VLTK!**
       - Các kỹ sư khi thiết kế `orchestrator.py` đã **ngộ nhận** rằng bảng `table_user_vltk_signals` trong SQLite đã tự động có `hit_count`.
       - Nhưng trên thực tế: Sau khi có kết quả Match mới mỗi tối, **không có bất kỳ hàm nào, không có scheduler nào** đối soát lại kết quả Match của ngày hôm đó với danh sách tín hiệu VLTK để update lại cột `hit_count` từ `-1` thành số nháy Hit thực tế (`0, 1, 2, 3...`)!
       - Script [`src/scripts/export_to_parquet.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/export_to_parquet.py#L30) chỉ làm việc cơ học:
         ```python
         df = pd.read_sql_query("SELECT * FROM table_user_vltk_signals", conn)
         df.to_parquet(output_path, engine='pyarrow', index=False)
         ```
         Nó cứ thế dump nguyên vẹn 26,085 dòng mang `hit_count = -1` ra parquet mỗi ngày!
* **Hậu quả thực tế khi chạy Live:**
  File parquet dùng cho Feature Engineering bị "đóng băng vĩnh viễn" vào ngày 17/06/2026. Trong suốt gần 5 tháng qua, Feature Engineer tính toán các đặc trưng `_hit_rate_3d`:
  ```python
  # feature_engineer.py L622
  val = user_vltk_dict.get(past_date, {}).get(f"{m2_key}_hit_count", 0)
  hits += val if val > 0 else 0
  row[f"{m2_key}_hit_rate_3d"] = hits
  ```
  Vì `val = -1`, điều kiện `val if val > 0 else 0` **luôn luôn trả về 0.0**. Toàn bộ 20 đặc trưng phong thủy sống đều bị triệt tiêu thành 0.

### Bug M2-2 (P0 Critical): Cây quyết định sụp đổ >50% splits vào 0.0 $\implies$ Hố Đen Hấp Dẫn Tĩnh (Dàn số đuôi 4)
* **Vị trí:** [`models_champion/MB_m2_match2_win_15_0129_m2_match2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m2_match2_win_15_0129_m2_match2.json).
* **Bằng chứng thực nghiệm (Bóc tách 100 cây quyết định của m2_match2):**
  ```
  TẦN SUẤT SPLITS TRÊN 100 CÂY CỦA M2_MATCH2:
  ┌──────────────────────────────────────────────┬───────────────┬──────────────────────────────┐
  │ Đặc trưng (Feature)                          │ Số lần Split  │ Giá trị thực tế khi chạy Live│
  ├──────────────────────────────────────────────┼───────────────┼──────────────────────────────┤
  │ pca_dim_4                                    │ 72 lần (Top 1)│ 🔴 BỊ ÉP = 0.0 (Mất encoder) │
  │ tail_freq_7                                  │ 57 lần        │ Tĩnh / Thống kê cơ bản       │
  │ freq_30                                      │ 52 lần        │ Thống kê cơ bản              │
  │ trending_score                               │ 45 lần        │ Thống kê cơ bản              │
  │ head_freq_7                                  │ 40 lần        │ Thống kê cơ bản              │
  │ pca_dim_3                                    │ 32 lần        │ 🔴 BỊ ÉP = 0.0 (Mất encoder) │
  │ tail                                         │ 26 lần        │ Chạm Đuôi (Categorical)      │
  │ mt_duoi_8                                    │ 23 lần        │ Thống kê Miền Trung          │
  │ year                                         │ 19 lần        │ 🔴 RÒ RỈ THỜI GIAN TĨNH      │
  │ regime_dim_0                                 │ 13 lần        │ 🔴 BỊ ÉP = 0.0 (Parquet chết)│
  │ m2_071f337bdebd6ee8_QM-Personal_hit_rate_3d  │ 12 lần        │ 🔴 BỊ ÉP = 0.0 (Dữ liệu chết)│
  │ regime_dim_3                                 │ 10 lần        │ 🔴 BỊ ÉP = 0.0 (Parquet chết)│
  │ m2_134a4cdb3175ccf1_BZ-Personal_hit_rate_3d  │ 10 lần        │ 🔴 BỊ ÉP = 0.0 (Dữ liệu chết)│
  │ pca_dim_0                                    │ 10 lần        │ 🔴 BỊ ÉP = 0.0 (Mất encoder) │
  └──────────────────────────────────────────────┴───────────────┴──────────────────────────────┘
  ```
* **Bản chất hiện tượng Hố Đen Hấp Dẫn Tĩnh:**
  1. Hơn **150 lượt phân nhánh (chiếm >50% cấu trúc logic của mô hình)** được kích hoạt bởi các biến bị gán cứng bằng `0.0`.
  2. Khi một cây quyết định gặp điều kiện `feature <= threshold` mà giá trị đầu vào luôn luôn là `0.0`, tất cả 100 cây đều rơi vào **cùng một nhánh rẽ mặc định (Default Paths)**.
  3. Sự biến thiên duy nhất còn lại nằm ở các đặc trưng tĩnh như `tail` (đuôi), `head` (đầu). Trong đó, đuôi `4` có hệ số tương quan dương từ dữ liệu quá khứ.
  4. Khi các nhánh động bị tê liệt, mô hình rơi vào trạng thái **Hố Đen Hấp Dẫn Tĩnh (Static Attractor)**: Ngày nào điểm số của các số đuôi 4 cũng xếp hạng cao nhất một cách giả tạo (`04, 14, 34, 44, 74, 94`)!

### Bug M2-3 (P0 Critical): Nghịch lý huấn luyện — Tiêm trọng số Bát Tự cho M1 nhưng bỏ rơi M2
* **Vị trí:** [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L970-L980).
* **Bản chất kỹ thuật:**
  ```python
  # L970 base_stream_trainer.py
  if self.module_name == "m1":
      try:
          fw = np.ones(X_tr.shape[1])
          for i, col in enumerate(X_tr.columns):
              c = col.lower()
              if "gan" in c or "nhip" in c or "bazi" in c or "shadow" in c or "qimen" in c:
                  fw[i] = 10.0
          inner_fit_kwargs["feature_weights"] = fw
      except Exception:
          pass
  ```
* **Điểm vô lý cực độ:**
  * Module **M1** (vốn là module Thống kê Thuần túy) lại được tiêm trọng số `feature_weights = 10.0` cho các cột `bazi` và `qimen`.
  * Trong khi đó, Module **M2** (vốn được xây dựng chuyên biệt cho Bát Tự, Kỳ Môn và VLTK) lại **HOÀN TOÀN KHÔNG CÓ TRỌNG SỐ ĐẶC TRƯNG**.
  * Hậu quả: Khi chạy Optuna tìm Champion cho M2, thuật toán cây XGBoost không được định hướng vào các đặc trưng Bát Tự / Kỳ Môn. Thay vào đó, nó tìm ra đường tắt (Shortcut Learning) bằng cách bám vào biến rò rỉ `year` (Gain = 23.37, Rank #5) và các chiều PCA ảo để tối đa hóa điểm số phòng lab!

### Bug M2-4 (P0 Critical): Rò rỉ thời gian tĩnh biến `year` trong M2
* **Vị trí:** [`models_champion/MB_m2_match2_win_15_0129_m2_match2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m2_match2_win_15_0129_m2_match2.json) & [`models_champion/MB_m2_combo2_win_1410_0318_m2_combo2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m2_combo2_win_1410_0318_m2_combo2.json).
* **Bản chất kỹ thuật:**
  * Trong `m2_match2`: đặc trưng `year` chiếm Rank #5 Gain toàn booster với **Gain = 23.3748** (vượt qua cả `freq_30` và `trending_score`).
  * Trong `m2_combo2`: đặc trưng `year` có **Gain = 17.3932**.
* **Hậu quả thực tế:**
  Cây quyết định phân nhánh dựa trên các ngưỡng năm trong quá khứ (`year <= 2021`, `year <= 2024`). Khi chạy Live năm 2026, toàn bộ cây rơi vào nhánh ngoại suy chưa từng được kiểm chứng, dẫn đến phân phối dự báo bị méo mó.

### Bug M2-5 (P0 Critical): Mất file `*_pca_encoder.pkl` của M2
* **Vị trí:** Thư mục [`models_champion/`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/).
* **Bản chất kỹ thuật:**
  Không tìm thấy bất kỳ file `MB_m2_match2_*_pca_encoder.pkl` hay `MB_m2_combo2_*_pca_encoder.pkl` nào trong thư mục Champion. Khi suy luận Live, `model_inference.py` bắt buộc phải gán toàn bộ 5 chiều `pca_dim_0..4` bằng 0.0.
* **Hậu quả thực tế:**
  Trong khi `pca_dim_4` đứng đầu danh sách phân nhánh của `m2_match2` (72 splits), toàn bộ các nút này đều nhận giá trị 0.0, triệt tiêu khả năng dự báo của mô hình.

### Bug M2-6 (P0 Critical): Parquet Regime Stats chết 77 ngày (Ảnh hưởng kép M1 & M2)
* **Vị trí:** [`cache/regime_stats_12d_MB.parquet`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/regime_stats_12d_MB.parquet).
* **Bản chất kỹ thuật:**
  Dữ liệu dừng tại ngày 21/08/2026 khiến 16 chiều `regime_dim_0..15` bị gán 0.0.
  Đặc biệt nghiêm trọng với `m2_combo2`: `regime_dim_0` là đặc trưng có **Gain cao nhất (Rank #1 Gain)** trong toàn bộ mô hình Combo 2. Khi biến này bị ép về 0.0, mô hình Combo 2 mất hoàn toàn trụ cột định hướng.

### Bug M2-7 (P0 Critical): Bẫy Allocate 2 số cố định ở `m2_match2` (34/35 ngày ra đúng 2 số)
* **Vị trí:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L425).
* **Bản chất kỹ thuật:**
  ```python
  gene_min_k = 1 if thr_pct >= 99 else 2
  min_k = max(1, gene_min_k)
  ```
  Champion M2 có `thr_pct = 95.0` (< 99) $\implies$ Luôn luôn áp đặt `min_k = 2`.
  Trong 35 ngày giao dịch thực tế: có tới **34 ngày (97.1%) mô hình bị ép Allocate đúng 2 số**!
* **Toán học Payout tàn phá tài khoản:**
  - Allocate 2 số (2 điểm = 46k vốn).
  - Hit 1 số: nhận 80k $\implies$ Lãi $+34k$.
  - Trượt cả 2: Mất trắng $-46k$.
  - Tỷ lệ Rủi ro / Lợi nhuận (Risk-to-Reward Ratio) = $46 / 34 = \mathbf{1.35 : 1}$.
  - **Điểm hòa vốn bắt buộc:** $\frac{1.35}{1.35 + 1} = \mathbf{57.45\%}$.
  - Trong thực tế 35 ngày qua: Thắng 13, Thua 20 $\implies$ Win Rate chỉ đạt **$39.39\% \ll 57.45\%$**.
  - Mô hình chắc chắn cháy tài khoản theo thời gian vì tỷ lệ thắng thực tế không bao giờ bù đắp được chi phí Allocate 2 số cố định.

### Bug M2-8 (P0 Critical): Tê liệt lâm sàng ở `m2_combo2` (Đóng băng 63.8% ngày, Win Rate 5.88%)
* **Vị trí:** [`cache/cio_confidence_thresholds.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/cio_confidence_thresholds.json#L19).
* **Bản chất kỹ thuật:**
  `m2_combo2` bị CIO cache gán ngưỡng bất khả thi `p_abs = 0.5881`.
  Trong khi đó, xác suất lớn nhất mà mô hình Combo 2 đạt được khi chạy Live chỉ dao động trong khoảng $0.528 - 0.552$.
* **Hậu quả thực tế:**
  Vì $P_{\max} < 0.5881$, mô hình bị kích hoạt trạng thái **`NO_TRADE` trong suốt 30/47 ngày (63.8%)**.
  Trong 17 ngày hiếm hoi lọt qua cửa: **Thua 16 ngày, chỉ thắng đúng 1 ngày duy nhất (Win Rate 5.88%)**!

---

## PHẦN 6: ĐIỂM GÃY TỬ HUYỆT CÁC PHÂN HỆ VỆ TINH (M3, M4, ALLOCATOR & PORTFOLIO)

### 6.1. Module M3 (Autoregressive VLTK Stream): Win Rate 12.1% do mất tín hiệu sống
* **Bug M3-1 (P0): Dữ liệu VLTK Autoregressive đóng băng từ 15/06/2026:**
  Module M3 hoạt động dựa trên cơ chế phản hồi tự hồi quy từ tín hiệu Top của ngày hôm trước (Top D-1 Feedback). Do `table_user_vltk_signals` bị đứt xích, ma trận tín hiệu đầu vào của M3 hoàn toàn rỗng. Thực chiến 33 ngày gần nhất chỉ thắng 4 ngày (Win Rate 12.1%), kéo tụt PnL toàn hệ thống.
* **Bug M3-2 (P1): Markov Transition Matrix không được cập nhật online:**
  Ma trận chuyển trạng thái Markov của M3 bị cố định từ thời điểm train ban đầu, không thích ứng với pha phân phối mới của năm 2026.

### 6.2. Module M4 (Meta-Evolution Stream): Bẫy xác suất ảo Noisy-OR 99.95%
* **Bug M4-1 (P0): Noisy-OR bẫy xác suất ảo 99.95%, thua 28/28 ngày liên tiếp:**
  Mô hình M4 gộp xác suất của các stream thành phần theo công thức:
  $$P_{\text{Noisy-OR}} = 1 - \prod_{i=1}^{M} (1 - p_i)$$
  Vì các stream thành phần đều dính bug và bị tương quan cao, công thức độc lập này đã thổi phồng xác suất dự báo lên mức phi thực tế ($99.95\%$). Kết quả thực chiến: **Thua trắng 28/28 ngày liên tiếp**, gây thiệt hại nặng nề cho vốn đầu tư.
* **Bug M4-2 (P1): Module M4 ép cứng Sniper ($k=1$) thiếu bộ cân bằng phân vị động:**
  M4 là Sniper duy nhất trong hệ thống nhưng không có bộ dynamic thresholding theo độ biến động của thị trường.

### 6.3. A_Allocator 2.0 (Bộ Chỉ Huy Swarm): Đóng băng 35/35 ngày `NO_TRADE`
* **Bug ALLOC-1 (P0): Consensus Matrix nhận vector rác $\implies$ Tê liệt lâm sàng 35/35 ngày:**
  Trong [`src/strategy/a_allocator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/a_allocator.py) và [`src/strategy/swarm_consensus_matrix.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/swarm_consensus_matrix.py), bộ chỉ huy Swarm tổng hợp tín hiệu từ 15 Champions qua tensor 100-D. Khi các stream thành phần (M1, M2, M3) bị lỗi vector 0.0 hoặc bị lọc cụt bởi các ngưỡng $p\_abs$ ảo, ma trận đồng thuận rơi vào vùng suy biến (Degenerate State).
  Kết quả thực tế trong `dinhso.db`: **35/35 ngày liên tiếp gần nhất, A_Allocator 2.0 ra lệnh `NO_TRADE`**, hoàn toàn từ bỏ vai trò chỉ huy phân bổ vốn!
* **Bug ALLOC-2 (P0): Bộ giải tổ hợp `combinatorial_portfolio_engine.py` bị nhiễm độc:**
  Khi hiếm hoi nhận được tín hiệu, bộ giải danh mục lại nạp các con số méo mó từ M2 (dàn số đuôi 4 lặp lại do Hố đen hấp dẫn), làm sai lệch hoàn toàn biên độ phương sai tối ưu của Markowitz.

### 6.4. Portfolio Layer (PA3): Lây nhiễm chéo số `14` từ M2
* **Bug PORT-1 (P1): Danh mục PA3 bị lây nhiễm chéo số `14` từ M2:**
  Thuật toán ghép danh mục đa chiến lược PA3 tự động gom các số có điểm cao nhất giữa các stream. Do M2 liên tục nhả số `14` vì hố đen hấp dẫn tĩnh, PA3 đã tự động đưa con số này vào danh mục Allocate tổ hợp trong hàng chục ngày liên tiếp, chịu chung số phận thua lỗ.
* **Bug PORT-2 (P1): Kelly Sizing Engine tính toán Sharpe ảo:**
  Hàm cấp đòn bẩy Kelly sử dụng Sharpe ratio được tính từ tập Holdout có chứa Data Leakage (Bug 2.5: Optuna $X\_val = X\_test$), khiến hệ thống cấp hạn mức đòn bẩy quá cao so với rủi ro thực tế.

---

## PHẦN 7: BẢNG TỔNG HỢP MA TRẬN 36 LỖ HỔNG & BUG TOÀN HỆ THỐNG

| STT | Phân Hệ | Khâu | Mã | Tên Lỗ Hổng / Bug | File Mã Nguồn | Mức Độ |
| :---: | :---: | :--- | :---: | :--- | :--- | :---: |
| 1 | **M1** | Suy Luận | BUG | Lệch pha Confidence Gate (CIO đè 0.5031, diệt NO_TRADE) | `model_inference.py` (L339) | 🔴 P0 |
| 2 | **M1** | Suy Luận | BUG | Double-Filtering tước quyền tự quyết $k$, ép ra đúng 3 số | `db_persistence.py` (L421) | 🔴 P0 |
| 3 | **M1** | Quản Trị Vốn | BREAK | Bẫy Payout ngược $6.27:1$ làm cháy vốn khi Allocate chùm ép buộc | `db_persistence.py` (L455) | 🔴 P0 |
| 4 | **M1** | MLOps | BUG | Coi file JSON model là dict rác $\implies$ None | `ml_inference_runner.py` (L125) | 🔴 P0 |
| 5 | **M1** | Vector | BUG | Thiếu `_pca_encoder.pkl`, 5 chiều PCA = 0 | `model_inference.py` (L586) | 🔴 P0 |
| 6 | **M1** | Dữ Liệu | BREAK | Rò rỉ biến thời gian tĩnh `year` (Gain=16.45) | Booster JSON (#89) | 🔴 P0 |
| 7 | **M1** | Kiến Trúc | BREAK | Mất file bundle `.pkl`, tê liệt Micro Models | `hierarchical_trainer.py` | 🔴 P0 |
| 8 | **M1** | Shift Detection | BUG | Regime parquet CHẾT 77 ngày (max=2026-08-21) | `regime_stats_12d_MB.parquet` | 🔴 P0 |
| 9 | **M1** | MLOps | BUG | B3 Circuit Breaker bấm còi nhưng không phanh | `ml_inference_runner.py` (L534) | 🔴 P0 |
| 10 | **M1** | Dữ Liệu | BUG | Data Leakage Optuna: `X_val = X_test` | `auto_trainer.py` (L59) | 🔴 P0 |
| 11 | **M1** | Suy Luận | BUG | Root `threshold_pct=95` đè Gene `thr_pct=98` | `db_persistence.py` (L199) | 🟡 P1 |
| 12 | **M1** | Suy Luận | GAP | Hardcode `min_k=2` tước đoạt tính linh hoạt của $k$ (cấm $k=1$, $k=0$) | `db_persistence.py` (L426) | 🟡 P1 |
| 13 | **M1** | Dữ Liệu | GAP | Ép nhãn Multi-Hit thành Binary (`np.clip(y,0,1)`) | `base_stream_trainer.py` | 🟡 P1 |
| 14 | **M1** | MLOps | BREAK | Split-Brain giữa Leaderboard và Engine | `dinhso_engine.py` (L3178) | 🟡 P1 |
| 15 | **M1** | MLOps | BREAK | Reserve Signal Leak sang Champion Dự Bị | `dinhso_engine.py` (L3242) | 🟡 P1 |
| 16 | **M1** | Tiến Hóa | GAP | Open-loop MLOps, không có retrain trigger | `autonomous_pipeline.py` | 🟡 P1 |
| 17 | **M1** | Tiến Hóa | GAP | Trọng số đóng băng 60+ ngày không retrain | MLOps Daemon | 🟡 P1 |
| 18 | **M1** | Shift Detection| GAP | B1_RegimeRadar (HMM) bỏ hoang ngoài pipeline | `run_b1_radar.py` chỉ chạy tay | 🟡 P1 |
| 19 | **M1** | Shift Detection| GAP | M1 không có Drift Sentinel (chỉ m4_top2 có) | `dinhso_engine.py` (L1265) | 🟡 P1 |
| 20 | **M1** | MLOps | BUG | Calibration Inversion: p_abs tính từ raw, lọc trên calibrated | `ml_inference_runner.py` | 🟡 P1 |
| 21 | **M2** | Dữ Liệu | BUG | `dinhso_engine.py` bỏ quên cập nhật VLTK (20.6k dòng `-1`, chết 143 ngày) | `dinhso_engine.py` / parquet | 🔴 P0 |
| 22 | **M2** | Cây Quyết Định | BREAK | Hơn 50% Tree Splits rơi vào 0.0 $\implies$ Hố đen hấp dẫn dàn đuôi 4 | Booster JSON (`m2_match2`) | 🔴 P0 |
| 23 | **M2** | Huấn Luyện | BUG | Nghịch lý tiêm Feature Weights: ép `fw=10` cho M1 nhưng bỏ rơi M2 | `base_stream_trainer.py` (L970) | 🔴 P0 |
| 24 | **M2** | Dữ Liệu | BREAK | Rò rỉ thời gian tĩnh `year` (Gain=23.37 Rank #5 ở Match2, 17.39 ở Cb2) | Booster JSON (`m2_match2`) | 🔴 P0 |
| 25 | **M2** | Vector | BUG | Thiếu file `*_pca_encoder.pkl` của M2, 5 chiều PCA = 0.0 | `models_champion/` | 🔴 P0 |
| 26 | **M2** | Shift Detection | BUG | Regime parquet chết 77 ngày triệt tiêu Top 1 Gain (`regime_dim_0`) ở Cb2 | `regime_stats_12d_MB.parquet` | 🔴 P0 |
| 27 | **M2** | Suy Luận | BUG | Bẫy khóa cứng $k=2$ ở `m2_match2` (34/35 ngày, WR 39.4% < 57.5% hòa vốn) | `db_persistence.py` (L425) | 🔴 P0 |
| 28 | **M2** | Suy Luận | BUG | CIO cache gán $p\_abs = 0.5881$ bất khả thi $\implies$ Cb2 đóng băng 64% ngày | `cio_confidence_thresholds.json` | 🔴 P0 |
| 29 | **M3** | Dữ Liệu | BREAK | Dữ liệu VLTK autoregressive đóng băng từ 15/06/2026 $\implies$ Win Rate 12.1% | `table_user_vltk_signals` | 🔴 P0 |
| 30 | **M3** | Kiến Trúc | GAP | Markov Transition Matrix không được cập nhật online theo pha | `m3_markov_engine.py` | 🟡 P1 |
| 31 | **M4** | Huấn Luyện | BREAK | Meta-Evolution Noisy-OR xác suất ảo 99.95%, thực chiến thua 28/28 ngày | `module4_meta_evolution.py` | 🔴 P0 |
| 32 | **M4** | Suy Luận | GAP | M4 Sniper ($k=1$) thiếu bộ cân bằng phân vị động | `dinhso_engine.py` | 🟡 P1 |
| 33 | **Alloc**| Chỉ Huy Swarm | BREAK | A_Allocator 2.0 tê liệt 35/35 ngày `NO_TRADE` do consensus matrix rỗng | `a_allocator.py` | 🔴 P0 |
| 34 | **Alloc**| Chỉ Huy Swarm | BUG | Bộ giải tổ hợp nạp dữ liệu méo mó từ M2 | `combinatorial_portfolio_engine.py`| 🔴 P0 |
| 35 | **Port** | Danh Mục | BUG | Danh mục PA3 bị lây nhiễm chéo số `14` từ M2 | `portfolio_executor.py` | 🟡 P1 |
| 36 | **Port** | Quản Trị Vốn | BUG | Kelly Sizing Engine tính toán Sharpe ảo dựa trên tập Holdout leak | `portfolio_auditor.py` | 🟡 P1 |

**Tổng cộng toàn hệ thống: 22 bug P0 Critical + 14 bug/gap P1 High = 36 điểm gãy đã xác nhận.**

---

## PHẦN 8: BẢN ĐỒ QUAN HỆ & CHUỖI SỤP ĐỔ HỆ THỐNG LIÊN TẦNG

```mermaid
graph TD
    classDef p0 fill:#ffebee,stroke:#c62828,stroke-width:2px,color:#b71c1c;
    classDef p1 fill:#fff8e1,stroke:#f57f17,stroke-width:2px,color:#f57f17;
    classDef fatal fill:#212121,stroke:#d50000,stroke-width:3px,color:#ffffff;

    subgraph Data_Layer ["Tầng Dữ Liệu & Vectors (Gốc Rễ)"]
        D1["Bug 21: VLTK Signals chết 143 ngày (20.6k dòng -1)"]:::p0
        D2["Bug 8/26: Regime stats chết 77 ngày (16 dim = 0)"]:::p0
        D3["Bug 5/25: Mất PCA Encoders (5 dim = 0)"]:::p0
        D4["Bug 6/24: Rò rỉ biến thời gian 'year' (Gain 16-23)"]:::p0
        D5["Bug 10: Optuna Leakage (X_val = X_test)"]:::p0
    end

    subgraph Model_Layer ["Tầng Mô Hình Cây (Tree Collapse)"]
        D1 & D2 & D3 --> M2_Tree["Bug 22: M2 sụp đổ >50% splits vào 0.0<br/>→ Hố Đen Hấp Dẫn Tĩnh Dàn Đuôi 4"]:::fatal
        D4 --> M1_Tree["Bug 6: M1 học vẹt thời gian quá khứ"]:::p0
        D1 --> M3_Tree["Bug 29: M3 Autoregressive mất tín hiệu sống<br/>→ Win Rate 12.1%"]:::p0
    end

    subgraph Inference_Layer ["Tầng Suy Luận & Lọc Số Live"]
        M1_Tree --> I1["Bug 1/2: Double-Filtering + resolve_p_abs<br/>→ M1 ép ra 3 số (Bẫy Payout 6.27:1)"]:::p0
        M2_Tree --> I2["Bug 27: m2_match2 ép cứng k=2 (WR 39.4%)"]:::p0
        M2_Tree --> I3["Bug 28: m2_combo2 đóng băng 64% ngày (WR 5.88%)"]:::p0
        I1 & I2 & I3 --> M4_Inf["Bug 31: M4 Noisy-OR thổi phồng 99.95% ảo<br/>→ Thua 28/28 ngày"]:::fatal
    end

    subgraph Allocator_Layer ["Tầng Chỉ Huy Swarm & Danh Mục"]
        I1 & I2 & I3 & M4_Inf --> ALLOC["Bug 33: A_Allocator 2.0 TÊ LIỆT<br/>→ 35/35 ngày NO_TRADE"]:::fatal
        M2_Tree --> PORT["Bug 35: Portfolio PA3 nhiễm độc số 14"]:::p1
        D5 --> KELLY["Bug 36: Cấp đòn bẩy quá mức do Sharpe ảo"]:::p1
    end
```

---

## PHẦN 9: KẾ HOẠCH HÀNH ĐỘNG KHẮC PHỤC TOÀN DIỆN (ACTION PLAN)

### Giai đoạn 1: Vá khẩn cấp tầng Dữ liệu sống & Engine (Immediate Data Recovery — làm NGAY)
1. **Khôi phục mắt xích VLTK trong `dinhso_engine.py`:**
   - Bổ sung hàm tự động cập nhật `hit_count` cho `table_user_vltk_signals` sau khi có kết quả `DailyDraw` mỗi tối.
   - Viết script backfill và chạy ngay lập tức để tính lại `hit_count` cho 20,610 dòng dữ liệu từ 18/06/2026 đến 07/11/2026 đang mang giá trị `-1`.
   - Xuất lại file `docs/data/table_user_vltk_signals.parquet` sạch sẽ.
2. **Rebuild Regime Stats Parquet:**
   - Chạy ngay script `run_b1_radar.py --mode=MB --rebuild` để cập nhật `cache/regime_stats_12d_MB.parquet` đến ngày hiện tại (2026-11-07).
   - Tích hợp `B1_RegimeRadar.update_daily()` vào đầu quy trình suy luận hàng ngày.

### Giai đoạn 2: Vá tầng Suy Luận Live & Trả lại Quyền Tự Quyết $k$ (Live Hotfixes)
1. **Khôi phục Quyền Tự Quyết $k$ Linh Hoạt theo Gene (Adaptive Dynamic $k$):**
   - Đọc trực tiếp `best_gene.thr_pct` của Champion.
   - Tính ngưỡng phân vị trực tiếp trên 100 số: $\text{Threshold}_{\text{day}} = \text{percentile}(100 \text{ số}, \text{gene.thr\_pct})$.
   - **Xóa bỏ hoàn toàn rào cản `min_k = 2` ở cả M1 và M2** trong `db_persistence.py`. Không ép Allocate chùm, không ép Sniper. Cho phép ra 0 số (`NO_TRADE`), 1 số, 2 số hoặc nhiều số tùy tín hiệu hội tụ.
2. **Loại bỏ bẫy Double-Filtering ở M1:**
   - Xóa bước lọc cắt cụt $p \ge 0.5031$ tại `model_inference.py`. Truyền toàn bộ 100 số nguyên bản sang `db_persistence.py`.
3. **Mở khóa đóng băng cho `m2_combo2`:**
   - Hiệu chỉnh lại `p_abs` của `m2_combo2` trong `cache/cio_confidence_thresholds.json` từ `0.5881` xuống mức thực tế ($\approx 0.525 - 0.530$) hoặc áp dụng phân vị động theo ngày để giải phóng 63.8% trạng thái tê liệt.
4. **Vá B3 Circuit Breaker:**
   - Thêm `return {}` ngay sau `print()` tại `ml_inference_runner.py` L534 khi `b3_status == "TRIPPED"` để thực sự dừng Allocate bảo vệ vốn.

### Giai đoạn 3: Tái cấu trúc Huấn luyện MLOps (Clean Retraining & Packaging)
1. **Loại bỏ đặc trưng rò rỉ `year`:**
   - Thêm `'year'` vào `meta_cols` trong `feature_engineer.py` cho cả M1, M2, M3 để triệt tiêu học vẹt lịch sử.
2. **Sửa mã nguồn `base_stream_trainer.py` (Nghịch lý Feature Weights):**
   - Sửa dòng L970: Bổ sung điều kiện `module_name == "m2"` để tiêm đúng `feature_weights = 10.0` cho các đặc trưng Bazi/Qimen/VLTK.
3. **Fix Data Leakage trong Optuna:**
   - Tách riêng `X_val` khỏi `X_test` trong `auto_trainer.py` L59.
4. **Đảm bảo đóng gói trọn vẹn bundle `.pkl`:**
   - Xuất đầy đủ Macro Booster (`.json`), Micro Models (`.pkl`), và `_pca_encoder.pkl` khi sinh Champion mới.

### Giai đoạn 4: Hồi sinh Bộ Chỉ Huy A_Allocator 2.0 & Quản Trị Rủi Ro
1. **Hồi sinh Consensus Matrix của Allocator:**
   - Sau khi các stream M1, M2, M3 được vá dữ liệu và trả về vector phân phối xác suất lành mạnh, chạy lại `run_allocator()` để khôi phục quyền chỉ huy phân bổ vốn của Swarm.
2. **Sửa công thức Noisy-OR ở Module M4:**
   - Thay thế giả định độc lập ngây thơ bằng mô hình Bayesian Updating có xét đến hệ số tương quan giữa các luồng.
3. **Bổ sung Drift Sentinel cho M1 và M2:**
   - Khởi tạo SPRT Drift Sentinel cho cả M1 và M2 tương tự như `m4_top2` để tự động phát hiện độ suy thoái tín hiệu.

---
*Báo cáo pháp y toàn hệ thống v3.0 được biên soạn độc lập bởi Hội đồng Kiến trúc ABI — Hoàn tất 2026-11-07. Bảo lưu toàn bộ chứng cứ mã nguồn và dữ liệu thực nghiệm.*

