# M8 — Báo Cáo Review Gap Lần 4 (Deep Dive Cuối Cùng)
> **Analyst:** ABI Deep Analyst + QA + ML Engineer + Security
> **Ngày:** 2026-06-22 07:44
> **Phạm vi:** Tích hợp đầu-cuối từ Train → Inference → Grading → DB

---

## 🔴 BUG P0 — Xác nhận: `save_all_signals_to_db()` XÓA M8 signals (Gap Round 3, đã xác nhận)

**Code thực tế** dòng 106–110 trong `ml_inference_runner.py`:
```python
db.query(ModelSignal).filter(
    ModelSignal.date == infer_date,
    ModelSignal.region == "MB",
    ModelSignal.status == "PENDING"
).delete()
```
→ Không filter theo `model_name` hay `tag`, xóa **toàn bộ** PENDING của ngày đó.

**Thứ tự thực thi hiện tại:**
```
Phase 4.8 → INSERT m8_consensus combos (PENDING) ✅
Phase 5   → DELETE tất cả PENDING của ngày → INSERT M1/M2 ❌
```

**Fix:** Di chuyển `run_m8_phase(...)` xuống DƯỚI `save_all_signals_to_db(...)` ở dòng 493–496:
```python
# ĐÚNG:
save_all_signals_to_db(proba_dict, m3_allocation, infer_date)  # Phase 5 trước
m8_results = run_m8_phase(df_infer, day_data_numbers, infer_date)  # M8 sau, sẽ không bị xóa
```

---

## 🔴 BUG P0 — Xác nhận: `_m8_load_model()` trả về `xgb.Booster`, không có `.predict_proba()`

`load_best_model()` trả về `xgb.Booster` (dòng 59–62):
```python
model = xgb.Booster()
model.load_model(best_file)
return model
```

`build_consensus_matrix()` gọi (dòng 96):
```python
proba = model.predict_proba(features)[:, 1]  # AttributeError!
```

**Fix:** Wrap Booster thành adapter tương thích sklearn:
```python
def _m8_load_model(name):
    booster = load_best_model(name.replace("m1_", "").replace("m2_", ""))
    if booster is None:
        return None
    class BoosterWrapper:
        def __init__(self, b): self._b = b
        def predict_proba(self, X):
            import xgboost as xgb, numpy as np
            dm = xgb.DMatrix(X)
            p = self._b.predict(dm)  # shape: (n,)
            return np.column_stack([1 - p, p])  # shape: (n, 2)
    return BoosterWrapper(booster)
```

---

## 🔴 BUG P0 — `run_infinite_loop()` crash khi Scheduler gọi không có `model_loader_fn`

Đã xác nhận dòng 255–256:
```python
if model_loader_fn is None:
    raise ValueError("M8 Trainer cần model_loader_fn...")
```

**Fix:** Cung cấp default loader tự động từ `load_best_model` trong `ml_inference_runner`:
```python
def run_infinite_loop(self, loops: int = 1, model_loader_fn=None):
    if model_loader_fn is None:
        # Default: dùng hàm load champion từ hệ thống
        from src.scripts.ml_inference_runner import load_best_model
        def model_loader_fn(name):
            booster = load_best_model(name)
            if booster is None: return None
            class _W:
                def __init__(self, b): self._b = b
                def predict_proba(self, X):
                    import xgboost as xgb, numpy as np
                    p = self._b.predict(xgb.DMatrix(X))
                    return np.column_stack([1-p, p])
            return _W(booster)
```
*Tuy nhiên cần cẩn thận circular import giữa trainer và inference runner. Giải pháp sạch hơn là tạo `src/utils/m8_model_loader.py` riêng.*

---

## 🔴 BUG P0 MỚI — `number_probas` index bị lệch: `day_data_numbers` ≠ số lượng rows của `day_data_X_m8`

**Trong `run_m8_phase()`** (dòng 447–454):
```python
day_data_X_m8 = X_m8[df_infer['date'] == infer_date]  # (n_rows_today, 9)
...
avg_probas = (match2_probas + top2_probas) / 2          # shape: (n_rows_today,)

number_probas = {int(num): float(prob) 
    for num, prob in zip(day_data_numbers, avg_probas)}
```

`day_data_numbers = df_infer[df_infer['date'] == infer_date]['number'].values`

**Vấn Top:** `day_data_X_m8` được slice từ `X_m8` theo **positional index của df_infer**, còn `day_data_numbers` được lấy từ `df_infer` gốc theo **boolean mask**. Nếu `df_infer` có index không liên tục (đã bị reset hay merge), hai mảng sẽ có thứ tự **khác nhau** → zip sai → số và xác suất bị hoán đổi nhau.

**Fix:** Đảm bảo reset_index hoặc dùng cùng một boolean mask:
```python
mask = df_infer['date'] == infer_date
day_data_X_m8 = X_m8[mask].reset_index(drop=True)
day_data_numbers = df_infer[mask]['number'].values
```

---

## 🔴 BUG P0 MỚI — `build_consensus_matrix()` yêu cầu `match_2_hits` và `is_top_2` trong df khi inference

**Trong `build_consensus_matrix()`** (dòng 82–88):
```python
required_targets = ["match_2_hits", "is_top_2"]
for col in required_targets:
    if col not in df_historical.columns:
        raise ValueError(...)
```

**Vấn Top:** Khi được gọi trong inference (`run_m8_phase`), `df_infer` được tạo bởi `FeatureEngineer.build_dataset(mode="inference")`. Với mode inference, cột `match_2_hits` và `is_top_2` có thể **là NaN hoặc không tồn tại** vì đó là label của ngày hôm nay chưa có kết quả.

