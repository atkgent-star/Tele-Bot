# Sprint 37 — CPU/RAM Hotfix Plan: Full Train Pipeline

> **Metadata**
> - **Sprint Goal:** Loại bỏ hiện tượng CPU 100% và OOM crash mỗi khi chạy Full Train pipeline
> - **Priority:** P0 — Critical Infrastructure
> - **Estimation:** S (1-2 ngày)
> - **Files bị ảnh hưởng:** `src/strategy/trainers/base_stream_trainer.py`, `src/scripts/train_all_streams.py`
> - **Refs:** `.brain` → learnings[CPU 100%], decisions[CPU Governor]
> - **Status:** 📋 PLANNED — Chờ implement

---

## 1. Root Cause Analysis (RCA)

### RC-1 — `pd.get_dummies()` gây Dimensionality Explosion → RAM tràn 🔴 Critical

**File:** `src/strategy/trainers/base_stream_trainer.py`, dòng 94

**Vấn Top:** Hàm `prepare_data()` gọi `pd.get_dummies(X)` lên toàn bộ feature matrix trước mỗi lần train. Các cột Huyền học (`bazi_day_stem`, `qimen_duty_star`, Can Chi, Tử Vi...) là categorical string. Khi qua `get_dummies`, mỗi giá trị duy nhất trở thành 1 cột binary riêng. Với dữ liệu 10 năm và hàng chục loại Can Chi, ma trận cột phình lên **10x-30x** kích thước gốc, dễ dàng chiếm 8-35GB RAM.

**Evidence:**
```python
# Dòng 94 — Thủ phạm chính:
X = pd.get_dummies(X).astype(float)
```

**Fix:** Thay bằng `pd.factorize()` (Label Encoding) cho tất cả cột `object`/`category`. XGBoost xử lý integer native, không cần one-hot.

---

### RC-2 — XGBoost `n_jobs` vẫn có thể bùng nổ CPU threads 🔴 Critical

**File:** `src/strategy/trainers/base_stream_trainer.py`, dòng 143-147

**Vấn Top:** Logic tính `safe_n_jobs`:
```python
cpu_cores = os.cpu_count() or 4
safe_n_jobs = max(1, min(4, cpu_cores // 3))
```
Trên máy 6-8 core, `safe_n_jobs = 2`. Nhưng XGBoost C++ core (OpenMP) còn spawn thêm internal threads. Thực tế load lên tới `n_jobs * 2` luồng vật lý. Nếu `CONCURRENT_PROCESSES = 1` trong orchestrator nhưng trainer chạy 2-4 luồng OpenMP, CPU vẫn đẩy lên 70-100%.

**Fix:** Ép cứng `nthread` của XGBoost qua param `nthread=2` (khác với `n_jobs` - `nthread` trực tiếp giới hạn OpenMP threads). Đồng thời set biến môi trường `OMP_NUM_THREADS=2` trước khi spawn subprocess.

---

### RC-3 — Optuna SQLite storage gây Memory không được giải phóng giữa các fold 🟠 High

**File:** `src/strategy/trainers/base_stream_trainer.py`, dòng 566, 601-621

**Vấn Top:** Mỗi fold tạo 1 `study = optuna.create_study(storage="sqlite:///...")`. Optuna giữ toàn bộ trial history trong RAM (SQLAlchemy session cache). Sau 5 folds với 50 trials/fold = 250 XGBoost objects đang ngồi trong RAM, không bao giờ được giải phóng trong suốt vòng lặp.

**Fix:** Gọi `del study` + `gc.collect()` cuối mỗi fold. Thêm `optuna.storages._CachedStorage._cache.clear()` để flush SQLAlchemy session cache.

---

### RC-4 — Không có memory cleanup sau mỗi WFO fold 🟠 High

**File:** `src/strategy/trainers/base_stream_trainer.py`, toàn vòng lặp `for fold in folds`

