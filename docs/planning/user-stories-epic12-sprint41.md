# User Stories: EPIC 12 - Sprint 41

## Epic: E12-S41 - B3 Circuit Breaker

### US-001: Build Core B3 Architecture

**Story**:
As a System,
I want `B3_CircuitBreaker` using KL Divergence + Isolation Forest,
So that anomalies are detected accurately.

**Acceptance Criteria**:
- [ ] AC-1: `src/strategy/b3_circuit_breaker.py` is implemented independently without deleting `M7_CircuitBreaker` from `market_defenders.py`.
- [ ] AC-2: `check_and_update_breaker_state` calculates KL Divergence score > 0.15.
- [ ] AC-3: `check_and_update_breaker_state` integrates Isolation Forest parallel check.

**Edge Cases**:
- EC-1: Missing `sklearn` module for Isolation Forest -> Gracefully fallback to KL Divergence only.

**Dependencies**: None
**Estimation**: M (1 day)

---

### US-002: Auto-Reset & Shadow Mode

**Story**:
As an Admin,
I want auto-reset and shadow mode capabilities,
So that the breaker is autonomous and safe to deploy.

**Acceptance Criteria**:
- [ ] AC-1: System counts consecutive normal days when the market is stable.
- [ ] AC-2: Breaker automatically resets to NORMAL when normal days streak hits 3.
- [ ] AC-3: For the first 7 days of deployment, the breaker stays in "Shadow Mode" (returns `False` for trips but logs them).

**Edge Cases**:
- EC-1: A trip occurs before 3 normal days -> Reset streak counter to 0.

**Dependencies**: US-001
**Estimation**: M (1 day)

---

### US-003: Auditing & Escalation

**Story**:
As a Quant Risk Manager,
I want manual reset audit logs and 14-day escalation alerts,
So that I can intervene manually when the market crashes hard.

**Acceptance Criteria**:
- [ ] AC-1: A `manual_reset(reason, auditor)` function exists and logs to `cache/system_state.json`.
- [ ] AC-2: An escalation logic checks if tripped_days > 14 and returns a flag to trigger Telegram alerts.

**Edge Cases**:
- EC-1: Audit log file is locked by another process -> Handle gracefully and retry.

**Dependencies**: US-002
**Estimation**: S (0.5 day)
