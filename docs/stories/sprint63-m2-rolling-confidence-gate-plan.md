---
title: Sprint 63 Plan — M2 Revival, Causal Rolling Confidence Gate & Next-Gen M2 Training Fix
description: Kế hoạch chi tiết (/plan — Contract-Driven PRD) chuyên biệt cho luồng M2 (m2_match2): gỡ khóa Legacy Schema Drift + Multi-Nháy Audit, thay thế ngưỡng tự tin tĩnh bằng Causal Rolling 2-Gate & Phân bậc Thông minh trên Top-1, sửa lỗi CIO Advisor, và vá lõi feature/search space Cloud Train M2.
sprint: 63
version: v2.10.2-m2-plan-cr1-gaps
date: 2026-11-30
status: COUNCIL_REVIEW_R1_APPROVED
council_review_round: 1
tags: [sprint-63, m2-match2, rolling-2gate, top-1, compatibility-shim, multi-hit-audit, cloud-train-m2, planning]
references:
  - ../analysis/features/sprint63-confidence-threshold-rolling-gate-research.md
  - ../analysis/features/m2-end-to-end-bugs-forensic-report.md
  - ../planning/prd.md
  - ../planning/requirement-contract-sprint63-m2-rolling-gate.json
  - ../plans/sprint63-m2-rolling-gate-tasks.md
---

# Sprint 63 Plan (`/plan`): `M2 (m2_match2)` Revival, `Causal Rolling Confidence Gate` & Next-Gen Training Fix

> **Cơ sở thực chứng (Evidence Basis):** Kế hoạch này cụ thể hóa toàn bộ phát hiện đã kiểm chứng không rò rỉ trên **760 ngày OOS (`2.25 năm`: `Y1 + Y2 + 82d Blind Forward`)** trong [sprint63-confidence-threshold-rolling-gate-research.md](../analysis/features/sprint63-confidence-threshold-rolling-gate-research.md).
> **Nguyên tắc phạm vi (Strict M2 Scope Guardrail):** Sprint 63 tập trung **100% vào `M2 (m2_match2)`** làm luồng tiên phong (pilot) để đưa `M2` trở lại thực chiến an toàn và chuẩn hóa lõi `CausalRollingConfidenceGate` cho các sprint mở rộng tiếp theo (`M1`, `M3`).

---

## 1. Feature Overview (English — For AI Agent)

- **Feature Name:** `M2 (m2_match2) Causal Rolling Confidence Gate, Multi-Hit Audit Parity & Next-Gen Training Unblock`
- **Goal:** Unblock `m2_match2` from its `0-trade` quarantined state caused by binary-hit audit distortion and `38.9%` legacy `*-Time` feature schema drift; replace the broken static `p_abs` / `daily_z` / per-number LIVE `0..5` gating with a zero-leakage **Causal Rolling Confidence Gate (`W=60`, `p1` + `raw_gap12`, locked `Top-1 / thr_pct=99`)** supporting configurable `sniper_2gate (0/0/1)` or `smart_tier_rg (0/1B:1/T2:2)` sizing; repair `CIOConfidenceAdvisor`; and fix `v2.7_m2_pure` missing Astro/Personal features + Optuna search space so future M2 Cloud Train runs can produce superior next-generation Champions.
- **Target Users:** Quantitative Strategy Operator (running daily LIVE predictions & capital allocation), MLOps Engineer (running 90d Sandbox Audit & Kaggle Cloud WFO Train).

### Scope Guardrails (GO vs NO-GO)
- **✅ IN-SCOPE (GO):**
  1. Phase 0 pre-implementation verification (`R-63-01` Paired Circular Block-Bootstrap + Holm/BH-FDR on `760d`, `R-63-02` 60-day same-model rolling buffer parity).
  2. Shared legacy Compatibility Shim mapping `90` `m2_<user_hash>_{BZ,MH,QM}-Time_*` columns from `m2_global_*` (+ `sinh/khac=0`, `pca_dim_0..4=0`) across Inference & Sandbox Audit.
  3. True multi-hit (`nhay`) settlement parity in `RealityGapEvaluator` for `match2` streams (retaining `binary_hits` telemetry alongside `total_nhay`).
  4. New shared module `src/strategy/rolling_confidence_gate.py` (`CausalRollingConfidenceGate`, strict `shift(1)`, `W=60`, min warmup `20d` fail-closed, mid-rank percentile) wired identically in `model_inference.py`, `db_persistence.py`, and `reality_gap_evaluator.py`.
  5. Decoupling **Day Gate + Stake Multiplier (`0 / 1 / 2`)** from **Number Selection (`thr_pct=99`, strict `Top-1`)** for `m2_match2`, eliminating the LIVE `0..5` dilution bug.
  6. Controlled un-quarantine of `MB_m2_match2_win_15_0129_m2_match2` with 30-day live pilot guardrails (`1x` base unit + drawdown/streak circuit breaker alert).
  7. `CIOConfidenceAdvisor` fix (multi-hit PnL/Sharpe scan instead of `P5` early-break binary-hit + respect `rolling_2gate` bypass guard).
  8. Next-gen M2 Cloud Train fixes: restore 10 `ASTRO_CORE` cols in `v2.7_m2_pure`, add `v2.7_m2_signal_full` (gated by `R-63-03`), lock M2 `thr_pct=99` + `rolling_raw_gap12` + prioritize `catboost_poisson` + `M2ElementRouter(soft_boost)`, preserve `< 500MB` Cloud Payload Guard.
- **❌ OUT-OF-SCOPE (NO-GO in Sprint 63):**
  1. Modifying active Champions or selection policies of `m1_match2` (`572`/`588`) or `m3_match2` (`207`/`215`) before `M2` stabilizes and `R-63-04` completes.
  2. Re-enabling any `top2` (`m4_top2`, `m1_top2`, `m2_top2`, `m3_top2`) or `combo2` streams for LIVE trading.
  3. Re-enabling `daily_z` (`min_daily_z_margin`) as a confidence filter for `m2_match2` (proven mathematically inverted: `corr(p_std, nh1) = +0.201`).
  4. Auto-refitting weights of `win_15_0129` (Sprint 62 POC-v2 proved `NO-GO` for automatic weight refresh; keep frozen `win_15_0129` weights intact).
  5. Frontend UI hiển thị trạng thái rolling gate / tier trên `MlAuditHub.jsx` (deferred Sprint 64 sau pilot ổn định). `[CR1-F1]`
  6. Telegram bot notification format hiển thị tier (`T0/T1A/T1B/T2`) và `stake_multiplier` (deferred Sprint 64). `[CR1-F2]`

---

## 2. Mô Tả Tính Năng (Vietnamese — For Developers & Operators)

- **Tên tính năng:** Khôi phục toàn diện `M2 (m2_match2)` với Cổng Tự Tin Trượt Nhân Quả (`Causal Rolling 2-Gate`), Kiểm toán Đa nháy & Vá lõi Huấn luyện Cloud M2.
- **Mục tiêu nghiệp vụ:**
  1. Đưa `M2 (win_15_0129)` thoát trạng thái `0 lệnh` với đầy đủ bằng chứng kiểm toán 90 ngày đa nháy hợp lệ và parity 100% giữa Sandbox và LIVE.
  2. Triệt tiêu dứt điểm 5 lỗi ngưỡng tự tin cũ (`p_abs` cắt đáy `P10`, LIVE `0..5` nhồi 4 con rác vào ngày tự tin cao, `daily_z` ngược dấu, trôi phân phối theo tháng, và `CIO` dừng sớm ở `P5`).
  3. Nâng kỳ vọng hiệu suất thực chiến riêng của `M2` từ `Static p_abs` (`+5.4% ROI`, `ROE +77%`, chuỗi thua `22` ngày trên 2.25 năm) lên chuẩn **`Sniper 2-Gate` (`+24.4% OFF / +31.1% ON`, `ROE +369% / +533%`, chuỗi thua tối đa `9` ngày)** hoặc **`Phân bậc Thông minh 0/1B/2` (`+22.0% OFF / +28.6% ON`, `ROE +446% / +607%`)**.
  4. Mở thông đường Cloud Train cho `M2` thoát tình trạng `COMPLETED_NO_CHAMP` kéo dài để sinh Champion `M2` thế hệ mới.

