---
title: Phase C — Auto-Evolution Orchestrator Architecture
description: Thiết kế kiến trúc hệ thống tự động hóa vận hành DestinyQuant
created: 2026-05-31
status: ✅ ĐÃ TRIỂN KHAI (APPROVED & DEPLOYED)
author: AI Architect Agent
refs:
  - docs/planning/prd.md (Section 11)
  - docs/architecture/evolution-engine-sop.md
  - docs/stories/sprint-14-phase-c-brief.md
---

# Phase C — Auto-Evolution Orchestrator Architecture

> ✅ **TRẠNG THÁI: ĐÃ TRIỂN KHAI THÀNH CÔNG**
> Kiến trúc đã được Owner phê duyệt và chốt làm Case Study mẫu cho AI Trading. Hướng dẫn vận hành chi tiết xem tại `sprint-14-phase-c-brief.md`.

---

## 1. Bối cảnh & Mục tiêu

### 1.1 Vấn Top hiện tại (Pain Points)
Hiện tại, để vận hành hệ thống DestinyQuant mỗi tuần, Owner phải **tự tay gõ 5+ dòng lệnh** theo đúng trình tự SOP:
```
1. python -m src.scripts.bulk_scrape --days 7 --region ALL
2. python -m src.scripts.astro_aggregator --days 7
3. python -m src.strategy.trainers.trainer_vip_ensemble --region MB
4. python -m src.strategy.holdout_validator --region MB --top 150
5. python scripts/cleanup_models.py
6. python -m src.scripts.ml_inference_runner
```
Nếu quên 1 bước hoặc chạy sai thứ tự → **mất dữ liệu, xóa nhầm model, hoặc deploy model rác**.

### 1.2 Mục tiêu Phase C
1. **Tự động hóa 100%** — Zero-touch operation: không cần gõ lệnh thủ công.
2. **API-first** — Mọi hành động đều có endpoint để Frontend/Tele-Bot gọi.
3. **Observable** — Live log, progress %, trạng thái pipeline luôn sẵn sàng.
4. **Safe** — Không thể chạy 2 pipeline song song (race condition protection).

---

## 2. High-Level Architecture

