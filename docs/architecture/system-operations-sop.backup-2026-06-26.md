# SOP: Vận Hành Hệ Thống DinhSo MLOps V2

---
**Phiên bản**: 2.0.0  
**Cập nhật lần cuối**: 2026-06-26  
**Trạng thái**: ✅ ACTIVE — Áp dụng từ Sprint 32  
**File thay thế**: `evolution-engine-sop.md` (Đã lỗi thời, Sprint 14-19)

---

## 1. Tổng Quan Kiến Trúc

```
┌─────────────────────────────────────────────────────────────────────┐
│                       DINHSO MLOPS V2                               │
│                                                                     │
│  [SCRAPE] → [CACHE] → [TRAIN] → [PROMOTE] → [INFER] → [SIGNAL DB] │
│                                                    ↓                │
│                                           [DASHBOARD] + [TELEGRAM]  │
└─────────────────────────────────────────────────────────────────────┘
```

### Các thành phần cốt lõi

| Thành phần | File | Mô tả |
|---|---|---|
| **Master Orchestrator** | `src/dinhso_engine.py` | FastAPI server + APScheduler + Round-Robin Dispatcher |
| **Feature Engineer** | `src/strategy/feature_engineer.py` | Xây dựng Feature Matrix (Parquet) |
| **Model Registry** | `src/mlops/model_registry.py` | Quản lý Champion Models |
| **Inference Pipeline** | `src/scripts/ml_inference_runner.py` | Dự báo hàng ngày |
| **Grading Engine** | `src/strategy/grading_engine.py` | Chấm điểm thực tế sau khi có KQ |
| **Dashboard** | `src/frontend_app/` | React UI tại `http://localhost:5174` |
| **Config Train** | `autotrain_config.json` | Danh sách model + giờ chạy Round-Robin |

---

## 2. Lịch Vận Hành Hàng Ngày

```
00:00 ──────── Round-Robin Auto-Train BẮT ĐẦU (nếu start_hour=0, end_hour=0)
               → Cày vòng lặp các luồng trong autotrain_config.json
               → Mỗi model được 45 phút (TIME_PER_MODEL_MINUTES=45)

16:00 ──────── ml_inference_runner.py CHẠY THỦ CÔNG (hoặc qua scheduler)
               → Nạp Champion Models → Dự báo → Lưu DB → Gửi Telegram

18:30 ──────── KQ lottery draw công bố
               → scrape thủ công hoặc scheduler tự cào

~18:35 ─────── grading_engine.py AUTO-TRIGGER
               → Chấm điểm tín hiệu PENDING của ngày → Cập nhật PnL
```

---

## 3. BƯỚC 1 — Cào Dữ Liệu (Scrape)

### 3.1 Cào thủ công (On-demand)

```bash
# Cào 30 ngày gần nhất, tất cả miền
python -m src.scripts.bulk_scrape --days 30 --region ALL

# Cào đặc trưng Bát Tự / Kỳ Môn
python -m src.scripts.astro_aggregator --days 30
```

### 3.2 Cào qua Dashboard API

```
POST http://localhost:8888/api/pipeline/scrape
Body: {"days": 30, "region": "ALL"}
```

### 3.3 Kiểm tra kết quả cào

```bash
# Xem số lượng bản ghi trong DB
python -c "from src.data.database import SessionLocal, DailyDraw; db=SessionLocal(); print(db.query(DailyDraw).count()); db.close()"
```

**Kết quả mong đợi**: Bảng `daily_draws` có đủ dữ liệu MB từ 2018 đến hôm nay.

---

## 4. BƯỚC 2 — Xây Dựng Feature Matrix (Cache)

Feature Matrix là file Parquet được cache tại:
```
cache/features/{hash_md5}.parquet
```

### 4.1 Rebuild toàn bộ cache (khi dữ liệu cào mới)

```bash
# Bắt buộc rebuild: thêm cờ use_cache=False trong lệnh gọi
python -c "from src.strategy.feature_engineer import FeatureEngineer; fe = FeatureEngineer(); fe.build_dataset(region_code='MB', use_cache=False)"
```

### 4.2 Kiểm tra cache hiện tại

```bash
Get-ChildItem "cache\features" -Filter "*.parquet" | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name, LastWriteTime, Length
```

**Kết quả mong đợi**: File Parquet khoảng 50-200MB, được tạo gần đây.