**Vấn Top:** Sau mỗi fold, các biến lớn như `X_tr`, `y_tr`, `X_inner_val`, `df_train`, `df_val` không được `del` + `gc.collect()`. Python GC không kịp thu hồi các mảng NumPy lớn nếu vẫn còn reference nào đó trỏ tới chúng.

**Fix:** Thêm explicit cleanup block cuối mỗi fold iteration.

---

## 2. Fix Plan — Chi Tiết Từng Task

### Task 1 — Thay `get_dummies` bằng Label Encoding trong `prepare_data()` [P0]

**File:** `src/strategy/trainers/base_stream_trainer.py`
**Dòng target:** 84-98 (`prepare_data()`)
**Effort:** S (30 phút)

**Before:**
```python
X = pd.get_dummies(X).astype(float)
```

**After:**
```python
# Label Encoding thay vì One-Hot: Tiết kiệm RAM 10x-30x
# pd.factorize() trả về integer ID cho mỗi string category, XGBoost xử lý native
for col in X.select_dtypes(include=['object', 'category']).columns:
    X[col], _ = pd.factorize(X[col])
X = X.astype(float)
```

**Acceptance Criteria:**
- [x] AC-1: `prepare_data()` không còn gọi `pd.get_dummies()` ở bất kỳ nhánh nào
- [x] AC-2: Số lượng cột sau `prepare_data()` bằng với số cột input (không bị nhân lên)
- [x] AC-3: XGBoost train không crash với kiểu dữ liệu integer
- [x] AC-4: Inference `predict_proba()` cũng phải dùng cùng logic Label Encoding (không thể dùng get_dummies ở train mà factorize ở inference)

**Lưu ý quan trọng:** Phải lưu `factorize_maps` (dict mapping string → int) ra file JSON cùng với champion model để đảm bảo Inference dùng đúng mapping. Nếu train: `Giáp=0, Ất=1` thì inference cũng phải map như vậy.

---

### Task 2 — Giới hạn OpenMP threads bằng `nthread` + `OMP_NUM_THREADS` [P0]

**File 1:** `src/strategy/trainers/base_stream_trainer.py`, `train()` dòng 149-155
**File 2:** `src/scripts/train_all_streams.py`, `main()` dòng 103

**Effort:** S (20 phút)

**File 1 — base_stream_trainer.py:**

**Before:**
```python
base_params = {
    'n_estimators': 200,
    'scale_pos_weight': spw,
    'eval_metric': 'aucpr',
    'random_state': 42 + loop_id,
    'n_jobs': safe_n_jobs
}
```

**After:**
```python
base_params = {
    'n_estimators': 200,
    'scale_pos_weight': spw,
    'eval_metric': 'aucpr',
    'random_state': 42 + loop_id,
    'n_jobs': safe_n_jobs,     # Giữ nguyên
    'nthread': safe_n_jobs,    # THÊM: Giới hạn trực tiếp OpenMP C++ threads
}
```

**File 2 — train_all_streams.py:**

**Before:**
```python
p = subprocess.Popen(task_info['cmd'], creationflags=creationflags)
```

**After:**
```python
# Inject biến môi trường để ép OpenMP giới hạn threads toàn process
env = os.environ.copy()
env["OMP_NUM_THREADS"] = "2"      # Giới hạn OpenMP (XGBoost, NumPy, Scikit-learn)
env["MKL_NUM_THREADS"] = "2"      # Giới hạn Intel MKL (thường đi kèm numpy)
env["DINHSO_MAX_THREADS"] = "2"   # Biến nội bộ cho base_stream_trainer
p = subprocess.Popen(task_info['cmd'], creationflags=creationflags, env=env)
```

**Acceptance Criteria:**
- [x] AC-1: Sau khi patch, CPU usage khi train 1 model không vượt quá 50% trên máy 6-core
- [x] AC-2: `psutil.cpu_percent(interval=5)` đọc < 60% trong lúc train chạy nền
- [x] AC-3: `OMP_NUM_THREADS` được set trước khi spawn subprocess (kiểm tra qua `env` dict)

---

### Task 3 — Giải phóng RAM Optuna sau mỗi fold [P1]