```
┌───────────────────────────────────────────────────┐
│               CLIENT LAYER                        │
│  ┌─────────────┐  ┌─────────┐  ┌──────────────┐  │
│  │ Web Dashboard│  │Tele Bot │  │ CLI Terminal  │  │
│  │ (Phase E)    │  │ (Có sẵn)│  │ (argparse)   │  │
│  └──────┬──────┘  └────┬────┘  └──────┬───────┘  │
└─────────┼──────────────┼──────────────┼───────────┘
          │ HTTP REST    │ (Future)     │ Direct call
          ▼              ▼              ▼
┌───────────────────────────────────────────────────┐
│         API GATEWAY (FastAPI :8888)                │
│  src/dinhso_engine.py                             │
│  ┌─────────────────────────────────────────────┐  │
│  │ 13 Endpoints:                               │  │
│  │  /api/status      /api/pipeline/trigger     │  │
│  │  /api/config/*    /api/scheduler/*          │  │
│  │  /api/system/info                           │  │
│  └─────────────────────────────────────────────┘  │
│  ┌─────────────────────────────────────────────┐  │
│  │ APScheduler (AsyncIO)                       │  │
│  │  - Daily  19:00 → run_daily_job()           │  │
│  │  - Weekly Sat 02:00 → run_weekly_job()      │  │
│  └─────────────────────────────────────────────┘  │
└──────────────────────┬────────────────────────────┘
                       │ Function call
                       ▼
┌───────────────────────────────────────────────────┐
│         ORCHESTRATOR LAYER                        │
│  src/orchestrator.py                              │
│  ┌─────────────────────────────────────────────┐  │
│  │ Pipeline 5 Bước SOP (tuần tự, có skip):     │  │
│  │  1. step_data_ingestion()    [subprocess]   │  │
│  │  2. step_training()          [subprocess]   │  │
│  │  3. step_holdout_validation()[subprocess]   │  │
│  │  4. step_cleanup()           [subprocess]   │  │
│  │  5. step_inference()         [subprocess]   │  │
│  └─────────────────────────────────────────────┘  │
│  ┌─────────────────────────────────────────────┐  │
│  │ PIPELINE_STATUS (In-memory State)           │  │
│  │  - current_stage: idle|scraping|training|..│  │
│  │  - progress_pct: 0-100                      │  │
│  │  - logs[]: 200 dòng gần nhất               │  │
│  │  - champion_count, last_pnl_report         │  │
│  └─────────────────────────────────────────────┘  │
└──────────────────────┬────────────────────────────┘
                       │ subprocess.run / Popen
                       ▼
┌───────────────────────────────────────────────────┐
│         WORKER LAYER (Subprocess)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐    │
│  │bulk_scrape│  │trainers/ │  │holdout_      │    │
│  │astro_aggr.│  │trainer_* │  │validator     │    │
│  └──────────┘  └──────────┘  └──────────────┘    │
│  ┌──────────┐  ┌──────────────────────────────┐   │
│  │cleanup_  │  │ml_inference_runner           │   │
│  │models    │  │                              │   │
│  └──────────┘  └──────────────────────────────┘   │
└──────────────────────┬────────────────────────────┘
                       │ Read/Write
                       ▼
┌───────────────────────────────────────────────────┐
│         DATA LAYER                                │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐    │
│  │dinhso.db │  │models/   │  │models_       │    │
│  │(SQLite)  │  │(2700+)   │  │champion/     │    │
│  └──────────┘  └──────────┘  └──────────────┘    │
│  ┌──────────┐  ┌──────────────────────────────┐   │
│  │models_   │  │PAYOUT_CONFIG (In-memory)     │   │
│  │archive/  │  │evolutionary_gym.py           │   │
│  └──────────┘  └──────────────────────────────┘   │
└───────────────────────────────────────────────────┘
```

---

## 3. Tech Stack

| Layer | Technology | Lý do chọn |
|-------|-----------|-----------|
| **API Server** | FastAPI (Python) | Đã có trong stack hiện tại. Async, auto-docs (Swagger). |
| **Scheduler** | APScheduler (AsyncIOScheduler) | Nhẹ, không cần broker (Redis/RabbitMQ). Đủ cho single-server. |
| **Process Management** | `subprocess.Popen` | Cách ly trainer bằng process riêng, tránh OOM ảnh hưởng API server. |
| **State Management** | In-memory Dict (`PIPELINE_STATUS`) | Đơn giản, đủ dùng cho single-server. Không cần Redis. |
| **Database** | SQLite (`dinhso.db`) | Giữ nguyên, không thay đổi. |
| **Frontend** | React/Vite (Phase E — chưa triển khai) | Sẽ kết nối qua REST API. |

### Quyết định kiến trúc quan trọng

| # | Quyết định | Lý do | Trade-off |
|---|-----------|-------|-----------|
| AD-1 | Dùng `subprocess` thay vì `multiprocessing` | XGBoost + Optuna cần process riêng để tránh GIL lock và OOM lan truyền | Không share memory → phải giao tiếp qua file/stdout |
| AD-2 | State lưu in-memory, không persist | Đơn giản. Pipeline status chỉ cần trong runtime | Restart server → mất log (chấp nhận được) |
| AD-3 | APScheduler thay vì Celery | Celery cần Redis broker, quá phức tạp cho 2 job đơn giản | Không scale được horizontal (OK cho single-server) |
| AD-4 | Race condition protection bằng stage check | `POST /pipeline/trigger` trả 409 nếu `current_stage != "idle"` | Không phải distributed lock, chỉ OK cho single-server |

---

