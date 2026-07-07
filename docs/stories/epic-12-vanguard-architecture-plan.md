---
title: EPIC 12 (Phase F) - Vanguard Architecture & Guardrails
description: Phase tái cấu trúc hệ thống A (Allocator) và B1-B3 (Blockers). Giữ nguyên M1,2,3,8.
tags: [phase, epic, architecture, taxonomy, allocator, guards]
---

# EPIC 12 (Phase F): Vanguard Architecture

> **Nhận định:** Đây là một Phase chiến lược (không phải Sprint đơn), bao gồm 4 Sprint con để triển khai tuần tự, cô lập rủi ro.

---

## 1. Hiện Trạng (Current State)

| Module | Tên Mới | Code Hiện Tại | Tình Trạng |
| :--- | :---: | :--- | :--- |
| M1, M2, M3 | **M1, M2, M3** | `src/strategy/feature_engineer.py`, trainers | ✅ Đang chạy, sinh lợi nhuận |
| M8 | **M8** | `src/strategy/m8_consensus_engineer.py` | ✅ Đang chạy tốt |
| **M4** | **A (Allocator)** | `src/strategy/module4_meta_evolution.py` | ❌ Lỗi KFold leakage, Logistic Regression — gây lỗ PnL |
| **M5** | **B1 (Regime Radar)** | `src/strategy/market_defenders.py` → `M5_RegimeDetector` | ⚠️ Có code (Entropy heuristic), CHƯA đấu nối vào pipeline |
| **M6** | **B2 (Calibrator)** | `src/scripts/prewarm_m6_calibrator.py` | ⚠️ Có stub, TODO chưa implement |
| **M7** | **B3 (Circuit Breaker)** | `src/strategy/market_defenders.py` → `M7_CircuitBreaker` | ⚠️ Có code (KL Divergence), đã nối vào `nightly_maintenance.py` |

---

## 2. Nguyên Nhân Cần Thay Đổi

- M4 đang dùng `KFold(shuffle=True)` → Data Leakage → weights âm cho M1 → đánh ngược xu hướng → **lỗ PnL thực tế**.
- Danh pháp M1→M8 không phản ánh luồng thực thi, gây nhầm lẫn cho team vận hành.
- M5, M6, M7 tuy có tài liệu nhưng chưa được đấu nối vào luồng Inference của M4.

---

## 3. Blast Radius Analysis (Kết quả /analyze)

### Vùng ĐỎ - Cần đập bỏ/code lại:
| File | Lý do |
| :--- | :--- |
| `src/strategy/module4_meta_evolution.py` | Thuật toán sai hoàn toàn (KFold + LogisticRegression) |
| `src/scripts/train_m4_meta.py` | Script train cho M4 cũ — cần viết lại cho A |
| `cache/models/m4_meta_evolution.pkl` | File model bị nhiễm leakage — phải xóa |

### Vùng VÀNG - Cần cập nhật tên/reference:
| File | Thay đổi cần làm |
| :--- | :--- |
| `src/scripts/ml_inference_runner.py` (L23, L54-55) | Đổi import `run_m4_meta_evolution` → `run_allocator` |
| `src/scripts/train_all_streams.py` (L44-54) | Đổi task `M4-META-EVOLUTION` → `A-ALLOCATOR` |
| `src/scripts/run_live_trading.py` (L82-87) | Đổi label M4 → A |
| `src/pipeline/model_inference.py` (L204-222) | Refactor hàm `run_m4_meta_evolution()` → `run_allocator()` |
| `src/pipeline/notifications.py` (L30-62) | Đổi key `m4_meta_evolution` → `a_allocator`, giữ nguyên logic Top-4 |
| `src/strategy/grading_engine.py` (L145) | Đổi string `m4_meta` trong regex → `a_allocator` |
| `src/strategy/vltk/meta_learner.py` | Cập nhật comment, đổi tên biến M4 → A |

