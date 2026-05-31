# Release Notes: v1.1.0 (Core Foundation Update)

**Ngày phát hành:** 2026-05-31  
**Mức độ:** `Minor` (Tính năng mới và Nâng cấp Bảo mật)

Đây là bản phát hành chính thức đạt chuẩn **Sản xuất (Production-Grade)** đầu tiên của Telegram Bot Module. Phiên bản này tập trung hoàn thiện mảng bảo mật (Zero-Trust Security) và tối ưu hóa trải nghiệm tích hợp cho Developer (DevEx).

---

## 🌟 Tính năng mới & Nâng cấp (Features & Enhancements)

1. **Config Validator (`config.py`)**:
   - Sử dụng `pydantic-settings` để kiểm soát chặt chẽ các biến môi trường lúc khởi động.
   - Cơ chế **Fail-fast**: Nếu `TELEGRAM_BOT_TOKENS` bị thiếu hoặc sai định dạng, module sẽ ném lỗi và dừng ngay lập tức thay vì chạy ngầm sinh lỗi khó đoán (Fix Rủi ro R6).
2. **Frontend Security SDK (`security-sdk.js`)**:
   - Công bố thư viện chuẩn cho các dự án Host App dùng làm giao diện cấu hình Bot.
   - Triển khai **Bảo mật 3 Lớp**: Che giấu Token (Masking), Mã hóa đường truyền (RSA/AES), và Lưu trữ Local an toàn (Encrypted Storage).
3. **Smoke Test Suite**:
   - Tích hợp bài test cơ bản (`tests/smoke/`) cho quá trình khởi tạo và config.

## 📚 Tài Liệu (Documentation Updates)

- Thêm **`README.md`** chuẩn SDK (Quickstart 5 phút).
- Thêm **`customization-guide.md`** (Hướng dẫn tự động hóa cache/middlewares).
- Thêm **`troubleshooting.md`** (Cẩm nang bắt lỗi rớt mạng/rate limit).
- Thêm **`.env.example`** làm mẫu cấu hình gốc.
- Cập nhật **`integration-guide.md`**: Bổ sung hướng dẫn chạy bot theo chế độ Long-Polling.

## 🛡️ Điểm Gate QA-Pro
- **Layer 1-5**: Đạt (🟢 PASS 100%).
- **Trạng thái**: READY TO MERGE.

---

## 🛠️ Hướng Dẫn Nâng Cấp / Cài Đặt
Copy thư mục `src/telegram_bot/` thay thế cho phiên bản cũ trong dự án của bạn.
Sau đó cấu hình file `.env` theo `TELEGRAM_BOT_TOKENS` và khởi chạy. Mọi logic trong `HostAppInterface` vẫn tương thích ngược 100%.
