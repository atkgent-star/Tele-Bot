---
title: "EPIC 12 — Final Council Verdict (Hội Đồng Chuyên Gia)"
description: Bản phán quyết cuối cùng dựa trên Code Audit thực tế
tags: [epic, architecture, council-review, final]
reviewed_by: [System Architect, ML Engineer, MLOps, Quant Risk]
date: 2026-07-08
---

# 🏛️ EPIC 12 — PHÁN QUYẾT CUỐI CÙNG CỦA HỘI ĐỒNG

> **Hội đồng:** System Architect · ML Engineer · MLOps · Quant Risk
> **Đầu vào:** Plan V1 + Review V2 + **Code Audit thực tế** (26 file source)

---

## 1. VERDICT TỔNG HỢP

Bản Plan hiện tại (`epic-12-vanguard-architecture-plan.md`) đã tích hợp đúng các sửa chữa từ V2 (Sprint numbering, Archive thay vì xóa, OOF, Circuit Breaker reset, System State chung). Tuy nhiên, sau khi **kiểm chứng trực tiếp trên codebase**, Hội đồng phát hiện thêm **4 vấn đề mới** chưa được Top cập trong cả V1 lẫn V2.

| # | Vấn Top | Nguồn phát hiện | Mức độ |
|---|--------|-----------------|--------|
| V1-V7 | 7 vấn đề từ V2 Review | Đã tích hợp vào Plan | ✅ Đã xử lý |
| **V8** | `dinhso_engine.py` bị thiếu trong Blast Radius — có **5 điểm tham chiếu M4** | Code Audit | 🔴 **Blocking** |
| **V9** | `train_m4_meta.py` dùng `class_weight='balanced'` — lặp lại lỗi Statistical Illusion đã học ở Sprint 12 | Code Audit | 🔴 **Blocking** |
| **V10** | `train_all_streams.py` (L50-51) gọi trực tiếp `module4_meta_evolution` — không qua `train_m4_meta.py` | Code Audit | 🟡 Quan trọng |
| **V11** | File `.bak_*` (backup cũ) cũng chứa reference `m4_meta_evolution` — nếu không loại ra sẽ gây nhiễu grep kiểm tra | Code Audit | 🟡 Cần xử lý |

---

## 2. CHI TIẾT VẤN ĐỀ MỚI

### V8 — `dinhso_engine.py` THIẾU trong Blast Radius (🔴 Blocking)

Bảng "Vùng VÀNG" của Plan liệt kê 7 file, nhưng **thiếu hoàn toàn** `src/dinhso_engine.py` — file lõi của hệ thống (1505 dòng). Kiểm chứng code cho thấy:

| Dòng | Nội dung | Sửa thành |
|------|----------|-----------|
| L73 | `"m4_meta_evolution": "src/scripts/train_m4_meta.py"` | `"a_allocator": "src/scripts/train_a_allocator.py"` |
| L454 | `run_m4_meta_evolution,` (import) | `run_allocator,` |
| L485 | `proba_dict = run_m4_meta_evolution(proba_dict)` | `proba_dict = run_allocator(proba_dict)` |
| L1361 | `ModelSignal.model_name == "m4_meta_evolution"` | Dùng `model_name.in_(["m4_meta_evolution", "a_allocator"])` |
| L1367 | `ModelSignal.model_name == "m4_meta_evolution"` | Dùng `model_name.in_(["m4_meta_evolution", "a_allocator"])` |

> ⚠️ **CAUTION:** Nếu bỏ sót file này, hệ thống sẽ **không thể gọi A mới** qua Dispatcher và API endpoint `/api/m4/status` sẽ trả về lỗi 500.

### V9 — `class_weight='balanced'` trong M4 cũ (🔴 Blocking)

Tại `module4_meta_evolution.py` dòng 51:
```python
meta_model = LogisticRegression(class_weight='balanced', random_state=42)
```

Bài học `.brain` (Sprint 12 Learning) đã ghi rõ:
> *"Tuyệt đối không dùng `class_weight='balanced'` khi cần mô phỏng allocate position bằng tiền thật."*

Khi viết `a_allocator.py`, **PHẢI CHẮC CHẮN** không lặp lại sai lầm này. XGBClassifier mặc định **KHÔNG** dùng balanced — nhưng cần có unit test kiểm tra.

