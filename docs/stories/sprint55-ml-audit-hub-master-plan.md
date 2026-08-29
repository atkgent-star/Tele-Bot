# 🏛️ SPRINT 55: ML AUDIT & BACKTEST HUB CLOSED-LOOP MLOPS MASTER INTEGRATION

> **Sprint Code:** SPRINT-55  
> **Status:** READY-TO-CODE  
> **Owner:** ABI Council & Senior MLOps Engineer  
> **Master Reference:** [`docs/planning/Claude review/ML_AUDIT_HUB_MASTER_PLAN.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/ML_AUDIT_HUB_MASTER_PLAN.md)  
> **Target Systems:** Backend Engine, Strategy Lab, Viện Kiểm Sát MLOps, Cloud GPU Hub, Web Dashboard  

---

## 🎯 I. TỔNG QUAN & PHÂN TÍCH CỦA HỘI ĐỒNG (COUNCIL REVIEW)

### 1. Bối Cảnh & Đánh Giá Master Plan
Hội đồng kỹ thuật ABI đã phân tích chuyên sâu tài liệu [`ML_AUDIT_HUB_MASTER_PLAN.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/ML_AUDIT_HUB_MASTER_PLAN.md). Đây là bản thiết kế hoàn chỉnh nhất từ trước đến nay, giải quyết dứt điểm 3 điểm nghẽn lớn:
1. **Lấp đầy 5/7 lỗ hổng cốt tử bị bỏ sót ở các plan trước**:
   - `Lookahead Bias & Vault Leakage`: PCA fit toàn bộ 10 năm và DB fallback nạp cả 120 ngày holdout.
   - `Combo Payout Bug`: Công thức sai $15\text{x}$ đơn lẻ thay vì tổ hợp $C(n, 2) \times 10\text{x}$.
   - `Base Rate Mismatch`: Dùng chung $P_{abs} = 0.60$ khiến Top 2/Top 3 tê liệt.
   - `Probability Inflation`: Thiếu Isotonic Calibration khi `scale_pos_weight = 999`.
   - `Train-Serve Skew`: `LabelEncoder` lúc train lệch cột với `pd.get_dummies` lúc inference.
2. **Khắc phục 9 Gaps thực thi trong ML Audit & Backtest Hub**:
   - Xóa bỏ 100% mã random mock trong `RealityGapEvaluator`.
   - Ngăn chặn việc Quality Gate đọc PnL từ tên file hoặc API Promote bypass kiểm toán.
   - Sửa chu trình Autonomous 8 chặng audit từng candidate và auto-promote theo allowlist.
   - Sửa lỗi crash runtime frontend `setStagingCandidates` và bổ sung bảng đối soát Diff Table.
3. **Thống nhất 3 nguyên tắc kiến trúc**:
   - **V1**: Nguồn tham chiếu Payout tập trung duy nhất tại `payout_config.json`.
   - **V2**: Đồng bộ A_Allocator theo chuẩn `WFOSplitter` (Expanding Window) đã sealed.
   - **V3**: Bóc tách rành mạch giữa **Trade Log** (`_oos_audit.jsonl`) và **Promotion Verdict** (`*_audit.json`).

---

## 🗺️ II. SƠ ĐỒ LUỒNG THỰC THI & PHỤ THUỘC (DEPENDENCY GRAPH)