### 4.3 Các cột Target có trong dataset hiện tại

| Cột | Ý nghĩa | Tồn tại? |
|---|---|---|
| `match_2_hits` | Số xuất hiện trong TẤT CẢ các giải (2 số cuối) | ✅ |
| `is_top_2` | Số trùng 2 số cuối Giải Đặc Biệt | ✅ |
| `match_3_hits` | Số xuất hiện 3 số cuối tất cả giải | ❌ Chưa có |
| `is_top_3` | Số trùng 3 số cuối Giải ĐB | ❌ Chưa có |
| `combo_2_hits` | Bộ đôi xuất hiện cùng ngày | ❌ Chưa có |
| `combo_3_hits` | Bộ ba xuất hiện cùng ngày | ❌ Chưa có |

> [!WARNING]
> Vì `match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits` chưa tồn tại trong dataset, `base_stream_trainer.py` hiện đang dùng `target_map` tạm thời (map match3/top3/combo về `match_2_hits`/`is_top_2`). Đây là workaround có chủ ý, cần được fix ở Sprint tiếp theo.

---

## 5. BƯỚC 3 — Huấn Luyện Models (Train)

### 5.1 Cấu hình Auto-Train (autotrain_config.json)

```json
{
    "start_hour": 0,
    "end_hour": 0,       // 0,0 = chạy 24/7
    "models": [
        "m1_combo2", "m1_combo3",
        "m2_combo2", "m2_combo3",
        "m3_combo2", "m3_combo3",
        "m8_consensus",
        "m4_meta_evolution"
    ]
}
```

**Quản lý qua Dashboard**: `http://localhost:5174` → Tab "AutoTrain"  
**Hoặc API**:
```
GET  http://localhost:8888/api/settings/autotrain
POST http://localhost:8888/api/settings/autotrain
```

### 5.2 Danh sách đầy đủ các Model trong TRAINER_SCRIPT_MAP

| Model ID | Trainer Script | Module | Status |
|---|---|---|---|
| `m1_match2` | `trainer_match2.py` | m1 | ⚠️ Chưa trong autotrain_config |
| `m1_match3` | `trainer_match3.py` | m1 | ⚠️ Chưa trong autotrain_config |
| `m1_top2` | `trainer_top2.py` | m1 | ⚠️ Chưa trong autotrain_config |
| `m1_top3` | `trainer_top3.py` | m1 | ⚠️ Chưa trong autotrain_config |
| `m1_combo2` | `trainer_combo2.py` | m1 | ✅ Đang chạy |
| `m1_combo3` | `trainer_combo3.py` | m1 | ✅ Đang chạy |
| `m2_match2..combo3` | (tương tự m1) | m2 | ⚠️ Chỉ combo đang chạy |
| `m3_match2..combo3` | (tương tự m1) | m3 | ⚠️ Chỉ combo đang chạy |
| `m8_consensus` | `trainer_m8_consensus.py` | — | ✅ Đang chạy |
| `m4_meta_evolution` | `train_m4_meta.py` | — | ✅ Đang chạy |
| `l3_cang` | `trainer_center_digit.py` | — | ⚠️ Có trong MAP, chưa trong config |
| `3_cang` | `trainer_top3_legacy.py` | — | ⚠️ Có trong MAP, chưa trong config |

### 5.3 Round-Robin hoạt động như thế nào?

```
Mỗi 1 phút: master_dispatcher_job() chạy
    → Đọc autotrain_config.json
    → Kiểm tra giờ hiện tại có trong khung không
    → Nếu trainer hiện tại đã chạy quá 45 phút → KILL và chuyển sang model tiếp theo
    → Spawn subprocess: python -m src.strategy.trainers.trainer_combo2 --loops 999 --module m1
```

### 5.4 Xem log train

```bash
# Log của server (bao gồm log Round-Robin)
Get-Content "dinhso_engine.log" -Tail 50 -Wait

# Hoặc qua Dashboard WebSocket: http://localhost:5174 → Tab "Logs"
```

### 5.5 Train thủ công một model cụ thể

```bash
# Ví dụ: train m1_match2 (1 vòng)
python -m src.strategy.trainers.trainer_match2 --module m1 --loops 1 --region MB

# Ví dụ: train M4 Meta-Evolution
python -m src.scripts.train_m4_meta
```

