---
title: EPIC 12 (Phase F) - Vanguard Architecture & Guardrails
description: Phase tái cấu trúc hệ thống A (Allocator) và B1-B3 (Blockers). Giữ nguyên M1,2,3,8.
tags: [phase, epic, architecture, taxonomy, allocator, guards]
---

# EPIC 12 (Phase F): Vanguard Architecture

> **Nhận định:** Đây là một Phase chiến lược (không phải Sprint đơn), bao gồm 5 Sprint con (38 → 41) để triển khai tuần tự, cô lập rủi ro.
>
> **Bản Final Review (Hội đồng):** [epic12-council-final-review.md](../analysis/features/epic12-council-final-review.md) — Bao gồm 4 vấn đề mới (V8-V11) phát hiện từ Code Audit.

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

- M4 đang dùng `KFold(shuffle=True)` → Data Leakage → weights âm cho M1 → Allocate ngược xu hướng → **lỗ PnL thực tế**.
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

### Vùng VÀNG - Cần cập nhật tên/reference (10 file):
| File | Thay đổi cần làm |
| :--- | :--- |
| `src/dinhso_engine.py` (L73) | Key dispatcher: `m4_meta_evolution` → `a_allocator` |
| `src/dinhso_engine.py` (L454, L485) | Import + gọi hàm `run_m4_meta_evolution` → `run_allocator` |
| `src/dinhso_engine.py` (L1361, L1367) | DB query: tương thích ngược `in_(["m4_meta_evolution", "a_allocator"])` |
| `src/scripts/ml_inference_runner.py` (L23, L55) | Đổi import `run_m4_meta_evolution` → `run_allocator` |
| `src/scripts/train_all_streams.py` (L50-51) | Đổi task `M4-META-EVOLUTION` → `A-ALLOCATOR`, sửa cmd |
| `src/scripts/run_live_trading.py` (L82-87) | Đổi label M4 → A |
| `src/pipeline/model_inference.py` (L204-227) | Refactor hàm `run_m4_meta_evolution()` → `run_allocator()` |
| `src/pipeline/notifications.py` (L31-37) | Đổi key `m4_meta_evolution` → `a_allocator`, giữ nguyên logic Top-4 |
| `src/strategy/grading_engine.py` (L145) | Regex tương thích ngược: `(?:m4_meta(?:_evolution)?\|a_allocator)` |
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

## 5. Lộ Trình Sprint Con (Đã cập nhật theo V2 & Sửa Xung Đột Lịch Sử)

> **Lưu ý Lịch sử:** Do Sprint 36 và 37 đã hoàn thành (Release v1.37.0), lộ trình này được Allocate lại số bắt đầu từ **Sprint 38** để tránh xung đột với `.brain`.

### Sprint 38: Emergency Patch — A v1 (Interim)
> Bản vá khẩn cấp: Dừng chảy máu PnL do KFold leakage. Chưa có regime/calibration.

**Các bước:**
1. Backup toàn bộ dự án có timestamp ra `E:\GrowMindset\Backup\Dinh So`.
2. **Archive** (KHÔNG xóa) `cache/models/m4_meta_evolution.pkl` thành `*.deprecated`.
3. Tạo `src/strategy/a_allocator.py` với `XGBClassifier(max_depth=3)` + `TimeSeriesSplit(n_splits=5)`.
   - **BẮT BUỘC:** Tạo hàm `build_oof_meta_features()` để lấy Out-of-Fold predictions của M1/M2/M3.
4. Đánh dấu version: `# A_VERSION = "v1_interim"` và log cảnh báo khi chạy.
5. Viết lại `src/scripts/train_a_allocator.py`.
6. Chỉ refactor các file gọi (`ml_inference_runner.py`, `notifications.py`, UI) **SAU KHI** A v1 pass quality gate (AUC OOS >= 0.52).
7. Đảm bảo regex trong `grading_engine.py` tương thích ngược (match cả `m4_meta*` và `a_allocator`).

