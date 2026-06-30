# Kế Hoạch Sprint 19 (Kiến trúc v2.0 - Expert Review)

Dựa trên bản Đánh giá chuyên sâu (Expert Review) từ Hội đồng ML Architect, Sprint 19 không chỉ đơn thuần là phân tách Module 1 và 2, mà phải nâng cấp toàn bộ nền tảng MLOps để đạt chuẩn Enterprise (Chống Data Leakage tuyệt đối, Trí nhớ Caching, và Ensemble-of-Ensembles).

Đây là lộ trình triển khai chi tiết:

## Tuần 1: Nền móng & Chống rò rỉ dữ liệu (Foundation & Anti-Leakage)
> Mục tiêu: Ngăn chặn hoàn toàn hiện tượng "Học vẹt" (Lookahead Bias).

1. **Hard-Block Partition (`src/data/partition_loader.py`)**
   - Thay vì chia cắt thời gian tuyến tính (kiểu cũ 2014-2018), sẽ thiết lập `partition_manifest.json` bằng cách: Băm toàn bộ 10 năm lịch sử thành 120 blocks (mỗi block 30 ngày). Bốc ngẫu nhiên 60 blocks rải rác khắp 10 năm vào `train_pool` (ML được quyền thấy) và 60 blocks còn lại vào `holdout_live` (Khoá cứng - ML không được đụng vào).
   - Implement `PartitionGuardedLoader` sẽ ném Exception nếu code ML vô tình gọi data từ tập holdout bị khóa.
2. **Khắc phục Temporal Leakage (`src/strategy/feature_engineer.py`)**
   - Sửa lại toàn bộ các Feature tính toán chuỗi thời gian (như `Rolling Win-Rate`, `Dormancy`). Bắt buộc áp dụng `shift(1)` trước khi `rolling()` để đảm bảo ngày $T$ chỉ lấy thông tin đến $T-1$.
   - Bổ sung `test_no_temporal_leakage()` để xác nhận data không bị ô nhiễm chéo.
3. **Mã hóa chu kỳ (Cyclical Encoding)**
   - Áp dụng `sin`/`cos` cho Feature Tiết khí thay vì dùng One-hot encoding để model học được tính chu kỳ (Đông qua Xuân tới).
4. **Model Registry (`src/mlops/model_registry.py`)**
   - Cơ chế lưu trữ model thông minh: Chỉ ghi đè model cũ nếu model mới đạt ngưỡng AUC > 0.52 trên tập Holdout.

## Tuần 2: 6 Nhánh Module 1 & Bộ phân bổ vốn (Sub-streams & Allocator)
> Mục tiêu: Hoàn thiện nhánh "Vạn Lý + Thống Kê" với bộ óc điều phối dòng tiền.

1. **Khung huấn luyện chuẩn (`src/strategy/trainers/base_stream_trainer.py`)**
   - Đóng gói logic train XGBoost chung.
2. **6 Trainers độc lập**
   - Implement `trainer_match2.py`, `trainer_match3.py`, `trainer_top2.py`, `trainer_top3.py`, `trainer_combo2.py`, `trainer_combo3.py`.
   - Áp dụng `scale_pos_weight` riêng biệt cho từng nhánh để cân bằng dữ liệu mất cân đối (Imbalanced Data).
3. **Module 1 Portfolio Allocator (`src/strategy/module1_allocator.py`)**
   - Implement Expected Value (EV) = $(Proba \times Payout) - Cost$.
   - **Fractional Kelly** (1/4 Kelly) với trần rủi ro (Hard Cap 8%).
   - **Feedback Loop**: Cập nhật trọng số theo ROI thực tế 7 ngày gần nhất.
   - **Correlation Penalty**: Phạt các nhánh có độ tương quan Hit/trật quá cao.
   - **Drawdown Protection**: Tự động giảm mức position nếu thua liên tiếp.

## Tuần 3: Trí nhớ MLOps, Backtest & Auto-Pipeline
> Mục tiêu: Giảm thiểu thời gian tính toán lặp lại và đóng gói quy trình vận hành Đêm.

1. **Trí nhớ Pipeline (`src/mlops/cache_manager.py`)**
   - Lưu Cache Feature Matrix dưới dạng `.parquet` kèm mã băm (hash). Không chạy lại quá trình trích xuất data nếu không có thay đổi config.
2. **Cơ chế Backtest Random Block Subsampling (`src/scripts/backtest_portfolio.py`)**
   - Tích hợp `random_block_split()` bốc ngẫu nhiên các khối 30 ngày trên tập Train Pool để chống Concept Drift.
   - Chạy Backtest Non-ML (Baseline) và Backtest ML-Driven, có lưu cache kết quả.
3. **Chuẩn hóa Report (`src/mlops/backtest_report.py`)**
   - Đóng gói class `BacktestReport` với cấu trúc JSON chuẩn (tổng PnL, Win-rate, Max Drawdown, ML Alpha).
4. **Quy trình Bảo trì Ban đêm (`src/scripts/nightly_maintenance.py`)**
   - **Incremental Training:** Không train lại từ đầu, chỉ nạp model cũ và train thêm 50 cây (`xgb_model`) trên data mới.
   - Validate AUC trên 30 ngày gần nhất, Promote model mới nếu thỏa mãn ngưỡng.
   - Gửi tín hiệu Hot-Reload (FastAPI nạp lại model mà không cần tắt Server).

## Tuần 4: Module 2 & Tiến hóa Tối cao (Meta-Evolution Module 4)
> Mục tiêu: Module Hồi quy (Autoregressive) và Đỉnh tháp Meta-Learner.

1. **6 Trainers Module 2**
   - Bổ sung Feature: Thuộc tính của số Top Prize ngày hôm trước (Tổng, Kép, Ngũ hành).
   - Clone 6 trainers cho Module 2.
2. **Meta-Evolution Learner (Module 4 - `src/strategy/module4_meta_evolution.py`)**
   - Thu thập 12 xác suất (6 từ Module 1 + 6 từ Module 2).
   - Áp dụng **Out-of-Fold (OOF) Stacking** (Train bằng TimeSeriesSplit) để sinh dự đoán mức Level-1 mà không bị Data Leakage.
   - Bơm thêm các Meta-Features (Win-streak của Module, Drawdown của Module).
   - Xuất tín hiệu hội tụ cuối cùng.
