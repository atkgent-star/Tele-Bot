# Epic Hierarchy: V5 Agentic Trading Nâng Cao

> **Lưu ý**: Tài liệu này chứa các Epic thuộc V5 Agentic Trading (Epic 2, 3, 4, 5, 8, 9, 10), mở rộng cho hệ thống Định Số. Xem PRD chi tiết tại: [v5-agentic-prd.md](v5-agentic-prd.md).

## Priority Matrix

| Epic ID | Epic Name | Priority | Story Count | Est. Effort | Trạng Thái Mở Khóa |
|---------|-----------|----------|-------------|-------------|--------------------|
| E-002   | Divergence Scanner | P2 | 2 | S (2 days) | ✅ DONE |
| E-003   | Hierarchical 2-Stage Model | P2 | 2 | M (4 days) | 🟢 UNLOCKED |
| E-004   | CMA-ES Evolutionary Gym | P1 | 3 | L (7 days) | ✅ DONE |
| E-005   | Debate Swarm & XAI | P2 | 2 | M (3 days) | ✅ DONE |
| E-008   | ClickHouse Data Infra | P2 | 1 | S (2 days) | ✅ DONE (Pending Run) |
| E-009   | Cross-Stream Portfolio | P2 | 2 | M (4 days) | ✅ DONE |
| E-010   | CIO Strategic Brain | P2 | 3 | L (5 days) | ✅ DONE |
| E-011   | Unified Report Schema | P1 | 4 | M (3 days) | ✅ DONE |

## Epic Details

### E-004: CMA-ES Evolutionary Gym
**Goal**: Tối ưu hóa tự động các tham số chiến lược (Kelly fraction, thresholds) để hệ thống tự tiến hóa.

**User Stories**:
- US-401: Setup CMA-ES global gene optimization.
- US-402: Implement Nested WFO fitness evaluation.
- US-403: Auto-export strategy parameters to JSON.

**Success Criteria**:
- Loss function (Brier + Sharpe penalty) hội tụ sau max_iter.
- Không bị OOM khi train 200+ thế hệ.

**Dependencies**: Epic 0 v2 (SIGNAL_DETECTED)

---

### E-005: Debate Swarm & XAI
**Goal**: Sinh báo cáo giải thích (Explainable AI) khi Quant và Huyền học mâu thuẫn.

**User Stories**:
- US-501: PydanticAI Agent integration.
- US-502: Telegram XAI notification template.

**Success Criteria**:
- Schema Validation Rate 100% (LLM không phá hỏng xác suất Quant).

**Dependencies**: Epic 2 (Divergence Scanner), Epic 0 v2.