**File:** `src/strategy/trainers/base_stream_trainer.py`
**Dòng target:** sau dòng 625 (sau `best_gene = study.best_params`)
**Effort:** S (15 phút)

**Before:** (không có cleanup)
```python
best_gene = study.best_params
logger.info(f"  Best gene: {best_gene} | Inner PnL: {study.best_value:.0f}")
```

**After:**
```python
best_gene = study.best_params
_best_value = study.best_value
logger.info(f"  Best gene: {best_gene} | Inner PnL: {_best_value:.0f}")

# === MEMORY CLEANUP sau mỗi Optuna fold ===
del study          # Giải phóng SQLAlchemy session cache + trial objects
import gc
gc.collect()       # Ép Python GC thu hồi XGBoost C++ buffers
```

**Acceptance Criteria:**
- [x] AC-1: Không có `NameError` khi dùng `best_gene` sau khi `del study`
- [x] AC-2: RAM usage (đọc bằng `psutil.Process().memory_info().rss`) không tăng liên tục qua 5 fold

---

### Task 4 — Explicit cleanup cuối mỗi WFO fold iteration [P1]

**File:** `src/strategy/trainers/base_stream_trainer.py`
**Dòng target:** Cuối block `for fold in folds`, sau dòng OOS evaluate
**Effort:** S (15 phút)

**After (thêm vào cuối mỗi iteration):**
```python
# === WFO FOLD CLEANUP: Giải phóng RAM trước khi bước sang fold tiếp theo ===
try:
    del df_train, df_val, X_tr, y_tr, X_inner_val, y_inner_val
    del X_val, y_val_raw, val_preds
except NameError:
    pass  # Bỏ qua nếu biến chưa được tạo (fold bị skip do exception)
import gc
gc.collect()
logger.info(f"[WFO] Fold {fold.fold_id} cleanup done. RAM freed.")
```

**Acceptance Criteria:**
- [x] AC-1: Log xuất hiện dòng `[WFO] Fold X cleanup done` sau mỗi fold
- [x] AC-2: RAM usage giữa 2 fold liên tiếp không tăng quá 500MB

---

### Task 5 — Lưu `factorize_maps` cùng Champion model [P0 — Blocker cho Inference]

**File:** `src/strategy/trainers/base_stream_trainer.py`, `_save_champion_with_audit()` và `predict_proba()`
**Effort:** M (1-2 giờ)

**Vấn Top:** Sau khi chuyển sang Label Encoding, nếu không lưu mapping dict, Inference sẽ tạo ra mapping khác với Training → sai hoàn toàn kết quả dự báo.

**Giải pháp:**

Trong `prepare_data()`, trả về thêm `encode_maps`:
```python
def prepare_data(self, df, target_col, return_maps=False):
    ...
    encode_maps = {}
    for col in X.select_dtypes(include=['object', 'category']).columns:
        codes, uniques = pd.factorize(X[col])
        X[col] = codes
        encode_maps[col] = {val: idx for idx, val in enumerate(uniques)}
    X = X.astype(float)
    ...
    if return_maps:
        return X, y, encode_maps
    return X, y
```

Trong `_save_champion_with_audit()`, lưu `encode_maps` ra JSON:
```python
with open(f"{base}_encode_maps.json", "w") as f:
    json.dump(encode_maps, f, ensure_ascii=False, indent=2)
```

Trong `predict_proba()`, load và áp dụng maps:
```python
# Load encode_maps từ file nếu tồn tại
maps_path = champion_path.replace(".json", "_encode_maps.json")
if os.path.exists(maps_path):
    with open(maps_path) as f:
        encode_maps = json.load(f)
    for col, mapping in encode_maps.items():
        if col in X_infer.columns:
            X_infer[col] = X_infer[col].map(mapping).fillna(-1).astype(int)
```

**Acceptance Criteria:**
- [x] AC-1: File `*_encode_maps.json` được tạo cùng với mỗi Champion JSON
- [x] AC-2: `predict_proba()` trên dữ liệu mới cho ra kết quả có nghĩa (không phải toàn `0.5`)
- [x] AC-3: Unit test: train trên 100 dòng, encode_maps khớp với mapping thực tế

