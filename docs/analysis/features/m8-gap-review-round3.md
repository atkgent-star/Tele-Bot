# M8 — Báo Cáo Review Gap Lần 3 (Toàn Diện)
> **Analyst:** ABI Hội Đồng (BA + ML Engineer + Senior Dev + QA)
> **Ngày:** 2026-06-22 07:41
> **Phạm vi:** Tất cả 7 file M8 + tích hợp với hệ thống

---

## ✅ Trạng Thái Các Gap Đã Đóng Trước Đó

| Gap | Trạng thái | Ghi chú |
|---|---|---|
| GAP 1 — Missing `m8_preflight.py` | ✅ ĐÃ ĐÓNG | File đã được tạo với schema `"champions"` đúng thực tế |
| GAP 2 — Thiếu `M8_DB_TABLE` trong constants | ✅ ĐÃ ĐÓNG | Đã thêm vào `m8_constants.py` dòng 30 |
| GAP 4 — `_get_model_features()` không đọc feature_columns.json | ✅ ĐÃ ĐÓNG | Đã fix, đọc `models_champion/{id}.json` trước |
| GAP 6 — Phase 4.8 không có hàm độc lập `run_m8_phase()` | ✅ ĐÃ ĐÓNG | Hàm đã được tách ra |
| GAP 7 — Integration test thiếu `assert` | ✅ ĐÃ ĐÓNG | Đã bổ sung đầy đủ assert |

---

## 🔴 GAP MỚI 1 — `run_infinite_loop()` của M8 KHÔNG tương thích với `BaseStreamTrainer`

**Phân tích:**

`BaseStreamTrainer.run_infinite_loop()` (dòng 208–342) có chữ ký:
```python
def run_infinite_loop(self, loops: int = 1):
```
— Không nhận `model_loader_fn`.

`TrainerM8Consensus.run_infinite_loop()` (dòng 247) override bằng:
```python
def run_infinite_loop(self, loops: int = 1, model_loader_fn=None):
    if model_loader_fn is None:
        raise ValueError("M8 Trainer cần model_loader_fn...")
```

**Vấn Top Runtime:** Khi hệ thống Auto-Train gọi `trainer.run_infinite_loop(loops=3)` theo chuẩn MLOps V2 (không truyền `model_loader_fn`), M8 sẽ **raise ValueError và crash**. Bất kỳ Scheduler hay Script nào gọi trainer này theo cách chung (generic) đều thất bại.

**Fix cần thiết:** Cần cung cấp một default loader hoặc tự khởi tạo loader bên trong hàm khi `model_loader_fn is None`.

**Độ ưu tiên:** 🔴 CRITICAL

---

## 🔴 GAP MỚI 2 — `save_all_signals_to_db()` sẽ XÓA signals M8 ngay sau khi chèn

**Phân tích:**

Trong `ml_inference_runner.py`, dòng 495 gọi:
```python
save_all_signals_to_db(proba_dict, m3_allocation, infer_date)
```

Hàm này (dòng 102–...) bắt đầu bằng:
```python
db.query(ModelSignal).filter(
    ModelSignal.date == infer_date,
    ModelSignal.region == "MB",
    ModelSignal.status == "PENDING"
).delete()
```
→ **XÓA TẤT CẢ signals PENDING của ngày đó, bao gồm cả các combos M8 vừa được chèn vào DB ở Phase 4.8!**

Thứ tự thực thi hiện tại:
1. Phase 4.8: Insert combos M8 → DB ✅
2. Phase 5: `save_all_signals_to_db()` → **DELETE toàn bộ PENDING của ngày đó** → Insert M1/M2 ❌

**Kết quả:** Mọi tín hiệu M8 đã được tạo đều **bị xóa mà không có lỗi nào**, hệ thống chạy thành công nhưng không lưu được dữ liệu nào.

**Fix cần thiết:** Gọi `run_m8_phase()` SAU `save_all_signals_to_db()`, hoặc sửa `save_all_signals_to_db()` để bảo toàn signals có `tag = "[M8 - TOP-K CONSENSUS]"`.

**Độ ưu tiên:** 🔴 CRITICAL — Đây là bug âm thầm nghiêm trọng nhất.

---

## 🔴 GAP MỚI 3 — `_m8_load_model()` trong Phase 4.8 trả về `xgb.Booster`, nhưng `build_consensus_matrix()` cần object có `.predict_proba()`

**Phân tích:**

