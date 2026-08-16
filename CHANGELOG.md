# Changelog - Định Số (DestinyQuant)

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.9.0] - 2026-08-17

### Added
- **10.2-Year 125-Block CPCV Partitioning**: 121 Active Blocks + 4 Vault Blocks (120 days) in `src/data/partition_manifest.json`.
- **Monthly Vault Rotator**: 6-step invariant shift sequence and monthly PCA snapshot versioning (`src/data/vault_rotator.py`).
- **16-D Market Regime Vectors**: 4 sub-layers (Distribution, Markov, FFT 90d, PCA) with vectorized 2D Numpy indexing (`src/strategy/feature_builders/market_regime_builder.py`).
- **Two-Tier Soft-Gate Bootstrap**: 1000 resamples bootstrap confidence bound condition in `src/strategy/trainers/base_stream_trainer.py`.
- **Dynamic Multi-Stream Sizing Controller**: Regime-adaptive $K_T$ sizing with Alpha/Defensive/Pass modes (`src/strategy/dynamic_sizing_controller.py`).
- **Cloud Train Payload Guard**: Enforced strict < 50MB payload filter in `src/mlops/hub_client.py`.

### Changed
- **Frontend Leaderboard**: Redesigned to FinTech Dark Mode with Silent Background Refresh via SSE.
- **Combo PnL Calculation**: Standardized pair combination $C(n, 2)$ evaluation for Combo 2/3.
- **Frontend Version**: Bumped `frontend_app` package.json to v2.9.0.

### Fixed
- Fixed 21-million loop slowdown in `PartitionGuardedLoader` using `set(unique_dates)`.
- Fixed Kaggle 408 / REJECTED bug by eliminating bloated JSONL files from staging.
- Fixed 0% Training-Serving Skew across batch and live inference modes.

## [2.7.0] - 2026-07-14
- Cloud AutoTrain Widget Integration and Polling status.
