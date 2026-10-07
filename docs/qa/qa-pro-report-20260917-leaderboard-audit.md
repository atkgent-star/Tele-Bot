---
title: QA Pro Report 2026-09-17 - Leaderboard 13-Bug Audit & Hardening
description: Báo cáo kiểm toán độc lập và khắc phục triệt để 13 lỗi tài chính, logic và UI trên hệ thống Leaderboard Champions (DinhSo v2.16.1)
keywords: [qa-pro, leaderboard, bug-audit, unit-convention, stream-filter, vnd, hardening]
robots: index, follow
---

# 🛡️ QA Pro Report — Leaderboard 13-Bug Audit (2026-09-17)

> **Metadata**:
> - **Mã Báo Cáo**: `QA-LB-20260917`
> - **Phiên Bản Sau Vá**: v2.16.1
> - **Thời Gian**: 2026-09-17T14:00:00+07:00 → 2026-09-17T23:58:00+07:00
> - **Kết Quả**: ✅ **ALL CLEAR** — Vitest 5/5 PASS | Vite Build Exit 0 | 0 Taxonomy Violations | 0 Remaining Bugs

---

## 📋 Tổng Quan Phạm Vi Kiểm Toán

Phiên kiểm toán này bao gồm 3 vòng rà soát liên tiếp:
1. **Vòng 1 — QA-Pro (10 bugs)**: Phát hiện từ quét tự động và kiểm tra manual bộ thông số Leaderboard.
2. **Vòng 2 — Leaderboard Calc Audit (kiểm tra công thức)**: Xác minh tất cả phép tính (MaxDD %, PRUDEX, Bankroll, Vốn thực bỏ) bằng tay.
3. **Vòng 3 — Final Audit (3 bugs sót)**: Phát hiện 3 lỗi còn lại sau Vòng 1: NameError biến `stream`, COMBO2 filter cross-contamination, Match3 badge missing.

---

## 🐛 Danh Sách 13 Bugs — Phân Loại & Kết Quả

### Nhóm 1: Lỗi Tính Toán Tài Chính (Financial Calculation Bugs)

| ID | File | Lỗi | Fix | Mức Độ |
|---|---|---|---|---|
| CALC-BUG-2 | `report_mlops_v2_top10.py` | `bankroll_base` dùng k VNĐ thay vì VNĐ nguyên → MaxDD %, PRUDEX bị lệch 1000× | Thêm `× 1000.0` khi gán `bankroll_base = INITIAL_BANKROLL * 1000.0` | 🔴 Critical |
| CALC-BUG-3 | `Leaderboard.jsx` | Frontend nhân thêm `× 1000` với MaxDD đã là VNĐ → sai lệch 1.000.000× | Xóa đoạn `ch.max_dd_vnd < 100_000 ? ch.max_dd_vnd * 1000 : ch.max_dd_vnd` | 🔴 Critical |

### Nhóm 2: Lỗi Logic Backend (Backend Logic Bugs)

| ID | File | Lỗi | Fix | Mức Độ |
|---|---|---|---|---|
| BUG-LB-1 | `dinhso_engine.py` | `datetime.now()` không có timezone → trả về giờ UTC thay vì UTC+7, `latest_active_date` sai 1 ngày | Dùng `datetime.now(_VN_TZ)` với `_VN_TZ = timezone(timedelta(hours=7))` | 🟠 High |
| BUG-5 | `dinhso_engine.py` | Logic `latest_active_date` không gán từ DB query result | Sửa gán `latest_active_date = latest_db_date` đúng chỗ | 🟠 High |
| BUG-LB-3 | `report_mlops_v2_top10.py` | `vault_6m_pnl` được gán giá trị rác khi không có live data | Đổi `vault_6m_pnl = None` khi chưa có live data | 🟡 Medium |
| BUG-LB-6 | `report_mlops_v2_top10.py` | `is_live_active = True` và `live_trade_status = 'ACTIVE'` ngay cả khi chưa có live trade | Đổi `is_live_active = False`, `live_trade_status = 'READY'` khi 0 trades | 🟡 Medium |

