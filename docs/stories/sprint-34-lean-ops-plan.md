# Sprint 34: Lean Ops v3.0 — Code-Ready User Stories

> **Phiên bản**: v2.0 — Code-Ready (đã kiểm tra source + cập nhật đủ spec)  
> **Ngày**: 2026-06-26  
> **Liên kết SOP**: [system-operations-sop.md](../architecture/system-operations-sop.md)  
> **Audit chi tiết**: Xem artifact `sprint34-stories.md` trong conversation 106513f7  

---

## Trạng Thái Tổng Quan

| Story | Tên | Status | File |
|-------|-----|:------:|------|
| S1 | Fix Target Columns (A1-A4) | ✅ DONE | `feature_engineer.py` |
| S2 | Fix target_map (A5) | ✅ DONE | `base_stream_trainer.py:253` |
| S3 | autotrain_config.json v3.0 (B1) | ✅ DONE | `autotrain_config.json` + `dinhso_engine.py:683` |
| S4 | CPU Governor (B2+B3+B4) | ✅ DONE | `dinhso_engine.py` |
| S5 | Xóa Scheduler dư thừa (C2) | ✅ DONE | `dinhso_engine.py:280-343` |
| S6 | Frontend AutoTrain Tab (B5) | ✅ DONE | `AutoTrainManager.jsx` (mới tạo) |
| C4 | Validate 20 models | ⬜ PENDING | Manual |
| C5 | Full Train 1 đêm | ⬜ PENDING | Manual |

---

## Story 1 — Fix Target Columns trong Feature Engineer

**File**: `src/strategy/feature_engineer.py`  
**Dependencies**: Không có  
**Effort**: ~2h  

### Context
- `de_winner` = 2 số cuối Giải ĐB (string `"86"`) — đã có ở dòng 326
- `prizes` = dict của ngày hiện tại — đã có ở dòng 312
- `daily_lo_counts` = dict `{num: count}` — đã có ở dòng 314

### Step 1 — Thêm prep code (sau dòng 336, sau khi tính `khung3_lo_counts`)

```python
# ── PREP: 3-digit targets (Sprint 34) ─────────────────────────────────
# daily_lo_3_counts: đếm 2-số-cuối của các giải có >= 3 chữ số
daily_lo_3_counts = {f"{i:02d}": 0 for i in range(100)}
de_winner_3 = None   # 3 số cuối Giải Đặc Biệt (vd: "345")
for prize_name, p_list in prizes.items():
    is_special = ('đặc' in prize_name.lower() or 'đb' in prize_name.lower() or 'db' in prize_name.lower())
    for p in p_list:
        if len(p) >= 3:
            daily_lo_3_counts[p[-2:]] += 1   # Vẫn map về 00-99
            if is_special:
                de_winner_3 = p[-3:]          # Lưu 3 số cuối ĐB
# ──────────────────────────────────────────────────────────────────────
```

### Step 2 — Thêm 4 cột vào row dict (sau dòng 357 `"is_top_2": ...`)

```python
# ── TARGET COLUMNS V3 (Sprint 34) ─────────────────────────────────────
"match_3_hits": daily_lo_3_counts.get(num_str, 0),
"is_top_3":     1 if (de_winner_3 and de_winner_3[-2:] == num_str and len(de_winner_3) == 3) else 0,
"combo_2_hits": 1 if (daily_lo_counts.get(num_str, 0) > 0
                      and sum(1 for v in daily_lo_counts.values() if v > 0) >= 2) else 0,
"combo_3_hits": 1 if (daily_lo_counts.get(num_str, 0) > 0
                      and sum(1 for v in daily_lo_counts.values() if v > 0) >= 3) else 0,
# ──────────────────────────────────────────────────────────────────────
```