---

## 3. Technical Requirements (English — For AI)

### 3.1. Functional Requirements
- **REQ-F-6301 (Legacy Compat Shim):** System SHALL provide a single deterministic helper `apply_m2_legacy_time_compat_shim(df, required_features)` that reconstructs missing `m2_<user_hash>_{BZ,MH,QM}-Time_{lag1,lag2,lag3,hit_rate_3d}` columns from `m2_global_{BZ,MH,QM}-Time_*` and zero-fills `{sinh_count, khac_count}` and `pca_dim_0..4` ONLY when required by a legacy model and `m2_global_*` columns exist, logging exact shim count.
- **REQ-F-6302 (Multi-Hit Sandbox Audit):** `RealityGapEvaluator` SHALL settle `match2` tickets using true multi-hit count `nhay = draw_counts.get(num, 0)` (`payout = unit_payout * nhay`) while keeping `binary_hits` and `total_nhay` explicitly reported in audit JSON output.
- **REQ-F-6303 (Causal Rolling Confidence Gate):** System SHALL implement `CausalRollingConfidenceGate` in `src/strategy/rolling_confidence_gate.py` computing strictly causal (`shift(1)`, past `W=60` days only) mid-rank percentiles `r_p1` and `r_raw_gap12` for daily `(p1, raw_gap12 = p1 - p2)`. If history length `< min_warmup_days` (`20`), gate SHALL fail-closed (`allowed=False, reason="INSUFFICIENT_ROLLING_WARMUP"`).
- **REQ-F-6304 (Same-Model Rolling Buffer):** Rolling history `(date, p1, raw_gap12)` SHALL be persisted per `champion_id` in `cache/rolling_gate_history/<champion_id>.jsonl` and auto-backfilled over the last `W` draw dates using the **exact same active model artifact** on cold start (never mixing `proba` from legacy WFO folds or another champion).
- **REQ-F-6305 (Configurable M2 Gate Modes):** `CausalRollingConfidenceGate` SHALL support two M2-validated modes via `*_threshold.json#rolling_gate`:
  - `sniper_2gate` *(Default Pilot Mode)*: `allowed = (r_p1 >= 40) and (r_raw_gap12 >= 50)`, `stake_multiplier = 1.0`.
  - `smart_tier_rg` *(High-ROE Tiered Mode)*: `r_raw_gap12 < 50` → `allowed=False, mult=0.0`; `r_raw_gap12 >= 50 and r_p1 < 40` → `allowed=True, mult=1.0 (Tier 1B)`; `r_raw_gap12 >= 50 and r_p1 >= 40` → `allowed=True, mult=2.0 (Tier 2)`.
- **REQ-F-6306 (Decoupled Day Gate vs Top-1 Lock):** When `gate_mode == "rolling_2gate"`, `model_inference.py` SHALL evaluate `CausalRollingConfidenceGate` as the sole day gate (bypassing static `p_abs` and `daily_z`), emit `gate_status_record` with `{r_p1, r_raw_gap12, tier, stake_multiplier, gate_submode}`, and `db_persistence.py` SHALL select strictly `Top-K` by `thr_pct` (`99` → `1` number) without re-filtering per-number against `p_abs`, persisting `stake_multiplier` metadata cleanly.
- **REQ-F-6307 (LIVE ↔ Sandbox 100% Parity):** `RealityGapEvaluator` SHALL invoke the exact same `CausalRollingConfidenceGate` and `_select_daily_mask_by_thr_pct(..., thr_pct=99)` so 90-day Sandbox Audit reproduces LIVE picks and `PASS/ACTIVE` decisions with `0` day mismatches.
- **REQ-F-6308 (CIO Advisor Hardening):** `CIOConfidenceAdvisor.compute_p_abs()` SHALL replace the `P5` early-`break` binary-hit loop with a multi-hit PnL/EV-optimized scan (`min_sample_size` guarded), and `resolve_p_abs()` SHALL never override a champion configured with `gate_mode == "rolling_2gate"`.
- **REQ-F-6309 (M2 Next-Gen Schema & Search Space):** `resolve_schema_profile_columns()` in `src/strategy/trainers/base_stream_trainer.py` SHALL restore the 10 `ASTRO_CORE` columns (`bazi_day_stem/branch`, `bazi_hour_stem/branch`, `bazi_day_element`, `tiet_khi_sin/cos`, `qimen_ju/duty_star/duty_door`) into `v2.7_m2_pure`, add optional `v2.7_m2_signal_full` (`m2_global + m2_personal + ASTRO_CORE + REGIME_STAT`), bump `CemeteryAwareSampler.CURRENT_RULE_VERSION`, and configure M2 Optuna search space in `config/evolution_engine.yaml` to lock `thr_pct=99`, enable `rolling_raw_gap12`, disable `daily_z`, and prioritize `catboost_poisson` + `M2ElementRouter(soft_boost)`.
- **REQ-F-6310 (Controlled Un-Quarantine & Circuit Breaker):** Upon `90d` multi-hit audit PASS (`ROI > 0`, `missing_features == 0`), Operator can promote `MB_m2_match2_win_15_0129_m2_match2` out of quarantine into `models_champion/` and `config/trade_champions.json` with `rolling_gate.submode = "sniper_2gate"` (`1 HĐ` pilot for 30 days) and a streak/DD warning threshold (`max_lose_streak >= 6` or `dd >= 1.5x MaxDD`).

### 3.2. Non-Functional Requirements
- **REQ-NF-6301 (Zero Lookahead):** Rolling percentile at date `t` SHALL strictly read `dates < t` (`shift(1)`). Unit tests MUST prove perturbing future dates `> t` causes `0.0` change in `r_p1(t)` and `r_raw_gap12(t)`.
- **REQ-NF-6302 (Performance):** Daily rolling gate lookup `< 5ms`; one-time 60-day cold-start backfill `< 10s` using warm Feature Matrix cache.
- **REQ-NF-6303 (Cloud Payload Safety):** Staging ZIP for Kaggle Cloud Train MUST remain `< 500MB` with `0` forbidden extensions (`.jsonl`, `.db`, `> 50MB`) per `AGENTS.md`.
- **REQ-NF-6304 (Non-Regression):** Existing `m1_match2` and `m3_match2` Champions (`gate_mode != "rolling_2gate"`) MUST produce byte-identical signals unless explicitly opted in later.
- **REQ-NF-6305 (One-Switch Rollback):** Setting `gate_mode` back to `"daily_z"` or removing `"m2_match2"` from `config/trade_champions.json#selected_models` MUST revert `M2` safely within `< 1` minute without DB migrations.

---

## 4. Yêu Cầu Nghiệp Vụ & Luồng Dữ Liệu (Vietnamese — For Developers)

### 4.1. Cấu trúc cấu hình chuẩn trong `MB_m2_match2_win_15_0129_m2_match2_threshold.json`
```json
{
  "threshold_pct": 99.0,
  "thr_pct": 99.0,
  "gate_mode": "rolling_2gate",
  "rolling_gate": {
    "submode": "sniper_2gate",
    "window_days": 60,
    "min_warmup_days": 20,
    "p1_min_pct": 40.0,
    "raw_gap12_min_pct": 50.0,
    "tier_multipliers": {
      "T0": 0.0,
      "T1A": 0.0,
      "T1B": 0.0,
      "T2": 1.0
    }
  }
}
```
*(Khi chuyển sang chế độ **Phân bậc Thông minh `smart_tier_rg`**, chỉ đổi `submode: "smart_tier_rg"` và `tier_multipliers: {"T0": 0.0, "T1A": 0.0, "T1B": 1.0, "T2": 2.0}` — không cần sửa code!)*

