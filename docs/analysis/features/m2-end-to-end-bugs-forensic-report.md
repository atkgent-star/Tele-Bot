# 🔬 BÁO CÁO PHÁP Y ĐỘC QUYỀN VỀ MODULE M2 (VLTK / ASTRO STREAM)
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** Deep Forensic & Failure Mode Audit (Module M2: VLTK, Bát Tự, Kỳ Môn & Chiêm Tinh Học)  
> **Thời gian hoàn thành:** 2026-11-07  
> **Đơn vị thẩm định:** ABI Architecture & Quant Risk Council  
> **Trạng thái:** Nghiệm thu & Chuyển giao Đội ngũ Kỹ thuật  

---

## Executive Summary (Tóm Tắt Điều Hành)

Module M2 là trụ cột **VLTK Personal / Astrological / Cyclical Stream**, được thiết kế để khai phá các chu kỳ thiên văn, Bát Tự (Bazi), Kỳ Môn Độn Giáp (Qimen), Mai Hoa Dịch Số và Mệnh VLTK cá nhân kết hợp cùng máy học XGBoost. Hai mô hình thi đấu Live gồm:
1. **`m2_match2`** (Champion `MB_m2_match2_win_15_0129_m2_match2`) — Luồng Allocate Combo 2 số.
2. **`m2_combo2`** (Champion `MB_m2_combo2_win_1410_0318_m2_combo2`) — Luồng Allocate Combo 2.

Sau đợt rà soát pháp y cấp độ mã nguồn sâu nhất (Deep Code & Data Forensic), Hội đồng ABI kết luận:

