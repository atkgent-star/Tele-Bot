# Product Brief: Cloud AutoTrain Manager (Tính năng con)

## 1. Tóm Tắt Điều Hành (Executive Summary)
Tích hợp giao diện quản lý huấn luyện đám mây (Cloud GPU Hub) trực tiếp vào tab "AutoTrain Manager" của hệ thống DestinyQuant. Cho phép người dùng tùy chỉnh số lượng vòng lặp (n_trials), chọn các model/stream cụ thể để huấn luyện, và theo dõi trạng thái Real-time của các Job trên Cloud mà không cần thao tác qua code.

## 2. Định Nghĩa Vấn Top (Problem Statement)
Hiện tại việc gửi lệnh huấn luyện lên Cloud GPU Hub (Push to Cloud) đang là một nút bấm "chết": luôn chạy số vòng lặp cố định (500) và chạy toàn bộ các nhánh (ALL). Người dùng không có cách nào điều khiển chi tiết (ví dụ: chỉ train lại m1-match2 với 1000 vòng) hoặc theo dõi tiến độ Job đang chạy trên Cloud từ giao diện web.

## 3. Đối Tượng Người Dùng (Target Users)
- **Quản trị viên / Quant Trader**: Người điều hành hệ thống Dinh So, cần quyền kiểm soát chi tiết quá trình retrain model trên Cloud để tối ưu hóa thời gian tính toán và quota Kaggle.

## 4. Mục Tiêu & Metrics (Goals & Success Metrics)
- **Primary Goal**: Hoàn thiện vòng lặp MLOps UI/UX, biến Cloud GPU Hub thành một cánh tay nối dài liền mạch của DestinyQuant.
- **KPI 1**: 100% lệnh đẩy lên Cloud nhận đúng cấu hình `n_trials` và danh sách model được chọn từ UI.
- **KPI 2**: Hiển thị trạng thái Job (PENDING, RUNNING, DONE, FAILED) với độ trễ (polling) dưới 60s.

## 5. Phạm Vi Dự Án (Scope)

### Must-Have (P0)
- [ ] Giao diện: Thêm phần/Tab "Cloud AutoTrain" bên trong màn hình AutoTrain Manager hiện tại.
- [ ] Input: Cho phép nhập/chỉnh `n_trials` (số vòng lặp Optuna).
- [ ] Selector: Tích hợp lấy trạng thái của danh sách Models được chọn (checkbox) trên UI hiện tại để gửi lên Cloud.
- [ ] API Integration: Nâng cấp endpoint `POST /api/pipeline/train_cloud` để nhận payload {n_trials, selected_models}.
- [ ] Notebook Update: Cập nhật `cloud_train_pipeline.ipynb` để hiểu và parse cấu hình `selected_models` thay vì chạy hardcode.
- [ ] Monitor: Component hiển thị trạng thái Real-time của Job mới nhất.

### Should-Have (P1)
- [ ] Lịch sử các Cloud Jobs gần đây (History).

## 6. Ràng Buộc (Constraints)
- **Technical**: Giao diện viết bằng React (đang chạy trong `frontend_app/`). Backend FastAPI.
- **Data flow**: UI -> DS Engine -> Hub Client -> Hub API -> Kaggle Notebook. Thông số phải đi xuyên suốt toàn bộ chuỗi này.

## 7. Giả Định (Assumptions)
- Nút "Push to Cloud GPU" hiện tại sẽ được thay thế hoặc tích hợp vào form điều khiển mới.
- Component Checkbox chọn Model của UI hiện tại có thể bóc tách state để gửi kèm payload Cloud Train.

## 8. Rủi Ro & Mitigation (Risks & Mitigation)
| Rủi Ro | Mức Độ | Chiến Lược Giảm Thiểu |
|---------|---------|------------------------|
| Truyền tham số mảng (list of models) qua HUB_PARAMETERS bị lỗi format | Medium | Serialize danh sách models thành mảng string chuẩn xác, Notebook check `isinstance(list)` trước khi chạy. |
| Người dùng gửi quá nhiều Job (Spam) làm tràn quota | High | Disable/Khóa nút "Push to Cloud" khi trạng thái polling trả về RUNNING hoặc PENDING. |
| Mất đồng bộ UI khi refactor | Low | Giữ nguyên logic AutoTrain local, chỉ thêm cụm UI mới phục vụ riêng cho Cloud. |

## 9. Câu Hỏi Mở (Open Questions)
- Lịch sử Job (History) sẽ lưu ở DB của Dinh So hay mỗi lần xem sẽ query sang Hub API? (Khuyến nghị: Query Hub API để lấy single source of truth).

## 10. Bước Tiếp Theo (Next Steps)
- [ ] Chạy `/plan` để lên chi tiết Implementation Plan cho luồng Full-stack (React -> FastAPI -> Hub Client -> Notebook).
- [ ] Review và approve brief này.