### 4.2. Quy tắc nghiệp vụ cốt lõi (Business Rules)
- **BR-63-01 (Cổng ngày tách biệt chọn số):** Cổng `CausalRollingConfidenceGate` chỉ trả lời **"Hôm nay có đánh không và đánh mấy lần đơn vị (`0 / 1 / 2`)?"**; việc chọn số luôn lấy đúng **Top-1 (`thr_pct = 99`)** để tuyệt đối không tái diễn lỗi nhồi thêm 4 con `#2..#5`.
- **BR-63-02 (Tuyệt đối không trộn thang xác suất):** Lịch sử 60 ngày của bộ đệm rolling phải gắn chặt theo `champion_id`. Khi thay Champion `M2` mới, hệ thống tự tạo bộ đệm riêng cho `champion_id` mới và backfill 60 ngày bằng đúng model mới.
- **BR-63-03 (Chế độ Pilot 30 ngày):** 30 ngày thực chiến đầu tiên sau khi mở lại `M2` chạy ở `sniper_2gate` (`1 HĐ` chuẩn, ưu tiên bảng giá **ONLINE `135k/495k`**); sau 30 ngày đạt kiểm định thực chiến mới bật `smart_tier_rg (0 / 1 / 2 HĐ)`.

---

## 5. Epic & User Story Breakdown (Nhóm Tính Năng & Stories)

```text
Sprint 63 — M2 Revival & Causal Rolling Confidence Gate
├── Phase 0 (Gate): T-63-00 — Research Sign-off (R-63-01 Bootstrap/FDR + R-63-02 Buffer Parity)
├── Epic E-63A (P0): M2 Legacy Unblock & Multi-Hit Audit Parity
│   ├── US-631: Shared M2 Legacy *-Time Compatibility Shim (90 cols + pca_dim)
│   └── US-632: True Multi-Hit Settlement in RealityGapEvaluator for Match2
├── Epic E-63B (P0): Causal Rolling Confidence Gate & Top-1 Lock for M2
│   ├── US-633: Core Module CausalRollingConfidenceGate (W=60, shift(1), Auto-Backfill)
│   ├── US-634: Wire Rolling Gate across model_inference, db_persistence & reality_gap_evaluator
│   ├── ★ CP-1 Integration Checkpoint (sau T-63-04, trước T-63-05) [CR1-06]
│   └── US-635: Controlled Un-Quarantine & 30d Pilot Activation for M2 win_15_0129
├── Epic E-63C (P1): Next-Gen M2 Cloud Train Schema & Search Space Fix
│   ├── US-636: Restore 10 ASTRO_CORE Cols in v2.7_m2_pure & Add v2.7_m2_signal_full
│   └── US-637: M2 Optuna Search Space Lock (thr=99, rolling_raw_gap12, catboost_poisson + soft_boost)
└── Epic E-63D (P1): CIO Advisor Repair & End-to-End QA Gate
    ├── US-638: Fix CIOConfidenceAdvisor (Multi-Hit EV Scan + Rolling Gate Bypass Guard)
    └── US-639: Comprehensive Unit/Parity/Zero-Leakage Test Suite & CP-2 QA Gate
```

### Epic `E-63A`: M2 Legacy Unblock & Multi-Hit Audit Parity (`Priority: P0`)

#### **US-631** — Shared M2 Legacy `*-Time` Compatibility Shim
- **Story:** As an MLOps Engineer, I want a single shared compatibility shim reconstructing legacy `90` `m2_<user_hash>_{BZ,MH,QM}-Time_*` columns and `pca_dim_0..4` when `win_15_0129` is loaded, so that `M2` runs with `0/244` missing features and identical predictions in both LIVE Inference and Sandbox Audit.
- **Priority:** `P0` | **Estimation:** `S` (0.5 day) | **Dependencies:** None
- **Acceptance Criteria:**
  - [ ] **AC-S63-01:** `apply_m2_legacy_time_compat_shim()` is defined in a shared module and called by both `src/pipeline/model_inference.py` and `src/strategy/reality_gap_evaluator.py` before `[SCHEMA-GUARD]` missing-column ratio check.
  - [ ] **AC-S63-02:** Loading `MB_m2_match2_win_15_0129_m2_match2.json` on the current `261`-col Feature Matrix results in `still_missing == 0/244` (`0.0%`), passing `[SCHEMA-GUARD]` cleanly without disabling the `25%` drift threshold.
  - [ ] **AC-S63-03:** Shim is strictly no-op for models that do not request `m2_<hash>_*-Time_*` columns (`m1_match2`, `m3_match2`, and all new M2 models); predictions match LIVE vs Sandbox with `max_abs_diff < 1e-6`.
- **Edge Cases:**
  - `EC-1`: If `m2_global_{BZ,MH,QM}-Time_*` source columns are absent in `df`, shim MUST NOT fabricate zeros for `lag1..3/hit_rate_3d` — it lets `[SCHEMA-GUARD]` fail closed safely.
  - `EC-2`: If `table_user_vltk_signals` ever adds dict-format `{sinh, khac}` to `*-Time` engines in the future, log a warning rather than silently zero-filling.

#### **US-632** — True Multi-Hit Settlement in `RealityGapEvaluator`
- **Story:** As a Quant Operator, I want `RealityGapEvaluator` to settle `match2` tickets using true multi-nháy draw counts (`nhay * payout`) instead of binary-hit capping at `1`, so that Champions like `M2 win_15_0129` are audited fairly against real payout economics.
- **Priority:** `P0` | **Estimation:** `S` (0.5 day) | **Dependencies:** None
- **Acceptance Criteria:**
  - [ ] **AC-S63-04:** `RealityGapEvaluator` parses clean `prize_counts` (`len(str(x).strip()) >= 2`) from `daily_draws.all_prizes` and computes `match2` ticket payout as `nhay * unit_payout` for both OFFLINE (`115k/400k` or `23k/80k`) and ONLINE (`135k/495k`) modes.
  - [ ] **AC-S63-05:** Audit output JSON explicitly records both `binary_hits` / `win_rate_binary` AND `total_nhay` / `nhay_rate` alongside multi-hit `pnl` and `roi`, preserving backward compatibility with existing audit readers.
  - [ ] **AC-S63-06:** Re-auditing `win_15_0129`'s `2026-08-23..2026-11-20` `414`-ticket window reproduces the exact `+16` extra nháy (`+6,400,000đ`) delta vs binary-hit.
- **Edge Cases:**
  - `EC-1`: Pre-2024 malformed `all_prizes` entries with single-digit tokens (`"0"`, `"3"`, `"4"`) MUST be excluded by `len(str(x).strip()) >= 2`.
  - `EC-2`: `top2` (Giải Đặc Biệt) and `combo2`/`combo3` (`ONCE_PER_DAY`) settlement logic MUST remain untouched (`nhay` multiplier applies strictly to `match2` / `match3` multi-hit streams).

---

### Epic `E-63B`: `Causal Rolling Confidence Gate` & `Top-1` Lock for `M2` (`Priority: P0`)

#### **US-633** — Core Module `CausalRollingConfidenceGate`
- **Story:** As a Quant Developer, I want a standalone, leak-free `CausalRollingConfidenceGate` class that maintains a per-champion rolling buffer `(date, p1, raw_gap12)` and classifies each day into `T0 / T1A / T1B / T2` using strictly past `W=60` days, so that M2 automatically adapts to probability drift without manual threshold re-tuning.
- **Priority:** `P0` | **Estimation:** `M` (1.5 days) | **Dependencies:** `T-63-00` (`R-63-01`, `R-63-02`)
- **Acceptance Criteria:**
  - [ ] **AC-S63-07:** `src/strategy/rolling_confidence_gate.py` implements `CausalRollingConfidenceGate.evaluate(infer_date, preds_arr, cfg)` computing `p1 = desc[0]`, `raw_gap12 = desc[0] - desc[1]`, and strict causal (`date < infer_date`, last `W` records) mid-rank percentiles `r_p1`, `r_raw_gap12`.
  - [ ] **AC-S63-08:** Supports both `sniper_2gate` (`T2 -> 1.0`, else `0.0`) and `smart_tier_rg` (`T2 -> 2.0`, `T1B -> 1.0`, `T0/T1A -> 0.0`) via config without code changes; returns deterministic dict `{allowed, tier, stake_multiplier, reason, p1, raw_gap12, r_p1, r_raw_gap12, history_len}`.
  - [ ] **AC-S63-09:** Per-champion rolling buffer is stored atomically at `cache/rolling_gate_history/<champion_id>.jsonl` with idempotent upsert by `date`, same-model auto-backfill helper for cold start (`W` draw days), and fail-closed guard when `history_len < min_warmup_days (20)`.