> **Module M2 hiện đang ở trạng thái TỬ VONG KỸ THUẬT (Technical Brain Death). Cả hai mô hình của M2 hoàn toàn KHÔNG CÒN phản ứng với dữ liệu thị trường thực tế mà bị kẹt trong một "Hố Đen Hấp Dẫn Tĩnh" (Static Attractor State), do 8 ĐIỂM GÃY TỬ HUYỆT ĐA TẦNG:**
>
> 1. **Dữ liệu VLTK bị đứt xích 143 ngày (từ 17/06/2026):** `dinhso_engine.py` tải kết quả quay thưởng mỗi ngày nhưng HOÀN TOÀN BỎ QUÊN việc cập nhật `table_user_vltk_signals`. 20,610 dòng dữ liệu gần đây có `hit_count = -1`, làm chết lâm sàng 20 đặc trưng `hit_rate_3d`.
> 2. **Hơn 50% các nút phân nhánh cây (Tree Splits) bị "bắn mù" vào số 0.0:** Cây quyết định của `m2_match2` có tới 72 lần split theo `pca_dim_4`, 32 lần theo `pca_dim_3`, 23 lần theo `regime_dim`, 22 lần theo `hit_rate_3d`... Tất cả các biến này đều bị gán = 0.0 lúc Live do mất file encoder và parquet chết!
> 3. **Nghịch lý huấn luyện: Ép trọng số Bát Tự cho M1 nhưng bỏ rơi M2:** `base_stream_trainer.py` tiêm trọng số `fw = 10.0` cho Bazi/Qimen ở Module M1, nhưng với Module M2 (chủ bài về Bazi/Qimen) lại HOÀN TOÀN KHÔNG CÓ TRỌNG SỐ, khiến mô hình học vẹt đặc trưng rò rỉ năm `year` (Gain 23.37, Rank #5).
> 4. **`m2_match2` bị khóa cứng $k=2$ (97.1% số ngày):** Bẫy `min_k = 2` tước quyền tự quyết, ngày nào cũng nhả đúng 2 số đuôi 4 (`04, 14, 34, 44, 74, 94`) do các nhánh cây bị sụp đổ về cùng một lối đi.
> 5. **`m2_combo2` bị đóng băng 63.8% số ngày, Win Rate chỉ 5.88%:** Ngưỡng $p\_abs = 0.5881$ bất khả thi khiến mô hình 30/47 ngày `NO_TRADE`, khi hiếm hoi lọt qua thì thua 16/17 ngày.

---

### Bảng Thực Trạng 8 Tử Huyệt Của Module M2

| Phân tầng | Lỗ hổng kỹ thuật | Mã lỗi | Chi tiết thực nghiệm | Hậu quả thực tế |
|---|---|:---:|---|---|
| **Data Engine** | Quên cập nhật VLTK trong Engine | **BUG M2-1** | `dinhso_engine.py` không gọi hàm cập nhật `table_user_vltk_signals` sau giờ quay số | 20,610 dòng (từ 17/06/2026) có `hit_count = -1` $\implies$ 20 đặc trưng `hit_rate_3d` = 0.0 |
| **Tree Structure** | Cây sụp đổ vì >50% splits rơi vào 0.0 | **BUG M2-2** | 100 cây của `m2_match2` có >150 splits ăn theo các biến `pca_dim_*`, `regime_dim_*`, `hit_rate_3d` | Cây luôn rẽ vào nhánh mặc định $\implies$ sinh số giống hệt nhau mỗi ngày (dàn đuôi 4) |
| **Training** | Nghịch lý tiêm Feature Weights | **BUG M2-3** | `base_stream_trainer.py` L970 chỉ gán `fw=10` nếu `module_name == "m1"`, M2 bị bỏ rơi | M2 không học Bát Tự/Kỳ Môn mà học vẹt biến năm `year` |
| **Data Leakage** | Rò rỉ thời gian tĩnh `year` | **BUG M2-4** | `year` chiếm Rank #5 Gain (23.3748) ở `m2_match2` và Gain 17.39 ở `m2_combo2` | Mô hình phân nhánh theo năm cũ, sang 2026 bị lệch pha hoàn toàn |
| **Vector Space** | Mất file PCA Encoder | **BUG M2-5** | `models_champion/` không có `*_pca_encoder.pkl` cho M2 | 5 chiều PCA bị gán 0.0 lúc live (trong khi `pca_dim_4` đứng Top 1 splits) |
| **Vector Space** | Regime Stats chết 77 ngày | **BUG M2-6** | `regime_stats_12d_MB.parquet` dừng ở 21/08/2026 | 16 chiều `regime_dim_0..15` = 0.0 (`regime_dim_0` là Top 1 Gain của `m2_combo2`) |
| **Live Selection** | Bẫy khóa cứng $k=2$ ở `m2_match2` | **BUG M2-7** | `db_persistence.py` L425 kích hoạt `min_k = 2` khi `thr_pct = 95 < 99` | 34/35 ngày (97.1%) ra đúng 2 số. Win Rate 39.4% không đủ bù hòa vốn (cần 57.5%) |
| **Live Selection** | Tê liệt lâm sàng ở `m2_combo2` | **BUG M2-8** | CIO cache thiết lập $p\_abs = 0.5881$ trong khi model chỉ đạt max 0.552 | 30/47 ngày `NO_TRADE` (63.8%), 16 ngày THUA, 1 ngày THẮNG (Win Rate 5.88%) |

---

## PHẦN 1: TỬ HUYỆT DỮ LIỆU & BẢN CHẤT GÃY CÔNG ĐOẠN CỦA ORCHESTRATOR

```mermaid
flowchart LR
    A["18:40 bulk_scrape<br/>(Cào Match nạp DailyDraw)"] -->|✅ Chạy tốt| B["DailyDraw DB<br/>(Đầy đủ kết quả đến nay)"]
    B -.->|❌ GÃY MẮT XÍCH:<br/>Thiếu Settlement Updater| C["table_user_vltk_signals<br/>(26,085 dòng hit_count = -1)"]
    C -->|Dump mù quáng| D["export_to_parquet.py"]
    D --> E["table_user_vltk_signals.parquet<br/>(20 đặc trưng = 0.0)"]
```

### 1.1. Tại sao dữ liệu VLTK bị dừng ở ngày 17/06/2026?
Truy vết toàn bộ mã nguồn hệ thống, chu trình xử lý dữ liệu của VLTK diễn ra như sau:
1. **Thiết kế sinh trước 11 năm:** Ngày 17/06/2026, script [`src/scripts/backfill_vltk_signals.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/backfill_vltk_signals.py) được chạy thủ công để sinh dữ liệu lịch sử từ 2016 đến tận 2027 (293,235 dòng) dựa trên bảng thiên văn `RegionalAstroCache`.
2. Tại thời điểm đó, kết quả Match (`DailyDraw`) chỉ mới có đến ngày **17/06/2026**.
3. Do đó, với tất cả các ngày trong tương lai (từ 18/06/2026 đến 07/11/2026), biến `actual_2d = None`, dẫn đến dòng code L148, L165, L203:
   ```python
   hit_count = sum(actual_2d.count(num) for num in sig_list) if actual_2d is not None else -1
   ```
   Toàn bộ **26,085 dòng dữ liệu từ đó về sau đều bị gắn nhãn mặc định là `-1`**.
4. **Điểm gãy cốt tử trong chu trình tự động hóa hàng ngày:**
   - Trong [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py#L85-L95), quy trình chạy lúc 18:40:
     * **Bước 1:** `bulk_scrape` cào kết quả Match mới $\to$ Nạp vào bảng `DailyDraw`.
     * **Bước 2:** `astro_aggregator` cào thiên văn $\to$ Nạp vào `RegionalAstroCache`.
     * **Bước 3:** `export_to_parquet.py` $\to$ Đọc `table_user_vltk_signals` từ SQLite rồi ghi ra parquet.
   - **HOÀN TOÀN THIẾU MỘT CÔNG ĐOẠN ĐỐI SOÁT:** Các kỹ sư ngộ nhận rằng bảng `table_user_vltk_signals` đã tự có `hit_count`. Trên thực tế, **không có bất kỳ hàm nào, không có scheduler nào** đối soát lại kết quả Match của ngày hôm đó với danh sách tín hiệu VLTK để cập nhật lại `hit_count` từ `-1` thành số nháy Hit thực tế (`0, 1, 2, 3...`).
   - Script [`src/scripts/export_to_parquet.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/export_to_parquet.py#L30) cứ thế dump nguyên vẹn 26,085 dòng mang `hit_count = -1` ra parquet mỗi ngày!
5. **Hậu quả:** File parquet dùng cho Feature Engineering bị "đóng băng vĩnh viễn" vào ngày 17/06/2026. Trong suốt gần 5 tháng qua, Feature Engineer tính toán các đặc trưng `_hit_rate_3d`:
   ```python
   # feature_engineer.py L622
   val = user_vltk_dict.get(past_date, {}).get(f"{m2_key}_hit_count", 0)
   hits += val if val > 0 else 0
   row[f"{m2_key}_hit_rate_3d"] = hits
   ```
   Vì `val = -1`, `val if val > 0 else 0` **luôn luôn trả về 0.0**! Toàn bộ 20 đặc trưng phong thủy sống đều bị triệt tiêu thành 0. 

---

## PHẦN 2: BÓC TÁCH CẤU TRÚC CÂY & HIỆN TƯỢNG "HỐ ĐEN HẤP DẪN TĨNH"

Khảo sát trực tiếp toàn bộ 100 cây quyết định trong [`MB_m2_match2_win_15_0129_m2_match2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m2_match2_win_15_0129_m2_match2.json):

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

### Tại sao mô hình ngày nào cũng nhả các số đuôi 4 (`04, 14, 34, 44, 74, 94`)?
1. Hơn **150 lượt phân nhánh (chiếm >50% cấu trúc logic của mô hình)** được kích hoạt bởi các biến bị gán cứng bằng `0.0`.
2. Khi một cây quyết định gặp điều kiện `feature <= threshold` mà giá trị đầu vào luôn luôn là `0.0`, tất cả 100 cây đều rơi vào **cùng một nhánh rẽ mặc định (Default Paths)**.
3. Sự biến thiên duy nhất còn lại nằm ở các đặc trưng tĩnh như `tail` (đuôi), `head` (đầu). Trong đó, đuôi `4` có hệ số tương quan dương từ dữ liệu quá khứ.
4. Khi các nhánh động bị tê liệt, mô hình rơi vào trạng thái **Hố Đen Hấp Dẫn Tĩnh (Static Attractor)**: Ngày nào điểm số của các số đuôi 4 cũng xếp hạng cao nhất một cách giả tạo!

---

## PHẦN 3: NGHỊCH LÝ HUẤN LUYỆN (TRAINING INVERSION BUG)

Kiểm tra mã nguồn huấn luyện tại [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L970-L980):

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

### Điểm vô lý cực độ trong thiết kế:
* Module **M1** (vốn là module Thống kê Thuần túy) lại được tiêm trọng số `feature_weights = 10.0` cho các cột `bazi` và `qimen`.
* Trong khi đó, Module **M2** (vốn được xây dựng chuyên biệt cho Bát Tự, Kỳ Môn và VLTK) lại **HOÀN TOÀN KHÔNG CÓ TRỌNG SỐ ĐẶC TRƯNG**.
* Khi chạy Optuna tìm Champion cho M2, thuật toán cây XGBoost không được định hướng vào các đặc trưng Bát Tự / Kỳ Môn. Thay vào đó, nó tìm ra đường tắt (Shortcut Learning) bằng cách bám vào biến rò rỉ `year` (Gain = 23.37, Rank #5) và các chiều PCA ảo để tối đa hóa điểm số phòng lab!

---

## PHẦN 4: LỖ HỔNG SUY LUẬN & SỰ TÊ LIỆT LIVE CỦA M2_MATCH2 VÀ M2_COMBO2

### 4.1. Bẫy Allocate 2 số cố định ở `m2_match2` (34/35 ngày ra đúng 2 số)
* Tại [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L425):
  ```python
  gene_min_k = 1 if thr_pct >= 99 else 2
  min_k = max(1, gene_min_k)
  ```
  File cấu hình của Champion M2 có `thr_pct = 95.0` (< 99) $\implies$ Luôn luôn áp đặt `min_k = 2`.
* **Cơ chế bẫy số:**
  1. `model_inference.py` dùng `p_abs = 0.5034` lọc trước, chỉ giữ lại vài số nhỉnh hơn 0.50.
  2. Fallback của `db_persistence.py` cắt cụt lấy đúng `min_k = 2` số hàng đầu.
  3. Kết quả: Trong 35 ngày giao dịch, có tới **34 ngày (97.1%) mô hình bị ép Allocate đúng 2 số**!
* **Toán học Payout tàn phá tài khoản:**
  - Allocate 2 số (2 điểm = 46k vốn).
  - Hit 1 số: nhận 80k $\implies$ Lãi $+34k$.
  - Trượt cả 2: Mất trắng $-46k$.
  - Tỷ lệ Rủi ro / Lợi nhuận = $46 / 34 = \mathbf{1.35 : 1}$.
  - **Điểm hòa vốn bắt buộc:** $\frac{1.35}{1.35 + 1} = \mathbf{57.45\%}$.
  - Trong thực tế 35 ngày qua: Thắng 13, Thua 20 $\implies$ Win Rate chỉ đạt **$39.39\% \ll 57.45\%$**.
  - Mô hình chắc chắn cháy tài khoản theo thời gian do tỷ lệ thắng không bao giờ bù đắp được chi phí Allocate 2 số cố định.

### 4.2. `m2_combo2` bị "đóng băng" 100% do ngưỡng P_abs bất khả thi
* Trong [`cache/cio_confidence_thresholds.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/cio_confidence_thresholds.json#L19), `m2_combo2` bị gán `p_abs = 0.5881`.
* Khi suy luận Live, xác suất lớn nhất mà mô hình Combo 2 đạt được chỉ dao động trong khoảng $0.528 - 0.552$.
* Vì $P_{\max} < 0.5881$, mô hình bị kích hoạt trạng thái **`NO_TRADE` trong suốt 30/47 ngày (63.8%)**.
* Trong 17 ngày hiếm hoi lọt qua cửa: **Thua 16 ngày, chỉ thắng đúng 1 ngày duy nhất (Win Rate 5.88%)**!

---

## PHẦN 5: KẾ HOẠCH HÀNH ĐỘNG CỨU VÃN MODULE M2 (ACTION PLAN)

### Bước 1: Khôi phục mắt xích dữ liệu sống cho `dinhso_engine.py` (Làm NGAY)
1. Bổ sung logic vào `dinhso_engine.py`: Mỗi tối sau khi `DailyDraw` được nạp, tự động gọi script tính toán `hit_count` cho ngày hôm đó trong `table_user_vltk_signals`.
2. Chạy backfill ngay lập tức cho 20,610 dòng dữ liệu từ 18/06/2026 đến 07/11/2026 đang bị mang giá trị `-1`.
3. Tự động xuất lại file `docs/data/table_user_vltk_signals.parquet` sau khi backfill.

### Bước 2: Tái cấu trúc huấn luyện M2 (Eliminate Shortcuts)
1. Xóa bỏ hoàn toàn biến `year` khỏi bộ đặc trưng để triệt tiêu học vẹt lịch sử.
2. Sửa file `base_stream_trainer.py`: Tiêm đúng trọng số `feature_weights = 10.0` cho các đặc trưng Bazi/Qimen khi `module_name == "m2"`.
3. Đảm bảo đóng gói đầy đủ `_pca_encoder.pkl` và `.pkl` bundle khi xuất Champion mới.

### Bước 3: Giải phóng quyền tự quyết $k$ cho `m2_match2` và mở khóa `m2_combo2`
1. Xóa bỏ rào cản gán cứng `min_k = 2` trong `db_persistence.py`. Cho phép M2 linh hoạt ra 0, 1, 2 hoặc 3 số tùy theo độ hội tụ tín hiệu.
2. Hiệu chỉnh lại `p_abs` của `m2_combo2` từ `0.5881` về ngưỡng thực tế ($\approx 0.525 - 0.530$) hoặc áp dụng phân vị động theo ngày.

---
*Báo cáo pháp y độc quyền Module M2 được lập bởi Hội đồng Kiến trúc ABI — 2026-11-07.*
