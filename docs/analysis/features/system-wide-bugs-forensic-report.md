# 🔬 BÁO CÁO PHÂN TÍCH TOÀN HỆ THỐNG: CÁC ĐIỂM GÃY TỬ HUYỆT (M3, M4, ALLOCATOR & PORTFOLIO)
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** System-Wide Deep Forensic Audit (Modules M3, M4, A_Allocator 2.0 & Portfolio Layer)  
> **Thời gian hoàn thành:** 2026-11-07  
> **Đơn vị thẩm định:** ABI Architecture & Quant Risk Council  
> **Trạng thái:** Nghiệm thu & Chuyển giao Đội ngũ Kỹ thuật  

---

## Executive Summary (Tóm Tắt Điều Hành)

Sau khi bóc tách chi tiết hai Module M1 (Thống kê) và M2 (VLTK/Chiêm tinh), Hội đồng ABI đã tiến hành đợt **Deep Analysis trên toàn bộ các thành phần còn lại của hệ sinh thái Dinh So**, bao gồm:
* **Module M3:** Autoregressive Feedback Stream (`m3_match2`, `m3_combo2`, `m3_top2`)
* **Module M4:** Top 2 Sniper / Meta-Learner (`m4_top2`)
* **A_Allocator 2.0:** Autonomous Swarm Commander (Bộ não chỉ huy phân bổ vốn bầy đàn)
* **Portfolio Layer:** Các danh mục đầu tư phối hợp (`PF_MB_pa3`, `PF_MB_x2`, `PF_MB_x7`)

> **KẾT QUẢ PHÁP Y GÂY SỐC:**
> **Toàn bộ hệ thống giao dịch tự động đang rơi vào trạng thái "SỤP ĐỔNG HÀNG LOẠT TRÊN DIỆN RỘNG" (Cascading System Failure) bởi 5 sự thật tàn khốc:**
> 1. **Module M4 (Top 2 Sniper) THUA 100% (28/28 ngày):** Công thức toán học Noisy-OR bị áp dụng sai, thổi phồng xác suất Hit Giải Đặc Biệt lên mức hoang đường **99.95%** (trong khi xác suất thực tế chỉ là 1%), dẫn đến chuỗi thua sạch 28 ngày liên tiếp.
> 2. **A_Allocator 2.0 (Não chỉ huy) BỊ HÔN MÊ 100% (35/35 ngày NO_TRADE):** Không phát ra bất kỳ một lệnh Allocate nào trong suốt 35 ngày qua do ma trận xác suất đầu vào bị suy biến thành toàn 0.
> 3. **Module M3 (Autoregressive) DỮ LIỆU TẮT THỞ 5 THÁNG:** File dữ liệu trễ `table_vltk_signals.parquet` đã dừng cập nhật từ ngày 15/06/2026. Mọi đặc trưng tự hồi quy bị gán bằng 0, khiến Win Rate thực tế chỉ đạt **12.1%** (kém hơn đoán mò ngẫu nhiên hơn 2 lần).
> 4. **Portfolio Layer (`PF_MB_pa3`) BỊ NHIỄM ĐỘC NẶNG:** Thuật toán phân bổ gom số Allocate theo luật `"m1:3 + m2:3"`. Do M1 bị bẫy 3 số và M2 bị mù dữ liệu, Portfolio ngày nào cũng bị ép Allocate các con số lệch lạc (điển hình số `14` bị Allocate liên tục nhiều ngày).

---

### Bảng Kiểm Kê Thực Trạng Toàn Diện Các Models Trong Hệ Thống