### V10 — `train_all_streams.py` gọi sai module

Tại `train_all_streams.py` dòng 51:
```python
"cmd": [sys.executable, "-m", "src.strategy.module4_meta_evolution"]
```

File này gọi thẳng `module4_meta_evolution` thay vì `train_m4_meta.py` — gây confusion vì `module4_meta_evolution.__main__` chỉ in log test, không train gì. Cần sửa thành `train_a_allocator` khi refactor.

### V11 — File `.bak_*` gây nhiễu

Có 2 file backup cũ chứa reference:
- `src/pipeline/model_inference.py.bak_20260628_003509`
- `src/dinhso_engine.py.bak_20260628_003509`

Khi chạy `grep -rn "\bM4\b"` để kiểm tra sau rename, các file này sẽ xuất hiện gây nhiễu. Cần loại trừ `*.bak_*` trong lệnh grep hoặc di chuyển vào thư mục archive.

---

## 3. BẢN ĐỒ BLAST RADIUS HOÀN CHỈNH (Đã cập nhật)

### Vùng ĐỎ — Đập bỏ/Code lại:
| File | Hành động |
|:-----|:----------|
| `src/strategy/module4_meta_evolution.py` | Thay bằng `src/strategy/a_allocator.py` |
| `src/scripts/train_m4_meta.py` | Thay bằng `src/scripts/train_a_allocator.py` |
| `cache/models/m4_meta_evolution.pkl` | **Archive** sang `cache/models/archive/` |

### Vùng VÀNG — Backend refactor (10 file):
| # | File | Dòng | Thay đổi |
|---|:-----|:-----|:---------|
| 1 | `src/dinhso_engine.py` | L73 | Key dispatcher: `m4_meta_evolution` → `a_allocator` |
| 2 | `src/dinhso_engine.py` | L454 | Import: `run_m4_meta_evolution` → `run_allocator` |
| 3 | `src/dinhso_engine.py` | L485 | Gọi hàm: `run_m4_meta_evolution()` → `run_allocator()` |
| 4 | `src/dinhso_engine.py` | L1361, L1367 | DB query: tương thích ngược `in_([...])` |
| 5 | `src/scripts/ml_inference_runner.py` | L23, L55 | Import + gọi hàm |
| 6 | `src/scripts/train_all_streams.py` | L50-51 | Task name + cmd |
| 7 | `src/pipeline/model_inference.py` | L204-227 | Hàm `run_m4_meta_evolution()` → `run_allocator()` |
| 8 | `src/pipeline/notifications.py` | L31-37 | Key lookup `m4_meta_evolution` → `a_allocator` |
| 9 | `src/strategy/grading_engine.py` | L145 | Regex tương thích ngược (V6) |
| 10 | `src/scripts/run_live_trading.py` | L82-87 | Label M4 → A |

### Vùng XANH — Frontend (6 file):
| # | File | Thay đổi |
|---|:-----|:---------|
| 1 | `src/frontend_app/src/services/api.js` | `getM4Status()` → `getAllocatorStatus()` |
| 2 | `src/frontend_app/src/components/M4MetaLearner.jsx` | Rename file → `AllocatorWidget.jsx` |
| 3 | `src/frontend_app/src/components/Overview.jsx` | Key `defenses.m5/m7` → `defenses.b1/b3` |
| 4 | `src/frontend_app/src/components/DefensiveGuards.jsx` | Tiêu Top M5→B1, M6→B2, M7→B3 |
| 5 | `src/frontend_app/src/components/AutoTrainManager.jsx` | ID `m4_meta_evolution` → `a_allocator` |
| 6 | `src/frontend_app/src/App.jsx` | Import `M4MetaLearner` → `AllocatorWidget` |

### Vùng DỌN DẸP — File backup:
| File | Hành động |
|:-----|:----------|
| `src/pipeline/model_inference.py.bak_20260628_003509` | Di chuyển vào `cache/models/archive/` hoặc xóa |
| `src/dinhso_engine.py.bak_20260628_003509` | Di chuyển vào `cache/models/archive/` hoặc xóa |

### Vùng AN TOÀN — KHÔNG ĐỤNG:
- Toàn bộ code M1, M2, M3 trainers
- `src/strategy/m8_consensus_engineer.py`, `m8_combo_generator.py`
- Database schema (chỉ thêm `model_name` mới, không xóa record cũ)