```mermaid
flowchart TD
    subgraph P0 ["Phase 0: Prerequisites"]
        T01["Task 55.1: Centralize Payout Config"]
        T02["Task 55.2: Vá TRAINER_SCRIPT_MAP"]
    end

    subgraph P1 ["Phase 1: Engine Layer"]
        T11["Task 55.3: Xóa Random Mock Sandbox"]
        T12["Task 55.4: Breadth Check Sandbox"]
        T13["Task 55.5: Fix Combo Payout C(n,k)"]
        T14["Task 55.6: Strict EV & Top3 Cap"]
    end

    subgraph P2A ["Phase 2A: Candidate Ingestion"]
        T2A1["Task 55.7: CandidateHarvester"]
        T2A2["Task 55.8: hub_client Ingest & Shards"]
        T2A3["Task 55.9: Autonomous Chặng 1 & 4"]
        T2A4["Task 55.10: Auto-Promote Allowlist"]
    end

    subgraph P2B ["Phase 2B: Model Quality Fixes"]
        T2B1["Task 55.11: PCA Refit & Vault Cutoff"]
        T2B2["Task 55.12: Per-Stream Thresholds"]
        T2B3["Task 55.13: Isotonic Calibration"]
        T2B4["Task 55.14: Train-Serve Encoding"]
    end

    subgraph P3 ["Phase 3: Audit & Report Layer"]
        T31["Task 55.15: compute_8_metrics & Deltas"]
        T32["Task 55.16: Portfolio Audit Mode"]
        T33["Task 55.17: Quality Gate Check Audit Thật"]
        T34["Task 55.18: Report Warning Flags"]
    end

    subgraph P4 ["Phase 4: API Safety & Schedulers"]
        T41["Task 55.19: promote-candidate Chặn FAIL"]
        T42["Task 55.20: Dynamic Budget & Anti-Deadlock"]
        T43["Task 55.21: Cloud Shards API Fallback"]
    end

    subgraph P5 ["Phase 5: Frontend Dashboard"]
        T51["Task 55.22: Fix Crash & Staging Diff Table"]
    end

    subgraph P6 ["Phase 6: Verification"]
        T61["Task 55.23: 10/10 Integration Test Suite"]
    end

    P0 --> P1
    P0 --> P2A
    P0 --> P2B
    P1 --> P3
    P2B --> P3
    P2A --> P4
    P3 --> P4
    P3 --> P5
    P4 --> P6
    P5 --> P6
```

---

## 📋 III. CHI TIẾT CÁC TASKS TRONG SPRINT 55

### 🟢 PHASE 0: PREREQUISITES (Chuẩn Hóa Cấu Hình & Dispatcher)

#### Task 55.1: Tập Trung Hóa `payout_config.json`
- **File:** `payout_config.json`
- **Nội dung:** Bổ sung `top3_cost` (23,000) và `top3_payout` (400,000). Đảm bảo mọi module đọc cấu hình từ file này, không hardcode giá trị trong mã nguồn.
- **DoD:** `grep -rn "70000\|80000\|10x\|15x" src/strategy/ src/scripts/` không còn kết quả nào nằm ngoài `payout_config.json`.

#### Task 55.2: Vá `TRAINER_SCRIPT_MAP` Bỏ Rơi Model
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Bổ sung ánh xạ cho `m3_center_top3` và `m3_center_match3` trỏ tới script trainer tương ứng.
- **DoD:** Round-Robin dispatcher giao bài đầy đủ cho mọi model trong `autotrain_config.json["models"]`.

---

### 🧪 PHASE 1: ENGINE LAYER (Sandbox Backtest & Combinatorial Math)

#### Task 55.3: Xóa Random Mock Trong `RealityGapEvaluator`
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:** Xóa bỏ hoàn toàn `np.random.seed` và `np.random.uniform`. Truy vấn trực tiếp 90 ngày kết quả mở thưởng từ `dinhso.db` (`table_results`) theo thứ tự thời gian để tính PnL thực tế.
- **DoD:** Chạy 2 lần liên tiếp trên cùng dữ liệu cho kết quả trùng khớp 100% (Deterministic).

#### Task 55.4: Kiểm Tra Độ Rộng Lệnh (Daily Breadth Check)
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:** Đếm số vé Allocate thực tế mỗi ngày. Gắn cờ `TURNOVER_DRAG_WARNING` nếu Top 3 bao quá 2 tâm/ngày hoặc `EXCESSIVE_BREADTH_DRAG` nếu phát sinh > 20 vé/ngày.
- **DoD:** Phát hiện và cảnh báo chính xác khi mô hình cào dàn.

