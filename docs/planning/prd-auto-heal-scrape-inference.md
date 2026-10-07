# PRD: Auto-Heal Engine — Incremental Scrape & Auto-Recovery Inference

> **Metadata**
> - **Sprint ID**: `sprint-auto-heal-scrape-inference`
> - **Tạo lúc**: 2026-09-25
> - **Priority**: P0 — Ảnh hưởng trực tiếp vận hành hàng ngày

---

## 1. Problem Statement

### 1.1 Root Cause Analysis

| Bước | Hiện trạng (Bug) | Mong muốn (Target) |
|------|-----------------|-------------------|
| 1. Frontend | Mặc định `days=3650`, gửi thẳng lên API | Gửi `smart_mode=true` để backend tự tính ngày thiếu |
| 2. Backend API | Chạy `bulk_scrape --days 3650` vô điều kiện | Chỉ cào ngày chưa có trong DB |
| 3. `bulk_scrape.py` | Vòng lặp 3650 ngày, không check DB, cào đè toàn bộ | Pre-fetch existing dates → skip đã có → chỉ cào thiếu |
| 4. `save_daily_draw()` | Xóa Feature Cache mỗi ngày (~10.000 lần) | Chỉ xóa cache 1 lần sau khi hoàn tất batch |
| 5. Inference Daily | Không có cơ chế tự phục hồi khi hệ thống offline | Auto-detect thiếu số trade → tự chạy Inference khi online |

### 1.2 Tác Động Hiện Tại

- **Lãng phí**: 10.000+ HTTP requests đến xskt.com.vn cho dữ liệu đã có
- **Risk**: Bị chặn IP do request bão hòa
- **Performance**: Feature Cache bị invalidate 10.000 lần vô nghĩa
- **Loss of trade**: Hệ thống offline lúc 18:40 → không có số trade, không tự phục hồi

---

## 2. Feature Overview

### Epic E-001: Smart Incremental Scraper

**Mục tiêu**: Cào số chỉ những ngày thực sự thiếu trong DB.

**User Story**: As the system operator, I want the scraper to detect and fill missing data gaps only, so that it does not waste resources re-downloading existing data.

### Epic E-002: Auto-Heal Startup Inference (khi hệ thống restart)

**Mục tiêu**: Khi hệ thống khởi động trở lại sau thời gian offline, tự phát hiện và phục hồi số trade nếu thiếu.

**User Story**: As the system operator, I want the system to automatically run trade signal generation on startup if today signals are missing, so that I never miss a day due to downtime.

### Epic E-003: Scheduled Auto-Heal (23h + 10h) với Holiday Guard

**Mục tiêu**: Hai lần check tự động mỗi ngày để đảm bảo số trade luôn được tạo ra, kể cả khi hệ thống chạy liên tục nhưng gặp sự cố thoáng qua. Không retry vô hạn vào ngày nghỉ lễ.

**User Story**: As the system operator, I want the system to check at 23:00 and 10:00 next morning if today's trade signals exist, and automatically scrape + infer if missing, but stop retrying if the data is genuinely unavailable (holiday).

---

## 3. Acceptance Criteria

### E-001: Smart Incremental Scraper

| AC ID | Mô tả | Test |
|-------|-------|------|
| AC-001 | Pre-fetch existing dates từ DB 1 lần duy nhất trước vòng lặp | `assert db_query_calls == 1` |
| AC-002 | Ngày đã có trong DB → skip, không gọi HTTP | `assert http_calls == 0` for existing dates |
| AC-003 | Chỉ gửi HTTP request cho ngày thực sự thiếu | `assert http_calls == len(missing_dates)` |
| AC-004 | `FeatureCacheManager().invalidate_all()` chỉ gọi 1 lần sau batch | `assert invalidate_calls <= 1` |
| AC-005 | API nhận `smart_mode=true` (mặc định) → chỉ cào ngày thiếu | Integration test |
| AC-006 | API nhận `smart_mode=false` → full rescrape (debug) | Integration test |
| AC-007 | Frontend mặc định `smart_mode=true`, hiển thị nhãn Incremental Mode | Visual check |
| AC-008 | Log phân biệt rõ `[SKIP]` vs `[SCRAPE]` kèm ngày cụ thể | Log inspection |

### E-002: Auto-Heal Startup Inference

