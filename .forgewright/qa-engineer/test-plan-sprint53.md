# 🧪 Test Plan: Sprint 53 — Anti-Overfit Gate + PCA Hardening + MLOps Integrity

**Target**: Sprint 53 Codebase Verification  
**Standard**: The 6-Layer Quality Gate (Forgewright / ABI Quality Standards)  
**Date**: 2026-08-26  

---

## 🎯 Phạm Vi Kiểm Thử (Scope)

1. **Anti-Overfit Gate & Deflated Sharpe Ratio (DSR)**:
   - Công thức `compute_deflated_sharpe_ratio()` theo Bailey & López de Prado (2014).
   - Ngưỡng lọc `DSR >= 0.95` và hard gate `pnl_10y > 0`.
   - Lưu metadata `dsr`, `dsr_n_trials`, `dsr_certified` vào `_threshold.json`.

2. **PCA Fit-on-Train Hardening**:
   - `EMBARGO_DAYS = 30` giữa Train và Val.
   - Fold-level PCA versioning (`pca_encoder_fold{id}.pkl`).
   - Sanity check Explained Variance Ratio $\ge 35\%$.
   - Live Inference PCA transform trong `model_inference.py`.

3. **MLOps Single-Source Vault Cutoff & Dynamic Circuit Breaker**:
   - `get_vault_cutoff_date()` đọc từ `partition_manifest.json` (`2026-04-18`).
   - Assertion Vault Breach fail loudly.
   - Dynamic Circuit Breaker 3 tầng (10%, 20%, 30%).
   - Audit logs (`circuit_breaker_events.jsonl`, `vault_breach.jsonl`).

4. **Live-vs-Backtest Divergence Monitor**:
   - Tự động phát hiện phân kỳ khi Live Sharpe (20d) < 50% Backtest Sharpe.
   - Kích hoạt `LEVERAGE_ZERO` và ghi `audit_log/live_backtest_divergence.jsonl`.
   - Tích hợp Bước 5.5 vào `orchestrator.py`.

5. **Regression & Taxonomy**:
   - Không làm gãy các luồng test lõi (`test_a_allocator.py`, `test_b3_circuit_breaker.py`, `test_wfo_splitter.py`, `test_hierarchical_fallback.py`).
   - Đạt 100% [PASS] Taxonomy Guard.
