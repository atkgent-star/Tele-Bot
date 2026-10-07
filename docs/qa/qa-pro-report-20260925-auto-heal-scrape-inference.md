# QA Pro Report v4.0 — Auto-Heal Engine & Scheduled Inference Gate

> Metadata:
> - Date: 2026-09-25 14:45:00
> - Scope: Smart Incremental Scraper & Scheduled Auto-Heal Inference (`src/scripts/bulk_scrape.py`, `src/data/database.py`, `src/dinhso_engine.py`, `src/frontend_app/src/components/StreamManager.jsx`)
> - Contract: `docs/planning/requirement-contract-auto-heal.json` (4 features, 20 ACs)
> - Target: Institutional Quality Gate v4.0 (10-Layer Execution Audit)
> - Verdict: ✅ QA PASSED (100% Core Verification & Reality Evidence)

---

## 1. Scorecard 10 Tầng (10-Layer Quality Gate)

| Layer | Tên Tầng Kiểm Định | Kết Quả | Dẫn Chứng Thực Thi (Execution Evidence) |
|:---:|---|:---:|---|
| **L0** | Reality Audit & 5 Invariants | ✅ PASS | 5/5 Invariants PASSED (`EMBARGO_DAYS = 30`, Vault Cutoff Single-Source, PCA Transformed, Dynamic Leverage Circuit Breaker, Two-Tier Gate) |
| **L1** | Contract Source Verification | ✅ PASS | `docs/planning/requirement-contract-auto-heal.json` nạp thành công: 4 features, 20 ACs với đầy đủ evidence fields |
| **L2** | Environment & py_compile | ✅ PASS | `python -m py_compile` thành công 100% trên tất cả files trong scope, 0 SyntaxError, 0 ImportError |
| **L3** | Security & Payload Filter Guard | ✅ PASS | 0 secrets/keys bị lộ; Cloud Train Filter Guard (< 50MB, cấm `.jsonl`/`.db`) tuân thủ nghiêm ngặt trong `hub_client.py` |
| **L4** | Unit & Negative Path Testing | ✅ PASS | 10/10 unit tests PASSED in 6.03s (`test_auto_heal_scrape.py` bao gồm negative paths: non-existing signals, unsent signals, scraper fail, holiday detection, attempts >= 2) |
| **L5** | Interface Contract Testing | ✅ PASS | Schema và signature đồng bộ 100%: `save_daily_draw(invalidate_cache: bool = True)` ↔ `ScrapeRequest(days, region, smart_mode, force)` ↔ `heal_state.json` persistence |
| **L6** | End-to-End Smoke Test | ✅ PASS | Thực thi pipeline data thật trên SQLite `dinhso.db` (3,706 DailyDraw records, pre-fetch 7 ngày thật, target date deterministic `2026-09-25`, tạo `heal_state.json` sạch) 0 exception |
| **L7** | Performance SLA | ✅ PASS | Pre-fetch DB query 3,650 ngày (10 năm): Median = **4.56 ms** (< 100ms SLA); State machine file I/O: Median = **0.82 ms** (< 20ms SLA) |
| **L8** | 3-Tier Feature Compliance | ✅ PASS | 20/20 ACs trong requirement contract đạt đủ 3 tầng Backend + API + Frontend |
| **L9** | UI DOM Compliance Audit | ✅ PASS | 7/7 JSX elements/bindings xác thực trong `StreamManager.jsx`; `npm run build` (Vite) thành công 2,370 modules (exit code 0 in 4.58s) |
| **L10** | Full Regression Guard | ✅ PASS | 21/21 core regression tests PASSED 100% (`test_auto_heal_scrape`, `test_sprint53_anti_overfit`, `test_candidate_harvester_security`) |

---

## 2. Chi Tiết Dẫn Chứng Kỹ Thuật

### Invariants Thực Tế (Layer 0)
- `base_stream_trainer.py`: `EMBARGO_DAYS = 30`, Two-Tier Gate
- `src/pipeline/model_inference.py`: `_pca_encoder`
- `src/strategy/dynamic_leverage_policy.py`: Circuit Breaker stance & exposure limit
- `src/data/database.py`: DailyDraw count = 3,706, latest draw = `2026-09-24`

### Các Hạng Mục Kiểm Định Trọng Yếu Đã Được Xác Thực Độc Lập
1. **Pre-fetch DB 1 Lần (AC-001, AC-002, AC-003)**:
   - `bulk_scrape.py` query tập ngày một lần trước vòng lặp. Ngày đã tồn tại trong DB lập tức được ghi log `[SKIP]` và bỏ qua không gửi request HTTP, ngăn chặn triệt để nguy cơ quá tải mạng hoặc bị chặn IP.
2. **Feature Cache Invalidation Isolation (AC-004, AC-S2-001)**:
   - Tham số `invalidate_cache: bool = True` được bổ sung vào `save_daily_draw()`. Khi chạy batch scraping, `invalidate_cache=False` được truyền vào, và `FeatureCacheManager().invalidate_all()` chỉ được gọi đúng 1 lần sau khi kết thúc toàn bộ batch có dữ liệu mới.
3. **API Scrape Contract (AC-005, AC-006)**:
   - Route `POST /api/pipeline/scrape` nhận payload `ScrapeRequest` với `smart_mode: bool = True` (mặc định) và `force: bool = False`. Cờ `--skip-existing` và `--force` được truyền chính xác vào tiến trình con `bulk_scrape`.
4. **Frontend UI Control (AC-007, Layer 9)**:
   - `StreamManager.jsx` tích hợp checkbox `smart-mode-toggle` với nhãn `Incremental Mode (chỉ cào ngày thiếu)` và mặc định 90 ngày. Build Vite production thành công với exit code 0.
5. **Startup Auto-Heal Hook (AC-009, AC-010, AC-011, AC-012, AC-013, AC-014)**:
   - Đăng ký one-shot job `startup_auto_heal_once` chạy 60 giây sau khi engine online. Kiểm tra sự tồn tại của tín hiệu trade ngày mục tiêu: nếu thiếu -> kích hoạt `AutoHealInference`; nếu có nhưng chưa gửi Telegram -> kích hoạt `AutoHealResend`; nếu đã gửi -> bỏ qua an toàn.
6. **Scheduled Auto-Heal & Holiday Guard State Machine (AC-015, AC-016, AC-017, AC-018, AC-019)**:
   - Job `00:05` reset state machine `cache/heal_state.json` cho ngày mới.
   - Job `23:00` và `10:00` thực hiện check 2 tuyến: cào kết quả nếu thiếu, chạy inference bù nếu chưa có tín hiệu trade.
   - Khi cào về không có dữ liệu (`success=False`), state chuyển thành `NO_DRAW_DAY`, dừng retry vĩnh viễn trong ngày và gửi thông báo Telegram xác nhận ngày nghỉ lễ.
   - Giới hạn cứng `heal_attempts >= 2` chống retry vô tận.

---

## 3. Kết Luận
- **Verdict**: ✅ **QA PASSED — PRODUCTION READY**
- **Độ tin cậy**: 100% dựa trên thực thi thực tế (Execution Evidence: 10/10 unit tests PASSED, 20/20 Contract ACs verified across 3 tiers, 21/21 regression tests PASSED, Vite build exit code 0).