- **Edge Cases:**
  - `EC-1`: Re-running inference on the same `infer_date` MUST NOT include today's previously written record inside the past window (strict `record["date"] < infer_date`).
  - `EC-2`: Tie probabilities (`p1 == p2` → `raw_gap12 == 0.0`) MUST use mid-rank `(lt + 0.5 * eq) / n * 100` so ties do not artificially inflate `r_raw_gap12`.
  - `EC-3`: Flat/NaN/empty `preds_arr` MUST fail closed (`allowed=False, reason="INVALID_PRED_DISTRIBUTION"`).

#### **US-634** — End-to-End Wiring & Parity (`model_inference.py` ↔ `db_persistence.py` ↔ `reality_gap_evaluator.py`)
- **Story:** As a System Architect, I want `gate_mode = "rolling_2gate"` to run identically across Live Inference, DB Signal Persistence, and 90-day Sandbox Audit while locking `M2` selection to `Top-1 (thr_pct=99)`, so that there is zero discrepancy between backtest/audit and production trades.
- **Priority:** `P0` | **Estimation:** `M` (1.5 days) | **Dependencies:** `US-631`, `US-632`, `US-633`
- **Acceptance Criteria:**
  - [ ] **AC-S63-10:** `src/pipeline/model_inference.py` dispatches `_gate_mode == "rolling_2gate"` to `CausalRollingConfidenceGate`, logs & saves `{tier, stake_multiplier, r_p1, r_raw_gap12}` in `gate_status_record`, sets `proba_dict[model_key] = {}` on `PASS`, and keeps full 100-number `raw_proba_dict` intact for downstream consensus.
  - [ ] **AC-S63-11:** `src/pipeline/db_persistence.py` honors `gate_mode == "rolling_2gate"` by skipping per-number `p_abs` re-filtering (`effective_threshold = percentile(thr_pct)`), locking `max_k = 1` when `thr_pct == 99`, and recording `tier` / `stake_multiplier` in signal tag/metadata without breaking existing schema.
  - [ ] **AC-S63-12:** `src/strategy/reality_gap_evaluator.py` executes the exact same `CausalRollingConfidenceGate` branch; a 90-day integration test verifies `0` day mismatches between `RealityGapEvaluator` and simulated LIVE `model_inference + db_persistence`.
- **Edge Cases:**
  - `EC-1`: Exact `Top-1` tie on 2+ numbers MUST use identical deterministic tie-breaker (`_select_daily_mask_by_thr_pct`, ascending number order) in both LIVE and Sandbox.
  - `EC-2`: Non-rolling models (`m1_match2`, `m3_match2` with `gate_mode != "rolling_2gate"`) MUST follow the legacy branch unchanged.

#### **US-635** — Controlled Un-Quarantine & 30-Day Pilot Activation for `M2 win_15_0129`
- **Story:** As a Strategy Operator, I want to promote `MB_m2_match2_win_15_0129_m2_match2` back to active LIVE in `sniper_2gate (1 HĐ)` mode only after passing the new 90-day multi-hit Rolling Gate audit, with automatic streak/drawdown alerting, so that capital is protected during the first 30 live days.
- **Priority:** `P0` | **Estimation:** `S` (0.5 day) | **Dependencies:** `US-631`, `US-632`, `US-634`
- **Acceptance Criteria:**
  - [ ] **AC-S63-13:** `MB_m2_match2_win_15_0129_m2_match2_threshold.json` is updated with `thr_pct=99.0`, `gate_mode="rolling_2gate"`, `rolling_gate.submode="sniper_2gate"`, `window_days=60`, and passes 90-day `RealityGapEvaluator` multi-hit audit (`status=PASS`, `production_safe=True`, `missing_features=0`).
  - [ ] **AC-S63-14:** `config/trade_champions.json` restores `"m2_match2"` into `selected_models`, removes `win_15_0129` from `quarantined` (recording audit reason), and dry-run daily inference produces valid `ACTIVE` (1 number) or `PASS` (`ROLLING_2GATE_BLOCKED`) signal without errors.
  - [ ] **AC-S63-15:** `m2_match2` pilot configuration documents explicit circuit-breaker thresholds (`lose_streak >= 6` or `drawdown >= 1.5x MaxDD` → alert + half-size review) and single-switch rollback procedure (`UC-6304`). **[CR1-F4]** Pilot 30 ngày là **kiểm định vận hành (operational validation)** — không đủ power thống kê (MDE ≈ 44% tại α=0.05, power=0.80 với ~32 ngày trade). Bằng chứng thống kê chính thức dựa trên 760d OOS + R-63-01 Bootstrap/FDR.
- **Edge Cases:**
  - `EC-1`: If `R-63-01` Bootstrap/FDR gate fails (`NO-GO`), `US-635` stays blocked and `M2` remains in quarantine pending next-gen Cloud Train (`E-63C`).

---

### Epic `E-63C`: Next-Gen M2 Cloud Train Schema & Search Space Fix (`Priority: P1`)

#### **US-636** — Fix `v2.7_m2_pure` Missing 10 `ASTRO_CORE` Columns & Add `v2.7_m2_signal_full`
- **Story:** As an ML Researcher, I want `resolve_schema_profile_columns()` to include the 10 core Astro columns in `v2.7_m2_pure` and expose a clean `v2.7_m2_signal_full` profile (validated by `R-63-03`), so that M2 Cloud Train models are no longer blind to Astro & Personal M2 domain signals.
- **Priority:** `P1` | **Estimation:** `S` (1 day) | **Dependencies:** `R-63-03`
- **Acceptance Criteria:**
  - [ ] **AC-S63-16:** `src/strategy/trainers/base_stream_trainer.py` (`resolve_schema_profile_columns`) restores all 10 `ASTRO_CORE` columns (`bazi_day_stem`, `bazi_day_branch`, `bazi_hour_stem`, `bazi_hour_branch`, `bazi_day_element`, `tiet_khi_sin`, `tiet_khi_cos`, `qimen_ju`, `qimen_duty_star`, `qimen_duty_door`) into `v2.7_m2_pure` (verified `len >= 43`, `astro_count == 10`).
  - [ ] **AC-S63-17:** Profile `v2.7_m2_signal_full` (`m2_global + m2_personal + ASTRO_CORE + REGIME_STAT`) is registered in `resolve_schema_profile_columns()` and added to M2 schema allowlist in `config/evolution_engine.yaml` if `R-63-03` passes GO; `CemeteryAwareSampler.CURRENT_RULE_VERSION` is bumped to `"s63_v29_m2_rolling_gate"`.
  - [ ] **AC-S63-18:** `leakage_scan.py` passes `100%` on both updated M2 schema profiles with zero target/future column leakage.
- **Edge Cases:**
  - `EC-1`: If a future dataset lacks some `m2_<user_hash>` columns, `v2.7_m2_signal_full` MUST deterministically resolve available columns and record exact `selected_features` in `_preprocessing.json`.

#### **US-637** — M2 Optuna Search Space Optimization (`Top-1` + `rolling_raw_gap12` + `catboost_poisson`)
- **Story:** As an MLOps Engineer, I want M2 Cloud WFO Optuna search space focused on empirically proven high-scoring configurations (`thr_pct=99`, `rolling_raw_gap12`, `catboost_poisson + M2ElementRouter(soft_boost)`), so that Cloud GPU hours are not wasted on losing `thr=95..97` or broken `daily_z` trials.
- **Priority:** `P1` | **Estimation:** `M` (1.5 days) | **Dependencies:** `US-633`, `US-636`
- **Acceptance Criteria:**
  - [ ] **AC-S63-19:** `config/evolution_engine.yaml` defines stream-specific M2 Optuna overrides: `thr_pct_choices: [99]`, `gate_mode_allowlist: ["rolling_2gate", "raw_gap12"]` (excluding `"daily_z"`), and prioritizes `catboost_poisson` + `soft_boost` in family/router choices.
  - [ ] **AC-S63-20:** `BaseStreamTrainer` evaluates `rolling_2gate` causally inside WFO/Vault using `CausalRollingConfidenceGate`, persisting the `rolling_gate` JSON block into harvested `*_threshold.json`.
  - [ ] **AC-S63-21:** Dry-run Cloud Train packaging (`src/mlops/hub_client.py`) confirms staging payload `< 500MB` and `0` forbidden files (`.jsonl`, `.db`, `> 50MB`).