### Acceptance Criteria
- [ ] `df.columns` chứa đủ 4 cột: `match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits`
- [ ] Không có NaN trong 4 cột (default = 0)
- [ ] `is_top_3` chỉ nhận giá trị 0 hoặc 1
- [ ] Rebuild cache chạy không lỗi: `python -c "from src.strategy.feature_engineer import FeatureEngineer; fe = FeatureEngineer(); fe.build_dataset(region_code='MB', use_cache=False)"`

---

## Story 2 — Fix target_map trong BaseStreamTrainer

**File**: `src/strategy/trainers/base_stream_trainer.py`  
**Dòng**: 253–257  
**Dependencies**: Story 1 phải xong trước  
**Effort**: 10 phút  

### Thay thế

```python
# TRƯỚC:
target_map = {
    "match2": "match_2_hits", "match3": "match_2_hits",
    "top2": "is_top_2",   "top3": "is_top_2",
    "combo2": "match_2_hits", "combo3": "match_2_hits"
}

# SAU (Sprint 34 — Lean Ops):
target_map = {
    "match2": "match_2_hits",
    "match3": "match_3_hits",  # Fix: học đúng target 3-chữ số
    "top2":   "is_top_2",
    "top3":   "is_top_3",      # Fix: học Giải ĐB 3 số cuối
    "combo2": "combo_2_hits",  # Fix: học target combo đúng
    "combo3": "combo_3_hits"   # Fix: học target combo đúng
}
```

### Acceptance Criteria
- [ ] Log trainer match3 in: `target_col = match_3_hits` (không phải `match_2_hits`)
- [ ] Log trainer top3 in: `target_col = is_top_3`
- [ ] Không có `KeyError` (Story 1 đã tạo 4 cột mới)

---

## Story 3 — Nâng cấp autotrain_config.json + API Model

**Files**: `autotrain_config.json` + `src/dinhso_engine.py` (dòng 683-698)  
**Dependencies**: Không có  
**Effort**: 30 phút  

### 3a — Ghi đè `autotrain_config.json`

```json
{
    "full_train": {
        "enabled": true,
        "start_hour": 22,
        "start_minute": 30,
        "end_hour": 5,
        "end_minute": 30,
        "cpu_limit_pct": 80,
        "priority_class": "BELOW_NORMAL"
    },
    "background_train": {
        "enabled": true,
        "cpu_limit_pct": 30,
        "priority_class": "IDLE"
    },
    "models": [
        "m1_match2", "m1_match3", "m1_top2", "m1_top3", "m1_combo2", "m1_combo3",
        "m2_match2", "m2_match3", "m2_top2", "m2_top3", "m2_combo2", "m2_combo3",
        "m3_match2", "m3_match3", "m3_top2", "m3_top3", "m3_combo2", "m3_combo3",
        "m8_consensus", "m4_meta_evolution"
    ]
}
```

### 3b — Thay model Pydantic trong `dinhso_engine.py` (dòng 683-687)

```python
# TRƯỚC:
class AutoTrainConfig(BaseModel):
    start_hour: int
    end_hour: int
    models: List[str]

# SAU:
class FullTrainWindow(BaseModel):
    enabled: bool = True
    start_hour: int = 22
    start_minute: int = 30
    end_hour: int = 5
    end_minute: int = 30
    cpu_limit_pct: int = 80
    priority_class: str = "BELOW_NORMAL"

class BackgroundTrainConfig(BaseModel):
    enabled: bool = True
    cpu_limit_pct: int = 30
    priority_class: str = "IDLE"

class AutoTrainConfig(BaseModel):
    full_train: FullTrainWindow = FullTrainWindow()
    background_train: BackgroundTrainConfig = BackgroundTrainConfig()
    models: List[str] = []
```

### Acceptance Criteria
- [ ] `GET /api/settings/autotrain` trả về JSON có `full_train`, `background_train`, `models`
- [ ] `POST /api/settings/autotrain` nhận schema mới không lỗi 422

---

## Story 4 — CPU Governor trong master_dispatcher_job()