Dữ liệu ghi nhận từ cơ sở dữ liệu thực tế [`dinhso.db`](file:///h:/Other%20computers/My%20PC/Dinh%20so/dinhso.db) (`table_model_signals`):

| Model / Module | Tổng ngày | Thắng (WIN) | Thua (LOSE) | Đứng ngoài (NO_TRADE) | Tỷ lệ Thắng (Win Rate) | Trạng thái kỹ thuật |
|---|:---:|:---:|:---:|:---:|:---:|---|
| **`m4_top2`** | 29 ngày | **0** | **28** | 0 | 🔴 **0.0% (Thua 100%)** | Bẫy Noisy-OR ảo 99.9% xác suất |
| **`a_allocator`** | 35 ngày | **0** | **0** | **35 (100%)** | ⚪ **0% Hoạt động** | Tê liệt hoàn toàn, ma trận tensor = 0 |
| **`m3_match2`** | 37 ngày | **4** | **29** | 3 | 🔴 **12.12%** | Dữ liệu trễ chết từ 15/06/2026 |
| **`m3_combo2`** | 34 ngày | **0** | **1** | **33 (97.1%)** | 🔴 **0.0%** | Đóng băng 97% thời gian |
| **`m1_combo2`** | 34 ngày | **2** | **31** | 0 | 🔴 **6.06%** | Thua 31/33 ngày Allocate |
| **`m2_combo2`** | 47 ngày | **1** | **16** | **30 (63.8%)** | 🔴 **5.88%** | Tê liệt 64% do p_abs = 0.5881 |
| **`m1_match2`** | 35 ngày | **13** | **21** | 0 | 🟡 **38.24%** | Bẫy Allocate chùm 3 số (Payout 6.27:1) |
| **`m2_match2`** | 35 ngày | **13** | **20** | 1 | 🟡 **39.39%** | Khóa cứng k=2 (97.1% số ngày) |
| **`PF_MB_pa3`** | 29 ngày | **11** | **17** | 0 | 🟡 **39.29%** | Nhiễm độc số chùm từ M1 & M2 |
| **`PF_MB_x2`** | 29 ngày | **9** | **19** | 0 | 🔴 **32.14%** | Bào mòn vốn liên tục |
| **`PF_MB_x7`** | 29 ngày | **10** | **18** | 0 | 🔴 **35.71%** | Bào mòn vốn liên tục |

---

## PHẦN 1: BÓC TÁCH TỬ HUYỆT MODULE M4 (THUA 28/28 NGÀY, WIN RATE 0%)

### Bug M4-1: Bẫy toán học Noisy-OR thổi phồng xác suất lên 99.95%
* **Tệp tin:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L490-L505).
* **Bản chất kỹ thuật:**
  Mô hình `m4_top2` được thiết kế dựa trên mô hình 3D (1000 số: 000–999). Khi suy luận Live, hệ thống quy giảm 1000 số về 100 số (2D: 00–99) bằng thuật toán `Top2Marginalizer` với phương pháp `noisy_or`:
  ```python
  # model_inference.py L500
  _preds_100 = _marginalizer.marginalize(_temp_df, proba_col="proba", last2_col="last2", method="noisy_or")
  ```
  Công thức Noisy-OR tính xác suất xuất hiện của số 2 chữ số $d$:
  $$P(\text{last2} = d) = 1 - \prod_{c=0}^9 \Big(1 - P(c \cdot 100 + d)\Big)$$
* **Lỗ hổng toán học cực lớn:**
  1. Mô hình 3D đầu vào là 1000 bộ phân loại nhị phân **chưa được chuẩn hóa (Uncalibrated)**. Mỗi số 3 chữ số có xác suất đầu ra thô dao động quanh $0.20 - 0.40$.
  2. Khi gộp 10 số (ví dụ: `045, 145, 245, ..., 945`) bằng Noisy-OR, công thức giả định 10 biến cố này là **độc lập**:
     $$P(\text{last2} = 45) = 1 - (1 - 0.35)^{10} = 1 - (0.65)^{10} = 1 - 0.0134 = \mathbf{0.9866 \ (98.66\%)!}$$
     Trên thực tế ngày 05/11 và 02/11, xác suất này bị thổi phồng lên tới **`0.9995` (99.95%)**!
* **Hậu quả thực tế:**
  Hệ thống lầm tưởng rằng con số `45` hoặc `16` có tới **99.95% cơ hội Hit Giải Đặc Biệt hôm nay**, trong khi xác suất toán học thực tế của biến cố này chỉ là **1.0%** (1/100).
  Mô hình liên tục Allocate mù quáng vào các số có xác suất ảo, dẫn tới kết cục **THUA TRẮNG 28/28 NGÀY KHÔNG THẮNG NỔI 1 LẦN**!

---

## PHẦN 2: BÓC TÁCH TỬ HUYỆT A_ALLOCATOR 2.0 (HÔN MÊ 35/35 NGÀY NO_TRADE)