- **Edge Cases:**
  - `EC-1`: WFO fold with `< 60` validation days MUST seed the rolling buffer from the preceding ES/calibration window (strictly `< fold_start_date`) to avoid dropping the entire fold during warmup.

---

### Epic `E-63D`: CIO Advisor Repair & End-to-End QA Verification (`Priority: P1`)

#### **US-638** — Repair `CIOConfidenceAdvisor` & Protect `rolling_2gate` Provenance
- **Story:** As a Quant Developer, I want `CIOConfidenceAdvisor.compute_p_abs()` to optimize multi-hit EV/Sharpe instead of stopping at `P5` binary-hit, and never overwrite champions running `rolling_2gate`, so that automated advisory runs never break M2's threshold.
- **Priority:** `P1` | **Estimation:** `S` (1 day) | **Dependencies:** `US-633`
- **Acceptance Criteria:**
  - [ ] **AC-S63-22:** `src/strategy/cio_confidence_advisor.py` computes multi-hit `pnl` / `nhay` (falling back gracefully if legacy log lacks `nhay`), scans all candidate percentiles `5..90` with `mask.sum() >= min_eval_trades` to maximize risk-adjusted return (`sharpe` / `lcb_roi`) instead of `break`ing on the first breakeven percentile.
  - [ ] **AC-S63-23:** `resolve_p_abs()` in `src/pipeline/model_inference.py` checks `gate_mode == "rolling_2gate"` and returns bypass provenance (`p_abs=0.0, source="rolling_2gate_managed"`) so `cache/cio_confidence_thresholds.json` can never re-impose a stale static `p_abs`.
  - [ ] **AC-S63-24:** Running `CIOConfidenceAdvisor.run_full_advisory()` does not regress existing `m1_match2` / `m3_match2` cache entries and emits clear provenance metadata (`method="oos_multi_hit_ev_scan"`).
- **Edge Cases:**
  - `EC-1`: If OOS audit file has `< min_sample_size` trades, `CIOConfidenceAdvisor` continues returning safe fallback metadata without crashing or blocking valid `rolling_2gate` champions.

#### **US-639** — Sprint 63 TDD Suite & Final QA Gate (`CP-2`)
- **Story:** As a QA Engineer, I want a hermetic unit & parity test suite covering all Sprint 63 ACs, zero-leakage assertions, and Cloud Payload Guard checks, so that `/qa-pro` can verify every contract requirement automatically.
- **Priority:** `P1` | **Estimation:** `S` (1 day) | **Dependencies:** `US-631..US-638`
- **Acceptance Criteria:**
  - [ ] **AC-S63-25:** `tests/unit/test_sprint63_m2_rolling_gate.py` covers: compat shim parity (`0/244` missing), multi-hit settlement accuracy, `CausalRollingConfidenceGate` strict `shift(1)` future-perturbation invariance, tie mid-rank accuracy, `sniper_2gate` vs `smart_tier_rg` sizing, LIVE↔Sandbox 90d parity, CIO multi-hit scan, and `v2.7_m2_pure` 10 Astro columns check.
  - [ ] **AC-S63-26:** Full regression gate passes cleanly: `pytest tests/unit -q`, `tools/taxonomy_guard.py --no-heal`, `src.scripts.leakage_scan`, and dry-run daily inference with `M2` enabled.
  - [ ] **AC-S63-27:** Workspace root `/` remains 100% clean (zero temp/log/script files outside `.abi_cache/tmp/`).

---

## 6. Detailed Use Cases (Các Luồng Sử Dụng Chi Tiết)

### Use Case `UC-6301`: Daily M2 Live Inference with `Causal Rolling 2-Gate`
- **Actors:** Primary: Daily Pipeline Scheduler / Operator; Secondary: `ModelInference`, `CausalRollingConfidenceGate`, `DBPersistence`.
- **Preconditions:** `daily_draws` and `table_user_vltk_signals` updated to `T-1`; `MB_m2_match2_win_15_0129_m2_match2` active in `models_champion/` and `config/trade_champions.json`.
- **Main Flow:**
  1. Pipeline builds daily 100-number Feature Matrix for `infer_date = T`.
  2. `ModelInference` detects legacy `m2_match2` model requesting `m2_<hash>_*-Time_*` → calls `apply_m2_legacy_time_compat_shim()` → `0/244` missing → passes `[SCHEMA-GUARD]`.
  3. Model outputs `100` probabilities `preds_arr`.
  4. `ModelInference` reads `gate_mode = "rolling_2gate"` → loads `cache/rolling_gate_history/<champion_id>.jsonl` (auto-backfilling `60` past draw dates via the same model if missing).
  5. `CausalRollingConfidenceGate` filters strictly `date < T` (last `60` days), computes `p1`, `raw_gap12 = p1 - p2`, `r_p1`, `r_raw_gap12`, and classifies into `T0 / T1A / T1B / T2`.
  6. Gate appends/upserts today's `(T, p1, raw_gap12)` into the history buffer for future days `> T` (never affecting `T`).
  7. If `allowed == False` → `gate_status = "PASS"`, `proba_dict["m2_match2"] = {}` → `DBPersistence` writes `NO_TRADE` with reason `ROLLING_2GATE_T0` / `T1A` / `T1B`.
  8. If `allowed == True` → `gate_status = "ACTIVE"` → `DBPersistence` selects strictly **Top-1 (`thr_pct = 99`)** without `p_abs` re-filtering, writes `PENDING` signal with `tier` and `stake_multiplier` (`1.0` in `sniper_2gate`; `1.0` or `2.0` in `smart_tier_rg`).
- **Alternative Flows:**
  - **AF-1 (Cold Start Buffer Missing):** At step 4, history file does not exist → system runs 60-day same-model backfill (`< 10s`), writes file atomically, continues to step 5.
- **Exception Flows:**
  - **EF-1 (Insufficient History `< 20d`):** At step 5, `< 20` valid past dates → fail-closed `PASS (INSUFFICIENT_ROLLING_WARMUP)`, emit warning log.
  - **EF-2 (Missing `m2_global_*` Source Columns):** At step 2, shim refuses zero-fill → `[SCHEMA-GUARD]` aborts safely (`NO_TRADE`).
- **Postconditions:** Signal row written to `table_model_signals`; `gate_status_record` persisted; rolling buffer updated idempotently for date `T`.

### Use Case `UC-6302`: M2 90-Day Multi-Hit Sandbox Audit & Controlled Un-Quarantine
- **Actors:** Primary: Operator / MLOps Engineer; Secondary: `RealityGapEvaluator`.
- **Preconditions:** `US-631..US-634` implemented; `T-63-00` (`R-63-01` Bootstrap/FDR) passed `GO`.
- **Main Flow:**
  1. Operator configures `MB_m2_match2_win_15_0129_m2_match2_threshold.json` (`thr_pct=99`, `gate_mode="rolling_2gate"`, `submode="sniper_2gate"`, `window_days=60`).
  2. Operator runs 90-day `RealityGapEvaluator` audit on `win_15_0129`.
  3. Evaluator runs `apply_m2_legacy_time_compat_shim()`, builds causal 60d rolling warmup (`150d` total matrix: `60d` warmup + `90d` eval), executes `CausalRollingConfidenceGate`, picks strict `Top-1`, and settles with **true multi-nháy** (`OFFLINE` & `ONLINE`).
  4. Audit outputs `status = "PASS"`, `production_safe = True`, `missing_features = 0`, positive multi-hit ROI/ROE.
  5. Operator moves bundle from `models_champion/quarantine/` → `models_champion/`, adds `"m2_match2"` to `config/trade_champions.json#selected_models`, and runs dry-run inference check.
- **Exception Flows:**
  - **EF-1 (Audit FAIL):** Bundle remains in `quarantine/`, `config/trade_champions.json` unchanged.

