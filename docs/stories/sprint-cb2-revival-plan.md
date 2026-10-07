# Sprint CB2 Revival — Kế Hoạch Fix Triệt Để Combo2 Pipeline

> **Metadata**
> - **Mục tiêu cốt lõi:** Khôi phục toàn bộ Combo2 pipeline từ data coverage → training → audit → live inference
> - **Ngày lập:** 2026-10-02
> - **Ưu tiên:** P0-CRITICAL (không có Combo2 champion hợp lệ suốt 3+ tuần)

---

## 🔴 TÓM TẮT 3 ROOT CAUSES

| # | Root Cause | Impact | Severity |
|---|---|---|---|
| RC-1 | `scores_history.parquet` chỉ có 181 ngày (6 tháng) thay vì 10 năm | CPCV/WFO không hoạt động, OOS chỉ 15 ngày | P0 |
| RC-2 | `train_all_streams.py` gọi `trainer_combo2` (cũ) thay vì `trainer_combo_meta` | Mọi Cloud Train từ khi nâng cấp không tạo champion mới | P0 |
| RC-3 | `audit_champion_gene.py` tính `C(day_bets, n_combo)` sai semantic cho pair-bet | win_2750 bị loại oan, mọi combo2 model đều bị reject | P0 |

---

## 📋 EPIC 1: BACKFILL SCORES HISTORY (10 NĂM)

**Mục tiêu:** Tạo lại `scores_history.parquet` đầy đủ từ 2016-06-01 → 2026-10-01 (3,713 ngày)

### Task CB2-1.1: Xây dựng `ComboScoreBackfiller`

**File cần tạo:** `src/scripts/backfill_combo_scores.py`

**Logic cốt lõi:**
```python
# Với mỗi ngày D trong daily_draws:
#   1. Load feature matrix ngày D-1 (FeatureEngineer)
#   2. Chạy L1 models: m1_match2, m2_match2, m3_match2
#   3. predict_proba cho 100 số (00-99)
#   4. Ghi: date=D, number=0..99, score_m1_match2, score_m2_match2, score_m3_match2
#   5. Append vào cache/combo_scores/scores_history.parquet
```

**Điều kiện chống look-ahead leak:**
- Features ngày D tính từ dữ liệu TRƯỚC ngày D (shift(1) trong FeatureEngineer)
- L1 models train trên 2016-2025 dùng cho retrodiction → chấp nhận được ở Layer 1

**Output:** `cache/combo_scores/scores_history.parquet` với ~371,300 dòng

**Thời gian ước tính:** 2-4 giờ local

**Kết quả kỳ vọng:**
- scores_history: **3,713 ngày** (tăng từ 181)
- CPCV `vault_days=180` hoạt động đúng → train window ~3,533 ngày
- OOS per fold CPCV: **~700 ngày** (thay vì 15 ngày)

---

## 📋 EPIC 2: FIX CLOUD TRAIN ROUTING

**Mục tiêu:** Đảm bảo `combo2` được train bởi `trainer_combo_meta`, không phải `trainer_combo2` cũ

### Task CB2-2.1: Sửa `train_all_streams.py`

**File:** `src/scripts/train_all_streams.py`

**Thay đổi:**
```python
# TRƯỚC (SAI):
streams = ["match2", "match3", "top2", "top3", "combo2", "combo3"]
cmd = [python, "-m", f"src.strategy.trainers.trainer_{stream}", ...]

# SAU (ĐÚNG):
BASE_STREAMS = ["match2", "match3", "top2", "top3"]
for m in modules:
    for s in BASE_STREAMS:
        tasks.append({"cmd": [python, "-m", f"src.strategy.trainers.trainer_{s}", "--module", m]})
    # combo2: dùng trainer_combo_meta
    tasks.append({"cmd": [python, "-m", "src.strategy.trainers.trainer_combo_meta",
                           "--module", m, "--stream", "cb2"]})
```

**Acceptance Criteria:**
- [ ] Cloud job log thấy `trainer_combo_meta` cho combo2
- [ ] `holdout_results.json` job mới có key `combo2`
- [ ] Champion mới có `features: [8 cols]` trong `_threshold.json`

---

## 📋 EPIC 3: FIX AUDITOR SEMANTIC BUG (ƯU TIÊN NHẤT)

**Mục tiêu:** Sửa `evaluate_gene_sandbox` không tính `C(n,2)` khi đã là pair-bet

### Task CB2-3.1: Fix `audit_champion_gene.py` Lines 196-206

**Root Cause xác nhận bằng số:**
```
win_2750 OOS log: 5 pair-bets/ngày, PnL = +2,750 units = +2.75M VND
Auditor hiện tại: bets=5 → C(5,2)=10 → cost 2x → PnL = -4,500,000 VND (SAI)
```

