# 🏛️ BÁO CÁO KIỂM TOÁN HỘI ĐỒNG ABI: GIẢI PHẪU TOÀN DIỆN CHUỖI KHÉP KÍN MODULE M1
> **Chuyên đề:** End-to-End Pipeline Audit cho Module M1 (Từ Giao Bài $\to$ ML $\to$ Nhận Biết Matrix Vector $\to$ Tự Tiến Hóa $\to$ Tạo Số Trade)  
> **Thời gian thẩm định:** 2026-11-01  
> **Hội đồng thực hiện:** ABI Architecture Council & Senior Quant Auditor  

---

## 🧭 TỔNG QUAN HÀNH TRÌNH KHÉP KÍN CỦA MODULE M1

```
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────────┐     ┌─────────────────────┐     ┌──────────────────────┐
│  1. GIAO BÀI &   │ ──► │   2. ML ENGINE   │ ──► │  3. MATRIX VECTOR    │ ──► │   4. TỰ TIẾN HÓA    │ ──► │   5. TẠO SỐ TRADE    │
│  NẠP DỮ LIỆU     │     │   & OPTUNA WFO   │     │  & REGIME SPACE      │     │   & CHỐNG THOÁI HÓA │     │   & SIZING EXECUTION │
└──────────────────┘     └──────────────────┘     └──────────────────────┘     └─────────────────────┘     └──────────────────────┘
```

Hội đồng ABI đã tiến hành rà soát từng dòng mã nguồn, đối soát cấu trúc file trọng số, không gian đặc trưng và logic suy luận thực tế. Dưới đây là **toàn bộ các Lỗ Hổng (Gaps), Điểm Gãy (Breaks) và Lỗi Lập Trình (Bugs)** được phát hiện trên từng chặng của Module M1.

---

## 🔍 GIAI ĐOẠN 1: GIAO BÀI & CẤU TRÚC DỮ LIỆU (Task Dispatching & Problem Framing)

### 1.1. Thực trạng vận hành
- Dữ liệu 10 năm (hơn 3,743 ngày mở thưởng) được nạp qua `FeatureEngineer.build_dataset(region_code="MB")`.
- Nhãn mục tiêu được gán: `target_col = "match_2_hits"` (số nháy nổ của con số trong 27 giải thưởng: 0, 1, 2, 3...).

### 1.2. Các Lỗ Hổng & Điểm Gãy
* 🔴 **GAP 1.1 — Méo mó bản chất nhãn (Multi-Hit Count vs Binary Classification):**
  - Trong thực tế giải thưởng Miền Bắc, một con số có thể về **1 nháy (ăn 80k), 2 nháy (ăn 160k), hoặc 3 nháy (ăn 240k)**.
  - Tuy nhiên, trong `base_stream_trainer.py`, mô hình dùng `xgb.XGBClassifier` và ép nhãn thành dạng nhị phân `(y > 0).astype(int)`.
  - **Hậu quả:** Mô hình coi việc Hit 1 nháy cũng ngang bằng với Hit 3 nháy. Thuật toán mất đi hoàn toàn năng lực nhận biết các con số có khả năng "nổ kép/nổ tam" — vốn là nhân tố cốt lõi tạo ra lợi thế kỳ vọng dương (Positive Expected Value) trong bài toán Combo.
* 🔴 **BREAK 1.2 — Temporal Leakage tĩnh qua đặc trưng `year` (Dòng 89/94 features):**
  - Khảo sát booster `MB_m1_match2_win_337_0392_m1_match2.json`, đặc trưng số 89 chính là **`year` (năm)**.
  - Cây quyết định XGBoost đã sử dụng `year` làm đặc trưng phân nhánh cấp cao (Gain 16.45).
  - **Hậu quả:** Mô hình học thuộc lòng từng năm cũ (Overfit to era). Khi bước sang năm mới (2026), các nhánh cây rẽ theo biến `year` bị lệch phân phối, khiến mô hình bị suy thoái hiệu suất.

