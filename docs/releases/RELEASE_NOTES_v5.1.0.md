# Release Notes: v5.1.0 (Sprint 45 Post-Fix)

## Core Architectural Changes
* **Unified Portfolio Commander (`trainer_a_allocator.py`)**:
  * Migrated to `MultiOutputRegressor` to handle 6 concurrent target streams (`m1/m2/m3` x `match2/top2`) within a single meta-model.
  * Solved "Data Starvation" and "Localized Blindness" by eliminating siloed models.
* **Warm Start Safeguard (`base_stream_trainer.py`)**:
  * Patched warm start feature logic to gracefully skip `feature_weights` injection on existing `XGBClassifier` models. Prevents decision tree topology conflicts during retrains.
* **Capital Risk Control**:
  * Implemented a `20% Watermark Take Profit` mechanism: Automatically moves 50% of surplus profits to a safe reserve once bankroll surpasses the 1.2x peak threshold.

## Dependency Fixes
* **Pydantic Graph Migration (`v5_graph_runner.py`)**:
  * Updated API calls from `GraphBuilder` to the newer `Graph(nodes=[...])` structure to resolve breaking changes in the latest `pydantic_graph` package. Test suite `test_v5_graph_runner.py` is now 100% green.

## Quality Status
* **Test Suite**: 101 tests passed, 0 errors, 1 skipped.
* **Quality Gate**: Passed (Score: 100%). No secret leaks. Code aligns with architecture specs.
