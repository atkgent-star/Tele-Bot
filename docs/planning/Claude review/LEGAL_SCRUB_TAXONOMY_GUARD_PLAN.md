# 🛡️ KẾ HOẠCH TRIỂN KHAI: LEGAL SCRUB & TAXONOMY GUARD
## Xóa Bỏ Vĩnh Viễn Từ Ngữ Nhạy Cảm — Kiến Trúc Fail-Fast Linting Gate

> **Phiên bản:** 1.0 | **Ngày phát hành:** 2026-06-27
> **Trạng thái:** Chờ Approve để bắt đầu triển khai
> **Ưu tiên:** 🔴 Critical — Rủi ro pháp lý & Contextual Priming AI

---

## 🔍 PHẦN 1: CHẨN ĐOÁN — VẤN ĐỀ GỐC RỄ

### Tại Sao "Dọn Thủ Công" Luôn Thất Bại?

Các đợt Legal Scrub trước (Task 1.8, Sprint 32) chỉ xử lý **bề mặt** (Frontend UI, Telegram log), trong khi tầng **Deep Backend** vẫn còn nguyên vi phạm. Kết quả: Mỗi lần AI đọc code, nó bị "nhiễm độc" bởi các từ khóa nhạy cảm ngay trong comment và biến số — hiện tượng này gọi là **Contextual Priming**.

```
Vòng lặp thất bại hiện tại:
  Sprint N:   Dọn thủ công Frontend
  Sprint N+1: AI đọc Backend → bị nhiễm → sinh ra từ vi phạm trong code mới
  Sprint N+2: Lại phải dọn thủ công...
  → Vô hạn lặp, không có điểm dừng
```

### Quy Mô Vi Phạm Được Phát Hiện

| Chỉ số | Con số |
|---|---|
| Tổng vi phạm phát hiện qua `grep_search` | **250+ trường hợp** |
| Số file cốt lõi bị ảnh hưởng | **15+ file** |
| Phạm vi quét | `src/` (`.py`) + `docs/` (`.md`) |

**Regex phát hiện vi phạm:**
```regex
(?i)\b(Combo|Top|Center_Digit|xiên|bóng|bệt|rơi|Hit|phế|lo|de|cang|xien)\b
```

---

## 🏛️ PHẦN 2: KIẾN TRÚC GIẢI PHÁP — LINTING GATE

### Triết Lý Chuyển Đổi

```
TRƯỚC (Reactive):          SAU (Proactive - Fail-Fast):
  Dọn tay định kỳ    →      Máy chặn ngay tại điểm nhập
  Sprint mới bị bẩn  →      Code bẩn = System halt ngay lập tức
  Phụ thuộc con người →     Tự động hóa 100%
```

### Sơ Đồ Phòng Thủ 3 Lớp

```
┌─────────────────────────────────────────────────────────────────┐
│                    TAXONOMY GUARD SYSTEM                        │
│                                                                 │
│  LỚP 1: DEEP SCRUB        LỚP 2: LINTING GATE    LỚP 3: AI   │
│  (Một lần, dứt điểm)      (Chặn mọi vi phạm mới) (System Prompt)│
│                                                                 │
│  Task 3.1→3.4             Task 1 + Task 2         Task 4       │
│  ──────────────           ──────────────────       ──────────── │
│  Xóa 250+ vi phạm         Guard chặn tái phát     AI tự kiểm  │
│  hiện có                  trước khi production    soát output  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📊 PHẦN 3: PHÂN TÍCH BÁN KÍNH SÁT THƯƠNG (BLAST RADIUS)

Mọi thay đổi được phân loại theo mức độ rủi ro phá vỡ hệ thống:

| Loại Vi Phạm | File Đại Diện | Rủi Ro | Chiến Lược |
|---|---|:---:|---|
| Comments & Print Logs | `simple_isolated_backtest.py`, `portfolio_optimizer.py` | 🟢 Thấp | Search & Replace toàn cục, không ảnh hưởng runtime |
| Test Assertions | `test_dinhso_risk_gate.py` | 🟡 Trung Bình | Sửa đồng thời Test Case + Logic Code, nếu lệch → test fail ngay |
| Dictionary Keys | `report_top10_experts.py` | 🔴 Cao | Sửa đồng bộ toàn file, chạy lại script để kiểm tra `KeyError` |
| File Names & Import | `trainer_xien.py`, `trainer_3_cang.py` | 🔴 Cực Cao | Đổi tên vật lý + cập nhật `TRAINER_SCRIPT_MAP` |
| ML Config Keys | `evolutionary_gym.py` (`lo_cost`, `de_cost`) | 🔴 Cực Cao | Backward Compatibility — tạo key mới, fallback key cũ |

---

## 📅 PHẦN 4: KẾ HOẠCH THỰC THI (EXECUTION PLAN)

Thực hiện theo thứ tự **Lớp → Nền → Bề mặt** để tránh breakage cascade:

---

### TASK 1 — Xây Dựng Taxonomy Guard (Công Cụ Linting)

**File:** `tools/taxonomy_guard.py`
**Ưu tiên:** Làm đầu tiên — đây là thước đo kiểm tra mọi task sau.

**Spec kỹ thuật:**

```python
# Blacklist Regex (case-insensitive, cả dạng có dấu và không dấu)
BLACKLIST = r"\b(Combo|Top|Center_Digit|xiên|bóng|bệt|rơi|Hit|phế|lo|de|cang|xien|danh|trung)\b"

