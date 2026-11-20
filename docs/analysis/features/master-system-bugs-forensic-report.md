# 🏛️ ĐẠI BÁO CÁO PHÁP Y TOÀN DIỆN HỆ THỐNG: DANH MỤC TỔNG THỂ TẤT CẢ CÁC LỖ HỔNG & TỬ HUYỆT KỸ THUẬT (M1, M2, M3, M4, ALLOCATOR, PORTFOLIO & DATA PIPELINE)

> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** Master System-Wide Deep Forensic & Root-Cause Audit (Toàn bộ 7 Tầng Kiến Trúc)  
> **Thời gian hoàn thành:** 2026-11-08  
> **Đơn vị thẩm định:** ABI Architecture & Quant Risk Council  
> **Trạng thái:** Nghiệm thu Master & Chuyển giao Hội đồng Kỹ thuật  

---

## EXECUTIVE SUMMARY: BỨC TRANH THỰC TRẠNG TOÀN DIỆN CỦA HỆ THỐNG

Sau chuỗi điều tra pháp y sâu nhất trong lịch sử dự án trên từng dòng mã nguồn, từng file Parquet, từng bảng cơ sở dữ liệu SQLite `dinhso.db` và toàn bộ các cây quyết định XGBoost (Tree Dumps), Hội đồng ABI chính thức công bố:

> **TOÀN BỘ HỆ THỐNG GIAO DỊCH TỰ ĐỘNG DINH SO ĐANG Ở TRẠNG THÁI "CHẾT LÂM SÀNG KỸ THUẬT & SỤP ĐỔNG HÀNG LOẠT TRÊN DIỆN RỘNG" (Technical Brain Death & Cascading System Failure).**  
>
> Không có bất kỳ một mô hình hay một danh mục nào đang tạo ra lợi nhuận thực tế trên thị trường:
> 1. **100% các mô hình Combo bị triệt tiêu:** `m3_combo2` (Win Rate 0.0%, 97.1% NO_TRADE), `m1_combo2` (Win Rate 6.06%, thua 31/33 ngày), `m2_combo2` (Win Rate 5.88%, đóng băng 64% thời gian).
> 2. **Module M4 (Top 2 Sniper) thua sạch 100% (28/28 ngày):** Bẫy toán học Noisy-OR thổi phồng xác suất lên 99.95%, dẫn đến chuỗi thua tuyệt đối không gỡ nổi 1 lần.
> 3. **Bộ não chỉ huy A_Allocator 2.0 hôn mê tuyệt đối 100% (35/35 ngày NO_TRADE):** Không thể phát ra bất kỳ quyết định nào do tensor đầu vào bị suy biến thành toàn 0.
> 4. **Hai Module cốt lõi M2 và M3 bị cắt đứt nguồn sống suốt 5 tháng (145 ngày):** Dữ liệu VLTK và Autoregressive dừng hoàn toàn ở ngày 15–17/06/2026. Hơn 50% quyết định của cây bị ép "bắn mù" vào số 0.0, khiến `m3_match2` ngày nào cũng nhắm mắt Allocate đúng số `94`, còn `m2_match2` bị khóa cứng $k=2$ Allocate toàn đuôi 4.
> 5. **Các Danh mục Phối hợp (`PF_MB_pa3`, `PF_MB_x2`, `PF_MB_x7`) bị nhiễm độc chùm:** Do M1 và M2 cung cấp các con số lệch lạc lặp đi lặp lại, các Portfolio bào mòn vốn người chơi với tỷ lệ thua 61% – 68%.

---

### Bảng Kiểm Kê Dữ Liệu Thực Chiến Toàn Diện (Trích Xuất Trực Tiếp Từ SQLite `table_model_signals`)

*Giai đoạn khảo sát: 28/09/2026 đến 07/11/2026 (40 ngày giao dịch liên tục)*