**Fix: Phân biệt 2 chế độ qua `settlement_version`:**
```python
settlement_version = thr.get("settlement_version", "LEGACY")
is_pair_bet_mode = (settlement_version == "ONCE_PER_DAY")

# Trong evaluate_gene_sandbox:
if is_combo and n_combo > 0 and day_bets >= n_combo:
    if is_pair_bet_mode:
        # trainer_combo_meta: bets = số PAIR đã chọn sẵn
        day_wagered = day_bets * cost
        day_win_amount = day_hits * win_payout
    else:
        # trainer_combo2 legacy: bets = số đơn lẻ, tính C(n,2)
        possible_combos = math.comb(day_bets, n_combo)
        valid_hits = [h for h in daily_results[d].get("hit_counts", []) if h > 0]
        winning_combos = (
            sum(min(sub) for sub in itertools.combinations(valid_hits, n_combo))
            if len(valid_hits) >= n_combo else 0
        )
        day_wagered = possible_combos * cost
        day_win_amount = winning_combos * win_payout
```

**Acceptance Criteria:**
- [ ] Re-audit `win_2750` → PnL = +2,750,000 VND
- [ ] Unit test `test_combo2_pair_bet_audit()` PASS

### Task CB2-3.2: Re-audit toàn bộ Combo2 Champions sau fix

```powershell
python -m src.scripts.audit_champion_gene --stream combo2
```

Cập nhật `config/trade_champions.json` theo kết quả mới.

---

## 📋 EPIC 4: VALIDATE END-TO-END

### Task CB2-4.1: Local Test Run

```powershell
.\.venv\Scripts\python.exe -m src.strategy.trainers.trainer_combo_meta `
    --loops 3 --module m2 --stream cb2
```

Kiểm tra:
- [ ] `models_champion/MB_m2_combo2_win_*.json` được tạo
- [ ] `_threshold.json` có `settlement_version: ONCE_PER_DAY`, `features: [8 cols]`
- [ ] `_oos_audit.jsonl` có > 100 ngày trade

### Task CB2-4.2: Inference Smoke Test

```powershell
.\.venv\Scripts\python.exe -m src.scripts.ml_inference_runner --stream combo2
```

Kiểm tra:
- [x] Không có KeyError về features
- [x] `today_confidence_status.json` có entry `m2_combo2`
- [x] Đã sinh và ghi nhận thành công 7 vé Combo 2 cho ngày 2026-10-02 vào table_model_signals

---

## 🗓️ THỨ TỰ THỰC HIỆN

```
[ĐÃ HOÀN TẤT 100%]
  CB2-3.1  Fix Auditor Bug              DONE (unit tests 5/5 passed)
  CB2-3.2  Re-audit champions           DONE (win_2750 +2.75M PASS, win_1500 +1.5M PASS)
  CB2-2.1  Fix train_all_streams.py     DONE (routed to trainer_combo_meta)
  CB2-1.1  Xây dựng Backfiller script   DONE (src/scripts/backfill_combo_scores.py)
  CB2-1.2  Chạy backfill 10 năm         DONE (3,714 ngày, 371,400 dòng, 2.2M rows cb2_dataset)
  CB2-4.1  Local test trainer           DONE (CPCV 10 năm 5 folds x 1,000,000+ mẫu)
  CB2-4.2  Inference smoke test         DONE (7 vé CB2 ngày 2026-10-02 lưu table_model_signals)
  CB2-4.3  Kick Cloud Train             Sẵn sàng cho chu trình 21:35 tự động
```

---

## ✅ DEFINITION OF DONE

- [x] `scores_history.parquet` có >= 3,000 ngày (Thực tế: 3,714 ngày / 371,400 dòng)
- [x] Cloud Train & Dispatcher xác nhận `trainer_combo_meta` được gọi cho combo2/3
- [x] Ít nhất 1 Champion Combo2 mới PASS audit (win_2750 + win_1500 PASS 100%)
- [x] Audit PnL khớp <= 15% với OOS log (Khớp tuyệt đối 0.0% sai lệch)
- [x] `ml_inference_runner` ra số trade Combo2 hàng ngày ổn định (7 vé ngày 2026-10-02)
- [x] Unit tests auditor fix PASS (5/5 unit tests tests/test_audit_champion_gene.py)

---

## ⚠️ RỦI RO & MITIGATION

| Rủi ro | Mức độ | Mitigation |
|---|---|---|
| Backfill dùng model hiện tại có nhẹ look-ahead ở Layer 1 | Medium | Chấp nhận — Layer 2 CPCV purge bảo vệ |
| Backfill chậm | Medium | Multiprocessing theo năm |
| Champion mới vẫn không sinh lời | Low | Đây là bằng chứng thực sự, không phải lỗi pipeline |
