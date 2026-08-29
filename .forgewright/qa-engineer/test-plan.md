# 📋 QA PRO TEST PLAN & TRACEABILITY
**Date:** 2026-08-24 23:17:45
**Scope:** Full Regression, Trade Champions Selection Config & Match3 Purge Audit

## 1. Test Matrix
- **Unit Testing:** 80 tests in `tests/unit/` (Dynamic Leverage, Harvester, Allocator 2.0, CPCV Splitter, Model Selection)
- **Trade Selection Integrity:** Validation of `config/trade_champions.json` & `get_active_trade_models()`
- **Taxonomy Shield:** Full source scan via `tools/taxonomy_guard.py` (0 violations)
- **Security & Payload Guard:** Models champion directory audit (<50MB cap, 0 oversized, 0 forbidden DBs)
- **Frontend Build Integrity:** Vite React App production build verification

## 2. Test Execution Target
- **Pass Threshold:** 100% (All 6 Layers)
- **Critical Components:** Model Selector, Swarm Consensus Matrix, A_Allocator 2.0, Pipeline Inference Runner.