#### Task 55.5: Khắc Phục Công Thức PnL Combo 2/3 Chuẩn Tổ Hợp $C(n, k)$
- **File:** [`src/strategy/combinatorial_portfolio_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py)
- **Nội dung:** Tính chi phí và PnL theo từng cặp độc lập $C(n, k)$ nhân `cost_per_leg` và `payout_per_leg`, triệt tiêu lỗi coi cả dàn số là 1 lệnh ăn $15\text{x}$.
- **DoD:** Đặt 5 số (10 cặp) Hit 1 cặp cho Net PnL = $0$ (thay vì $+14,000$ như bug cũ).

#### Task 55.6: Lọc Kỳ Vọng Dương (Strict EV) & Khóa Trần Top 3 (Tối Đa 2 Tâm)
- **File:** [`src/strategy/combinatorial_portfolio_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py)
- **Nội dung:** `solve_top3()` áp trần `MAX_CENTERS_PER_TAIL = 2`. Chỉ sinh tín hiệu khi $EV > 0$.
- **DoD:** Không bao giờ sinh quá 2 chữ số tâm cho mỗi đuôi số.

---

### 📦 PHASE 2A: CANDIDATE PIPELINE INTEGRITY (Harvester & Staging Flow)

#### Task 55.7: Xây Dựng Module `CandidateHarvester`
- **File mới:** [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py)
- **Nội dung:** Quét tất cả `models/optuna_*.db`, trích xuất Top 1–3 trials có Objective cao nhất và ghi vào `models_staging/{stream}_candidate_{trial_id}_threshold.json`.
- **DoD:** Trích xuất thành công candidates từ Optuna DB test sang `models_staging/`.

#### Task 55.8: Tự Động Ingest & Đồng Bộ Đội Hình Shards Trong `hub_client.py`
- **File:** [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py)
- **Nội dung:** `download_and_promote()` tự động giải nén và gọi `CandidateHarvester` ngay cả khi thiếu marker. Bổ sung `m8_consensus` và `a_allocator` vào `STAGE2_META_MODELS`.
- **DoD:** Không còn job nào bị bỏ rơi kết quả khi Kaggle chạy xong 10 tiếng.

#### Task 55.9: Sửa Chặng 1 & Chặng 4 Trong `autonomous_pipeline.py`
- **File:** [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)
- **Nội dung:** Chặng 1 gọi `CandidateHarvester` thật. Chặng 4 lặp qua **toàn bộ** candidates trong staging để kiểm toán độc lập, sinh file `*_audit.json` và trả về `allowlist` các candidate PASS.
- **DoD:** Không còn tình trạng chỉ audit 1 candidate đầu tiên rồi bỏ qua các candidate còn lại.

#### Task 55.10: Sửa Chặng 7: Auto-Promote Nghiêm Ngặt Theo Allowlist
- **File:** [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)
- **Nội dung:** Chỉ copy các candidate có trong allowlist PASS vào `models_champion/`, cấm copy cào bằng toàn bộ thư mục staging.
- **DoD:** Candidate FAIL hoặc chưa audit không bao giờ lọt vào `models_champion/`.

---

### 🧬 PHASE 2B: MODEL QUALITY & ANTI-LEAKAGE FIXES

#### Task 55.11: Tái Fit PCA Theo Từng WFO Fold & Bảo Vệ The Vault Cutoff
- **File:** [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py)
- **Nội dung:** Fit PCA 5-D độc lập trên tập Train của từng Fold WFO (dùng `WFOSplitter`), cấm fit PCA global. DB Fallback tự động cắt bỏ 16 ngày Vault Holdout.
- **DoD:** Components của Fold 1 khác biệt có ý nghĩa thống kê so với Fold 5.