### Vùng XANH - Frontend cần rename:
| File | Thay đổi cần làm |
| :--- | :--- |
| `src/frontend_app/src/services/api.js` (L36) | `getM4Status()` → `getAllocatorStatus()`, endpoint `/m4/status` → `/allocator/status` |
| `src/frontend_app/src/components/M4MetaLearner.jsx` | Đổi tên file → `AllocatorWidget.jsx`, cập nhật nội dung |
| `src/frontend_app/src/components/Overview.jsx` (L73-91) | Đổi key `defenses.m5` → `defenses.b1`, `defenses.m7` → `defenses.b3` |
| `src/frontend_app/src/components/DefensiveGuards.jsx` | Đổi toàn bộ tiêu đề M5→B1, M6→B2, M7→B3 |
| `src/frontend_app/src/components/AutoTrainManager.jsx` (L28) | Đổi id `m4_meta_evolution` → `a_allocator` |
| `src/frontend_app/src/App.jsx` (L8) | Đổi import `M4MetaLearner` → `AllocatorWidget` |

### Vùng AN TOÀN - Không đụng vào:
- Toàn bộ code M1, M2, M3 trainers
- `src/strategy/m8_consensus_engineer.py`, `m8_combo_generator.py`
- Database schema (chỉ thêm model_name mới, không xóa record cũ)

---

## 4. Danh Pháp Mới (Taxonomy)

| Cũ | Mới | Mẹo nhớ |
| :---: | :---: | :--- |
| M4 | **A** | **A**llocator — Chốt tiền |
| M5 | **B1** | **B**locker 1 — Radar chu kỳ |
| M6 | **B2** | **B**locker 2 — Ép xung xác suất |
| M7 | **B3** | **B**locker 3 — Cầu dao tổng |

*(B4, B5... dành cho các Blocker mới trong tương lai)*

---

## 5. Lộ Trình Sprint Con

### Sprint 36: Demolish M4 & Build A (The Allocator)
> **Tài liệu cũ liên quan:** `docs/stories/sprint-36-m4-refactor-plan.md` — chứa phân tích ban đầu về lỗi KFold.
> **Tài liệu PRD gốc:** `docs/planning/Claude review/sprint-20-expert-review.md` (Mục 8) — thiết kế OOF Stacking chuẩn.

**Context:**
- M4 hiện tại dùng `KFold(shuffle=True)` → rò rỉ tương lai vào quá khứ (Data Leakage).
- Thuật toán `LogisticRegression` cào bằng, sinh trọng số âm cho M1 → đánh ngược xu hướng.
- Thiếu tích hợp `regime_multiplier` trước bước inference.

**Các bước:**
1. Backup toàn bộ dự án ra `E:\GrowMindset\Backup\Dinh So`.
2. Xóa `cache/models/m4_meta_evolution.pkl`.
3. Tạo `src/strategy/a_allocator.py` với `XGBClassifier(max_depth=3)` + `TimeSeriesSplit(n_splits=5)`.
4. Viết lại `src/scripts/train_m4_meta.py` → `src/scripts/train_a_allocator.py`.
5. Refactor `src/pipeline/model_inference.py`: `run_m4_meta_evolution()` → `run_allocator()`.
6. Cập nhật `notifications.py`: đổi key lookup từ `m4_meta_evolution` → `a_allocator`.
7. Update Frontend: rename `M4MetaLearner.jsx` → `AllocatorWidget.jsx`, sửa API call.

---

### Sprint 37: Upgrade B1 (Regime Radar — Entropy → HMM)
> **Tài liệu cũ:** `docs/stories/sprint-20-phased-deployment-plan.md` (Mục 3 — M5 HMM/GMM).
> **Code hiện có:** `src/strategy/market_defenders.py` → class `M5_RegimeDetector` (Entropy heuristic, đã có logic cơ bản).
> **Nightly job:** `src/scripts/nightly_maintenance.py` (L106-110) đang gọi M5 nhưng kết quả chưa truyền vào A.