**File**: `src/dinhso_engine.py`  
**Dependencies**: Story 3 (đọc config schema mới)  
**Effort**: 2h  

### 4a — Thêm helper functions (trước hàm `master_dispatcher_job`)

```python
# ── CPU GOVERNOR (Sprint 34 — Lean Ops v3.0) ──────────────────────────
import threading as _threading
import psutil as _psutil

PRIORITY_MAP_WIN = {
    "BELOW_NORMAL": 0x00004000,
    "IDLE":         0x00000040,
    "NORMAL":       0x00000020,
}

def _get_train_mode(config: dict) -> tuple:
    """
    Xác định chế độ train (FULL vs BACKGROUND) theo khung giờ.
    Returns: (mode, cpu_limit_pct, priority_class, time_per_model_minutes)
    """
    from datetime import datetime, time as _dtime
    ft = config.get("full_train", {})
    if not ft.get("enabled", False):
        bg = config.get("background_train", {})
        return "BACKGROUND", bg.get("cpu_limit_pct", 30), bg.get("priority_class", "IDLE"), 45

    now = datetime.now().time()
    start = _dtime(ft.get("start_hour", 22), ft.get("start_minute", 30))
    end   = _dtime(ft.get("end_hour", 5),   ft.get("end_minute", 30))
    # Xử lý midnight span (vd: 22:30 → 05:30)
    in_window = (now >= start or now <= end) if start > end else (start <= now <= end)

    if in_window:
        models = config.get("models", [])
        if start > end:
            window_min = (24 * 60 - start.hour * 60 - start.minute) + (end.hour * 60 + end.minute)
        else:
            window_min = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
        n = max(len(models), 1)
        time_per_model = max(window_min // n, 5)
        return "FULL", ft.get("cpu_limit_pct", 80), ft.get("priority_class", "BELOW_NORMAL"), time_per_model
    else:
        bg = config.get("background_train", {})
        return "BACKGROUND", bg.get("cpu_limit_pct", 30), bg.get("priority_class", "IDLE"), 45


def _enforce_cpu_limit(process: subprocess.Popen, cpu_limit_pct: int, stop_evt: _threading.Event):
    """Giám sát CPU mỗi 5s, suspend 2s nếu vượt ngưỡng."""
    try:
        p = _psutil.Process(process.pid)
        while not stop_evt.is_set() and process.poll() is None:
            cpu = p.cpu_percent(interval=5)
            if cpu > cpu_limit_pct:
                p.suspend()
                stop_evt.wait(timeout=2)
                if process.poll() is None:
                    p.resume()
    except (_psutil.NoSuchProcess, _psutil.AccessDenied, ProcessLookupError):
        pass
    except Exception as e:
        logger.warning(f"CPU Governor: {e}")
# ──────────────────────────────────────────────────────────────────────
```

### 4b — Thay thế spawn subprocess trong `master_dispatcher_job()`

Tìm đoạn hiện tại spawn subprocess (tìm từ khóa `creationflags`, `BELOW_NORMAL_PRIORITY_CLASS`) và thay bằng:

```python
# Đọc config v3.0 và xác định chế độ train
try:
    with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as _f:
        _auto_cfg = json.load(_f)
except Exception:
    _auto_cfg = {}

_mode, _cpu_limit, _priority_cls, _time_per_model = _get_train_mode(_auto_cfg)
_cflags = PRIORITY_MAP_WIN.get(_priority_cls, 0x00004000) if os.name == 'nt' else 0

logger.info(f"🔧 [{_mode}] CPU≤{_cpu_limit}% | {_priority_cls} | {_time_per_model}p/model")

RR_CURRENT_PROCESS = subprocess.Popen(cmd, shell=True, creationflags=_cflags)
RUNNING_PROCESSES.append(RR_CURRENT_PROCESS)

# Spawn CPU Governor daemon thread
_stop_evt = _threading.Event()
_threading.Thread(
    target=_enforce_cpu_limit,
    args=(RR_CURRENT_PROCESS, _cpu_limit, _stop_evt),
    daemon=True
).start()

# Chờ time_per_model phút rồi terminate
import time as _t
_t.sleep(_time_per_model * 60)
_stop_evt.set()
if RR_CURRENT_PROCESS.poll() is None:
    RR_CURRENT_PROCESS.terminate()
    logger.info(f"⏱️ [{_mode}] Terminate sau {_time_per_model}p.")
```

