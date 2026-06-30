# Kế Hoạch Triển Khai Phân Đoạn (Phased Deployment) - Sprint 20

**Mục tiêu cốt lõi:** Kích hoạt hệ thống Multi-Agent Swarm (M1-M7) một cách khoa học, tránh hiện tượng *Garbage In, Garbage Out* cho Meta-Learner (M4) khi các Agent cơ sở (M1-M3) chưa đạt độ ổn định.

---

## Phase A: Swarm Foundation (M1, M2, M3)
*Tập trung xây dựng quần thể Base Models và thiết lập Lịch sử Giao dịch (OOF - Out-Of-Fold).*

### 1. Khởi tạo Dữ liệu (Zero-Leakage)
- [x] Xóa bỏ toàn bộ Cache cũ.
- [x] Thiết lập **PartitionGuardedLoader** làm rào chắn cứng, đảm bảo ML không thể đọc dữ liệu tập Live/Holdout.
- [x] Dùng `FeatureEngineer` sinh lại Ma trận Đặc trưng (Feature Matrix) có áp dụng `shift(1)` và lưu vào Parquet Cache.

### 2. Auto-Trainer (M1, M2, M3)
- [x] Chạy `src/strategy/auto_trainer.py`.
- [x] Dùng Optuna sinh ra 50 - 100 Agents cho mỗi luồng.
- [x] Áp dụng **Dynamic Agent Lifecycle** thay vì fix cứng thử việc 14 ngày. *(Bắt buộc copy chính xác Python code từ **Mục 3.1, 3.2, 3.3** của `sprint-20-master-deploy plan-review.md`)*:
  - Cho phép gia hạn Probation nếu PnL có xu hướng hồi phục (`compute_pnl_slope`).
  - Bật **Hibernation Mode** (Ngủ đông) cho các Agent sai Regime (VD: M3 Trending rơi vào thị trường Ranging) thay vì khai tử oan (`HibernationManager`).
  - Tính toán **Opportunity Cost Score** trước khi quyết định Kill hay Crossover (`compute_opportunity_cost`).

### 3. Đấu trường Sinh tồn (Swarm Tournament) & Tiến Hóa
- Cho phép quần thể M1, M2, M3 chạy độc lập và "thi đấu" trên tập Validation (Holdout).
- Cập nhật Elo, Bankroll, và tính toán **PRUDEX-Compass** mỗi ngày. *(Xem công thức PRUDEX 5 trục tại **Mục 3.⑤** Master Plan)*.
- **Genetic Crossover**: Trước khi một Agent bị đào thải (Bankroll < 20%), hệ thống sẽ cho phép nó lai ghép (Crossover) với Agent Vô địch để sinh ra thế hệ con. *(Xem thuật toán lai ghép tại **Mục 12** Master Plan)*.
- Đào thải Agent phá sản vào `graveyard.json` (kiểm tra Zombie bằng Fuzzy Matching). *(Xem ngưỡng Fuzzy Match = 0.85 tại **Mục 3.③** Master Plan)*.
- [x] **Tiêu chuẩn Kích hoạt Phase B (Readiness Criteria)**: Quá trình chuyển giao sẽ KHÔNG dựa trên cảm tính. Hệ thống chỉ tự động kích hoạt Phase B khi đạt đủ bộ `PHASE_B_READINESS_CRITERIA` (VD: Tối thiểu 60 ngày OOF, mỗi stream >= 10 agents, vv). *(Bắt buộc copy code từ **Mục 7** của `sprint-20-master-deploy plan-review.md`)*.
- **Lưu ý:** Trong Phase A, hệ thống sẽ chốt số bằng cơ chế *Top Elo Vote* hoặc *Majority Vote*.

---

## Phase B: Meta-Learning & Defensive Guards (M4, M5, M6, M7)
*Sau khi Phase A chạy đủ lâu (VD: 30-90 ngày dữ liệu OOF) và tạo ra một quần thể Agent ổn định (Elo phân hóa rõ rệt), kích hoạt Phase B.*

### 1. Kích hoạt M4 (Meta-Learner)
- Thu thập tín hiệu dự báo OOF (Out-Of-Fold) từ các Agent sống sót ở Phase A.
- Dùng tập dữ liệu này để huấn luyện `vltk_meta_learner.xgb`. 
- Kích hoạt **Drawdown Protector**: Nếu thua 4 ngày liên tiếp, Volume tự động cắt giảm xuống 30% để bảo vệ vốn.

