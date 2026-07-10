# Product Requirements Document: Dinh SO - Sprint 43 (Operational Harvest & UI)

## 1. Feature Overview (English - For AI Agent)
**Sprint Name**: Operational Harvest & UI Dashboard (Sprint 43)
**Goal**: Execute the WFO retraining across all tiers (M1-M3, M8, A_Allocator) using the newly implemented Sprint 42 survival rules. Validate the improvements quantitatively via Post-Fix Audits, and construct an HTML Survival Dashboard for visualizing drawdowns and streaks. Additionally, optimize the data pipeline with Apache Arrow and integrate GAN-based sample weighting.
**Target Users**: Quantitative Analysts, System Administrators, AI Models (as internal consumers).

### User Stories (English)
- As a Quant Analyst, I want the system to automatically backfill OOS audit logs for all 18 base streams, so that M8 and A_Allocator have at least 3 years of clean, survival-gated data.
- As a Quant Analyst, I want an HTML dashboard plotting drawdowns and streak heatmaps, so that I can visually monitor model health without reading JSON logs.
- As an AI System, I want to ingest data via Apache Arrow, so that feature loading time is reduced.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên Sprint**: Thu hoạch Vận Hành & Giao Diện Theo Dõi (Sprint 43)
**Mục tiêu**: Kích hoạt chạy lại toàn bộ WFO cho 18 luồng M1/M2/M3, M8 và A_Allocator để áp dụng các luật sinh tồn từ Sprint 42. Đo lường sự cải thiện bằng Post-Fix Audit. Xây dựng giao diện HTML Dashboard để theo dõi trực quan Drawdown và Chuỗi thua. Nâng cấp tốc độ Data Pipeline bằng Arrow và Allocate trọng số dữ liệu bằng GAN.
**Đối tượng sử dụng**: Chuyên gia Data, Quản trị hệ thống.

### User Stories (Vietnamese)
- Là chuyên gia dữ liệu, tôi muốn hệ thống tự động chạy WFO tạo file audit log cho 18 luồng, để có đủ >3 năm dữ liệu sạch cho tầng Meta (M8, A_Allocator).
- Là quản trị hệ thống, tôi muốn xem biểu đồ Drawdown và Heatmap chuỗi thua trên một trang HTML, để dễ dàng đánh giá sinh tử của từng chiến thuật.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL provide an orchestration script to automatically resume and retrain all 18 M1/M2/M3 streams without manual intervention.
**REQ-F-002**: System SHALL execute `post_fix_audit_sprint43.py` and output a JSON comparison report with 0% data leakage.
**REQ-F-003**: System SHALL generate a static HTML dashboard reading from `models_champion/*_oos_audit.jsonl`.
**REQ-F-004**: `base_stream_trainer.py` SHALL implement `sample_weight` in XGBoost fit using normalized `gan_score` from parquet.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Quy Tắc Tự Động Hóa (Automation Rules)
- **Retrain Orchestrator**: Script chạy phải tự động bỏ qua các stream đã có đủ log > 3 năm (có tính năng resume), tự động chạy tiếp stream còn thiếu. Không chạy lại từ đầu nếu bị ngắt quãng.
- **Tính toán GAN Weight**: `gan_score` (giả sử [0, 1]) phải được biến đổi thành trọng số hợp lệ cho XGBoost (không chứa NaN, âm, hoặc vô cực). Cần công thức cụ thể: `weight = 1.0 + (gan_score * alpha)`.

---

## 5. Goals & Success Metrics
- **Metric 1**: 18/18 streams pass script `check_audit_completeness.py` (Mỗi stream > 3 năm data).
- **Metric 2**: M8 và A_Allocator retrain thành công bằng data mới, không trigger `verify_retrain_order_sprint42.py` lỗi.
- **Metric 3**: Giảm Max Lose Streak của stream `m1_top3` xuống dưới ngưỡng 100 ngày (từ 876 ngày) hoặc Bench.
- **Metric 4**: Dashboard HTML hiển thị thành công dưới 3 giây cho toàn bộ 18 files.

---

## 6. Feature Breakdown (Epics)

### 6.1 Epic: E-01 - Operational Retrain & Backfill
**Priority**: P0 (Must-Have)
**Goal**: Sinh ra OOS data sạch cho toàn bộ kiến trúc tháp phân bổ vốn.