---

## 3. Thứ Tự Thực Hiện (Implementation Order)

```
Task 2 (OMP_NUM_THREADS) → Task 1 (Label Encoding) → Task 5 (factorize_maps) → Task 3 (Optuna cleanup) → Task 4 (WFO cleanup)
```

**Lý do thứ tự:**
- Task 2 là fix nhanh nhất, không cần thay đổi logic → deploy ngay để hạ CPU
- Task 1 + Task 5 phải làm song song vì Label Encoding phá vỡ Inference nếu không có Maps
- Task 3, 4 là polish thêm, giúp ổn định RAM trong long-running sessions

---

## 4. Test Plan

| Test | Command | Expected |
|---|---|---|
| CPU Monitor | `psutil.cpu_percent(interval=30)` trong khi train chạy | < 60% |
| RAM Monitor | `psutil.Process().memory_info().rss / 1e9` mỗi fold | Không tăng quá 500MB/fold |
| Smoke test | Train 1 stream ngắn (top2, 5 folds, 10 trials) | Hoàn thành không crash |
| Inference test | `predict_proba()` sau khi lưu champion | Kết quả hợp lý (không phải 0.0 hoặc 1.0 toàn bộ) |

---

## 5. Files Cần Sửa

| File | Task | Loại thay đổi |
|---|---|---|
| `src/strategy/trainers/base_stream_trainer.py` | T1, T2, T3, T4, T5 | Multi-point edit |
| `src/scripts/train_all_streams.py` | T2 | Single-point edit |

---

## 6. Rủi ro & Biện pháp

| Rủi ro | Khả năng | Biện pháp |
|---|---|---|
| Label Encoding phá vỡ Inference cũ (không có encode_maps) | Cao | Champion cũ vẫn hoạt động bình thường (dùng get_dummies). Chỉ champion mới sau fix mới dùng Label Encoding. |
| `nthread` param không được XGBoost version cũ hỗ trợ | Thấp | Bọc trong try/except, fallback về `n_jobs` |
| `del study` trước khi đọc `best_gene` | Không | Đã lưu `best_gene` vào biến Python trước khi `del` |

---

## 7. Zombie Process — Phân Tích Bổ Sung 🧟

> Đây là **vấn đề tồn tại song song** với CPU/RAM. Một tiến trình có thể "ngừng" (bị terminate) nhưng **không thực sự chết**, tiếp tục chiếm RAM ngầm dưới dạng Orphan/Zombie Process.

### ZB-1 — `p.terminate()` không cascade kill cây tiến trình con 🔴 Critical

**Files bị ảnh hưởng (2 điểm):**
- `src/dinhso_engine.py` dòng 607 — Lifespan shutdown
- `src/dinhso_engine.py` dòng 262 — Round-Robin time-slot rollover

**Cơ chế sinh Zombie:**

```
train_all_streams.py (PID 13388 — Python Launcher, nhẹ ~5MB)
    └─ subprocess.Popen(trainer_match2.py)
           └─ trainer_match2.py (PID 12256 — Python, nặng ~7.9GB XGBoost)
                  └─ [OpenMP threads × 4] (C++ threads, không có PID riêng)
```

Khi `p.terminate()` được gọi với `p = PID 13388`:
- Windows gửi SIGTERM **chỉ đến PID 13388**
- PID 13388 tắt (launcher nhẹ, chết ngay)
- **PID 12256 vẫn sống** — không nhận được signal — tiếp tục nhai 7.9GB RAM
- PID 12256 trở thành **Orphan Process** (tiến trình mồ côi)

**Bằng chứng trong code:**
```python
# dinhso_engine.py dòng 604-609 — LIFESPAN SHUTDOWN (STILL BUGGY):
for p in RUNNING_PROCESSES:
    if p and p.poll() is None:
        try:
            p.terminate()  # ← Chỉ kill launcher. XGBoost trainer con = ZOMBIE
        except Exception:
            pass

# dinhso_engine.py dòng 261-264 — ROUND-ROBIN TIME ROLLOVER (STILL BUGGY):
try:
    RR_CURRENT_PROCESS.terminate()  # ← Cùng vấn đề
except Exception as e:
    logger.warning(...)
```

