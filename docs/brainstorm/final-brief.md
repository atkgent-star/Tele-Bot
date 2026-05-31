# Final Brief: Reusable Telegram Bot Module

## 1. Problem Statement
Các dự án (AI Trading, VanLy) cần giao tiếp với người dùng qua Telegram vì tiện lợi và update nhanh hơn Web. Tuy nhiên, việc code lại logic Telegram cho mỗi dự án gây lãng phí. 
Cần một module Bot "cắm là chạy" (Plug & Play), nhận trách nhiệm giao tiếp với Telegram, sau đó chuyển yêu cầu xử lý logic và tính tiền lại cho dự án gốc (Host App).

## 2. Target Users & Scale
- **Quy mô**: ~100 users (giai đoạn đầu), đa số dùng cả Mobile và Desktop.
- **Phân quyền**: Có phân biệt user thường và VIP (gói VIP được cấu hình ở dự án gốc, Bot chỉ check và áp dụng).

## 3. Core Features & Priority (V1)
Dự kiến hoàn thành trong **2 tuần**:
1. **Core Foundation**: Nền tảng Bot, nhận và trả lời tin nhắn cơ bản.
2. **Streaming Text**: Hiệu ứng gõ chữ từ từ (giống ChatGPT) để cải thiện UX khi AI xử lý lâu.
3. **Thread Context**: Bot nhớ được ngữ cảnh khi user reply lại tin nhắn cũ.
4. **Deep Linking**: User click link từ web -> tự động nhận diện tài khoản trên Telegram (chống mạo danh, liên kết ví tiền).
5. **Broadcast**: Tính năng Host App gửi thông báo khẩn (Thiên Nga Đen) cho hàng loạt user mà không bị Telegram chặn vì spam.

## 4. Technical Constraints & Decisions
- **Cache / Database**: 
  - Module Bot KHÔNG dùng DB riêng (Host App lo việc đó).
  - Sử dụng Memory Cache cho giai đoạn 1 để dễ setup (không cần cài Redis).
  - *Thiết kế sẵn công tắc (Interface)* để chuyển sang dùng Redis ở Giai đoạn 2 khi cần scale.
- **Triển khai**: Chạy local trước, sau đưa lên VPS cùng với Host App.
- **Đóng gói**: Dùng dạng thư mục Copy-Paste cho Giai đoạn 1 để linh hoạt chỉnh sửa. Sau khi ổn định mới cân nhắc đóng gói thành thư viện `pip`.
- **Ngôn ngữ**: Đa ngôn ngữ (i18n) sẽ đưa vào lộ trình Giai đoạn 2.