**Hoặc qua Dashboard API**:
```
POST http://localhost:8888/api/pipeline/train
Body: {"stream": "m1_match2", "optuna_loops": 1}
```

---

## 6. BƯỚC 4 — Kết Quả Train (Where to See)

### 6.1 Champion Models đã được Promote

```
models_champion/
├── MB_m1_match2_win_1234567.json        ← Model XGBoost đã export
├── MB_m1_match2_win_1234567_threshold.json  ← Ngưỡng tối ưu (ML-decided)
├── MB_m1_combo2_win_...json
└── ...
```

```bash
# Xem danh sách models được promote gần nhất
Get-ChildItem "models_champion" -Filter "MB_*.json" | Where-Object {$_.Name -notlike "*threshold*"} | Sort-Object LastWriteTime -Descending | Select-Object Name, LastWriteTime -First 20
```

### 6.2 ModelRegistry (Hệ thống quản lý model)

```bash
# Xem danh sách model đang được Registry quản lý
python -c "from src.mlops.model_registry import ModelRegistry; r=ModelRegistry(); print(r.list_available_models())"
```

### 6.3 Leaderboard trên Dashboard

```
http://localhost:5174 → Tab "Leaderboard"
```

API tương ứng:
```
GET http://localhost:8888/api/leaderboard
```

### 6.4 Top 10 Experts (Báo cáo PnL theo model)

```bash
python -m src.scripts.report_mlops_v2_top10
# Hoặc
python -m src.scripts.report_top10_experts
```

---

## 7. BƯỚC 5 — Dự Báo Hàng Ngày (Inference)

### 7.1 Chạy Inference thủ công (16:00 mỗi ngày)

```bash
python -m src.scripts.ml_inference_runner
```

### 7.2 Quy trình Inference (6 Phase)

```
PHASE 1: Load M1+M2+M3 Champion Models từ ModelRegistry
PHASE 2: Chạy M3 On-The-Fly (AutoRegressive inference)
PHASE 3: Build Feature Matrix cho ngày dự báo (100 số × tất cả features)
PHASE 4: Predict → thu thập xác suất cho 100 số → Kelly Allocation
PHASE 5: Lưu tín hiệu vào DB (bảng table_model_signals, status=PENDING)
PHASE 4.8: M8 Consensus (chạy sau khi đã lưu M1/M2/M3)
PHASE 4.5: M4 Meta-Evolution (tổng hợp cuối cùng)
PHASE 6: Gửi Telegram Report + Auto-trigger Grading
```

### 7.3 Kết quả dự báo lưu ở đâu?

**Database**: Bảng `table_model_signals` trong `dinhso.db`

| Cột | Ý nghĩa |
|---|---|
| `date` | Ngày dự báo |
| `model_name` | Tên model (vd: `m1_match2`, `m8_consensus`) |
| `predicted_numbers` | JSON array các số dự báo: `["41", "68", "78"]` |
| `confidence_score` | Điểm tin cậy trung bình |
| `status` | `PENDING` → `HIT` / `MISS` sau khi chấm điểm |

### 7.4 Xem kết quả dự báo hiện tại

**Dashboard**: `http://localhost:5174` → Tab "Overview" hoặc "Leaderboard"

**API**:
```
GET http://localhost:8888/api/predictions/latest
GET http://localhost:8888/api/leaderboard
```

**Truy vấn trực tiếp DB**:
```bash
python -c "
from src.data.database import SessionLocal, ModelSignal
import json
db = SessionLocal()
signals = db.query(ModelSignal).filter(ModelSignal.status=='PENDING').order_by(ModelSignal.date.desc()).limit(20).all()
for s in signals:
    print(s.date, s.model_name, json.loads(s.predicted_numbers), f'{s.confidence_score:.3f}')
db.close()
"
```

---

## 8. BƯỚC 6 — Chấm Điểm Thực Tế (Grading)

### 8.1 Auto-trigger (tự động sau Inference)

Khi `ml_inference_runner.py` chạy xong, nó tự gọi `evaluate_daily_predictions()` để chấm điểm các tín hiệu PENDING của các ngày đã có KQ.

### 8.2 Chấm điểm thủ công

```bash
python -c "from src.strategy.grading_engine import evaluate_daily_predictions; graded = evaluate_daily_predictions(); print(f'Đã chấm {graded} tín hiệu')"
```