---

## 4. LỘ TRÌNH SPRINT HOÀN THIỆN (FINAL)

```mermaid
gantt
    title EPIC 12 - Vanguard Architecture Timeline
    dateFormat YYYY-MM-DD
    
    section Sprint 38
    Emergency Patch A v1    :s38, 2026-07-09, 3d
    
    section Sprint 39
    B1 Regime Radar HMM     :s39, after s38, 3d
    
    section Sprint 40
    B2 Calibrator           :s40, after s39, 3d
    
    section Sprint 40.5
    A v2 Final Retrain      :s40h, after s40, 2d
    
    section Sprint 41
    B3 Circuit Breaker      :s41, after s40h, 3d
```

### Sprint 38: Emergency Patch — A v1 (Interim)

**Mục tiêu duy nhất:** Dừng chảy máu PnL do KFold leakage.

**Trình tự thực hiện nghiêm ngặt:**

```
PHASE 0 — Chuẩn bị (Trước khi code)
├─ 0.1 Backup dự án có timestamp
├─ 0.2 Archive m4_meta_evolution.pkl → cache/models/archive/
├─ 0.3 Di chuyển 2 file .bak_* vào cache/models/archive/
└─ 0.4 Tạo scripts/rollback_to_m4.ps1

PHASE 1 — Xây A v1 (Code mới)
├─ 1.1 Tạo src/strategy/a_allocator.py
│   ├─ build_oof_meta_features() — BẮT BUỘC dùng TimeSeriesSplit
│   ├─ A_VERSION = "v1_interim"
│   ├─ get_a_version_warning() → log mỗi lần chạy
│   └─ CẤM class_weight='balanced' (V9)
├─ 1.2 Tạo src/scripts/train_a_allocator.py
│   └─ Đọc từ _oos_audit.jsonl thay vì predict trực tiếp
└─ 1.3 Train + Validate A v1
    └─ Quality Gate: AUC OOS ≥ 0.52

PHASE 2 — Refactor (CHỈ SAU KHI A v1 pass QG)
├─ 2.1 Sửa 10 file Backend (theo bảng Vùng VÀNG ở trên)
│   └─ Compound identifier ONLY — không bulk search/replace
├─ 2.2 Sửa 6 file Frontend (theo bảng Vùng XANH)
├─ 2.3 Regex grading_engine.py tương thích ngược
│   └─ ALLOCATOR_MODEL_PATTERN = r"(?:m4_meta(?:_evolution)?|a_allocator)"
└─ 2.4 Chạy grep xác nhận:
    └─ grep -rn "\bm4_meta" src/ --include="*.py" --exclude="*.bak_*"
```

**DoD Sprint 38:**
- [ ] `a_allocator.py` tồn tại với `build_oof_meta_features()` dùng `TimeSeriesSplit`
- [ ] `A_VERSION = "v1_interim"` — log warning mỗi lần chạy
- [ ] Không sử dụng `class_weight='balanced'` (unit test xác nhận)
- [ ] Quality gate: AUC OOS ≥ 0.52 trước khi refactor
- [ ] File cũ được archive, KHÔNG bị xóa vĩnh viễn
- [ ] `scripts/rollback_to_m4.ps1` tồn tại và chạy được
- [ ] Toàn bộ 10 file Backend + 6 file Frontend đã refactor
- [ ] Regex `grading_engine.py` match cả `m4_meta*` và `a_allocator`
- [ ] `grep` trả về 0 kết quả (trừ grading regex backward-compat)
- [ ] `dinhso_engine.py` TRAINER_SCRIPT_MAP đã cập nhật key `a_allocator`
- [ ] API endpoint M4 status query tương thích ngược với dữ liệu DB cũ

---

### Sprint 39: B1 Regime Radar (HMM)

**DoD:**
- [ ] `src/strategy/b1_regime_radar.py` tồn tại, tách khỏi `market_defenders.py`
- [ ] HMM + BIC selection tự chọn số trạng thái (không hardcode)
- [ ] Ghi vào `cache/system_state.json` → `state["regime"]["current"]`
- [ ] `nightly_maintenance.py` gọi B1, verify file state cập nhật đúng ngày
- [ ] File `market_defenders.py` giữ nguyên class `M5_RegimeDetector` cho backward-compat (không xóa)

### Sprint 40: B2 Calibrator

