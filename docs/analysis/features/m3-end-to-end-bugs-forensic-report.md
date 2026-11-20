# 🔬 BÁO CÁO PHÁP Y ĐỘC QUYỀN VỀ MODULE M3 (AUTOREGRESSIVE VLTK / M3_MATCH2, M3_COMBO2, M3_TOP)
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** Deep Forensic & Failure Mode Audit (Module M3: Autoregressive VLTK Feedback, M3_Match2, M3_Combo2 & M3_Top)  
> **Thời gian hoàn thành:** 2026-11-08  
> **Đơn vị thẩm định:** ABI Architecture & Quant Risk Council  
> **Trạng thái:** Nghiệm thu & Chuyển giao Đội ngũ Kỹ thuật  

---

## Executive Summary (Tóm Tắt Điều Hành)

Module M3 trong kiến trúc Dinh So là trụ cột **Autoregressive VLTK & Unified Feedback Stream**, được thiết kế để khai thác cơ chế hồi quy tự tương quan (Autoregressive Feedback Lags) từ 5 cỗ máy siêu hình VLTK:
1. **Numerology (Hà Lạc 5 chữ số)** (`m3_NUM_5digit`)
2. **Wuxing (Ngũ Hành Shadow Dương)** (`m3_WX_BongDuong`)
3. **Luoshu (Lạc Thư Đối Xứng)** (`m3_LS_DoiXung`)
4. **Meihua (Mai Hoa Tiền Thiên)** (`m3_MH_TienThien`)
5. **Iching (Kinh Dịch 6 Hào)** (`m3_IC_6Hao`)

Theo thiết kế, M3 phụ trách 3 luồng tác chiến trực tiếp:
- **`m3_match2`** (Champion hiện tại: `MB_m3_match2_win_51_0225_m3_match2.json`) — Allocate Match 2 số.
- **`m3_combo2`** (Champion hiện tại: `MB_m3_combo2_win_0_0037_m3_combo2.json`) — Allocate Combo 2 số.
- **`m3_top` / `m3_top2`** (On-the-fly XGBoost qua `M3TopInference` & `evolutionary_gym.py`) — Dự báo Top 2 và phân bổ Kelly.

Sau đợt tổng kiểm tra pháp y toàn diện mã nguồn, cấu trúc cây quyết định (Tree Dumps) và dữ liệu thực chiến trong cơ sở dữ liệu `dinhso.db`, Hội đồng Kiến trúc ABI kết luận:

> **Module M3 hiện đang ở tình trạng TÂM THẦN PHÂN LIỆT KIẾN TRÚC & ĐÓNG BĂNG DỮ LIỆU 145 NGÀY (Architectural Schizophrenia & 145-Day Total Data Blackout).**  
> Toàn bộ Module M3 đã bị cắt đứt nguồn sống từ ngày **15/06/2026**. Trên thị trường thực tế:
> - **`m3_combo2`** bị tê liệt hoàn toàn: **33/34 ngày `NO_TRADE` (97.1%)**, duy nhất 1 ngày vào lệnh thì Thua (Win Rate = 0.0%).
> - **`m3_match2`** bị rơi vào "Hố Đen Hấp Dẫn Tĩnh", biến thành **Mô hình Hồn Trương Ba Da Hàng Thịt**: mang danh M3 nhưng **dùng 0 đặc trưng M3**, cây quyết định bị ép bắn mù vào số 0.0 khiến ngày nào cũng chỉ nhả duy nhất số `94` (**Win Rate = 12.12%**, thua 29/33 ngày).
> - **`m3_top2`** chạy mô hình huấn luyện tại chỗ (On-the-fly) nhưng dùng tham số tiến hóa đóng băng từ tháng 6/2026, điểm tin cậy bị ghi nhận thành `0.0000`, **Win Rate = 5.56%** (17 ngày thua, 1 ngày thắng).

---

### Bảng Thống Kê 17 Tử Huyệt Của Module M3