**Fix — Task ZB-1:** Thay toàn bộ `p.terminate()` bằng `taskkill /F /T /PID` (Windows):

```python
def _force_kill_process_tree(p: subprocess.Popen, label: str = ""):
    """
    Kill toàn bộ cây tiến trình con (cascade kill).
    Dùng taskkill /F /T trên Windows để không để lại Orphan Process.
    (Kill entire process tree. Use taskkill /F /T on Windows to prevent orphans.)
    """
    if p is None or p.poll() is not None:
        return  # Đã chết rồi, bỏ qua
    pid = p.pid
    try:
        if os.name == 'nt':
            # /F = Force kill, /T = Tree (bao gồm toàn bộ tiến trình con)
            result = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True, timeout=10
            )
            logger.info(f"[Kill] taskkill /F /T /PID {pid} ({label}) → rc={result.returncode}")
        else:
            # Linux/macOS: kill toàn bộ process group
            import signal
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except subprocess.TimeoutExpired:
        logger.warning(f"[Kill] taskkill timeout cho PID {pid}. Process có thể vẫn còn sống.")
    except Exception as e:
        logger.warning(f"[Kill] Không thể kill PID {pid} ({label}): {e}")
```

**2 nơi cần thay thế:**

```python
# TRƯỚC (2 điểm):
p.terminate()

# SAU (2 điểm — dùng hàm mới):
_force_kill_process_tree(p, label=model_id)
```

---

### ZB-2 — Trainer bị HUNG (treo vô thời hạn) không có timeout 🟠 High

**File:** `src/dinhso_engine.py`, Round-Robin dispatcher

**Vấn Top:** Nếu một trainer subprocess bị treo vĩnh viễn (ví dụ: XGBoost deadlock trên Windows do OpenMP + Python GIL conflict), `p.poll()` trả về `None` mãi mãi. Round-Robin sẽ đợi đúng `TIME_PER_MODEL_MINUTES` rồi terminate. **Nhưng nếu terminate cũng treo** (vì process đang bị lock), orchestrator bị block tại `p.terminate()` và toàn bộ scheduler dừng lại.

**Fix — Task ZB-2:** Thêm `wait()` timeout sau khi terminate:

```python
# Trong Round-Robin sau khi gọi _force_kill_process_tree():
try:
    _force_kill_process_tree(RR_CURRENT_PROCESS, label=current_model)
    # Chờ tối đa 15 giây để process thực sự chết
    try:
        RR_CURRENT_PROCESS.wait(timeout=15)
    except subprocess.TimeoutExpired:
        logger.error(
            f"[Round-Robin] Process PID={RR_CURRENT_PROCESS.pid} vẫn không chết sau 15s! "
            f"Đánh dấu là HUNG và bỏ qua. Cần khởi động lại engine."
        )
        # Không raise — tiếp tục chuyển slot để không làm sập scheduler
except Exception as e:
    logger.warning(f"[Round-Robin] Kill exception (ignored): {e}")
finally:
    RR_CURRENT_PROCESS = None
    RR_CURRENT_START_TIME = None
```

---

### ZB-3 — `RUNNING_PROCESSES` list tích lũy dead processes theo giờ 🟡 Medium

**File:** `src/dinhso_engine.py` dòng 358

**Thực trạng:** Code hiện tại đã có fix partial:
```python
# Dòng 358 — Fix B2 đã được implement:
RUNNING_PROCESSES[:] = [p for p in RUNNING_PROCESSES if p.poll() is None]
```

**Tuy nhiên vẫn còn rủi ro:** Nếu có Orphan Process (ZB-1), `p.poll()` có thể trả về `None` mãi mãi → list vẫn tích lũy, chỉ là process đã không còn được quản lý. Cần kết hợp với `psutil` để double-check process còn thực sự tồn tại trong OS:

```python
import psutil as _psutil

def _is_process_alive(p: subprocess.Popen) -> bool:
    """Double-check với psutil để phát hiện Orphan/Ghost process."""
    if p.poll() is not None:
        return False  # Python đã biết nó chết
    try:
        proc = _psutil.Process(p.pid)
        # Trạng thái 'zombie' = đã chết nhưng chưa được harvest
        return proc.status() not in (_psutil.STATUS_ZOMBIE, _psutil.STATUS_DEAD)
    except _psutil.NoSuchProcess:
        return False  # Không tồn tại trong OS

# Thay thế dòng 358:
RUNNING_PROCESSES[:] = [p for p in RUNNING_PROCESSES if _is_process_alive(p)]
```

---

## 8. ML Efficiency Improvements — Giảm Tài Nguyên Mà Không Mất Chất Lượng 🚀

> Các cải tiến dưới đây giúp pipeline train **nhanh hơn 2-4x** và **dùng ít RAM hơn 40-60%** mà không ảnh hưởng đến chất lượng Champion Model.

### ML-1 — Bật Early Stopping trong XGBoost (Giảm 30-50% thời gian train) 🟢

**File:** `src/strategy/trainers/base_stream_trainer.py`, `train()` dòng 175-178

**Vấn Top hiện tại:** Code đang train cứng `n_estimators=200` cây cho mọi model, kể cả những model đạt điểm tối ưu ở cây thứ 80. Lãng phí 120 cây vô ích.

**Fix:**

```python
# Trong train(), thêm early_stopping_rounds vào fit_params:
fit_params = {
    'eval_set': [(X_val, y_val)],
    'verbose': False,
    'early_stopping_rounds': 20,  # THÊM: Dừng nếu 20 cây liên tiếp không cải thiện
}
```

**Kết quả kỳ vọng:**
- [x] Model đạt peak ở cây 60-80: Dừng sớm, **tiết kiệm 40-60% thời gian**
- [x] Model thực sự cần 200 cây: Vẫn chạy đủ, không ảnh hưởng chất lượng
- [x] RAM tương ứng giảm theo (ít cây = ít bộ nhớ booster)

> ⚠️ **Lưu ý:** Khi dùng `early_stopping_rounds`, `n_estimators` trong `base_params` trở thành **số cây tối đa** (upper bound), không phải cố định. Cần tăng lên 300-400 để đảm bảo Optuna không bị giới hạn.

---

### ML-2 — Giảm `n_trials` Optuna theo thời gian thực (Adaptive Budget) 🟢

**File:** `src/strategy/trainers/base_stream_trainer.py`, `run_infinite_loop()` dòng 608-621

**Thực trạng:** `_MAX_OPTUNA_TRIALS = 50` cứng cho mọi stream. Nhưng nhiều stream đơn giản (match2, top2) hội tụ chỉ sau 15-20 trials.

**Fix — Dùng `timeout` thay vì `n_trials` làm metric chính:**

```python
# TRƯỚC: n_trials làm chủ
study.optimize(optuna_objective, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)

# SAU: timeout làm chủ, n_trials là safety cap
_fold_timeout = 10 * 60  # 10 phút/fold là đủ cho hầu hết stream
study.optimize(
    optuna_objective,
    timeout=_fold_timeout,          # Dừng sau 10 phút dù chưa đủ 50 trials
    n_trials=trials_to_run,         # Safety cap: không vượt quá 50 trials
    n_jobs=1,
    show_progress_bar=False
)
logger.info(f"  [Optuna] Fold {fold.fold_id}: {len(study.trials)} trials in {_fold_timeout/60:.0f}m budget")
```

**Kết quả kỳ vọng:** Thay vì mỗi fold chạy `50 trials × ~20s = 17 phút`, với timeout 10 phút, hệ thống tự dừng khi đủ budget → **Tổng thời gian WFO giảm 30-40%**.

---

### ML-3 — Warm Start Optuna thực sự có giá trị (Tái dùng Study cũ) 🟢

