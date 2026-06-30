# SOP: Vận Hành Hệ Thống DinhSo — Lean Ops v3.0

---
**Phiên bản**: 3.1.0  
**Cập nhật lần cuối**: 2026-06-27  
**Trạng thái**: ✅ ACTIVE — Áp dụng từ Sprint 34 + Sprint B (Combo Meta-Learner)  
**File thay thế**: `system-operations-sop.backup-2026-06-26.md` (SOP v2.0)  
**Sprint Plan liên quan**: [sprint-34-lean-ops-plan.md](../../docs/stories/sprint-34-lean-ops-plan.md) | [sprint-b-combo-meta-learner-plan.md](../../docs/stories/sprint-b-combo-meta-learner-plan.md)

---

## Quick-Reference Card — 1 Nhìn Biết Làm Gì

```
╔═══════════════════════════════════════════════════════════════════════════╗
║                      DAILY OPS — LEAN QUICK REF                          ║
╠═══════════════════════════════════════════════════════════════════════════╣
║                                                                           ║
║  18:35  PHASE 1: INGEST      Scrape draw_result + Astro + Refresh Parquet      ║
║  18:40  PHASE 2: GRADE       Grade D-1 + Elo + Holdout + Report + Clean ║
║  18:50  PHASE 3: INFERENCE   Load Champs → Predict → Kelly → DB → TG   ║
║  24/7   PHASE 4: TRAIN       Round-Robin ALL models (User tick on Front) ║
║                                                                           ║
║  ┌─ Full Train ────────────────────────────────────────────────────────┐  ║
║  │  Giờ: User set (mặc định 22:30 → 05:30)                           │  ║
║  │  CPU: ≤ 80%  |  Priority: BELOW_NORMAL                            │  ║
║  │  Time/model = window_minutes ÷ total_models (Adaptive)            │  ║
║  └─────────────────────────────────────────────────────────────────────┘  ║
║  ┌─ Background Train (ngoài Full Window) ──────────────────────────────┐  ║
║  │  CPU: ≤ 30%  |  Priority: IDLE  |  Time/model: 45 phút            │  ║
║  └─────────────────────────────────────────────────────────────────────┘  ║
║                                                                           ║
║  KHẨN CẤP:    POST /api/pipeline/stop  → Kill tất cả                    ║
║  MANUAL:      POST /api/pipeline/trigger → Chạy Phase 1-2-3             ║
║  DASHBOARD:   http://localhost:5174                                       ║
║  API ENGINE:  http://localhost:8888                                       ║
╚═══════════════════════════════════════════════════════════════════════════╝
```

---

## 1. Tổng Quan Kiến Trúc 4 Phase

```
┌──────────────────────────────────────────────────────────────────────────┐
│                        DINHSO LEAN OPS v3.0                              │
│                                                                          │
│  ╔═══════════════╗   ╔══════════════╗   ╔═══════════════╗   ╔══════════╗ │
│  ║ PHASE 1       ║   ║ PHASE 2      ║   ║ PHASE 3       ║   ║ PHASE 4  ║ │
│  ║ INGEST        ║ → ║ GRADE & EVO  ║ → ║ INFERENCE     ║ → ║ TRAIN    ║ │
│  ║ ~18:35        ║   ║ ~18:40       ║   ║ ~18:50        ║   ║ 24/7     ║ │
│  ║               ║   ║              ║   ║               ║   ║          ║ │
│  ║ • Scrape draw_result ║   ║ • Grade D-1  ║   ║ • Load Champs ║   ║ •Round-  ║ │
│  ║ • Scrape Astro║   ║ • Update Elo ║   ║ • M3 OTF      ║   ║ Robin    ║ │
│  ║ • Refresh     ║   ║ • Report PnL ║   ║ • Feature Bld ║   ║ •ALL     ║ │
│  ║   Parquet     ║   ║ • Holdout    ║   ║ • Kelly Alloc  ║   ║  models  ║ │
│  ║               ║   ║ • Cleanup    ║   ║ • M8+M4       ║   ║ •CPU Gov ║ │
│  ║               ║   ║              ║   ║ • Save + TG    ║   ║          ║ │
│  ╚═══════════════╝   ╚══════════════╝   ╚═══════════════╝   ╚══════════╝ │
│                                                                          │
│  CPU: ~20%           CPU: ~30%          CPU: ~60%           CPU: 30-80%  │
│  (I/O bound)         (Light compute)     (Medium)           (Governor)   │
└──────────────────────────────────────────────────────────────────────────┘
```