#### User Stories
- **US-01.1**: Tự động hóa Retrain Base Models
  - **Story**: As a Quant, I want an orchestration script, so that I don't have to manually trigger 18 commands.
  - **Acceptance Criteria**:
    - [ ] Cập nhật file `train_all_streams.py` hoặc tạo script mới.
    - [ ] Script tự động check những stream thiếu log theo logic của `check_audit_completeness.py` và chỉ chạy WFO cho những stream thiếu.
  - **Estimation**: S (1 day)

- **US-01.2**: Tiến hóa tầng Meta (M8 & A_Allocator)
  - **Story**: As a Quant, I want to retrain M8 and Allocator using the new clean data, so that capital allocation is realistic.
  - **Acceptance Criteria**:
    - [ ] Script `verify_retrain_order_sprint42.py` PHẢI trả về PASS trước khi M8 chạy.
    - [ ] M8 và A_Allocator sinh ra model file mới với Timestamp mới.
  - **Estimation**: M (2-3 days of compute time)

### 6.2 Epic: E-02 - Post-Fix Audit & Verification
**Priority**: P0 (Must-Have)

#### User Stories
- **US-02.1**: Đo lường sự chữa lành (Self-Healing Check)
  - **Story**: As a System Admin, I want to generate a comparison report, so that I can prove the Sprint 42 constraints worked.
  - **Acceptance Criteria**:
    - [ ] Chạy `post_fix_audit_sprint43.py`.
    - [ ] Xuất ra file `reports/sprint42_before_after_comparison.json`.
  - **Estimation**: S (0.5 day)

### 6.3 Epic: E-03 - HTML Survival Dashboard
**Priority**: P1 (Should-Have)

#### User Stories
- **US-03.1**: Visualizing Model Health
  - **Story**: As a Quant, I want a static HTML page with charts, so that I can visualize Equity Curves and Drawdowns.
  - **Acceptance Criteria**:
    - [ ] Script `generate_survival_dashboard.py` sinh ra file `reports/survival_dashboard.html`.
    - [ ] Sử dụng Plotly CDN (không cần cài server backend).
    - [ ] Render 1 biểu đồ Equity Curve (Bankroll) và 1 thẻ hiển thị Max Lose Streak cho từng stream.
  - **Estimation**: M (2 days)

### 6.4 Epic: E-04 - Pipeline Upgrades (Arrow & GAN Weights)
**Priority**: P2 (Nice-to-Have)

#### User Stories
- **US-04.1**: Arrow-based Data Feeder
  - **Acceptance Criteria**:
    - [ ] Viết `src/data/arrow_feeder.py` wrapper đọc Parquet engine='pyarrow'.
- **US-04.2**: GAN Sample Weighting
  - **Acceptance Criteria**:
    - [ ] Cập nhật `base_stream_trainer.py`, nếu df có cột `gan_score`, truyền nó vào tham số `sample_weight` của hàm `fit`.
  - **Estimation**: M (2 days)

---

## 7. Use Cases

### Use Case: UC-001 - Tự động hóa Backfill
**Preconditions**: Đã có Unified Parquet chứa dữ liệu > 5 năm.
**Main Flow**:
1. User chạy lệnh `python src/scripts/orchestrate_retrain.py`
2. Hệ thống gọi `check_audit_completeness()` để tìm danh sách các stream thiếu/chưa đạt chuẩn.
3. Vòng lặp For chạy qua từng stream bị thiếu, gọi hàm `run_infinite_loop(time_budget_seconds)`.
4. Nếu bị tắt đột ngột, khi chạy lại, bước 2 sẽ tự động bỏ qua những file đã hoàn thiện.
**Postconditions**: 18 stream có đủ file JSONL audit > 3 năm.

---

## 8. Non-Functional Requirements
### Performance
- **NFR-P01**: Việc sinh HTML Dashboard phải xử lý xong 18 file jsonl (>50MB) trong dưới 10 giây bằng Pandas Chunking hoặc Polars.

## 9. Next Steps
- Kích hoạt AI Agent tiến hành code file Orchestrator.
- Rà soát task.md để tracking.
