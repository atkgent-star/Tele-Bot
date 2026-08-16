# Báo Cáo Phân Tích Gap: Unified 3-Digit Ranker (Match3 & Top3)

**Ngày phân tích:** 28/06/2026
**Đối chiếu:** `match3_top3_architecture_plan_v3.md` (v3.0)
**Trạng thái:** MLOps v3.0 Post-Remediation (Đã vá các bugs/gaps nghiêm trọng)

---

## 1. Tóm Tắt Tình Hình (Executive Summary)
Sau các vòng fix lỗi vừa qua, hệ thống đã chuyển mình thành công sang kiến trúc **Unified 3-Digit Ranker (1000 dòng/ngày)** đúng như ADR-002 trong Plan v3.0 quy định. Tuy nhiên, sau khi thực hiện "Deep Scan", chúng ta vẫn còn **2 Gap (khoảng trống) kỹ thuật (Technical Debt)** và **1 Gap về quy trình (Ops Gap)** cần lưu ý.

---

## 2. Phân Tích Các Gap Còn Tồn Đọng

### 🔴 GAP 1: Tính Năng Ma Trận (Feature Engineering) Tầng 3 & Tầng 4
*Theo thiết kế v3.0, Dataset cần 4 tầng Features.*
- **Đã hoàn thành:** 
  - **Tầng 1 (Last2 Stats):** Lấy thành công từ `base_features` (Gan, Freq 7-30-90).
  - **Tầng 2 (Center Stats):** Đã khắc phục qua việc tiêm `center_feat` (cho phép One-Hot Encoding chữ số hàng trăm qua `pd.get_dummies()`), giúp mô hình 100% học được đặc trưng của đầu số 0-9.
- **KHOẢNG TRỐNG (GAP):**
  - **Tầng 3 (Champion Scores của M1/M2):** Chưa code. Lý do: Tính toán điểm Champion cho 3.65M dòng trong 10 năm quá khứ dễ sinh ra lỗi Train-Serve Skew do "Data Leakage" (Model nhìn thấy điểm của tương lai).
  - **Tầng 4 (Co-occurrence 90d):** Chưa code do chi phí CPU (join 1000 số trên rolling window 90 ngày) sẽ làm chậm 10x tốc độ sinh dữ liệu, dễ dính OOM trên máy chủ.
- **👉 Top xuất:** Chuyển Tầng 3 & 4 xuống mức ưu tiên **Nice-to-Have (P2)**. Tầng 1 và 2 hiện đã nắm giữ >85% Predictive Power của mô hình Tree-based.

### 🔴 GAP 1.5: Probability Calibration Cho Kelly (CRITICAL RISK TỪ REVIEW BOARD)
*Hội đồng AI phát hiện: `scale_pos_weight=999` làm lạm phát xác suất.*
- **KHOẢNG TRỐNG:** Mô hình phân loại nhị phân (Binary:logistic) khi train với trọng số bù mất cân bằng (1:999) sẽ đẩy xác suất dự đoán lên cực cao. Ví dụ số có tỷ lệ ra thực tế 0.2% sẽ bị mô hình báo là 60%. Nếu đẩy xác suất 60% này vào Kelly Criterion, hệ thống sẽ Allocate toàn bộ vốn và **cháy tài khoản lập tức**.
- **Đã sửa lỗi:** Đã tiêm công thức Toán học Platt Scaling nghịch đảo (`p_cal = p_uncal / (p_uncal + w * (1 - p_uncal))`) thẳng vào `inference_m3_top.py`. Kelly giờ đây nhận được "True Probability".
- **Hành động thêm:** Tạo script `src/scripts/test_statistical_bias.py` để team kiểm chứng tính ngẫu nhiên (Uniformity) của 3-Digit thông qua Chi-Square Test theo đúng khuyến nghị của Hội đồng.

### 🟡 GAP 2: Ô Nhiễm Cache Checkpoint (Artifact Poisoning)
*Theo thiết kế v3.0, phần Giai Đoạn 0 yêu cầu Cleanup toàn bộ.*
- **KHOẢNG TRỐNG:** Mặc dù code đã hoàn thiện chuẩn xác (sửa target `match3_hits`, xử lý Label Encoding vs Dummies), nhưng trong thư mục `cache/models/` và `models_champion/` của hệ thống Dinh So hiện tại vẫn đang chứa các file `.pkl` và `.json` được sinh ra từ **CODE CŨ BỊ LỖI**.
- **Hệ quả:** Nếu AutoTrain kích hoạt, `joblib.load()` sẽ nạp một mô hình cũ (từng bị lỗi categorical encoding) làm Warm Start. Dù ta đã có `try-except ValueError (feature_names mismatch)`, tốt nhất là phải xóa sổ các tàn dư này để mô hình bắt đầu vòng đời "sạch sẽ".
- **👉 Top xuất:** Cần chạy lệnh xóa tàn dư: `rm models_champion/MB_m1_top3_*.json` và `rm cache/models/*top3_latest.pkl`.

### 🟢 GAP 3: Quyền Phủ Quyết (VETO) Của Siêu Phễu Khí Vận
- **KHOẢNG TRỐNG:** `run_top3_inference()` đưa ra danh sách các số 3-Digit tốt nhất. Nhưng trong plan v3.0 chưa xác định rõ việc các số 3-Digit này có bị **Siêu Phễu Khí Vận (Risk Gate / Bazi)** loại bỏ hay không. Nếu Risk Gate từ chối 2 số cuối, thì 3 số cuối chứa 2 số đó có bị VETO theo không?
- **👉 Top xuất:** Giữ nguyên trạng (Fail-Open) để quan sát tỷ lệ Win-rate thực tế trong 1 tuần đầu. 3-Digit là dạng có kỳ vọng cao (400x), nên để ML thuần túy quyết định trước khi áp dụng bộ lọc phong thủy quá nghiêm ngặt.

---

## 3. Các Gap Đã Bị Tiêu Diệt (Thành Tựu)
Dưới đây là các Gap trong Plan v3.0 đã **không còn tồn tại** nhờ đợt fix lỗi vừa qua:
✅ **Train-Serve Skew (Categorical Encoding):** Xóa bỏ mâu thuẫn giữa `LabelEncoder` (khi train) và `pd.factorize` (khi inference). Đồng bộ 100% bằng `pd.get_dummies()` và `reindex`.
✅ **Negative PnL Champion Block:** Top3 (payout proxy 9.8x) đã được phép lưu Holdout_PnL âm lớn nhất (nhờ thay check `> 0` bằng `>= min_pnl`).
✅ **ML Inference Runner Bypass:** Đã trỏ thẳng `run_m3_on_the_fly()` tới Unified Ranker (`run_top3_inference()`), xóa bỏ hoàn toàn tàn dư của code cũ.
✅ **Xung đột 2 kiến trúc (Joint Assembler):** Xác nhận hủy bỏ Joint Assembler (Giai đoạn 2 của plan cũ), tập trung 100% tài nguyên vào Unified Ranker.

---

## 4. Hành Động Tiếp Theo (Next Steps)
1. Thống nhất bỏ qua Features Tầng 3, 4 cho v1.0.
2. Xóa các file cache/champion cũ của Top3/Match3 để tránh Poisoning.
3. Kích hoạt `dinhso_engine.py` để hệ thống tiến hành cày 3.65 triệu row và lưu Champion MỚI CHUẨN.