| STT | Cấu phần / Mô hình | Số ngày chạy | Thắng (WIN) | Thua (LOSE) | Đứng ngoài (NO_TRADE) | Win Rate Thực Tế | Ngưỡng Hòa Vốn Tối Thiểu | Đánh Giá Tình Trạng Kỹ Thuật |
|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|---|
| 1 | **`m4_top2`** | 29 | **0** | **28** | 0 | 🔴 **0.00%** | 1.43% | **Tử vong tuyệt đối:** Lỗi toán học Noisy-OR ảo 99.95% xác suất |
| 2 | **`a_allocator`** | 35 | **0** | **0** | **35** | ⚪ **0.00%** | 25.00% | **Hôn mê lâm sàng 100%:** Tensor đầu vào triệt tiêu thành 0 |
| 3 | **`m3_combo2`** | 34 | **0** | **1** | **33** | 🔴 **0.00%** | 10.00% | **Tê liệt hoàn toàn (97.1%):** Bị khóa tử vong $p\_abs = 1.0$ |
| 4 | **`m1_combo2`** | 34 | **2** | **31** | 0 | 🔴 **6.06%** | 10.00% | **Vỡ trận:** Thua 31/33 ngày do Train-Serve Skew nhãn đơn |
| 5 | **`m2_combo2`** | 47 | **1** | **16** | **30** | 🔴 **5.88%** | 10.00% | **Đóng băng 64%:** Ngưỡng $p\_abs = 0.5881$ bất khả thi |
| 6 | **`m3_top2`** | 31 | **1** | **17** | **12** | 🔴 **5.56%** | 1.43% | **Mù mẫm:** On-the-fly rỗng, điểm tin cậy ghi nhận = 0.0000 |
| 7 | **`m3_match2`** | 37 | **4** | **29** | 3 | 🔴 **12.12%** | 25.62% | **Hố đen hấp dẫn:** Dữ liệu chết, ngày nào cũng nhắm mắt Allocate `94` |
| 8 | **`m1_match2`** | 35 | **13** | **21** | 0 | 🟡 **38.24%** | 57.50% | **Bẫy âm vốn:** Bị ép Allocate chùm 3 số (Payout giảm còn 6.27:1) |
| 9 | **`m2_match2`** | 35 | **13** | **20** | 1 | 🟡 **39.39%** | 57.50% | **Khóa cứng $k=2$ (97.1%):** Cây sụp đổ ra dàn số đuôi 4 |
| 10 | **`PF_MB_x2`** | 29 | **9** | **19** | 0 | 🔴 **32.14%** | 50.00% | **Bào mòn vốn liên tục:** Âm kỳ vọng toán học |
| 11 | **`PF_MB_x7`** | 29 | **10** | **18** | 0 | 🔴 **35.71%** | 50.00% | **Bào mòn vốn liên tục:** Allocate dàn 7 số không đủ bù lỗ |
| 12 | **`PF_MB_pa3`** | 29 | **11** | **17** | 0 | 🟡 **39.29%** | 50.00% | **Nhiễm độc chùm:** Gom số tĩnh lệch lạc từ M1 và M2 |

---

## BẢN ĐỒ KIẾN TRÚC TỔNG THỂ CÁC ĐIỂM GÃY TỬ HUYỆT (7 TẦNG)