### Nhóm 3: Lỗi Logic Frontend (Frontend Logic Bugs)

| ID | File | Lỗi | Fix | Mức Độ |
|---|---|---|---|---|
| BUG-LB-2 | `Leaderboard.jsx` | `rank` hardcode theo index mảng gốc, không cập nhật khi sort/filter → rank sai sau khi sắp xếp | Tính `rank = idx + 1` từ `processedChampions.indexOf()` sau filter | 🟡 Medium |
| BUG-LB-4 | `ChampionContext.jsx` | Điều kiện khớp stream `qM === cM` gây false positive giữa các module chéo | Tinh chỉnh `isStreamMatch()` bảo vệ khớp đúng module | 🟡 Medium |
| BUG-LB-5 | `Leaderboard.jsx` | Expanded card Combo 2 không có guard `alreadyPairs` → crash khi pairs rỗng | Thêm `Set<string>` guard `alreadyPairs` trước vòng lặp render pairs | 🟡 Medium |
| BUG-LB-7 | `Leaderboard.jsx` | `win_rate.toFixed(1)` crash với `TypeError` khi `win_rate` là `null` | Thêm điều kiện `win_rate != null && !isNaN(win_rate)` trước `toFixed(1)` | 🟡 Medium |

### Nhóm 4: Bugs Phát Hiện ở Final Audit (3 Lỗi Sót)

| ID | File | Lỗi | Fix | Mức Độ |
|---|---|---|---|---|
| FINAL-1 | `report_mlops_v2_top10.py` | `UnboundLocalError: name 'stream' used before assignment` trong khối fallback `_threshold.json` của `read_oos_audit()` | Khởi tạo `stream` từ tên file (`audit_path.stem`) ngay đầu hàm, trước mọi khối try/except | 🔴 Critical |
| FINAL-2 | `Leaderboard.jsx` | Tab bộ lọc COMBO 2 hiển thị lẫn COMBO 3 do dùng `includes('combo')` | Đổi thành `includes('combo2') \|\| includes('cb2')` | 🟠 High |
| FINAL-3 | `Leaderboard.jsx` | Match 3 không có badge riêng trong `renderStreamBadge()`, rơi vào default case hiển thị "M" xám | Thêm case Match 3 → badge màu tím fuchsia `#c026d3` | 🟡 Medium |

---

## ✅ Kết Quả Kiểm Định Sau Vá

### Backend
```
python src/scripts/report_mlops_v2_top10.py
→ Exit Code: 0
→ Generated: cache/holdout_results.json (14 champions)
→ No NameError, No UnboundLocalError
```

### Frontend Build
```
cd src/frontend_app && npm run build
→ vite build: 2369 modules bundled
→ Exit Code: 0 (No TypeErrors)
```

### Unit Tests
```
cd src/frontend_app && npm run test:gate
→ Test Suite: 5/5 PASS
→ Test Files: 2 passed
→ Vitest v1.x
```

### Taxonomy Guard
```
python tools/taxonomy_guard.py
→ [PASS] Source code is clean. No sensitive words found.
```

---

## 📐 Quy Ước Kiến Trúc Đã Thiết Lập Sau Phiên Này

Từ phiên QA-Pro này, hai ADR mới đã được thiết lập chính thức:
- **[ADR-007]**: Quy ước đơn vị tiền tệ một chiều Backend→Frontend — Xem [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)
- **[ADR-008]**: Quy tắc bộ lọc stream tường minh trên Frontend — Xem [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)

Đồng thời, SOP mới đã được tạo: [`docs/sop/sop-leaderboard-debug.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-leaderboard-debug.md)

---

## 🔗 Tài Liệu Liên Quan
- [SOP Leaderboard Debug & Extension](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-leaderboard-debug.md)
- [System Architecture — ADR-007 & ADR-008](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)
- [System API Reference — /api/leaderboard](file:///e:/GrowMindset/Dinh%20so/docs/api/system-api-reference.md)
