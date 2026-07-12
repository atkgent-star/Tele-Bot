# Release Notes v2.6.0

## 🚀 Tính năng mới (New Features)
- **Tích hợp Cloud GPU Hub**: Tự động hóa MLOps bằng việc chạy Job huấn luyện (XGBoost + Optuna) trực tiếp trên nền tảng Cloud (Kaggle).
  - Bổ sung `src/mlops/hub_client.py` với tính năng đóng gói Notebook và gửi qua API.
  - Tích hợp Webhook an toàn `x-hub-signature-256` trên `src/dinhso_engine.py` để nhận thông báo khi huấn luyện hoàn tất.
  - Tự động download và áp dụng model mới nhất ngay sau khi hoàn thành chạy trên Cloud.

## 🛠 Cập nhật & Cải thiện (Improvements)
- Thêm file mẫu Jupyter Notebook (`cloud_train_pipeline.ipynb`) để chạy trên nền tảng Kaggle kernels.
- Bổ sung tool trigger tự động (`src/scripts/trigger_cloud_train.py`).
- Fix một số cảnh báo trong hệ thống Dashboard.

## 🔒 Bảo mật (Security)
- Quá trình giao tiếp với Cloud GPU Hub được bảo vệ qua webhook secret key bằng hàm băm mã hoá HMAC SHA-256.

*Phát hành bởi ABI Agent theo chuẩn MLOps V5.*