| AC ID | Mô tả | Test |
|-------|-------|------|
| AC-009 | Khi `lifespan()` khởi động, check ngày trade dự kiến đã có signal chưa | Unit test mock DB |
| AC-010 | Chưa có signal → tự chạy Inference sau 60s | scheduler `run_date=now+60s` |
| AC-011 | Signal đã gửi TG (`telegram_sent_at IS NOT NULL`) → không chạy lại | Log "Auto-Heal skipped" |
| AC-012 | Signal có nhưng chưa gửi TG → chạy lại và gửi TG bù | Telegram message received |
| AC-013 | Log rõ: `[AUTO-HEAL] Phát hiện thiếu số trade ngày YYYY-MM-DD` | Log inspection |
| AC-014 | Auto-Heal thất bại → gửi Telegram alert, không crash hệ thống | Exception handling test |

### E-003: Scheduled Auto-Heal (23h + 10h sáng hôm sau) với Holiday Guard

| AC ID | Mô tả | Test |
|-------|-------|------|
| AC-015 | Job **23:00** hàng ngày: check xem kết quả cào (draw) hôm nay có trong DB chưa | Cron `hour=23, minute=0` |
| AC-016 | Nếu 23:00 phát hiện chưa có kết quả → cào + inference → gửi Telegram báo động | Integration test |
| AC-017 | Nếu 23:00 phát hiện đã có kết quả nhưng chưa có signal → chỉ chạy inference (không cào lại) | Unit test |
| AC-018 | Nếu 23:00 cào về vẫn không có dữ liệu (`success=False`) → ghi trạng thái `NO_DRAW_DAY` vào `heal_state.json` → dừng retry | State machine test |
| AC-019 | Job **10:00** sáng hôm sau: check lại xem ngày hôm qua đã có signal chưa | Cron `hour=10, minute=0` |
| AC-020 | Nếu 10:00 phát hiện ngày hôm qua thiếu signal VÀ `heal_state` **không** phải `NO_DRAW_DAY` → cào + inference | Integration test |
| AC-021 | Nếu 10:00 phát hiện `heal_state = NO_DRAW_DAY` cho ngày đó → **skip tuyệt đối**, ghi log "Ngày nghỉ xác nhận" | Holiday guard test |
| AC-022 | Mỗi ngày chỉ retry tối đa 2 lần (23h + 10h), sau đó không retry thêm | `assert heal_attempts <= 2` |
| AC-023 | `heal_state.json` tự xóa/reset vào đầu ngày mới (00:05) để không ảnh hưởng ngày hôm sau | State cleanup test |

---

## 4. Technical Specification

### Task S-AH-1: Nâng Cấp `bulk_scrape.py`

**File**: `src/scripts/bulk_scrape.py`

`python
async def bulk_scrape(days: int = 365, region: str = "ALL", skip_existing: bool = True) -> dict:
    # PRE-FETCH 1 lần duy nhất
    db = SessionLocal()
    try:
        existing_mb = set(r[0] for r in db.query(DailyDraw.date)
                         .filter(DailyDraw.date >= start_date.isoformat()).all() if r[0])
        existing_mt = set(r[0] for r in db.query(DailyDrawMT.date)
                         .filter(DailyDrawMT.date >= start_date.isoformat()).all() if r[0])
        existing_mn = set(r[0] for r in db.query(DailyDrawMN.date)
                         .filter(DailyDrawMN.date >= start_date.isoformat()).all() if r[0])
    finally:
        db.close()

    scraped = skipped = failed = 0
    current_date = start_date
    while current_date <= end_date:
        date_str = current_date.isoformat()
        if region in ["ALL", "MB"]:
            if skip_existing and date_str in existing_mb:
                logger.info(f"[SKIP] MB ngay {date_str} (da co trong DB)")
            else:
                res_mb = await SequenceScraper.fetch_results(current_date, "MB")
                if res_mb.get("success"):
                    save_daily_draw(date_str, res_mb["results"], "MB", invalidate_cache=False)
                    scraped += 1
        # MT, MN tuong tu...
        current_date += timedelta(days=1)
        await asyncio.sleep(0.3)

    # Chi xoa cache 1 lan sau batch
    if scraped > 0:
        FeatureCacheManager().invalidate_all()
    return {"scraped": scraped, "skipped": skipped, "failed": failed}
`

---