**File:** `src/strategy/trainers/base_stream_trainer.py` dòng 601-606

**Thực trạng:** Code đã dùng `load_if_exists=True` nhưng bị vô hiệu hóa vì `del study` ở Task 3 xóa sạch sau mỗi fold. Điều này đúng cho **within-session**, nhưng **between-sessions** (mỗi lần chạy lại train) thì lãng phí.

**Cơ chế đúng:**
- Optuna SQLite DB (`models/optuna_wfo_{stream}.db`) được giữ lại giữa các lần chạy
- Lần chạy tiếp theo, `load_if_exists=True` load lại toàn bộ trials cũ
- Chỉ chạy thêm số trials còn thiếu: `trials_to_run = MAX - existing_trials`

**Vấn Top thực tế:** Logic `trials_to_run = _MAX_OPTUNA_TRIALS - existing_trials` đã có ở dòng 608, nhưng không có cơ chế **expire study cũ** khi data thay đổi (thêm tuần dữ liệu mới). Optuna sẽ học trên landscape cũ.

**Fix — Thêm expiry check dựa trên ngày data:**

```python
# Trước khi load study, kiểm tra age:
study_db_path = f"models/optuna_wfo_{self.stream_name}.db"
_study_age_ok = True
_age_marker = f"models/optuna_wfo_{self.stream_name}_date.txt"

if os.path.exists(_age_marker):
    with open(_age_marker) as f:
        _saved_max_date = f.read().strip()
    _current_max_date = str(df_full['date'].max())
    # Nếu data mới hơn 7 ngày → invalidate study cũ
    if _saved_max_date != _current_max_date:
        if os.path.exists(study_db_path):
            os.remove(study_db_path)
            logger.info(f"[Optuna Warm-Start] Data updated ({_saved_max_date}→{_current_max_date}). Study reset.")
        _study_age_ok = False

# Lưu max_date sau khi tạo study
with open(_age_marker, "w") as f:
    f.write(str(df_full['date'].max()))
```

---

### ML-4 — Sparse Feature Selection trước khi vào XGBoost (Giảm 20-30% RAM) 🟡

**File:** `src/strategy/trainers/base_stream_trainer.py`, `prepare_data()` sau Label Encoding

**Vấn Top:** Feature matrix hiện tại có thể chứa **hàng trăm cột** sau khi join đầy đủ M1+M2+M3 features. Nhiều cột thống kê gần-tương-quan (near-collinear) không đóng góp thêm signal nhưng vẫn tốn RAM.

**Fix — Loại bỏ cột có variance = 0 hoặc nearly-zero:**

```python
# Sau Label Encoding, trước khi return X:
from sklearn.feature_selection import VarianceThreshold

# Loại bỏ cột có variance < 0.01 (gần như constant — không có giá trị dự báo)
_vt = VarianceThreshold(threshold=0.01)
try:
    X_filtered = pd.DataFrame(
        _vt.fit_transform(X),
        columns=X.columns[_vt.get_support()],
        index=X.index
    )
    n_removed = X.shape[1] - X_filtered.shape[1]
    if n_removed > 0:
        logger.info(f"[Feature Selection] Đã loại {n_removed} cột near-zero variance. {X_filtered.shape[1]} cột còn lại.")
    X = X_filtered
except Exception as _vt_err:
    logger.warning(f"[Feature Selection] VarianceThreshold thất bại (bỏ qua): {_vt_err}")
```

**Kết quả kỳ vọng:** Với feature matrix 200-400 cột, thường 20-30% là near-zero variance. Loại bỏ chúng → **RAM giảm 20-30%**, XGBoost tree splitting nhanh hơn.

---

### ML-5 — `n_estimators` theo `best_iteration` (Không over-train sau WFO) 🟡

**File:** `src/strategy/trainers/base_stream_trainer.py`, dòng 696-719 (Final retrain)

**Vấn Top:** Sau khi WFO tìm được `best_gene`, hệ thống retrain trên 100% data với `n_estimators=200` cứng. Nếu các fold cho thấy `best_iteration` trung bình là 65, train thêm 135 cây là lãng phí và có thể overfit trên data production.