### Use Case `UC-6303`: Next-Gen M2 Cloud Train Execution
- **Actors:** Primary: MLOps Engineer; Secondary: `BaseStreamTrainer`, `HubClient`, Kaggle Kernel.
- **Preconditions:** `US-636` & `US-637` implemented; `R-63-03` schema A/B completed.
- **Main Flow:**
  1. `HubClient._package_dataset()` packages repo with Payload Guard (`< 500MB`, `0` `.jsonl`/`.db`/`>50MB` in `models_champion/`).
  2. Kaggle runs Optuna WFO for `m2_match2` with `v2.7_m2_pure` (fixed 10 Astro cols) / `v2.7_m2_signal_full`, locked `thr_pct=99`, `rolling_2gate`, and `catboost_poisson + M2ElementRouter(soft_boost)`.
  3. Harvested Champion stores `rolling_gate` config + v2 `_preprocessing.json` → downloaded & audited via `UC-6302` to compete against `win_15_0129`.

### Use Case `UC-6304`: Emergency Rollback M2 Rolling Gate `[CR1-05]`
- **Actors:** Primary: Strategy Operator.
- **Preconditions:** `M2 (m2_match2)` đang ACTIVE với `gate_mode = "rolling_2gate"`, phát hiện anomaly (streak ≥ 6, DD ≥ 1.5× MaxDD, hoặc quyết định chiến lược).
- **Main Flow (3 bước, < 1 phút):**
  1. **Bước 1 — Vô hiệu hóa cổng:** Mở `models_champion/MB_m2_match2_win_15_0129_m2_match2_threshold.json`, đổi `"gate_mode": "rolling_2gate"` → `"gate_mode": "none"`. Điều này tắt rolling gate nhưng giữ M2 active với `thr_pct=99` (Top-1 static, không có day gate).
  2. **Bước 2 — Rút M2 khỏi LIVE (nếu cần tắt hoàn toàn):** Mở `config/trade_champions.json`, xóa `"m2_match2"` khỏi mảng `selected_models`. M2 sẽ không còn được load/inference.
  3. **Bước 3 — Buffer giữ nguyên (read-only history):** KHÔNG xóa `cache/rolling_gate_history/<champion_id>.jsonl` — giữ lại làm audit trail. Nếu kích hoạt lại sau, buffer tiếp tục cộng dồn tự nhiên.
- **Postconditions:** M2 ngừng sinh lệnh LIVE ngay lập tức. Không cần DB migration, không cần rebuild. M1/M3 hoàn toàn không bị ảnh hưởng.
- **Recovery Path:** Khi sẵn sàng kích hoạt lại, đảo ngược 3 bước trên theo thứ tự ngược (3 → 2 → 1).

---

## 7. Seam Map (Các Điểm Chạm Mã Nguồn Đã Kiểm Chứng)

> **SSoT Gate Decision [CR1-03]:** Nguồn sự thật duy nhất cho quyết định cổng ngày M2 là giá trị `_gate_status` trả về bởi `CausalRollingConfidenceGate.evaluate()`. Biến `_gate_status` được tiêu thụ tại:
> - `model_inference.py:L2070` (dispatch `proba_dict = {}` khi PASS)
> - `db_persistence.py:L508-541` (ghi `NO_TRADE` khi PASS, chọn `Top-1` khi ACTIVE)
> - `reality_gap_evaluator.py:L1183-1196` (parity gate quyết định 100%)
>
> Cả 3 file đọc từ cùng 1 SSoT — KHÔNG có logic gate phụ nào ngoài `CausalRollingConfidenceGate`.

> **Buffer Format Lock [CR1-04]:** Rolling history buffer BẮT BUỘC lưu dưới định dạng `.jsonl` tại `cache/rolling_gate_history/<champion_id>.jsonl`. Lý do: `hub_client.py:L49` có `FORBIDDEN_EXTENSIONS = {".jsonl"}` chặn upload Cloud Train. Nếu tương lai đổi format sang `.json`, PHẢI thêm path exclusion `cache/rolling_gate_history/` vào `_package_dataset()`. Xem thêm `AGENTS.md` §Cloud Train Payload Guard.

| File | Dòng / Khu vực | Vai trò trong Sprint 63 |
|---|---|---|
| `src/strategy/rolling_confidence_gate.py` *(MỚI)* | Full module | Lõi `CausalRollingConfidenceGate`, compat shim `apply_m2_legacy_time_compat_shim`, quản lý buffer `cache/rolling_gate_history/*.jsonl` |
| `src/pipeline/model_inference.py` | `L1055-1135`, `L1876-2086` | Gọi compat shim; bypass CIO static `p_abs` cho `rolling_2gate`; dispatch `_gate_mode == "rolling_2gate"` |
| `src/pipeline/db_persistence.py` | `L230-269`, `L507-555` | Tách Day Gate khỏi chọn số khi `gate_mode == "rolling_2gate"`, khóa `Top-1` (`thr_pct=99`), ghi metadata `tier/stake_multiplier` |
| `src/strategy/reality_gap_evaluator.py` | `L1064-1265` | Gọi compat shim trước `[SCHEMA-GUARD]`; gọi `CausalRollingConfidenceGate` đồng nhất LIVE; sửa settlement multi-nháy cho `match2` |
| `src/strategy/cio_confidence_advisor.py` | `L181-295` | Thay vòng lặp `break` đáy `P5` + binary-hit bằng tối ưu multi-nháy EV/Sharpe |
| `src/strategy/trainers/base_stream_trainer.py` | `L844` (Cemetery), `L670-745` (schema) | Trả 10 cột `ASTRO_CORE` vào `v2.7_m2_pure`, thêm `v2.7_m2_signal_full`, hỗ trợ `rolling_2gate` trong WFO, bump Cemetery rule version. ⚠️ Bump `s63_v29` ảnh hưởng ALL streams (M1/M3 Cemetery cũng reset) `[GAP-06]` |
| `src/data/feature_cache.py` | `L45-53` (`VALID_SCHEMAS`) | Thêm `v2.7_m2_signal_full` vào frozenset — bắt buộc để `_resolve_sprint60_allowlists()` không silently drop schema mới `[GAP-01]` |
| `config/evolution_engine.yaml` | M2 Optuna block | Khóa `thr_pct=[99]`, `gate_mode_allowlist=["rolling_2gate", "raw_gap12"]`, ưu tiên `catboost_poisson + soft_boost` |
| `config/trade_champions.json` | `selected_models`, `quarantined` | Mở khóa có kiểm soát `"m2_match2"` sau khi qua Audit 90d (`US-635`) |
| `tests/unit/test_sprint63_m2_rolling_gate.py` *(MỚI)* | Full suite | Phủ 100% ACs, zero-leakage, LIVE↔Sandbox parity, multi-hit audit, Cloud payload guard |

---

## 8. Risk Register & Rollback Plan (Quản trị Rủi ro & Hoàn tác)

| Rủi ro | Mức độ | Biện pháp giảm thiểu | Kế hoạch Rollback |
|---|---|---|---|
| **R1:** Mẫu Blind Forward mới `82` ngày (`29–35` ngày có lệnh ở `sniper_2gate`) có thể chịu phương sai ngắn hạn | Cao | Đã xác nhận `760d` (`2.25 năm`, `z=+2.81..+2.94`) + chốt `T-63-00` Block-Bootstrap/FDR trước khi code; khởi động Pilot 30 ngày đúng **`1 HĐ`** (`sniper_2gate`), gắn cảnh báo khi streak `>= 6` | Gỡ `"m2_match2"` khỏi `config/trade_champions.json#selected_models` (`< 1 phút`, không mất dữ liệu) |
| **R2:** Lệch scale giữa buffer rolling backfill và dự đoán hằng ngày | Trung bình | Khóa `REQ-F-6304`: backfill `60d` bắt buộc dùng đúng artifact model hiện hành + test parity `< 1e-6` | Xóa `cache/rolling_gate_history/<cid>.jsonl` để tự backfill sạch lại |
| **R3:** Chạm `db_persistence.py` / `reality_gap_evaluator.py` gây ảnh hưởng `M1` / `M3` đang chạy | Cao | Nhánh mới chỉ kích hoạt khi `gate_mode == "rolling_2gate"`; `REQ-NF-6304` unit test khóa bất biến output của `M1` & `M3` | Đặt `gate_mode = "daily_z"` trong `*_threshold.json` của `M2` để quay về nhánh cũ tức thì |
| **R4:** Cloud Train ZIP vượt `500MB` nếu lỡ lưu thêm buffer/audit trong `models_champion/` | Trung bình | Buffer rolling lưu ở `cache/rolling_gate_history/` (ngoài `models_champion/`); giữ nguyên `ALLOWED_EXTENSIONS` & 50MB hard cap trong `hub_client.py` | Kiểm tra staging size `< 500MB` trước mọi lần push Cloud |