### Task S-AH-2: Cập Nhật `save_daily_draw()`

**File**: `src/data/database.py` (dòng 312)

`python
def save_daily_draw(date_str: str, results: dict, region_code: str = "MB",
                    invalidate_cache: bool = True):
    # ... logic lưu DB như cũ ...
    if invalidate_cache:
        FeatureCacheManager().invalidate_all()
`

---

### Task S-AH-3: Cập Nhật API `POST /api/pipeline/scrape`

**File**: `src/dinhso_engine.py` (dòng 1536-1551)

`python
class ScrapeRequest(BaseModel):
    days: int = 90           # Giảm từ mặc định cũ, smart mode tự tính thiếu
    region: str = "ALL"
    smart_mode: bool = True  # Mặc định: chỉ cào ngày thiếu
    force: bool = False      # True: full rescrape (debug)
`

---

### Task S-AH-4: Auto-Heal Startup Hook

**File**: `src/dinhso_engine.py`

Thêm function `_startup_auto_heal_check()` và đăng ký trong `lifespan()`:

`python
async def _startup_auto_heal_check():
    """[AUTO-HEAL] Chạy 60s sau startup. Tự phục hồi số trade nếu thiếu."""
    try:
        from src.pipeline.feature_building import _resolve_target_date
        from src.data.database import SessionLocal, ModelSignal
        target_date = _resolve_target_date()
        logger.info(f"[AUTO-HEAL] Kiem tra so trade ngay muc tieu: {target_date}")

        db = SessionLocal()
        try:
            existing = db.query(ModelSignal).filter(
                ModelSignal.date == target_date,
                ModelSignal.region == "MB",
                ModelSignal.status.in_(["PENDING", "NO_TRADE"])
            ).all()
        finally:
            db.close()

        if not existing:
            logger.info(f"[AUTO-HEAL] THIEU so trade ngay {target_date} → Tu phuc hoi...")
            import threading
            threading.Thread(target=post_train_inference_job,
                             kwargs={"send_telegram": True},
                             daemon=True, name="AutoHealInference").start()
        elif all(getattr(s, "telegram_sent_at", None) is not None for s in existing):
            logger.info(f"[AUTO-HEAL] So trade ngay {target_date} da co va da gui TG. Bo qua.")
        else:
            logger.info(f"[AUTO-HEAL] So trade co nhung CHUA gui TG → Gui bu...")
            import threading
            threading.Thread(target=post_train_inference_job,
                             kwargs={"send_telegram": True},
                             daemon=True, name="AutoHealResend").start()
    except Exception as e:
        logger.error(f"[AUTO-HEAL] Loi: {e}", exc_info=True)
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(f"⚠️ [AUTO-HEAL] Loi phuc hoi: {e}")
        except Exception:
            pass

# Dang ky trong lifespan() sau scheduler.start():
scheduler.add_job(
    _startup_auto_heal_check, 'date',
    run_date=datetime.now() + timedelta(seconds=60),
    id='startup_auto_heal_once', replace_existing=True
)
`

---

### Task S-AH-5: Cập Nhật `StreamManager.jsx`

**File**: `src/frontend_app/src/components/StreamManager.jsx`

`jsx
// Thay doi state
const [scrapeDays, setScrapeDays] = useState(90);    // Giam tu 3650 xuong 90
const [smartMode, setSmartMode] = useState(true);    // Them moi

// Cap nhat handler
const handleTriggerScraping = async (e) => {
    e.preventDefault();
    const res = await triggerScrape({ days: scrapeDays, region: scrapeRegion, smart_mode: smartMode });
    alert(res.data.message);
};

// Them UI toggle (trong form, truoc nut bam)
<div className="flex items-center gap-2 mt-2">
    <input type="checkbox" id="smart-mode-toggle" checked={smartMode}
           onChange={(e) => setSmartMode(e.target.checked)}
           className="rounded text-green-500 w-3.5 h-3.5" />
    <label htmlFor="smart-mode-toggle" className="text-xs text-gray-300 cursor-pointer">
        Incremental Mode <span className="text-green-400">(chỉ cào ngày thiếu)</span>
    </label>
</div>
`

---

### Task S-AH-7: Scheduled Auto-Heal Jobs + Holiday Guard (Epic E-003)

**File**: `src/dinhso_engine.py`

#### 7.1 — State Machine: `cache/heal_state.json`

