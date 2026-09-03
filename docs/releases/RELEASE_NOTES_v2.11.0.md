# Release Notes — DestinyQuant v2.11.0 (ML Evolution Engine Stage 2 & 3)

---
**Release Information**
- **Tag / Version**: `v2.11.0`
- **Release Date**: `2026-08-30`
- **Type**: Minor Feature Upgrade (Evolutionary ML Engine & Multi-Stream Stacking)
- **Quality Gate Score**: 100% GREEN (10/10 Layer QA Pro v4.0, 43/43 Unit Tests)
- **Pre-Release Backup**: `releases/backups/v2.11.0-pre-release.zip`
- **Deploy Artifact**: `releases/builds/v2.11.0-deploy.zip`
---

## 🌟 Highlights & Major Capabilities

### 1. Zero Data Leakage Foundation (Sprint 2.0)
- **The Vault Runtime Assertion**: Chặn cứng runtime qua `src/mlops/vault_guard.py` với cutoff `2026-04-18`.
- **Atomic Operations**: `atomic_write()` và `file_lock()` chống race-condition đa tiến trình.
- **Traceability**: Hash mặt nạ đặc trưng 8 ký tự hex (`compute_feature_mask_hash`).
- **Active Pool Prediction Cache**: Tối ưu tốc độ huấn luyện qua `_precompute_existing_champion_predictions`.

### 2. Behavioral Diversity & Quality Diversity (Phase 6)
- **MAP-Elites 3D Grid Archive**: 125 Niches hành vi tự động phân loại Champion theo Tần suất Allocate, Drawdown và Tương quan thời gian.
- **Age-Aware Regime Discount**: Đào thải model lỗi thời mà không triệt tiêu các Elite mới nổi (< 14 ngày).
- **Automated Garbage Collector**: Tự động dọn dẹp các Champion mồ côi (`src/mlops/map_elites_gc.py`).

### 3. Genetic AutoFE & Symbolic Mining (Phase 7)
- Khám phá các tổ hợp đặc trưng phi tuyến và công thức toán học ngầm (`auto_feature_evolver.py`, `symbolic_feature_miner.py`) qua tiến trình chạy nền không nghẽn luồng.

### 4. Marginal IC Rayleigh Quotient Optimization (Phase 8)
- Nghiệm đóng $w^* = (\Sigma + \lambda I)^{-1} r$ tối ưu hóa đóng góp biên của signal.
- Outer re-ranking tuyển chọn các model trực giao và bù trừ rủi ro cho portfolio.

### 5. DoubleEnsemble & Macro Regime Router (Phase 9)
- $H$-value sample reweighting chống suy thoái mẫu theo thời gian.
- Phân cụm 3 trạng thái thị trường (`TrendingUp`, `HighVolatility`, `Sideways`) với router pha trộn xác suất mềm.

### 6. Caruana Greedy Stacking & Bagged Selection (Phase 10)
- Thuật toán Caruana Greedy Selection tối ưu hóa Brier Loss.
- Kỹ thuật Bagged Ensemble Selection (`select_bagged`) chống overfitting khi pool có $\sim 15$ models.
- Tích hợp sâu vào `TrainerM8Consensus` và `AllocatorTrainer`.

---

## 🧪 Quality Gate & Verification Summary

```
========================================================================
- Quality Gate: QA Pro v4.0 (10/10 Layers Passed)
- Backend Tests: 43/43 Passed (100% Pass Rate)
- Frontend Build: Vite v8.0.14 exit code 0 (5.27s)
- Security Scan: 0 secret leaked, Cloud Train payload < 50MB
- Latency Benchmark: 9.00 ms (SLA < 50ms)
========================================================================
```

---

## 🚀 Deployment & Activation Instructions

```powershell
# 1. Kích hoạt môi trường và kiểm tra trạng thái
python -m pytest tests/test_caruana_greedy_selector.py tests/test_double_ensemble_and_regime.py tests/test_marginal_ic_reward.py

# 2. Khởi chạy 1 vòng lặp huấn luyện tiến hóa
python src/strategy/trainers/base_stream_trainer.py --module m1 --loops 1

# 3. Khởi chạy Dashboard Control Center
python src/dinhso_engine.py
```
