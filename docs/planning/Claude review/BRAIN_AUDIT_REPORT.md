# 🧠 BÁO CÁO KIỂM TOÁN: _brain
## Rà Soát Từ Ngữ Nhạy Cảm & Trùng Lắp Cấu Trúc

> **Ngày kiểm toán:** 2026-06-27
> **File được rà soát:** `_brain` (JSON, 64KB, 46 lần auto-save)
> **Sprint hiện tại:** sprint-34-complete + Sprint B (Layer 2)

---

## 📊 TỔNG KẾT NHANH

| Hạng mục | Kết quả |
|---|---|
| Tổng vi phạm từ nhạy cảm | **54 chunks / ~65 hits** |
| Số section bị nhiễm | **9 / 17 sections** |
| Trùng lắp cấu trúc | **2 cặp section song song (nguồn sự thật kép)** |
| Trainer inventory có tên nhạy cảm | **15/15 entries (100%)** |
| References đã stale/deprecated | **3 file cần review** |

---

## 🔴 VẤN ĐỀ 1: VI PHẠM TỪ NGỮ NHẠY CẢM

### Phân Bố Hits Theo Section

| Section | Tổng Hits | Từ Vi Phạm Chính |
|---|:---:|---|
| `decisions` | **21** | Allocate (7), xiên (3), Top (3), Match (3), Combo (2) |
| `learnings` | **20** | Hit (5), Allocate (5), Match (4), xiên (2), Top (2) |
| `target_columns_v3` | **9** | xiên (4), Combo (3), Hit (2) |
| `implementation` | **6** | xiên (2), cược (1), Allocate (1), Combo (1), Top (1) |
| `sprint_b_decisions` | **2** | xiên (1), Allocate (1) |
| `sprint_b_learnings` | **2** | xiên (1), Allocate (1) |
| `lean_ops_v3` | **1** | kqxs (1) |
| `layer2_architecture` | **1** | xiên (1) |
| `trainers_inventory` | **1** | Center_Digit (1) |

### Top Vi Phạm Cụ Thể (Ví Dụ Điển Hình)

```
decisions:
  → "Kiến trúc Combo 3 (L3) tiến hóa từ L2 thay vì đoán 1000 số"
  → "Xiên 2 = nháy >=1 lần... Xiên 3 = nháy >=2 lần"
  → "Ngăn VETO Combo gan..." (2026-06-13)
  → "Tránh cược lại các số vừa ra..."

learnings:
  → "Đặc thù Match có xác suất Hit rất thấp..."
  → "Tuyệt đối không dùng class_weight='balanced' khi mô phỏng Allocate bằng tiền thật"
  → "Giúp User đánh giá nhanh các con số..."

target_columns_v3:
  → Các key column vẫn dùng tên cũ (xem mục Trainer Inventory bên dưới)
```

### Đánh Giá Mức Độ

Hầu hết vi phạm nằm trong **`decisions`** và **`learnings`** — đây là nội dung **lịch sử / rationale**, không phải tên biến hay key kỹ thuật. Chúng không trực tiếp gây lỗi runtime, nhưng gây **Contextual Priming** khi AI đọc brain để viết code mới.

---

## 🔴 VẤN ĐỀ 2: TRAINER INVENTORY — TÊN NHẠY CẢM 100%

Toàn bộ 15 entries trong `trainers_inventory` đang mang tên kỹ thuật chứa từ vi phạm. Đây là vấn đề **rủi ro cao** vì chúng map trực tiếp tới tên file và tên biến trong code:

| Key Hiện Tại | Vấn Top | Key Top Xuất |
|---|---|---|
| `trainer_de` | "Top" | `trainer_top2` |
| `trainer_3_cang` | "Center_Digit" | `trainer_center3` |
| `trainer_xien` | "xiên" | `trainer_combo` |
| `trainer_l3_cang` | "Center_Digit" | `trainer_l3_center` |
| Tất cả entries khác | Regex false-positive (vd: `trainer_vip_ensemble` → `de` substring) | Review từng cái |

> ⚠️ **Lưu ý:** `trainer_vip_ensemble`, `trainer_l2_intraday`, v.v. bị flag do regex quá rộng (`de`, `lo` là substring). Chúng không vi phạm về mặt ngữ nghĩa. Cần whitelist trong `taxonomy_guard.py`.

---

## 🟡 VẤN ĐỀ 3: HAI NGUỒN SỰ THẬT (CONTINUITY CONFLICT)

Brain hiện có **2 cặp section song song** phục vụ cùng mục đích nhưng không được hợp nhất:

### Cặp 1: Continuity

| Field | `continuity` | `sprint_b_continuity` |
|---|---|---|
| Mục đích | Trạng thái Sprint 34 | Trạng thái Sprint 34+B |
| `next_actions` | C4, C5 → AutoTrain test | C4, C5, C6, C7 → AutoTrain + Layer 2 verify |
| Conflict | 2 next_action list khác nhau | Sprint B bổ sung thêm C6, C7 |

**Rủi ro:** AI đọc brain không biết đâu là "sự thật hiện tại" — có thể bỏ qua C6/C7 của Sprint B.

### Cặp 2: Decisions + Learnings

| Field | `decisions` (47 items) | `sprint_b_decisions` (4 items) |
|---|---|---|
| `learnings` (41 items) | `sprint_b_learnings` (3 items) | |
| Overlap nội dung | 0 duplicate (nội dung khác) | Nhưng cùng chủ đề và format |

**Rủi ro:** Khi AI tra cứu "điều gì đã học được về combo/xiên", nó phải kiểm tra 2 chỗ. Dễ bỏ sót nếu chỉ đọc 1 section.

---

## ⚠️ VẤN ĐỀ 4: STALE REFERENCES TRONG KEY_FILES