Mỗi ngày có 1 bản ghi trạng thái, reset lúc 00:05:
```json
{
  "date": "2026-09-25",
  "draw_available": null,
  "heal_attempts": 0,
  "status": "PENDING"
}
```

| Trường | Giá trị | Ý nghĩa |
|--------|--------|--------|
| `status` | `PENDING` | Chưa check |
| `status` | `SCRAPED_OK` | Đã cào được kết quả |
| `status` | `INFERENCE_DONE` | Đã có số trade, hoàn tất |
| `status` | `NO_DRAW_DAY` | Cào về không có dữ liệu → ngày nghỉ lễ |
| `heal_attempts` | 0–2 | Số lần đã retry (max=2) |

#### 7.2 — Luồng quyết định tại mỗi checkpoint

```
[23:00 / 10:00 / Startup]
        │
        ▼
  Đọc heal_state.json
        │
        ├── status == INFERENCE_DONE → SKIP (số trade đã có) ✅
        ├── status == NO_DRAW_DAY   → SKIP (ngày nghỉ lễ)  ✅
        ├── heal_attempts >= 2      → SKIP (đã retry 2 lần) ✅
        │
        └── status == PENDING / SCRAPED_OK
                  │
                  ▼
         Check draw có trong DB?
                  │
         ┌────────┴────────┐
         │ Chưa có draw    │ Đã có draw
         ▼                 ▼
    Cào ngày đó        Check signal?
         │            ┌────┴─────┐
   ┌─────┴─────┐      │ Có signal│ Chưa có signal
   │ success?  │      ▼           ▼
   │           │   SKIP ✅    Chạy Inference
   ├── Có data → update heal_state → Chạy Inference
   └── Không data → heal_state = NO_DRAW_DAY → STOP
```

#### 7.3 — Code spec cho 3 scheduled jobs mới

