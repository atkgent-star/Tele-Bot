# Sprint Planning: Reusable Telegram Bot Module

## 🏃 Sprint 1: Core Foundation & Streaming (Tuần 1)
**Goal**: Xây dựng nền tảng đa Bot (Multi-Bot Registry), nhận tin nhắn qua Webhook và trả lời bằng hiệu ứng Streaming (chữ chạy).

| Story ID | Title | Points |
|----------|-------|--------|
| #001 | Core Architecture & Bot Registry | 5 |
| #002 | InMemory Cache & Rate Limiting | 3 |
| #003 | Streaming Buffer (Hiệu ứng gõ chữ) | 5 |

**Total Points**: 13
**Trạng thái**: Sẵn sàng code.

---

## 🏃 Sprint 2: Deep Linking, Context & Broadcast (Tuần 2)
**Goal**: Tích hợp các luồng nghiệp vụ sâu (Context, Linking, Broadcast) và bảo mật, đóng gói tài liệu.

| Story ID | Title | Points |
|----------|-------|--------|
| #004 | Deep Linking & Thread Context | 5 |
| #005 | Broadcast Worker & Queue | 8 |
| #006 | Security (Fernet/Idempotency) & Docs | 5 |

**Total Points**: 18
**Trạng thái**: Đợi Sprint 1 hoàn thành.

---

## 📊 Story Sequence Diagram

```mermaid
graph TD
    S001[#001 Core & Bot Registry] --> S002[#002 Cache & Rate Limit]
    S001 --> S003[#003 Streaming Buffer]
    
    S002 --> S004[#004 Deep Linking & Context]
    S002 --> S005[#005 Broadcast Worker]
    
    S004 --> S006[#006 Security & Docs]
    S005 --> S006
    
    style S001 fill:#e1f5e1
    style S002 fill:#e1f5e1
    style S003 fill:#e1f5e1
    style S004 fill:#ffe1e1
    style S005 fill:#ffe1e1
    style S006 fill:#ffe1e1
```

## ✅ Tiêu Chí Hoàn Thành Của Toàn Dự Án (DoD)
- Code coverage tối thiểu 80%.
- Không có lỗi Race Condition hoặc Rate Limit 429 khi stress test Broadcast.
- Có thư mục `integration-docs` chứa hướng dẫn copy-paste chi tiết.