**Fix — Dùng median `best_iteration` từ các fold:**

```python
# Thu thập best_iteration từ tất cả các fold (thêm vào oos_log)
# Sau mỗi fold train, lưu lại:
_fold_best_iter = getattr(self.model, 'best_iteration', None)
if _fold_best_iter:
    oos_log_meta.setdefault('best_iterations', []).append(_fold_best_iter)

# Khi retrain final, tính median:
_best_iters = oos_log_meta.get('best_iterations', [])
if _best_iters:
    import statistics
    _final_n_est = int(statistics.median(_best_iters) * 1.1)  # +10% buffer
    logger.info(f"[Final Retrain] n_estimators={_final_n_est} (median best_iteration={statistics.median(_best_iters):.0f})")
else:
    _final_n_est = 200  # Fallback
```

---

## 9. Tổng Kết & Bảng Ưu Tiên

### 9.1 Bảng Task Tổng Hợp

| Task ID | Loại | Mô tả | Priority | Effort | Impact |
|---|---|---|---|---|---|
| T-1 | ML Fix | Label Encoding thay get_dummies | 🔴 P0 | S/30m | RAM -70% |
| T-2 | ML Fix | `nthread` + `OMP_NUM_THREADS` | 🔴 P0 | S/20m | CPU -40% |
| T-3 | ML Fix | `del study` + gc.collect() mỗi fold | 🟠 P1 | S/15m | RAM -20% |
| T-4 | ML Fix | WFO fold cleanup variables | 🟠 P1 | S/15m | RAM -15% |
| T-5 | ML Fix | Lưu `factorize_maps` (Blocker Inference) | 🔴 P0 | M/2h | Correctness |
| ZB-1 | Process | `_force_kill_process_tree()` thay terminate() | 🔴 P0 | S/30m | No Zombie |
| ZB-2 | Process | `wait(timeout=15)` sau kill | 🟠 P1 | S/15m | No Hung |
| ZB-3 | Process | psutil double-check RUNNING_PROCESSES | 🟡 P2 | S/20m | List cleanup |
| ML-1 | Efficiency | Early Stopping `early_stopping_rounds=20` | 🟢 P1 | S/10m | Speed +40% |
| ML-2 | Efficiency | Optuna timeout-first strategy | 🟢 P1 | S/20m | Speed +30% |
| ML-3 | Efficiency | Optuna Study expiry by data date | 🟡 P2 | M/1h | Warm-start |
| ML-4 | Efficiency | VarianceThreshold feature selection | 🟡 P2 | S/20m | RAM -25% |
| ML-5 | Efficiency | Final retrain dùng median best_iteration | 🟡 P2 | S/30m | No overfit |

---

### 9.2 Lộ Trình Thực Hiện Top Xuất (2 ngày)

```
📅 Ngày 1 (2-3 giờ):
  Sáng:  ZB-1 (taskkill cascade) → T-2 (OMP env) → Restart engine test
  Chiều: T-1 (Label Encoding) + T-5 (factorize_maps) — làm cùng nhau

📅 Ngày 2 (2-3 giờ):
  Sáng:  T-3 + T-4 (Memory cleanup) → ML-1 (Early Stopping) → ML-2 (Optuna timeout)
  Chiều: ZB-2 (hung timeout) → Smoke test Full Train 1 vòng
  Tùy chọn: ML-4 (Variance filter) nếu còn thời gian
```

### 9.3 Kết Quả Kỳ Vọng Sau Khi Implement

| Metric | Trước | Sau (kỳ vọng) |
|---|---|---|
| CPU peak khi Full Train | 100% | < 55% |
| RAM peak khi Full Train | 12-35 GB | 4-8 GB |
| Thời gian 1 WFO fold | ~17 phút | ~10 phút |
| Zombie processes sau shutdown | 1-5 processes | 0 |
| Trainer hung vô thời hạn | Có thể xảy ra | Timeout 15s |
