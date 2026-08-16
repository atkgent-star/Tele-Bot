# M8 Top-K Consensus — Deep Gap Analysis
<!-- Metadata -->
> **Mục tiêu:** Đối chiếu từng dòng code thực tế với Sprint 32 Execution Plan
> **Ngày phân tích:** 2026-06-22
> **Người phân tích:** ABI Architect + Deep Analyst
> **Nguồn:** `Sprint 32_ m8-execution-plan.md` (1031 dòng)

---

## 📊 Tổng Quan Kết Quả

| Module | File | Tuân thủ Plan | Gaps |
|---|---|---|---|
| Task 0 | `src/config/m8_constants.py` | 95% | 1 gap nhỏ |
| Task 1 | `src/strategy/m8_consensus_engineer.py` | 85% | 2 gaps quan trọng |
| Task 2 | `src/strategy/trainers/trainer_m8_consensus.py` | 90% | 1 gap kỹ thuật, 1 gap import |
| Task 3 | `src/strategy/m8_combo_generator.py` | 80% | **1 gap nghiêm trọng** |
| Task 4 | `src/scripts/ml_inference_runner.py` (Phase 4.8) | 70% | **2 gaps nghiêm trọng** |
| Task 5 | DB Schema | 90% | 1 gap |
| Task 6 | `scripts/m8_integration_test.py` | 70% | **3 gaps nghiêm trọng** |
| Pre-flight | `scripts/m8_preflight.py` | 0% | **MISSING hoàn toàn** |

---

## 🔴 GAP 1 — MISSING: `scripts/m8_preflight.py` (NGHIÊM TRỌNG)

**Plan yêu cầu** (dòng 58-109): Tạo script pre-flight kiểm tra toàn bộ điều kiện trước khi chạy M8.

**Thực tế:** File này **không tồn tại**. Không có bất kỳ dòng code nào ở `scripts/m8_preflight.py`.

**Hệ quả:** Khi `run_infinite_loop()` được gọi mà `holdout_results.json` thiếu key `m2`/`t2`, hoặc schema sai → sẽ crash âm thầm không rõ nguyên nhân.

**Độ ưu tiên:** 🔴 CRITICAL — Phải tạo trước khi vận hành thực.

---

## 🔴 GAP 2 — `m8_constants.py`: Thiếu hằng số `M8_DB_TABLE`

**Plan yêu cầu** (dòng 46): `M8_DB_TABLE: str = "table_model_signals"`

**Thực tế:** File `src/config/m8_constants.py` (31 dòng) — **không có `M8_DB_TABLE`**.

**Hệ quả:** `ml_inference_runner.py` (Phase 4.8) trong plan gốc import `M8_DB_TABLE` từ constants. Code hiện tại hardcode table name trong Phase 4.8, nhưng nếu có code khác theo plan dùng `M8_DB_TABLE` sẽ bị `ImportError`.

**Độ ưu tiên:** 🟡 MEDIUM

---

## 🔴 GAP 3 — `m8_consensus_engineer.py`: `get_champions()` sai Schema JSON

**Plan yêu cầu** (dòng 140-189): 
```python
# Plan dùng key "m2" và "t2" để truy cập holdout_results.json:
if stream_type not in valid_streams:  # {"m2", "t2"}
...
entries = data["m2"]  # hoặc data["t2"]
```
Tức là cấu trúc JSON = `{"m2": [...], "t2": [...]}`

**Thực tế code** (dòng 38-43):
```python
if "champions" not in data:
    raise KeyError(...)
target_stream = "match2" if stream_type == "m2" else "top2"
entries = [e for e in data["champions"] if e.get("stream_type") == target_stream]
```
Tức là cấu trúc JSON = `{"champions": [{"stream_type": "match2", ...}, ...]}`

**Vấn Top:** Hai schema JSON hoàn toàn khác nhau. Nếu hệ thống sinh `holdout_results.json` theo format cũ của plan (`{"m2": [...], "t2": [...]}`), thì code mới sẽ throw `KeyError: 'champions'`. Nếu hệ thống sinh theo format mới thì plan gốc bị lỗi.

**Câu hỏi mở:** `holdout_results.json` thực tế của hệ thống có key `"champions"` hay `"m2"`/`"t2"`?