#### Task 55.12: Chuẩn Hóa Ngưỡng Lọc Phân Vùng Per-Stream
- **File:** [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py)
- **Nội dung:** `get_effective_threshold(stream)` đọc trực tiếp từ metadata của từng Champion, xóa bỏ hoàn toàn hardcode `P_abs = 0.60`.
- **DoD:** Top 2 (Base Rate 1.43%) và Match 2 (Base Rate 24%) áp dụng 2 ngưỡng xác suất riêng biệt.

#### Task 55.13: Isotonic Probability Calibration Cho `scale_pos_weight = 999`
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Nội dung:** Tích hợp `IsotonicRegression(out_of_bounds="clip")` để nắn chỉnh xác suất dự báo về đúng phân phối thực tế.
- **DoD:** Giảm Expected Calibration Error (ECE) xuống dưới 0.02.

#### Task 55.14: Khắc Phục Train-Serve Skew Trong Categorical Encoding
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Nội dung:** Lưu encoder đã fit lúc train vào `cache/models/{stream}_encoders.pkl` và nạp lại lúc inference bằng `transform()`, loại bỏ `pd.get_dummies()`.
- **DoD:** Số lượng và thứ tự cột feature giữa Train và Inference trùng khớp 100%.

---

### 🛡️ PHASE 3: AUDIT & REPORT LAYER

#### Task 55.15: Chuẩn Hóa `compute_8_financial_metrics()` & Delta Metrics
- **File:** [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)
- **Nội dung:** Xây dựng hàm tính toán 8 chỉ số tài chính duy nhất trong toàn dự án và hàm `compute_delta_metrics()` so sánh giữa Lab OOS và Sandbox 90d.
- **DoD:** Toàn bộ hệ thống dùng chung 1 công thức tính toán.

#### Task 55.16: Chế Độ Kiểm Toán Danh Mục Portfolio (`--portfolio`)
- **File:** [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)
- **Nội dung:** Kiểm toán toàn diện dòng tiền thực tế của `A_Allocator.allocate()` trên 90 ngày Sandbox.
- **DoD:** Tự động phát hiện các dị tật `ROE_CAPITAL_DISTORTION`, `MAX_DD_UNDERESTIMATION`, `EXCESSIVE_BREADTH_DRAG`.