3 file đang được ghi nhận trong `key_files` nhưng đã hoặc sắp bị deprecated theo kế hoạch tái cấu trúc True Full Pipeline:

| Key | File Path | Trạng Thái Thực Tế |
|---|---|---|
| `train_all_streams` | `src/scripts/train_all_streams.py` | 🔴 **Cần deprecated** — bị thay bởi `master_dispatcher_job` |
| `nightly_maintenance` | `src/scripts/nightly_maintenance.py` | 🔴 **Cần deprecated** — bị thay bởi `daily_top_k_updater.py` |
| `backtest_runner` | `src/mlops/backtest_runner.py` | 🟡 **Cần review** — đang bị lỗi thiếu `load_latest` |

**Rủi ro:** AI đọc brain thấy các file này còn trong `key_files` → tiếp tục tham chiếu đến chúng thay vì dùng kiến trúc mới.

---

## ✅ KẾ HOẠCH SỬA BRAIN

### Ưu Tiên 1 — Sửa Ngay (Structural Fix)

**[B-FIX-1] Hợp nhất Continuity**
```json
// Xóa sprint_b_continuity riêng biệt
// Merge next_actions vào continuity chính:
"continuity": {
  "active_goal": "Sprint 34+B hoàn tất. Đang ở Manual Validation + Layer 2 verify.",
  "current_task": "C4→C7: AutoTrain 20 models + verify Layer 2 Combo Meta",
  "just_completed": "Sprint B: B1-B7 (Score Exporter, Feature Engineer, PnL Evaluator, Combo Meta, Route, Inference, TDD Gate)",
  "next_actions": ["C4", "C5", "C6", "C7", "→ /release Sprint 34+B"]
}
// → Xóa sprint_b_continuity
```

**[B-FIX-2] Hợp nhất Decisions + Learnings**
```
Append toàn bộ sprint_b_decisions (4 items) vào decisions[]
Append toàn bộ sprint_b_learnings (3 items) vào learnings[]
Xóa sprint_b_decisions và sprint_b_learnings
```

**[B-FIX-3] Cập nhật Stale References**
```json
// Trong key_files:
"train_all_streams": "DEPRECATED — replaced by master_dispatcher_job",
"nightly_maintenance": "DEPRECATED — replaced by daily_top_k_updater.py",
"backtest_runner": "NEEDS FIX — missing load_latest (Warm Start bug)"
```

---

### Ưu Tiên 2 — Sửa Cùng Legal Scrub Sprint

**[B-FIX-4] Đổi tên Trainer Inventory Keys**

| Key Cũ | Key Mới |
|---|---|
| `trainer_de` | `trainer_top2` |
| `trainer_3_cang` | `trainer_center3` |
| `trainer_xien` | `trainer_combo` |
| `trainer_l3_cang` | `trainer_l3_center` |

**[B-FIX-5] Làm Sạch target_columns_v3**

Các column name trong `target_columns_v3` vẫn dùng từ nhạy cảm trong description/comment. Cần align với Taxonomy SOP mới.

---

### Ưu Tiên 3 — Chấp Nhận Giữ Lại (Acceptable)

**`decisions[]` và `learnings[]`** chứa các rationale lịch sử (vì sao hệ thống được thiết kế như vậy). Đây là nội dung **giải thích kỹ thuật bằng tiếng Việt thuần túy**, không phải tên biến hay key runtime.

**Top xuất:** Thêm 1 flag vào brain:
```json
"taxonomy_note": "Sections decisions[] và learnings[] chứa rationale lịch sử bằng tiếng Việt. Không dùng các từ trong đây để đặt tên biến/hàm/file. Xem taxonomy SOP để biết từ điển thay thế."
```

---

## 📋 CHECKLIST THỰC THI

- [ ] **[B-FIX-1]** Merge `sprint_b_continuity` vào `continuity`, xóa key cũ
- [ ] **[B-FIX-2]** Append `sprint_b_decisions` + `sprint_b_learnings` vào mảng chính, xóa key cũ
- [ ] **[B-FIX-3]** Đánh dấu `train_all_streams`, `nightly_maintenance` là DEPRECATED trong `key_files`
- [ ] **[B-FIX-4]** Đổi tên 4 key trong `trainers_inventory` cho phù hợp Taxonomy
- [ ] **[B-FIX-5]** Review `target_columns_v3` descriptions — xóa từ nhạy cảm trong text
- [ ] **[B-FIX-6]** Thêm `taxonomy_note` field để AI biết context của decisions/learnings
- [ ] **[B-FIX-7]** Cập nhật `phase` field: `"sprint-34-complete"` → `"sprint-34B-complete"`
- [ ] **[B-FIX-8]** Update `metadata.last_updated` sau khi sửa

---

## 🎯 TÓM TẮT

```
BRAIN HIỆN TẠI:
  ├── 54 violation chunks — chủ yếu trong decisions/learnings (lịch sử)
  ├── 15/15 trainer keys cần đổi tên theo Taxonomy
  ├── 2 cặp section song song (continuity + decisions) → nguồn sự thật kép
  ├── 3 key_files stale/deprecated chưa được đánh dấu
  └── phase field lỗi thời (chưa cập nhật Sprint B)

SAU KHI SỬA:
  ├── 1 nguồn sự thật duy nhất cho continuity
  ├── 1 mảng decisions[], 1 mảng learnings[] đầy đủ
  ├── Trainer keys align với Taxonomy SOP
  ├── key_files phản ánh đúng kiến trúc mới (deprecated rõ ràng)
  └── taxonomy_note bảo vệ AI khỏi bị nhiễm từ historical rationale
```

---
*Báo cáo được tổng hợp bởi Hội đồng Kiểm Toán — 2026-06-27*
