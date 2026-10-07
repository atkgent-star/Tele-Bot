---
title: Auto-Heal Engine Architecture v2.13.4
description: Kiến trúc chi tiết hệ thống Auto-Heal Engine gồm Smart Incremental Scraper, Startup Recovery Hook, Scheduled Inference State Machine và Holiday Guard
keywords: [auto-heal, smart-scraper, holiday-guard, state-machine, architecture, v2.13.4]
version: 2.13.4
date: 2026-09-25
related:
  - docs/sop/sop-auto-heal-engine.md
  - docs/planning/prd-auto-heal-scrape-inference.md
  - docs/releases/RELEASE_NOTES_v2.13.4.md
---

# 🩹 Auto-Heal Engine — Kiến Trúc Hệ Thống (v2.13.4)

> **Mục tiêu cốt lõi (Why)**: Đảm bảo hệ thống Dinh Số **luôn có số trade** mỗi ngày giao dịch, kể cả khi bị mất điện, mạng chập chờn, hoặc web nguồn chậm trả kết quả — mà không cần operator can thiệp thủ công.
> **Nguyên tắc thiết kế**: Idempotent (không sinh số trùng), Bounded Retry (chống vòng lặp vô tận), Holiday-aware (nhận biết ngày nghỉ lễ).

---

## 1. Tổng Quan Kiến Trúc (High-Level Architecture)

Luồng chính của Auto-Heal Engine:

```
DinhSo Engine (FastAPI + APScheduler)
  │
  ├── [+60s startup]  startup_auto_heal_once()
  ├── [00:05 daily]   heal_state_reset_job()     → Reset → PENDING
  ├── [23:00 daily]   scheduled_heal_23h_job()   → Kiểm tra kết quả tối
  └── [10:00 daily]   scheduled_heal_10h_job()   → Safety net sáng hôm sau

        All jobs ↓
   _check_and_heal(target_date)
     1. Đọc heal_state.json (guard: attempts >= 2 → STOP)
     2. Query DB: có số trade chưa?
        ├─ CÓ + sent Telegram  → Skip (Idempotent ✓)
        ├─ CÓ + chưa sent      → AutoHealResend
        └─ KHÔNG               → Scrape + Inference
     3. Ghi heal_state.json
        ├─ draw=True  → INFERENCE_DONE
        └─ draw=False → NO_DRAW_DAY (ngày lễ)

     Triggers:
       bulk_scrape.py (Smart Incremental)
       post_train_inference_job (background thread)
       cache/heal_state.json (state store)
```

---

## 2. Sơ Đồ State Machine (Holiday Guard)

Vòng đời trạng thái mỗi ngày:

```
  00:05 → PENDING (reset)
      │
      ├─ startup / 23h / 10h trigger → _check_and_heal()
      │
      ├─ attempts >= 2?
      │    YES → ABORTED (operator cần kiểm tra)
      │    NO  → bulk_scrape()
      │              ├─ draw available? YES → Inference → INFERENCE_DONE
      │              └─ draw available? NO  → NO_DRAW_DAY (ngày lễ, stop)
      │
      └─ heal_attempts += 1
```

**Bảng trạng thái:**

| State | Ý nghĩa | Hành động tiếp theo |
|-------|---------|---------------------|
| `PENDING` | Chưa xử lý (reset hàng ngày 00:05) | Chờ trigger (startup/23h/10h) |
| `INFERENCE_DONE` | Đã sinh số trade + gửi Telegram thành công | Bỏ qua mọi trigger tiếp theo |
| `NO_DRAW_DAY` | Web nguồn không có kết quả (ngày lễ/nghỉ) | Stop retry, cảnh báo Telegram |
| `ABORTED` | Đã retry >= 2 lần vẫn thất bại | Operator cần kiểm tra thủ công |

---

## 3. Smart Incremental Scraper

### 3.1 Vấn đề cũ (Why we changed it)

Trước v2.13.4, mỗi lần "Kích hoạt cào số" sẽ gửi HTTP request tới web nguồn cho **toàn bộ N ngày**, kể cả ngày đã có trong DB — gây lãng phí tài nguyên, nguy cơ bị block IP, và `FeatureCacheManager.invalidate_all()` bị gọi hàng trăm lần vô nghĩa.

### 3.2 Luồng mới (bulk_scrape.py)

```python
async def bulk_scrape(days=365, region="ALL", skip_existing=True):
    # Step 1: Pre-fetch TẤT CẢ ngày đã có — 1 query duy nhất
    existing_dates: set[str] = db.get_existing_draw_dates(region)

    new_dates_scraped = []
    for date in date_range:
        if skip_existing and date in existing_dates:
            log("[SKIP] date already in DB")   # Không gửi HTTP
            continue
        result = await scrape_single(date)
        if result.success:
            db.save_daily_draw(date, result, invalidate_cache=False)  # Defer cache
            new_dates_scraped.append(date)

    # Step 2: Invalidate cache 1 lần duy nhất sau batch
    if new_dates_scraped:
        FeatureCacheManager().invalidate_all()
```

### 3.3 Hiệu suất đạt được

