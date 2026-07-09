| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| T1 | Tích hợp `FeatureCacheManager` vào `build_dataset` | `src/strategy/feature_engineer.py` | `python -m pytest src/tests/test_feature_engineer.py` | ✅ Done |
| T2 | Bổ sung logic `attempt_crossover` | `src/strategy/graveyard_registry.py` | `python src/strategy/graveyard_registry.py` | ✅ Done |
| T3 | Kích hoạt vòng lặp Crossover khi test OOS thất bại | `src/strategy/auto_trainer.py` | `python src/strategy/auto_trainer.py` | ✅ Done |
| T4 | Thêm `vote_weight` Ramp-up cho `AgentProfile` | `src/optimizer/model_leaderboard.py` | `python src/optimizer/model_leaderboard.py` | ✅ Done |
| T5 | Cài đặt `TimeSeriesSplit` OOF Stacking cho Meta-Learner | `src/strategy/vltk/meta_learner.py` | `python src/strategy/vltk/meta_learner.py` | ✅ Done |
| T6 | Xây dựng Nightly Evolution Loop chuẩn Darwinian | `src/scripts/nightly_maintenance.py` | `python src/scripts/nightly_maintenance.py` | ✅ Done |
| T7 | Tạo DataClass `BacktestReport` chuẩn hóa Markdown | `src/mlops/backtest_report.py` | `python -m py_compile src/mlops/backtest_report.py` | ✅ Done |
| T8 | Xây dựng module `pipeline_health_check` chặn lỗi hệ thống | `src/scripts/pipeline_health.py` | `python src/scripts/pipeline_health.py` | ✅ Done |
| E12-1 | Tạo `B3_CircuitBreaker` (KL Divergence + Isolation Forest) | `src/strategy/b3_circuit_breaker.py` | `python -m pytest tests/test_b3_circuit_breaker.py` | ✅ Done |
| E12-2 | Implement Shadow Mode (7 days) & Auto-Reset (3 days) | `src/strategy/b3_circuit_breaker.py` | `python -m pytest tests/test_b3_circuit_breaker.py` | ✅ Done |
| E12-3 | Tạo hàm `manual_reset` với logic log Audit | `src/strategy/b3_circuit_breaker.py` | `python src/strategy/b3_circuit_breaker.py` | ✅ Done |
| E12-4 | Gắn B3 Circuit Breaker vào `orchestrator.py` | `src/orchestrator.py` | `python src/orchestrator.py` | ✅ Done |
| E12-5 | Doc Ops: Append Sprint 38-41 tasks to Master Checklist | `docs/planning/checklist.md` | `cat docs/planning/checklist.md` | ✅ Done |
| E12-6 | Doc Ops: Update Glossary in PRD for A v1/v2 | `docs/planning/prd.md` | `cat docs/planning/prd.md` | ✅ Done |
| E12-7 | Doc Ops: Create Rollback Procedures | `docs/planning/rollback-procedures.md` | `cat docs/planning/rollback-procedures.md` | ✅ Done |
| E12-8 | Doc Ops: Update System Design Mermaid | `docs/architecture/system-design.md` | `cat docs/architecture/system-design.md` | ✅ Done |