**Context:**
- B1 hiện là Heuristic (ngưỡng cứng 6.4/6.58) → dễ bị lỗi thời khi đặc tính dữ liệu thay đổi.
- B1 đã được gọi trong `nightly_maintenance.py` nhưng kết quả `regime` chưa được lưu vào DB hay truyền cho A.

**Các bước:**
1. Tách class `B1_RegimeRadar` từ `market_defenders.py` → file riêng `src/strategy/b1_regime_radar.py`.
2. Nâng thuật toán từ Entropy heuristic → HMM (`hmmlearn`) với BIC selection để tự tìm số trạng thái tối ưu.
3. Lưu output `regime` vào Redis cache hoặc file JSON để A đọc lúc inference.
4. Đấu nối: `nightly_maintenance.py` gọi B1 → lưu kết quả → A đọc khi chạy.

---

### Sprint 38: Build B2 (Calibrator)
> **Tài liệu cũ:** `docs/planning/Claude review/sprint-20-expert-review.md` (Mục Calibration).
> **Code hiện có:** `src/scripts/prewarm_m6_calibrator.py` — chỉ là stub với TODO, chưa implement thực sự.
> **Lưu ý:** `src/strategy/inference_m3_top.py` (L287-291) đã có calibration thủ công cho M3 bằng Platt Scaling đơn giản — có thể tái sử dụng logic này.

**Context:**
- M1, M2 đang xuất xác suất chưa được hiệu chỉnh (Uncalibrated Probability).
- Khi A dùng raw probabilities để tính Kelly sizing → Over-allocation.

**Các bước:**
1. Tạo `src/strategy/b2_calibrator.py`.
2. Implement Walk-Forward Calibration: chia lịch sử thành các cửa sổ 30 ngày, fit Isotonic Regression hoặc Platt Scaling trên từng cửa sổ.
3. Hook vào pipeline: sau khi M1/M2/M3 chạy xong → B2 gọt điểm → A nhận Calibrated Probabilities.

---

### Sprint 39: Productionize B3 (Circuit Breaker)
> **Tài liệu cũ:** `docs/planning/Claude review/sprint-20-master-deploy plan-review.md` (Mục M7 Isolation Forest).
> **Code hiện có:** `src/strategy/market_defenders.py` → class `M7_CircuitBreaker` (KL Divergence, đã implement). `nightly_maintenance.py` (L53-62) đang gọi M7 — có `is_tripped` nhưng chỉ dừng ở `log.warning`, chưa thực sự chặn pipeline.

**Context:**
- B3 đã có code logic nhưng chưa được "vũ khí hóa" — khi `is_tripped=True` chỉ log warning, không chặn inference.

**Các bước:**
1. Đổi tên class `M7_CircuitBreaker` → `B3_CircuitBreaker` trong file mới `src/strategy/b3_circuit_breaker.py`.
2. Thêm hard-stop: khi `is_tripped=True` → ghi flag vào `cache/system_state.json` → `ml_inference_runner.py` đọc flag, nếu True thì abort toàn bộ pipeline và gửi Telegram cảnh báo.
3. Thêm nâng cấp Isolation Forest (ngoài KL Divergence) để phát hiện Outlier đa chiều.

---

## 6. Kế Hoạch Cập Nhật Tài Liệu (Doc Ops)

Thực hiện trước khi bắt đầu Sprint 36:

- [ ] `docs/planning/checklist.md`: Append EPIC 12 tasks xuống cuối.
- [ ] `docs/architecture/system-design.md`: Vẽ lại Mermaid diagram với A và B1-B3.
- [ ] `docs/stories/multi-stream-architecture.md`: Search/replace M4→A, M5/6/7→B1/2/3.
- [ ] `docs/planning/prd.md`: Cập nhật bảng Glossary/Taxonomy.
- [ ] Xóa `docs/stories/sprint-36-m4-refactor-plan.md` (đã bị supersede bởi file này).