---

## ⚙️ GIAI ĐOẠN 2: ML ENGINE & HÀM MỤC TIÊU (Loss / Objective & Training)

### 2.1. Thực trạng vận hành
- Huấn luyện qua `Match2Trainer` (`trainer_match2.py`) kế thừa `HierarchicalStreamTrainer`.
- Tối ưu hóa siêu tham số qua Optuna (tìm kiếm Gene: `thr_pct`, `kelly_fraction`, `max_dd_limit`, `regime_gate_sensitivity`).

### 2.2. Các Lỗ Hổng & Điểm Gãy
* 🔴 **BREAK 2.1 — Đứt gãy kiến trúc 2 tầng (Hierarchical Wrapper rỗng Micro Models):**
  - `Match2Trainer` được thiết kế chạy **Hierarchical 2 Stage**: Stage 1 Macro Model (chia 2 nhóm số $<50$ và $\ge 50$), Stage 2 Micro Models (học chi tiết từng nhóm số).
  - Thiết kế yêu cầu lưu bundle qua `self.model.save_bundle(base + ".pkl")`.
  - Tuy nhiên, trong `models_champion/`, **HOÀN TOÀN KHÔNG CÓ file `.pkl`** của Champion hiện tại, mà chỉ có duy nhất file `MB_m1_match2_win_337_0392_m1_match2.json`.
  - **Hậu quả:** Khi chạy, mô hình bị mất toàn bộ mạng lưới Micro Models, buộc phải fallback về Macro Booster đơn lẻ. Điều này làm giảm phân giải xác suất của 100 con số.
* 🟡 **GAP 2.2 — Cạm bẫy hàm mục tiêu Optuna (Uncalibrated Kelly Inflation):**
  - Trong quá trình tìm kiếm Gene, Optuna tính PnL theo công thức Kelly dựa trên xác suất thô của XGBoost.
  - XGBoost chưa qua nắn chỉnh (Calibration) luôn có xu hướng "thổi phồng xác suất" ở các vùng cực trị (Overconfidence).
  - **Hậu quả:** Gene được chọn là Gene có các cú ăn may Hit nháy kép trên tập validation, chứ không phải Gene có độ tin cậy xác suất thực tế cao nhất.

---

## 🌐 GIAI ĐOẠN 3: NHẬN BIẾT MATRIX VECTOR (Spatial-Temporal Representation)

### 3.1. Thực trạng vận hành
- Mô hình tích hợp **16-D Market Regime Vectors** (`regime_dim_0` đến `regime_dim_15`) và **5-D PCA** (`pca_dim_0` đến `pca_dim_4`) cùng `trending_score`.

### 3.2. Các Lỗ Hổng & Điểm Gãy
* 🔴 **BUG 3.1 — Đứt gãy toàn bộ 5 chiều PCA Encoder lúc Live Inference:**
  - Trong file mô hình Champion có 5 đặc trưng `pca_dim_0` đến `pca_dim_4`.
  - Khi chạy Live Inference (`model_inference.py` dòng 568-586), hệ thống cố gắng tìm file `*_pca_encoder.pkl`.
  - **Thực tế:** Không có bất kỳ file `MB_m1_match2_win_337_0392_m1_match2_pca_encoder.pkl` nào trong `models_champion/`!
  - **Hậu quả:** Khối mã nguồn bắt lỗi và ghi nhận cảnh báo:
    `[PCA LOAD] Không thể áp dụng PCA Encoder cho m1_match2`.  
    Toàn bộ 5 chiều đặc trưng PCA của ngày chạy Live bị **điền mặc định bằng `0.0`**. Mô hình bị "mù" hoàn toàn không gian biểu diễn PCA khi ra lệnh thực tế!
