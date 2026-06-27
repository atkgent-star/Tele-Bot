---
title: Telegram Bot Config UI Plan
description: Kế hoạch triển khai giao diện cấu hình Telegram Bot với kiến trúc Zero-Trust.
tags: [plan, feature, bot, ui]
---

# Feature Plan: Telegram Bot Config UI (Zero-Trust)

## 1. Feature Overview
**Feature Name**: Web UI cấu hình Telegram Bot
**Goal**: Cung cấp giao diện frontend nhẹ (HTML/JS) để người dùng nhập Token Telegram Bot thay vì hardcode trong file `.env`. Áp dụng kiến trúc Zero-Trust Security.
**Target Users**: Administrator/Founder.

## 2. Technical Strategy
- **Frontend**: Sử dụng HTML, TailwindCSS (CDN), và `security-sdk.js`.
- **Backend (FastAPI)**: Host thư mục `src/frontend` qua `StaticFiles` tại `/bot-setup`.
- **API Integration**: Viết endpoint `POST /api/bot/config` để nhận Token, lưu file `bot_config.json`, đưa vào `os.environ` và gọi `setup_telegram_module()` để khởi tạo bot với Token mới.

## 3. Implementation Steps (Đã hoàn thành)
1. Tạo thư mục `src/frontend`.
2. Khởi tạo `index.html` từ mẫu `bot-settings.html` và thêm đoạn script `fetch` gọi API.
3. Chép `security-sdk.js` để xử lý Transport Encryption và UI Masking tại Local.
4. Cập nhật `src/dinhso_engine.py`: Thêm module `StaticFiles` mount frontend và thêm Endpoint `/api/bot/config`.

## 4. Zero-Trust Mechanics
1. UI Masking: Che Token trên giao diện (ví dụ: `1234********wxyz`).
2. Tương tác mượt mà: Có thể Test Connection để xác minh Token sống.
3. Lưu trữ cấu hình: Cấu hình lưu trữ tại `bot_config.json` bên phía Server để khởi động lại vẫn dùng được.

## 5. Next Steps (Các bước còn thiếu để Hoàn thiện)
Hiện tại UI cấu hình và API đã hoàn tất việc lưu Token và gọi `setup_telegram_module()`. Tuy nhiên, để Telegram Bot thực sự **nghe lệnh và gửi tin nhắn**, cần thực hiện thêm các bước sau trong `src/dinhso_engine.py`:
- [x] **Khởi động Polling Loop**: Sử dụng `aiogram.Bot` và gọi `dp.start_polling(bot)` chạy ngầm (Background Task) trong sự kiện `lifespan`.
- [x] **Khởi động Broadcast Worker**: Chạy `start_telegram_workers(broadcast)` dưới dạng Async Task để xử lý hàng đợi tin nhắn.
- [x] **Tự động Auto-Load**: Đọc `bot_config.json` lúc `startup` để khởi chạy 2 luồng trên tự động mỗi khi server restart.
- [x] **Graceful Restart**: Khi có request POST `/api/bot/config` mới, cần thiết lập logic để hủy (cancel) luồng Polling cũ và start lại luồng Polling mới với Token cập nhật.
