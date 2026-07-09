# Release Notes v1.37.0 (Sprint 37 Hotfix)

**Date**: 2026-07-07

## 🚀 What's New
- **Early Stopping (ML-1)**: XGBoost mô hình hiện tại đã tích hợp khả năng "dừng sớm" sau 20 chu kỳ không tiến bộ. Số lượng cây tối đa (`n_estimators`) được nâng từ 200 lên 300. Tiết kiệm 40-60% thời gian chạy Full Train!

## 🛡️ Stability & Performance Fixes
- **Label Encoding (T-1, T-5)**: Xóa bỏ `pd.get_dummies` và thay thế bằng cơ chế Label Encoding có ánh xạ trạng thái sang `_encode_maps.json`. Giảm Memory Footprint từ hàng chục GB xuống vài trăm MB!
- **CPU Governor (T-2)**: Giới hạn OMP và MKL threads tối đa `2` qua biến môi trường để chống hiện tượng 100% CPU Lock (Thrashing).
- **Python Garbage Collection (T-3, T-4)**: Bổ sung cơ chế `del study` và `gc.collect()` ép giải phóng SQLAlchemy Session Cache sau mỗi Fold của Walk-Forward Optimization (WFO). Trạng thái RAM sẽ ổn định theo hình răng cưa thay vì leo thang liên tục.
- **Cascade Taskkill (ZB-1)**: Thay thế `process.terminate()` bằng `taskkill /F /T` để triệt tiêu vĩnh viễn các tiến trình con cứng đầu (Zombie processes).

## 🔒 Security & Code Quality
- Bug G-2 đã được fix kịp thời, ngăn chặn việc file ánh xạ `_encode_maps.json` bị xóa nhầm khi Champion mới được promote.
- Chấm điểm **The 6-Layer Quality Gate**: `APPROVED`. Full 86 Tests Passed!

---
*Ready for Nightly Training Run.*
