---
title: Sprint 36 - Taxonomy Upgrade & The Allocator Demolition
description: Kế hoạch đập đi xây lại M4 thành A (The Allocator) và đổi tên M5,6,7 thành B (Bodyguards/Blockers). Giữ nguyên M1,2,3,8.
tags: [architecture, taxonomy, refactor, allocator]
---

# Kế Hoạch Tái Cấu Trúc Danh Pháp & Đập Bỏ M4 (Sprint 36)

> **Mục Tiêu:** Xử lý khoản "Nợ kỹ thuật" về tên gọi để tránh nhầm lẫn trong vận hành. Giữ nguyên tính ổn định của các module đã hoàn thiện (M1, M2, M3, M8), đổi tên nhóm phòng vệ thành **B (Blockers/Bodyguards)**, và đập bỏ hoàn toàn M4 lỗi để xây lại thành **A (The Allocator)**.

---

## 1. Quy Hoạch Danh Pháp Mới (Tối thiểu hóa ảnh hưởng)

Quy tắc mới sẽ không đụng chạm đến những thứ đang chạy tốt, chỉ quy hoạch lại những thứ đang lỗi hoặc chưa code.

| Danh pháp cũ | Danh pháp mới (Taxonomy) | Vai trò | Tình trạng Code |
|---|---|---|---|
| M1, M2, M3 | **M1, M2, M3** (Giữ nguyên) | Tìm số (Macro, Astro, Trend) | Đang chạy ổn định |
| M8 | **M8** (Giữ nguyên) | Bàn tròn đồng thuận (Ghép Xiên) | Đã code xong, chạy tốt |
| M4 | **A (The Allocator)** | Giám đốc Phân bổ vốn & Chốt lệnh | Đang code sai (KFold, Logistic), cần đập bỏ |
| M5 | **B5 (Regime Radar)** | Radar đo thời tiết (Trending/Chaos) | Chưa code xong, frontend fake |
| M6 | **B6 (Calibrator)** | Máy ép xung / Gọt điểm ảo tưởng | Chưa code backend |
| M7 | **B7 (Circuit Breaker)**| Cầu dao tổng khẩn cấp | Chưa code backend, frontend fake |

> *Mẹo ghi nhớ: **M** = Models (AI Tìm Số), **A** = Allocator (Chốt tiền), **B** = Blockers/Bodyguards (Bảo vệ).*

---

## 2. Hiện Trạng & Nguyên Nhân Cần Thay Đổi

- **Hiện trạng:** Hệ thống đánh số từ 1 đến 8 lộn xộn. M4 là kẻ ra lệnh cuối cùng nhưng lại mang số 4. M5,6,7 là phòng thủ nhưng lại chung chữ "M" (Models) khiến kỹ sư dễ nhầm lẫn chức năng. Đặc biệt, file `module4_meta_evolution.py` đang code hoàn toàn sai chuẩn Time-Series, gây lỗ PnL.
- **Nguyên nhân:** Cần cô lập và phá bỏ M4 mà không làm vỡ các module M1-3, M8. Việc đặt lại tên thành `A` và `B` giúp định hình rõ ranh giới: "A lấy tiền, B giữ tiền, M kiếm tiền".

---

## 3. Phạm Vi Ảnh Hưởng (Blast Radius)

Việc đổi tên M4 thành **A** và M5/6/7 thành **B** sẽ chạm đến các thành phần sau:
1. **Database:** Cần lưu tên model mới là `A_allocator` thay vì `m4_meta_evolution`.
2. **Backend API (`dinhso_engine.py`):** Các endpoint `/api/m4/status` phải đổi thành `/api/allocator/status`. Các endpoint `/api/system/defenses` trả về M5,6,7 phải đổi key thành B5,6,7.
3. **Frontend Dashboard:** Các widget ghi tên M4 phải đổi thành "A - Allocator". Cụm Defensive Guards phải đổi tiêu đề thành B5, B6, B7.
4. **Docs (Tài liệu):** Toàn bộ file kiến trúc cũ cần được search/replace chữ M4, M5,6,7.

---

## 4. Kế Hoạch Triển Khai (Execution Steps)

### Bước 1: Backup & Demolition (Đập bỏ)
- Đổi tên file `src/strategy/module4_meta_evolution.py` thành `module4_meta_evolution.py.bak` (Giữ làm bằng chứng lỗi).
- Xóa các file pickle/cache liên quan đến M4 trong thư mục `cache/models/`.

### Bước 2: System Documentation Update (Cập nhật Kiến Trúc)
- Mở file `docs/architecture/system-design.md`, `multi-stream-architecture.md` và `checklist.md`.
- Thay thế toàn bộ "M4" thành "A (Allocator)".
- Thay thế "M5, M6, M7" thành "B5, B6, B7 (Blockers)".
- Vẽ lại Mermaid Diagram chuẩn mực theo luồng: `M1,2,3 -> M8 -> A` (được bọc bởi `B5,6,7`).

### Bước 3: Code lại A (The Allocator) - Trọng Tâm
- Tạo file mới `src/strategy/a_allocator.py`.
- Tuân thủ PRD: Sử dụng `TimeSeriesSplit` (chống Leakage) + `XGBClassifier(max_depth=3)` thay vì LogisticRegression.
- Code hàm nhận diện Regime cơ bản (giả lập B5) để cấp trọng số (Multiplier).

### Bước 4: Refactor API & Frontend UI
- Mở `src/api/dinhso_engine.py` và sửa tên các endpoint liên quan.
- Báo cáo Frontend dev (hoặc dùng AI) để refactor lại các React Component (`M4MetaLearner.jsx` ➔ `AllocatorWidget.jsx`).

---
*Status: Ready to execute via /abi framework.*