### Các thành phần cốt lõi

| Thành phần | File | Mô tả |
|---|---|---|
| **Master Orchestrator** | `src/dinhso_engine.py` | FastAPI + Scheduler + Round-Robin + CPU Governor |
| **Feature Engineer** | `src/strategy/feature_engineer.py` | Xây dựng Feature Matrix (Parquet) |
| **Model Registry** | `src/mlops/model_registry.py` | Quản lý Champion Models |
| **Inference Pipeline** | `src/scripts/ml_inference_runner.py` | Dự báo hàng ngày (7 Phase — thêm Phase 4.6 Combo Meta) |
| **Grading Engine** | `src/strategy/grading_engine.py` | Chấm điểm thực tế |
| **Base Trainer** | `src/strategy/trainers/base_stream_trainer.py` | Template cho tất cả Trainers |
| **✨ Combo PnL Evaluator** | `src/strategy/combo_pnl_evaluator.py` | Đánh giá PnL đúng luật Combo (All-or-Nothing) |
| **✨ Combo Score Exporter** | `src/strategy/combo_score_exporter.py` | Xuất điểm Layer 1 → cache Parquet cho Layer 2 |
| **✨ Combo Feature Engineer** | `src/strategy/combo_feature_engineer.py` | Xây ma trận tổ hợp (co-occur + L1 scores) |
| **✨ Combo Meta Trainer** | `src/strategy/trainers/trainer_combo_meta.py` | Tournament 5Y Walk-Forward cho Combo 2/3 |
| **Dashboard** | `src/frontend_app/` | React UI — `http://localhost:5174` |
| **Config** | `autotrain_config.json` | Unified config (models + CPU + schedule) |

---

## 2. Scheduler — Chỉ 3 Jobs (Lean)

| Job ID | Trigger | Hành động | Ghi chú |
|--------|---------|-----------|---------|
| `daily_post_market` | 18:35 hàng ngày | Phase 1 → 2 → 3 | Luồng chính |
| `daily_backup` | 20:00 hàng ngày | Phase 1 → 2 → 3 (skip nếu đã chạy) | Dự phòng |
| `train_dispatcher` | Mỗi phút | Phase 4: Round-Robin + CPU Governor | 24/7 |

**Đã loại bỏ so với v2.0**:
- ~~Scheduler 22:10 full pipeline~~ (trùng với 18:35)
- ~~M3 Evo Gym riêng biệt~~ (gộp vào Round-Robin)

**Trigger 13:30** (TEST): Chỉ sử dụng khi cần test manual, **không chạy hàng ngày**.

---

## 3. PHASE 1 — Ingest (Thu Thập Dữ Liệu)

**Khi nào**: 18:35 hàng ngày (sau khi draw_result MB công bố)

### 3.1 Cào draw_result

```bash
python -m src.scripts.bulk_scrape --days 7 --region ALL
```

### 3.2 Cào dữ liệu Bát Tự / Kỳ Môn

```bash
python -m src.scripts.astro_aggregator --days 7
```

### 3.3 Refresh Parquet Cache

```bash
python -m src.strategy.cache_m3_top_parquet
```

### 3.4 API tương đương

```
POST http://localhost:8888/api/pipeline/scrape
Body: {"days": 7, "region": "ALL"}
```

**Kết quả mong đợi**: Bảng `daily_draws` cập nhật đến hôm nay.

---

## 4. PHASE 2 — Grade & Evolve (Đánh Giá & Tiến Hóa)

**Khi nào**: Ngay sau Phase 1 (~18:40)

### 4.1 Chấm điểm tín hiệu PENDING (Grade D-1)

```bash
python -c "from src.strategy.grading_engine import evaluate_daily_predictions; print(evaluate_daily_predictions())"
```

### 4.2 Cập nhật Elo + Holdout Report

```bash
python -m src.strategy.holdout_validator --region MB --top 150
python -m src.scripts.report_mlops_v2_top10
python -m src.scripts.generate_html_report
```

### 4.3 Cleanup Models rác

```bash
python scripts/cleanup_models.py
```

### 4.4 Xem kết quả

- **Dashboard**: `http://localhost:5174` → Tab "Leaderboard"
- **API**: `GET http://localhost:8888/api/leaderboard`
- **PnL**: `GET http://localhost:8888/api/pnl/summary`

---

