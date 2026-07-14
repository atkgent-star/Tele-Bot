| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| T-00A | Tạo Endpoint `GET /api/pipeline/cloud_status` gọi API sang Hub để check status thật (Tránh nghẽn Webhook) | src/dinhso_engine.py & hub_client.py | | DONE |
| T-00B | Thêm logic Guard vào `POST /api/pipeline/train_cloud`: Chặn Spam click nếu Job trước đang RUNNING/PENDING | src/dinhso_engine.py | | DONE |
| T-01 | Phân tích state `selected_models` trong AutoTrainManager hiện tại | src/frontend_app/src/components/AutoTrainManager.jsx | | DONE |
| T-02 | Tạo Component `CloudTrainWidget` để hiển thị input `n_trials` (số vòng), input `hours` (số giờ tối đa) và nút submit | src/frontend_app/src/components/AutoTrainManager.jsx | | DONE |
| T-03 | Code logic `handleCloudTrain` gom payload và POST `/api/pipeline/train_cloud` | src/frontend_app/src/components/AutoTrainManager.jsx | | DONE |
| T-04 | Code logic Polling GET `/api/pipeline/cloud_status` (mỗi 10s) + Update UI status | src/frontend_app/src/components/AutoTrainManager.jsx | | DONE |
| T-05 | Đảm bảo nút "Push to Cloud" bị disable khi đang ở trạng thái PENDING/RUNNING | src/frontend_app/src/components/AutoTrainManager.jsx | | DONE |