#### Task 55.17: Quality Gate Đọc File Audit Thật
- **File:** [`src/quality_gate.py`](file:///e:/GrowMindset/Dinh%20so/src/quality_gate.py)
- **Nội dung:** Kiểm tra trực tiếp file `*_audit.json` (`production_safe == True`), xóa bỏ logic đọc PnL từ tên file `win_*.json`.
- **DoD:** Chặn đứng các model có PnL ảo hoặc audit FAIL.

#### Task 55.18: Cập Nhật Báo Cáo `/ml-analyze` Warning Flags
- **File:** [`src/scripts/report_ml_analyze.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_ml_analyze.py)
- **Nội dung:** Hiển thị cảnh báo `⚠️ ACTION_REGIME_DECAY` và `⚠️ ACTION_EXCESSIVE_BREADTH` trực tiếp trên Leaderboard Module 3.
- **DoD:** Leaderboard cảnh báo tức thì khi mô hình có dấu hiệu suy thoái.

---

### ⚡ PHASE 4: API SAFETY GATES & SCHEDULERS

#### Task 55.19: Safety Gate Tại Endpoint `POST /api/pipeline/promote-candidate`
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Kiểm tra file audit của candidate. Nếu thiếu audit hoặc `status == "FAIL"` $\to$ Trả về `HTTP 400`.
- **DoD:** Không thể thăng hạng candidate bị lỗi qua API.

#### Task 55.20: Dynamic Time Budgeting & Chống Deadlock Cloud Scheduler
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Cấp budget linh hoạt (45 phút cho `a_allocator` và `m3_center_*`). Tự động dọn dẹp job Cloud kẹt > 12h (`STALE_TIMEOUT`) để giải phóng lịch train.
- **DoD:** Loại bỏ hoàn toàn nguy cơ nghẽn lịch huấn luyện.

#### Task 55.21: Fallback Trực Tiếp DB Cho API Cloud Shards
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Nếu `cloud_job_state.json` cũ hơn 1 giờ $\to$ Tự động truy vấn trực tiếp bảng `hub_jobs` trong `Cloud GPU Hub/hub_state.db`.
- **DoD:** Dashboard luôn phản ánh trạng thái Cloud thời gian thực.

---

### 💻 PHASE 5: FRONTEND DASHBOARD POLISH

#### Task 55.22: Sửa Lỗi Crash Runtime & Tích Hợp Bảng Đối Soát Diff Table
- **File:** [`src/frontend_app/src/components/MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx)
- **Nội dung:**
  - Sửa lỗi runtime `setStagingCandidates` $\to$ `setCandidates`.
  - Bổ sung 2 cột `Audit Status` (Badge màu) và `Sandbox 90d PnL`.
  - Tự động Disable nút "Duyệt" nếu candidate chưa audit hoặc audit FAIL.
  - Hiển thị bảng đối soát 8 chỉ số Diff Table (Lab vs Sandbox 90d).
- **DoD:** `npm run build` thành công, giao diện hoạt động trơn tru 100%.

---

### 🧪 PHASE 6: VERIFICATION & TEST SUITE

#### Task 55.23: Xây Dựng Bộ Test Tích Hợp 10/10 Test Cases
- **File mới:** [`tests/test_ml_audit_hub_integration.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_ml_audit_hub_integration.py)
- **Danh mục Test Cases:**
  1. `test_reality_gap_evaluator_deterministic`: 100% không dùng random mock.
  2. `test_candidate_harvester_from_optuna_db`: Trích xuất Top-3 trials chính xác.
  3. `test_a_allocator_portfolio_audit`: Kiểm toán danh mục phát hiện đúng số lệnh và trần 15%.
  4. `test_top3_center_digit_cap`: Khóa cứng tối đa 2 tâm/đuôi.
  5. `test_dispatcher_script_map_complete`: Đủ script cho toàn bộ model.
  6. `test_promote_safety_gate_blocks_fail_candidate`: Chặn thăng hạng candidate FAIL.
  7. `test_combo2_payout_combinatorial_correctness`: Xác minh toán học $C(n, 2)$.
  8. `test_pca_refit_per_fold_not_global`: Xác minh PCA độc lập giữa các fold.
  9. `test_train_serve_encoding_consistency`: Khớp 100% schema cột feature.
  10. `test_no_hardcoded_payout_outside_config`: Không còn payout hardcode rải rác.
- **DoD:** `pytest tests/test_ml_audit_hub_integration.py -v` đạt **10/10 PASSED**.

---

## ✅ IV. DEFINITION OF DONE (TIÊU CHÍ HOÀN THÀNH SPRINT 55)

- [ ] `RealityGapEvaluator` chạy 100% trên dữ liệu `dinhso.db` thật, không còn `np.random`.
- [ ] Payout tập trung tại `payout_config.json`, không còn hardcode số tiền trong code.
- [ ] Toán học Combo 2/3 tính theo tổ hợp $C(n, k)$ chuẩn xác.
- [ ] PCA fit độc lập theo từng Fold WFO, DB Fallback bảo vệ tuyệt đối The Vault 120d.
- [ ] `CandidateHarvester` tự động bóc tách Top trials từ SQLite DBs sang `models_staging/`.
- [ ] Autonomous Pipeline audit từng candidate và auto-promote nghiêm ngặt theo allowlist.
- [ ] API `promote-candidate` chặn đứng các candidate audit FAIL (trả về `HTTP 400`).
- [ ] `MlAuditHub.jsx` hiển thị cột Audit Status, Diff Table và không còn crash runtime.
- [ ] Bộ test suite `tests/test_ml_audit_hub_integration.py` đạt **10/10 PASSED**.
- [ ] Toàn bộ hệ thống vượt qua 100% Taxonomy Guard (`python tools/taxonomy_guard.py`).

---

*Sprint 55 Master Plan — ABI Council Approved — 2026-08-27*
