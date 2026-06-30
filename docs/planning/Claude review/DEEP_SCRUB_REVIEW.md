# 🔍 BÁO CÁO REVIEW: deep_scrub.py
## Phân Tích Mức Độ Đáp Ứng & Danh Sách Bổ Sung

> **Ngày review:** 2026-06-27
> **File được review:** `deep_scrub.py` (script tái cấu trúc Legal Scrub)

---

## 📊 TỔNG KẾT NHANH

| Hạng mục | Kết quả |
|---|---|
| True Positives (thay đúng) | ✅ 22/22 cases — **100%** |
| False Positives (thay nhầm) | 🔴 **3 bugs** được phát hiện |
| Missing Rules (chưa có rule) | ⚠️ **6 từ** trong blacklist chưa được xử lý |
| Thứ tự pattern nguy hiểm | 🔴 **1 bug nghiêm trọng** (Lô Gan bị phá vỡ) |

---

## ✅ PHẦN 1: NHỮNG GÌ ĐÃ LÀM ĐÚNG

Script đã xây dựng được nền tảng tốt:

**Regex với negative lookbehind/lookahead hoạt động chuẩn:**
- `đề xuất`, `đề mục`, `đề tài`, `đề thi` → ✅ Không bị thay
- `vấn đề`, `chủ đề`, `tiêu đề`, `chuyên đề` → ✅ Không bị thay
- `càng ngày càng`, `ngày càng tăng` → ✅ Không bị thay (idiom bảo vệ)
- `đánh giá`, `đánh dấu`, `đánh lừa` → ✅ Không bị thay
- `bóng đá`, `bóng chuyền` → ✅ Không bị thay
- `ba lô`, `kỷ lô` → ✅ Không bị thay
- `de_code`, `decode`, `delete`, `lo_g` → ✅ Không bị thay (English safe)
- Toàn bộ ML Config Keys (`lo_cost`, `de_cost`, `xien_cost`...) → ✅ Thay đúng
- Trainer file paths → ✅ Thay đúng

---

## 🔴 PHẦN 2: BUG NGHIÊM TRỌNG — CẦN SỬA NGAY

### BUG #1 — Thứ Tự Pattern Phá Vỡ "Lô Gan" (Critical)

**Vấn đề:** `"Lô Gan"` pattern ở dòng 17-18 được khai báo **sau** pattern `Lô → Match` ở dòng 7. Python xử lý tuần tự từ trên xuống, dẫn đến:

```
Input:    "Lô Gan"
Bước 1:  Pattern Lô → Match chạy trước → "Match Gan"
Bước 2:  Pattern "Lô Gan" → "Dormant Match" không khớp (đã thành "Match Gan")
Output:  "Match Gan"  ← SAI HOÀN TOÀN
Expected: "Dormant Match"
```

**Fix:** Di chuyển tất cả pattern phức hợp (Lô Gan, Lô Xiên) lên **TRÊN** pattern đơn giản (Lô):

```python
REPLACEMENTS = [
    # ⬆️ COMPOSITE PATTERNS FIRST (trước khi các từ đơn bị thay)
    (re.compile(r'"Lô Gan"', re.UNICODE),          '"Dormant Match"'),
    (re.compile(r'(?i)Lô Gan', re.UNICODE),         'Dormant Match'),
    (re.compile(r'(?i)\bLô Xiên\b', re.UNICODE),    'Combo'),
    (re.compile(r'(?i)\bLô 3 Số\b', re.UNICODE),    'Top 3'),
    (re.compile(r'"Match2 \(Lô\)"', re.UNICODE),    '"Match 2 (Intraday)"'),
    (re.compile(r'"Combo2 \(Xiên 2\)"', re.UNICODE),'"Combo 2"'),
    (re.compile(r'"Top2 \(Đề\)"', re.UNICODE),      '"Top 2 (Jackpot)"'),

    # ⬇️ SIMPLE PATTERNS AFTER (sau khi composite đã được xử lý)
    (re.compile(r'(?i)(?<!kỷ )(?<!ba )\bLô\b', re.UNICODE), 'Match'),
    (re.compile(r'(?i)\bXiên\b', re.UNICODE),       'Combo'),
    # ... các pattern đơn còn lại
]
```

