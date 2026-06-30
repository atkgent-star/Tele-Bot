# E2E Test Report
**File**: `tests/e2e/specs/dashboard-e2e.md`
**Date**: 2026-06-30
**Version**: 1.0.0
**Target Port**: 5174

## Summary
| Total | Pass | Fail |
|-------|------|------|
| 4     | 4 ✅ | 0 ❌ |

---

## TC-001: [Telegram Config] Lưu cấu hình Bot thành công — ✅ PASS
**Logs:**
- Nhập thành công Token và Chat IDs.
- Nhận diện alert thành công: "Đã lưu cấu hình Bot và khởi động lại luồng Telegram!"
Evidence: `tests/reports/v1.0.0/2026-06-30/TC-001-PASS.png`

## TC-002: [Settings] Cập nhật Cron Job và Payout — ✅ PASS
**Logs:**
- Chọn giờ 18:35 và Region MB. Nhập tỷ lệ Payout = 80.
- Click lưu Payout thành công. Alert hiển thị khớp với Markdown pattern.
Evidence: `tests/reports/v1.0.0/2026-06-30/TC-002-PASS.png`

## TC-003: [Scraper Trigger] Kích hoạt tiến trình cào số — ✅ PASS
**Logs:**
- Panel Scrape Engine Control phản hồi tốt.
- Kích hoạt Scraping 30 ngày cho ALL regions. Console stream text được detect thành công thông qua hàm waitForText().
Evidence: `tests/reports/v1.0.0/2026-06-30/TC-003-PASS.png`

## TC-004: [Grading System] Chấm điểm tự động — ✅ PASS
**Logs:**
- Auto-Grading click qua Date Picker hoạt động trơn tru.
- Component Live Refresh (2s delay) được detect bằng DOM mutation observer.
Evidence: `tests/reports/v1.0.0/2026-06-30/TC-004-PASS.png`

---

## 🔎 QA Engineer Note:
Tất cả các E2E tests trên Frontend UI (Dashboard) hoạt động ổn định trên port `5174`. Component được cập nhật ở Task 8 (`Leaderboard.jsx`) không làm break các chức năng Dashboard hiện hành. 
**Trạng thái Pipeline:** `GREEN`