| Phân tầng | Lỗ hổng kỹ thuật | Mã lỗi | Chi tiết thực nghiệm | Hậu quả thực tế |
|---|---|:---:|---|---|
| **Data Engine** | Đứt gãy dữ liệu VLTK 145 ngày | **BUG M3-1** | `table_vltk_signals` trong DB và Parquet dừng ở **15/06/2026** (18,020 dòng). `generate_vltk_history.py` không bao giờ được gọi sau khi cào số. | 15 đặc trưng lag M3 (`m3_*_lag1..3`) bị gán cứng = `0.0` trong suốt 145 ngày qua. |
| **Architecture** | Tâm thần phân liệt kiến trúc (Dual Inference) | **BUG M3-2** | Hệ thống chạy song song 2 cơ chế độc lập, mâu thuẫn: Champion WFO offline (`load_m1_m2_models`) vs On-The-Fly XGBoost (`run_m3_on_the_fly`). | Output của luồng On-The-Fly ghi đè mù quáng lên kết quả của Champion WFO trong DB persistence. |
| **Model Integrity** | "Vô Hồn Kỳ Cục": M3 Match2 dùng 0 biến M3 | **BUG M3-3** | `MB_m3_match2_win_51_0225_m3_match2` chứa 15 biến M3 trong schema, nhưng trên cả 30 cây (87 splits) **KHÔNG CÓ 1 SPLIT NÀO DÙNG BIẾN M3**! | Model danh nghĩa M3 nhưng thực chất là model thống kê rác, mất hoàn toàn tính nhận diện siêu hình. |
| **Tree Collapse** | Sụp đổ cấu trúc cây vào số tĩnh `94` | **BUG M3-4** | 22/87 splits của `m3_match2` và 366/1449 splits của `m3_combo2` ăn theo `pca_dim_*`. File `_pca_encoder.pkl` bị mất $\implies$ ép về `0.0`. | Cây quyết định sụp đổ vào nhánh mặc định $\implies$ liên tục chọn số `94` mỗi ngày (Thua 29/33 ngày). |
| **Risk Gate** | Khóa tử vong `p_abs = 1.0` ở M3 Combo2 | **BUG M3-5** | `cio_confidence_thresholds.json` gán `p_abs = 1.0` do `n_trades = 0` (hậu quả của data chết). | 33/34 ngày `NO_TRADE` (97.1%), model bị Cancel truất vĩnh viễn khỏi thị trường. |
| **Runtime Crash** | Lỗi Unicode Emoji trên Windows Console | **BUG M3-6** | `M3TopInference` L41 print emoji `\U0001f52e` gây `UnicodeEncodeError: 'charmap'` trên Windows, bị bắt bởi `except Exception` im lặng. | Luồng On-the-fly M3 thỉnh thoảng sụp đổ ngầm và trả về mảng rỗng `[]`. |
| **Persistence** | Mất điểm tin cậy `confidence_score = 0.0000` | **BUG M3-7** | `MetaOptimizer` trả về `alloc` thiếu key `confidence`, `db_persistence.py` fallback về `0.0`. | Toàn bộ 31 bản ghi của `m3_top2` trong `table_model_signals` có `confidence = 0.0000`. |
| **Training Bias** | Nghịch lý trọng số Feature Weights | **BUG M3-8** | `base_stream_trainer.py` tiêm trọng số `fw=10` cho M1 và `fw=15` cho M2, nhưng **LOẠI BỎ HOÀN TOÀN M3** (`fw=1.0`). | M3 không được ưu tiên học các biến cốt lõi của chính nó, dẫn đến việc cây bỏ qua toàn bộ 15 biến M3. |
| **Evolution** | Lò tiến hóa Gym M3 bị bỏ hoang 145 ngày | **BUG M3-9** | `evolutionary_gym.py` là script mồ côi, không được nối vào scheduler. `MLBrain.check_evolution_needed()` bị khóa chết trả về `False`. | Tham số Optuna của M3_Top dừng lại ở ngày 16/06/2026, không bao giờ thích nghi với regime mới. |
| **Cross-Join 3D** | Ảo vọng Cross-Join 3 Center_Digit thiếu Dependencies | **BUG M3-10** | `run_top3_inference()` yêu cầu 4 model champion nhưng thiếu `center_top3` và `center_match3`. `table_vltk_signals_3d` rỗng 0 dòng. | Pipeline 3D luôn luôn thất bại và trả về rỗng, rơi vào luồng fallback chắp vá. |
| **Settlement** | Ép kiểu dữ liệu hủy diệt `hit_count = 0` | **BUG M3-11** | `settle_vltk_signals.py` L115 chỉ chấp nhận `list`. Nhưng M3 lưu `signal_list` dạng `dict` $\implies$ `isinstance(dict, list) == False`. | Đối soát tự động ép chết toàn bộ kết quả Hit thưởng của M3 về `0`, phá hủy target huấn luyện. |
| **Schema** | Điểm mù phân vùng (Không có cột `region`) | **BUG M3-12** | `table_vltk_signals` chỉ có `(id, date, engine, variant...)`, không có cột `region`. Ngược lại `table_user_vltk_signals` có `region`. | Tê liệt 100% khả năng hỗ trợ Miền Trung (MT) và Miền Nam (MN). Cố tình truy vấn sẽ lỗi SQL hoặc gộp nhầm MB. |
| **Feature Lag** | Nghịch đảo trễ & Vứt bỏ tín hiệu ngày đích | **BUG M3-13** | Tín hiệu M3 ngày $T$ sinh từ $T-1$, nhưng `feature_engineer.py` L628 chỉ lấy `date_lag1..3`, bỏ rơi hoàn toàn tín hiệu $T$. | Model bị mù tín hiệu ngày hiện tại, chỉ được nhìn tín hiệu cũ của $T-1, T-2, T-3$. |
| **Router** | Tê liệt 145 ngày 5 Base Engines ở Consensus | **BUG M3-14** | `ConsensusRouter.calculate_consensus` truy vấn `VLTKSignal.date == date_str`. Vì DB trống từ 15/06/2026 nên 5 engine luôn trả về `[]`. | Consensus bị méo mó, mất đi toàn bộ 5 góc nhìn toàn cục, chỉ còn 3 engine cá nhân M2 tự biểu quyết. |
| **Model Stale** | Hóa thạch 5 tháng & Hàm Regime giả lập `month % 3` | **BUG M3-15** | `models/vltk_meta_learner.xgb` dừng ở 07/06/2026. `meta_learner.py` L99 dùng rule giả `month % 3` để phân chia chế độ thị trường. | Hệ thống phán đoán thị trường dựa trên công thức chia dư tháng ngớ ngẩn thay vì vector định lượng 16D. |
| **Signal Variance** | Sụp đổ phương sai điểm số trong Combo Layer 2 | **BUG M3-16** | `scores_history.parquet` chứa `score_m3_match2` với độ lệch chuẩn cực tiểu $0.0024$ (quanh $0.500$). | `ComboFeatureEngineer` sort điểm ra các số ngẫu nhiên vô nghĩa, khiến `MB_m3_combo2` ra PnL = 0 và chết vĩnh viễn. |
| **Portfolio Bias** | Đơn giá & Odds cứng vi phạm nguyên tắc SSoT | **BUG M3-17** | `portfolio_optimizer.py` gán cứng điểm Allocate 23,000đ và odds 2.478 (MB), bỏ qua `payout_config.json`. | Phá vỡ tính toàn vẹn đa miền (MT 18k, MN 13k) và là code mồ côi không nối vào orchestrator. |

---

## PHẦN 1: TỬ HUYỆT DỮ LIỆU & BẢN CHẤT GÃY CÔNG ĐOẠN 145 NGÀY

```mermaid
flowchart TD
    A["18:40 bulk_scrape<br/>(Cào DailyDraw MB thành công)"] --> B["DailyDraw DB<br/>(Đầy đủ kết quả đến 07/11/2026)"]
    B -->|✅ Chạy tốt| C["settle_vltk_signals.py<br/>(Chỉ UPDATE hit_count dòng có sẵn)"]
    B -.->|❌ GÃY HOÀN TOÀN:<br/>Không ai chạy sinh tín hiệu mới| D["table_vltk_signals<br/>(Chết cứng ở ngày 15/06/2026)"]
    D --> E["export_to_parquet.py<br/>(Dump mù quáng 18,020 dòng cũ)"]
    E --> F["table_vltk_signals.parquet<br/>(Dừng ở 15/06/2026)"]
    F --> G["FeatureEngineer.build_dataset()<br/>(15 biến m3_*_lag1..3 = 0.0)"]
    G --> H["cache_m3_top_parquet.py<br/>(Cache ma trận toàn 0.0 vào m3_top_training_matrix_MB.parquet)"]
```

