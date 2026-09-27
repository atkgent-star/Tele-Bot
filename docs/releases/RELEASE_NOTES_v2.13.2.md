---
title: Release Notes v2.13.2
description: Bản phát hành chính thức v2.13.2 - Hoàn thiện A_Allocator 2.0, Khắc phục lỗi Quy mô vốn & Kiểm định Thể chế Institutional QA Gate v4.0
keywords: [release-notes, v2.13.2, a_allocator, hotfix, institutional-qa, mlops-dashboard]
robots: index, follow
---

# 🚀 BẢN GHI PHÁT HÀNH ĐỊNH SỐ v2.13.2 (RELEASE NOTES)
### (Phiên bản Phát Hành Chính Thức: A_Allocator 2.0 Hotfix & Institutional Quality Gate v4.0)

> **Ngày phát hành**: 2026-09-14  
> **Trạng thái**: 🟢 Production Ready (Ổn định 100%)  
> **Mã Commit**: Release v2.13.2  
> **Kế hoạch Sprint**: [`docs/stories/sprint-a-allocator-hotfix-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint-a-allocator-hotfix-plan.md)  
> **Báo cáo Kiểm định QA Pro**: [`docs/qa/qa-pro-report-20260914-a-allocator-hotfix.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260914-a-allocator-hotfix.md)

---

## 🌟 Điểm Nhấn Đột Phá Trong Phiên Bản v2.13.2

### 1. 🛡️ Ổn Định Hóa Toàn Diện Lõi Dự Báo A_Allocator 2.0 Facade
- **Bộ Chuyển Đổi JSON Bắt Lỗi Mọi Kiểu Numpy (`_NumpyEncoder`)**: Khắc phục triệt để lỗi `TypeError: Object of type bool_ is not JSON serializable` và các kiểu mảng/scalar numpy (`np.bool_`, `np.int64`, `np.float32/64`, `np.ndarray`), bảo đảm serialization an toàn tuyệt đối.
- **Loại Bỏ Fallthrough & Ghi Nhận Trạng Thái `WAITING`**: Khối xử lý `a_allocator` trong [`db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) luôn kết thúc an toàn bằng lệnh `continue`, tự động ghi nhận trạng thái `WAITING` khi cache chưa kịp nạp thay vì rơi vào logic mặc định của mô hình đơn vị.
- **Bộ Lọc Truy Vấn Chuẩn Mực Trong `signal_replay.py`**: Loại trừ cả `NO_TRADE` và `WAITING` ra khỏi chuỗi tính toán PnL, trả lại tính chuẩn xác cho công tác kiểm toán tài chính.
- **Chốt Chặn Chống Vòng Lặp Tự Tham Chiếu (`META_MODELS`)**: Hằng số cấp module `META_MODELS = {"a_allocator", "m8_consensus"}` loại trừ dứt điểm các meta-model khỏi đầu vào `proba_dict` của Allocator.
- **Định Dạng Hiển Thị Chuỗi Combo Trên Leaderboard**: Bổ sung cờ `is_allocator` trong [`dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) để bảo toàn nguyên vẹn các chuỗi Allocate tổ hợp (ví dụ: `12-34`, `05-18-99`) thay vì áp dụng `zfill(2)` làm méo mó hiển thị.

### 2. 🧠 Thanh Lọc Huấn Luyện & Tái Đào Tạo Quán Quân A_Allocator Đạt Chuẩn Two-Tier Soft-Gate
- **Triệt Tiêu Đặc Trưng `m8_*` Gây NaN**: Xóa bỏ hoàn toàn 4 cột rò rỉ rỗng (`m8_match2_streak`, `m8_top2_streak`...) khỏi hàm `get_features()` trong [`trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py).
- **Lưu Trữ An Toàn Champion Cũ (`models_champion_archive/`)**: Tách biệt và bảo toàn các thế hệ Champion lịch sử, bảo vệ hệ thống khỏi rủi ro Train-Serve Skew.
- **Nguồn Chân Lý Duy Nhất Cho Chính Sách Mặc Định**: Định nghĩa `_DEFAULT_ALLOCATOR_POLICY` làm Single Source of Truth cho các tham số phân bổ vốn, tự động phát cảnh báo log warning khi thiếu gene hoặc trượt gate.
- **Thăng Hạng Quán Quân A_Allocator Mới Đạt Chuẩn**: Huấn luyện thành công Quán quân [`models_champion/MB_a_allocator_v2_threshold.json`](file:///e:/GrowMindset/Dinh%20so/models_champion/MB_a_allocator_v2_threshold.json) vượt qua Two-Tier Soft-Gate (`Kelly=0.02076`, `Threshold=96%`, `two_tier_passed=True`).

### 3. 🎨 Sửa Lỗi Giao Diện & Đồng Bộ Trung Tâm Kiểm Toán MLOps Dashboard
- **Khắc Phục Lỗi Phóng Đại Vốn Ảo (BUG-3)**: Xóa bỏ hệ số nhân `* 1000` tại dòng 920 của [`report_mlops_v2_top10.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_mlops_v2_top10.py), đưa chỉ số `actual_capital_required` về đúng giá trị sụt giảm tối đa (vài trăm nghìn VNĐ thay vì hàng trăm triệu).
- **Chống Dữ Liệu Lỗi Thời Trên Leaderboard (BUG-5)**: Bổ sung phép so sánh ngày tín hiệu với `today_str`, tự động gắn nhãn ⏳ *Chờ tín hiệu hôm nay* cho các dữ liệu ngày cũ.
- **Nâng Cấp Giao Diện `MlAuditHub.jsx`**:
  - `GAP-6`: Mặc định 8-Stage Stepper chuyển sang trạng thái `'pending'` khi chưa có dữ liệu vòng lặp.
  - `GAP-2`: Bổ sung cột Nguồn kiểm toán `audit_source` hiển thị badge `WFO`, `Holdout`, `Sandbox` trực quan.
  - `PRO-4`: Thêm thông báo Toast `Đang rebuild cache...` khi người dùng nhấn Duyệt thăng hạng (Promote).
  - Bản dựng Vite Production hoàn tất thành công trong 3.29s (exit code 0).

