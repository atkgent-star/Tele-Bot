# Ghi Chú Phát Hành (Release Notes) - Phiên Bản v1.0.0

Chào mừng bạn đến với phiên bản đầu tiên **v1.0.0** của **Reusable Telegram Bot Module**!

---

## 🎯 Tổng Quan Dự Án
Dự án được thiết kế dưới dạng một **Module cắm-và-chạy (Plug-and-Play)**. Mục tiêu cốt lõi là giải quyết triệt để sự phụ thuộc của Bot vào logic nghiệp vụ của Host App (AI Trading / VanLy), cho phép các nhà phát triển tích hợp tính năng giao tiếp AI, gửi tin nhắn hàng loạt và kết nối tài khoản Web cực kỳ nhanh chóng.

## 🔑 Các Điểm Nhấn Công Nghệ
- **Loose Coupling (Khớp Nối Lỏng)**: Giao tiếp qua 2 interface `HostAppInterface` và `CacheBackend`.
- **Typing Effect**: Sử dụng Generator để phản hồi dạng Stream giống ChatGPT, bảo vệ khỏi lỗi edit quá nhanh của Telegram.
- **Spam Proof**: Hệ thống 2 lớp phòng thủ (Rate Limit cho Chat thông thường & Queue Hàng Đợi cho Broadcast gửi hàng loạt).
- **Smart Security**: Tự động lọc sạch HTML nguy hiểm để chống hacker chèn mã độc vào LLM.

## 🚀 Hướng Dẫn Kích Hoạt Nhanh (Quick Start)
1. Cấu hình file `.env` với `TELEGRAM_BOT_TOKENS=your_token_here`
2. Implement lớp handler kế thừa từ `HostAppInterface`.
3. Kích hoạt trong file khởi chạy chính của Host App:
```python
dp, registry, broadcast_service = setup_telegram_module(cache, my_logic)
```

## 🛡️ Cam Kết Chất Lượng
Phiên bản này đã đạt chứng nhận **QA Passed** thông qua quy trình Forgewright Test Gate với tỷ lệ bao phủ kiểm thử (Test Coverage) vượt ngưỡng **92%**.
