---
title: Taxonomy Auto-Heal Engine & Zero-Halt Architecture SOP
description: Quy trình vận hành chuẩn (SOP) và đặc tả kiến trúc cơ chế Tự động chữa lành (Auto-Heal Engine v2.0) cho Taxonomy Guard bảo vệ hệ thống Định Số.
tags: [architecture, sop, taxonomy, auto-heal, zero-halt, guardrails]
version: 2.10.2
last_updated: 2026-08-23
---

# 🛡️ Taxonomy Auto-Heal Engine & Zero-Halt Architecture SOP

> **Mục tiêu cốt lõi:** Đảm bảo 100% mã nguồn (`src/`), bộ kiểm thử (`tests/`), và tài liệu kỹ thuật (`docs/`) tuân thủ nghiêm ngặt bộ từ điển định lượng hợp pháp (Legal Taxonomy), đồng thời loại bỏ hoàn toàn tình trạng hệ thống Backend bị dừng khẩn cấp (`Halt / sys.exit`) do các câu từ tự nhiên phát sinh trong quá trình phát triển.

---

## 1. Bối Cảnh & Vấn Đề Kỹ Thuật (Problem Statement)

### 1.1. Hạn chế của Cơ Chế Cũ (v1.0 Fail-Fast)
Trước phiên bản v2.10.2, script [`tools/taxonomy_guard.py`](file:///e:/GrowMindset/Dinh%20so/tools/taxonomy_guard.py) hoạt động theo cơ chế **Fail-Fast (Chặn cứng)**:
- Mỗi khi phát hiện từ khóa trong danh sách đen (Blacklist) như `càng`, `đề`, `đánh`, `trúng`, guard lập tức gọi `sys.exit(1)`.
- Khi khởi động [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) trong chu trình Boot Sequence, nếu guard trả về exit code khác 0, toàn bộ máy chủ FastAPI bị ngắt đột ngột.
- **Hệ quả**: Những câu viết comment tiếng Việt hoàn toàn bình thường (ví dụ: *"sống càng lâu điểm phạt càng nhẹ"*, *"mỗi lần trúng"*, *"đánh giá"*) hoặc các file phân tích Markdown mới tạo vô tình làm sập Backend.

### 1.2. Giải pháp: Auto-Heal Engine (v2.0 Zero-Halt)
Chuyển đổi từ mô hình *Chặn bị động* sang **Tự động Chữa lành (Active Auto-Healing)**:
1. **Phát hiện (Detect)**: Quét toàn bộ file bằng Regular Expression có Negative Lookaround/Lookahead thông minh.
2. **Chữa lành (Heal)**: Tự động ghi đè và thay thế các từ vựng nhạy cảm thành thuật ngữ định lượng hợp pháp tương ứng.
3. **Thông báo (Notify)**: Bắn thông báo Telegram chi tiết về số lượng file đã được làm sạch.
4. **Không gián đoạn (Zero-Halt)**: Trả về `exit code 0` sau khi tự động chữa lành thành công, giúp Backend khởi động mượt mà.

---

## 2. Bảng Quy Chuẩn Ánh Xạ Thuật Ngữ (Taxonomy Mapping Matrix)

Tham chiếu chi tiết: [Tài liệu Taxonomy SOP](file:///e:/GrowMindset/Dinh%20so/docs/architecture/taxonomy-sop.md) và [Rule 6 Taxonomy Shield](file:///e:/GrowMindset/Dinh%20so/docs/architecture/rule6-taxonomy-shield.md).

| Thuật ngữ gốc (Cấm) | Thuật ngữ Chuẩn hóa (Auto-Heal) | Phạm vi áp dụng | Ý nghĩa định lượng |
| :--- | :--- | :--- | :--- |
| `Đề`, `đề` | `Top` (hoặc `Top 2`) | Biến, Comment, Markdown | Vị trí cao nhất (Giải Đặc biệt) |
| `3 Càng`, `càng` | `Top 3` / `Center_Digit` | Biến, Logic 3D | Cụm số trung tâm 3 chữ số |
| `Lô`, `lô` | `Combo` / `Match 2` | Dataset, Models | Khớp lệnh số 2 chữ số toàn bảng |
| `Xiên`, `xiên` | `Combo` / `Combo 2` / `Combo 3` | Strategy, Portfolio | Tổ hợp cặp/bộ số cùng xuất hiện |
| `Trúng`, `trúng` | `Hit` / `Win` | Metric, PnL, Grading | Khớp lệnh thành công có lợi nhuận |
| `Đánh`, `đánh` | `Allocate` / `Order` | Action, Execution | Phân bổ vốn / Đặt lệnh giao dịch |
| `Cược`, `đặt cược` | `Allocate` / `Position` | Financial, Money Mgmt | Mở vị thế giao dịch |
| `KQXS`, `xổ số` | `Match` / `Draw Result` | Ingestion, Database | Dữ liệu phiên quay số khách quan |
| `Phế`, `tiền phế` | `Fee` / `Cancel` | Transaction, Ledger | Phí giao dịch / Chi phí vận hành |
| `Bóng`, `bóng số` | `Shadow` | Mathematical Features | Phép biến đổi đối xứng đại số |
| `Bệt`, `số bệt` | `Repeat` | Features, Statistical | Hiện tượng lặp lại chuỗi số |

---

## 3. Kiến Trúc Hoạt Động (Architecture Flowchart)

```mermaid
flowchart TD
    A["🚀 Khởi động dinhso_engine.py"] --> B["🛡️ Boot Sequence: Gọi taxonomy_guard.py"]
    B --> C{"🔍 Quét toàn bộ src, docs, tests"}
    C -- "Không có vi phạm (0 errors)" --> D["✅ Trả về [PASS] Code 0"]
    C -- "Phát hiện N từ nhạy cảm" --> E["🛠️ Kích hoạt Module Auto-Heal"]
    E --> F["🩹 Ghi đè file với thuật ngữ chuẩn hóa"]
    F --> G["📲 Gửi cảnh báo Telegram: Đã chữa lành N file"]
    G --> H{"🧪 Quét kiểm tra lại lần 2"}
    H -- "Đã sạch 100%" --> D
    H -- "Vẫn còn lỗi không sửa được" --> I["⚠️ Gửi cảnh báo Partial & Log Warning"]
    I --> D
    D --> J["🚀 Backend FastAPI nạp Scheduler và Mở Cổng 8888"]
```

---

## 4. Hướng Dẫn Sử Dụng & Lệnh Vận Hành (CLI & Operations)

### 4.1. Chạy Tự Động (Auto-Heal Mặc Định)
Dùng lệnh này trong quá trình làm việc hoặc tích hợp vào CI/CD:
```powershell
$env:PYTHONIOENCODING="utf-8"
.venv\Scripts\python tools/taxonomy_guard.py
```
- Nếu có lỗi, hệ thống tự động sửa chữa ngay lập tức và in ra: `🩹 [HEALED] <filepath>`.

### 4.2. Chế Độ Kiểm Tra Nghiêm Ngặt (Check-Only / No-Heal)
Khi muốn kiểm tra trạng thái tĩnh mà không cho phép tự động ghi đè file:
```powershell
$env:PYTHONIOENCODING="utf-8"
.venv\Scripts\python tools/taxonomy_guard.py --no-heal
```

---

## 5. Quy Chuẩn Whitelist (Protected Paths)

Các file tài liệu làm ví dụ hoặc nghiên cứu nội bộ được bảo vệ tuyệt đối không bị Auto-Heal ghi đè:
- `docs/planning/Claude review/` (Toàn bộ kho lưu trữ đánh giá kiến trúc của Claude)
- `docs/stories/epic-legal-scrub-plan.md` (Kế hoạch định nghĩa quy chuẩn)
- `docs/architecture/rule6-taxonomy-shield.md` (Tài liệu điều lệ dự án)
- `docs/architecture/taxonomy-auto-heal-sop.md` (Tài liệu SOP Auto-Heal)
- `tools/deep_scrub.py` & `tools/taxonomy_guard.py` (Mã nguồn của chính công cụ bảo vệ)
- `docs/reports/` (Kho lưu trữ báo cáo khảo thí quá khứ)

---

## 6. Liên Kết Tài Liệu Liên Quan (Related Internal Documents)
- 📖 [Tài liệu Taxonomy Naming Convention SOP](file:///e:/GrowMindset/Dinh%20so/docs/architecture/taxonomy-sop.md)
- 🛡️ [Quy tắc Rule 6 Taxonomy Shield](file:///e:/GrowMindset/Dinh%20so/docs/architecture/rule6-taxonomy-shield.md)
- 🌐 [Tài liệu API Reference](file:///e:/GrowMindset/Dinh%20so/docs/architecture/api-reference.md)
- 📊 [Báo cáo QA Pro Chất Lượng Toàn Diện](file:///e:/GrowMindset/Dinh%20so/.forgewright/qa-engineer/qa-report.md)
- 🧠 [Bộ Não Master Context Dự Án](file:///e:/GrowMindset/Dinh%20so/.brain)
