---
title: "Wave 5 Code-Ready Runbook — Clean Chronological WFO Retrain, Alpha Certification & /qa-pro Gate"
document_type: "Verification & Retrain Runbook (Wave 5 of 5)"
sprint_id: "ml-e2e-recovery-v1"
wave: 5
bugs_covered: ["GAP-ALPHA"]
contract_acs: ["REC-31"]
depends_on: "docs/stories/ml-recovery-wave4-inference-allocator.md"
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
contract_ref: "docs/planning/requirement-contract-ml-e2e-recovery.json"
---

# Wave 5 — Clean WFO Retrain, Alpha Certification & `/qa-pro` Gate (Huấn Luyện Sạch & Chứng Nhận Alpha Thật)

## 1. Business Objective (Mục Tiêu Nghiệp Vụ — VI)
Sau khi hoàn tất Wave 1 → Wave 4 (đã sửa toàn bộ 31 lỗi từ Audit, Train/WFO, Cloud/Promote đến Live Inference & Allocation), Wave 5 trả lời câu hỏi cốt lõi nhất về mặt định lượng:

> **Sau khi xóa sạch rò rỉ dữ liệu (zero leakage), lỗi đảo xếp hạng (BUG-3), và lỗi kiểm toán ảo (BUG-A1..A5), tập dữ liệu hiện tại có chứa tín hiệu Alpha dương thực sự hay không?**

- **Nếu CÓ Alpha thật:** PromotionService tự động đưa các Champion đạt đủ chuẩn định lượng vào vận hành Live (đầy đủ v2 bundle + `_audit.json` PASS + `_activation.json` active).
- **Nếu KHÔNG CÓ Alpha thật (0 ứng viên vượt cổng):** Hệ thống **BẮT BUỘC giữ trạng thái Fail-Closed `NO_TRADE` / `SHADOW`** (không phát lệnh mất tiền thật), báo cáo rõ bằng chứng thống kê (`AP`, `LogLoss`, `OOS PnL`, `DSR`) để chuyển hướng nghiên cứu Feature/Signal mới (ngoài phạm vi bug-fix).

---

## 2. Step-by-Step Verification & Clean Retrain Protocol (EN)

### Step W5-01: Pre-Retrain Data & Environment Integrity Check
```powershell
# 1. Refresh all data sources & settle VLTK / Regime caches
.venv\Scripts\python.exe -m src.scripts.settle_vltk_signals --days 30
.venv\Scripts\python.exe -m src.scripts.generate_daily_vltk --days 7 --region MB
.venv\Scripts\python.exe -m src.scripts.export_to_parquet
.venv\Scripts\python.exe -m src.scripts.build_regime_stats_cache

# 2. Verify full regression suite across Waves 1-4
.venv\Scripts\python.exe -m pytest tests/test_ml_recovery_wave1_audit.py tests/test_ml_recovery_wave2_train_wfo.py tests/test_ml_recovery_wave3_cloud_promote.py tests/test_ml_recovery_wave4_inference_allocator.py -v

# 3. Verify Taxonomy Guard = 0 violations
.venv\Scripts\python.exe tools/taxonomy_guard.py
```

### Step W5-02: Strict 3-Stage Hierarchical Retrain Sequence (ABI Council Addition — Zero Variance Collapse)
Because Layer-2 `ComboMetaTrainer` (`m1/m2/m3_combo2`) trains on `cache/combo_scores/scores_history.parquet` exported by Layer-1 models, and Layer-3 `A_Allocator v2` trains on calibrated Layer-1 & Layer-2 signals, retraining MUST execute in **3 sequential causal stages** (NEVER train Layer-2 before Layer-1 and `scores_history.parquet` are rebuilt!):

- **Stage 5A — Layer-1 Base Streams First (`m1_match2`, `m2_match2`, `m3_match2`, `m4_top2`):**
  Run isolated chronological forward WFO with `CPCV_VAULT_DAYS=120`, `EMBARGO_DAYS=30`, `fold_strategy="forward"` (local sanity benchmark first, then Cloud GPU Hub sharded dispatch for Layer-1 streams). Audit and promote eligible Layer-1 champions.
- **Stage 5B — Rebuild `scores_history.parquet` (Fixed `ComboScoreExporter`) & Train Layer-2 (`m1/m2/m3_combo2`):**
  ```powershell
  # Regenerate L1 historical scores with bound _pca_encoder.pkl & fixed HierarchicalWrapper (730+ days)
  .venv\Scripts\python.exe -m src.scripts.backfill_combo_scores --days 730
  # Mandatory Variance Gate: verify std(score_m*_match2) >= 0.005 (no 0.0025 variance collapse!)
  .venv\Scripts\python.exe -c "import pandas as pd; df=pd.read_parquet('cache/combo_scores/scores_history.parquet'); print(df[[c for c in df.columns if c.startswith('score_')]].std())"
  ```
  Only after `scores_history.parquet` passes the variance check, train & audit Layer-2 `ComboMetaTrainer` (`m1_combo2`, `m2_combo2`, `m3_combo2`).