## 4. API Contracts

### Base URL: `http://localhost:8888`
### Authentication: Chưa có (Phase E sẽ bổ sung JWT)

### 4.1 Pipeline Control

| Method | Endpoint | Mô tả | Request Body |
|--------|----------|-------|-------------|
| `GET` | `/api/status` | Trạng thái pipeline hiện tại | — |
| `GET` | `/api/status/logs?last_n=50` | N dòng log gần nhất | — |
| `POST` | `/api/pipeline/trigger` | Kích hoạt pipeline (nền) | `{mode, days, region, bookmaker, top_holdout, skip_training, skip_cleanup}` |
| `POST` | `/api/pipeline/stop` | Reset pipeline về idle | — |

### 4.2 Config Management

| Method | Endpoint | Mô tả | Request Body |
|--------|----------|-------|-------------|
| `GET` | `/api/config/payout?region=MB&bookmaker=offline` | Lấy config 1 miền | — |
| `GET` | `/api/config/payout/all` | Lấy toàn bộ config | — |
| `PUT` | `/api/config/payout` | Sửa 1 tham số (runtime) | `{region, key, value}` |

### 4.3 System & Scheduler

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `GET` | `/api/health` | Health check (uptime, disk_free_gb, scheduler status) |
| `GET` | `/api/system/info` | Tổng quan (models count, champion count, jobs) |
| `GET` | `/api/scheduler/jobs` | Danh sách scheduled jobs |
| `POST` | `/api/scheduler/pause/{job_id}` | Tạm dừng 1 job |
| `POST` | `/api/scheduler/resume/{job_id}` | Kích hoạt lại 1 job |

### 4.4 Response Format chuẩn

```json
// Success
{ "message": "✅ Pipeline 'daily' đã được kích hoạt.", "mode": "daily" }

// Error
{ "detail": "Pipeline đang bận (stage=training). Vui lòng chờ." }
```

---

## 5. Data Flow (Luồng dữ liệu)

### 5.1 Daily Flow (19:00 hàng ngày)
```
APScheduler trigger
  → run_daily_job()
    → step_data_ingestion(days=1)
      → subprocess: bulk_scrape.py    → dinhso.db
      → subprocess: astro_aggregator  → dinhso.db
    → step_inference()
      → subprocess: ml_inference_runner → stdout (PnL report)
    → PIPELINE_STATUS updated
```

### 5.2 Weekly Flow (Thứ 7, 02:00)
```
APScheduler trigger
  → run_weekly_job()
    → step_data_ingestion(days=7)
    → step_training(regions=["MB","MT","MN"])
      → subprocess × N trainers × 3 regions (parallel Popen)
      → models/*.json created
    → step_holdout_validation(top=150)
      → subprocess × 3 regions
      → models_champion/champion_*.json created
    → step_cleanup()
      → subprocess: cleanup_models.py
      → models_archive/*.json (DNA saved)
      → models/*.json (rác bị xóa)
    → step_inference()
    → PIPELINE_STATUS updated
```

---

## 6. Đánh giá Rủi ro Kỹ thuật

### Risk 1: OOM khi chạy nhiều Trainer song song
- **Impact:** 🔴 HIGH — Server crash, mất toàn bộ pipeline progress
- **Likelihood:** MEDIUM (tùy thuộc RAM server)
- **Mitigation:** Mỗi Trainer chạy trong subprocess riêng. Nếu 1 trainer OOM, chỉ process đó chết, API server vẫn sống. Có `timeout=3600s` để tự kill.
- **TODO:** Thêm `max_concurrent_trainers` config để giới hạn số lượng chạy song song.

### Risk 2: Race Condition — 2 Pipeline chạy đồng thời
- **Impact:** 🔴 HIGH — Models bị ghi đè, cleanup xóa nhầm
- **Likelihood:** LOW (đã có check `current_stage != "idle"`)
- **Mitigation:** API trả 409 Conflict nếu pipeline đang chạy. Frontend hiển thị trạng thái bận.
- **TODO:** Nâng cấp lên file lock (`flock`) nếu cần chạy multi-instance.