Trong `run_m8_phase()`:
```python
def _m8_load_model(name):
    return load_best_model(name.replace("m1_", "").replace("m2_", ""))
```

Hàm `load_best_model()` trả về `xgb.Booster` (gọi `model.load_model(path)` — là Booster native).

Nhưng trong `build_consensus_matrix()`:
```python
proba = model.predict_proba(features)[:, 1]
```

**`xgb.Booster` không có method `.predict_proba()`** — đó là method của `XGBClassifier` (sklearn wrapper). Khi chạy sẽ throw `AttributeError: 'Booster' object has no attribute 'predict_proba'`.

**Fix cần thiết:** Hoặc (a) convert Booster → DMatrix rồi `.predict()` để lấy raw probas, hoặc (b) tạo một wrapper tương thích sklearn trong `_m8_load_model`.

**Độ ưu tiên:** 🔴 CRITICAL — Code sẽ crash 100% khi chạy inference thực.

---

## 🟡 GAP MỚI 4 — `run_infinite_loop()` của M8 không lưu champion JSON theo chuẩn `models_champion/`

**Phân tích:**

`BaseStreamTrainer.run_infinite_loop()` khi promote model sẽ lưu thêm file JSON vào `models_champion/` (dòng 331):
```python
champion_json_path = f"models_champion/MB_{self.module_name}_{self.stream_name}_win_{holdout_pnl}.json"
self.model.get_booster().save_model(champion_json_path)
```

Nhưng `TrainerM8Consensus.run_infinite_loop()` chỉ lưu `.pkl` file qua `promote_if_qualified()` — **không lưu JSON vào `models_champion/`**.

**Hệ quả:** `_get_model_features()` và `load_best_model()` của hệ thống không thể tìm thấy model M8 trong `models_champion/`, làm vỡ chain lookup.

**Độ ưu tiên:** 🟡 MEDIUM — Ảnh hưởng Evolution sau nhiều vòng train.

---

## 🟡 GAP MỚI 5 — `m8_preflight.py` logic sai: Báo lỗi khi model ĐÃ tồn tại, không nên là blocker

**Phân tích:**

Preflight hiện tại coi `m8_consensus_latest.pkl` đã tồn tại là ERROR (dừng toàn bộ):
```python
if Path("cache/models/m8_consensus_latest.pkl").exists():
    errors.append("m8_consensus_latest.pkl đã tồn tại. Backup trước...")
```

Nhưng trong vận hành Production, `run_infinite_loop(loops=3)` liên tục re-train và **có thể chạy nhiều lần**. Chặn vì model đã tồn tại là sai behavior — `promote_if_qualified()` đã tự backup trước khi overwrite.

**Fix cần thiết:** Chuyển thành WARNING (in ra console) thay vì ERROR (append vào errors list), để Preflight không chặn tái train.

**Độ ưu tiên:** 🟡 MEDIUM

---

## ✅ Những gì hoàn toàn đúng, không cần sửa

| Nội dung | Đánh giá |
|---|---|
| `m8_constants.py` — Tất cả hằng số | ✅ ĐÚNG hoàn toàn |
| `m8_consensus_engineer.py` — Block ID, GroupShuffleSplit | ✅ ĐÚNG |
| `trainer_m8_consensus.py` — Quality Gate, AUC logic | ✅ ĐÚNG |
| `m8_combo_generator.py` — EV sort, budget cap | ✅ ĐÚNG |
| ModelSignal ORM — cột `tag` đã có | ✅ ĐÚNG (dòng 121) |
| Integration test — asserts đã được thêm | ✅ ĐÚNG sau khi fix |

---

## 🛠️ Action Items Cần Fix Ngay

| # | Gap | File cần sửa | Mức độ |
|---|---|---|---|
| **1** | `run_infinite_loop` crash khi không có `model_loader_fn` | `trainer_m8_consensus.py` | 🔴 P0 |
| **2** | `save_all_signals_to_db()` xóa M8 signals sau khi chèn | `ml_inference_runner.py` | 🔴 P0 |
| **3** | `_m8_load_model` trả về `Booster`, không có `.predict_proba()` | `ml_inference_runner.py` | 🔴 P0 |
| **4** | M8 trainer không lưu champion JSON vào `models_champion/` | `trainer_m8_consensus.py` | 🟡 P1 |
| **5** | Preflight chặn re-train khi model đã tồn tại | `m8_preflight.py` | 🟡 P1 |