**Độ ưu tiên:** 🔴 CRITICAL — Phải xác minh schema thực tế.

---

## 🔴 GAP 4 — `m8_consensus_engineer.py`: `_get_model_features()` Sai Thiết Kế

**Plan yêu cầu** (dòng 278-290):
```python
def _get_model_features(df, model_id):
    feature_meta_path = Path("models") / model_id / "feature_columns.json"
    if feature_meta_path.exists():
        feature_cols = json.loads(feature_meta_path.read_text())
        available = [c for c in feature_cols if c in df.columns]
        return df[available].fillna(0)
    # Fallback: numeric columns
    return df.select_dtypes(include=[np.number]).fillna(0)
```
→ Ưu tiên đọc `feature_columns.json` của từng model để đảm bảo **cùng feature space với lúc train**.

**Thực tế code** (dòng 138-146):
```python
def _get_model_features(df, model_id):
    exclude_cols = ["date", "result", "match_2_hits", ...]
    available = [c for c in df.columns if c not in exclude_cols]
    return df[available].select_dtypes(include=[np.number]).fillna(0)
```
→ Bỏ hoàn toàn việc đọc `feature_columns.json`. Dùng tất cả cột số còn lại.

**Hệ quả nghiêm trọng:** Khi gọi `model.predict_proba(features)` với feature space **sai so với lúc train**, XGBoost sẽ throw `ValueError: feature_names mismatch`. Đây là một nguồn lỗi **Data Leakage tiềm ẩn** vì model có thể nhận vào các cột không có ý nghĩa.

**Độ ưu tiên:** 🔴 CRITICAL

---

## 🔴 GAP 5 — `m8_combo_generator.py`: Import PAYOUT_CONFIG Sai Nguồn

**Plan yêu cầu** (dòng 702-710):
```python
from src.config.payout_config import PAYOUT_CONFIG
# Dùng: PAYOUT_CONFIG.get(f"combo{length}", {}).get("win", ...) 
#        PAYOUT_CONFIG.get(f"combo{length}", {}).get("cost", ...)
```
Tức là `PAYOUT_CONFIG` có cấu trúc dict lồng nhau: `{"combo2": {"win": 17, "cost": 1}, ...}`

**Thực tế code** (dòng 17, 76):
```python
from src.strategy.module1_allocator import PAYOUT_CONFIG  # fallback
# PAYOUT_CONFIG thực = {'combo2': 17.0, 'combo3': 74.0, ...}  # dict phẳng
payout_multiplier = PAYOUT_CONFIG.get(payout_key, 10.0 * length)
# => dùng trực tiếp số float, không có .get("win")
```

**Hệ quả:** Module `src.config.payout_config` **không tồn tại trong hệ thống** (kiểm tra grep không thấy). Code đang dùng `module1_allocator.PAYOUT_CONFIG` là dict phẳng `{key: float}` — **thực ra là đúng** vì đó là format hiện tại của hệ thống. Tuy nhiên cách tính EV bị sai so với plan:

- **Plan:** `win = PAYOUT_CONFIG["combo2"]["win"]` → lấy từ dict lồng
- **Code:** `win = PAYOUT_CONFIG.get("combo2") - 1.0` → lấy từ dict phẳng, trừ đi 1 làm cost

Kết quả EV tính được khác nhau. Ảnh hưởng đến ranking combo cuối cùng.

**Độ ưu tiên:** 🟡 MEDIUM (logic vẫn chạy được nhưng EV khác plan)

---

## 🔴 GAP 6 — Phase 4.8 trong `ml_inference_runner.py`: Sai Thiết Kế Hoàn Toàn

**Plan yêu cầu** (dòng 748-853): Tách thành một hàm độc lập `run_m8_phase(current_consensus_features, db_session)` với chữ ký rõ ràng, và được **gọi từ bên ngoài** với `current_consensus_features` là DataFrame của ngày hiện tại đã được build sẵn qua `build_consensus_matrix()`.

**Thực tế code** trong `ml_inference_runner.py` (Phase 4.8):
```python
# Inline code — không có hàm run_m8_phase()
# Tự build lại consensus từ đầu:
X_m8, _ = build_consensus_matrix(df_infer, champ_m2, champ_t2, _m8_load_model)
day_data_X_m8 = X_m8[df_infer['date'] == infer_date]
```