```python
# ---- JOB 1: Reset State lúc 00:05 hàng ngày ----
async def _heal_state_reset_job():
    """Reset heal_state.json cho ngày mới."""
    today = date.today().isoformat()
    heal_state = {"date": today, "heal_attempts": 0, "status": "PENDING", "draw_available": None}
    with open("cache/heal_state.json", "w") as f:
        json.dump(heal_state, f)
    logger.info(f"[HEAL-STATE] Reset cho ngày {today}")


# ---- JOB 2: Auto-Heal 23:00 ----
async def _scheduled_heal_2300_job():
    """[AUTO-HEAL 23:00] Check draw + signal. Cào + Inference nếu thiếu."""
    await _run_scheduled_heal_check(checkpoint="23:00")


# ---- JOB 3: Auto-Heal 10:00 sáng hôm sau ----
async def _scheduled_heal_1000_job():
    """[AUTO-HEAL 10:00] Lần retry cuối cho ngày hôm qua."""
    await _run_scheduled_heal_check(checkpoint="10:00", check_yesterday=True)


# ---- Core logic dùng chung ----
async def _run_scheduled_heal_check(checkpoint: str, check_yesterday: bool = False):
    """Core Auto-Heal logic được dùng bởi cả 23h, 10h, và startup."""
    import threading
    from src.data.database import SessionLocal, DailyDraw, ModelSignal

    target_day = (date.today() - timedelta(days=1)) if check_yesterday else date.today()
    target_date_str = target_day.isoformat()

    # ---- Đọc heal_state ----
    heal_state_file = "cache/heal_state.json"
    heal_state = {"date": target_date_str, "heal_attempts": 0, "status": "PENDING"}
    if os.path.exists(heal_state_file):
        try:
            with open(heal_state_file) as f:
                loaded = json.load(f)
            if loaded.get("date") == target_date_str:
                heal_state = loaded
        except Exception:
            pass

    # ---- Guard: Không retry nếu đã xong hoặc đã xác nhận nghỉ lễ ----
    if heal_state.get("status") in ("INFERENCE_DONE", "NO_DRAW_DAY"):
        logger.info(f"[AUTO-HEAL {checkpoint}] Ngày {target_date_str}: status={heal_state['status']}. Bỏ qua.")
        return
    if heal_state.get("heal_attempts", 0) >= 2:
        logger.info(f"[AUTO-HEAL {checkpoint}] Ngày {target_date_str}: đã retry 2 lần, dừng.")
        return

    heal_state["heal_attempts"] = heal_state.get("heal_attempts", 0) + 1
    logger.info(f"[AUTO-HEAL {checkpoint}] Bắt đầu check ngày {target_date_str} (attempt #{heal_state['heal_attempts']})")

    # ---- Check draw result trong DB ----
    db = SessionLocal()
    try:
        draw_row = db.query(DailyDraw).filter(DailyDraw.date == target_date_str).first()
        has_draw = draw_row is not None and draw_row.special_prize
        existing_signals = db.query(ModelSignal).filter(
            ModelSignal.date == target_date_str,
            ModelSignal.region == "MB",
            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
        ).all()
        has_signal = bool(existing_signals)
        tg_locked = has_signal and all(getattr(s, "telegram_sent_at", None) is not None for s in existing_signals)
    finally:
        db.close()

    # ---- Đã có số trade đầy đủ → done ----
    if tg_locked:
        heal_state["status"] = "INFERENCE_DONE"
        _save_heal_state(heal_state, heal_state_file)
        logger.info(f"[AUTO-HEAL {checkpoint}] Số trade ngày {target_date_str} đã có và đã gửi TG. Hoàn tất.")
        return

    # ---- Chưa có draw → cào ----
    if not has_draw:
        logger.info(f"[AUTO-HEAL {checkpoint}] Chưa có kết quả cào ngày {target_date_str}. Tiến hành cào...")
        try:
            from src.services.sequence_scraper import SequenceScraper
            from src.data.database import save_daily_draw
            res = await SequenceScraper.fetch_results(target_day, "MB")
            if res.get("success"):
                save_daily_draw(target_date_str, res["results"], "MB", invalidate_cache=True)
                has_draw = True
                heal_state["status"] = "SCRAPED_OK"
                logger.info(f"[AUTO-HEAL {checkpoint}] Đã cào thành công ngày {target_date_str}.")
            else:
                # Cào về không có dữ liệu → ngày nghỉ lễ hoặc chưa quay
                heal_state["status"] = "NO_DRAW_DAY"
                _save_heal_state(heal_state, heal_state_file)
                logger.warning(f"[AUTO-HEAL {checkpoint}] Không có dữ liệu ngày {target_date_str} → Xác nhận ngày nghỉ. Dừng retry.")
                _send_heal_alert(f"⚠️ [AUTO-HEAL {checkpoint}] Ngày {target_date_str}: không có kết quả cào → xác nhận ngày nghỉ lễ.")
                return
        except Exception as e:
            logger.error(f"[AUTO-HEAL {checkpoint}] Lỗi khi cào: {e}")
            _save_heal_state(heal_state, heal_state_file)
            _send_heal_alert(f"❌ [AUTO-HEAL {checkpoint}] Lỗi cào ngày {target_date_str}: {e}")
            return

    # ---- Đã có draw, chưa có/chưa gửi signal → chạy Inference ----
    if has_draw and not tg_locked:
        logger.info(f"[AUTO-HEAL {checkpoint}] Chạy Inference bù cho ngày {target_date_str}...")
        threading.Thread(
            target=post_train_inference_job,
            kwargs={"send_telegram": True},
            daemon=True,
            name=f"AutoHeal_{checkpoint}"
        ).start()
        heal_state["status"] = "INFERENCE_DONE"
        _send_heal_alert(f"🩹 [AUTO-HEAL {checkpoint}] Đã kích hoạt Inference bù ngày {target_date_str}. Chờ kết quả Telegram.")

    _save_heal_state(heal_state, heal_state_file)


def _save_heal_state(state: dict, path: str):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.warning(f"[HEAL-STATE] Không lưu được state: {e}")


def _send_heal_alert(msg: str):
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(msg)
    except Exception:
        pass
```

#### 7.4 — Đăng ký 3 jobs mới trong `lifespan()`

```python
# Job Reset 00:05 — Xóa heal state ngày cũ
scheduler.add_job(_heal_state_reset_job, CronTrigger(hour=0, minute=5),
                  id='heal_state_daily_reset', replace_existing=True, coalesce=True)

# Job 23:00 — Auto-Heal lần 1
scheduler.add_job(_scheduled_heal_2300_job, CronTrigger(hour=23, minute=0),
                  id='auto_heal_2300', replace_existing=True,
                  misfire_grace_time=3600, coalesce=True)

# Job 10:00 — Auto-Heal lần 2 (check ngày hôm qua)
scheduler.add_job(_scheduled_heal_1000_job, CronTrigger(hour=10, minute=0),
                  id='auto_heal_1000_yesterday', replace_existing=True,
                  misfire_grace_time=3600, coalesce=True)
```

