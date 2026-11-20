# PRD: System Integrity Patch — DinhSo Inference Pipeline
**Sprint**: SIP-01 (System Integrity Patch)
**Ngày tạo**: 2026-10-11
**Tác giả**: Council Review Session (bfc925a5)
**Priority**: P0 — Bug tài chính, fix trước khi trade ngày tiếp theo

---

## 1. Bối Cảnh & Nguồn Gốc

Sau phân tích 2 ngày báo cáo live (2026-10-10, 2026-10-11) kết hợp deep code review toàn pipeline, hội đồng xác nhận **5 BUG + 3 GAP** ảnh hưởng trực tiếp tới:
- Tính chính xác của báo cáo Telegram (user nhìn sai số, sai nhãn)
- Dữ liệu đầu vào của Portfolio Allocators (PA Allocate sai nguồn)
- Data integrity trong DB (confidence = 0.0 cho mọi NO_TRADE, thiếu M3 sentinel rows)

**Nguyên tắc xuyên suốt**: Tuân theo **Gene-First policy** — không hardcode K=2, K=3. Mọi fix phải tôn trọng quyết định của Gene/Model.

---

## 2. Tổng Quan Vấn Đề (Evidence-Based)

| ID | Loại | Tiêu đề ngắn | Mức độ | File chính |
|----|------|-------------|--------|------------|
| B-01 | BUG | Header Telegram mượn số M1 khi A_Allocator PASS | 🔴 CAO | `notifications.py` |
| B-02 | BUG | Portfolio fallback SQL `LIMIT 1` — thiếu dữ liệu combo | 🔴 CAO | `portfolio_executor.py` |
| B-03 | BUG | M3 `confidence_score` luôn 0.0 — sai key `confidence` | 🟡 TRUNG | `db_persistence.py` |
| B-04 | BUG | Combo Meta NO_TRADE hardcode 0.0 thay vì p_max thực | 🔴 CAO | `model_inference.py` |
| B-05 | BUG | Portfolio PA trả về số không thuộc bất kỳ stream nào | 🔴 CAO | `portfolio_executor.py` |
| G-01 | GAP | M3 không ghi NO_TRADE sentinel khi MetaOptimizer PASS | 🟡 TRUNG | `db_persistence.py` |
| G-02 | GAP | snapshot_store.save() chưa được gọi — PA luôn fallback | 🟡 TRUNG | `ml_inference_runner.py` |
| G-03 | GAP | M1_Top2, M2_Top2, M1_Top3 hardcode N/A trong Telegram | 🟢 THẤP | `notifications.py` |

---

## 3. Epics & User Stories

### E-01: Report Accuracy (P0)
**Mục tiêu**: Mọi trường trong Telegram report phản ánh đúng nguồn dữ liệu thực tế.

#### US-01: Fix Header Top Pick A_Allocator (B-01)
**Story**: As a trader, I want the A_Allocator header to show N/A when it is in NO_TRADE, so that I am not misled into thinking the Commander is active.

**Root Cause** (notifications.py L165-L171):
Fallback nguy hiểm: mượn số M1_Match2 nhưng nhãn vẫn là (A_Allocator).

**Acceptance Criteria**:
- AC-1: Khi a_allocator có status NO_TRADE trong DB, header hiển thị Top Pick (A_Allocator): N/A
- AC-2: Không có trường hợp nào header hiển thị số thuộc stream khác được nhãn là A_Allocator
- AC-3: Kelly Sizing vẫn hiển thị bình thường từ source M1/M2 thực tế

**Fix**: Xóa 2 fallback elif tại notifications.py L165-171, chỉ giữ block a_allocator.

**Estimation**: S (30 phút)

---

#### US-02: Fix Combo Meta NO_TRADE confidence = 0.0 (B-04)
**Story**: As a system analyst, I want to see the actual max probability of combo streams when they are in NO_TRADE.

**Root Cause** (model_inference.py L1186):
`confidence_score=0.0` hardcode khi `not db_records`. p_max thực từ `num_proba`/`meta_score` đã có nhưng bị bỏ.

**Acceptance Criteria**:
- AC-1: m2_combo2 NO_TRADE → confidence_score trong DB = p_max thực tế từ num_proba
- AC-2: m3_combo2 NO_TRADE tương tự — confidence phản ánh đúng xác suất cao nhất
- AC-3: Không ảnh hưởng tới PENDING records (vẫn dùng joint_p như cũ)

**Fix**: Tính combo_p_max từ df_infer_nums["num_proba"] hoặc day_cb2["meta_score"] trước DB block.

**Estimation**: S (30 phút)

---

#### US-03: Fix M3 confidence key mismatch (B-03)
**Story**: As a system analyst, I want M3 stream confidence scores to reflect actual model output probability, not always 0.0%.

**Root Cause** (db_persistence.py L483):
`alloc.get("confidence", 0.0)` — MetaOptimizer trả key "conf" hoặc "proba".

