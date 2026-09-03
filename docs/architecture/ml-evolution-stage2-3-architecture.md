# ML Evolution Engine Stage 2 & 3 — System Architecture

---
**Metadata**
- **Document ID**: `ARCH-ML-EVO-STAGE2-3`
- **Version**: `2.2.0`
- **Created Date**: `2026-08-30`
- **Scope**: Multi-Stream Quantitative ML & Evolutionary Reinforcement Architecture (Stage 2 & Stage 3)
- **Status**: Production Ready (Quality Gate 10-Layer Passed)
- **Related Specs**: [`sprint-ml-evolution-stage2-final-v1.2.md`](../planning/sprint-ml-evolution-stage2-final-v1.2.md), [`requirement-contract.json`](../planning/requirement-contract.json)
---

## 1. Executive Summary & Core Objectives (Mục Tiêu Cốt Lõi)

Hệ thống **ML Evolution Engine Stage 2 & 3** là tầng kiến trúc tiến hóa máy học thế hệ mới của nền tảng **DinhSo Quantitative Trading Engine**. Hệ thống khắc phục toàn diện các điểm nghẽn của WFO truyền thống (chống hiện tượng Champion song sinh, chống suy thoái mẫu theo thời gian, chống overfitting khi tập validation nhỏ, và triệt tiêu 100% rủi ro Data Leakage).

```mermaid
graph TD
    subgraph Foundation ["Sprint 2.0: Foundation & Guard Layer"]
        SG["Vault Guard (assert_active_pool_only)"]
        SU["State Utils (atomic_write + file_lock)"]
        AN["Artifact Naming (feature_mask_hash 8-char hex)"]
        PC["Precomputed Active Pool Cache"]
    end

    subgraph SearchEvolution ["Stage 2: Behavioral Diversity & Feature Evolution"]
        ME["Phase 6: MAP-Elites 3D Grid Archive (125 Niches)"]
        AF["Phase 7: Genetic AutoFE + Symbolic Miner"]
        IC["Phase 8: Marginal IC Closed-Form Rayleigh Quotient Reward"]
    end

    subgraph RobustEnsemble ["Stage 3: Adaptive Meta-Ensemble & Stacking"]
        DE["Phase 9: DoubleEnsemble Sample Reweighter (H-value)"]
        RR["Phase 9: RegimeRouter (3 Semantic Clusters)"]
        CS["Phase 10: Caruana Greedy Stacking + Bagged Selection"]
    end

    Foundation --> SearchEvolution
    SearchEvolution --> RobustEnsemble
    RobustEnsemble --> M8["M8 Consensus Trainer"]
    RobustEnsemble --> A2["A_Allocator 2.0 Portfolio Commander"]
```

---

## 2. Six Architectural Pillars (Sáu Phân Hệ Trọng Yếu)

### 2.1. Sprint 2.0 — Foundation & The Vault Guard Layer
- **[`src/mlops/vault_guard.py`](../../src/mlops/vault_guard.py)**: Khóa cứng runtime assertion `assert_active_pool_only(dates, vault_cutoff_date="2026-04-18")`. Mọi quá trình huấn luyện, trích xuất đặc trưng, và tìm kiếm siêu tham số nếu chạm vào tập Holdout 120 ngày sẽ lập tức ném ngoại lệ `VaultLeakageError`.
- **[`src/mlops/state_utils.py`](../../src/mlops/state_utils.py)**: Cung cấp `atomic_write()` thông qua file tạm `.tmp` và `os.replace()` nguyên tử, kết hợp `file_lock()` đa tiến trình tương thích Windows (`msvcrt`) và POSIX (`fcntl`).
- **[`src/mlops/artifact_naming.py`](../../src/mlops/artifact_naming.py)**: Định danh chuẩn hóa artifact models với hash mặt nạ đặc trưng 8 ký tự hex: `MB_m1_match2_xgb_f7a2b9c1.joblib`.
- **`BaseStreamTrainer._precompute_existing_champion_predictions()`**: Nạp sẵn ma trận dự báo của toàn bộ Active Pool trước vòng lặp tối ưu hóa, loại bỏ hoàn toàn việc nạp trùng lặp.

### 2.2. Phase 6 — MAP-Elites 3D Behavioral Grid Archive
- **[`src/mlops/map_elites_archive.py`](../../src/mlops/map_elites_archive.py)**: Không gian hành vi 3 chiều ($5 \times 5 \times 5 = 125$ niches):
  1. *Dimension 1*: Tần suất Allocate trung bình ngày (`avg_daily_bets` $\in [0, 5]$).
  2. *Dimension 2*: Mức sụt giảm tài sản cực đại (`max_drawdown` $\in [0, 0.40]$).
  3. *Dimension 3*: Độ tương quan thời gian theo phân vị (`temporal_corr` $\in [-1, 1]$).
- **Age-Aware Regime Discount**: Cơ chế tự động chiết khấu điểm chất lượng (QD score) theo thời gian cho các Elite cũ khi thị trường đổi trạng thái, đồng thời có ân hạn (grace period 14 ngày) để bảo vệ các Elite trẻ.
- **[`src/mlops/map_elites_gc.py`](../../src/mlops/map_elites_gc.py)**: Tự động di chuyển các Champion mồ côi không nằm trong Top 10 Archive sang `models_champion_archive/`.

