---
title: SOP — Auto-Heal Engine v2.13.4
description: Quy trình vận hành chuẩn (SOP) và Runbook xử lý sự cố cho hệ thống Auto-Heal Engine. Dành cho Operator/On-call Engineer.
keywords: [sop, auto-heal, runbook, operations, v2.13.4, holiday-guard]
version: 2.13.4
date: 2026-09-25
related:
  - docs/architecture/auto-heal-engine-architecture.md
  - docs/releases/RELEASE_NOTES_v2.13.4.md
---

# 🛡️ SOP — Auto-Heal Engine (v2.13.4)

> **Đối tượng**: Operator / On-call Engineer  
> **Phạm vi**: Vận hành hàng ngày, xử lý sự cố, giám sát trạng thái Auto-Heal  
> **Tham chiếu kiến trúc**: [`docs/architecture/auto-heal-engine-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/auto-heal-engine-architecture.md)

---

## 1. Quy Trình Vận Hành Hàng Ngày (Normal Day Operations)

### Timeline chuẩn một ngày giao dịch

```
18:00  Web nguồn công bố kết quả Match
       └─ Hệ thống chạy pipeline inference tự động (nếu cấu hình)

23:00  scheduled_heal_23h_job() tự động kích hoạt
       └─ Kiểm tra: đã có số trade hôm nay chưa?
       └─ Nếu chưa: cào bù + inference bù

00:05  heal_state_reset_job() reset trạng thái → PENDING cho ngày mới

10:00  scheduled_heal_10h_job() safety net
       └─ Kiểm tra ngày HÔM QUA còn thiếu không (sau đêm mất điện/mạng)
```

### Kiểm tra trạng thái nhanh

```powershell
# Xem trạng thái heal_state hiện tại
Get-Content "e:\GrowMindset\Dinh so\cache\heal_state.json" | ConvertFrom-Json

# Xem log của engine (tail 50 dòng cuối)
Get-Content "e:\GrowMindset\Dinh so\dinhso_engine.log" -Tail 50
```

**Trạng thái bình thường vào cuối ngày:**
```json
{
  "date": "2026-09-25",
  "heal_attempts": 0,
  "status": "INFERENCE_DONE",
  "draw_available": true
}
```

---

## 2. Runbook Xử Lý Sự Cố (Incident Runbook)

### Sự cố 1: `status = ABORTED` (heal 2 lần vẫn không có số)

**Triệu chứng**: `heal_attempts >= 2`, `status = ABORTED` trong `heal_state.json`

**Nguyên nhân thường gặp**:
- Web nguồn bị sập hoàn toàn (không phải ngày lễ)
- Mạng bị block IP do scraping quá nhiều
- DB bị locked hoặc full

**Bước xử lý**:
```powershell
# B1: Kiểm tra web nguồn thủ công (thay URL phù hợp)
Invoke-WebRequest -Uri "https://[web-nguon]/ket-qua" -UseBasicParsing

# B2: Nếu web OK, reset heal_state thủ công
$state = @{
    date = (Get-Date -Format "yyyy-MM-dd")
    heal_attempts = 0
    status = "PENDING"
    draw_available = $null
}
$state | ConvertTo-Json | Set-Content "cache\heal_state.json" -Encoding UTF8

# B3: Cào thủ công
python -m src.scripts.bulk_scrape --days 3 --skip-existing

# B4: Chạy inference thủ công
python -m src.scripts.ml_inference_runner
```

---

### Sự cố 2: `status = NO_DRAW_DAY` (ngày lễ hoặc không có kết quả)

**Triệu chứng**: `status = NO_DRAW_DAY`, Telegram nhận cảnh báo "không có kết quả"

**Đây là HÀNH VI ĐÚNG cho ngày nghỉ lễ.** Không cần can thiệp.

**Xác nhận đây là ngày lễ**:
- Kiểm tra lịch Match (Tết Nguyên Đán, ngày nghỉ đặc biệt)
- Nếu xác nhận = ngày lễ → `NO_DRAW_DAY` là chính xác, hệ thống sẽ tự reset vào 00:05 hôm sau

**Nếu KHÔNG phải ngày lễ** (web lỗi kỹ thuật):
```powershell
# Reset thủ công và cào lại
$state = @{ date = (Get-Date -Format "yyyy-MM-dd"); heal_attempts = 0; status = "PENDING"; draw_available = $null }
$state | ConvertTo-Json | Set-Content "cache\heal_state.json" -Encoding UTF8
python -m src.scripts.bulk_scrape --days 1 --force
```

---

### Sự cố 3: Engine khởi động lại nhưng Startup Hook không chạy

**Triệu chứng**: Log không thấy `[AutoHeal-Startup]`, số trade không được phục hồi sau restart

**Kiểm tra**:
```powershell
# Kiểm tra log startup hook
Select-String -Path "dinhso_engine.log" -Pattern "AutoHeal-Startup|startup_auto_heal"

# Xem 100 dòng log gần nhất
Get-Content "dinhso_engine.log" -Tail 100
```

**Nguyên nhân và fix**:
- Nếu log thấy exception → Xem stack trace, thường do DB path sai hoặc Telegram token hết hạn
- Nếu không thấy log gì → Engine chưa khởi động đủ 60s, chờ thêm
- Nếu engine crashed < 60s → Startup Hook không bao giờ chạy → Cần khởi động lại

```powershell
# Khởi động lại engine
.\\start-backend.ps1
# Chờ 90 giây, sau đó kiểm tra log
Start-Sleep 90
Select-String -Path "dinhso_engine.log" -Pattern "AutoHeal-Startup"
```

---

### Sự cố 4: Số trade có nhưng Telegram không nhận được

**Triệu chứng**: DB có số trade (`signals` table có data hôm nay), nhưng Telegram bot im lặng

**Kiểm tra**:
```python
# Kiểm tra DB trực tiếp
import sqlite3
conn = sqlite3.connect("dinhso.db")
today = "2026-09-25"
rows = conn.execute(
    "SELECT stream, trade_numbers, telegram_sent_at FROM model_signals WHERE draw_date=?", 
    (today,)
).fetchall()
for r in rows:
    print(r)
```

**Nếu `telegram_sent_at IS NULL`**: Startup Hook sẽ phát hiện và resend tự động khi khởi động lại.

**Nếu cần gửi thủ công ngay**:
```powershell
python -m src.scripts.ml_inference_runner --resend-only
```

---

## 3. Cào Thủ Công (Manual Scraping Guide)

### Cào bù ngày thiếu (chế độ thông thường)

```powershell
# Cào 90 ngày gần nhất, tự động bỏ qua ngày đã có
python -m src.scripts.bulk_scrape --days 90 --skip-existing
```

### Cào đè toàn bộ (debug / khôi phục sau lỗi)

```powershell
# Cẩn thận: sẽ ghi đè dữ liệu đã có
python -m src.scripts.bulk_scrape --days 90 --force
```

### Cào chỉ 1 ngày cụ thể

```powershell
# Cào lại ngày 2026-09-24
python -m src.scripts.bulk_scrape --days 1 --force --start-date 2026-09-24
```

### Kiểm tra kết quả cào

```powershell
# Xem log cào (tìm các dòng SKIP vs SCRAPED)
Select-String -Path "dinhso_engine.log" -Pattern "\[SKIP\]|\[SCRAPED\]|\[ERROR\]" | Select-Object -Last 50
```

---

## 4. Giám Sát Dashboard

Các chỉ số cần theo dõi trên Dashboard React (SSE real-time):

| Chỉ số | Bình thường | Cần chú ý |
|--------|------------|----------|
| Auto-Heal Status | `INFERENCE_DONE` | `ABORTED` hoặc `PENDING` sau 23:05 |
| Heal Attempts | 0 hoặc 1 | >= 2 trong ngày |
| Draw Available | `true` | `false` sau 20:00 (web có thể chậm) |
| Last Heal At | Trong vòng 24h | Không có trong > 25h |

---

## 5. Checklist Hàng Ngày (Daily Ops Checklist)

```
□ 18:30  Telegram nhận kết quả suy luận hôm nay?
□ 23:05  heal_state.json → status = INFERENCE_DONE?
□ Sáng   Dashboard → Auto-Heal Status = INFERENCE_DONE?
□ Nếu NO → Thực hiện Runbook Sự Cố theo mục 2 ở trên
```

---

## 6. Cấu Hình Thay Đổi (Configuration Reference)

Các tham số có thể điều chỉnh trong `src/dinhso_engine.py`:

| Tham số | Giá trị hiện tại | Mô tả |
|---------|-----------------|-------|
| `STARTUP_HEAL_DELAY_SECONDS` | 60 | Delay sau startup trước khi chạy hook |
| `MAX_HEAL_ATTEMPTS` | 2 | Số lần retry tối đa trong ngày |
| `HEAL_23H_CRON` | `hour=23, minute=0` | Giờ chạy check tối |
| `HEAL_10H_CRON` | `hour=10, minute=0` | Giờ chạy safety net sáng |
| `HEAL_STATE_RESET_CRON` | `hour=0, minute=5` | Giờ reset state hàng ngày |

---

## 7. Tài Liệu Liên Quan

| Tài liệu | Mô tả |
|----------|-------|
| [`docs/architecture/auto-heal-engine-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/auto-heal-engine-architecture.md) | Kiến trúc kỹ thuật, ADRs, State Machine diagram |
| [`docs/releases/RELEASE_NOTES_v2.13.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/releases/RELEASE_NOTES_v2.13.4.md) | Release notes đầy đủ |
| [`docs/sop/system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md) | SOP vận hành tổng thể hệ thống |

---

*SOP này được sinh bởi `/dockit` — ABI Framework v2.1.0*
*Cập nhật lần cuối: 2026-09-25 | Phiên bản: 2.13.4*