**DoD:**
- [ ] `src/strategy/b2_calibrator.py` tồn tại
- [ ] Walk-Forward Calibration theo cửa sổ 30 ngày (Isotonic hoặc Platt)
- [ ] Tái sử dụng tham chiếu logic Platt từ `inference_m3_top.py` (L287-291)
- [ ] Test: Brier Score sau calibration ≤ Brier Score trước calibration
- [ ] Hook vào pipeline: M1/M2/M3 → B2 → A

### Sprint 40.5: A v2 Final Retrain

**DoD:**
- [ ] A v2 nhận đủ input: `regime` (B1) + calibrated probabilities (B2)
- [ ] Báo cáo so sánh A v1 vs A v2: AUC, PnL, Max Drawdown trên cùng OOS holdout
- [ ] `A_VERSION = "v2_final"` chỉ khi A v2 vượt A v1 trên ≥ 2/3 metrics
- [ ] Archive A v1 (không xóa)

### Sprint 41: B3 Circuit Breaker (Productionize)

**DoD:**
- [ ] `src/strategy/b3_circuit_breaker.py` tồn tại, tách khỏi `market_defenders.py`
- [ ] `check_and_update_breaker_state()` có auto-reset sau 3 ngày bình thường
- [ ] **Shadow Mode 7 ngày** trước khi kích hoạt hard-stop thật
- [ ] Cảnh báo Telegram riêng khi trip > 14 ngày
- [ ] `manual_reset()` có audit log
- [ ] Isolation Forest chạy song song với KL Divergence (không thay thế)
- [ ] File `market_defenders.py` giữ nguyên class `M7_CircuitBreaker` cho backward-compat

---

## 5. DOC OPS & GUARDRAILS (Trước Sprint 38)

### Quy tắc Rename (Bắt buộc tuân thủ)
```
1. KHÔNG BAO GIỜ bulk search/replace "M4" hoặc "A" đơn lẻ
2. CHỈ dùng compound identifier cụ thể:
   - "m4_meta_evolution"     → "a_allocator"
   - "M4MetaLearner"        → "AllocatorWidget"
   - "run_m4_meta_evolution" → "run_allocator"
   - "getM4Status"           → "getAllocatorStatus"
   - "/m4/status"            → "/allocator/status"
   - "M4-META-EVOLUTION"     → "A-ALLOCATOR"
3. Docs: dùng "Module A (Allocator)" thay vì "A" đơn lẻ
4. Grep kiểm tra: --exclude="*.bak_*" --exclude-dir="archive"
```

### Checklist Doc Ops
- [ ] `docs/planning/checklist.md`: Append EPIC 12 tasks (Sprint 38→41)
- [ ] `docs/architecture/system-design.md`: Vẽ lại diagram B1/B2 → A
- [ ] `docs/planning/prd.md`: Cập nhật Glossary (A v1_interim / v2_final)
- [ ] `docs/planning/rollback-procedures.md`: Quy trình rollback M4
- [ ] Xóa `docs/stories/sprint-36-m4-refactor-plan.md` (đã bị supersede)

---

## 6. KẾT LUẬN HỘI ĐỒNG

> **APPROVED WITH CONDITIONS** — Plan đã đủ điều kiện triển khai, với điều kiện bắt buộc cập nhật Blast Radius bổ sung `dinhso_engine.py` (V8) và tuân thủ lệnh cấm `class_weight='balanced'` (V9).

**Ước lượng effort:** ~12-15 ngày cho toàn bộ EPIC 12 (5 Sprint con).

**Rủi ro lớn nhất:** Sprint 38 (A v1) là nút thắt cổ chai — nếu Quality Gate không đạt, toàn bộ timeline bị dịch.

**Khuyến nghị:** Bắt đầu Sprint 38 ngay, song song chuẩn bị Doc Ops.

---

*Bản phán quyết cuối cùng — Hội Đồng Chuyên Gia AI*
*EPIC 12 Phase F | Version: FINAL | Date: 2026-07-08*
*Reference: [epic12-vanguard-architecture-v2.md](../../planning/Claude%20review/epic12-vanguard-architecture-v2.md) · [epic-12-vanguard-architecture-plan.md](../stories/epic-12-vanguard-architecture-plan.md) · [sprint40-b2-calibrator-plan.md](../stories/sprint40-b2-calibrator-plan.md)*
