---
title: "Wave 1 Code-Ready Spec — Audit Engine Integrity, Sandbox Truth & Quarantine Cleanup"
document_type: "Code-Ready Implementation Spec (Wave 1 of 5)"
sprint_id: "ml-e2e-recovery-v1"
wave: 1
bugs_covered: ["BUG-A1", "BUG-A2", "BUG-A3", "BUG-A4", "BUG-A5", "BUG-A6", "BUG-A7"]
contract_acs: ["REC-01", "REC-02", "REC-03", "REC-04", "REC-05", "REC-06", "REC-07"]
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
---

# Wave 1 — Audit Engine & Measurement Integrity (Khôi Phục Thước Đo Kiểm Toán)

## 1. Business Objective (Mục Tiêu Nghiệp Vụ — VI)
Sửa triệt để **7 lỗi nghiêm trọng trong hệ thống kiểm toán** (`audit_champion_gene.py`, `reality_gap_evaluator.py`, `daily_champion_auditor.py`) trước khi đụng vào ML training hay Live inference. Khi Wave 1 xong:
- Không còn ảo giác `+626M ₫` (`ComboMeta`), `+267.9M ₫` (`top2` fallback), `+178.97M ₫` (`is_pair_bet_mode=True` sai).
- Đọc đúng đơn vị VNĐ vs k-VNĐ, tải đúng `_pca_encoder.pkl` của từng model trong `RealityGapEvaluator`.
- Thêm `dry_run=True` cho `RealityGapEvaluator.evaluate_candidate()` để không vô tình ghi đè `_audit.json` khi kiểm tra thử.
- Tự động kiểm toán lại định kỳ các Active Live Champion (tránh `as_of` đóng băng 60 ngày), và dọn sạch file test lỗi `MB_m1_match2_e2e_champion.*` + 10 model FAIL sang `models_champion/quarantine/`.

---

## 2. Code-Ready Specifications (EN — Exact File Changes)