* 🟡 **GAP 3.2 — Thiếu vắng đặc trưng tương tác giữa Regime Vector và Con Số:**
  - 16 chiều `regime_dim_*` là vector toàn cục của ngày hôm đó (cả 100 con số đều nhận cùng một giá trị vector giống hệt nhau).
  - Cây XGBoost của M1 không có các feature tương tác (Cross-features: ví dụ `freq_30 * regime_dim_0`), khiến nó khó phân biệt được con số nào sẽ hưởng lợi khi thị trường đổi trạng thái.

---

## 🧬 GIAI ĐOẠN 4: TỰ TIẾN HÓA & THÍCH ỨNG THỊ TRƯỜNG (Self-Evolution & Concept Drift)

### 4.1. Thực trạng vận hành
- Hệ thống có các thành phần: `B1_RegimeRadar`, `B2_Calibrator`, `B3_CircuitBreaker`, `CIOConfidenceAdvisor`.

### 4.2. Các Lỗ Hổng & Điểm Gãy
* 🔴 **GAP 4.1 — Trọng số Champion M1 bị "đóng băng", không tự tiến hóa hàng ngày:**
  - Khái niệm "Tự tiến hóa" (Evolutionary Gym) trong hệ thống hiện tại mới chỉ hoạt động ở cấp độ Meta (M4) hoặc khi kích hoạt Auto-Trainer thủ công.
  - Mô hình Champion M1 hiện tại được sinh ra từ ngày **08/09/2026** và giữ nguyên toàn bộ trọng số cố định suốt 54 ngày qua.
  - **Hậu quả:** Khi thị trường tháng 10 đổi pha (Regime Shift), M1 không có bất kỳ cơ chế "Online Learning" hay "Weight Decay" nào để tự điều chỉnh. Nó tiếp tục phát tín hiệu theo thói quen của tháng 8.
* 🟡 **GAP 4.2 — Cơ chế bảo vệ B3 chỉ có 2 mức (Nhị phân 0 - 1):**
  - `B3_CircuitBreaker` chỉ hoạt động theo kiểu bật/tắt toàn hệ thống (`TRIPPED` hoặc `NORMAL`).
  - Hệ thống thiếu cơ chế "Van tiết lưu động" (Adaptive Sizing Valve): Khi nhận thấy M1 bắt đầu suy giảm hiệu suất (Win Rate rơi dưới 20%), hệ thống cần tự động giảm số lượng số Allocate của M1 từ 3 số xuống 1 số hoặc gạt M1 sang chế độ `OBSERVATION`.

---

## 🎯 GIAI ĐOẠN 5: TẠO SỐ TRADE & THỰC THI (Inference & Execution)

### 5.1. Thực trạng vận hành
- `ml_inference_runner.py` nạp model $\to$ lọc ngưỡng xác suất tuyệt đối $P_{abs}$ $\to$ `build_signal_rows` $\to$ ghi vào `table_model_signals`.

### 5.2. Các Lỗ Hổng & Điểm Gãy
* 🔴 **BUG CỰC NẶNG 5.1 — Hàm `load_verification_model` coi file JSON model của XGBoost là "Invalid Dict":**
  - Tại dòng 123-125 của `src/scripts/ml_inference_runner.py`:
    ```python
    with open(cand_file, "r", encoding="utf-8") as jf:
        jdata = json.load(jf)
    if isinstance(jdata, dict):
        loaded_model = None  # Raw dict không được coi là valid predict model!
    ```
  - **Hậu quả:** File model `MB_m1_match2_win_337_0392_m1_match2.json` là định dạng lưu chuẩn của XGBoost (chứa schema cây quyết định dưới dạng JSON dict). Đoạn code trên tưởng nhầm đây là file metadata dict thuần túy nên đã **gán `loaded_model = None`**!
  - Điều này làm tê liệt hoàn toàn chế độ `VERIFICATION_MODE` (Stage 8) của hệ thống đóng gói Champion!