## 5. PHASE 3 — Inference (Dự Báo)

**Khi nào**: Sau Phase 2 (~18:50)

### 5.1 Chạy Inference

```bash
python -m src.scripts.ml_inference_runner
```

### 5.2 Quy trình 6 Phase nội bộ

```
PHASE 1: Load M1+M2+M3 Champion Models từ ModelRegistry (không nạp Combo)
PHASE 2: Chạy M3 On-The-Fly (AutoRegressive Inference)
PHASE 3: Build Feature Matrix cho ngày dự báo (100 số × features)
PHASE 4: Predict → xác suất 100 số → Kelly Allocation
PHASE 4.5: M4 Meta-Evolution (tổng hợp tầng cao)
✨ PHASE 4.6: Combo Meta-Learner (Layer 2) — MớI
          ComboScoreExporter → L1 Scores → ComboFeatureEngineer
          → CB2 Meta Champion → Top-K cặp → Lưu DB tag=[META - COMBO 2]
PHASE 4.8: M8 Consensus (top-K voting)
PHASE 5: Lưu DB (table_model_signals, status=PENDING)
PHASE 6: Gửi Telegram Report
```

### 5.3 Kết quả lưu ở đâu?

| Nơi | Chi tiết |
|-----|---------|
| **Database** | `dinhso.db` → bảng `table_model_signals` |
| **Dashboard** | `http://localhost:5174` → Tab "Overview" |
| **API** | `GET http://localhost:8888/api/predictions/latest` |
| **Telegram** | Bot tự gửi báo cáo Top picks + Kelly sizing |

---

## 6. PHASE 4 — Train (Huấn Luyện 24/7)

### 6.1 Nguyên tắc hoạt động

Phase 4 chạy **24/7** với 2 chế độ CPU:

| Chế độ | Khi nào | CPU Max | Windows Priority | Time/model |
|--------|---------|---------|-----------------|------------|
| **Full Train** | Trong khung giờ (mặc định 22:30→05:30) | **≤ 80%** | `BELOW_NORMAL` (0x4000) | Adaptive = window ÷ models |
| **Background Train** | Ngoài khung giờ (ban ngày) | **≤ 30%** | `IDLE` (0x0040) | 45 phút |

### 6.2 Adaptive Time Slicing (Full Train)

```
window = 22:30 → 05:30 = 420 phút
models = 20 (user tick trên Frontend)
time_per_model = 420 ÷ 20 = 21 phút/model
```

Tất cả models đều được train **ít nhất 1 lượt** trong mỗi đêm Full Train.

### 6.3 Cấu hình (autotrain_config.json v3.0)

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

> **Lưu ý**: Danh sách `models` do user tick chọn trên Frontend (Dashboard → Tab "AutoTrain").  
> Mặc định bật 20 models core (M1×6 + M2×6 + M3×6 + M8 + M4).  
> Legacy models (VIP, DE, Xien...) user tự tick thêm nếu muốn.

### 6.4 Quản lý qua Dashboard

```
http://localhost:5174 → Tab "AutoTrain"
├── Checkbox từng model (tick = train, untick = bỏ qua)
├── Khung giờ Full Train (start_hour/minute → end_hour/minute)
├── CPU limit Full (slider 50-100%)
├── CPU limit Background (slider 10-50%)
└── Nút Save Config
```

**API tương đương**:
```
GET  http://localhost:8888/api/settings/autotrain
POST http://localhost:8888/api/settings/autotrain
```

### 6.5 Danh sách toàn bộ Models có thể train

| Model ID | Trainer Script | Module | Mặc định |
|---|---|---|---|
| `m1_match2` | `trainer_match2.py` | m1 | ✅ ON |
| `m1_match3` | `trainer_match3.py` | m1 | ✅ ON |
| `m1_top2` | `trainer_top2.py` | m1 | ✅ ON |
| `m1_top3` | `trainer_top3.py` | m1 | ✅ ON |
| `m1_combo2` | `trainer_combo2.py` | m1 | ✅ ON |
| `m1_combo3` | `trainer_combo3.py` | m1 | ✅ ON |
| `m2_match2` .. `m2_combo3` | (tương tự m1) | m2 | ✅ ON |
| `m3_match2` .. `m3_combo3` | (tương tự m1) | m3 | ✅ ON |
| `m8_consensus` | `trainer_m8_consensus.py` | — | ✅ ON |
| `m4_meta_evolution` | `train_m4_meta.py` | — | ✅ ON |
| `vip_ensemble` | `trainer_vip_ensemble.py` | legacy | ⬜ OFF |
| `de` | `trainer_de.py` | legacy | ⬜ OFF |
| `xien` | `trainer_combo_legacy.py` | legacy | ⬜ OFF |
| `l2_khung3` | `trainer_l2_khung3.py` | legacy | ⬜ OFF |
| `l2_intraday` | `trainer_l2_intraday.py` | legacy | ⬜ OFF |
| `l3_cang` | `trainer_center_digit.py` | legacy | ⬜ OFF |
| `3_cang` | `trainer_top3_legacy.py` | legacy | ⬜ OFF |