### Acceptance Criteria
- [ ] Log `[FULL] CPU≤80% | BELOW_NORMAL | 21p/model` khi trong khung 22:30-05:30
- [ ] Log `[BACKGROUND] CPU≤30% | IDLE | 45p/model` khi ngoài khung
- [ ] Không crash khi psutil không tìm thấy process
- [ ] Trainer tự terminate sau đúng time_per_model phút

---

## Story 5 — Xóa Scheduler Jobs Dư Thừa

**File**: `src/dinhso_engine.py`  
**Hàm**: `lifespan()` — dòng 260-371  
**Dependencies**: Không có (independent)  
**Effort**: 15 phút  

### Xóa 3 blocks sau (KHÔNG xóa jobs còn lại)

**Block A — dòng 280-286** (trigger 13:30 TEMP):
```python
# XÓA TOÀN BỘ BLOCK NÀY:
scheduler.add_job(
    scheduled_daily_job,
    CronTrigger(hour=13, minute=30),
    id='daily_inference_temp_1330',
    replace_existing=True
)
```

**Block B — dòng 289-311** (full_pipeline job đọc schedule_config):
```python
# XÓA TOÀN BỘ BLOCK NÀY (gồm cả def scheduled_full_pipeline_job):
schedule_hour = 19
schedule_minute = 55
try: ...   # đọc schedule_config.json
...
def scheduled_full_pipeline_job(): ...
scheduler.add_job(
    scheduled_full_pipeline_job,
    CronTrigger(hour=schedule_hour, minute=schedule_minute),
    id='daily_full_pipeline',
    replace_existing=True
)
```

**Block C — dòng 321-343** (M3 Evo Gym riêng):
```python
# XÓA TOÀN BỘ BLOCK NÀY (gồm cả def scheduled_m3_evolution_job):
def scheduled_m3_evolution_job(): ...
scheduler.add_job(
    scheduled_m3_evolution_job,
    CronTrigger(day_of_week='sun', hour=1, minute=0),
    id='m3_evolutionary_gym_weekly',
    replace_existing=True
)
```

### Giữ nguyên 3 jobs
- `daily_ingestion_and_inference_1` (18:40)
- `daily_ingestion_and_inference_2` (20:00)
- `master_dispatcher_autotrain` (mỗi phút)

### Acceptance Criteria
- [ ] Server restart không lỗi
- [ ] Log startup chỉ có 3 job IDs
- [ ] 13:30 không tự trigger pipeline (verify log)

---

## Story 6 — Frontend AutoTrain Manager Tab ✅ DONE

**Files tạo mới**:
- `src/frontend_app/src/components/AutoTrainManager.jsx` — ✅ Đã tạo
- `src/frontend_app/src/App.jsx` — ✅ Đã thêm tab "AutoTrain Manager"

**API sử dụng** (đã có trong `api.js`):
- `getAutoTrainConfig()` → `GET /api/settings/autotrain`
- `saveAutoTrainConfig(data)` → `POST /api/settings/autotrain`
- `triggerTrain({ stream, optuna_loops: 1 })` → `POST /api/pipeline/train`
- `stopPipeline()` → `POST /api/pipeline/stop`

