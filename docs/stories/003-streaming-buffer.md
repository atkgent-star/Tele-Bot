# Story #003: Streaming Buffer

## Epic
E-003: High-Performance Communication

## Priority
P0 (Core UX)

## Description
Là một user chat với Bot,
Tôi muốn thấy chữ hiện ra từ từ thay vì chờ 10 giây im lặng,
Để tôi biết AI đang phân tích và không bị lỗi.

## Acceptance Criteria
- [ ] AC-1: Viết class `StreamingBuffer` nhận input từ `AsyncGenerator`.
- [ ] AC-2: Thuật toán gom (debounce): Cứ sau mỗi 1.5 giây mới gọi `editMessageText` lên Telegram 1 lần để tránh lỗi 429.
- [ ] AC-3: Nếu nội dung không thay đổi, không gọi `editMessageText` (bắt exception `MessageNotModified`).
- [ ] AC-4: Luôn gửi lần cuối cùng khi Generator kết thúc để đảm bảo đủ 100% chữ.

## Technical Tasks
- [ ] Tạo file `src/telegram_bot/services/streaming.py`.
- [ ] Dùng `asyncio.Task` và `asyncio.sleep(1.5)` làm vòng lặp xả buffer.
- [ ] Quản lý trạng thái `last_sent_text` và `current_buffer`.
- [ ] Viết Unit Test mock `AsyncGenerator` nhả 10 tokens trong 2 giây, kiểm tra `editMessageText` chỉ bị gọi 2 lần.

## Dependencies
- Phụ thuộc `#001` (Core) và `#002` (Cache, để biết Rate Limit).

## Estimation
**Story Points**: 5
**Time Estimate**: 1.5 days

## Definition of Done
- Buffer debounce chạy chính xác ở 1.5s.
- Không văng lỗi `MessageNotModified` làm sập luồng.
