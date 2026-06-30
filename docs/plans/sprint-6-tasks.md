# Sprint 6: Tiền Đạo Tấn Công - Match 2 Số & Vòng Lặp Tiến Hóa

## Mục tiêu
Tập trung toàn lực vào **Match 2 Số (L2)**, áp dụng tỷ lệ fee Offline (23-80) hoặc Online (27-99).
Tạo ra một **Auto-Trainer Agent (Bot Tự Học)** chạy liên tục để nhào nặn mô hình XGBoost cho đến khi tìm được điểm gãy của nhà cái (PnL > 0) trên tập Test.

## Task 6.1: Nâng cấp Sinh Khí (Cross-Features)
- [ ] Bổ sung đặc trưng Hình thái số học: Chia tách con số thành `head` (Đầu) và `tail` (Đuôi) để XGBoost nhận diện được chạm.
- [ ] Cross-Feature: Liên kết Thiên Can/Địa Chi của ngày với Đầu/Đuôi của số (Để máy tự tìm xung khắc Ngũ hành).

## Task 6.2: Lò Bát Quái (Auto-Trainer Loop)
- [ ] Viết `src/strategy/auto_trainer.py`.
- [ ] Cấu hình Optuna chạy 100+ vòng mô phỏng, tối ưu hóa mục tiêu **Maximize Cross-Validation PnL**.
- [ ] Điều kiện thoát: Chạy kiểm định Out-of-Sample (Tập Test 2024), nếu PnL < 0, tự động thay đổi Seed và không gian tìm kiếm, chạy lại vòng lặp. Nếu PnL > 0, phát chuông báo động và lưu Model.
