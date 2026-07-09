# Epic Hierarchy: EPIC 12 - Vanguard Architecture (Sprint 41)

## Priority Matrix

| Epic ID | Epic Name | Priority | Story Count | Est. Effort |
|---------|-----------|----------|-------------|-------------|
| E12-S41 | B3 Circuit Breaker (Productionize) | P0 | 3 | M (3 days) |

## Epic Details

### E12-S41: B3 Circuit Breaker
**Goal**: Triển khai cầu dao tổng có khả năng tự phục hồi, bảo vệ hệ thống khỏi những cú sập cấu trúc đột ngột.

**User Stories**:
- US-001: Build Core B3 Architecture (KL Divergence + Isolation Forest)
- US-002: Auto-Reset & Shadow Mode (7 days log only)
- US-003: Auditing & Escalation (>14 days Telegram Alert)

**Success Criteria**:
- 0% sai lệch khi ngắt luồng trong chế độ Shadow Mode.
- Hệ thống có thể tự reset về trạng thái bình thường sau 3 ngày an toàn.
- Audit log cho việc manual_reset được ghi nhận đầy đủ vào system_state.json.

**Dependencies**: None.