---

## 9. Handoff & Verification Checklist (`/plan` v2.0 Quality Gate)

- [x] Mọi hạng mục Must-Have cho `M2` đều đã được phân rã thành Epics (`4` Epics) và User Stories (`9` Stories, ước lượng `~8.5 ngày công`).
- [x] Mọi User Story có `>= 3` Acceptance Criteria kiểm chứng được (tổng **`27` ACs: `AC-S63-01..AC-S63-27`**) kèm Edge Cases & Dependencies.
- [x] Đã tách bạch phạm vi `GO` (`M2`) vs `NO-GO` (`M1/M3/top2` chờ xong `R-63-04/R-63-06`).
- [x] Liên kết chặt chẽ tới `docs/planning/requirement-contract-sprint63-m2-rolling-gate.json` và `docs/plans/sprint63-m2-rolling-gate-tasks.md`.
- **Bước tiếp theo đề xuất:** Chạy Phase 0 (`T-63-00`: `R-63-01` Bootstrap/FDR + `R-63-02` Buffer Parity) để chốt cổng GO, hoặc chạy `/architect` / `/implement` cho `E-63A + E-63B`.

---

## 10. Council Review Round 1 — Addendum `[CR1]` (2026-11-30)

> **Verdict:** CONDITIONAL-GO → **FULL GO** sau khi resolve 6 BLOCKs (xem dưới).
> **Council Members:** Quant & Statistics (subagent), Architecture & Seam, MLOps & Cloud Safety, QA & Scope (coordinator).
> **Kết quả tổng hợp:** 20 PASS, 16 FLAG, 6 BLOCK, 15 RECOMMEND.

### CR1-01 (B-Q1): Enumerate m=4 Bootstrap Hypotheses + Justify Holm vs BH
**Áp dụng vào:** `T-63-00` script header + Research §R-63-01.
4 cặp giả thuyết kiểm định trong Paired Circular Block-Bootstrap:
1. **H₁:** Sniper 2-Gate vs Ungated Top-1 (`Δ ROI > 0`)
2. **H₂:** Sniper 2-Gate vs Static p_abs Top-1 (`Δ ROI > 0`)
3. **H₃:** Smart 3-Tier vs Ungated Top-1 (`Δ ROI > 0`)
4. **H₄:** Smart 3-Tier vs Static p_abs Top-1 (`Δ ROI > 0`)

**Phương pháp hiệu chỉnh:**
- **Primary (FWER):** Holm step-down — kiểm soát sai loại I gia đình (phù hợp cho m=4 nhỏ, GO/NO-GO gate).
- **Supplementary (FDR):** Benjamini-Hochberg — báo cáo bổ sung cho tham khảo.
- **GO criterion:** ≥ 1 hypothesis có p_holm < 0.05.

### CR1-02 (B-Q2): Sub-Period Stability Check
**Áp dụng vào:** `T-63-00` script + Research §R-63-01.
Bootstrap Δ ROI được tính riêng cho 3 phân kỳ:
- **Y1 (Jan 2024 – Dec 2024):** 309 ngày
- **Y2 (Jan 2025 – Aug 2026):** 369 ngày
- **FWD (Sep 2026 – Nov 2026):** 82 ngày Blind Forward

**Quy tắc:** Nếu dấu Δ ROI đảo chiều ở BẤT KỲ phân kỳ nào → flag rủi ro non-stationarity, cần thẩm định thêm trước GO.
*Dữ liệu hiện tại (pre-bootstrap): Y1=+13.0%, Y2=+28.0%, FWD=+55.9% → tất cả dương — reassuring.*

### CR1-03 (B-A1): SSoT Gate Decision Path
**Áp dụng vào:** §7 Seam Map (đã cập nhật ở trên).
SSoT = `_gate_status` returned by `CausalRollingConfidenceGate.evaluate()`, tiêu thụ tại 3 file duy nhất (`model_inference.py:L2070`, `db_persistence.py:L508-541`, `reality_gap_evaluator.py:L1183-1196`).

### CR1-04 (B-A2): Cloud Train Buffer Format Lock
**Áp dụng vào:** §7 Seam Map (đã cập nhật ở trên).
Buffer MUST stay `.jsonl` → tự động bị chặn bởi `FORBIDDEN_EXTENSIONS`. Nếu đổi format → thêm path exclusion.

### CR1-05 (B-M1): Emergency Rollback UC-6304
**Áp dụng vào:** §6 Use Cases (đã thêm `UC-6304` ở trên).
3-step rollback: (1) `gate_mode → "none"`, (2) xóa `m2_match2` khỏi `selected_models`, (3) buffer giữ nguyên read-only.

### CR1-06 (B-QA1): CP-1 Integration Checkpoint
**Áp dụng vào:** §5 Epic Tree (đã thêm `★ CP-1` ở trên) + Task Tracker (thêm `T-63-04b`).
**CP-1 = Cổng kiểm tra tích hợp** chạy SAU `T-63-04` (wire xong rolling gate), TRƯỚC `T-63-05` (un-quarantine + pilot):
- `pytest tests/unit/test_sprint63_m2_rolling_gate.py -k "inference_rolling or db_persistence_top1 or live_sandbox_90d_parity"`
- Dry-run inference M2 1 ngày → verify output = 1 số hoặc NO_TRADE
- Verify `reality_gap_evaluator` output khớp LIVE
- Nếu FAIL → block T-63-05 cho đến khi fix

### CR1 FLAG Summary (Non-blocking, cần lưu ý)
| ID | Mô tả | Hành động |
|---|---|---|
| F1-F2 | Bootstrap block=20d sensitivity + multi-seed | Thêm vào T-63-00 script: test `block ∈ {10,20,40}` + seeds `{42,137,2026}` |
| F3 | z-scores (z=+2.81, z=+2.94) là descriptive pre-FDR | Label rõ trong research report |
| F-A1 | Compat shim nên tách riêng `m2_compat_shim.py` | Xem xét khi implement T-63-01 |
| F-A2 | Buffer JSONL cần `filelock` cho concurrent access | Dùng `atomic_write` pattern trong T-63-03 |
| F-A3 | `stake_multiplier` propagation path → thêm `gate_metadata` dict | Implement trong T-63-04 (REC-A2) |
| F-Q1 | Frontend `MlAuditHub.jsx` display rolling gate → **Deferred Sprint 64** | Ghi vào NO-GO |
| F-Q2 | Telegram notification tier info → **Deferred Sprint 64** | Ghi vào NO-GO |

### CR1 Scope Exclusion Update (Thêm vào NO-GO)
Bổ sung 2 hạng mục OUT-OF-SCOPE:
- **5.** Frontend UI hiển thị trạng thái rolling gate / tier trên `MlAuditHub.jsx` (deferred Sprint 64 sau pilot ổn định).
- **6.** Telegram bot notification format hiển thị tier (`T0/T1A/T1B/T2`) và `stake_multiplier` (deferred Sprint 64).

### CR1 RECOMMEND Summary (Khuyến nghị cải tiến)
| ID | Mô tả | Priority | Sprint |
|---|---|---|---|
| REC-Q1 | Permutation test 10K perms bổ sung bootstrap | P2 | T-63-00 |
| REC-Q2 | Bootstrap CI cho MaxDD và max_lose_streak | P2 | T-63-00 |
| REC-Q3 | WFO fold warmup causality unit test | P1 | T-63-07 |
| REC-Q5 | Report effective DoF (~13.7 blocks) | P2 | Research |
| REC-A2 | `gate_metadata` dict trong `proba_dict` | P1 | T-63-04 |
| REC-A3 | Test `m1_m3_byte_identical_with_rolling_gate_enabled` | P0 | T-63-09 |
| REC-M1 | `--dry-run-rolling-gate` flag cho Shadow 30d | P1 | T-63-05 |
| REC-M3 | Stress test `_package_dataset()` staging size | P0 | T-63-09 |
| REC-QA1 | Mock `FakeCausalRollingGate` cho unit test | P0 | T-63-09 |
| REC-QA2 | Integration test `inference→db→audit` parity | P0 | T-63-09 |
| REC-QA4 | Definition of Done un-quarantine: ROI_ON≥0%, nhay_rate≥1.0, streak≤9 | P0 | T-63-05 |