### 2. Tiến hóa M6 (Feedback Calibrator bằng Walk-Forward Optuna)
- [x] **Cơ chế ML**: M6 không dùng thông số cố định. Chúng ta sẽ nhúng Optuna vào `prewarm_m6_calibrator.py` với **Multi-objective** (Tối ưu đồng thời Win Rate và Sharpe Ratio bằng NSGA-II).
- [x] **Zero-Leakage (Bắt buộc)**: Tuyệt đối không chạy Optuna 1 lần trên toàn bộ dữ liệu. Phải áp dụng cơ chế **Walk-Forward Hyperparameter Optimization**. Trước khi live (Cold Start), hệ thống sẽ chạy 1 lần hàm `build_historical_window_matrix()` trên tập Train để mồi dữ liệu (Warm-up). Sau đó, khi đánh giá Agent của tháng T, M6 chỉ được phép chạy Optuna trên dữ liệu từ tháng T-1 đổ về trước. *(Xem code mẫu tại **Mục 4** của `sprint-20-master-deploy plan-review.md`)*.
- [x] **Học & Tối ưu**: Thay vì lưu 1 biến `days=365`, M6 sẽ sinh ra và lưu trữ một **Ma trận Window Size theo thời gian (Historical Window Matrix)** vào `m6_prewarm_state.pkl`. Ma trận này sẽ map trực tiếp: `[Tháng/Năm] -> [Optimal Lookback Window]`. Khi Agent chạy backtest hay inference ở bất kỳ ngày N nào, nó bắt buộc phải tra cứu Ma trận này (`get_current_optimal_window`) để lấy ra đúng Window Size của thời điểm đó.

### 3. Tiến hóa M5 (Regime Detector bằng HMM/GMM)
- **Hiện tại**: Đang dùng Entropy tĩnh để đo biến động.
- **Cơ chế ML**: Nâng cấp M5 thành mô hình học không giám sát (Unsupervised Learning) sử dụng **Hidden Markov Model (HMM)** hoặc **Gaussian Mixture Model (GMM)**.
- **Học & Tối ưu**: HMM sẽ được train trên dữ liệu vĩ mô (Tần suất nổ, Khoảng cách Gan) để tự động cụm (Cluster) thị trường thành 3 trạng thái ẩn (Hidden States): *Trending*, *Ranging*, *Chaos*. Mô hình tự học lại (Retrain) mỗi tuần để định nghĩa lại thế nào là Chaos ở thời điểm hiện tại.

### 4. Tiến hóa M7 (Circuit Breaker bằng Isolation Forest)
- **Hiện tại**: Đang dùng KL Divergence với threshold cứng = 0.15.
- **Cơ chế ML**: Nâng cấp M7 sử dụng mô hình phát hiện điểm bất thường **Isolation Forest** hoặc **One-Class SVM**.
- **Học & Tối ưu**: M7 sẽ học phân phối bình thường của kết quả lottery draw trong 1 năm qua. Nếu hôm nay nhà đài đổi lồng cầu hoặc có gian lận, kết quả sinh ra sẽ nằm ở vùng "Outlier" (Điểm dị biệt). Nếu Anomaly Score > 99th percentile, Cầu dao tự ngắt. M7 tiến hóa bằng cách liên tục cập nhật tập dữ liệu bình thường (Normal Data) hàng ngày.

### 5. Tích hợp Nightly Maintenance (Quy trình 11 Bước Bắt Buộc)
- [x] Đấu nối toàn bộ logic vào `nightly_maintenance.py`.
- [x] Đây là trái tim của hệ thống, tự tự chạy lúc 18:35 mỗi ngày với **thứ tự 11 bước nghiêm ngặt không được đảo lộn** *(Bắt buộc copy khung hàm `run_nightly_maintenance` từ **Mục 8** của `sprint-20-master-deploy plan-review.md`)*: 
  1) Load draw_result → 2) M7 Check (Ngắt nếu Anomaly) → 3) Grade Agents → 4) Cập nhật Elo/PRUDEX → 5) M6 Feedback Update → 6) Agent Lifecycle Decision (Kill/Hibernate/Extend) → 7) Sinh Agent bù quân số → 8) Incremental Retrain Models → 9) M5 Regime Retrain (Weekly) → 10) Phase B Readiness Check → 11) Báo cáo Telegram.

---

## Tài Liệu Liên Kết
- [Sprint 20 Frontend Dashboard Plan (M1-M7 Monitor)](docs/stories/sprint-20-frontend-dashboard-plan.md)