---

### Sprint 39: Upgrade B1 (Regime Radar — Entropy → HMM)
> Nâng cấp B1 để nhận diện chu kỳ và lưu vào State dùng chung.

**Các bước:**
1. Tách class `B1_RegimeRadar` từ `market_defenders.py` → file riêng `src/strategy/b1_regime_radar.py`.
2. Nâng thuật toán từ Entropy heuristic → HMM (`hmmlearn`) với BIC selection để tự tìm số trạng thái tối ưu.
3. Lưu output `regime` vào `cache/system_state.json` (dùng chung file state với B3, KHÔNG dùng Redis).
4. Đấu nối: `nightly_maintenance.py` gọi B1 → lưu kết quả.

---

### Sprint 40: Build B2 (Calibrator)
> Gọt điểm xác suất (Calibration) để tránh Over-allocation cho A.

**Các bước:**
1. Tạo `src/strategy/b2_calibrator.py`.
2. Implement Walk-Forward Calibration: chia lịch sử thành các cửa sổ 30 ngày, fit Isotonic Regression hoặc Platt Scaling. Tái sử dụng tham chiếu từ `inference_m3_top.py`.
3. Hook vào pipeline: sau khi M1/M2/M3 chạy xong → B2 gọt điểm.

---

### Sprint 40.5: A v2 Final Retrain
> Tích hợp B1 và B2 vào A, hoàn thành kiến trúc Vanguard.

**Các bước:**
1. Retrain A với input đã có `regime` (B1) và calibrated proba (B2).
2. So sánh A v1 vs A v2: AUC, PnL, Max Drawdown trên cùng OOS holdout.
3. Khi A v2 vượt A v1 trên 2/3 metrics, đổi `A_VERSION = "v2_final"`.
4. Archive A v1 giống cách đã làm với M4 cũ.

---

### Sprint 41: Productionize B3 (Circuit Breaker)
> Triển khai cầu dao tổng có khả năng tự phục hồi.

**Các bước:**
1. Đổi tên class `M7_CircuitBreaker` → `B3_CircuitBreaker` trong `src/strategy/b3_circuit_breaker.py`.
2. Implement logic `check_and_update_breaker_state()`: auto-reset sau 3 ngày bình thường liên tiếp.
3. Chạy **Shadow Mode 7 ngày** (chỉ log, không chặn) trước khi kích hoạt hard-stop thật.
4. Thêm cảnh báo Telegram riêng khi trip kéo dài > 14 ngày cần người can thiệp.
5. Tạo hàm `manual_reset()` có audit log ghi rõ người duyệt và lý do.
6. Thêm nâng cấp Isolation Forest chạy song song với KL Divergence.

---

## 6. Kế Hoạch Cập Nhật Tài Liệu (Doc Ops) & Guardrails

Thực hiện trước khi bắt đầu Sprint 38:

- [ ] **Quy tắc Rename M4->A:** Tuyệt đối KHÔNG bulk search/replace. Chỉ sửa tay theo các identifier (`m4_meta_evolution` -> `a_allocator`, `M4MetaLearner` -> `AllocatorWidget`, v.v.). Chạy `grep -rn "\bM4\b"` sau khi sửa để kiểm tra.
- [ ] `docs/planning/checklist.md`: Append EPIC 12 tasks xuống cuối (bao gồm cả Sprint 40.5).
- [ ] `docs/architecture/system-design.md`: Vẽ lại Mermaid diagram, thể hiện rõ luồng B1/B2 → A.
- [ ] `docs/planning/prd.md`: Cập nhật bảng Glossary/Taxonomy, chú thích A có 2 version (v1_interim và v2_final).
- [ ] MỚI: `docs/planning/rollback-procedures.md` — ghi rõ cách rollback về M4 cũ nếu A v1/v2 gặp sự cố nghiêm trọng trong 30 ngày đầu.
- [ ] Xóa `docs/stories/sprint-36-m4-refactor-plan.md` (đã bị supersede).