```mermaid
flowchart TD
    subgraph Layer1["TẦNG 1: DỮ LIỆU & ORCHESTRATION (DATA INGESTION)"]
        D1["DailyDraw MB<br/>(Cào số đều đặn)"]
        D2["table_user_vltk_signals<br/>🔴 20,610 dòng hit_count = -1 (M2 chết 143 ngày)"]
        D3["table_vltk_signals<br/>🔴 Chặn cứng tại 15/06/2026 (M3 chết 145 ngày)"]
        D4["regime_stats_12d_MB.parquet<br/>🔴 Dừng tại 21/08/2026 (Chết 77 ngày)"]
        D5["table_vltk_signals_3d<br/>🔴 Rỗng 0 dòng (Gãy 3D Cross-Join)"]
        D1 -.->|Quên updater| D2
        D1 -.->|Quên generator| D3
    end

    subgraph Layer2["TẦNG 2: ĐẶC TRƯNG (FEATURE ENGINEERING)"]
        F1["hit_rate_3d = 0.0 (M2)"]
        F2["m3_*_lag1..3 = 0.0 (M3)"]
        F3["pca_dim_0..4 = 0.0 (Mất file encoder)"]
        F4["regime_dim_0..15 = 0.0 (Parquet chết)"]
        F5["Rò rỉ biến tĩnh 'year' (Top 5 Gain)"]
        D2 --> F1
        D3 --> F2
        D4 --> F4
    end

    subgraph Layer3["TẦNG 3: HUẤN LUYỆN (MODEL TRAINING & WFO)"]
        T1["Nghịch lý Feature Weights: M1 được x10, M2/M3 bị bỏ rơi"]
        T2["Combo train nhãn đơn (Train-Serve Skew)"]
        T3["Lò Gym M3 mồ côi, MLBrain hóa thạch tháng 6/2026"]
        T4["Không có Isotonic/Platt Calibration cho 3D"]
        F1 & F2 & F3 & F4 & F5 --> T1 & T2
    end

    subgraph Layer4["TẦNG 4: SUY LUẬN & ĐIỀU ĐỘNG (INFERENCE & ALLOCATION)"]
        I1["M1 Match2: Bẫy Allocate chùm 3 số (Payout 6.27:1)"]
        I2["M2 Match2: Bẫy khóa cứng k=2 (97.1% dàn đuôi 4)"]
        I3["M3 Match2: Model rỗng 0/15 biến -> sụp vào số 94"]
        I4["M4 Top2: Noisy-OR thổi phồng xác suất 99.95%"]
        I5["Dual Inference Schizophrenia: WFO vs On-the-fly"]
        T1 & T2 & T3 & T4 --> I1 & I2 & I3 & I4 & I5
    end

    subgraph Layer5["TẦNG 5: CẦU DAO BẢO VỆ & NGƯỠNG (CONFIDENCE RISK GATES)"]
        G1["M3 Combo2: p_abs = 1.0 (Khóa tử vong 97%)"]
        G2["M2 Combo2: p_abs = 0.5881 (Đóng băng 64%)"]
        G3["A_Allocator: Hôn mê 100% (Tensor = 0)"]
        G4["M3 Top2: Ghi nhận confidence = 0.0000"]
        I1 & I2 & I3 & I4 & I5 --> G1 & G2 & G3 & G4
    end

    subgraph Layer6["TẦNG 6: THỰC THI DANH MỤC (PORTFOLIO EXECUTOR)"]
        P1["PF_MB_pa3: Gom số tĩnh 'm1:3 + m2:3'"]
        P2["PF_MB_x2 / x7: Bào mòn vốn liên tục"]
        P3["Nhiễm độc chéo từ các nhánh gãy"]
        G1 & G2 & G3 & G4 --> P1 & P2 & P3
    end

    subgraph Layer7["TẦNG 7: KẾT QUẢ THỰC TẾ (REAL-WORLD DISASTER)"]
        R1["THUA SẠCH TOÀN HỆ THỐNG<br/>TÀI KHOẢN BỊ BÀO MÒN LIÊN TỤC"]
        P1 & P2 & P3 --> R1
    end
```

---

