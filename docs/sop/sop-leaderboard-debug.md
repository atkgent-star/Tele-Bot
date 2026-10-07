---
title: SOP-FRONTEND-01 - Vận Hành, Debug & Mở Rộng Hệ Thống Leaderboard
description: Quy trình chuẩn để debug, kiểm toán số liệu và mở rộng phân hệ trên Bảng Xếp Hạng Champions (Leaderboard) của Định Số Engine
keywords: [leaderboard, sop, debug, stream-filter, pnl-audit, unit-convention, vnd]
robots: index, follow
---

# 📊 SOP-FRONTEND-01: Vận Hành, Debug & Mở Rộng Hệ Thống Leaderboard

> **Metadata**:
> - **Mã Quy Trình**: `SOP-FRONTEND-01`
> - **Mục Tiêu Cốt Lõi**: Đảm bảo các giá trị tài chính (PnL, MaxDD, Vốn thực bỏ) hiển thị chính xác 100% trên Leaderboard và mọi lần mở rộng phân hệ mới không phá vỡ UI/UX.
> - **Phiên Bản**: 1.0 (Áp dụng từ DinhSo v2.16.1, sau phiên 13-bug QA Audit 2026-09-17)
> - **Tài Liệu Liên Quan**:
>   - [`docs/architecture/system-architecture.md` — ADR-007, ADR-008](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)
>   - [`src/scripts/report_mlops_v2_top10.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_mlops_v2_top10.py)
>   - [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
>   - [`src/frontend_app/src/components/Leaderboard.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/Leaderboard.jsx)

---

## 1. QUY ƯỚC BẤT DI BẤT DỊCH (UNIT CONVENTION — ADR-007)

> **⚠️ Đọc trước khi chỉnh bất kỳ dòng code nào liên quan đến giá trị tài chính.**

```
Backend  →  Toàn bộ giá trị PnL / MaxDD / Vốn luôn là VNĐ nguyên (integer)
Frontend →  Nhận VNĐ nguyên, chia / 1_000_000 để hiển thị đơn vị Triệu ₫
```

| Nguồn | Giá Trị Lưu | Đơn Vị | Ghi Chú |
|---|---|---|---|
| `read_oos_audit()` trong `report_mlops_v2_top10.py` | `net_pnl * 1000.0` | VNĐ | Audit file ghi đơn vị k VNĐ, Python nhân ×1000 khi đọc |
| `INITIAL_BANKROLL * 1000.0` trong `report_mlops_v2_top10.py` | `10_000_000` | VNĐ | `bankroll_base = 10M ₫` |
| `new_max_dd` trong `dinhso_engine.py` | Giá trị VNĐ nguyên | VNĐ | Tính từ `_wfo_daily_pnl` (đã là VNĐ) |
| `Leaderboard.jsx` nhận từ `/api/leaderboard` | VNĐ nguyên | VNĐ | **KHÔNG ĐƯỢC NHÂN THÊM × 1000** |
| Hiển thị cho người dùng | `value / 1_000_000` | Triệu ₫ | VD: `12_500_000 → 12.5M ₫` |

**Lỗi điển hình cần tránh**:
```jsx
// ❌ SAI — Nhân 1000 lần nữa sau khi Backend đã đổi đơn vị
const maxDD = ch.max_dd_vnd < 100_000 ? ch.max_dd_vnd * 1000 : ch.max_dd_vnd;

// ✅ ĐÚNG — Nhận thẳng VNĐ nguyên từ API, chia khi hiển thị
const maxDDDisplay = (ch.max_dd_vnd / 1_000_000).toFixed(2) + "M";
```

---

## 2. QUY TRÌNH SINH LEADERBOARD DATA (Daily Refresh)

### Luồng dữ liệu đầy đủ