**Tính năng**:
- Checkbox từng model theo Tier (1: Core, 2: Meta, 3: Legacy)
- Toggle All cho từng tier
- Time picker cho Full Train start/end
- CPU slider Full (50-100%) và Background (10-50%)
- Adaptive preview: hiển thị `N phút/model × M models`
- Quick Train nút ▶ cho từng model (1 loop test)
- Stop All button

**Acceptance Criteria** (cần verify thủ công):
- [ ] Tab "AutoTrain Manager" xuất hiện trên sidebar sau khi restart `npm run dev`
- [ ] Load config từ API khi mở tab
- [ ] Tick/untick model cập nhật counter
- [ ] Adaptive preview tự tính khi thay đổi giờ hoặc số model
- [ ] Nút "Lưu Cấu Hình" gọi POST và hiện thông báo
- [ ] Story 3 (B1) phải xong trước để POST nhận đúng schema

---

## Thứ Tự Thực Hiện

```
Story 1 (Add target columns)     ← Bắt đầu từ đây
    ↓
Story 2 (Fix target_map)         ← Cần Story 1 xong
    ↓
Chạy: python rebuild_cache.py    ← A6: rebuild Parquet cache
    ↓
Story 3 (autotrain_config v3.0)  ← Song song với Story 1-2
    ↓
Story 4 (CPU Governor)           ← Cần Story 3 schema mới
    ↓
Story 5 (Xóa scheduler dư)       ← Độc lập, làm bất cứ lúc nào
    ↓
C4: Validate 20 models           ← Manual, sau S1+S2+S3+S4
    ↓
C5: Full Train 1 đêm             ← Manual, sau C4
```

---

## Checklist Validation 20 Models (Task C4)

Mỗi model PASS khi thỏa **4 tiêu chí**:

| Model | V1 No Crash | V2 Target OK | V3 Promote | V4 PnL>0 | ✅ |
|-------|:-----------:|:------------:|:----------:|:--------:|:--:|
| m1_match2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_match3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_top2    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_top3    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_combo2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_combo3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_match2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_match3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_top2    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_top3    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_combo2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_combo3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_match2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_match3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_top2    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_top3    | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_combo2  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_combo3  | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m8_consensus      | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m4_meta_evolution | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |

**Cách chạy từng model** (V1 test):
```bash
python -m src.strategy.trainers.trainer_match2 --module m1 --loops 1
python -m src.strategy.trainers.trainer_match3 --module m1 --loops 1
# ... tương tự cho m2, m3
```

---

## Definition of Done Sprint 34

- [ ] 4 target columns mới trong Parquet cache
- [ ] `target_map` workaround đã bị xóa
- [ ] `autotrain_config.json` schema v3.0 (có `full_train`, `background_train`)
- [ ] CPU Governor: log hiện đúng mode + terminate đúng giờ
- [ ] Scheduler chỉ còn 3 jobs
- [ ] Frontend tab "AutoTrain Manager" load được, lưu config không lỗi
- [ ] 20/20 models PASS V1 (No crash) — tối thiểu để đóng sprint
- [ ] 20/20 models PASS V2+V3 (Target + Promote) — ideal


---
**Mục tiêu cốt lõi**: Implement SOP Lean v3.0, fix target columns thiếu, và validate toàn bộ pipeline train 20 models  
**Ngày tạo**: 2026-06-26  
**Liên kết SOP**: [system-operations-sop.md](../architecture/system-operations-sop.md)  
**Liên kết GAP Analysis**: [lean-sop-gap-analysis.md](../analysis/features/lean-sop-gap-analysis.md)  

---

## Phân Chia Task — 3 Epic

### Epic A: Fix Target Columns (Nền Tảng Dữ Liệu)

