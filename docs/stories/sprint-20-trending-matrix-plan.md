# Master Plan: Sprint 20 - VLTK Meta-Evolution & Multi-Agent Swarm

## 1. Problem Statement (Vấn Top Lõi)
Sprint 19 đã để lại những lỗ hổng chí mạng về MLOps và Data Science. Dựa trên phân tích 3 repo hàng đầu (MiroFish, AI Hedge Fund, TradeMaster), hệ thống Dinh So hiện tại cần giải quyết:
1. **Temporal Leakage (Rò rỉ tương lai):** Các hàm `rolling()` thiếu `shift(1)` khiến mô hình học trộm dữ liệu tương lai.
2. **Hard-Block Partition (Phân tách dữ liệu lỏng lẻo):** Chưa có cơ chế khóa cứng (Guard) tập dữ liệu mù (Holdout), dễ dẫn đến Data Leakage và tốn thời gian train lại liên tục (thiếu Caching).
3. **Đánh giá Agent thiển cận:** Chỉ dùng `AUC` hoặc `PnL` để đánh giá Agent, bỏ qua rủi ro chuỗi thua (Downside Risk).
4. **Bị cô lập đài (Isolation) & Lãng phí dữ liệu:** Các đài MN, MT, MB tách biệt. Mới chỉ dùng Giải ĐB, lãng phí 26 giải còn lại.
5. **Đồng nhất tư tưởng:** Các mô hình đang học giống nhau, thiếu sự đa dạng tư duy (Diversity).

## 2. Core Architecture Upgrades (Kiến trúc Cốt Lõi)

### 2.1. Zero-Leakage & Hard-Block Partition
- **PartitionGuardedLoader:** Băm 10 năm dữ liệu thành các blocks. Khóa cứng tập Holdout, AI đụng vào sẽ báo lỗi.
- **FeatureCacheManager:** Lưu cache các ma trận Feature đã trích xuất thành Parquet để tăng tốc train.
- **Anti-Leakage `shift(1)`:** Vá toàn bộ hàm tính toán Rolling Window, đảm bảo ngày D chỉ thấy data từ D-1 trở về trước.

### 2.2. Trending Matrix & Bleed-over Injection
- **All-Prizes Momentum:** Bóc tách toàn bộ 27 giải MB (và 18 giải MN, MT) thành các chuỗi số đơn. Gán nhãn `Trending Score`.
- **Cross-Platform Bleed-over:** Tự động tiêm luồng "nóng/lạnh" của MN (16h15) và MT (17h15) vào Input của MB (18h15).

### 2.3. Hệ thống Nghĩa Trang (Graveyard Registry - Anti-Zombie)
- Cắt lỗ động dựa trên tỷ lệ Kelly. Agent tiêu sạch vốn (Bankroll = 0) sẽ bị khai tử.
- Hash bộ Gen (Hyperparameters) lưu vào `graveyard.json`. Ngăn chặn Optuna sinh lại các Agent đã từng phá sản.

## 3. The Multi-Agent Council & PRUDEX-Compass

### 3.1. Phân vai Hội đồng Chuyên gia (Role-based Agents)
Áp dụng tư duy từ `ai-hedge-fund`, Optuna sẽ sinh ra các nhánh Chuyên gia chuyên biệt:
- **Macro Agent:** Chuyên Thống kê dài hạn (Dormant Match).
- **Momentum Agent:** Chuyên bắt Trend (Trending Matrix).
- **Astro Agent:** Chuyên gia Huyền học (Kỳ Môn / Bát tự).
- **Portfolio Manager (Meta-Learner):** Đóng vai trò Trọng tài, nhận dự đoán từ 3 Agent trên để chốt số và phân bổ vốn. Tích hợp `Zero-Hallucination Guardrails`.

### 3.2. PRUDEX-Compass (Pentagon Evaluation)
Áp dụng tiêu chuẩn từ `TradeMaster`. Không dùng Min AUC, các Agent muốn sống sót và thăng hạng phải qua radar 5 trục:
1. `Profitability` (Tổng PnL)
2. `Risk-Control` (Max Drawdown / Calmar Ratio)
3. `Consistency` (Win Rate)
4. `Recovery Factor` (Tốc độ vực dậy sau chuỗi thua)
5. `Diversity` (Độ phân kỳ so với đám đông)

## 4. Implementation Steps (Các Bước Thực Thi)
- **Step 1:** Data Governance (Khóa Partition, Cache) & Vá lỗi `shift(1)` Temporal Leakage.
- **Step 2:** Xây dựng hàm `build_trending_matrix()` lấy 27 giải.
- **Step 3:** Mở rộng `ml_inference_runner.py` để tiêm Cross-Platform Bleed-over.
- **Step 4:** Cập nhật hàm `objective()` của Optuna để tích hợp Graveyard Registry.
- **Step 5:** Cập nhật Leaderboard sử dụng PRUDEX-Compass Pentagon Evaluation.