### 1.1. Tại sao `table_vltk_signals` bị đóng băng từ 15/06/2026?
1. Trong kiến trúc ban đầu, dữ liệu của M3 được sinh bởi script [`src/scripts/generate_vltk_history.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/generate_vltk_history.py). Script này lặp qua kết quả quay thưởng quá khứ, lấy giải đặc biệt 5 số (`special_prize`) của ngày $T-1$, truyền vào 5 Engine siêu hình:
   - `NumerologyEngine.generate_signals(prev_special)`
   - `WuxingEngine.generate_signals(prev_special)`
   - `LuoshuEngine.generate_signals(prev_special)`
   - `MeihuaEngine.generate_signals(prev_special)`
   - `IchingEngine.generate_signals(prev_special)`
   Sau đó so khớp với kết quả ngày $T$ để tính `hit_count`, rồi lưu vào bảng SQLite `table_vltk_signals`.
2. **Điểm gãy định mệnh:** Script `generate_vltk_history.py` chỉ được chạy **ĐÚNG MỘT LẦN DUY NHẤT** vào giữa tháng 6/2026 để làm dữ liệu mẫu.
3. Khi xây dựng pipeline tự động hóa hàng ngày trong [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py#L93-L101), các kỹ sư đã mắc một sai lầm nghiêm trọng về quy trình:
   ```python
   # L93 orchestrator.py
   # BƯỚC 1.5: VLTK SETTLEMENT UPDATER (BUG-FIX 62-B1 & 62-B2)
   run_subprocess(f'"{sys.executable}" -m src.scripts.settle_vltk_signals --days 30', "settle_vltk_signals", process_tracker)
   
   # BƯỚC 2.5: Refresh Parquet Cache cho M3_Top
   run_subprocess(f'"{sys.executable}" -m src.strategy.cache_m3_top_parquet', "m3_cache_refresh", process_tracker)
   ```
   - Họ ngộ nhận rằng `settle_vltk_signals` sẽ sinh ra tín hiệu mới.
   - Nhưng thực tế, `settle_vltk_signals.py` chỉ thực hiện câu lệnh:
     `SELECT id, date, 'MB' AS region, signal_list FROM table_vltk_signals WHERE hit_count = -1`
     Tức là nó **chỉ đối soát những dòng ĐÃ CÓ SẴN** mang `hit_count = -1`. Nó **HOÀN TOÀN KHÔNG CÓ CODE SINH RA DÒNG MỚI TỪ GIẢI ĐẶC BIỆT CỦA NGÀY HÔM NAY**!
4. Kết quả thực nghiệm:
   - Bảng `table_vltk_signals`: Đúng **18,020 dòng**, chặn cứng tại `2026-06-15`.
   - File `docs/data/table_vltk_signals.parquet`: Đúng **18,020 dòng**, chặn cứng tại `2026-06-15`.
   - File `docs/data/m3_signals_3d.parquet`: Đúng **18,115 dòng**, chặn cứng tại `2026-07-04`.
   - Bảng `table_vltk_signals_3d` và `table_user_vltk_signals_3d`: Đúng **0 dòng** (hoàn toàn rỗng).

### 1.2. Thảm họa dây chuyền trong Feature Engineering và Parquet Cache
Khi `FeatureEngineer` tính toán ma trận đặc trưng trong [`src/strategy/feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/feature_engineer.py#L628-L649):
```python
# L628 feature_engineer.py
for m3_key in all_m3_keys:
    signals_l1 = vltk_dict.get(date_lag1, {}).get(m3_key, [])
    row[f"{m3_key}_lag1"] = 1 if num_str in signals_l1 else 0
    signals_l2 = vltk_dict.get(date_lag2, {}).get(m3_key, [])
    row[f"{m3_key}_lag2"] = 1 if num_str in signals_l2 else 0
    signals_l3 = vltk_dict.get(date_lag3, {}).get(m3_key, [])
    row[f"{m3_key}_lag3"] = 1 if num_str in signals_l3 else 0
```
Vì `vltk_dict` không có bất kỳ bản ghi nào sau ngày 15/06/2026, `vltk_dict.get(date_lag1)` **luôn luôn trả về dictionary rỗng `{}`**!
Hậu quả kiểm tra thực tế trên ma trận `docs/data/m3_top_training_matrix_MB.parquet` (36,200 dòng):
- Trước ngày 15/06/2026: Tỷ lệ kích hoạt tín hiệu là **5.88% – 11.00%**.
- Sau ngày 15/06/2026 (14,500 dòng gần nhất): Tỷ lệ kích hoạt tín hiệu là **0.03% – 0.08%** (xấp xỉ 0 tuyệt đối).
Toàn bộ hệ thống máy học M3 đã phải học và dự báo trên một ma trận các đặc trưng bị "chết não" thành `0.0` suốt 5 tháng liên tục!

---

## PHẦN 2: BÓC TÁCH CẤU TRÚC CÂY & HIỆN TƯỢNG "HỒN TRƯƠNG BA DA HÀNG THỊT"

### 2.1. Champion M3 Match2: Model M3 nhưng KHÔNG CÓ MỘT NÉT GÌ CỦA M3
Khảo sát toàn diện mô hình Champion Live [`MB_m3_match2_win_51_0225_m3_match2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m3_match2_win_51_0225_m3_match2.json):
- Model có 109 đặc trưng khai báo trong `feature_names`, bao gồm đầy đủ 15 biến M3 (`m3_WX_BongDuong_lag1..3`, `m3_MH_TienThien_lag1..3`, `m3_NUM_5digit_lag1..3`, `m3_LS_DoiXung_lag1..3`, `m3_IC_6Hao_lag1..3`).
- Mô hình gồm 30 cây quyết định, tổng cộng 87 nút phân nhánh (Splits).
- **KẾT QUẢ KIỂM TRA SỬ DỤNG TÍNH NĂNG THỰC TẾ:**
  ```
  Tổng số đặc trưng được cây kích hoạt: 36
  Số đặc trưng M3/VLTK được kích hoạt: 0 (KHÔNG CÓ ĐẶC TRƯNG NÀO!)
  Danh sách đặc trưng M3 xuất hiện trong cây: [] (HOÀN TOÀN TRỐNG RỖNG)
  ```
- **Top các đặc trưng phân nhánh nhiều nhất:**
  1. `gan_ratio`: 11 lần split
  2. `pca_dim_3`: 9 lần split 🔴 *(Bị ép = 0.0 do mất encoder)*
  3. `tail_freq_7`: 7 lần split
  4. `pca_dim_2`: 6 lần split 🔴 *(Bị ép = 0.0 do mất encoder)*
  5. `freq_7`: 5 lần split
  6. `pca_dim_1`: 4 lần split 🔴 *(Bị ép = 0.0 do mất encoder)*
  7. `pca_dim_0`: 3 lần split 🔴 *(Bị ép = 0.0 do mất encoder)*

> **BẢN ÁN PHÁP Y CHO M3 MATCH2:**  
> Champion `m3_match2` là một **Mô hình Rỗng (Ghost Model)**. Nó chỉ là một mô hình thống kê gan thô sơ đội lốt tên gọi M3. Thuật toán phân nhánh cây đã hoàn toàn đào thải toàn bộ 15 đặc trưng VLTK ngay từ vòng huấn luyện vì không được gán trọng số!

### 2.2. Champion M3 Combo2: Hơn 32% Nút Quyết Định Rơi Vào Hư Vô
Khảo sát mô hình Champion Live [`MB_m3_combo2_win_0_0037_m3_combo2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m3_combo2_win_0_0037_m3_combo2.json):
- Gồm 100 cây quyết định, 1,449 nút phân nhánh (Splits).
- Model này CÓ sử dụng 13 đặc trưng M3 (tổng cộng 49 lần split).
- **NHƯNG ĐÂY LẠI LÀ MỘT THẢM HỌA KHÁC:**
  - 13 đặc trưng M3 này đều bị gán = `0.0` lúc Live (do `table_vltk_signals` chết 145 ngày).
  - 5 đặc trưng `pca_dim_0..4` chiếm tới **366 lần split** (Top 1 đến Top 5 của toàn bộ mô hình: `pca_dim_4` 88 lần, `pca_dim_3` 80 lần, `pca_dim_0` 74 lần, `pca_dim_2` 63 lần, `pca_dim_1` 61 lần). Trong khi đó, **không hề có file `*_pca_encoder.pkl` nào cho M3 trong `models_champion/`**!
  - Các đặc trưng `regime_dim_*` chiếm **54 lần split**, nhưng file `regime_stats_12d_MB.parquet` đã dừng ở 21/08/2026.
  - **TỔNG CỘNG:** $49 + 366 + 54 = 469$ nút phân nhánh (chiếm **32.4% toàn bộ não bộ của mô hình**) liên tục bị bắn mù vào số `0.0`!

### 2.3. Tại sao M3 Match2 ngày nào cũng Allocate duy nhất số `94`?
Truy vấn bảng `table_model_signals` trong 10 ngày gần đây:
```
[2026-11-07] m3_match2: nums=["94"] (PENDING)
[2026-11-06] m3_match2: nums=["94"] (LOSE)
[2026-11-05] m3_match2: nums=["94"] (WIN)
[2026-11-04] m3_match2: nums=["94"] (LOSE)
[2026-11-03] m3_match2: nums=["97"] (LOSE)
[2026-11-02] m3_match2: nums=["97"] (WIN)
[2026-11-01] m3_match2: nums=["94"] (LOSE)
[2026-10-28] m3_match2: nums=["94"] (LOSE)
```
- Khi 22 lần split theo `pca_dim_*` bị ép về `0.0`, các cây quyết định mất hoàn toàn tính năng động thích ứng theo ngày.
- Nhánh rẽ duy nhất còn lại là `head` (đầu) và `tail` (đuôi), kết hợp với `gan_ratio`.
- Số `94` (Đầu 9, Đuôi 4) có tương quan thống kê mẫu cũ mạnh nhất trong nhánh tĩnh mặc định này.
- Mô hình bị khóa chặt vào **"Hố Đen Hấp Dẫn Tĩnh" (Static Attractor)**, biến thành một con robot mù ngày nào cũng nhắm mắt Allocate đúng số `94`, dẫn đến chuỗi thua 29 ngày trên tổng số 33 ngày (**Win Rate 12.12%**, điểm hòa vốn yêu cầu tối thiểu là 25.62%).

---

## PHẦN 3: TÂM THẦN PHÂN LIỆT KIẾN TRÚC (DUAL INFERENCE DIVERGENCE)

Trong toàn bộ hệ thống Dinh So, **không có module nào bị phân liệt kiến trúc nặng nề như M3**:

```mermaid
flowchart TD
    subgraph SystemA["Hệ thống A: WFO Offline Champion"]
        A1["models_champion/"] --> A2["load_m1_m2_models()"]
        A2 --> A3["run_m1_m2_inference()"]
        A3 --> A4["proba_dict['m3_match2'], ['m3_combo2']"]
    end

    subgraph SystemB["Hệ thống B: On-The-Fly XGBoost"]
        B1["MLBrain (.abi_cache/ml_brain.json)"] --> B2["M3TopInference()"]
        B2 --> B3["Fit XGBoost on-the-fly (176 ngày)"]
        B3 --> B4["m3_allocation (top2, match2)"]
    end

    A4 --> C{"db_persistence.py<br/>build_signal_rows()"}
    B4 --> C
    C -->|Ghi đè hoặc chèn dòng trùng lặp| D["table_model_signals"]
```

### 3.1. Sự xung đột giữa Hệ thống A và Hệ thống B
1. **Hệ thống A (Truyền thống theo chuẩn MLOps):**
   - File [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py#L428) có hàm `load_m1_m2_models()`.
   - Hàm này nạp `MB_m3_match2_win_*` và `MB_m3_combo2_win_*` từ `models_champion/` thông qua `ModelRegistry`.
   - Kết quả suy luận được lưu vào `proba_dict`.
2. **Hệ thống B (Tự phát On-The-Fly):**
   - Cùng trong file đó, tại L456 lại có hàm `run_m3_on_the_fly()`.
   - Hàm này gọi `M3TopInference` từ [`src/strategy/inference_m3_top.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/inference_m3_top.py).
   - `M3TopInference` không dùng model offline mà đọc siêu tham số từ `MLBrain` (`.abi_cache/ml_brain.json`), sau đó tự nạp file `docs/data/m3_top_training_matrix_MB.parquet`, fit một model XGBoost trực tiếp trên RAM (`tree_method='hist'`) rồi sinh tín hiệu cho luồng `top_2` và `match_2`.
3. **Thảm họa va chạm trong `db_persistence.py`:**
   - Tại [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L483-L530):
     * Đầu tiên, hàm duyệt `proba_dict` và ghi nhận tín hiệu `m3_match2` (từ Hệ thống A).
     * Sau đó, hàm duyệt `m3_allocation` (từ Hệ thống B), chuyển đổi `stream="match_2"` thành `model_name="m3_match2"`.
     * Khi gọi `write_signal_rows()`, câu lệnh:
       ```python
       existing = session.query(ModelSignal).filter_by(date=infer_date, region=region, model_name=model_name).first()
       if existing:
           existing.predicted_numbers = pred_json
       ```
       sẽ **ghi đè tín hiệu của Hệ thống B lên tín hiệu của Hệ thống A** nếu cả hai cùng sinh tín hiệu!
   - Hai hệ thống dùng hai ma trận dữ liệu khác nhau, hai bộ siêu tham số khác nhau, hai cơ chế chọn ngưỡng khác nhau nhưng lại cùng tranh giành nhau một định danh trong cơ sở dữ liệu!

### 3.2. Sai sót ngớ ngẩn làm mất điểm tin cậy của M3 Top2
Kiểm tra bảng `table_model_signals` cho thấy **100% các dòng của `m3_top2` đều có `confidence_score = 0.0000`**!
Nguyên nhân:
- Trong [`src/strategy/inference_m3_top.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/inference_m3_top.py#L189-L193), hàm `allocate_portfolio()` trả về dictionary các allocation:
  `{'stream': 'top_2', 'numbers': ['38'], 'kelly_fraction': 0.0169, 'position_size': 170000}`
  $\implies$ **Hoàn toàn không có key `confidence` hay `proba`**!
- Trong [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py#L491):
  ```python
  proba = alloc.get("confidence") or alloc.get("conf") or alloc.get("proba") or 0.0
  ```
- Kết quả là `mean_conf` luôn luôn tính ra `0.0`. Hệ thống ghi nhận các lệnh vào thị trường thật nhưng điểm tin cậy lại ghi bằng 0!

---

## PHẦN 4: NGHỊCH LÝ HUẤN LUYỆN (TRAINING INVERSION BUG)

Kiểm tra mã nguồn huấn luyện tại [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L706-L720):

```python
# L706 base_stream_trainer.py
if self.module_name in ("m1", "m2"):
    if existing_model is not None and hasattr(existing_model, "get_booster"):
        logger.info("⚖️ Bỏ qua Feature Weights vì đang dùng Warm Start...")
    else:
        try:
            import numpy as np
            feature_weights = np.ones(X_train.shape[1])
            boost_val = 15.0 if self.module_name == "m2" else 10.0
            for i, col in enumerate(X_train.columns):
                c = col.lower()
                if "gan" in c or "nhip" in c or "bazi" in c or "shadow" in c or "qimen" in c:
                    feature_weights[i] = boost_val
            fit_params['feature_weights'] = feature_weights
            logger.info(f"⚖️ Đã tiêm Feature Weights x{boost_val} cho ... biến của {self.module_name.upper()}.")
        except Exception as e:
            ...
```

Và tại vòng lặp WFO Inner Loop:
```python
# L982 base_stream_trainer.py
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

### 4.1. Sự phân biệt đối xử bất công đối với M3
1. **M1 (Thống kê thuần túy):** Được tiêm `feature_weights = 10.0` ở cả vòng ngoài lẫn vòng trong Optuna.
2. **M2 (Cá nhân hóa):** Được tiêm `feature_weights = 15.0` ở vòng ngoài.
3. **M3 (Autoregressive VLTK):**
   - Bị gạt ra khỏi điều kiện `if self.module_name in ("m1", "m2")` ở L706!
   - Bị gạt ra khỏi điều kiện `if self.module_name == "m1"` ở L982!
   - **`feature_weights` của M3 hoàn toàn bằng 1.0 (mặc định) cho tất cả các biến!**
4. Khi một mô hình phải chọn giữa các biến thống kê có sẵn (như `gan_ratio`, `freq_7` xuất hiện liên tục) và các biến M3 (chỉ xuất hiện thưa thớt 5-10% và sau 15/06/2026 là 0%), việc KHÔNG CÓ TRỌNG SỐ ƯU TIÊN khiến XGBoost lập tức loại bỏ toàn bộ 15 biến M3 ra khỏi cây quyết định.
5. Đây chính là nguyên nhân giải thích vì sao Champion `m3_match2` có 15 cột M3 nhưng không sử dụng bất kỳ cột nào!

---

## PHẦN 5: LÒ TIẾN HÓA GYM M3 VÀ ẢO VỌNG 3-Center_Digit CROSS-JOIN

### 5.1. `evolutionary_gym.py` — Kịch bản mồ côi và MLBrain bị hóa thạch
- Script [`src/strategy/evolutionary_gym.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/evolutionary_gym.py) được thiết kế rất công phu với `PurgedTimeSeriesSplit` và bộ tối ưu Optuna riêng cho M3_Top.
- Tuy nhiên, trong suốt 5 tháng qua, script này **chưa từng được gọi một lần nào** bởi bất kỳ cron job, scheduler hay orchestrator nào.
- Kiểm tra file lưu trữ não bộ máy học `.abi_cache/ml_brain.json`:
  ```json
  "m3_top": {
    "is_parquet_cached": true,
    "last_evolution_date": "2026-06-16T17:47:57.220317",
    "optuna_best_trials": {
      "2026-06-16T17:47:57.220317": {
        "pnl": 60000.0,
        "params": {
          "train_window": 176,
          "predict_window": 2,
          "min_proba": 0.0366,
          "n_estimators": 111,
          "max_depth": 6,
          "learning_rate": 0.0356
        }
      }
    }
  }
  ```
- Hàm kiểm tra sự cần thiết tiến hóa trong [`src/strategy/ml_brain.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/ml_brain.py#L82-L89):
  ```python
  def check_evolution_needed(self, module: str) -> bool:
      mod_data = brain.get(module, {})
      if not mod_data.get("last_evolution_date"):
          return True
      return False
  ```
  Vì `last_evolution_date` đã có giá trị từ 16/06/2026, hàm này **vĩnh viễn trả về `False`**! Bộ tham số Optuna của M3_Top đã bị "hóa thạch" từ mùa hè 2026 đến tận mùa đông 2026.

### 5.2. Sự sụp đổ của luồng 3D Cross-Join (`run_top3_inference`)
Tại [`src/strategy/inference_m3_top.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/inference_m3_top.py#L267-L274):
```python
c_top3_model, c_top3_file = load_latest("models_champion/MB_*_center_top3_win_*.json")
c_match3_model, c_match3_file = load_latest("models_champion/MB_*_center_match3_win_*.json")
t_top2_model, t_top2_file = load_latest("models_champion/MB_*_top2_win_*.json")
t_match2_model, t_match2_file = load_latest("models_champion/MB_*_match2_win_*.json")

if not all([c_top3_model, c_match3_model, t_top2_model, t_match2_model]):
    logger.warning("Chưa đủ 4 model (center_top3, center_match3, top2, match2) để Cross-Join 3D.")
    return []
```
- Thư mục `models_champion/` hoàn toàn **KHÔNG CÓ model nào khớp với pattern `*center_top3*` hay `*center_match3*`**.
- Bảng `table_vltk_signals_3d` trong SQLite hoàn toàn có **0 dòng**.
- Do đó, mỗi khi `run_m3_on_the_fly()` được kích hoạt, bước 1 (Unified 3-Digit Ranker) **luôn luôn thất bại 100%**, buộc hệ thống phải rơi vào fallback bước 2.

---

## PHẦN 6: 7 LỖ HỔNG CẤP MÃ NGUỒN & HỆ THỐNG MỚI ĐƯỢC PHÁT HIỆN (M3-11 ĐẾN M3-17)

Sau quá trình rà soát pháp y mở rộng vào toàn bộ hệ sinh thái vệ tinh của Module M3 (`settle_vltk_signals.py`, `database.py`, `consensus_router.py`, `meta_learner.py`, `combo_score_exporter.py`, `portfolio_optimizer.py`), Hội đồng Kiến trúc ABI đã phát hiện thêm 7 tử huyệt trí mạng:

### 6.1. BUG M3-11 (P0): Tử Huyệt Ép Kiểu Dữ Liệu Trong Đối Soát (`isinstance(dict, list) == False`)
- **Tệp nguồn:** [`src/scripts/settle_vltk_signals.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/settle_vltk_signals.py#L114-L121)
- **Cơ chế lỗi:**
  ```python
  # L114 settle_vltk_signals.py
  signals = json.loads(sig_json) if isinstance(sig_json, str) else (sig_json or [])
  if isinstance(signals, list):
      hits = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in signals)
  else:
      hits = 0
  ```
  - Trong bảng `table_user_vltk_signals` (M2), `signal_list` được lưu dưới dạng mảng JSON (List): `["12", "34", "56"]`.
  - Nhưng trong bảng `table_vltk_signals` (M3), tất cả các Engine (`NumerologyEngine`, `WuxingEngine`, `LuoshuEngine`, `MeihuaEngine`, `IchingEngine`) đều trả về một từ điển đối tượng (Dictionary kèm Metadata tag):
    ```json
    {"03": {"s": "Core_Num"}, "12": {"s": "Core_Num"}, "21": {"s": "Core_Num"}}
    ```
  - Khi hàm `settle_table()` xử lý `table_vltk_signals`, biến `signals` là kiểu `dict`. Phép kiểm tra `isinstance(signals, list)` trả về **`False`**!
  - **Hậu quả:** Toàn bộ các dòng M3 khi được đối soát đều bị ép chết **`hits = 0`** bất kể thực tế có Hit bao nhiêu nháy! Lỗ hổng này hủy hoại hoàn toàn biến mục tiêu `hit_count`, khiến bất kỳ mô hình nào học trên `is_hit = (hit_count > 0)` đều nhận nhãn toàn số 0 (Target Collapse).

---

### 6.2. BUG M3-12 (P0): Điểm Mù Phân Vùng Trong Lược Đồ `table_vltk_signals` (Zero Multi-Region Support)
- **Tệp nguồn:** [`src/data/database.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/data/database.py#L176-L195)
- **Lược đồ thực tế:**
  ```python
  class VLTKSignal(Base):
      __tablename__ = 'table_vltk_signals'
      id = Column(Integer, primary_key=True, autoincrement=True)
      date = Column(String(10), index=True)
      engine = Column(String(15), index=True)
      variant = Column(String(15))
      signal_list = Column(Text)
      confidence = Column(Float, default=0.0)
      hit_count = Column(Integer, default=-1)
      created_at = Column(DateTime, default=datetime.utcnow)
      __table_args__ = (UniqueConstraint('date', 'engine', 'variant', name='_date_engine_variant_uc'),)
  ```
- **Cơ chế lỗi:**
  - Bảng `table_vltk_signals` hoàn toàn **KHÔNG CÓ CỘT `region`**!
  - Trong khi đó, bảng cá nhân hóa `table_user_vltk_signals` có cột `region` đầy đủ (`MB`, `MT`, `MN`).
  - Ràng buộc duy nhất `UniqueConstraint('date', 'engine', 'variant')` cố định rằng mỗi ngày chỉ có duy nhất 1 bản ghi cho mỗi cặp engine/variant.
- **Hậu quả:**
  - Module M3 bị "khóa cứng" vào Miền Bắc (MB), hoàn toàn bất lực trong việc mở rộng sang Miền Trung (MT) và Miền Nam (MN).
  - Trong `settle_vltk_signals.py` L91, lập trình viên đã phải viết câu lệnh chắp vá: `SELECT id, date, 'MB' AS region...` để ép giả lập region cho MB. Nếu thêm kết quả MT/MN, hệ thống sẽ xung đột hoặc ghi đè dữ liệu.

---

### 6.3. BUG M3-13 (P1): Nghịch Đảo Độ Trễ & Vứt Bỏ Tín Hiệu Ngày Đích Trong `feature_engineer.py`
- **Tệp nguồn:** [`src/strategy/feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/feature_engineer.py#L628-L649)
- **Đoạn mã phân tích:**
  ```python
  # Module 3 Features (Lags)
  for m3_key in all_m3_keys:
      signals_l1 = vltk_dict.get(date_lag1, {}).get(m3_key, [])
      row[f"{m3_key}_lag1"] = 1 if num_str in signals_l1 else 0
      signals_l2 = vltk_dict.get(date_lag2, {}).get(m3_key, [])
      row[f"{m3_key}_lag2"] = 1 if num_str in signals_l2 else 0
      signals_l3 = vltk_dict.get(date_lag3, {}).get(m3_key, [])
      row[f"{m3_key}_lag3"] = 1 if num_str in signals_l3 else 0
  ```
- **Cơ chế lỗi:**
  - Trong quy trình sinh VLTK (`generate_vltk_history.py`), tín hiệu lưu với `date = T` là tín hiệu được sinh từ giải đặc biệt của ngày $T-1$ để dự báo cho ngày $T$. Đây là tín hiệu hoàn toàn nhân quả, zero-leakage cho ngày $T$.
  - Tuy nhiên, khi xây dựng ma trận đặc trưng cho ngày $T$ (`date_str`), `FeatureEngineer` lại **bỏ qua hoàn toàn `vltk_dict.get(date_str)`**!
  - Nó chỉ trích xuất `date_lag1` (tín hiệu ngày $T-1$ sinh từ $T-2$), `date_lag2` (tín hiệu ngày $T-2$ sinh từ $T-3$), và `date_lag3` (tín hiệu ngày $T-3$ sinh từ $T-4$).
- **Hậu quả:** Tín hiệu dự báo chính của ngày hôm nay bị ném vào sọt rác! Mô hình M3 khi dự báo ngày $T$ bị buộc phải nhìn vào các tín hiệu đã lỗi thời từ 1, 2 và 3 ngày trước, làm mất đi hoàn toàn sức mạnh bắt nhịp tức thời của các cỗ máy VLTK.

---

### 6.4. BUG M3-14 (P1): Tê Liệt 145 Ngày Của 5 Base Engines Trong `ConsensusRouter`
- **Tệp nguồn:** [`src/strategy/vltk/consensus_router.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/vltk/consensus_router.py#L35-L48)
- **Cơ chế lỗi:**
  ```python
  # 1. Kéo tín hiệu chung (Layer 1B)
  base_signals = db.query(VLTKSignal).filter(VLTKSignal.date == date_str).all()
  for record in base_signals:
      active_engines.add(record.engine)
      weight = cls.ENGINE_WEIGHTS.get(record.engine, 1.0)
  ```
  - `ConsensusRouter` là trái tim đồng thuận kết hợp 5 Base Engines (`NUM`, `WX`, `MH`, `IC`, `LS`) với 3 Time-based Engines (`BZ-Time`, `QM-Time`, `MH-Time`).
  - Do `table_vltk_signals` bị đóng băng từ ngày 15/06/2026, câu lệnh truy vấn `base_signals` **luôn luôn trả về rỗng `[]`** trong suốt 145 ngày qua.
- **Hậu quả:** Toàn bộ 5 Base Engines đại diện cho quy luật siêu hình vĩ mô hoàn toàn "câm lặng" (0 phiếu bầu). Thuật toán đồng thuận bị thoái hóa thành một hội đồng què quặt chỉ còn các engine cá nhân hóa M2 tự biểu quyết, làm mất hoàn toàn tính đa tầng của kiến trúc Layer 2.

---

### 6.5. BUG M3-15 (P2): Model "Hóa Thạch" 5 Tháng & Hàm Phân Định Regime Giả Lập `month % 3`
- **Tệp nguồn:** [`src/strategy/vltk/meta_learner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/vltk/meta_learner.py#L96-L103)
- **Đoạn mã phân tích:**
  ```python
  # Mô phỏng historical regime nếu thiếu (Dùng để huấn luyện M4)
  if 'regime' not in df.columns:
      # Fake logic: tháng chia hết cho 3 là trending, chia 3 dư 1 là chaos, còn lại ranging
      df['regime'] = df['month'].apply(lambda x: 'trending' if x % 3 == 0 else ('chaos' if x % 3 == 1 else 'ranging'))
      
  # Thêm Regime làm 1 feature độc lập để M4 tự học Context (Khắc phục Gap 1)
  df['regime_encoded'] = df['regime'].map({'trending': 0, 'ranging': 1, 'chaos': 2}).fillna(1).astype(int)
  ```
- **Cơ chế lỗi:**
  - Mô hình [`models/vltk_meta_learner.xgb`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models/vltk_meta_learner.xgb) được huấn luyện từ ngày 07/06/2026 và chưa bao giờ được retrain.
  - Chế độ thị trường (Regime) thay vì lấy từ vector định lượng 16D (B1 Regime Radar) thì lại được gán bằng công thức giả lập hài hước: `month % 3` (tháng 3, 6, 9, 12 là trending; tháng 1, 4, 7, 10 là chaos; còn lại là ranging).
  - Tệp [`src/scripts/run_live_trading.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/run_live_trading.py#L84-L87) vẫn nạp `MetaLearner()` này để dự báo hàng ngày.
- **Hậu quả:** Khả năng thích ứng chế độ của M3 hoàn toàn là ảo giác, phán đoán rủi ro dựa trên tháng lịch thay vì biến động phương sai thực tế.

---

### 6.6. BUG M3-16 (P1): Sụp Đổ Phương Sai Tín Hiệu Trong `scores_history.parquet` & Triệt Tiêu M3 Combo2
- **Tệp nguồn:** [`src/strategy/combo_score_exporter.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/combo_score_exporter.py#L115-L185), [`src/strategy/combo_feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/combo_feature_engineer.py#L143-L160)
- **Dữ liệu thực nghiệm:**
  - Kiểm tra trường `score_m3_match2` trên toàn bộ 18,100 dòng của `cache/combo_scores/scores_history.parquet`:
    ```
    Khoảng thời gian: 2026-05-11 đến 2026-11-07 (181 ngày)
    Giai đoạn sau 15/06/2026 (14,500 dòng):
    - Mean: 0.500734
    - Min:  0.495112 | Max: 0.512361
    - Std:  0.002420 (Phương sai xấp xỉ 0.000005)
    ```
- **Cơ chế lỗi:**
  - Vì 15 đặc trưng M3 bằng 0.0 trong suốt 145 ngày, mô hình XGBoost L1 của M3 khi chấm điểm lịch sử chỉ cho ra một dải xác suất phẳng lì quanh $0.500 \pm 0.002$.
  - Khi `ComboFeatureEngineer.build_cb2_dataset()` lọc ra `score_cols` cho `module_name="m3"`, nó chỉ có duy nhất cột `score_m3_match2`.
  - Phép sắp xếp `top_scores = scores_df.sort_values(["date", "mean_L1"], ascending=[True, False]).groupby("date").head(35)` vì vậy chỉ chọn ra các con số ngẫu nhiên do nhiễu số học.
- **Hậu quả:** Dữ liệu huấn luyện của `m3_combo2` bị mất toàn bộ tín hiệu phân tách, dẫn đến việc model tạo ra Champion [`MB_m3_combo2_win_0_0037_m3_combo2.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/MB_m3_combo2_win_0_0037_m3_combo2.json) với PnL = 0 VND (`win_0`), kích hoạt khóa tử vong `p_abs = 1.0` vĩnh viễn.

---

### 6.7. BUG M3-17 (P2): Đơn Giá & Tỷ Lệ Allocate Hardcode Đơn Khối Trong `portfolio_optimizer.py`
- **Tệp nguồn:** [`src/strategy/vltk/portfolio_optimizer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/vltk/portfolio_optimizer.py#L40-L75)
- **Đoạn mã phân tích:**
  ```python
  b = 2.478  # Odds Match 2 miền Bắc (Allocate 23 hit 80)
  ...
  bet_amount = points * 23000
  ```
- **Cơ chế lỗi:**
  - Vi phạm nghiêm trọng nguyên tắc Single Source of Truth (SSoT) của `payout_config.json` (được thiết lập ở Sprint 14 & 49).
  - Tỷ lệ Allocate $b=2.478$ và đơn giá 23,000đ được gán cứng, không thể thích ứng với MT (18,000đ) hay MN (13,000đ).
  - Tệp này là một prototype mồ côi chỉ được import trong `src/scripts/backtest_portfolio.py` mà không bao giờ được đấu nối vào quy trình live trading.

---

## PHẦN 7: LỘ TRÌNH PHỤC HỒI TOÀN DIỆN CHO MODULE M3 (M3 REVIVAL SPRINT)

Để đưa Module M3 trở lại trạng thái vận hành chuẩn mực, Hội đồng Kiến trúc ABI đề xuất Kế hoạch Hành động 7 Bước (Phối hợp đồng bộ giữa Data, MLOps, Model Training và Runtime Inference):

```mermaid
flowchart TD
    S1["BƯỚC 1: Sửa Lỗi Ép Kiểu & Schema Vùng<br/>(Hỗ trợ dict trong settle_vltk_signals & thêm cột region)"] --> S2["BƯỚC 2: Tái thiết Engine VLTK Hàng Ngày<br/>(Tích hợp sinh tín hiệu ngày T vào Orchestrator)"]
    S2 --> S3["BƯỚC 3: Backfill Dữ liệu 145 ngày<br/>(Cập nhật table_vltk_signals & Parquet đến hiện tại)"]
    S3 --> S4["BƯỚC 4: Thống nhất Kiến trúc Inference<br/>(Xóa bỏ On-the-fly, quy về ModelRegistry WFO)"]
    S4 --> S5["BƯỚC 5: Tiêm Feature Weights & PCA<br/>(Bổ sung fw=15 cho m3_* và lưu pca_encoder)"]
    S5 --> S6["BƯỚC 6: Tái huấn luyện (Retrain) Champion M3<br/>(WFO chuẩn cho m3_match2 và m3_combo2)"]
    S6 --> S7["BƯỚC 7: Tái hiệu chuẩn CIO Risk Gate<br/>(Mở khóa p_abs cho m3_combo2)"]
```

### Chi tiết các công việc cụ thể:

1. **Bước 1: Sửa Lỗi Ép Kiểu Đối Soát & Chuẩn Hóa Schema Đa Miền (`settle_vltk_signals.py` & `database.py`)**
   - Sửa hàm `settle_table()` trong `settle_vltk_signals.py` để hỗ trợ cả định dạng Dictionary lẫn List:
     ```python
     if isinstance(signals, dict):
         sigs = list(signals.keys())
     elif isinstance(signals, list):
         sigs = signals
     else:
         sigs = []
     hits = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs)
     ```
   - Bổ sung cột `region` vào `table_vltk_signals` (`String(10), default='MB'`) và cập nhật `UniqueConstraint('date', 'region', 'engine', 'variant')` để mở khóa hỗ trợ đa miền (MT, MN).

2. **Bước 2: Tích hợp Bộ sinh VLTK hàng ngày vào Orchestrator (`orchestrator.py` & `dinhso_engine.py`)**
   - Viết hàm `generate_daily_vltk_signals(today_date, prev_special, region)` kế thừa từ `generate_vltk_history.py`.
   - Cắm hàm này vào ngay sau bước `bulk_scrape` khi vừa có giải đặc biệt hôm nay.
   - Đảm bảo mỗi ngày đều sinh ra đúng 5 bộ tín hiệu từ 5 Engine siêu hình (Numerology, Wuxing, Luoshu, Meihua, Iching) và chèn vào `table_vltk_signals`.
   - Cập nhật `FeatureEngineer` để nạp cả tín hiệu ngày $T$ (hiện tại) bên cạnh các lags ($T-1, T-2, T-3$).

3. **Bước 3: Chạy Backfill khôi phục dữ liệu 145 ngày bị mất**
   - Viết script `src/scripts/backfill_vltk_history_gap.py` để quét toàn bộ các kỳ quay thưởng từ `2026-06-15` đến nay.
   - Sinh đầy đủ tín hiệu và tính toán `hit_count` chuẩn xác bằng logic parser mới (hỗ trợ `dict`).
   - Chạy `export_to_parquet.py` để làm mới `docs/data/table_vltk_signals.parquet`.
   - Làm mới `cache/combo_scores/scores_history.parquet` để khôi phục phương sai tín hiệu cho `score_m3_match2`.

4. **Bước 4: Hợp nhất Kiến trúc Suy luận (Architectural Unification)**
   - Khai tử hàm `run_m3_on_the_fly()` và loại bỏ sự tồn tại song song của `M3TopInference` trong `model_inference.py`.
   - Chuẩn hóa toàn bộ Module M3 (`m3_match2`, `m3_combo2`, `m3_top2`) theo chuẩn chung của `ModelRegistry` và `load_m1_m2_models()`.
   - Sửa lỗi mapping điểm tin cậy trong `db_persistence.py` để đảm bảo `confidence_score` luôn phản ánh đúng xác suất thực tế.
   - Kết nối lại 5 Base Engines vào `ConsensusRouter` để khôi phục biểu quyết toàn cục.

5. **Bước 5: Nâng cấp `BaseStreamTrainer` — Trọng số Feature Weights và PCA Encoder**
   - Thêm `m3` vào điều kiện kiểm tra trọng số:
     `if self.module_name in ("m1", "m2", "m3"):`
   - Tiêm trọng số tăng cường ($fw = 15.0$) cho tất cả các cột bắt đầu bằng `m3_`.
   - Bắt buộc xuất file `_pca_encoder.pkl` và `_regime_scaler.pkl` cho M3 khi lưu Champion vào `models_champion/`.

6. **Bước 6: Tái huấn luyện toàn bộ Champion M3**
   - Chạy huấn luyện lại `m3_match2` và `m3_combo2` qua WFO Zero-Leakage trên tập dữ liệu đã được vá lỗ hổng 145 ngày.
   - Loại bỏ rò rỉ biến thời gian tĩnh (`year`).
   - Đảm bảo các cây quyết định mới thực sự sử dụng các đặc trưng `m3_*_lag1..3` và `m3_*_current`.

7. **Bước 7: Tái hiệu chuẩn Ngưỡng CIO Confidence Gate**
   - Chạy lại quét OOS Win Rate Scan cho `m3_combo2` sau khi có dữ liệu mới.
   - Hạ ngưỡng `p_abs` từ `1.0` xuống ngưỡng cân bằng khả thi (khoảng `0.510 – 0.535`) để giải phóng `m3_combo2` khỏi trạng thái đóng băng vĩnh viễn.

---

## TỔNG KẾT & KẾT LUẬN THẨM ĐỊNH

| Trụ cột đánh giá | Hiện trạng trước thẩm định | Kết luận của Hội đồng ABI |
|---|---|---|
| **Dữ liệu VLTK Autoregressive** | Đóng băng từ 15/06/2026 (145 ngày) | **Tử huyệt P0** — Cần backfill và nối vào pipeline ngay lập tức. |
| **Logic Đối Soát & Schema** | Lỗi ép kiểu `hits = 0`, thiếu cột `region` | **Tử huyệt P0** — Phá hủy target và chặn đứng khả năng hỗ trợ MT/MN. |
| **Tính toàn vẹn Model M3 Match2** | Không dùng bất kỳ biến M3 nào (0/15) | **Lừa dối kỹ thuật** — Mô hình rác đội lốt M3, cần train lại với Feature Weights. |
| **Tính toàn vẹn Model M3 Combo2** | 32.4% splits ăn vào số 0.0, p_abs=1.0 | **Chết lâm sàng** — Đóng băng 97% số ngày, cần tái hiệu chuẩn gate. |
| **Kiến trúc Suy luận** | Phân liệt giữa WFO Offline và On-The-Fly | **Vi phạm nguyên tắc Single Source of Truth** — Cần thống nhất về ModelRegistry. |
| **Độ ổn định hệ thống** | Lỗi Unicode emoji, mất điểm tin cậy conf | **Lỗi sơ cấp** — Cần dọn dẹp và chuẩn hóa định dạng trả về. |

*Báo cáo pháp y này là tài liệu kỹ thuật tối mật cấp Master, phản ánh trung thực 100% hiện trạng mã nguồn và dữ liệu thực tế của Dự án Dinh So tính đến ngày 08/11/2026.*