| Task | Mô tả | File ảnh hưởng | Effort | Ưu tiên |
|------|--------|---------------|--------|---------|
| **A1** | Sinh cột `match_3_hits` trong `lottery_tech_builder.py` — đếm số lần xuất hiện 3 số cuối trong TẤT CẢ giải | `src/strategy/feature_builders/lottery_tech_builder.py` | 1h | P0 |
| **A2** | Sinh cột `is_top_3` — kiểm tra 3 số cuối Giải Đặc Biệt | `src/strategy/feature_builders/lottery_tech_builder.py` | 30p | P0 |
| **A3** | Sinh cột `combo_2_hits` — đếm bộ đôi xuất hiện cùng ngày | `src/strategy/feature_builders/lottery_tech_builder.py` | 1.5h | P0 |
| **A4** | Sinh cột `combo_3_hits` — đếm bộ ba xuất hiện cùng ngày | `src/strategy/feature_builders/lottery_tech_builder.py` | 1.5h | P0 |
| **A5** | Xóa workaround `target_map` trong `base_stream_trainer.py` — map đúng mỗi stream về target thật | `src/strategy/trainers/base_stream_trainer.py` dòng 253-257 | 30p | P0 |
| **A6** | Rebuild Parquet cache sau khi thêm target columns mới | Manual command | 15p | P0 |

#### A5 Chi tiết — target_map cần sửa thành:

```python
# TRƯỚC (workaround):
target_map = {
    "match2": "match_2_hits", "match3": "match_2_hits",   # ← SAI
    "top2": "is_top_2",       "top3": "is_top_2",         # ← SAI
    "combo2": "match_2_hits", "combo3": "match_2_hits"    # ← SAI
}

# SAU (đúng):
target_map = {
    "match2": "match_2_hits",   "match3": "match_3_hits",
    "top2":   "is_top_2",       "top3":   "is_top_3",
    "combo2": "combo_2_hits",   "combo3": "combo_3_hits"
}
```

#### A6 — Lệnh rebuild cache:

```bash
python -c "from src.strategy.feature_engineer import FeatureEngineer; fe = FeatureEngineer(); fe.build_dataset(region_code='MB', use_cache=False)"
```

---

### Epic B: CPU Governor + Adaptive Time Slicing

| Task | Mô tả | File ảnh hưởng | Effort | Ưu tiên |
|------|--------|---------------|--------|---------|
| **B1** | Nâng cấp `autotrain_config.json` lên schema v3.0 (thêm `full_train`, `background_train`, `cpu_limit_pct`) | `autotrain_config.json` | 30p | P0 |
| **B2** | Refactor `master_dispatcher_job()` — phân biệt Full vs Background mode, chọn priority + time_per_model theo context | `src/dinhso_engine.py` | 2h | P0 |
| **B3** | Implement `enforce_cpu_limit()` — thread giám sát suspend/resume khi CPU vượt ngưỡng | `src/dinhso_engine.py` | 1.5h | P0 |
| **B4** | Implement `calc_adaptive_time()` — tự tính time_per_model từ window ÷ model_count | `src/dinhso_engine.py` | 30p | P1 |
| **B5** | Cập nhật Frontend AutoTrain tab — thêm input Full Train start/end + CPU slider | `src/frontend_app/src/pages/AutoTrain.jsx` | 2h | P1 |
| **B6** | Cập nhật API `POST /api/settings/autotrain` — nhận schema v3.0 mới | `src/dinhso_engine.py` | 30p | P1 |

#### B2 Chi tiết — Pseudocode:

```python
def master_dispatcher_job():
    config = load_config()
    mode, cpu_limit, priority_class, time_per_model = get_train_mode(config)
    
    # ... existing round-robin logic ...
    
    if os.name == 'nt':
        creationflags = PRIORITY_MAP[priority_class]
    
    process = subprocess.Popen(cmd, creationflags=creationflags)
    
    # Spawn CPU governor thread
    import threading
    threading.Thread(
        target=enforce_cpu_limit,
        args=(process, cpu_limit),
        daemon=True
    ).start()
```

---

### Epic C: Pipeline Lean + Train Validation

