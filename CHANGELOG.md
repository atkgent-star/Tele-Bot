# Changelog - Định Số (DestinyQuant)

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.11.0] - 2026-08-30

### Added
- **Sprint 2.0 Foundation Layer**:
  - `src/mlops/state_utils.py`: Safe atomic JSON writes (`atomic_write`) and cross-platform multi-process file locking (`file_lock`).
  - `src/mlops/vault_guard.py`: Zero Data Leakage runtime assertion `assert_active_pool_only()` enforcing cutoff date `2026-04-18`.
  - `src/mlops/artifact_naming.py`: Deterministic 8-char hex `compute_feature_mask_hash` and standardized artifact paths.
  - `src/strategy/trainers/base_stream_trainer.py`: Precomputed Active Pool predictions cache (`_precompute_existing_champion_predictions`).
- **Phase 6 MAP-Elites 3D Grid Archive (125 Niches)**:
  - `src/mlops/map_elites_archive.py`: 3D Behavioral Grid Archive ($5 \times 5 \times 5 = 125$ niches) covering Daily Bets, Max Drawdown, and Temporal Correlation.
  - Age-Aware Regime Discount with 14-day elite grace period for dynamic archive maintenance.
  - `src/mlops/map_elites_gc.py`: Automated garbage collector archiving orphaned models.
- **Phase 7 Genetic AutoFE & Symbolic Interaction Miner**:
  - `src/strategy/feature_builders/auto_feature_evolver.py`: Genetic feature interaction miner (Ratio, Product, Diff, Log-Ratio) with Vault & Lookahead Guards.
  - `src/strategy/feature_builders/symbolic_feature_miner.py`: Mathematical formula miner for Active Pool signals.
  - Non-blocking background worker via `subprocess.Popen` and timestamp lock.
- **Phase 8 Marginal IC Closed-Form Rayleigh Quotient Reward**:
  - Exact Rayleigh Quotient optimization $w^* = (\Sigma + \lambda I)^{-1} r$ for champion portfolio contribution.
  - Outer filtered re-ranking with Top-5 Cap (`top_k_after_rerank: 5`).
- **Phase 9 DoubleEnsemble & RegimeRouter**:
  - `src/mlops/double_ensemble_reweighter.py`: Qlib $H$-value sample reweighting over 6 sub-models with standard H5 serialization.
  - `src/strategy/regime_router.py`: Macro-regime router with 3 semantic clusters (`TrendingUp`, `HighVolatility`, `Sideways`) and softmax temperature blending.
- **Phase 10 Caruana Greedy Ensemble Stacking**:
  - `src/mlops/caruana_ensemble_selector.py`: Brier score greedy selection and `select_bagged()` Bootstrap ensemble optimization (H4 FIX).
  - Integration with `TrainerM8Consensus` and `AllocatorTrainer`.

### Fixed
- Fixed H4: Corrected class name typo to `CaruanaGreedySelector` while keeping backward compatible alias `CasuanaGreedySelector`.
- Fixed H5: Resolved DoubleEnsemble prediction signature and feature mask serialization.
- Fixed M4: Semantic labeling of K-Means market clusters and explicit `REGIME_FEATURE_COLUMNS`.
- Fixed C4: Added strict `assert_active_pool_only()` guards inside `RegimeRouter.fit()` and `BaseStreamTrainer._build_xgb_with_double_ensemble()`.

## [2.10.0] - 2026-08-18

### Added
- **Polars Core Engine**: Polars v1.43+ vectorized expressions and lazy evaluation for Feature Engineering (`src/strategy/feature_builders/lottery_tech_builder.py`).
- **Multi-Tier Swarm Sub-Champion Extractor**: Polars SQLite Scanner & Euclidean Parameter Diversity Clustering (Greedy Max-Min Selection) extracting 500 Elite Sub-Champions (`src/strategy/swarm_subchampion_extractor.py`).
- **Swarm Predictions Parquet Table**: ZSTD-compressed swarm prediction matrix with 7 standard data contract fields (`cache/swarm_predictions.parquet`).
- **M8 Swarm Consensus Evolution**: Tiered Confidence Weighted Voting ($W = 2^{\text{folds}-1}$) and Shannon Entropy statistics integrated into M8 consensus matrix generator (`src/strategy/m8_consensus_engineer.py`).
- **A_Allocator Polars Zero-Copy Pivot**: Accelerated OOF equity curve pivoting via Polars group-by & pivot ($< 15\text{ms}$, 500x speedup over Pandas).
- **Cloud Train Payload Guardrail**: Enforced exclusion of all cache matrices, parquet, and JSONL audits to prevent Kaggle HTTP 408 / REJECTED errors (`src/mlops/hub_client.py`).
- **Post-Cloud Auto-Trigger Hook**: Automatic execution of swarm extraction upon downloading Cloud artifacts.

### Fixed
- Fixed Bug #1: Missing Parquet matrix export in `SwarmSubchampionExtractor.extract_and_save()`.
- Fixed Bug #2: `target_col` argument mismatch in `test_a_allocator_swarm.py`.
- Fixed Gap #4: Integrated `build_swarm_consensus_features()` directly into `build_consensus_matrix()` for M8 XGBoost Stacking.
- Fixed Gap #3: Replaced Pandas pivot bottleneck with native Polars fast pivot in `AllocatorTrainer._get_dataframe()`.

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