### 8.3 Xem PnL

```
GET http://localhost:8888/api/pnl/summary
```

---

## 9. BƯỚC 7 — Khuyến Nghị Trade (Signal Output)

### 9.1 Telegram

Sau mỗi lần Inference, bot Telegram tự gửi báo cáo gồm:
- Top picks từ M4 Consensus
- Breakdown theo từng model (M1, M2, M3, M8)
- Kelly Sizing (% vốn khuyến nghị)

**Cấu hình Telegram**: `http://localhost:5174` → Tab "Settings" → Bot Token

### 9.2 Dashboard React

```
http://localhost:5174
├── Overview    → Tổng quan tín hiệu PENDING hôm nay
├── Leaderboard → Bảng xếp hạng model + số dự báo
├── Grading     → Lịch sử chấm điểm + PnL
├── StreamMgr   → Quản lý luồng train (Start/Stop từng model)
├── AutoTrain   → Cấu hình autotrain_config.json
└── Logs        → Live logs WebSocket
```

### 9.3 API lấy khuyến nghị

```
GET http://localhost:8888/api/predictions/latest     → Tín hiệu hôm nay
GET http://localhost:8888/api/leaderboard            → Leaderboard + số chốt
GET http://localhost:8888/api/m4/status              → M4 Meta-Evolution tổng hợp
GET http://localhost:8888/api/vltk/consensus         → Top K từ VLTK consensus
```

---

## 10. Khởi Động Hệ Thống

### 10.1 Khởi động Server (FastAPI + Scheduler)

```bash
# Từ thư mục gốc dự án (e:\GrowMindset\Dinh so\)
.venv\Scripts\python.exe -m uvicorn src.dinhso_engine:app --host 0.0.0.0 --port 8888 --reload --reload-dir src
```

### 10.2 Khởi động Dashboard (Dev mode)

```bash
cd src\frontend_app
npm run dev
# Dashboard chạy tại: http://localhost:5174
```

### 10.3 Kiểm tra hệ thống đang chạy

```bash
# Kiểm tra port 8888
Test-NetConnection -ComputerName localhost -Port 8888

# Kiểm tra API health
Invoke-WebRequest -Uri http://localhost:8888/ -UseBasicParsing
```

---

## 11. Xử Lý Sự Cố (Troubleshooting)

| Triệu chứng | Nguyên nhân | Xử lý |
|---|---|---|
| Dashboard không cập nhật | Frontend cache | F5 hoặc Ctrl+Shift+R |
| Trainer không chạy | autotrain_config.json không đúng giờ | Kiểm tra `start_hour`/`end_hour`, set 0/0 để chạy 24/7 |
| M8 không promote | Chưa có `__main__` block | File đã được vá, restart uvicorn |
| Train xong không thấy model | TIME_PER_MODEL quá ngắn | Đã tăng lên 45 phút — `TIME_PER_MODEL_MINUTES=45` |
| Uvicorn không reload | Windows file watcher lỗi | Ctrl+C rồi chạy lại lệnh uvicorn |
| Terminal bị treo | Windows QuickEdit Mode | Nhấn ESC hoặc Enter để unfreeze |
| encode error emoji | CP1252 | Dùng `cmd /c "set PYTHONIOENCODING=utf-8 && python ..."` |

---

## 12. Known Issues & Roadmap

### Đang tồn tại (chưa fix)

| Issue | Mô tả | Ưu tiên |
|---|---|---|
| **Target columns thiếu** | Dataset Parquet không có `match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits` → base_stream_trainer dùng workaround | 🔴 High |
| **autotrain_config thiếu model** | Chỉ có combo đang train, các luồng match2/top2/match3/top3 chưa được thêm vào | 🔴 High |
| **M3 dataset đặc biệt** | m3_ features dùng prefix `m3_` trong Parquet, cần xác nhận tách đúng | 🟡 Medium |

### Đã fix trong session này (2026-06-26)

- ✅ `TIME_PER_MODEL_MINUTES`: 12 → 45 phút
- ✅ `autotrain_config.json`: Đảo thứ tự M8 lên trước M4
- ✅ `trainer_m8_consensus.py`: Thêm `__main__` block
- ✅ `dinhso_engine.py`: Fix flatten JSON cho M3 predictions