# Phạm vi quét
SCAN_DIRS  = ["src/", "docs/"]
EXTENSIONS = [".py", ".md"]
EXCLUDE    = ["node_modules", "__pycache__", ".git", "venv"]

# Output khi vi phạm
# FILE: src/scripts/trainer_xien.py | LINE 42 | COL 12 | MATCH: "xiên"
# → print(f"[VIOLATION] {file}:{line}:{col} → '{match}'")

# Exit codes
# 0 = PASS (sạch sẽ)
# 1 = FAIL (có vi phạm, in báo cáo đầy đủ)
```

**Checklist:**
- [ ] Viết `tools/taxonomy_guard.py` với Blacklist Regex đầy đủ
- [ ] Quét đệ quy `src/` và `docs/`
- [ ] Lọc EXCLUDE paths
- [ ] Output: file path, line number, column, từ vi phạm
- [ ] Exit Code 0 (pass) / 1 (fail)
- [ ] Chạy thử: phải báo `250+ violations` trên codebase hiện tại

---

### TASK 2 — Tích Hợp Guardrails vào Engine

**Files:** `src/dinhso_engine.py` + `src/scripts/ml_inference_runner.py`

**Vị trí chèn:** Ngay sau block `import` ở đầu file.

**Code pattern:**
```python
# === TAXONOMY GUARD (Fail-Fast) ===
import subprocess, sys
_guard = subprocess.run(["python", "tools/taxonomy_guard.py"], capture_output=True)
if _guard.returncode != 0:
    print(_guard.stdout.decode())
    sys.exit("🚨 FATAL: Taxonomy Violation Detected! System Halted.")
# ===================================
```

**Checklist:**
- [ ] Chèn Guardrail vào `dinhso_engine.py`
- [ ] Chèn Guardrail vào `ml_inference_runner.py`
- [ ] Test: Thêm 1 từ vi phạm thử → xác nhận Engine từ chối khởi động
- [ ] Test: Codebase sạch → xác nhận Engine khởi động bình thường

---

### TASK 3 — Deep Scrub Theo Blast Radius (Từ Cao → Thấp)

> ⚠️ **Quy tắc vàng:** Xử lý theo thứ tự rủi ro GIẢM DẦN. Rủi ro cao làm trước vì chúng là dependency của các bước sau.

---

#### TASK 3.1 — Đổi Tên File & Cập Nhật System Map (Rủi Ro Cực Cao)

**Hành động vật lý:**

| File Cũ | File Mới | Lý Do |
|---|---|---|
| `trainer_xien.py` | `trainer_combo.py` | "xiên" → "combo" |
| `trainer_l3_cang.py` | `trainer_center_digit.py` | "Center_Digit" → "center digit" |

**Cập nhật `TRAINER_SCRIPT_MAP` trong `dinhso_engine.py`:**
```python
# TRƯỚC
TRAINER_SCRIPT_MAP = {
    "xien2": "src/scripts/trainer_xien.py",
    "cang":  "src/scripts/trainer_l3_cang.py",
}

