---
title: "Sprint 27: PolyWeather Integration (Quant & Infrastructure)"
status: "completed"
date: "2026-06-13"
---

# 🚀 Sprint 27: Tích hợp Kiến trúc PolyWeather vào Định Số

Dựa trên kết quả phân tích Deep Dive từ dự án `yangyuan-zhen/PolyWeather`, Sprint 27 tập trung giải quyết 3 bài toán nhức nhối nhất của hệ thống Định Số hiện tại:
1. Trọng số tĩnh của các chuyên gia dự báo bị lệch pha khi thị trường thay đổi.
2. Rò rỉ tài khoản khi Allocate theo Meta-Learner mù quáng mà bỏ qua rủi ro chu kỳ/vĩ mô.
3. Kẹt tiến trình `trainer_vip_ensemble` làm tràn RAM và sập Task Manager.

## 🎯 Mục tiêu (Goals)

1. **Triển khai Meta-Learner DEB**: Xây dựng thuật toán phân bổ vốn dựa trên Brier Score thay vì MAE, lấy cảm hứng từ DEB (Dynamic Error Balancing).
2. **Triển khai Validation Gate**: Xây dựng một cổng kiểm soát rủi ro giống `METAR Gate` để Veto hoặc Downgrade lệnh dựa trên Vận Lý.
3. **Triển khai Startup Coordinator**: Bọc toàn bộ các vòng lặp Training và Quét dữ liệu bằng một Daemon Orchestrator để tự động kill các tiến trình zombie.

## 🛠️ Chi tiết Công việc (Tasks)

### Epic 1: Expert Factory với DEB (Dynamic Error Balancing)
- [x] Xây dựng file `src/models/meta_learner_brier_deb.py`.
- [x] Thay đổi cơ chế đánh giá: Tính **Brier Advantage** thay vì Brier Score thông thường để tránh thiên vị chuyên gia hèn nhát (Inverse Error Fallacy).
- [x] Áp dụng **ReLU Cutoff**: Chỉ những chuyên gia Allocate khôn hơn Allocate bừa mới được cấp vốn, phạt (cắt vốn) các chuyên gia dự báo sai.

### Epic 2: DinhSo Risk Gate (Quản trị Rủi ro Tín hiệu)
- [x] Xây dựng file `src/models/dinhso_risk_gate.py`.
- [x] Áp dụng quy tắc "Không cố đấm ăn xôi": Nếu Expert Factory Top xuất mua Match/Top 2 X, nhưng chu kỳ Dormant Match hoặc Tổng Chẵn/Lẻ đang ở đỉnh quá mua (Overbought), Gate sẽ ra quyết định:
  - `Veto`: Cấm Allocate (Bảo vệ vốn) nếu rơi vào Dormant Match Cực Đại.
  - `Downgrade`: Hạ vốn position xuống mức an toàn (-50%) nếu Quá Mua.
  - `Approve`: Đồng ý Allocate.
- [x] Đã hoàn thiện Unit Test kiểm định rủi ro.

### Epic 3: Hệ thống Daemon Orchestrator an toàn (Sửa lỗi sập RAM)
- [x] Xây dựng file `src/scripts/runtime_coordinator.py`.
- [x] Bọc `trainer_vip_ensemble` và các vòng lặp Optuna TPE vào `threading.Thread`.
- [x] Viết hàm `health_check()` để theo dõi tài nguyên bằng `psutil`. Nếu một Thread ngốn quá 4GB RAM hoặc quá thời gian Timeout, hệ thống dùng `os._exit(1)` để giải phóng RAM ngay lập tức.
- [x] Thêm hàm `get_diagnostics()` xuất báo cáo `/diag` vào Telegram Bot (RUNNING/COMPLETED/KILLED).

## 📊 Kế hoạch Chuyển đổi Dữ liệu (SQLite vs Parquet)
Hệ thống PolyWeather lưu trữ Runtime State bằng `SQLite`. Định Số hiện tại đang có file `dinhso.db` dung lượng tới 800MB. Trong Sprint này, chúng ta sẽ tối ưu hoá bảng `matrix_signals` trong `dinhso.db` để `meta_learner_brier_deb.py` có thể truy vấn Brier Score cực nhanh bằng SQL (thay vì load toàn bộ Parquet vào Pandas).

## 📅 Timeline
- Day 1-2: Triển khai Epic 1 (DEB Meta-Learner).
- Day 3-4: Triển khai Epic 2 (Validation Gate).
- Day 5: Triển khai Epic 3 (Orchestrator) và kiểm thử độ ổn định RAM.