| Chỉ số | Trước v2.13.4 | Sau v2.13.4 |
|--------|--------------|-------------|
| HTTP requests / run (365 ngày) | 365 | Chỉ ngày còn thiếu |
| `invalidate_all()` calls / run | ~365 | 1 |
| DB pre-fetch (10 năm dữ liệu) | N/A | **4.56 ms** |
| Nguy cơ bị block IP | Cao | Tối thiểu |

---

## 4. Scheduled Jobs Registry

Tất cả jobs đăng ký trong **FastAPI lifespan context**:

| Job | Thời gian | Mục đích |
|-----|-----------|---------|
| `heal_state_reset_job` | 00:05 | Reset `heal_state.json` → `PENDING` cho ngày mới |
| `scheduled_heal_23h_job` | 23:00 | Check kết quả trong ngày, kích hoạt bù nếu thiếu |
| `scheduled_heal_10h_job` | 10:00 | Safety net ngày D-1 (sau đêm mất điện/mạng) |
| `startup_auto_heal_once` | +60s sau start | Phục hồi tức thì sau restart |

---

## 5. Startup Auto-Heal Hook

Tại sao delay 60s? APScheduler, DB connection pool, và Telegram bot session cần thời gian warm-up. Kích hoạt ngay sẽ gây race condition.

```
startup → asyncio.sleep(60) → startup_auto_heal_once()
  │
  ├─ Đọc heal_state.json
  ├─ DB query: signals hôm nay?
  │   ├─ CÓ + telegram_sent_at NOT NULL → Skip (Idempotent)
  │   ├─ CÓ + telegram_sent_at NULL     → _resend_telegram_only()
  │   └─ KHÔNG                          → _full_heal_pipeline()
  └─ Cập nhật heal_state.json
```

---

## 6. Cấu Trúc `heal_state.json`

File tại `cache/heal_state.json`:

```json
{
  "date": "2026-09-25",
  "heal_attempts": 1,
  "status": "INFERENCE_DONE",
  "draw_available": true,
  "last_heal_at": "2026-09-25T23:05:32",
  "notes": "Auto-healed via scheduled_heal_23h_job"
}
```

| Field | Kiểu | Mô tả |
|-------|------|-------|
| `date` | string YYYY-MM-DD | Ngày đang được track |
| `heal_attempts` | int | Số lần đã heal trong ngày |
| `status` | enum | PENDING / INFERENCE_DONE / NO_DRAW_DAY / ABORTED |
| `draw_available` | bool/null | Kết quả Match đã cào được chưa |
| `last_heal_at` | ISO datetime | Timestamp lần heal cuối |
| `notes` | string | Job nào trigger (để debug) |

---

## 7. API Endpoint Liên Quan

| Endpoint | Method | Mô tả |
|----------|--------|-------|
| `POST /api/pipeline/scrape` | POST | Trigger scrape thủ công (tham số: `smart_mode`, `days`, `region`) |
| `GET /api/pipeline/status` | GET | Xem trạng thái pipeline và heal_state hiện tại |
| `GET /api/stream/dashboard` | GET SSE | Real-time stream trạng thái Auto-Heal lên Dashboard |

---

## 8. ADR — Architecture Decision Records

### ADR-001: `heal_state.json` thay vì DB column

**Context**: Cần lưu trạng thái retry ngày hiện tại.
**Decision**: File JSON nhẹ trong `cache/` thay vì column SQLite.
**Rationale**: Trạng thái là ephemeral (reset hàng ngày) — không cần tính bền vững DB. Dễ debug thủ công. Tránh schema migration.
**Trade-off**: Không có audit trail dài hạn. Engine logs đã capture đầy đủ.

### ADR-002: Delay 60s cho Startup Hook

**Context**: Startup Hook cần DB, Telegram, APScheduler sẵn sàng.
**Decision**: `asyncio.sleep(60)` trong coroutine background.
**Alternative rejected**: Polling `is_ready` flag — phức tạp hơn, dễ deadlock.

### ADR-003: Hard cap `heal_attempts >= 2`

**Context**: Nếu web nguồn chết, không retry vô tận tốn CPU.
**Decision**: 2 attempts/ngày (23h + 10h sáng hôm sau).
**Rationale**: Operator có đủ thời gian phản ứng nếu cả hai thất bại.

---

## 9. Tài Liệu Liên Quan

| Tài liệu | Mô tả |
|----------|-------|
| [`docs/sop/sop-auto-heal-engine.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-auto-heal-engine.md) | SOP vận hành và Runbook sự cố |
| [`docs/planning/prd-auto-heal-scrape-inference.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/prd-auto-heal-scrape-inference.md) | PRD gốc (3 Epics, 7 Tasks) |
| [`docs/releases/RELEASE_NOTES_v2.13.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/releases/RELEASE_NOTES_v2.13.4.md) | Release notes đầy đủ |
| [`docs/qa/qa-pro-report-20260925-auto-heal-scrape-inference.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260925-auto-heal-scrape-inference.md) | QA Pro 10 tầng Institutional |
| [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) | Kiến trúc tổng thể hệ thống |

---

*Tài liệu này được sinh bởi `/dockit` — ABI Framework v2.1.0*
*Cập nhật lần cuối: 2026-09-25 | Phiên bản: 2.13.4*