# SAU
TRAINER_SCRIPT_MAP = {
    "combo2":        "src/scripts/trainer_combo.py",
    "center_digit":  "src/scripts/trainer_center_digit.py",
}
```

**Checklist:**
- [ ] Đổi tên file vật lý (git mv để giữ lịch sử)
- [ ] Cập nhật `TRAINER_SCRIPT_MAP`
- [ ] Tìm kiếm toàn project: `import trainer_xien` / `trainer_l3_cang` → sửa hết
- [ ] Chạy smoke test: Engine load đủ trainer không lỗi `ModuleNotFoundError`

---

#### TASK 3.2 — Backward Compatibility cho ML Config Keys (Rủi Ro Cực Cao)

**Vấn Top:** Data cũ trong DB/file config vẫn dùng key `lo_cost`, `de_cost`. Nếu xóa ngay → crash toàn bộ Backtest.

**Chiến lược Backward Compatibility:**
```python
# PATTERN: Tạo biến mới, fallback sang biến cũ nếu biến mới chưa có
match2_cost = config.get("match2_cost", config.get("lo_cost", 23000))
top2_cost   = config.get("top2_cost",   config.get("de_cost", 18000))
combo_cost  = config.get("combo_cost",  config.get("xien_cost", 15000))
```

**Files cần áp dụng:**
- `src/strategy/vltk/evolutionary_gym.py`
- `src/strategy/*.py` (quét `config["lo_cost"]`, `config["de_cost"]`)

**Checklist:**
- [ ] Quét toàn bộ `src/strategy/` tìm config key vi phạm
- [ ] Áp dụng pattern Backward Compatibility cho tất cả
- [ ] KHÔNG xóa key cũ ở Sprint này — chỉ tạo alias
- [ ] Log warning khi fallback được kích hoạt (để biết data cũ còn tồn đâu)

---

#### TASK 3.3 — Sửa Dictionary Keys & Test Assertions Đồng Bộ (Rủi Ro Cao)

> ⚠️ **Quy tắc:** Sửa Logic Code và Test Case trong CÙNG MỘT commit. Tách ra → test fail ngay lập tức.

**Bảng đổi tên string:**

| String Cũ | String Mới | File |
|---|---|---|
| `"Match2 (Combo)"` | `"Match 2 (Intraday)"` | `report_top10_experts.py` |
| `"Combo2 (Xiên 2)"` | `"Combo 2"` | `report_top10_experts.py` |
| `"Top2 (Top)"` | `"Top 2 (Close)"` | `simple_isolated_backtest.py` |
| `"Combo Gan"` | `"Dormant Match"` | `risk_gate.py` + `test_dinhso_risk_gate.py` |

**Test assertion cần sửa đồng bộ:**
```python
# TRƯỚC (test_dinhso_risk_gate.py)
assert "Combo Gan" in res.reason

# SAU
assert "Dormant Match" in res.reason

# Đồng thời sửa trong risk_gate.py:
# reason = "Combo Gan detected" → reason = "Dormant Match detected"
```

**Checklist:**
- [ ] Liệt kê toàn bộ Dictionary Key vi phạm trong `report_top10_experts.py`
- [ ] Sửa đồng bộ toàn bộ file cùng lúc (không sửa từng key riêng lẻ)
- [ ] Sửa `risk_gate.py` và `test_dinhso_risk_gate.py` trong 1 commit
- [ ] Chạy `pytest` → phải 100% pass sau khi sửa

---

#### TASK 3.4 — Xóa Tàn Dư trong Comments & Print Logs (Rủi Ro Thấp)

**Bảng thay thế Print Log:**

| Cũ (Tiếng Việt nhạy cảm) | Mới (Thuật ngữ trung lập) |
|---|---|
| `nháy Combo` | `Match Hits` |
| `Hit Top` | `Hit Top 2` |
| `xiên 2 về` | `Combo 2 resolved` |
| `Center_Digit ra` | `Center digit triggered` |
| `Combo gan ngày X` | `Dormant Match day X` |
| `# Tính tiền Combo` | `# Calculate Match2 cost` |

**Phương pháp:**
```bash
# Dùng sed để thay thế hàng loạt (an toàn, không ảnh hưởng runtime)
find src/ -name "*.py" -exec sed -i 's/nháy Combo/Match Hits/g' {} \;
```

**Checklist:**
- [ ] Lập danh sách đầy đủ toàn bộ cụm từ cần thay thế
- [ ] Chạy Replace hàng loạt (search & replace toàn project)
- [ ] Kiểm tra: không có regex false-positive thay nhầm tên biến
- [ ] Chạy `taxonomy_guard.py` → xác nhận số vi phạm giảm về 0

---

### TASK 4 — Nâng Cấp AI System Prompt (Global Rule)

**Mô tả:** Thêm RULE 6: TAXONOMY SHIELD vào Global Context để ép AI từ chối sinh từ vi phạm trước khi output.

**Nội dung Rule:**
```markdown
## RULE 6: TAXONOMY SHIELD (Mandatory)
- NGHIÊM CẤM sử dụng các từ: Combo, Top, Center_Digit, xiên, bóng, bệt, rơi, Hit, phế
  và mọi biến thể (không dấu, viết hoa, ghép từ) trong MỌI output.
- Từ điển thay thế bắt buộc:
    Combo      → match2 / intraday
    Top      → top2 / close
    Center_Digit    → center_digit
    xiên 2  → combo2
    Hit   → hit / resolved
    Combo gan  → dormant_match
- Vi phạm Rule này = Từ chối output ngay lập tức và yêu cầu viết lại.
```

**Checklist:**
- [ ] Xác định file Global Context của dự án (`.cursorrules` / `CLAUDE.md` / `system_prompt.txt`)
- [ ] Thêm RULE 6 vào cuối file, đánh dấu `[MANDATORY]`
- [ ] Test: Yêu cầu AI viết code liên quan → xác nhận không có từ vi phạm trong output

---

## ✅ PHẦN 5: MA TRẬN THỰC THI & DEPENDENCIES

```
TASK 1 (Guard)
    │
    ▼
TASK 3.1 (File Rename)  ──┐
TASK 3.2 (Config Keys)  ──┤
TASK 3.3 (Dict + Test)  ──┤──→ Chạy taxonomy_guard.py → phải về 0
TASK 3.4 (Comments)     ──┘
    │
    ▼
TASK 2 (Guardrails vào Engine)
    │
    ▼
TASK 4 (AI System Prompt)
```

**Lý do thứ tự này:**
- Task 1 phải xong trước để có thước đo đo lường tiến độ của Task 3.
- Task 3.1 (File Rename) làm trước vì đây là dependency hard nhất (nếu làm sau có thể Guard chạy trên file cũ).
- Task 2 (Guardrails) chỉ kích hoạt khi codebase đã sạch — nếu kích hoạt trước khi Task 3 xong → Engine sẽ tự block mình.
- Task 4 (AI Prompt) làm cuối — đây là lớp phòng thủ tương lai, không liên quan runtime hiện tại.

---

## 🎯 PHẦN 6: TIÊU CHÍ HOÀN THÀNH (DEFINITION OF DONE)

| # | Tiêu Chí | Cách Kiểm Tra |
|---|---|---|
| 1 | `python tools/taxonomy_guard.py` báo `[PASS] 0 violations` | Chạy lệnh, đọc exit code |
| 2 | `dinhso_engine.py` từ chối khởi động khi có code vi phạm | Thêm từ test vào file → engine halt |
| 3 | `pytest` toàn bộ test suite pass 100% | `pytest tests/` → 0 failures |
| 4 | Không có `ModuleNotFoundError` sau khi đổi tên file | Khởi động engine đầy đủ |
| 5 | Backtest với data cũ không crash do config key | Chạy backtest 5 năm, không `KeyError` |
| 6 | AI không sinh ra từ vi phạm trong 10 lần test liên tiếp | Prompt test thực tế |

---

## ⚠️ PHẦN 7: RỦI RO & BIỆN PHÁP

| Rủi Ro | Mức Độ | Biện Pháp |
|---|---|---|
| Guard Regex false-positive chặn nhầm tên biến hợp lệ | Cao | Whitelist danh sách biến được phép (VD: `column_lo` nếu là tên cột kỹ thuật) |
| Task 3.3 sửa key nhưng bỏ sót 1 file → `KeyError` production | Cao | Tạo unit test kiểm tra mọi key output tồn tại trước khi merge |
| Backward Compat key cũ tồn tại mãi không được dọn | Trung bình | Đặt deadline Sprint kế tiếp để xóa fallback key sau khi data đã migrate |
| Task 3.1 đổi tên file nhưng quên branch khác đang dùng | Trung bình | Merge tất cả branch về `main` trước khi thực hiện đổi tên |
| Taxonomy Guard làm chậm startup Engine | Thấp | Chạy Guard subprocess bất đồng bộ hoặc chỉ chạy ở Development mode |

---

## 📌 PHẦN 8: TÓM TẮT THỰC THI

```
TRƯỚC:  250+ vi phạm | Dọn tay mỗi Sprint | AI bị nhiễm | Rủi ro pháp lý
SAU:    0 vi phạm    | Máy tự chặn       | AI tự kiểm  | Hệ thống pháp lý sạch

Thứ tự thực hiện:
  Bước 1 → TASK 1: Viết taxonomy_guard.py (thước đo)
  Bước 2 → TASK 3.1 + 3.2: Xử lý rủi ro Cực Cao trước (File Rename + Config Keys)
  Bước 3 → TASK 3.3: Sửa Dict Keys + Test Assertions đồng bộ
  Bước 4 → TASK 3.4: Dọn Comments + Print Logs (rủi ro thấp, làm cuối)
  Bước 5 → TASK 2: Kích hoạt Guardrails vào Engine (chỉ sau khi codebase sạch)
  Bước 6 → TASK 4: Cập nhật AI System Prompt (lớp phòng thủ tương lai)
```

---
*Tài liệu được tổng hợp bởi Hội đồng Phân tích dựa trên Epic: "Tự động hóa Legal Scrub & Bức tường lửa Taxonomy Guard" (2026-06-27).*