**Acceptance Criteria**:
- AC-1: Alloc với key "conf" được lưu đúng vào confidence_score
- AC-2: Fallback chain thử đủ confidence → conf → proba → 0.0
- AC-3: M3_Top2, M3_Match2 hiển thị conf > 0% khi có tín hiệu

**Fix** (1 dòng):
```
proba = alloc.get("confidence") or alloc.get("conf") or alloc.get("proba") or 0.0
```

**Estimation**: XS (5 phút)

---

#### US-04: Ẩn N/A streams chưa có Champion (G-03)
**Story**: As a trader, I want to not see N/A for M1_Top2, M2_Top2, M1_Top3 in the daily report.

**Root Cause** (notifications.py L294-301):
Template hardcode hiển thị 4 streams dù không có Champion.

**Acceptance Criteria**:
- AC-1: Dòng M1: N/A trong TOP 2 section bị ẩn nếu M1_Top2 không có Champion
- AC-2: Dòng M2: N/A trong TOP 2 section bị ẩn nếu M2_Top2 không có Champion
- AC-3: Dòng M1: N/A trong TOP 3 section bị ẩn nếu M1_Top3 không có Champion
- AC-4: Streams đang active hoặc PASS vẫn hiển thị bình thường

**Fix**: _fmt_stream trả None thay vì "N/A", template dùng filter để chỉ render các dòng không None.

**Estimation**: S (1-2 giờ)

---

### E-02: Portfolio Data Integrity (P0)
**Mục tiêu**: Portfolio Allocators phải nhận đúng data từ M1/M2 ngày hôm nay.

#### US-05: Điều tra và Fix B-05 — Portfolio consensus lệch
**Story**: As a trader, I need Portfolio Allocators to use today's M1/M2 signals.

**Evidence** (2026-10-11):
M1 Match2 = [02, 51, 25] | M2 Match2 = [65, 85]
PA X7 → Match2: 05, 99 ← Không tồn tại trong bất kỳ stream nào!

**Root Cause** (cần điều tra):
G-02 gây fallback SQL. Nếu role name trong pa_x7/pa_x2 không khớp model_name trong DB → query trả [] → PA tính từ empty data.

**Acceptance Criteria**:
- AC-1: Mọi số trong PA section phải tồn tại trong ít nhất 1 stream M1/M2/M3 ngày đó
- AC-2: Fallback SQL query đúng date = infer_date
- AC-3: Role name PA khớp chính xác model_name trong DB

**Bước điều tra**: Thêm debug log vào get_top_k_fn để in role, date, result ra stdout.

**Estimation**: M (3-5 giờ gồm điều tra + fix)

---

#### US-06: Fix Portfolio Fallback SQL LIMIT 1 (B-02)
**Story**: As a system, I need the Portfolio fallback to read ALL rows for a model on a given date.

**Root Cause** (portfolio_executor.py L157):
"SELECT ... ORDER BY id DESC LIMIT 1" — m2_combo2 ghi 5 rows/ngày, chỉ đọc được 1.

**Acceptance Criteria**:
- AC-1: Fallback SQL đọc TẤT CẢ rows theo date và model_name, không LIMIT 1
- AC-2: Kết quả được deduplicate và giữ thứ tự
- AC-3: get_top_k_fn trả về đúng k số sau khi merge tất cả rows

**Fix**: Thay LIMIT 1 → fetchall(), merge tất cả predicted_numbers, dedup bằng dict.fromkeys().

**Estimation**: S (1 giờ)

---

#### US-07: Implement Snapshot Save (G-02)
**Story**: As a system, I need snapshot_store.save() to be called after M1/M2 inference.

**Root Cause**: ml_inference_runner.py Phase 5.1 gọi Portfolio nhưng không có bước save snapshot trước đó.

**Acceptance Criteria**:
- AC-1: Sau Phase 5, DailySnapshotStore được save với proba_dict của ngày đó
- AC-2: Phase 5.1 Portfolio đọc snapshot thành công (không fallback sang SQL)
- AC-3: Nếu snapshot save fail, log warning nhưng không crash pipeline

**Note**: Phải kiểm tra API thực của DailySnapshotStore trước khi implement.

**Estimation**: M (2-3 giờ gồm verify API + implement)

---

### E-03: M3 Signal Completeness (P1)
**Mục tiêu**: M3 streams luôn có record trong DB mỗi ngày, dù là TRADE hay PASS.

#### US-08: Ghi M3 NO_TRADE Sentinel Rows (G-01)
**Story**: As a data analyst, I want M3_Top2 and M3_Match2 to always have a DB record each day.

**Root Cause** (db_persistence.py L474-521):
Khi m3_grouped rỗng (MetaOptimizer PASS hoàn toàn), không có row nào được ghi cho m3_top2/m3_match2.

**Acceptance Criteria**:
- AC-1: Mỗi ngày pipeline chạy xong, m3_top2 luôn có ít nhất 1 row trong DB
- AC-2: Mỗi ngày pipeline chạy xong, m3_match2 luôn có ít nhất 1 row trong DB
- AC-3: Row sentinel có status="NO_TRADE" và tag="[M3 — MetaOptimizer PASS]"
- AC-4: Nếu M3 có tín hiệu, sentinel row không được tạo (tránh duplicate)
- AC-5: Telegram hiển thị "🛡️ Pass" thay vì "N/A" cho M3_Top2 khi MetaOptimizer PASS