Kết quả: `ValueError` crash ngay khi inference, dù train đã thành công.

**Fix:** Tách hàm build_consensus_matrix thành 2 variant: `build_features_only()` (chỉ cần X, dùng cho inference) và `build_training_set()` (cần cả X lẫn y, dùng cho train).

---

## 🟡 BUG P1 MỚI — `m8_combo_generator.py`: `combo4` không có trong `PAYOUT_CONFIG` của `module1_allocator`

**PAYOUT_CONFIG trong `module1_allocator.py`** (dòng 8–15):
```python
PAYOUT_CONFIG = {
    'match2': 3.6,
    'match3': 3.6,
    'top2': 99.0,
    'top3': 900.0,
    'combo2': 17.0,
    'combo3': 74.0   # ← KHÔNG có 'combo4'!
}
```

**Trong combo_generator** (dòng 76):
```python
payout_multiplier = PAYOUT_CONFIG.get(payout_key, 10.0 * length)
# Với combo4: payout_key = "combo4" → không có → fallback = 10.0 * 4 = 40.0
```

→ EV của combo4 được tính với payout giả định 40x thay vì thực tế (~250x Combo 4). **EV bị đánh giá thấp hơn thực tế** → combo4 sẽ không bao giờ được chọn dù có EV thực tốt.

**Fix:** Thêm `'combo4': 250.0` vào `module1_allocator.PAYOUT_CONFIG` hoặc cứng hóa trong `m8_combo_generator.py`.

---

## 🟡 BUG P1 MỚI — `GradingEngine` không nhận dạng `m8_consensus` → chấm điểm SAI loại

**Trong `evaluate_daily_predictions()`** (dòng 144–147):
```python
is_lo   = any(k in model_name for k in ["match_2", "match2", ...])
is_xien = any(k in model_name for k in ["combo_2", "combo_3", "combo2", "combo3", ...])
```

`model_name = "m8_consensus"` → **không khớp bất kỳ keyword nào** → rơi vào nhánh `else` (Top 2), dùng `top2_cost=1.0, top2_payout=67.0`.

Nhưng M8 lưu dữ liệu dưới dạng combo (Combo 2/3/4), không phải Top 2. **PnL bị tính sai hoàn toàn** → dữ liệu evolution về sau bị nhiễu.

**Fix:** Thêm rule nhận dạng M8 trong grading_engine:
```python
is_m8_combo = "m8_consensus" in model_name
```
Và xử lý tương tự `is_xien` với payout tương ứng từng combo_type trong JSON signal.

---

## 🟡 GAP MỚI — `M8_MIN_BETS` và `M8_MAX_DRAWDOWN` KHÔNG được sử dụng ở bất kỳ đâu

Tìm kiếm cả codebase: không có file nào import hoặc reference 2 hằng số này ngoài `m8_constants.py`.

Theo Plan: `M8_MIN_BETS = 50` dùng để validate "Số lệnh tối thiểu để backtest hợp lệ" và `M8_MAX_DRAWDOWN = 0.50` để bảo vệ vốn. Chúng **chưa được triển khai** vào bất kỳ logic nào.

**Hệ quả:** Quality Gate hiện tại chỉ dựa vào `avg_auc >= 0.52`, bỏ qua hoàn toàn điều kiện Drawdown. Một model có AUC 0.53 nhưng drawdown 80% vẫn được promote.

---

## 🟡 GAP MỚI — Integration test dùng 100 rows, ít hơn ngưỡng tối thiểu 90*2=180 rows

`GroupShuffleSplit` với `train_size=0.50` trên 100 rows và block 90 ngày:
- 100 ngày → chỉ có **2 blocks** (block 0: 0-89, block 1: 90-99)
- GroupShuffleSplit chia 1 block cho train, 1 block cho val
- Block 1 chỉ có 10 rows → `y_val` 10 rows
- `roc_auc_score` sẽ throw `ValueError: Only one class present in y_true` nếu ngẫu nhiên ra label đồng nhất

**Fix:** Tăng `n_days = 1000` trong integration test như trong kế hoạch gốc của Sprint 32.

---

## ✅ Tổng Kết Toàn Bộ Gaps (Across All Rounds)

| # | Bug/Gap | Severity | Status |
|---|---|---|---|
| 1 | Preflight missing | 🔴 P0 | ✅ Fixed Round 2 |
| 2 | M8_DB_TABLE missing | 🟡 P1 | ✅ Fixed Round 2 |
| 3 | _get_model_features no feature_columns | 🔴 P0 | ✅ Fixed Round 2 |
| 4 | Phase 4.8 not a function | 🟡 P1 | ✅ Fixed Round 2 |
| 5 | Integration test no asserts | 🟡 P1 | ✅ Fixed Round 2 |
| 6 | save_all_signals_to_db XÓA M8 | 🔴 P0 | ❌ Cần fix |
| 7 | _m8_load_model trả về Booster | 🔴 P0 | ❌ Cần fix |
| 8 | run_infinite_loop crash khi không có model_loader_fn | 🔴 P0 | ❌ Cần fix |
| 9 | number_probas index lệch | 🔴 P0 | ❌ Cần fix |
| 10 | build_consensus_matrix yêu cầu labels khi inference | 🔴 P0 | ❌ Cần fix |
| 11 | combo4 không có payout | 🟡 P1 | ❌ Cần fix |
| 12 | GradingEngine sai loại M8 → PnL sai | 🟡 P1 | ❌ Cần fix |
| 13 | M8_MIN_BETS và M8_MAX_DRAWDOWN chưa dùng | 🟡 P1 | ❌ Cần fix |
| 14 | Integration test 100 rows, dễ lỗi roc_auc | 🟡 P1 | ❌ Cần fix |
