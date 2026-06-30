---
title: Sprint 28 - M3_Top ML Evolution
date: 2026-06-16
status: Planned
author: AI Council
description: Kiến trúc và triển khai hệ thống Machine Learning tự tiến hóa (Evolutionary Gym) cho phân hệ M3_Top, kết hợp Purged Time-Series Split và Parquet Caching để tối ưu tốc độ và loại bỏ triệt để Overfitting.
---

# Sprint 28: M3_Top ML & Evolutionary Architecture

## 🎯 Mục Tiêu Lõi (Sprint Goals)
1. **Từ bỏ Hardcode:** Không tự ý code tay các quy tắc "Xếp hình" hay "Ghép số" giữa M2 và Top_2. Để XGBoost tự động chốt trọng số của 5 Engines (Bát Tự, Kỳ Môn, v.v.) dựa trên xác suất chiến thắng.
2. **Tự Tiến Hóa (Self-Evolving):** Tích hợp với Optuna trong `evolutionary_gym.py` để tự tìm ra độ dài lý tưởng cho `Train Window` (30-180 ngày) và `Predict Window` (1-14 ngày).
3. **Chống Rò Rỉ Dữ Liệu (Look-ahead Bias):** Thay thế Random Split giả lập bằng **Purged Time-Series Split (Walk-Forward Block Split)** để băm nhỏ 10 năm dữ liệu. Khóa cứng 5 năm cuối làm Holdout (Allocate mù).
4. **Vệ Sĩ Bảo Vệ Vốn (Risk Guard):** Tích hợp tín hiệu của M3_Top thẳng vào `meta_optimizer.py` để hưởng sái cơ chế chống Drawdown có sẵn (Capital Preservation / Veto Mode).
5. **Tối Ưu Hiệu Năng (Parquet & Isolated Brain):** Sử dụng `Parquet` để Cache toàn bộ Feature Matrix trước khi chạy Optuna để chống bùng nổ RAM. Thay vì dùng chung `.brain` gốc (dễ gây phình to file dự án), hệ thống sẽ sử dụng một **ML Brain riêng biệt** (Ví dụ: `.abi_cache/ml_brain.json`) để ghi nhớ các tiến trình đã Train, chống tính toán trùng lặp.

---

## 📋 Hạng Mục Công Việc (Epics & Tasks)

### Epic 1: Tích Hợp XGBoost & Parquet Caching cho M3_Top
*Chuyển đổi dữ liệu thô thành Dataframe siêu tốc cho Optuna.*

- [x] **Task 1.1:** Rà soát lại Sparse Matrix của M3_Top trong `feature_engineer.py` đảm bảo đủ 5 Engines. *(Đã có sẵn qua `m3_{engine}_{variant}_lag1`)*
- [ ] **Task 1.2 (Parquet Cache):** Viết script xuất Feature Matrix của M3_Top ra file `.parquet` chuyên biệt. Việc này giúp Optuna khi chạy hàng ngàn Generation không phải load lại DB hay tính toán lại Features.
- [ ] **Task 1.3 (Isolated Brain Sync):** Tạo một ML Brain Độc Lập (`.abi_cache/ml_brain.json`) để lưu trạng thái Cache. Hệ thống tự động kiểm tra ML Brain này để quyết định có bỏ qua bước Extract Features hay không.

### Epic 2: Đấu Nối Evolutionary Gym & Purged Time-Series Split
*Đập bỏ code Fake, xây dựng hệ thống Validation thật sự.*

- [ ] **Task 2.1 (Real Splitter):** Viết lại `random_split_validator.py` thành công cụ **Purged Block Split** thực thụ. Đảm bảo Block Train luôn nằm trước Block Test về mặt thời gian để chống rò rỉ tương lai. 
- [ ] **Task 2.2 (Optuna Gym):** Nâng cấp `evolutionary_gym.py` (Hiện đang dùng DecisionTree) để tích hợp Optuna. Khai báo Search Space để tối ưu biến `train_window_size` và `predict_window_size`.
- [ ] **Task 2.3 (Dry Run):** Chạy thử 5 thế hệ (Generations) đầu tiên bằng XGBoost (`tree_method='hist'`) trên file Parquet để đảm bảo tốc độ đạt chuẩn (vài giây/vòng).

### Epic 3: Tích Hợp Market Defender (Tầng 4)
*Tiết kiệm công sức bằng cách tái sử dụng hệ thống chống Drawdown.*

- [ ] **Task 3.1 (Hủy bỏ Code thừa):** Không tạo thêm `m3_top_risk_manager.py` gây xung đột hệ thống.
- [ ] **Task 3.2 (Meta Optimizer Routing):** Map các tín hiệu sinh ra từ XGBoost của M3_Top vào hàm `allocate_portfolio` trong `meta_optimizer.py`. 
- [ ] **Task 3.3 (Cầu Dao Tự Động):** Đảm bảo `current_drawdown > 20%` thì M3_Top tự động rơi vào chế độ Half-Kelly, và `> 40%` thì rơi vào Quarter-Kelly để bảo toàn quỹ vốn trong các chu kỳ nhà cái đổi luật.

### Epic 4: 5-Year Blind Test & Khảo Nghiệm Thực Tế
*Trả kết quả PnL cuối cùng trước khi Deploy lên Production.*

- [ ] **Task 4.1:** Kích hoạt quá trình Train (Evolution) tìm bộ tham số tối ưu nhất trên 5 năm đầu (Quá khứ).
- [ ] **Task 4.2:** Cho mô hình Champion Allocate mù (Out-Of-Sample Backtest) trên 5 năm Holdout cuối.
- [ ] **Task 4.3:** Xuất Báo cáo Audit (QA Report) xác nhận Max Drawdown và Net PnL. Lưu chứng nhận Champion vào `.brain`.

---

## 🛠️ Quy Trình Triển Khai (Dành Cho AI Agent)
- Cập nhật tiến độ của Sprint này vào `task.md`.
- Mỗi khi hoàn thành một Epic, thực hiện commit bằng `git` để đánh dấu Snapshot.
- Theo dõi dung lượng RAM chặt chẽ khi chạy Optuna, nếu Spike quá 4GB, dừng ngay và check lại `Parquet` Loader.