---

## 11. Sprint 62 → 63 Integration Gap Analysis `[GAP]` (2026-11-30)

> **Nguồn gốc:** Đọc rà source code SP62 đã implement so với SP63 plan-only. Phát hiện 7 gaps, trong đó 3 🔴 CRITICAL cần sửa plan/task, 2 🟠 IMPORTANT cần bổ sung scope, 2 🟡 LOW-RISK ghi nhận.

### GAP-01 🔴 `VALID_SCHEMAS` thiếu `v2.7_m2_signal_full`
- **File:** [`src/data/feature_cache.py:L45-53`](file:///e:/GrowMindset/Dinh%20so/src/data/feature_cache.py#L45-L53)
- **Vấn đề:** `VALID_SCHEMAS` frozenset (7 entries) KHÔNG chứa `v2.7_m2_signal_full`. Nếu US-636 thêm schema mới vào `resolve_schema_profile_columns()` mà quên thêm vào `VALID_SCHEMAS`, thì `_resolve_sprint60_allowlists()` tại [`base_stream_trainer.py:L797-802`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L797-L802) sẽ **silently drop** schema mới.
- **Hành động:** Bổ sung vào **T-63-06** scope: "Thêm `'v2.7_m2_signal_full'` vào `VALID_SCHEMAS` trong `feature_cache.py`".
- **Ảnh hưởng AC:** `AC-S63-17` (đăng ký `v2.7_m2_signal_full`).

### GAP-02 🔴 `best_gene.thr_pct = 95.0` override bug
- **File:** [`src/pipeline/db_persistence.py:L223-230`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py#L223-L230) + [`models_champion/quarantine/MB_m2_match2_win_15_0129_m2_match2_threshold.json`](file:///e:/GrowMindset/Dinh%20so/models_champion/quarantine/MB_m2_match2_win_15_0129_m2_match2_threshold.json)
- **Vấn đề:** `BUG-FIX 62-C1` ưu tiên đọc `best_gene.thr_pct` TRƯỚC `gene.thr_pct` TRƯỚC root `thr_pct`. Trong file quarantine: `best_gene.thr_pct = 95.0` (L51) nhưng `gene.thr_pct = 99.0` (L37). Nếu T-63-05 chỉ set `thr_pct = 99.0` ở root mà không sửa `best_gene.thr_pct`, hệ thống sẽ chọn **Top-5 thay vì Top-1** → phá vỡ cốt lõi Sniper.
- **Priority chain tương tự:** [`reality_gap_evaluator.py:L870-963`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py#L870-L963)
- **Hành động:** Bổ sung vào **T-63-05**: "BẮT BUỘC sửa CẢ 3 nơi: `best_gene.thr_pct = 99.0`, `gene.thr_pct = 99.0`, root `thr_pct = 99.0` trong `*_threshold.json`".
- **Ảnh hưởng AC:** `AC-S63-13` (threshold config).

### GAP-03 🔴 `predict_proba_safe` min-max normalize kills `p1` for Poisson models
- **File:** [`src/strategy/trainers/base_stream_trainer.py:L2241-2245`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L2241-L2245)
- **Vấn đề:** Với regressors (Poisson/Ranking), `predict_proba_safe()` normalize `(raw - mn) / (mx - mn)` → `p1` luôn = `1.0`, phá hủy C1 condition (`r_p1 >= 40`) của `CausalRollingConfidenceGate`. Champion hiện tại `win_15_0129` là `xgb_binary` nên CHƯA bị, nhưng **T-63-07** Cloud Train ưu tiên `catboost_poisson` SẼ bị.
- **Hành động:** Bổ sung **WARNING** vào **T-63-07**: "Rolling gate PHẢI dùng `predict_raw_safe()` hoặc unscaled scores cho `p1`/`raw_gap12` trên models Poisson/Ranking, KHÔNG dùng `predict_proba_safe()`". Cần wrapper `get_rolling_gate_scores(model, X)` phân nhánh theo `model.objective`.
- **Ảnh hưởng AC:** `AC-S63-20` (WFO/Vault rolling_2gate evaluation).

### GAP-04 🟠 `M2ElementRouter` + L1 Regime Gate + Optuna search space integration
- **Files:** [`model_inference.py:L1927-2003`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L1927-L2003), [`reality_gap_evaluator.py:L1148-1180`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py#L1148-L1180), [`base_stream_trainer.py:L734`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L734), [`base_stream_trainer.py:L4910-4918`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L4910-L4918)
- **Vấn đề (4 điểm):**
  1. `M2ElementRouter` + `evaluate_l1_selective_regime_gate()` chỉ chạy trong nhánh `gate_mode in ("raw_gap12", "none")`; nhánh mới `"rolling_2gate"` PHẢI cũng giữ chạy ElementRouter (cho `catboost_poisson + soft_boost`).
  2. Optuna `gate_mode_allowlist` tại `L734` hiện chỉ cho phép `("raw_gap12", "none", "daily_z")` → cần thêm `"rolling_2gate"`.
  3. Vault holdout (`L4910-4918`) gọi `_select_daily_mask_by_thr_pct()` mà không wire warmup cho rolling gate → cần integration.
  4. Tương tự cho `reality_gap_evaluator.py` sandbox path.
- **Hành động:** Bổ sung vào **T-63-04** và **T-63-07**: nhánh `rolling_2gate` PHẢI giữ chạy `M2ElementRouter` + optional L1 Regime Gate; thêm `"rolling_2gate"` vào Optuna allowlist chỉ cho `m2_match2`; wire rolling gate warmup vào Vault holdout evaluation.
- **Ảnh hưởng AC:** `AC-S63-10`, `AC-S63-19`, `AC-S63-20`.

### GAP-05 🟡 Gate 13 `promotion_evidence` cho `win_15_0129`
- **Files:** [`config/evolution_engine.yaml:L116-121`](file:///e:/GrowMindset/Dinh%20so/config/evolution_engine.yaml#L116-L121), [`src/mlops/promotion_gate.py:L337-360`](file:///e:/GrowMindset/Dinh%20so/src/mlops/promotion_gate.py#L337-L360)
- **Vấn đề:** `win_15_0129` KHÔNG có trong `legacy_grandfathered_models` → `PromotionGate.check()` yêu cầu `promotion_evidence` cho WFO-certified M2 models. `win_15_0129_threshold.json` không có field này.
- **Impact:** US-635 workflow di chuyển file trực tiếp (không qua API promote) → KHÔNG bị chặn bởi Gate 13 trong pilot. Nhưng nếu tương lai cần promote qua API, sẽ fail.
- **Hành động:** Ghi nhận NOTE vào **T-63-05**: "Direct file move bypasses PromotionGate. Nếu cần API promote sau, thêm `promotion_evidence` hoặc bổ sung vào `legacy_grandfathered_models`".
- **Risk:** LOW (pilot dùng direct move).

### GAP-06 🟡 `CURRENT_RULE_VERSION` line number sai trong §7 + Cemetery scope
- **File:** [`src/strategy/trainers/base_stream_trainer.py:L844`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L844)
- **Vấn đề:** §7 Seam Map ghi `L645` nhưng thực tế `CURRENT_RULE_VERSION = "s62_v28_regime_cross_interact"` nằm tại **L844**. Ngoài ra, bump lên `s63_v29_m2_rolling_gate` sẽ reset Cemetery cho **ALL streams** (M1/M3 cũng bị), không chỉ M2.
- **Impact:** Cemetery đã được reset 2026-11-29 nên ít ảnh hưởng thực tế.
- **Hành động:** Sửa §7 Seam Map `L645` → `L844`; ghi note bump ảnh hưởng all streams.

### GAP-07 🟢 SP62 E-62A DEFERRED — Không conflict
- SP62 E-62A (`POC-v2 Champion Refresh`) đã DEFERRED → khớp với SP63 NO-GO #4 (auto-refit). Cloud Payload Guard không conflict với `.jsonl` buffer (buffer lưu ở `cache/`, không ở `models_champion/`). **Không cần hành động.**
