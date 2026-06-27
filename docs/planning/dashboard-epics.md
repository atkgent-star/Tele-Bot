# Epic Hierarchy: Dashboard Control Center

## Priority Matrix

| Epic ID | Epic Name | Priority | Story Count | Est. Effort |
|---------|-----------|----------|-------------|-------------|
| E-01    | System Overview & Leaderboard | P0 | 4 | M (3 days) |
| E-02    | Pipeline & Orchestrator Control | P0 | 3 | M (3 days) |
| E-03    | Configuration Manager (Tele-Bot) | P0 | 3 | S (2 days) |
| E-04    | Live Logs & Monitoring | P1 | 2 | S (2 days) |

## Epic Details

### E-01: System Overview & Leaderboard
**Goal**: Cung cấp cái nhìn tổng quan về sức khỏe hệ thống và xếp hạng các Champion Models.

**User Stories**:
- US-01: Xem tổng quan (Overview Stats)
- US-02: Xem Bảng xếp hạng (Leaderboard Table)
- US-03: Xem chi tiết Model Report Card
- US-04: Xem biểu đồ PnL

### E-02: Pipeline & Orchestrator Control
**Goal**: Điều khiển các tiến trình (Training, Inference) của AI trực tiếp trên giao diện thay vì dùng CLI.

**User Stories**:
- US-05: Kích hoạt/Dừng luồng Training
- US-06: Kích hoạt/Dừng luồng Inference
- US-07: Xem trạng thái các luồng (Running, Idle, Failed)

### E-03: Configuration Manager (Tele-Bot)
**Goal**: Quản lý cấu hình Telegram Bot và System Config (kế thừa tính năng `/bot-setup` đã có).

**User Stories**:
- US-08: Nhập và lưu Bot Token an toàn (Zero-Trust)
- US-09: Xem trạng thái kết nối Webhook/Polling
- US-10: Sửa đổi các tham số hệ thống (Evolution parameters)

### E-04: Live Logs & Monitoring
**Goal**: Theo dõi chi tiết tiến trình đang chạy theo thời gian thực.

**User Stories**:
- US-11: Hiển thị Terminal ảo cho Live Logs
- US-12: Filter/Search các loại Logs (Error, Info, Warning)