## PHẦN 1: BÓC TÁCH TỬ HUYỆT MODULE M1 (STATISTICAL STREAM)
*Hồ sơ gốc:* [`docs/analysis/features/m1-end-to-end-bugs-forensic-report.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m1-end-to-end-bugs-forensic-report.md)

### 1.1. BUG M1-1: Bẫy Allocate Chùm 3 Số & Nghịch Lý Payout 6.27:1
- **Vấn đề:** Khi `m1_match2` đạt Win Rate 38.24% (13 ngày thắng / 35 ngày), người dùng ngỡ là có lãi. Nhưng trên thực tế, mô hình ngày nào cũng Allocate **chùm 3 số** (thay vì 1 số).
- **Cơ chế gãy:** 
  - Allocate 3 số tốn chi phí $3 \times 23k = 69k$ cho 1 điểm.
  - Khi Hit 1 nháy, tiền thưởng chỉ là $80k$.
  - Tỷ lệ Payout thực tế bị bóp nghẹt từ $3.48:1$ xuống còn **$1.16:1$**.
  - Ngưỡng hòa vốn bị đẩy từ $25.62\%$ lên **$57.50\%$**!
  - Kết quả: Thắng 13 ngày nhưng vẫn **lỗ ròng tiền thật**!

### 1.2. BUG M1-2: Rò Rỉ Biến Thời Gian Tĩnh `year` (Data Leakage)
- Trong tập huấn luyện, biến `year` đứng **Top 5 Gain (24.95)**. Mô hình học vẹt phân nhánh theo các năm cũ (2016–2024). Khi sang năm 2026, cây quyết định bị lệch pha hoàn toàn, phân nhánh vào các quy luật không còn tồn tại.

### 1.3. BUG M1-3: Bug Chuẩn Hóa Phân Vị $p\_abs > 1.0$ (Percentile Scale Bug)
- Giá trị $p\_abs$ trong một số file `_threshold.json` được lưu dưới dạng phần vị (0–100, ví dụ: 52.8) thay vì xác suất tuyệt đối (0.0–1.0). Khi bộ lọc so sánh xác suất thực tế (0.55) với 52.8, mô hình bị khóa tử vong không vào lệnh được.

### 1.4. BUG M1-4: M1 Combo2 Vỡ Trận Do Train-Serve Skew
- `m1_combo2` được huấn luyện bằng `BaseStreamTrainer` trên nhãn số đơn lẻ, nhưng khi chạy Live lại Allocate trên không gian cặp số. Mô hình thua **31/33 ngày (Win Rate 6.06%)**.

### 1.5. BUG M1-5: Mất File PCA Encoder & Regime 12D Đóng Băng
- `models_champion/` không có `*_pca_encoder.pkl` cho M1. File `regime_stats_12d_MB.parquet` dừng ở 21/08/2026 khiến các biến `pca_dim_*` và `regime_dim_*` đều bị gán = 0.0 lúc Live.

---

## PHẦN 2: BÓC TÁCH TỬ HUYỆT MODULE M2 (VLTK / ASTRO STREAM)
*Hồ sơ gốc:* [`docs/analysis/features/m2-end-to-end-bugs-forensic-report.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m2-end-to-end-bugs-forensic-report.md)

### 2.1. BUG M2-1: Dữ Liệu VLTK Cá Nhân Bị Đứt Xích 143 Ngày
- `dinhso_engine.py` cào kết quả quay thưởng mỗi ngày nhưng **bỏ quên việc đối soát và cập nhật `table_user_vltk_signals`**.
- Hơn **20,610 dòng dữ liệu gần đây mang nhãn mặc định `hit_count = -1`**.
- Hậu quả: Toàn bộ 20 đặc trưng `hit_rate_3d` trong `FeatureEngineer` bị triệt tiêu thành `0.0`.

### 2.2. BUG M2-2: Cây Quyết Định Bị "Bắn Mù" Vào Số 0.0 (Hơn 50% Splits)
- 100 cây quyết định của `m2_match2` có tới 72 lần split theo `pca_dim_4`, 32 lần theo `pca_dim_3`, 23 lần theo `regime_dim_0`, 22 lần theo `hit_rate_3d`...
- Tất cả các biến này đều bị ép = 0.0 lúc Live $\implies$ Các cây quyết định luôn rẽ vào nhánh mặc định, sụp đổ vào **dàn số đuôi 4 (`04, 14, 34, 44, 74, 94`) ngày này qua ngày khác**.

### 2.3. BUG M2-3: Bẫy Khóa Cứng $k=2$ Ở `m2_match2` (97.1% Số Ngày)
- Trong `db_persistence.py`, điều kiện `min_k = 2` tước bỏ quyền tự quyết của mô hình, ép mô hình ngày nào cũng phải Allocate đúng 2 số đuôi 4, gây thua lỗ 20/33 ngày.

### 2.4. BUG M2-4: Tê Liệt Lâm Sàng Ở `m2_combo2` (Đóng Băng 63.8%)
- CIO cache thiết lập $p\_abs = 0.5881$ trong khi mô hình chỉ đạt xác suất tối đa 0.552. Hậu quả: **30/47 ngày `NO_TRADE`**, khi lọt qua thì thua 16/17 ngày (Win Rate 5.88%).

---

