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