### 2.3. Phase 7 — Genetic AutoFE & Symbolic Interaction Miner
- **[`src/strategy/feature_builders/auto_feature_evolver.py`](../../src/strategy/feature_builders/auto_feature_evolver.py)**: Tự động lai ghép và tiến hóa các tổ hợp đặc trưng phi tuyến (Ratio, Product, Diff, Log-Ratio) với cơ chế bảo vệ Lookahead và The Vault.
- **[`src/strategy/feature_builders/symbolic_feature_miner.py`](../../src/strategy/feature_builders/symbolic_feature_miner.py)**: Khai phá công thức toán học và lưu trữ ứng viên vào `cache/autofe_candidates_{stream_key}.json`.
- **Non-blocking Background Trigger**: Kích hoạt tiến hóa ngầm qua `subprocess.Popen` không gây nghẽn luồng huấn luyện chính.

### 2.4. Phase 8 — Marginal IC Closed-Form Rayleigh Quotient Reward
- **Nghiệm Đóng Rayleigh Quotient**:
  $$\max_w \frac{w^T r}{\sqrt{w^T \Sigma w + \lambda}} \implies w^* = (\Sigma + \lambda I)^{-1} r$$
- **Cơ chế Outer Re-Ranking**: Sau khi lọc qua Quality Gate cơ sở, các ứng viên được xếp hạng lại theo điểm số hỗn hợp:
  $$\text{Blended Score} = (1 - \alpha) \cdot \text{Baseline Fitness} + \alpha \cdot \text{Marginal IC Reward}$$
- **Top-K Cap**: Áp trần tối đa `top_k_after_rerank: 5` để bảo toàn tính chọn lọc cao cấp.

### 2.5. Phase 9 — DoubleEnsemble Sample Reweighter & RegimeRouter
- **[`src/mlops/double_ensemble_reweighter.py`](../../src/mlops/double_ensemble_reweighter.py)**: Triển khai thuật toán $H$-value sample weights từ Qlib. Tự động tính toán quỹ đạo lỗi của mẫu qua $T$ sub-models để tăng trọng số cho các mẫu khó và giảm trọng số mẫu nhiễu.
- **[`src/strategy/regime_router.py`](../../src/strategy/regime_router.py)**: Phân cụm $K=3$ trạng thái thị trường dựa trên 4 đặc trưng vĩ mô:
  - `TrendingUp`: Chế độ xu hướng tăng rõ nét.
  - `HighVolatility`: Chế độ biến động cao / rủi ro sụt giảm.
  - `Sideways`: Chế độ thị trường đi ngang, tích lũy.
  Router dự báo phân phối xác suất mềm (Softmax với Temperature Scaling) để cân bằng trọng số giữa 3 chuyên gia XGBoost độc lập.

### 2.6. Phase 10 — Caruana Greedy Stacking & Bagged Selection
- **[`src/mlops/caruana_ensemble_selector.py`](../../src/mlops/caruana_ensemble_selector.py)**:
  - Tìm vector trọng số $w \ge 0, \sum w = 1$ thông qua thuật toán Caruana Greedy Selection (ICML 2004) giảm thiểu Brier Loss qua 25 vòng lặp tham lam.
  - **H4 FIX — Bagged Ensemble Selection**: `select_bagged(n_bags=5, frac=0.8)` chạy trên nhiều mẫu con Bootstrap ngẫu nhiên để chống overfitting khi số lượng model trong pool $\approx 15$.
  - Tích hợp trực tiếp vào `TrainerM8Consensus.compute_optimal_ensemble_weights()` và `AllocatorTrainer.compute_caruana_portfolio_weights()`.

---

## 3. Data & Artifact Contract Specification

| Phân Hệ | File Artifact / Model | Vị Trí Lưu Trữ | Định Dạng & Tiêu Chuẩn |
|:---|:---|:---|:---|
| **MAP-Elites Archive** | `map_elites_archive.json` | `cache/` | JSON cấu trúc 125 Niches, `feature_mask_hash` (8 hex chars) |
| **AutoFE Candidates** | `autofe_candidates_{stream}.json` | `cache/` | Danh sách công thức tương tác phi tuyến |
| **DoubleEnsemble** | `MB_m1_match2_double_ensemble.pkl` | `models_champion/` | Tuple 6 sub-models `(booster, feature_indices)` |
| **Regime Router** | `MB_m1_match2_regime_router.pkl` | `models_champion/` | K-Means Clusterer + 3 Expert Models + Router Classifier |
| **Caruana Weights** | `caruana_weights` trong metadata | `models_champion/*.meta.json` | Mapping `stream_key -> weight` ($\sum w = 1.0$) |

---

## 4. Verification & Testing Matrix

```
43 Passed Unit Tests | 100% Pass Rate | 0 Regression
========================================================================
- tests/test_vault_guard.py              (6/6 PASSED) — The Vault zero leakage
- tests/test_state_utils.py              (5/5 PASSED) — Atomic write & file locks
- tests/test_artifact_naming.py          (4/4 PASSED) — Hash determinism & paths
- tests/test_precompute_champion_preds.py(2/2 PASSED) — Active pool cache
- tests/test_map_elites_archive.py       (4/4 PASSED) — 125 niches & age discount
- tests/test_map_elites_gc.py            (1/1 PASSED) — Orphaned champion GC
- tests/test_auto_feature_evolver.py     (3/3 PASSED) — Genetic interaction miner
- tests/test_symbolic_feature_miner.py   (2/2 PASSED) — Formula isolation
- tests/test_marginal_ic_reward.py       (3/3 PASSED) — Rayleigh quotient math
- tests/test_double_ensemble_and_regime.py (5/5 PASSED) — Loss trajectory & labels
- tests/test_caruana_greedy_selector.py  (6/6 PASSED) — Bagging & weight normalization
- tests/test_contracts.py                (2/2 PASSED) — Data contracts & schemas
```