## PHẦN 3: BÓC TÁCH TỬ HUYỆT MODULE M3 (AUTOREGRESSIVE VLTK)
*Hồ sơ gốc:* [`docs/analysis/features/m3-end-to-end-bugs-forensic-report.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m3-end-to-end-bugs-forensic-report.md)

### 3.1. BUG M3-1: Đứt Gãy Dữ Liệu 145 Ngày (`table_vltk_signals` Dừng Ở 15/06/2026)
- Script `generate_vltk_history.py` chỉ được chạy bằng tay 1 lần duy nhất vào tháng 6/2026.
- Trong `orchestrator.py`, không có bất kỳ dòng code nào sinh tín hiệu mới từ giải đặc biệt hôm nay.
- Bảng SQLite và file Parquet `table_vltk_signals.parquet` bị đóng băng ở đúng **18,020 dòng**.
- Toàn bộ 15 đặc trưng `m3_*_lag1..3` bị gán = `0.0` suốt 145 ngày.

### 3.2. BUG M3-2: Tâm Thần Phân Liệt Kiến Trúc (Dual Inference Schizophrenia)
- Hệ thống chạy song song 2 cơ chế độc lập, mâu thuẫn:
  - Hệ thống A: WFO Offline Champion (`load_m1_m2_models()`).
  - Hệ thống B: On-The-Fly XGBoost (`run_m3_on_the_fly()`).
- Trong `db_persistence.py`, kết quả của Hệ thống B ghi đè lên kết quả của Hệ thống A khi có sự trùng lặp key.

### 3.3. BUG M3-3: "Vô Hồn Kỳ Cục": M3 Match2 Dùng 0/15 Biến M3
- Khảo sát mô hình `MB_m3_match2_win_51_0225_m3_match2`: Schema có 15 cột M3, nhưng trên cả 30 cây (87 splits) **KHÔNG CÓ MỘT NÚT NÀO DÙNG BIẾN M3**!
- Model danh nghĩa M3 nhưng thực chất là model thống kê gan rác.

### 3.4. BUG M3-4: Cây Sụp Đổ Vào Số Tĩnh `94` (Mất PCA Encoder)
- 22/87 splits của `m3_match2` và 366/1449 splits của `m3_combo2` ăn theo `pca_dim_*`. Do mất encoder, toàn bộ biến bị ép = 0.0, khiến `m3_match2` **ngày nào cũng Allocate duy nhất số `94` (Thua 29/33 ngày, Win Rate 12.12%)**.

### 3.5. BUG M3-5: Khóa Tử Vong $p\_abs = 1.0$ Ở M3 Combo2
- Do data chết không có mẫu giao dịch hợp lệ, bộ tạo ngưỡng tự động gán $p\_abs = 1.0$, khóa chết mô hình **33/34 ngày `NO_TRADE` (97.1%)**.

### 3.6. BUG M3-6: Lỗi Unicode Emoji Trên Windows Console
- `M3TopInference` L41 print emoji `\U0001f52e` gây crash `UnicodeEncodeError`, bị `except Exception` nuốt lỗi làm luồng On-the-fly thỉnh thoảng sụp đổ ngầm.

### 3.7. BUG M3-7: Mất Điểm Tin Cậy `confidence_score = 0.0000`
- `MetaOptimizer` không trả về key `confidence`, khiến `db_persistence.py` ghi nhận 100% dòng của `m3_top2` có điểm tin cậy bằng 0.

### 3.8. BUG M3-8: Nghịch Lý Phân Biệt Đối Xử Feature Weights
- `base_stream_trainer.py` tiêm trọng số $fw=10$ cho M1 và $fw=15$ cho M2, nhưng **LOẠI BỎ HOÀN TOÀN M3** ($fw=1.0$), khiến cây bỏ qua toàn bộ biến VLTK.

### 3.9. BUG M3-9: Lò Tiến Hóa Gym M3 Bị Bỏ Hoang & MLBrain Hóa Thạch
- `evolutionary_gym.py` là script mồ côi, không được nối vào scheduler. `MLBrain.check_evolution_needed()` bị khóa chết trả về `False` do `last_evolution_date` từ 16/06/2026. Tham số Optuna bị đóng băng suốt 5 tháng.

### 3.10. BUG M3-10: Ảo Vọng 3D Cross-Join Thiếu Dependencies
- `run_top3_inference()` yêu cầu 4 model champion nhưng thiếu `center_top3` và `center_match3`. `table_vltk_signals_3d` rỗng 0 dòng $\implies$ Luồng 3D Ranker luôn luôn thất bại 100%.

### 3.11. BUG M3-11: Tử Huyệt Ép Kiểu Dữ Liệu Trong Đối Soát (`isinstance(dict, list) == False`)
- `settle_vltk_signals.py` L115 chỉ chấp nhận `list`. Nhưng M3 lưu `signal_list` dạng `dict` $\implies$ `isinstance(dict, list) == False`. Đối soát tự động ép chết toàn bộ kết quả Hit thưởng của M3 về `0`, phá hủy target huấn luyện.

### 3.12. BUG M3-12: Điểm Mù Phân Vùng Trong Lược Đồ `table_vltk_signals`
- `table_vltk_signals` chỉ có `(id, date, engine, variant...)`, không có cột `region`. Tê liệt 100% khả năng mở rộng sang Miền Trung (MT) và Miền Nam (MN).

### 3.13. BUG M3-13: Nghịch Đảo Trễ & Vứt Bỏ Tín Hiệu Ngày Đích Trong `feature_engineer.py`
- Tín hiệu M3 ngày $T$ sinh từ $T-1$, nhưng `feature_engineer.py` L628 chỉ lấy `date_lag1..3`, bỏ rơi hoàn toàn tín hiệu $T$. Model bị mù tín hiệu ngày hiện tại, chỉ được nhìn tín hiệu cũ của $T-1, T-2, T-3$.

### 3.14. BUG M3-14: Tê Liệt 145 Ngày Của 5 Base Engines Trong `ConsensusRouter`
- `ConsensusRouter.calculate_consensus` truy vấn `VLTKSignal.date == date_str`. Vì DB trống từ 15/06/2026 nên 5 base engine luôn trả về `[]`. Consensus bị méo mó, mất đi toàn bộ 5 góc nhìn toàn cục.

### 3.15. BUG M3-15: Model Hóa Thạch 5 Tháng & Hàm Phân Định Regime Giả Lập `month % 3`
- `models/vltk_meta_learner.xgb` dừng ở 07/06/2026. `meta_learner.py` L99 dùng rule giả `month % 3` để phân chia chế độ thị trường. Hệ thống phán đoán thị trường dựa trên tháng chia hết cho 3 thay vì vector định lượng 16D.

### 3.16. BUG M3-16: Sụp Đổ Phương Sai Điểm Số Trong `scores_history.parquet` & Triệt Tiêu M3 Combo2
- `scores_history.parquet` chứa `score_m3_match2` với độ lệch chuẩn cực tiểu $0.0024$ (quanh $0.500$). `ComboFeatureEngineer` sort điểm ra các số ngẫu nhiên vô nghĩa, khiến `MB_m3_combo2` ra PnL = 0 và chết vĩnh viễn.

### 3.17. BUG M3-17: Đơn Giá & Odds Cứng Vi Phạm Nguyên Tắc SSoT
- `portfolio_optimizer.py` gán cứng điểm Allocate 23,000đ và odds 2.478 (MB), bỏ qua `payout_config.json`. Phá vỡ tính toàn vẹn đa miền và là code mồ côi không nối vào orchestrator.

---

## PHẦN 4: BÓC TÁCH TỬ HUYỆT MODULE M4 (TOP 2 SNIPER)

### 4.1. BUG M4-1: Bẫy Toán Học Noisy-OR Thổi Phồng Xác Suất Lên 99.95%
- `Top2Marginalizer` áp dụng công thức Noisy-OR trên các logits 3D thô chưa chuẩn hóa:
  $$P(\text{last2} = d) = 1 - \prod_{c=0}^9 \Big(1 - P(c \cdot 100 + d)\Big)$$
- Khi 10 số 3D có xác suất thô $0.20 - 0.40$, công thức giả định độc lập đã đẩy xác suất 2D lên tới **`0.9866` đến `0.9995` (99.95%)**!
- Trong thực tế, xác suất Hit Giải Đặc Biệt chỉ là **1.0%** (1/100).
- Hệ thống lầm tưởng là "kèo thơm chắc thắng", vào lệnh liên tục và **THUA TRẮNG 28/28 NGÀY (WIN RATE 0.0%)**!

---

## PHẦN 5: BÓC TÁCH TỬ HUYỆT A_ALLOCATOR 2.0 & SWARM CONSENSUS

### 5.1. BUG AL-1: Não Chỉ Huy Hôn Mê Tuyệt Đối 100% (35/35 Ngày NO_TRADE)
- Trong suốt 35 ngày qua, `a_allocator` không ra được một lệnh nào.
- Nguyên nhân: Ma trận xác suất đầu vào từ các Stream con bị suy biến (do các gate chặn hoặc dữ liệu 0.0), khiến tensor tính toán của bộ chỉ huy rơi vào trạng thái rỗng/bằng 0, kích hoạt cơ chế Veto an toàn không vào lệnh.

### 5.2. BUG AL-2: Xung Đột Cache Key Bầy Đàn Giữa Các Vùng Miền
- Trong `SwarmConsensusMatrix`, biến `_cached_active_map` dùng chung một dictionary phẳng không phân biệt Region, dẫn đến việc cấu hình của miền Bắc bị ghi đè bởi miền Trung hoặc miền Nam. *(Đã được vá trong Sprint 62)*.

### 5.3. BUG AL-3: Lỗ Hổng Mode Whitelisting (Zero-Trust Breach)
- Các component ở trạng thái `SHADOW`, `PAUSED` hoặc `DISABLED` vẫn có thể lọt vào danh mục phân bổ vốn nếu không có bộ lọc whitelist nghiêm ngặt. *(Đã được vá trong Sprint 62)*.

---

## PHẦN 6: BÓC TÁCH TỬ HUYỆT PORTFOLIO LAYER (`PF_MB_pa3`, `PF_MB_x2`, `PF_MB_x7`)

### 6.1. BUG PF-1: Nhiễm Độc Chùm Số Tĩnh `"m1:3 + m2:3"`
- Thuật toán Portfolio gom số theo quy tắc cứng: lấy 3 số từ M1 và 3 số từ M2.
- Vì M1 liên tục ra số chùm và M2 liên tục ra các số đuôi 4 (do dữ liệu chết), Portfolio bị ép nhận toàn bộ các con số lệch lạc này (điển hình số `14` bị Allocate liên tục nhiều ngày).
- Tỷ lệ thua của các Portfolio lên tới **60.7% – 67.9%**, gây bào mòn vốn cực kỳ nghiêm trọng.

---

## PHẦN 7: BÓC TÁCH HẠ TẦNG DATA PIPELINE & ORCHESTRATOR

### 7.1. BUG DP-1: "Bẫy Ảo Tưởng Xanh" (The Silent Green Trap)
- Các script `export_to_parquet.py`, `cache_m3_top_parquet.py`, `settle_vltk_signals.py` đều kết thúc với mã **Exit Code 0 (Thành công)**.
- `FeatureEngineer` tự động điền `0.0` khi thiếu dữ liệu mà không ném ra Exception.
- Hệ thống che giấu hoàn toàn các hố đen dữ liệu, ru ngủ đội ngũ vận hành suốt 5 tháng.

### 7.2. BUG DP-2: Sự Nhầm Lẫn Giữa "Đối Soát" (`settle`) và "Sinh Tín Hiệu" (`generate`)
- `settle_vltk_signals` chỉ duyệt những dòng có sẵn trong bảng. Không có bất kỳ service nào thực hiện việc sinh dòng mới sau khi cào số.

---

## BẢNG PHÂN LOẠI MỨC ĐỘ NGUY HIỂM & KẾ HOẠCH HÀNH ĐỘNG (MASTER ROADMAP)

Hội đồng ABI phân loại toàn bộ 49 lỗ hổng kỹ thuật thành 3 cấp độ ưu tiên:

| Cấp độ | Số lượng | Mô tả tác động | Hướng xử lý |
|:---:|:---:|---|---|
| **P0 (Critical)** | **20 Bugs** | Gây mất tiền thật trực tiếp, dữ liệu chết, ép kiểu hits=0, mô hình tê liệt | Xử lý ngay lập tức trong Sprint 62–64 |
| **P1 (High)** | **20 Bugs** | Lệch pha toán học, nghịch đảo trễ, mất biểu quyết router, sụp đổ phương sai | Xử lý trong Sprint 64–65 |
| **P2 (Medium)** | **9 Bugs** | Khắc phục rác mã nguồn, regime month%3, odds hardcode, tối ưu hóa RAM | Xử lý trong Sprint 65–66 |

---

### Kế Hoạch Tác Chiến Đại Phục Hồi 5 Giai Đoạn (Sprints 62 – 66)

```
GIAI ĐOẠN 1: HẠ TẦNG DỮ LIỆU SỐNG (Sprint 62 - Đang thực hiện)
├── Vá updater VLTK hàng ngày vào orchestrator.py
├── Chạy Backfill bù đắp 145 ngày dữ liệu cho table_vltk_signals và table_user_vltk_signals
└── Làm mới toàn bộ các file Parquet cốt lõi

GIAI ĐOẠN 2: CHỮA BỆNH TOÁN HỌC & HIỆU CHUẨN XÁC SUẤT (Sprint 63)
├── Đập bỏ công thức Noisy-OR ở M4, thay bằng Isotonic/Platt Calibration
├── Mở khóa p_abs cho M2 Combo2 và M3 Combo2 (hạ từ 1.0 xuống 0.51 - 0.53)
└── Xóa bỏ bẫy Allocate chùm 3 số ở M1 Match2 và bẫy khóa cứng k=2 ở M2 Match2

GIAI ĐOẠN 3: ĐỒNG NHẤT KIẾN TRÚC MLOPS & FEATURE WEIGHTS (Sprint 64)
├── Khai tử luồng On-the-fly M3, quy về ModelRegistry và WFO Offline
├── Tiêm Feature Weights x15 cho Module M3 trong BaseStreamTrainer
├── Bắt buộc xuất file _pca_encoder.pkl cho toàn bộ các Champion
└── Loại bỏ rò rỉ biến tĩnh 'year' trên toàn hệ thống

GIAI ĐOẠN 4: ĐẠI HUẤN LUYỆN LẠI TOÀN BỘ HỆ SINH THÁI (Sprint 65)
├── Retrain toàn bộ 6 Champions chính (M1 Match/Combo, M2 Match/Combo, M3 Match/Combo)
├── Huấn luyện lại bộ chỉ huy A_Allocator 2.0 trên ma trận xác suất đã hiệu chuẩn
└── Tái thiết lập danh mục Portfolio theo cơ chế rủi ro động

GIAI ĐOẠN 5: TỔNG KIỂM ĐỊNH QA PRO V4.0 & CHỨNG NHẬN GO-LIVE (Sprint 66)
├── Chạy Full Regression 10 Tầng (L1 -> L10)
├── Kiểm định PnL OOS 90 ngày không rò rỉ
└── Bàn giao hệ thống Live sạch hoàn toàn lỗi ngầm
```

---

## KẾT LUẬN CỦA HỘI ĐỒNG THẨM ĐỊNH

> **THÔNG ĐIỆP GỬI ĐỘI NGŨ KỸ THUẬT:**  
> Hệ thống Dinh So không bị thất bại bởi phương pháp luận máy học hay các lý thuyết siêu hình. Hệ thống thất bại vì **sự tích tụ của hàng chục điểm gãy ngầm nhỏ trong khâu kết nối dữ liệu và toán học xác suất**.  
> Việc hoàn thành Đại Báo Cáo Pháp Y này đã đưa toàn bộ các "khối u vô hình" ra ánh sáng. Chỉ cần tuân thủ nghiêm ngặt lộ trình 5 Giai đoạn trên, toàn bộ cỗ máy sẽ được hồi sinh với sức mạnh định lượng vượt trội và kỷ luật bảo vệ vốn tuyệt đối.

*Báo cáo này là tài liệu Master cấp tối cao của Dự án Dinh So. Mọi thành viên kỹ thuật bắt buộc phải nắm rõ trước khi can thiệp vào bất kỳ dòng mã nguồn nào.*