**Hai vấn đề:**
1. **Không có hàm `run_m8_phase()`** — vi phạm cấu trúc plan yêu cầu (DoD: "Block `PHASE 4.8` xuất hiện trong file" ✅ nhưng "là hàm độc lập" ❌)
2. **Gọi `build_consensus_matrix()` nhưng không load đủ 5 champions thực sự** — hàm `_m8_load_model` trong Phase 4.8 dùng `load_best_model(name.replace("m1_", ""))` là logic fallback không chắc chắn load đúng model đã train.

**Độ ưu tiên:** 🟡 MEDIUM (Functional nhưng không theo đúng contract của Plan)

---

## 🔴 GAP 7 — `m8_integration_test.py`: Không Tuân Thủ Cấu Trúc Plan

**Plan yêu cầu** (dòng 882-981): Test script chuẩn theo format của Plan với:
- Hàm `create_mock_holdout_results()` dùng schema `{"m2": [...], "t2": [...]}`
- Assert cứng: `assert X.shape[1] == 9`
- Assert: `assert len(combos) <= 10`
- Assert: `assert 2 <= len(c["numbers"]) <= 4`
- Output cuối: `[M8 INTEGRATION TEST] ALL PASS ✓`

**Thực tế code** (88 dòng):
- Dùng schema `{"champions": [...]}` — **lệch plan** (xem Gap 3)
- **Không có bất kỳ `assert` nào** — chỉ in ra kết quả
- **Thiếu step kiểm tra `X.shape[1] == 9`**
- Output cuối: `"🎉 M8 Integration Test passed!"` — khác plan

**Hệ quả:** Test script hiện tại không phát hiện được lỗi số cột feature sai, hay lỗi combo vượt budget.

**Độ ưu tiên:** 🟡 MEDIUM

---

## 🟡 GAP 8 — `trainer_m8_consensus.py`: Import Path Sai So Với Plan

**Plan yêu cầu** (dòng 357):
```python
from src.trainers.base_stream_trainer import BaseStreamTrainer
```

**Thực tế code** (dòng 19):
```python
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
```

**Đánh giá:** Code thực tế **ĐÚNG** với cấu trúc thư mục dự án. Plan viết sai path. Đây là plan bị lỗi, không phải code bị lỗi. ✅ Đánh dấu là Gap của Plan, không phải của Code.

---

## 🟢 Những Gì Đúng Hoàn Toàn

| Nội dung | Đánh giá |
|---|---|
| Kế thừa `BaseStreamTrainer` với `stream_name="consensus", module_name="m8"` | ✅ PASS |
| GroupShuffleSplit 50/50 + Assert no overlap | ✅ PASS |
| `MultiOutputClassifier` + xóa `early_stopping_rounds` (lỗi thư viện) | ✅ PASS (đúng hướng xử lý) |
| AUC Quality Gate (`avg_auc >= M8_MIN_AUC`) | ✅ PASS |
| Backup model cũ trước promote | ✅ PASS |
| Metadata `.meta.json` kèm model | ✅ PASS |
| Budget cap combo = 10/ngày | ✅ PASS |
| EV sort giảm dần trước khi cắt budget | ✅ PASS |
| DB Schema: cột `tag` trong `ModelSignal` | ✅ PASS |

---

## 📋 Action Items Cần Sửa Ngay

| # | File | Mô tả Gap | Mức độ |
|---|---|---|---|
| 1 | `scripts/m8_preflight.py` | **MISSING** — Tạo mới theo plan | 🔴 P0 |
| 2 | `src/config/m8_constants.py` | Thêm `M8_DB_TABLE = "table_model_signals"` | 🟡 P1 |
| 3 | `src/strategy/m8_consensus_engineer.py` | Xác minh schema `holdout_results.json` thực tế, điều chỉnh `get_champions()` | 🔴 P0 |
| 4 | `src/strategy/m8_consensus_engineer.py` | Fix `_get_model_features()` để đọc `feature_columns.json` theo plan | 🔴 P0 |
| 5 | `scripts/m8_integration_test.py` | Thêm `assert` theo DoD plan, sửa mock JSON schema | 🟡 P1 |
| 6 | `src/scripts/ml_inference_runner.py` | Tách Phase 4.8 thành hàm `run_m8_phase()` độc lập | 🟡 P1 |