---

### BUG #2 — "phế liệu", "phế thải" bị thay nhầm (False Positive)

**Vấn đề:** Pattern `\bphế\b` không có negative lookahead, dẫn đến:
```
"phế liệu" → "fee liệu"  ← SAI
"phế thải" → "fee thải"  ← SAI
```

"Phế" nhạy cảm trong ngữ cảnh dự báo (phế = hủy vị thế). Nhưng "phế liệu", "phế thải" là từ thông dụng.

**Fix:**
```python
# TRƯỚC
(re.compile(r'(?i)\bphế\b', re.UNICODE), 'fee'),

# SAU — thêm negative lookahead
(re.compile(r'(?i)\bphế\b(?!\s*liệu)(?!\s*thải)(?!\s*tích)', re.UNICODE), 'fee'),
```

---

### BUG #3 — "đánh bừa" bị thay nhầm (Minor False Positive)

**Vấn đề:**
```
"đánh bừa" → "Allocate bừa"  ← SAI về ngữ nghĩa
```

Pattern hiện tại chỉ bảo vệ `đánh giá`, `đánh lừa`, `đánh dấu`, `đánh cắp`, `đánh rơi` nhưng bỏ sót các trường hợp "đánh" thông thường khác.

**Fix:**
```python
# Thêm vào negative lookahead của đánh:
(re.compile(
    r'(?i)\bĐánh\b(?!\s*giá)(?!\s*lừa)(?!\s*dấu)(?!\s*cắp)(?!\s*rơi)(?!\s*bừa)(?!\s*thức)',
    re.UNICODE
), 'Allocate'),
```

---

## ⚠️ PHẦN 3: MISSING RULES — 6 TỪ CHƯA CÓ REPLACEMENT

Các từ sau nằm trong **Blacklist của `taxonomy_guard.py`** nhưng script chưa có rule thay thế. Nếu `taxonomy_guard` quét, chúng vẫn bị flag là violation:

| Từ Vi Phạm | Tần Suất Trong Brain | Replacement Đề Xuất | Ghi Chú |
|---|:---:|---|---|
| `rơi` (số rơi) | Trung bình | `cold_number` | Cẩn thận: "đánh rơi" đã được exclude khỏi đánh |
| `cược` / `đặt cược` | Cao | `position` / `allocate position` | Rất hay xuất hiện trong rationale |
| `xổ số` | Cao | `draw` / `lottery draw` | Xuất hiện nhiều trong comment |
| `kqxs` | Thấp | `draw_result` | Viết tắt, hay xuất hiện trong URL/biến |
| `nháy` (nháy lô) | Trung bình | `match_hit` | "nháy" đứng một mình thì vô hại |
| `cá cược` | Thấp | `betting position` | Cụm từ nguy hiểm nhất về mặt pháp lý |

**Rules bổ sung cần thêm:**
```python
# Thêm vào REPLACEMENTS (đặt trong nhóm simple patterns):
(re.compile(r'(?i)\bcá cược\b', re.UNICODE),               'betting position'),
(re.compile(r'(?i)\bđặt cược\b', re.UNICODE),              'allocate position'),
(re.compile(r'(?i)\bcược\b', re.UNICODE),                   'position'),
(re.compile(r'(?i)\bxổ số\b', re.UNICODE),                  'lottery draw'),
(re.compile(r'(?i)\bkqxs\b', re.UNICODE),                   'draw_result'),
(re.compile(r'(?i)\bnháy\b(?=\s*(lô|Match))', re.UNICODE),  'match_hit'),  # chỉ thay khi đứng trước lô/Match
(re.compile(r'(?i)\bsố rơi\b', re.UNICODE),                 'cold number'),
(re.compile(r'(?i)\brơi\b(?=\s*(hôm|ngày|tuần))', re.UNICODE), 'cold'),     # chỉ khi đứng trước mốc thời gian
```

---

## ⚠️ PHẦN 4: VẤN ĐỀ KIẾN TRÚC — THIẾU SCOPE KIỂM SOÁT