- **Stage 5C — Layer-3 Swarm Commander (`A_Allocator v2`):**
   Executed in Step W5-04 once `>= 2` certified streams pass G1–G5.

```powershell
# Local isolated sanity benchmark (m1_match2, 120d holdout vault, forward WFO)
$env:CPCV_VAULT_DAYS="120"
$env:EMBARGO_DAYS="30"
.venv\Scripts\python.exe -m src.scripts.train_m1_isolated --folds 6 --trials 30

# Verify Cloud staging payload size BEFORE submitting to Cloud GPU Hub (< 500MB hard cap!)
Get-ChildItem -Path export_to_kaggle_staging -Recurse -File -ErrorAction SilentlyContinue |
  Measure-Object -Property Length -Sum |
  ForEach-Object { "Staging size: $([math]::Round($_.Sum/1MB, 1)) MB" }
```

### Step W5-03: Strict Alpha Certification Gate (Cổng Chứng Nhận Alpha Bắt Buộc)
Every candidate staged from local or Cloud WFO MUST pass **ALL 6 quantitative thresholds** on the unseen 120-day Vault + 90-day `RealityGapEvaluator`:

| Gate # | Metric | Mandatory Pass Threshold | Failure Action |
| :---: | :--- | :--- | :--- |
| **G1** | Out-of-Sample Average Precision (`holdout_ap`) | `holdout_ap > base_rate + 0.005` | Reject (`NO_ALPHA`) |
| **G2** | Calibrated LogLoss (`holdout_log_loss`) | `holdout_log_loss < constant_base_rate_logloss` | Reject (`MISCALIBRATED`) |
| **G3** | Strict 90-Day Reality Gap Net PnL (`ONCE_PER_DAY`) | `sandbox_pnl_vnd > 0` AND `n_trades >= 25` | Reject (`NEGATIVE_OOS`) |
| **G4** | Deflated Sharpe Ratio (`dsr`) | `dsr >= 0.95` (corrected for `n_trials`) | Reject (`OVERFIT`) |
| **G5** | v2 Bundle & Live Inference Verification | `validate_live_preprocessing() == True` + `_activation.json` bound to `bundle_hash` | Block Live (`LIVE_DENIED`) |
| **G6** | A_Allocator Calibration & EV Gate | Every emitted order has calibrated `EV > 0` and stream-matched probability | Force `NO_TRADE` |

### Step W5-04: Train `A_Allocator v2` (Only if `>= 2` Certified Champions Exist)
```powershell
.venv\Scripts\python.exe -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --loops 50
```
Verify `models_champion/MB_a_allocator_v2_threshold.json` exists and passes audit; if `< 2` certified streams pass G1–G5, keep `A_Allocator` in **Fail-Closed `NO_TRADE`**.

### Step W5-05: `/qa-pro` 10-Layer Contract Verification
Validate every AC (`REC-01` .. `REC-31`) in [requirement-contract-ml-e2e-recovery.json](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-ml-e2e-recovery.json) via `/qa-pro`:
- Layer 1: Contract schema & evidence check (100% ACs have `backend_evidence`, `api_evidence`, `frontend_evidence`).
- Layer 2–7: Unit tests, integration tests, static checks, Taxonomy Guard, Cloud Payload Guard (`<500MB`).
- Layer 8–10: Live dry-run inference receipt check + DB persistence SSoT verification + audit report archival in `docs/reports/`.

---

## 3. Fail-Closed Outcome Policy (Chính Sách An Toàn Vốn)
> [!IMPORTANT]
> **Thành công kỹ thuật KHÔNG đồng nghĩa ép model sinh lãi giả.**
> - **Outcome A (Alpha Verified):** `>= 1` Champion vượt qua toàn bộ G1–G6 → kích hoạt giao dịch Live với ngân sách kiểm soát rủi ro.
> - **Outcome B (Zero True Alpha Found):** 0 Champion vượt G1–G6 trên dữ liệu sạch 120 ngày → hệ thống duy trì `NO_TRADE` (0 ₫ rủi ro), chứng minh pipeline đã trung thực 100% và sẵn sàng cho vòng R&D Feature Engineering mới.

---

## 4. Definition of Done (Wave 5 Exit Criteria)
- [ ] All Wave 1–4 regression tests pass 100%.
- [ ] Clean forward-WFO retrain completed and evaluated with Wave 1's honest `RealityGapEvaluator`.
- [ ] Explicit certification report generated at `docs/reports/ml-e2e-recovery-certification.md` documenting Outcome A or Outcome B with exact `AP`, `LogLoss`, `OOS PnL`, `DSR`.
- [ ] `/qa-pro` passes against `docs/planning/requirement-contract-ml-e2e-recovery.json`.
- [ ] `.brain` updated to `v2.17.0` (`ml-e2e-recovery-completed`).
