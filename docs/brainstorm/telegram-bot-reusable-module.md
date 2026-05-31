# Brainstorm: Reusable Telegram Bot Module (Plug & Play)

## 1. Vấn Đề & Mục Tiêu (Problem Space)
- **Nhu cầu:** Cần một module Telegram Bot hỗ trợ giao tiếp 2 chiều, quản lý luồng tác vụ (Job Tracking) và nạp/trừ Credit.
- **Vấn đề cốt lõi:** Nếu code module này dính chặt (tightly-coupled) vào dự án hiện tại (AI Trading), thì khi làm dự án khác (VD: Vận Lý, Bất Động Sản), Developer sẽ phải tốn công bóc tách và viết lại từ đầu.
- **Giải pháp:** Xây dựng module theo chuẩn **Plug-and-Play**. Chỉ cần copy mã nguồn sang dự án mới, cấu hình `.env`, cắm logic AI của dự án vào là Bot có thể chạy ngay.

## 2. Các Giả Định Khung Kiến Trúc (Assumptions to Validate)

### A. Mức độ đóng gói (Encapsulation)
- Module sẽ được đặt gói gọn trong 1 thư mục duy nhất (VD: `src/modules/telegram_bot/`).
- Mọi API Webhook, Database Models, và Logic của Telegram sẽ nằm kín trong thư mục này.

### B. Khả năng "Cắm" Logic (Logic Injection / Callbacks)
- Module Bot không tự biết cách trả lời câu hỏi. Nó cần định nghĩa một "Interface" (Cổng giao tiếp).
- Ví dụ: Khi người dùng chat, Bot sẽ ném tin nhắn đó qua một hàm `handle_user_message(text)`. Dự án chủ (Host App) sẽ viết nội dung cho hàm này (gọi LangGraph, GPT, RAG,...) và trả kết quả lại cho Bot gửi đi.

### C. Quản lý Database & State độc lập
- Bot cần có các bảng DB riêng biệt như `tg_users`, `tg_bot_jobs`, `tg_credits` để không đụng chạm đến schema DB gốc của dự án.
- Sử dụng Prefix trên Redis (VD: `tg_bot:session:12345`) để không ghi đè dữ liệu của hệ thống chủ.

## 3. Câu Hỏi Khám Phá (Discovery Questions)
(Chờ phản hồi từ người dùng)
- Đóng gói dạng thư mục copy-paste hay thư viện pip?
- Logic tính tiền sẽ nằm trong Bot hay do dự án chủ quyết định?
- Có cần quản lý đa ngôn ngữ (i18n) cho Bot không?