```mermaid
graph TD
    A["models_champion/<br/>*_oos_audit.jsonl"] -->|"read_oos_audit()<br/>× 1000 → VNĐ"| B["src/scripts/report_mlops_v2_top10.py"]
    C["dinhso.db<br/>table_model_signals"] -->|"Merge Live Trades"| B
    B -->|"JSON chuẩn VNĐ"| D["cache/holdout_results.json"]
    D -->|"GET /api/leaderboard"| E["src/dinhso_engine.py<br/>FastAPI Endpoint"]
    E -->|"JSON Response"| F["Leaderboard.jsx<br/>React Frontend"]
    F -->|"/ 1_000_000"| G["Bảng hiển thị người dùng<br/>đơn vị Triệu ₫"]
```

### Bước 1: Tạo lại `holdout_results.json`
```powershell
cd "e:\GrowMindset\Dinh so"
python src/scripts/report_mlops_v2_top10.py
```
*Kỳ vọng*: Script thoát với exit code 0, in ra dòng `✅ Exported N champions to cache/holdout_results.json`.

### Bước 2: Kiểm tra JSON hợp lệ
```powershell
python -c "
import json
with open('cache/holdout_results.json') as f:
    data = json.load(f)
print('Champions:', len(data.get('champions', [])))
first = data.get('champions', [{}])[0]
print('PnL VND (should be millions, e.g. 247000):', first.get('pnl_vnd', 'MISSING'))
print('MaxDD VND (should be positive int):', first.get('max_dd_vnd', 'MISSING'))
"
```

### Bước 3: Khởi động lại Backend nếu đang chạy
```powershell
# Restart FastAPI engine để tải holdout_results.json mới
# (Nếu engine auto-reload không trigger)
curl -X POST http://localhost:8000/api/pipeline/stop
python -m src.dinhso_engine
```

---

## 3. QUY TẮC BỘ LỌC STREAM VÀ BADGE (ADR-008)

### 3.1. Bộ lọc Tab Stream trên Frontend

Mỗi phân hệ phải có điều kiện lọc **chính xác và không nhập nhằng**:

```jsx
// Trong Leaderboard.jsx — hàm lọc theo stream tab
const filterByStream = (ch, streamTab) => {
  const name = ch.name.toLowerCase();
  switch (streamTab) {
    case 'match2': return name.includes('match2') || name.includes('m1_match') || name.includes('m2_match') || name.includes('m3_match');
    case 'match3': return name.includes('match3');
    case 'combo2': return name.includes('combo2') || name.includes('cb2');  // ✅ ĐÚNG
    case 'combo3': return name.includes('combo3') || name.includes('cb3');  // ✅ ĐÚNG
    case 'top2':   return name.includes('top2');
    default:       return true; // 'all'
  }
};
// ❌ CẤM: name.includes('combo') — khớp cả combo2 lẫn combo3
// ❌ CẤM: name.includes('match') — khớp cả match2 lẫn match3
```

### 3.2. Hàm Badge Hiển Thị

Mỗi phân hệ phải có màu sắc badge riêng biệt trong `renderStreamBadge()`:

| Phân Hệ | Màu Badge | Hex Code |
|---|---|---|
| Match 2 (`m*_match2`) | Xanh dương | `#3b82f6` |
| Match 3 (`m*_match3`) | Tím fuchsia | `#c026d3` |
| Combo 2 (`*combo2`, `*cb2`) | Xanh lá | `#16a34a` |
| Combo 3 (`*combo3`, `*cb3`) | Cam | `#ea580c` |
| Top 2 (`*top2`) | Vàng | `#ca8a04` |

> **Luật bất di bất dịch**: Khi thêm phân hệ mới (Combo 4, Match 4...), PHẢI thêm case tương ứng vào `renderStreamBadge()` trước khi deploy.

---

## 4. QUY TRÌNH DEBUG SỐ LIỆU SAI TRÊN LEADERBOARD

### Checklist chẩn đoán (theo thứ tự ưu tiên)

