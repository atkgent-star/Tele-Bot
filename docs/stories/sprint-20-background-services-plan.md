# Sprint 20: Kế hoạch Vận hành Huấn luyện ML & Background Services

**Mục tiêu cốt lõi:** Lên kịch bản bơm dữ liệu, huấn luyện hệ thống Swarm AI Mới (M1 -> M7) từ con số 0 và đấu nối nó chạy ngầm song song với hệ thống cũ thông qua `dinhso_engine.py` (Không dùng PM2).

## 1. Giai đoạn 1: Chuẩn bị Dữ liệu (Cold Start)
- **Hành động:** 
  1. Chạy `prewarm_m6_calibrator.py` để trích xuất phân phối 365 ngày (Khởi tạo `m6_prewarm_state.pkl`) làm mỏ neo cho Cầu dao M7.
  2. Dùng `FeatureEngineer` sinh lại Ma trận Đặc trưng, đảm bảo tính năng `shift(1)` chống rò rỉ thời gian đã được kích hoạt.

## 2. Giai đoạn 2: Lai ghép và Tiến hóa Agents (M1, M2, M3)
- **Hành động:**
  1. Kích hoạt `src/strategy/auto_trainer.py` chạy ngầm.
  2. Sinh ra tối thiểu 50 Agents trên 5 trường phái (NUM, LS, MH, WX, IC).
  3. Lọc qua `ModelLeaderboard`: Tiêu diệt Agent có PRUDEX < 0.45 và lưu DNA vào `graveyard.json`. 
  4. Thực hiện Genetic Crossover: Lai ghép Agent sắp chết với Agent Vô địch.

## 3. Giai đoạn 3: Huấn luyện Trọng tài Meta-Learner (M4)
- **Hành động:**
  1. Tổng hợp dự báo OOF (Out-Of-Fold) từ các Agent sống sót.
  2. Retrain mô hình `vltk_meta_learner.xgb`.
  3. M4 sẽ học cách phân bổ vốn (Fractional Kelly) dựa trên Trạng thái Thị trường (Regime M5: Trending/Ranging/Chaos).

## 4. Giai đoạn 4: Đấu nối Background Services (Chạy Song Song)
- **Hành động:**
  1. **Không sử dụng PM2.** Tận dụng lại bộ não `AsyncIOScheduler` bên trong `src/dinhso_engine.py`.
  2. Cập nhật `src/orchestrator.py` (Hàm `run_full_pipeline`):
     - Bước 5 (Luồng Cũ): Chạy `ml_inference_runner.py` để giữ dữ liệu cho Dashboard cũ.
     - Bước 6 (Luồng Mới): Cắm thêm `run_live_trading.py` chạy nối tiếp để tự động chốt số v2.1.
  3. Kỹ sư chỉ cần bật `uvicorn src.dinhso_engine:app` và thu nhỏ màn hình để tập trung làm Frontend.

*(Kế hoạch này sẽ được thực thi ở cuộc hội thoại tiếp theo).*