| Task | Mô tả | File ảnh hưởng | Effort | Ưu tiên |
|------|--------|---------------|--------|---------|
| **C1** | Tách `run_full_pipeline()` thành 3 function: `phase1_ingest()`, `phase2_grade()`, `phase3_inference()` | `src/orchestrator.py` | 2h | P1 |
| **C2** | Xóa scheduler triggers dư thừa (22:10 full pipeline) — giữ 18:35 + 20:00 backup + train_dispatcher | `src/dinhso_engine.py` lifespan() | 30p | P1 |
| **C3** | Gộp logic Grade từ `nightly_maintenance.py` vào `phase2_grade()` — DRY | `src/orchestrator.py`, `src/scripts/nightly_maintenance.py` | 1h | P2 |
| **C4** | **VALIDATION**: Chạy thử train từng model 1 loop, xác nhận PASS/FAIL | Manual test | 3h | P0 |
| **C5** | **VALIDATION**: Chạy Full Train 1 đêm, đo CPU%, thời gian mỗi model, coverage 100% | Manual test | 1 đêm | P0 |

---

## Checklist Validation (Task C4 — Train Từng Model)

Mỗi model cần PASS 4 tiêu chí:

| # | Tiêu chí | Cách kiểm tra |
|---|----------|--------------|
| V1 | Trainer script chạy không crash (exit code 0) | `python -m src.strategy.trainers.trainer_X --module mY --loops 1` |
| V2 | Target column đúng (không dùng workaround) | Kiểm tra log: target_col phải là `match_3_hits` cho match3, không phải `match_2_hits` |
| V3 | Model promote thành công (có file trong models_champion/) | `ls models_champion/MB_mY_X_win_*.json` |
| V4 | PnL(OOS) > 0 ít nhất 1 lần trong 5 loops | Kiểm tra log: `PnL(OOS)=` |

### Bảng Validation 20 Models:

| Model | V1 Script OK | V2 Target OK | V3 Promote OK | V4 PnL > 0 | Status |
|-------|:-----------:|:------------:|:--------------:|:-----------:|:------:|
| m1_match2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_match3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_top2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_top3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_combo2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m1_combo3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_match2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_match3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_top2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_top3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_combo2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m2_combo3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_match2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_match3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_top2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_top3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_combo2 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m3_combo3 | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m8_consensus | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| m4_meta_evolution | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |

---

## Thứ Tự Thực Hiện (Dependency Graph)

```
A1 → A2 → A3 → A4 → A6 → A5 → C4 (Validate từng model)
                                 ↓
B1 → B2 → B3 → B4 → B5 → B6 → C5 (Validate Full Train 1 đêm)
                                 ↓
                            C1 → C2 → C3
```

**Critical Path**: A1→A6→A5→C4 (phải xong trước khi validate train)

---

## Definition of Done (Sprint 34)

- [ ] 4 target columns mới (`match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits`) xuất hiện trong Parquet cache
- [ ] `target_map` workaround đã bị xóa, mỗi stream map đúng target
- [ ] 20/20 models PASS cả 4 tiêu chí validation (V1-V4)
- [ ] CPU Governor hoạt động: Full Train ≤ 80%, Background ≤ 30%
- [ ] Adaptive Time Slicing: thời gian tự tính theo window ÷ models
- [ ] Frontend AutoTrain tab hiển thị: checkbox models + khung giờ + CPU slider
- [ ] Scheduler chỉ còn 3 jobs (không còn trigger dư thừa)
- [ ] SOP Lean v3.0 đã replace SOP v2.0 (file backup tồn tại)

---

## Ước Lượng Tổng

| Epic | Effort | Dependencies |
|------|--------|-------------|
| **A: Target Columns** | ~5h | Phải xong trước B, C |
| **B: CPU Governor** | ~7h | Song song với A |
| **C: Pipeline Lean + Validation** | ~7h (+ 1 đêm test) | Phải xong A, B trước |
| **Tổng** | **~19h + 1 đêm** | |