### 4.1 — Không Quét `docs/` và `_brain`

Script hiện tại chỉ quét `src/`. Theo Epic Legal Scrub, `docs/` (`.md`) và `_brain` (JSON) cũng cần được quét:

```python
# HIỆN TẠI
src_dir = os.path.join(project_root, 'src')
# Chỉ walk src/

# CẦN BỔ SUNG
SCAN_SCOPES = [
    (os.path.join(project_root, 'src'),  ['.py', '.json']),
    (os.path.join(project_root, 'docs'), ['.md']),
    # Brain file nếu cần
]
```

### 4.2 — Không Có Dry-Run Mode

Script hiện tại **ghi thẳng vào file** mà không có tùy chọn preview. Nếu regex sai → mất dữ liệu không khôi phục được.

**Bổ sung `--dry-run` flag:**
```python
import argparse
parser = argparse.ArgumentParser()
parser.add_argument('--dry-run', action='store_true', help='Preview thay đổi, không ghi file')
args = parser.parse_args()

# Trong process_file():
if args.dry_run:
    print(f"[DRY-RUN] Sẽ thay đổi: {filepath}")
    # In diff thay vì ghi file
else:
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
```

### 4.3 — Không Có Backup Trước Khi Ghi

Nếu chạy sai → không có cách rollback.

```python
import shutil, datetime

def backup_file(filepath):
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_path = filepath + f'.bak_{ts}'
    shutil.copy2(filepath, backup_path)
    return backup_path
```

### 4.4 — `lo_gan_days` Variable Không Được Xử Lý

Variable `lo_gan_days = 3` (theo dõi số ngày Lô Gan) không bị thay, nhưng cũng không được whitelist rõ ràng. Sau khi "Lô Gan" → "Dormant Match", biến này nên đổi thành `dormant_match_days`:

```python
(re.compile(r'\blo_gan\b'), 'dormant_match'),
# lo_gan_days → dormant_match_days (tự động qua rule trên)
```

---

## 📋 CHECKLIST SỬA CHỮA THEO ƯU TIÊN

### 🔴 Phải sửa trước khi chạy (Blocking)

- [ ] **[FIX-1]** Di chuyển tất cả composite patterns (`Lô Gan`, `Lô Xiên`, `Lô 3 Số`, Dict Keys) lên đầu `REPLACEMENTS` list
- [ ] **[FIX-2]** Thêm negative lookahead cho `phế`: exclude `phế liệu`, `phế thải`, `phế tích`
- [ ] **[FIX-3]** Thêm `--dry-run` flag và chạy dry-run review trước khi ghi thật

### 🟡 Nên bổ sung (Important)

- [ ] **[ADD-1]** Thêm rules cho: `cược`, `cá cược`, `xổ số`, `kqxs`, `rơi`, `nháy`
- [ ] **[ADD-2]** Thêm rule cho `lo_gan` → `dormant_match` (variable name)
- [ ] **[ADD-3]** Mở rộng scope quét sang `docs/` (`.md` files)
- [ ] **[ADD-4]** Thêm `đánh bừa` vào negative lookahead của `Đánh`

### 🟢 Nên có (Nice to have)

- [ ] **[ADD-5]** Backup cơ chế trước khi ghi (`shutil.copy2`)
- [ ] **[ADD-6]** In summary cuối: tổng số file đã thay, tổng số substitutions
- [ ] **[ADD-7]** Sau khi chạy xong, tự động gọi `taxonomy_guard.py` để verify kết quả = 0 violations

---

## 🎯 THỨ TỰ CHẠY AN TOÀN

```
Bước 1: Sửa FIX-1, FIX-2, FIX-3 trong code
Bước 2: python deep_scrub.py --dry-run   ← Xem preview, không ghi
Bước 3: Review output dry-run cẩn thận
Bước 4: python deep_scrub.py             ← Chạy thật
Bước 5: python tools/taxonomy_guard.py  ← Verify = 0 violations
Bước 6: pytest tests/                   ← Đảm bảo không break test
```

---
*Review bởi Hội đồng Phân tích — 2026-06-27*