### 6.6 CPU Governor — Cơ chế kỹ thuật

```python
# Pseudocode cho CPU Governor trong master_dispatcher_job()
def get_train_mode():
    now = datetime.now()
    config = load_autotrain_config()
    
    full = config["full_train"]
    full_start = time(full["start_hour"], full["start_minute"])
    full_end = time(full["end_hour"], full["end_minute"])
    
    if is_in_window(now, full_start, full_end):
        return "FULL", full["cpu_limit_pct"], full["priority_class"]
    else:
        bg = config["background_train"]
        return "BACKGROUND", bg["cpu_limit_pct"], bg["priority_class"]

# Spawn trainer với priority phù hợp
mode, cpu_limit, priority = get_train_mode()
if mode == "FULL":
    time_per_model = calc_adaptive_time(full_start, full_end, len(models))
    creationflags = BELOW_NORMAL_PRIORITY_CLASS  # 0x4000
else:
    time_per_model = 45  # phút
    creationflags = IDLE_PRIORITY_CLASS  # 0x0040

process = subprocess.Popen(cmd, creationflags=creationflags)

# CPU throttle thread giám sát riêng
threading.Thread(target=enforce_cpu_limit, args=(process, cpu_limit)).start()
```

### 6.7 Train thủ công

```bash
# Train 1 model cụ thể (1 vòng)
python -m src.strategy.trainers.trainer_match2 --module m1 --loops 1

# Train M4 Meta-Evolution
python -m src.scripts.train_m4_meta
```

**API**:
```
POST http://localhost:8888/api/pipeline/train
Body: {"stream": "m1_match2", "optuna_loops": 1}
```

### 6.8 Xem log train

```bash
Get-Content "dinhso_engine.log" -Tail 50 -Wait
```
Hoặc Dashboard → Tab "Logs" (WebSocket live).

---

## 7. Khởi Động Hệ Thống

### 7.1 Khởi động Server

```bash
.venv\Scripts\python.exe -m uvicorn src.dinhso_engine:app --host 0.0.0.0 --port 8888 --reload --reload-dir src
```

### 7.2 Khởi động Dashboard

```bash
cd src\frontend_app
npm run dev
# → http://localhost:5174
```

### 7.3 Kiểm tra hệ thống

```bash
# API health check
Invoke-WebRequest -Uri http://localhost:8888/api/health -UseBasicParsing

# Xem trạng thái pipeline
Invoke-WebRequest -Uri http://localhost:8888/api/pipeline/status -UseBasicParsing
```

---

## 8. Xử Lý Sự Cố

| Triệu chứng | Nguyên nhân | Xử lý |
|---|---|---|
| Dashboard không cập nhật | Frontend cache | F5 hoặc Ctrl+Shift+R |
| Trainer không chạy | Config sai giờ hoặc models rỗng | Kiểm tra `autotrain_config.json` |
| CPU vượt 80% khi Full Train | Governor chưa kịp suspend | Giảm `cpu_limit_pct` trong config |
| CPU vượt 30% ban ngày | Background priority chưa đúng | Kiểm tra `IDLE_PRIORITY_CLASS` |
| M8 không promote | Thiếu `__main__` block | Đã fix — restart uvicorn |
| Terminal bị treo | Windows QuickEdit Mode | Nhấn ESC hoặc Enter để unfreeze |
| Train xong không thấy model | Time/model quá ngắn | Tăng Full Train window |
| Encode error emoji | CP1252 | `set PYTHONIOENCODING=utf-8` |

---

## 9. Known Issues & Target Columns

### 9.1 Target Columns hiện tại

