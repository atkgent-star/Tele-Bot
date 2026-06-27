# Changelog - Telegram Bot Module

Tất cả các thay đổi đáng chú ý đối với dự án này sẽ được ghi nhận trong file này.
Định dạng dựa trên [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.1.0] - 2026-05-31
### Added (Tính năng mới)
- **T-308**: `ConfigValidator` (`config.py`) sử dụng `pydantic-settings` để kiểm tra biến môi trường lúc khởi động (Fail-fast).
- **T-311**: `security-sdk.js` - Bộ Frontend SDK để che (Masking) và mã hóa (Encrypt) Token phía client.
- **T-312**: UI Template `bot-settings.html` để dễ dàng tạo màn hình cấu hình Bot trên các dự án Host.

### Security (Bảo mật)
- Nâng cấp tiêu chuẩn bảo mật lên **Zero-Trust Secret Management** (ADR-007).
- Ngăn chặn hoàn toàn việc lưu Plaintext API Keys phía Frontend.

## [1.0.0] - 2026-05-29
### Added
- **Core Architecture**: `HostAppInterface`, `UnifiedDTO`.
- **Async Streaming**: Xử lý `AsyncGenerator` để đẩy chữ (Streaming Buffer).
- **Webhook & Polling**: Hỗ trợ 2 chế độ kết nối với Telegram.
- **Background Worker**: `BroadcastWorker` có queue thông minh và tự động backoff (429 Rate Limit).
- **Cache**: `InMemoryCacheBackend` để nhớ luồng Context theo Thread.