### Task W1-01 (`BUG-A3`): Fix `parse_model_name()` & `get_payout()` Safe Stream Parsing
- **File:** [audit_champion_gene.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py#L63-L103)
- **Root Cause:** Names without module token like `MB_match2_win_320_xxx` assign `module="match2"`, `stream=""` → `get_payout("MB", "")` hits `else: top2` (1:70 payout!).
- **Exact Replacement (`L63-103`):**

```python
VALID_MODULES = {"m1", "m2", "m3", "m4", "m8", "a"}
KNOWN_STREAMS = ("match2", "match3", "combo2", "combo3", "cb2", "cb3", "top2", "top3", "allocator")


def parse_model_name(name: str) -> dict:
    """Extract region, module, and canonical stream from Champion filename (Trích xuất chuẩn tên Champion)."""
    clean_name = name.replace("_threshold.json", "").replace("_threshold", "")
    parts = clean_name.split("_")
    region = parts[0] if parts else "MB"

    # Detect whether parts[1] is a real module or already a stream name (Nhận diện đúng module vs stream)
    if len(parts) > 1 and parts[1].lower() in VALID_MODULES:
        module = parts[1].lower()
        stream_start = 2
    else:
        module = "m1"
        stream_start = 1

    try:
        win_idx = parts.index("win")
        stream = "_".join(parts[stream_start:win_idx]).lower()
    except ValueError:
        stream = "_".join(parts[stream_start:stream_start + 2]).lower() if len(parts) > stream_start else ""

    # Fallback scan for known stream token anywhere in filename (Tìm stream hợp lệ nếu còn rỗng)
    if not stream:
        lower_full = clean_name.lower()
        for token in KNOWN_STREAMS:
            if f"_{token}_" in lower_full or lower_full.endswith(f"_{token}"):
                stream = token
                break

    if not stream:
        raise ValueError(f"Cannot resolve stream from champion name '{name}' (fail-closed, no top2 fallback)")

    # Normalize aliases cb2->combo2, cb3->combo3
    if stream == "cb2":
        stream = "combo2"
    elif stream == "cb3":
        stream = "combo3"

    return {"region": region, "module": module, "stream": stream}


def get_payout(region: str, stream: str, bookmaker: str = "offline") -> tuple:
    """Return (cost, win_payout) from evolutionary_gym; fail-closed on unknown stream."""
    cfg = get_payout_config(region, bookmaker)
    stream_clean = (stream or "").strip().lower()

    if "combo2" in stream_clean or "cb2" in stream_clean:
        cost = float(cfg.get("combo2_cost", 50.0))
        win_payout = float(cfg.get("combo2_payout", 500.0))
    elif "combo3" in stream_clean or "cb3" in stream_clean:
        cost = float(cfg.get("combo3_cost", 50.0))
        win_payout = float(cfg.get("combo3_payout", 2000.0))
    elif "match3" in stream_clean:
        cost = float(cfg.get("match3_cost", cfg.get("match2_cost", 115.0)))
        win_payout = float(cfg.get("match3_payout", 2000.0))
    elif "match2" in stream_clean:
        cost = float(cfg.get("match2_cost", 115.0))
        win_payout = float(cfg.get("match2_payout", 400.0))
    elif "top3" in stream_clean:
        cost = float(cfg.get("top3_cost", 10.0))
        win_payout = float(cfg.get("top3_payout", 4000.0))
    elif "top2" in stream_clean:
        cost = float(cfg.get("top2_cost", 10.0))
        win_payout = float(cfg.get("top2_payout", 700.0))
    else:
        raise ValueError(f"Unknown stream '{stream}' in get_payout() — refusing top2 fallback")

    return (cost, win_payout)
```

---

### Task W1-02 (`BUG-A1`, `BUG-A4`, `BUG-A5`, `BUG-A6`): Fix `audit_champion_gene.py` Pair-Bet Detection, Units, ONCE_PER_DAY & Window Parity
- **File:** [audit_champion_gene.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py#L153-L395)
- **Root Causes:**
  1. `L352-357`: `settlement_version = thr.get("settlement_version", "ONCE_PER_DAY")` makes `is_pair_bet_mode = True` for EVERY model (including legacy L1 single-number combo models where rows are single numbers `00..99`, NOT pairs!).
  2. `L184-187` & `L216-219`: Non-pair-bet combo calculation still uses multi-hit `sum(min(sub) ...)` instead of binary `ONCE_PER_DAY` (`sum(1 for sub in combos if all(c > 0 for c in sub))`).
  3. `L379-388`: `if 0 < abs(val) < 1000.0: val *= 1000.0` breaks when `max_drawdown_vnd` or `oos_pnl` stored in k-VND is `>= 1000` (e.g., `1230` k-VND stays `1,230 ₫`).
  4. `L153-170`: Hardcaps `kelly <= 0.15` & `bet_cap = 3 * cost` vs uncapped multi-year recorded metrics without reporting explicit `audit_window_days` & `recorded_window_days` metadata.
- **Exact Edits:**
  1. **Add explicit pair-bet detector helper** (above `audit_one_champion`):
     ```python
     def _detect_pair_bet_mode(thr: dict, gene: dict, daily_results: dict) -> bool:
         """Detect whether OOS rows represent actual pair/tuple bets vs single numbers.
         (Phân biệt chính xác model đặt cặp ComboMeta vs model dự báo số đơn lẻ L1.)
         """
         # Explicit flag only valid if not contradicted by single-number OOS rows
         explicit = bool(thr.get("is_pair_bet_mode", False) or gene.get("is_pair_bet_mode", False))
         model_type = str(thr.get("model_type", thr.get("trainer", ""))).lower()
         is_combo_meta = "combo_meta" in model_type or thr.get("architecture") == "ComboMeta"

         # Inspect sample OOS entries if available (Kiểm tra trực tiếp bản ghi OOS)
         if daily_results:
             sample_day = next(iter(daily_results.values()), [])
             if sample_day and isinstance(sample_day, list) and isinstance(sample_day[0], dict):
                 first_row = sample_day[0]
                 has_pair_key = ("pair" in first_row or "numbers" in first_row)
                 num_val = str(first_row.get("number", ""))
                 looks_like_pair = ("-" in num_val or "," in num_val or len(num_val) > 3)
                 if has_pair_key or looks_like_pair:
                     return True
                 # OOS rows are single 2-digit numbers -> NEVER treat as pair-bet!
                 if "number" in first_row and len(num_val) <= 3:
                     return False

         return explicit or is_combo_meta
     ```
  2. **Replace `L184-187` and `L216-219`** in `evaluate_gene_sandbox()` so non-pair combo streams strictly use binary `ONCE_PER_DAY` settlement (consistent with `trainer_combo_meta.py` & `base_stream_trainer.py:1130`):
     ```python
     # ONCE_PER_DAY binary settlement per unique k-combination (Thanh toán 1 lần/ngày cho mỗi cặp)
     hits_comb = sum(1 for sub in itertools.combinations(hit_counts_picked, k) if all(h > 0 for h in sub))
     ```
  3. **Fix unit normalization (`L373-389`)** using explicit `metrics_unit` field + consistent scale inference (check `actual_invested_capital` / `required_capital` / `oos_trades * cost` ratio instead of magic `< 1000` cutoff):
     ```python
     def _normalize_recorded_vnd(thr: dict, rec_pnl: float, rec_max_dd: float,
                                 rec_req_cap: float, rec_turnover: float,
                                 rec_n: int, cost_k_vnd: float) -> tuple[float, float, float, float]:
         """Normalize recorded monetary metrics from k-VND or VND into exact VND.
         (Chuẩn hóa đơn vị tiền tệ chính xác dựa trên metadata & quy mô vốn thực tế.)
         """
         unit = str(thr.get("metrics_unit", thr.get("pnl_unit", ""))).lower()
         if unit in ("vnd", "đ", "dong"):
             mult = 1.0
         elif unit in ("k_vnd", "kvnd", "thousand_vnd") or "objective_value_k_vnd" in thr:
             mult = 1000.0
         else:
             # Infer unit from expected turnover = rec_n * cost_k_vnd (in k-VND)
             expected_turnover_k = max(rec_n, 1) * max(cost_k_vnd, 1.0)
             if rec_turnover > 0 and expected_turnover_k > 0:
                 ratio = rec_turnover / expected_turnover_k
                 # If rec_turnover is within [0.05x, 50x] of k-VND expectation -> stored in k-VND
                 mult = 1000.0 if ratio < 100.0 else 1.0
             elif "holdout_pnl" in thr and "oos_pnl" not in thr:
                 mult = 1000.0
             else:
                 # Legacy base_stream_trainer saved all monetary metrics in k-VND
                 mult = 1000.0 if max(abs(rec_pnl), abs(rec_max_dd), abs(rec_req_cap)) < 50_000.0 else 1.0

         if "objective_value_k_vnd" in thr:
             rec_pnl = float(thr["objective_value_k_vnd"]) * 1000.0
         else:
             rec_pnl *= mult
         return rec_pnl, rec_max_dd * mult, rec_req_cap * mult, rec_turnover * mult
     ```
  4. **Window Parity (`BUG-A5`):** In `audit_one_champion()`, compute BOTH:
     - `sandbox_90d` (fixed 90-day live-risk simulation with `kelly_cap=0.15`), AND
     - `full_oos_parity` (over the full available OOS log with same window as `recorded`, if `len(daily_results) > days`) and record `audit_window_days` & `oos_days_available` explicitly in the output dict so Diff % compares apples-to-apples while `production_safe` still enforces strict 90-day live risk caps.

---

### Task W1-03 (`BUG-A2`, `BUG-A5`, `BUG-A7`): Fix `RealityGapEvaluator` (`cb2` Routing, ComboMeta Pair Matrix, Model-Specific PCA, `dry_run` Flag)
- **File:** [reality_gap_evaluator.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py#L505-L745) + `evaluate_candidate()` signature
- **Root Causes:**
  1. `L506`: `is_combo = "combo" in stream.lower()` returns `False` for `stream == "cb2"` or `"cb3"` → falls into `else: Match2` with `cb2` payout (`+626M ₫` hallucination!).
  2. `ComboMeta` models expect 8 pair-level features (`p_num1`, `p_num2`, `p_prod`, `p_min`, `p_max`, `p_diff`, `co_occur_30d`, `co_occur_90d`), NOT 2D single-number features! Zero-filling all 8 features produces constant probability → 100/100 numbers selected every day!
  3. `RealityGapEvaluator` never transforms `df` with the candidate's own `{candidate_id}_pca_encoder.pkl` (if present in `_preprocessing.json` or beside model file) → `pca_dim_0..4` zero-filled.
  4. `evaluate_candidate()` always writes `{candidate_id}_audit.json` to disk with no `dry_run` flag.
- **Exact Edits:**
  1. **Fix stream detection at `L506-508`:**
     ```python
     stream_l = (stream or "").strip().lower()
     is_combo = ("combo" in stream_l) or (stream_l in ("cb2", "cb3", "cb4")) or ("_cb2" in stream_l) or ("_cb3" in stream_l)
     is_top = "top" in stream_l
     n_combo_legs = 2 if ("combo2" in stream_l or "cb2" in stream_l) else (3 if ("combo3" in stream_l or "cb3" in stream_l) else 4)
     ```
  2. **Add ComboMeta Pair-Feature Guard (`L556-594`):**
     Detect ComboMeta booster by checking feature names (`{"p_num1", "p_num2", "p_prod"} <= set(booster.feature_names)` or `gene_data.get("is_pair_bet_mode")`). If ComboMeta:
     - Invoke dedicated pair-feature builder (via `ComboMetaTrainer.build_pair_features_for_day()` or shared helper) using its L1 base predictions + co-occurrence matrix, OR if pair features cannot be built in 2D sandbox, **FAIL-CLOSED** (`status="FAIL", production_safe=False, reason="UNSUPPORTED_PAIR_FEATURE_SCHEMA_IN_2D_SANDBOX"`) rather than zero-filling 8/8 features!
     - Add **Zero-Fill Schema Guard** for ALL models: compute `missing_ratio = missing_feature_count / max(len(booster.feature_names), 1)`. If `missing_ratio > 0.25` (or constant probability `np.std(proba) < 1e-9` across a day), abort with `status="FAIL", production_safe=False, reason=f"SCHEMA_DRIFT_MISSING_{missing_ratio:.0%}"` — never let constant `proba` select 100/100 numbers!
  3. **Load Model-Specific PCA Encoder (No Cross-Model Glob!):**
     Before the date loop in `_run_sandbox_simulation()`, resolve exact sibling `{candidate_id}_pca_encoder.pkl` (or path declared in `{candidate_id}_preprocessing.json`). If it exists and `booster.feature_names` contains `pca_dim_0`, apply `pca_encoder.transform(...)` strictly using that candidate's encoder; if `pca_dim_0` is required by the booster but `{candidate_id}_pca_encoder.pkl` is missing, log `MISSING_MODEL_PCA_ENCODER` and record `pca_missing=True` (triggering FAIL for v2 bundles).
  4. **Add `dry_run: bool = False` to `evaluate_candidate()` (`BUG-A7`):**
     ```python
     def evaluate_candidate(self, candidate_id: str, ..., dry_run: bool = False) -> dict:
         ...
         if not dry_run:
             self._write_audit_json(audit_path, result)
         else:
             logger.info(f"[REALITY-GAP] dry_run=True — skipped writing {audit_path}")
         return result
     ```
  5. **Bind `PromotionGate`-Compliant v2 Provenance into `_audit.json` (`BUG-A8` Council Addition):**
     - `PromotionGate.validate()` (`src/mlops/promotion_gate.py:183-202`) strictly requires:
       - `"audit_version": "v2"` (NEVER `"2.1"`, which triggers `ReasonCode.AUDIT_VERSION_MISMATCH`)
       - `"settlement_version": "ONCE_PER_DAY"`
       - `"units": "VND"`
       - `"candidate_id": candidate_id`
       - `"bundle_hash": resolved_bundle_hash` — MUST be computed via `resolve_candidate_bundle(target_dir, candidate_id).bundle_hash` **AFTER** all non-audit sidecar files (`_equity_curve.*`, `_xai_importance.*`, `_preprocessing.json`, `_encode_maps.json`, `_pca_encoder.pkl`) are finalized on disk!
       - `"as_of": datetime.now().strftime("%Y-%m-%d")`

---

### Task W1-04 (`BUG-A6`): Fix `daily_champion_auditor.py` Periodic Re-Audit & Corrupt Artifact Guard
- **File:** [daily_champion_auditor.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/daily_champion_auditor.py#L126-L185)
- **Root Causes:**
  1. `find_new_champions()` only returns models not in `audited_set` or with `mtime > since_dt`. Active live champions whose `_threshold.json` was not rewritten never get re-audited → `as_of` freezes at `2026-09-23` until the 60-day expiry gate kills production!
  2. Corrupt/tiny files (e.g., 35-byte `MB_m1_match2_e2e_champion.joblib`) crash the audit loop without quarantining.
- **Exact Edits:**
  ```python
  REAUDIT_MAX_AGE_DAYS = int(os.environ.get("CHAMPION_REAUDIT_MAX_AGE_DAYS", "14"))


  def _is_audit_stale(model_name: str, max_age_days: int = REAUDIT_MAX_AGE_DAYS) -> bool:
      """Return True if _audit.json is missing or older than max_age_days (Kiểm tra hạn audit)."""
      audit_path = CHAMPION_DIR / f"{model_name}_audit.json"
      if not audit_path.exists():
          return True
      try:
          with open(audit_path, "r", encoding="utf-8") as f:
              data = json.load(f)
          as_of_str = data.get("as_of") or data.get("audited_at", "")[:10]
          if not as_of_str:
              return True
          as_of_dt = datetime.strptime(as_of_str[:10], "%Y-%m-%d")
          return (datetime.now() - as_of_dt).days >= max_age_days
      except Exception:
          return True


  def find_new_champions(since_dt: datetime, audited_set: set) -> list:
      """Find new, modified, OR stale active champions requiring re-audit (Quét model mới hoặc hết hạn audit)."""
      active_selected = set()
      cfg_path = ROOT / "config" / "trade_champions.json"
      if cfg_path.exists():
          try:
              active_selected = set(json.loads(cfg_path.read_text(encoding="utf-8")).get("selected_models", []))
          except Exception:
              pass

      to_audit = []
      for f in CHAMPION_DIR.glob("*_threshold.json"):
          if "_audit" in f.name:
              continue
          model_name = f.name.replace("_threshold.json", "")
          # Skip tiny/corrupt test artifacts safely (Bỏ qua và cách ly file lỗi < 64 bytes)
          model_candidates = [CHAMPION_DIR / f"{model_name}{ext}" for ext in (".joblib", ".json", ".ubj", ".pkl")]
          existing_models = [p for p in model_candidates if p.exists()]
          if not existing_models or all(p.stat().st_size < 64 for p in existing_models):
              logger.error(f"[CORRUPT-ARTIFACT] {model_name} has missing or <64B model weight -> quarantining")
              _quarantine_model(model_name)
              continue

          mtime = datetime.fromtimestamp(f.stat().st_mtime)
          is_active_stale = (model_name in active_selected) and _is_audit_stale(model_name)
          if model_name not in audited_set or mtime > since_dt or is_active_stale:
              to_audit.append((model_name, mtime))

      to_audit.sort(key=lambda x: x[1], reverse=True)
      return to_audit
  ```

---

### Task W1-05 (`BUG-A6` / `BUG-P4` Prep): Quarantine Corrupt Test File & 10 Audit-FAIL Legacy Models
- **Scope:** One-time safe migration script `src/scripts/quarantine_failed_champions.py` (supports `--dry-run` default and `--apply`):
  1. Move `MB_m1_match2_e2e_champion.*` (35B corrupt test fixture) to `models_champion/quarantine/corrupt_e2e_test/`.
  2. Move any champion in `models_champion/` whose `_audit.json` has `status == "FAIL"` or `production_safe == False` (including all its sibling sidecars: `_threshold.json`, `_encode_maps.json`, `_pca_encoder.pkl`, `_preprocessing.json`, `_audit.json`, `_activation.json`, `_equity_curve.*`, `_xai_importance.*`, `_oos_audit.jsonl`, `.joblib/.json/.pkl`) into `models_champion/quarantine/`.
  3. Update `config/trade_champions.json` atomically so `selected_models` only contains verified non-quarantined champions (empty list `[]` if 0 pass — **Fail-Closed**).

---

## 3. TDD Unit Tests & Verification Commands

Create `tests/test_ml_recovery_wave1_audit.py` covering:
1. `test_parse_model_name_without_module_token_never_falls_back_to_top2` (`MB_match2_win_320_abc` → `stream="match2"`, `get_payout("MB", "")` raises `ValueError`).
2. `test_detect_pair_bet_mode_rejects_single_number_legacy_combo` (single-number OOS log with `settlement_version="ONCE_PER_DAY"` returns `is_pair_bet_mode=False` and uses `ONCE_PER_DAY` binary pair combination sum).
3. `test_normalize_recorded_vnd_handles_kvnd_over_1000` (`max_drawdown_vnd=1230` k-VND with `rec_turnover=45000` k-VND converts to `1,230,000 ₫`, not `1,230 ₫`).
4. `test_reality_gap_cb2_routes_to_combo_and_fails_closed_on_missing_pair_features` (`stream="cb2"` sets `is_combo=True`; missing >25% features or constant proba returns `status="FAIL", production_safe=False` instead of `+626M ₫`).
5. `test_reality_gap_dry_run_does_not_write_audit_json` (`dry_run=True` leaves `models_champion/*_audit.json` untouched).
6. `test_daily_auditor_flags_stale_active_champion_and_quarantines_corrupt_file`.

```powershell
# Run Wave 1 Unit Tests
.venv\Scripts\python.exe -m pytest tests/test_ml_recovery_wave1_audit.py -v

# Dry-run Quarantine Script (verify list before applying)
.venv\Scripts\python.exe -m src.scripts.quarantine_failed_champions --dry-run

# Taxonomy Guard Check
.venv\Scripts\python.exe tools/taxonomy_guard.py
```

---

## 4. Definition of Done (Wave 1 Exit Criteria)
- [ ] All 6 unit tests in `tests/test_ml_recovery_wave1_audit.py` PASS.
- [ ] Re-running dry-run `audit_one_champion` & `RealityGapEvaluator(..., dry_run=True)` yields **0 hallucinated positive audits** (`MB_m3_combo2_win_300`, `MB_match2_win_320`, `MB_m2_combo2_win_1410` all accurately show FAIL / negative or schema mismatch).
- [ ] `MB_m1_match2_e2e_champion.*` removed from active `models_champion/` into `models_champion/quarantine/`.
- [ ] Update Wave 1 statuses in [ml-e2e-recovery-tasks.md](file:///e:/GrowMindset/Dinh%20so/docs/plans/ml-e2e-recovery-tasks.md) before proceeding to [Wave 2](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave2-train-wfo.md).