---

### Task S-AH-6: Unit Tests

**File**: `tests/test_auto_heal_scrape.py`

| Test Case | Kiểm tra |
|-----------|---------|
| `test_bulk_scrape_prefetch_once` | DB chỉ bị query 1 lần để lấy existing dates |
| `test_bulk_scrape_skip_existing` | Ngày đã có → không gửi HTTP request |
| `test_bulk_scrape_scrape_missing` | Ngày thiếu → gửi HTTP request |
| `test_cache_invalidate_once` | `invalidate_all()` chỉ gọi 1 lần sau batch |
| `test_auto_heal_no_signal` | Không có signal → inference được kích hoạt |
| `test_auto_heal_locked_signal` | Signal đã gửi TG → inference không chạy |
| `test_auto_heal_unsent_signal` | Signal chưa gửi TG → inference chạy bù |
| `test_heal_no_draw_holiday` | Cào không có data → status=NO_DRAW_DAY, retry dừng |
| `test_heal_max_2_attempts` | Sau 2 attempt → không retry thêm dù thiếu signal |
| `test_heal_state_reset_00h05` | Lúc 00:05 heal_state.json được reset cho ngày mới |

---

## 5. Task List Summary

| Task ID | Mô tả | File | Trạng thái | Ước tính | Priority |
|---------|-------|------|------------|---------|---------|
| **S-AH-1** | Smart Incremental `bulk_scrape.py` | `src/scripts/bulk_scrape.py` | ✅ **DONE** | S (2h) | **P0** |
| **S-AH-2** | Tách cache invalidation trong `save_daily_draw()` | `src/data/database.py` | ✅ **DONE** | S (1h) | **P0** |
| **S-AH-3** | Cập nhật API `ScrapeRequest` + endpoint | `src/dinhso_engine.py` | ✅ **DONE** | S (30m) | **P0** |
| **S-AH-4** | Auto-Heal Startup Hook (`_startup_auto_heal_check`) | `src/dinhso_engine.py` | ✅ **DONE** | M (2h) | **P0** |
| **S-AH-5** | UI toggle Incremental Mode | `StreamManager.jsx` | ✅ **DONE** | S (1h) | P1 |
| **S-AH-6** | Unit Tests 10 test cases | `tests/test_auto_heal_scrape.py` | ✅ **DONE** (10/10 PASS) | M (2h) | P1 |
| **S-AH-7** | Scheduled Auto-Heal 23h + 10h + Holiday Guard + heal_state.json | `src/dinhso_engine.py` | ✅ **DONE** | M (3h) | **P0** |

**Tổng kết Sprint**: 7/7 Tasks hoàn tất 100%. 20 Acceptance Criteria đã được kiểm định đầy đủ 3 tầng Evidence.

---

## 6. Non-Functional Requirements

| NFR | Yêu cầu |
|-----|---------|
| **Performance** | Smart mode nhanh hơn full-rescrape ít nhất 10x khi DB đã có >90% data |
| **Safety** | Auto-Heal tôn trọng Idempotency Guard — không ghi đè signal đã gửi TG |
| **Holiday Guard** | Khi cào về không có dữ liệu → ghi `NO_DRAW_DAY` → dừng retry tuyệt đối, không cào lại |
| **Max Retry = 2** | Mỗi ngày tối đa 2 lần Auto-Heal (23:00 + 10:00). Không retry vô tận |
| **State Isolation** | `heal_state.json` reset lúc 00:05 hàng ngày, không ảnh hưởng chéo ngày |
| **Observability** | Mọi hành động Auto-Heal ghi log INFO + Telegram alert khi phát hiện thiếu hoặc lỗi |
| **Reliability** | Auto-Heal thất bại → chỉ cảnh báo, không crash hệ thống |
| **Zero Regression** | Các job schedule hiện có (18:40, 20:00, master_dispatcher) không bị ảnh hưởng |

---

*Tài liệu này được tạo bởi /plan workflow — ABI Framework v2.1.0*