**Fix**: Sau khi ghi tất cả M3 streams có tín hiệu, loop qua M3_INFERENCE_STREAMS = ["top2", "match2", "combo2"], nếu stream chưa có trong m3_grouped thì append sentinel row.

**Estimation**: S (30 phút)

---

## 4. Non-Functional Requirements

| ID | Loại | Yêu cầu |
|----|------|---------|
| NFR-01 | Gene-First | Không hardcode K=2, K=3 trong bất kỳ fix nào. Gene quyết định số lượng. |
| NFR-02 | Backward Compat | Mọi fix không được thay đổi schema DB hay format predicted_numbers JSON |
| NFR-03 | Fail-Safe | Portfolio fallback SQL phải hoạt động đúng ngay cả khi snapshot unavailable |
| NFR-04 | Idempotency | Chạy pipeline 2 lần cùng ngày không tạo duplicate record |
| NFR-05 | Observability | Mọi bug fix phải kèm log rõ ràng để trace khi cần debug |

---

## 5. Thứ Tự Implement (Priority Order)

PHASE 1 — Hôm nay (trước khi trade ngày mai):
- US-03: B-03 — 1 dòng, db_persistence.py L483
- US-02: B-04 — ~10 dòng, model_inference.py L1173-1190
- US-01: B-01 — ~5 dòng xóa, notifications.py L165-171

PHASE 2 — Trước ngày mai (Portfolio integrity):
- US-05: B-05 — Điều tra debug + fix role name
- US-06: B-02 — LIMIT 1 → fetchall, portfolio_executor.py
- US-08: G-01 — Sentinel rows M3, db_persistence.py

PHASE 3 — Cải thiện dần:
- US-07: G-02 — Snapshot save, ml_inference_runner.py
- US-04: G-03 — Ẩn N/A streams, notifications template

---

## 6. Task Tracker

| Task ID | US | Mô tả | File | Status |
|---------|-----|-------|------|--------|
| **SIP-001** | US-03 | Fix B-03: alloc.get or-chain | `db_persistence.py:483` | `done` |
| **SIP-002** | US-02 | Fix B-04: combo_p_max trước DB block | `model_inference.py:1173` | `done` |
| **SIP-003** | US-01 | Fix B-01: Xóa 2 fallback elif header | `notifications.py:165` | `done` |
| **SIP-004** | US-05 | Debug B-05: Log get_top_k_fn | `portfolio_executor.py:149` | `done` |
| **SIP-005** | US-06 | Fix B-02: LIMIT 1 → fetchall + dedup | `portfolio_executor.py:157` | `done` |
| **SIP-006** | US-08 | Fix G-01: M3 sentinel rows | `db_persistence.py:521` | `done` |
| **SIP-007** | US-07 | Fix G-02: Snapshot save | `ml_inference_runner.py` | `done` |
| **SIP-008** | US-04 | Fix G-03: Ẩn N/A streams template | `notifications.py:294` | `done` |

---

## 7. Resolved Questions (Đã xác thực thực tế)

- **B-05 Root Cause**: PA là chiến lược giao thoa đa luồng (Cross-Asset Portfolio), phân bổ Match2 dựa trên các số xuất phát từ `m1_combo2`, `m2_combo2`, `m3_combo2` (quy định tại `portfolio_spec.py`). Ngày 2026-10-11, `m2_combo2` và `m3_combo2` đều PASS nên `pa_x7` fallback lấy 2 số của `m1_combo2` (`05`, `99`), do đó số này hoàn toàn thuộc về `m1_combo2`. B-02 (SQL LIMIT 1) đã được fix bằng `fetchall()` + deduplicate giữ rank order.
- **G-02 API**: Đã triển khai hàm `save_daily_component_snapshot()` chuẩn trong `src/strategy/portfolio/component_snapshot.py`, tích hợp lưu tự động sau Phase 5 trong `ml_inference_runner.py` để Portfolio Executor nạp trực tiếp Snapshot.
- **G-01 Scope**: Bao phủ cả 3 luồng M3 (`top2`, `match2`, `combo2`). Bất kỳ luồng nào MetaOptimizer PASS đều tự động ghi Sentinel Row `status='NO_TRADE'` kèm tag `[M3 — MetaOptimizer PASS]`.

---

## 8. Không Thay Đổi (Out of Scope)

- build_signal_rows logic cho M1/M2 — đúng
- _get_active_champion_threshold — đúng, Gene-First
- _fmt_portfolio_summary — đúng
- ACTIVE_STREAMS swarm count — đúng (fixed B10 trước đó)
- Kelly sizing calculation — đúng
- M3_Top2 ra nhiều số (61, 07, 50, 68) — bình thường, Gene quyết định số lượng

---

Ref: docs/planning/council_review_session_bfc925a5.md