### 4. 🛡️ Thể Chế Hóa Chất Lượng QA Pro v4.0 (Institutional Quality Gate)
- Vượt qua trọn vẹn **10/10 Tầng Kiểm Định Thể Chế** với **100% Bằng chứng thực thi thực tế (Execution Evidence)**.
- **17/17 Acceptance Criteria (ACs)** đối soát thành công cả 3 tầng: Backend Engine + API Endpoint + Frontend UI.
- Độ trễ Serialization $\approx 0.34\text{ms}$ (chuẩn SLA $< 10\text{ms}$), độ trễ truy vấn SQL $\approx 0.51\text{ms}$ (chuẩn SLA $< 50\text{ms}$).

---

## 📦 Danh Mục Tệp Thay Đổi Chính (Key Files Modified)

| Phân Hệ | Tệp Mã Nguồn | Tóm Tắt Can Thiệp |
|:---|:---|:---|
| **Strategy & ML** | [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py) | Tích hợp `_NumpyEncoder`, hằng số `_DEFAULT_ALLOCATOR_POLICY`, cơ chế nạp Gene an toàn. |
| **Strategy & ML** | [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py) | Xóa sạch features `m8_*`, tối ưu Two-Tier Soft-Gate WFO. |
| **Pipeline Core** | [`src/pipeline/db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) | Sửa fallthrough `a_allocator`, ghi nhận `WAITING` và tiếp tục loop. |
| **Pipeline Core** | [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) | Bổ sung chốt chặn `META_MODELS` chống tự tham chiếu. |
| **MLOps Core** | [`src/mlops/signal_replay.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/signal_replay.py) | Bổ sung điều kiện SQL loại trừ cả `NO_TRADE` và `WAITING`. |
| **Backend API** | [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) | Bảo toàn format combo orders với `is_allocator`, kiểm tra `is_stale` ngày tín hiệu. |
| **Reporting** | [`src/scripts/report_mlops_v2_top10.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_mlops_v2_top10.py) | Xóa hệ số multiplier `* 1000`, đưa vốn thực yêu cầu về đúng tỷ lệ thực tế. |
| **Frontend UI** | [`src/frontend_app/src/components/MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx) | 8-stage stepper pending, cột badge `audit_source`, toast rebuild cache. |
| **Frontend UI** | [`src/frontend_app/package.json`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/package.json) | Bump version lên `2.13.2`. |
| **Brain Memory** | [`.brain`](file:///e:/GrowMindset/Dinh%20so/.brain) | Cập nhật version `v2.13.2`, phase `production-release-v2.13.2`, lưu trữ hồ sơ QA Pro. |

---

## 🚀 Hướng Dẫn Vận Hành & Khởi Động (Deployment SOP)

1. **Khởi Động Backend Engine (FastAPI)**:
   ```bash
   python src/dinhso_engine.py
   ```
2. **Khởi Động Frontend Dashboard (React/Vite)**:
   ```bash
   cd src/frontend_app
   npm run dev
   ```
3. **Chạy Lệnh Dự Báo Hàng Ngày (Live Inference)**:
   ```bash
   python src/scripts/ml_inference_runner.py --date today
   ```
4. **Kiểm Tra Trạng Thái & Bảng Xếp Hạng**:
   - Truy cập `http://localhost:5173` để quan sát tín hiệu phân bổ của A_Allocator và trạng thái các Champions.