| Cột | Ý nghĩa | Trạng thái |
|---|---|---|
| `match_2_hits` | Số xuất hiện trong tất cả giải (2 số cuối) | ✅ Có |
| `is_top_2` | Số trùng 2 số cuối Giải ĐB | ✅ Có |
| `match_3_hits` | Số xuất hiện 3 số cuối tất cả giải | ❌ **Chưa có** |
| `is_top_3` | Số trùng 3 số cuối Giải ĐB | ❌ **Chưa có** |
| `combo_2_hits` | Bộ đôi xuất hiện cùng ngày | ❌ **Chưa có** |
| `combo_3_hits` | Bộ ba xuất hiện cùng ngày | ❌ **Chưa có** |

### 9.2 Workaround hiện tại trong base_stream_trainer.py

```python
# Dòng 253-257: target_map workaround
target_map = {
    "match2": "match_2_hits",  "match3": "match_2_hits",   # ← WRONG: match3 map về match_2
    "top2": "is_top_2",        "top3": "is_top_2",         # ← WRONG: top3 map về top_2
    "combo2": "match_2_hits",  "combo3": "match_2_hits"    # ← WRONG: combo map về match_2
}
```

> **Sprint 34 sẽ fix**: Xem [sprint-34-lean-ops-plan.md](../../docs/stories/sprint-34-lean-ops-plan.md) Section "Target Column Fix".

---

## 10. API Reference (Tổng hợp)

### Pipeline Control

| Method | Endpoint | Mô tả |
|--------|---------|-------|
| POST | `/api/pipeline/trigger` | Chạy Phase 1-2-3 manual |
| POST | `/api/pipeline/stop` | Kill tất cả processes |
| GET | `/api/pipeline/status` | Trạng thái trainers |
| POST | `/api/pipeline/scrape` | Cào dữ liệu manual |
| POST | `/api/pipeline/train` | Train 1 model manual |

### Config

| Method | Endpoint | Mô tả |
|--------|---------|-------|
| GET/POST | `/api/settings/autotrain` | Cấu hình AutoTrain (models + schedule + CPU) |
| GET/POST | `/api/settings/schedule` | Cấu hình Full Pipeline time |
| GET/POST | `/api/settings/payout` | Payout config theo miền |

### Data

| Method | Endpoint | Mô tả |
|--------|---------|-------|
| GET | `/api/predictions/latest` | Tín hiệu PENDING hôm nay |
| GET | `/api/leaderboard` | Bảng xếp hạng + top models |
| GET | `/api/grading/daily?date=YYYY-MM-DD` | Kết quả chấm điểm |
| GET | `/api/grading/history?days=7` | PnL chart data |
| GET | `/api/m4/status` | M4 Meta-Evolution tổng hợp |
| GET | `/api/health` | Health check |

---

## Changelog

### v3.0.1 — 2026-06-26 (Sprint 34 Bug Audit)

**7 bugs được phát hiện và vá:**

| ID | Severity | Mô tả | File |
|----|----------|-------|------|
| B1 | 🔴 Critical | `NameError`: biến `start`/`end` dùng ngoài `if enabled` block | `dinhso_engine.py:_get_train_mode` |
| B2 | 🟠 High | `RUNNING_PROCESSES` memory leak — không dọn process zombie | `dinhso_engine.py:master_dispatcher_job` |
| B3 | 🟠 High | `combo_2_hits`/`combo_3_hits` luôn = 1 (logic sai khái niệm Combo 2/3) | `feature_engineer.py` |
| B4 | 🟡 Medium | GET `/api/settings/autotrain` trả schema v2.0 cũ khi file không tồn tại | `dinhso_engine.py` |
| B5 | 🟡 Medium | Trainer crash silently khi cache cũ thiếu cột `match_3_hits` | `base_stream_trainer.py` |
| B6 | 🟡 Medium | `sorted_dates.index()` O(n²) trong vòng lặp build feature matrix | `feature_engineer.py` |
| B7 | 🟢 Low | CSS `group-hover` không hoạt động do thiếu class `group` ở parent | `AutoTrainManager.jsx` |

**Định nghĩa đúng Combo Target:**
- `combo_2_hits` = 1 nếu `num_str` nháy **≥ 1 lần** trong ngày (đủ điều kiện 1 chân Combo-2)
- `combo_3_hits` = 1 nếu `num_str` nháy **≥ 2 lần** trong ngày (số "nóng" — Combo-3 conviction)

**Action bắt buộc sau patch:** Rebuild Parquet cache bằng `fe.build_dataset(use_cache=False)`.