* 🔴 **BREAK 5.2 — Cạm bẫy Sizing Lệnh Allocate (Allocate chùm 3 số phá hủy PnL):**
  - Tại `src/pipeline/db_persistence.py` dòng 453-456:
    ```python
    target_k = max(1, 100 - thr_pct_int)  # 100 - 95 = 5
    max_k = max(gene_min_k, min(5, target_k))
    ```
  - Với Gene `threshold_pct = 95.0`, hệ thống cho phép Allocate từ 2 đến 5 số mỗi ngày.
  - Trong thực tế Live tháng 10, M1 thường xuyên xuất ra **3 số/ngày**.
  - **Bản chất toán học:** Allocate 3 con Combo tốn 345,000 đ. Hit 1 con chỉ lãi +55,000 đ. Trượt cả 3 mất trắng -345,000 đ. Tỷ lệ lỗ/lãi lên tới **$6.27 : 1$**, đòi hỏi Win Rate phải trên **`86.25%`** mới hòa vốn! Đây là nguyên nhân trực tiếp biến một mô hình có xác suất tốt thành một tài khoản thua lỗ nặng nề.

---

## 📋 BẢNG TỔNG HỢP TOÀN DIỆN CÁC BUG, BREAK VÀ GAP CỦA M1

| Khâu | Loại Lỗi | Vị Trí File | Tác Động Thực Tế | Mức Độ |
|:---|:---:|:---|:---|:---:|
| **1. Giao Bài** | **GAP** | `base_stream_trainer.py` | Ép nhãn nhị phân làm mất năng lực dự báo nháy kép/tam | 🟡 High |
| **1. Giao Bài** | **BREAK** | `models_champion/...json` | Cột `year` gây rò rỉ thời gian tĩnh, model học vẹt năm cũ | 🔴 Critical |
| **2. ML Engine** | **BREAK** | `hierarchical_trainer.py` | Mất file `.pkl`, mạng Micro Models bị liệt, fallback Macro | 🔴 Critical |
| **3. Matrix Vector**| **BUG** | `model_inference.py` (L586) | Thiếu `_pca_encoder.pkl`, 5 chiều PCA bị gán bằng `0.0` | 🔴 Critical |
| **4. Tiến Hóa** | **GAP** | Toàn hệ thống | Trọng số Champion bị đóng băng 54 ngày, không thích ứng đổi pha | 🟡 High |
| **5. Tạo Số Trade**| **BUG** | `ml_inference_runner.py` (L125)| Coi file JSON XGBoost là dict rác $\implies$ `loaded_model = None` | 🔴 Critical |
| **5. Tạo Số Trade**| **BREAK** | `db_persistence.py` (L455) | Allocate chùm 3 số/ngày, bẫy rủi ro $6.27:1$ làm cháy tài khoản | 🔴 Critical |

---

## 🛠️ KHUYẾN NGHỊ HÀNH ĐỘNG DỨT ĐIỂM TỪ HỘI ĐỒNG

1. **Vá ngay Bug đọc model JSON (`ml_inference_runner.py`):** Dùng `xgb.Booster().load_model()` thay vì kiểm tra `isinstance(dict)`.
2. **Xuất và đồng bộ file `_pca_encoder.pkl`:** Không để 5 chiều PCA bị gán giá trị 0 lúc chạy Live.
3. **Chuyển M1 sang chuẩn Sniper Top-1:** Sửa `db_persistence.py` để M1 chỉ Allocate tối đa 1 số có xác suất cao nhất vượt ngưỡng $P_{abs}$, triệt tiêu vĩnh viễn bẫy Allocate 3 số $6.27:1$.
4. **Loại bỏ đặc trưng `year` khỏi Feature Engineer:** Ngăn chặn tuyệt đối việc XGBoost phân nhánh theo mốc thời gian tĩnh.
5. **Đưa M1 vào danh mục quản lý tập trung của A_Allocator 2.0:** Không cho phép M1 phát lệnh độc lập ra thị trường khi chưa có sự bảo vệ của danh mục đa tầng.

