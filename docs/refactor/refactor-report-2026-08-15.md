# Refactor Report — 2026-08-15

## 🎯 Mục tiêu
Dọn dẹp mã nguồn, khắc phục các điểm nghẽn và lệch pha (Gaps) giữa luồng Huấn luyện WFO (Optuna / Outer Gate) và luồng Thực thi Dự báo / Phân bổ vốn / Báo cáo Chuyên gia (`Inference / Kelly Allocation / Top 10 Experts`).

---

## 🛠️ Các thay đổi đã thực hiện

### 1. Phân bổ vốn Kelly Động (`src/pipeline/allocation.py`)
- **Vấn đề cũ**: Hàm `run_kelly_allocation()` hardcode `base_kelly = 0.15` (15%), không đọc `kelly_fraction` mà Champion đã tối ưu hóa qua Optuna WFO.
- **Sau Refactor**: 
  - Thêm helper `_get_active_champion_kelly(stream_name)`.
  - Tự động nạp file `_threshold.json` của active Champion có PnL cao nhất và đọc giá trị `kelly_fraction` (ví dụ `0.015`, `0.03`, `0.05`).
  - Áp dụng `final_kelly = base_kelly * multiplier`.
- **Kết quả**: Cấp phát vốn chính xác tuyệt đối theo đúng Gene Champion.

### 2. Hiện đại hóa Báo cáo Top 10 Chuyên gia (`src/scripts/report_top10_experts.py`)
- **Vấn đề cũ**: Mang cấu trúc cũ từ Sprint 14 (hardcode `head(3)`, hardcode `proba >= 0.33`, dùng `get_dummies` không chuẩn).
- **Sau Refactor**:
  - Hỗ trợ nạp đầy đủ các định dạng Swarm Champion: `.json`, `.pkl`, `.joblib`.
  - Nạp đúng `_encode_maps.json` của từng Champion.
  - Đọc `thr_pct`, `kelly_fraction`, `oos_pnl`, `win_rate`, `max_dd` trực tiếp từ `*_threshold.json`.
  - Lọc dàn số vào lệnh theo đúng ngưỡng `thr_pct` của Gene (với fallback an toàn).
  - Định dạng bảng Markdown và xuất file JSON `docs/reports/top10_experts_latest.json` đồng bộ với Web Dashboard.

### 3. Tối ưu Không gian tìm kiếm Gene (`src/strategy/trainers/base_stream_trainer.py`)
- **Vấn đề cũ**: `max_dd_limit` trong `GENE_SEARCH_SPACE` và `optuna_objective` có cận dưới `0.15` (15%). Với thị trường có độ biến động cao như chuỗi dự báo tần suất cao, một chuỗi thua ngắn có thể gây drawdown 16% và làm chết oan các Gene tiềm năng ở Outer Gate.
- **Sau Refactor**:
  - Nâng khoảng tìm kiếm `max_dd_limit` từ `(0.15, 0.60)` lên `(0.25, 0.65)`.
  - Giúp Gene có đủ dư địa vượt qua phương sai (variance) tự nhiên trên tập OOS mà vẫn bảo toàn kiểm soát rủi ro (< 65%).

---

## 🧪 Kết quả Kiểm định (Verification)
- ✅ `test_kelly_allocation`: Đã kiểm tra tính toán Kelly động thành công.
- ✅ `report_top10_experts`: Chạy thực tế xuất bảng Top 10 Swarm Champions hoàn hảo.
- ✅ `pytest src/tests`: 17 core unit tests đều passed 100%.
