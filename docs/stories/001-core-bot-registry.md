# Story #001: Core Architecture & Bot Registry

## Epic
E-001: Core Architecture & Routing

## Priority
P0 (Blocker cho toàn bộ dự án)

## Description
Là một lập trình viên AI Trading,
Tôi muốn Bot Module hỗ trợ kiến trúc Multi-Bot Registry và Webhook,
Để tôi có thể dùng nhiều Token khác nhau điều khiển nhiều Bot cùng lúc từ một server duy nhất.

## Acceptance Criteria
- [ ] AC-1: Khởi tạo các DTO model `UnifiedDTO`, `LinkResult`, `BroadcastPayload` (Pydantic v2).
- [ ] AC-2: Tạo interface `HostAppInterface` có hàm `on_message` trả về `AsyncGenerator`.
- [ ] AC-3: Viết class `BotRegistry` lưu danh sách các `aiogram.Bot` instance dựa trên `bot_token`.
- [ ] AC-4: Viết FastAPI router POST `/api/v1/telegram/{bot_token}/webhook`.
- [ ] AC-5: Router nhận Request, tự động tìm đúng Bot trong Registry, parse thành `UnifiedDTO` và chuyển cho HostApp.

## Technical Tasks
- [ ] Tạo file `src/telegram_bot/schemas.py`.
- [ ] Tạo file `src/telegram_bot/interface.py`.
- [ ] Tạo file `src/telegram_bot/registry.py`.
- [ ] Tạo file `src/telegram_bot/router.py`.
- [ ] Viết unit tests mock FastAPI client để gửi giả lập 1 webhook request.

## Dependencies
- Không có.

## Estimation
**Story Points**: 5
**Time Estimate**: 1.5 days

## Definition of Done
- Code pass Pydantic validation.
- Unit tests run success.
- Router trả HTTP 200 ngay lập tức khi nhận update.