### Risk 3: Payout Config chỉ lưu in-memory
- **Impact:** 🟡 MEDIUM — Restart server → mất config đã sửa qua API
- **Likelihood:** HIGH (server restart thường xuyên khi dev)
- **Mitigation hiện tại:** Config mặc định hardcode trong `evolutionary_gym.py`.
- **TODO (Phase E):** Persist config vào `dinhso.db` hoặc file `config.json`.

### Risk 4: Không có Authentication
- **Impact:** 🔴 HIGH — Ai cũng có thể trigger pipeline hoặc sửa config
- **Likelihood:** LOW (chạy localhost, chưa expose ra internet)
- **Mitigation:** Chỉ bind `127.0.0.1`. Phase E sẽ thêm JWT auth.

### Risk 5: Thiếu Hệ Thống Cảnh Báo Chủ Động (Alerting)
- **Impact:** 🔴 HIGH — Pipeline thất bại (ví dụ: cào data lỗi, OOM) mà Owner không hay biết, ảnh hưởng đến quyết định chốt số hôm sau.
- **Likelihood:** MEDIUM
- **Mitigation:**
  1. Tích hợp gửi thông báo qua Telegram Bot ngay khi `step_*` trả về lỗi.
  2. Implement `GET /api/health` phục vụ cho external monitoring tool (UptimeKuma, PM2).
- **TODO:** Cập nhật `orchestrator.py` để móc nối `DinhSoBotLogic` vào khối `except`.

### Risk 6: Đầy Ổ Cứng (Disk Space Exhaustion)
- **Impact:** 🔴 HIGH — Quá trình lưu Model XGBoost thất bại, DB corrupt.
- **Likelihood:** HIGH (10 năm data + 10.000 model sinh ra trong một vòng).
- **Mitigation:**
  1. Bổ sung Disk Guard Check trước khi chạy `run_full_pipeline`: Từ chối chạy nếu dung lượng trống < 2GB.
  2. Nếu chạm ngưỡng 2GB trong lúc đang chạy, trigger cảnh báo Telegram khẩn cấp.

---

## 7. Ports & Processes

| Service | Port | File | Mô tả |
|---------|------|------|-------|
| Telegram Bot | 8000 | `src/main.py` | Polling bot, chạy độc lập |
| DinhSo Engine | 8888 | `src/dinhso_engine.py` | FastAPI + Scheduler + Pipeline API |

**Lệnh khởi chạy:**
```bash
# Terminal 1: Telegram Bot (giữ nguyên)
uvicorn src.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: Evolution Engine (MỚI)
uvicorn src.dinhso_engine:app --host 127.0.0.1 --port 8888 --reload
```

---

## 8. Checklist Phê duyệt

> Owner hãy đánh dấu ✅ hoặc ❌ cho từng mục:

- [ ] **Kiến trúc tổng thể** (Section 2): Đồng ý cách phân tầng Client → API → Orchestrator → Worker → Data?
- [ ] **Tech Stack** (Section 3): Đồng ý dùng FastAPI + APScheduler + subprocess?
- [ ] **API Contracts** (Section 4): Đồng ý 13 endpoints + `/api/health`?
- [ ] **Lịch trình** (Section 5): Đồng ý Daily 19:00, Weekly Sat 02:00?
- [ ] **Rủi ro & Alerting** (Section 6): Chấp nhận các risk và giải pháp Alert Telegram/Disk Monitor?
- [ ] **Port 8888** (Section 7): Đồng ý chạy riêng trên port 8888, tách biệt Tele-Bot?

> Sau khi Owner phê duyệt, Phase C sẽ chuyển trạng thái sang **APPROVED** và sẵn sàng deploy.