### Bug ALLOC-1: Ma trận Tensor đầu vào bị suy biến thành toàn 0
* **Tệp tin:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L735-L805) & [`cache/a_allocator_latest.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/a_allocator_latest.json).
* **Bản chất kỹ thuật:**
  1. Tại `model_inference.py` L704, do các bug về Confidence Gate (`p_abs` quá cao hoặc đè sai), các mô hình thành phần:
     - `m2_combo2`: $P_{\max} < 0.5881 \implies \text{proba\_dict} = \{\}$ (Rỗng)
     - `m3_combo2`: $p\_abs = 1.0 \implies \text{proba\_dict} = \{\}$ (Rỗng)
     - `m1_match2`, `m2_match2`: Chỉ giữ lại vài con số lọt qua cửa lọc.
  2. Khi chuyển sang ma trận `model_predictions`, các phần tử không có dự đoán bị điền bằng 0.
  3. `SwarmConsensusMatrix.compute_number_tensor()` tính:
     $$\text{tensor}[:, 0] = \text{mean\_proba}$$
     Vì đa số các chuyên gia trả về 0, cột xác suất trung bình bị kéo về 0 hoặc tiệm cận 0.
  4. Tại `CombinatorialPortfolioEngine.solve_match2()` và `solve_top2()`:
     ```python
     valid_ranks = [int(n) for n in ranks if tensor is not None and tensor[n, 0] > 0]
     if not valid_ranks:
         return TargetAllocationResult(target_type=..., orders=[])
     ```
     Khi `tensor[:, 0]` không có phần tử nào thỏa mãn ngưỡng an toàn, bộ giải trả về **`orders: []` (0 lệnh cho toàn bộ 6 Targets)**!
  5. Tại `db_persistence.py` L370:
     ```python
     "status": "PENDING" if unique_orders else "NO_TRADE"
     ```
     Vì `unique_orders` là rỗng `[]`, trạng thái của A_Allocator bị ghi nhận thành **`NO_TRADE` suốt 35/35 ngày liên tiếp**!
* **Hậu quả:** Bộ não chỉ huy tối cao (Autonomous Swarm Commander) — tính năng được coi là tinh hoa nhất của Sprint 51-52 — hoàn toàn bất động trên thực tế.

---

## PHẦN 3: BÓC TÁCH TỬ HUYỆT MODULE M3 (DỮ LIỆU TỰ HỒI QUY CHẾT 5 THÁNG)

### Bug M3-1: File `table_vltk_signals.parquet` dừng cập nhật từ 15/06/2026
* **Vị trí:** [`docs/data/table_vltk_signals.parquet`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/data/table_vltk_signals.parquet) & [`src/strategy/feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/feature_engineer.py#L628-L645).
* **Bằng chứng thực nghiệm:**
  - File parquet chứa 18,020 dòng, ngày cuối cùng ghi nhận dữ liệu là: **2026-06-15**.
  - Từ ngày 16/06/2026 đến 07/11/2026 (suốt gần 5 tháng), không có thêm bất kỳ một dòng dữ liệu nào được ghi nhận.
* **Bản chất kỹ thuật:**
  Module M3 được thiết kế là **Autoregressive Feedback Stream** — học từ các tín hiệu trễ của chu kỳ trước:
  ```python
  signals_l1 = vltk_dict.get(date_lag1, {}).get(m3_key, [])
  row[f"{m3_key}_lag1"] = 1 if num_str in signals_l1 else 0
  ```
  Vì `vltk_dict` không có bất kỳ ngày nào sau ngày 15/06/2026, toàn bộ các đặc trưng trễ `_lag1`, `_lag2`, `_lag3` của M3 **luôn luôn bằng 0** trong suốt 5 tháng qua!
* **Hậu quả thực tế:**
  M3 hoàn toàn bị "chặt đứt" nguồn tín hiệu cốt lõi. Kết quả trên 37 ngày giao dịch thực tế:
  - Thắng 4 ngày, Thua 29 ngày $\implies$ Win Rate = **12.12%**.
  - Mô hình đoán sai nhiều gấp đôi so với việc bốc số ngẫu nhiên (27%)!

---

## PHẦN 4: BÓC TÁCH LỖ HỔNG PORTFOLIO LAYER (`PF_MB_pa3`, `x2`, `x7`)

### Bug PF-1: Bẫy gom số nhiễm độc chéo từ M1 và M2
* **Tệp tin:** [`models_champion/PF_MB_pa3_portfolio.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/PF_MB_pa3_portfolio.json#L28-L32).
* **Bản chất kỹ thuật:**
  Cấu trúc phân bổ vốn của Portfolio PA3:
  ```json
  "allocation_rules": {
    "match2": "m1:3 (5 contracts) + 5 contracts if in m2:3",
    "combo2": "m1:1 + m2:1 pair with 50000 VND"
  }
  ```
  1. Luật quy định: Lấy Top 3 của M1, Top 3 của M2; nếu số nào xuất hiện ở cả 2 thì tăng gấp đôi khối lượng Allocate (10 contracts = 230k).
  2. **Hiệu ứng cộng hưởng sai lệch (Negative Synergy):**
     - M1 đang bị ép ra đúng 3 số do bẫy Double-Filtering.
     - M2 đang bị mù dữ liệu VLTK (chết 5 tháng) và rò rỉ feature `year`.
     - Khi 2 mô hình bệnh ghép lại với nhau, con số `14` ngẫu nhiên đạt điểm cao ở cả 2 mô hình $\implies$ **Portfolio bị ép Allocate số 14 với khối lượng tối đa ngày này qua ngày khác** (ngày 05/11, 06/11, 07/11 đều Allocate số 14)!
  3. Khi số 14 không về, Portfolio lập tức chịu mức lỗ kép cực nặng.

---

## PHẦN 5: BẢNG TỔNG KẾT TOÀN DIỆN CÁC BUG HỆ THỐNG MỚI PHÁT HIỆN

| STT | Phân Hệ | Mã | Tên Điểm Gãy / Bug | File Mã Nguồn | Mức Độ |
| :---: | :--- | :---: | :--- | :--- | :---: |
| 1 | **Module M4** | **BUG** | Bẫy Noisy-OR thổi phồng xác suất lên 99.95%, thua 28/28 ngày | `model_inference.py` (L500) | 🔴 P0 Critical |
| 2 | **Allocator** | **BUG** | A_Allocator bị hôn mê 100% (35/35 ngày NO_TRADE, tensor=0) | `model_inference.py` (L780) | 🔴 P0 Critical |
| 3 | **Module M3** | **BUG** | Dữ liệu `table_vltk_signals` tắt thở 5 tháng, Win Rate chỉ 12.1% | `feature_engineer.py` (L244) | 🔴 P0 Critical |
| 4 | **Portfolio** | **BREAK**| Bẫy cộng hưởng nhiễm độc số Allocate (`m1:3 + m2:3`) ép Allocate số trùng | `PF_MB_pa3_portfolio.json` | 🔴 P0 Critical |
| 5 | **Calibration**| **BUG** | B2 Platt un-weighting kéo proba xuống 0.16 khiến trượt ngưỡng 0.50 | `b2_calibrator.py` (L20) | 🔴 P0 Critical |
| 6 | **Module M3** | **BUG** | `m3_combo2` bị đóng băng 97.1% số ngày (33/34 ngày NO_TRADE) | `cio_confidence_thresholds.json`| 🔴 P0 Critical |
| 7 | **Hạ Tầng DB** | **GAP** | Bản ghi trùng lặp (Duplicate Signals) tại 5 ngày trong DB | `table_model_signals` | 🟡 P1 High |

---

## PHẦN 6: ĐỀ XUẤT LỘ TRÌNH KHẮC PHỤC TOÀN DIỆN (SYSTEM-WIDE MASTER PLAN)

1. **Khẩn cấp vô hiệu hóa M4 Top2 khỏi luồng giao dịch thật:**
   Thay thế thuật toán Noisy-OR bằng phép tính chuẩn hóa phân phối đầy đủ (Softmax hoặc Trung bình có trọng số $\sum P_i = 1.0$), đưa xác suất Top 2 về đúng thang đo thực tế $0.01 - 0.05$.
2. **Hồi sinh A_Allocator 2.0:**
   Cho phép A_Allocator nhận ma trận xác suất thô của 100 số từ các base models trước khi bị cắt lọc, đảm bảo ma trận tensor luôn có tín hiệu để tính toán danh mục tối ưu.
3. **Cập nhật dữ liệu trễ cho M2 và M3:**
   Chạy backfill tính toán lại `table_user_vltk_signals` và `table_vltk_signals` từ tháng 06/2026 đến nay, khôi phục lại "mắt xích" tự hồi quy cho M2 và M3.
4. **Hiệu chỉnh lại Portfolio Rules:**
   Không dùng phép cộng cứng `m1:3 + m2:3`. Chỉ phân bổ vốn cho các số thực sự vượt qua kiểm định rủi ro độc lập.

---
*Báo cáo kiểm toán toàn hệ thống được xác lập độc lập bởi Hội đồng Kiến trúc ABI — 2026-11-07.*