#### Bước D1: Kiểm tra Backend source của truth
```powershell
python -c "
import json
with open('cache/holdout_results.json') as f:
    champs = json.load(f).get('champions', [])
for c in champs[:3]:
    print(c['name'], '| PnL:', c.get('pnl_vnd'), '| MaxDD:', c.get('max_dd_vnd'), '| Stream:', c.get('stream'))
"
```
*Nếu PnL có giá trị như 247000 (= 247 nghìn ₫) hoặc 12500000 (= 12.5M ₫) → Backend đúng.*
*Nếu PnL có giá trị như 247 hoặc 12500 → Backend chưa nhân ×1000, kiểm tra `read_oos_audit()`.*

#### Bước D2: Kiểm tra API endpoint response
```powershell
curl http://localhost:8000/api/leaderboard | python -m json.tool | head -30
```

#### Bước D3: Debug stream không xuất hiện đúng tab
Kiểm tra tên model trong JSON:
```powershell
python -c "
import json
with open('cache/holdout_results.json') as f:
    champs = json.load(f).get('champions', [])
for c in champs:
    print(c['name'], '|', c.get('stream'))
"
```
Đối chiếu với bộ lọc trong `Leaderboard.jsx`. Nếu tên có `cb2` nhưng bộ lọc chỉ check `combo2` → sẽ bị bỏ sót.

#### Bước D4: Kiểm tra Console lỗi Frontend
Mở DevTools → Console → Lọc các lỗi `TypeError`, `NaN`, `undefined`.
Lỗi phổ biến: `toFixed is not a function` → thường do `win_rate` là `null` hoặc `NaN`.
```jsx
// Fix: Luôn validate trước khi call toFixed()
const winRateDisplay = (ch.win_rate != null && !isNaN(ch.win_rate))
    ? (ch.win_rate * 100).toFixed(1) + '%'
    : 'N/A';
```

#### Bước D5: Kiểm tra lỗi biến NameError trong report script
Nếu `report_mlops_v2_top10.py` crash với `UnboundLocalError`, nguyên nhân thường là biến `stream` dùng trước khi khởi tạo:
```python
# ✅ ĐÚNG — Khởi tạo stream từ tên file NGAY ĐẦU hàm, trước mọi khối try/except
stream = None
audit_stem = audit_path.stem  # VD: "MB_m1_match2_win_114786_oos_audit"
for known_stream in ALL_STREAMS:
    if known_stream in audit_stem:
        stream = known_stream
        break
```

---

## 5. HƯỚNG DẪN MỞ RỘNG PHÂN HỆ MỚI (Extension Guide)

Khi bổ sung một luồng mô hình mới (VD: `m4_combo4`, `m1_match4`), phải hoàn thành **đầy đủ 5 điểm** sau:

- [ ] **Backend**: Thêm `STREAM_NAME` vào danh sách `ALL_STREAMS` trong `report_mlops_v2_top10.py`
- [ ] **Backend**: Đảm bảo `read_oos_audit()` nhận diện và gán đúng `stream` từ tên file mới
- [ ] **Frontend — Tab Filter**: Thêm case `case 'new_stream':` vào hàm `filterByStream()` với điều kiện chuỗi đặc thù (không dùng prefix chung)
- [ ] **Frontend — Badge**: Thêm case vào `renderStreamBadge()` với màu sắc badge riêng biệt, không trùng với phân hệ khác
- [ ] **Frontend — Expanded Card**: Kiểm tra logic card mở rộng (Combo pairs / Match numbers) có guard tránh crash khi dữ liệu rỗng

---

## 🔗 Tài Liệu Liên Quan
- [ADR-007: Quy Ước Đơn Vị Tiền Tệ](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md#adr-007)
- [ADR-008: Quy Tắc Bộ Lọc Stream](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md#adr-008)
- [System API Reference — /api/leaderboard](file:///e:/GrowMindset/Dinh%20so/docs/api/system-api-reference.md)
- [SOP Vận Hành Tổng Thể](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md)
- [QA Report 2026-09-17 (13-Bug Audit)](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260917-leaderboard-audit.md)
