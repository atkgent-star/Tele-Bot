---
title: Sprint 20 End-to-End Workflow & Module Architecture
description: Tài liệu chi tiết mô tả luồng vận hành, kiến trúc 7 Module (M1-M4 Cốt lõi, M5-M7 Cân bằng), cơ chế tiến hóa, chấm điểm và cách thức đầu tư thực tế.
tags: [workflow, architecture, sprint-20, multi-agent]
---

# Sprint 20: Hệ Sinh Thái AI - Workflow Vận Hành & Kiến Trúc Đấu Trường

Tài liệu này chuẩn hóa toàn bộ vòng đời của một luồng dự báo từ khi nạp dữ liệu đến khi xuống tiền (đầu tư thật) và cách hệ thống tự động tiến hóa.

---

## 1. Tổng Quan Dòng Chảy Dữ Liệu (End-to-End Workflow)

Hệ thống hoạt động như một "Quỹ Đầu Tư Thuật Toán" (Quant Hedge Fund) thu nhỏ, vận hành tự động hàng ngày theo lịch trình:

1. **Input (Thu thập Dữ liệu):** 
   - 16:30 (MN xổ xong) & 17:30 (MT xổ xong): Cào toàn bộ 18 giải của MN/MT.
   - Các API Huyền học (Can Chi ngày, Bát Tự, Quẻ Kinh Dịch) được load sẵn.
2. **Feature Engineering & Safety Check:**
   - M7 (Anomaly Detector) quét cấu trúc dữ liệu để xem có sự kiện "Thiên Nga Đen" nào không.
   - Đẩy qua các bộ lọc M1 (Thống kê), M2 (Huyền học), M3 (Trending). Đảm bảo Zero-Leakage bằng `shift(1)`.
3. **Agent Inference (Các chuyên gia dự đoán):**
   - Hàng ngàn "Người chơi" (Agents) thuộc M1, M2, M3 đồng loạt đưa ra dự đoán. M5 (Regime Detector) sẽ cấp hệ số khuếch đại (Multiplier) cho từng Module dựa trên thời tiết thị trường.
4. **M4 - The Allocator (Hội đồng chốt số):**
   - M4 dùng kỹ thuật Out-of-Fold (OOF) Stacking để tránh rò rỉ. Nhận các phiếu bầu từ M1, M2, M3. Dùng điểm tín nhiệm (Elo) của từng người chơi để nhân trọng số. Quyết định chốt bộ số.
5. **Real-world Execution (Đầu tư thật):**
   - Đưa ra lệnh với Fractional Kelly.
6. **Nightly Evolution (Tiến hóa ban đêm):**
   - 18:35: MB có kết quả. Hệ thống chấm điểm lại bằng PRUDEX-Compass.
   - M6 (Feedback Calibrator) tự học lại độ chính xác của các quẻ Huyền học.
   - Kẻ hết vốn bị lai ghép gen (Crossover) để tìm đường sống, thất bại sẽ tống vào Nghĩa trang (Graveyard) với Fuzzy Hash.

---

## 2. Kiến Trúc Cốt Lõi (M1, M2, M3, M4)

### M1: Trường Phái Thuần Thống Kê (Data Scientist Approach)
- **Bản chất:** Tìm ra các quy luật lặp lại trong lịch sử (Toán học, Xác suất). 
- **Người chơi:** Optuna sinh ra hàng ngàn Agent đại diện cho các luật (Gan, Nhịp rơi, Chu kỳ) cho 6 Luồng (Top 2, Match 2...).

### M2: Trường Phái Vạn Lý & Huyền Học (KBs + ML)
- **Bản chất:** Dùng Knowledge Base (KBs) tĩnh của 64 Quẻ Kinh Dịch/Kỳ Môn.
- **Người chơi:** Có 6 nhóm người chơi (1 Nhóm Vạn Lý chung, 5 Nhóm Ngũ Hành Tướng: Kim, Mộc, Thủy, Hỏa, Thổ). Hệ thống xem năng lượng ngày hôm đó thuộc hành nào để ưu tiên kích hoạt nhóm tương ứng.

### M3: Trường Phái Top Trending (Momentum & Bleed-over)
- **Bản chất:** Theo dõi Quán tính vật lý ngay trong ngày.
- **Dữ liệu:** Tách nhỏ toàn bộ **27 giải (MB) và 18 giải (MN/MT)**. Nếu MN/MT nổ Đầu 8 liên tục -> Truyền thẳng tín hiệu "nóng" này cho MB (Bleed-over).

### M4: Kẻ Cầm Trịch & Phân Bổ (The Allocator)
- **Bản chất:** Meta-Learner. Dùng `TimeSeriesSplit` OOF Stacking để train, tuyệt đối không dùng In-Sample predictions để tránh Level-1 Leakage. 
- **Chức năng:** Tổng hợp phiếu bầu từ M1, M2, M3 và phân bổ tiền.

---

## 3. Hệ Thống Cân Bằng & Kiểm Soát (M5, M6, M7)

Ba Module này không sinh ra dự đoán, mà đóng vai trò "Cảnh sát" và "Hoa tiêu" để bảo vệ an toàn cho M4.

### M5: Regime Detector (Máy dò Chế độ Thị trường)
- **Cách thức:** Đo độ nhiễu loạn bằng Shannon Entropy (KL Divergence).
- **Tính năng:** Xác định thị trường đang là *Trending*, *Ranging*, hay *Chaos* (Hỗn loạn). 
- **Tác động:** Nếu thị trường Chaos -> M5 lập tức tắt module M3 (Trending) vì Allocate trend lúc này là tự sát, đồng thời bóp 60% tổng lượng vốn để phòng thủ.

### M6: Huyền Học Feedback Calibrator (Bộ tự học KBs)
- **Cách thức:** KBs của M2 là dạng tĩnh (Cố định 64 Quẻ). Nhưng quy luật Vũ trụ có thể lệch pha.
- **Tính năng:** Mỗi ngày, M6 đo lường xem "Hôm nay dự báo Thủy vượng, thực tế có ra số Thủy không?". Nó sẽ cấp trọng số (Weight) động cho từng KBs dựa trên rolling-window 90 ngày. Tránh việc AI tin tưởng mù quáng vào sách vở cổ đại.

### M7: Structural Anomaly Detector (Cầu Dao Tổng - Circuit Breaker)
- **Tính năng:** Phát hiện sự thay đổi cấu trúc của cơ quan lottery draw (Thay đổi lồng cầu, lỗi vật lý). So sánh phân phối 14 ngày với 365 ngày.
- **Tác động:** Nếu chỉ số KL Divergence vọt lên trên Threshold -> M7 đóng cầu dao (Circuit Breaker), đóng băng toàn bộ hoạt động cấp vốn cho đến khi tìm ra nguyên nhân. Tránh tình trạng hệ thống thua thông 10 ngày mà không biết tại sao.

---

## 4. Cơ Chế Kiểm Thử Người Chơi & Hội Đồng Chốt Số (ML => Team Chốt Số)

1. **Kiểm thử Tải trọng Khối (Block Bootstrapping & Regime Stress-Test):**
   - Thay vì backtest Agent liền mạch từ năm 2020-2024 (dễ bị Agent "học vẹt" mốc thời gian - Time-Series Memorization), dữ liệu lịch sử được băm thành các **Block 30 ngày ngẫu nhiên**.
   - Các Người chơi (Agents) bị quăng vào các Block này để sinh tồn. Quá trình này ép chúng phải đối mặt với đủ mọi "thời tiết thị trường" (Concept Drift, shadow ảo, lồng cầu mới) được nén lại trong thời gian ngắn. Kẻ nào sống sót mới được phép ra đời thực.
2. **Hệ số Tín nhiệm (PRUDEX-Compass):**
   - Điểm Hạng của Agent được chấm trên 5 trục Normalized [0, 1]: Tổng PnL (0.3), Risk-Control Drawdown (0.25), Consistency Win-Rate (0.20), Recovery (0.15), và Diversity (0.10).
3. **Lộ Trình Vòng Đời 4 Tầng (Lifespan Tiers):**
   - **Tầng 1 - Lò luyện ảo (Block Bootstrapping):** Optuna sinh Agent và ép thi đấu trong các đoạn thời gian 30 ngày ngẫu nhiên lấy từ 2020-2024. Thua bị hủy ngay lập tức, thắng mới được xuất xưởng ra đời thực.
   - **Tầng 2 - Thử việc (Probation - 14 ngày):** Bắt đầu giao dịch với dữ liệu thực (`status = "probation"`). Tiếng nói bị bóp nghẹt (Vote Weight 0.1 -> 0.3). Mục tiêu: Lọc những kẻ "học vẹt" bị ngợp khi gặp Concept Drift thực tế. Thất bại -> Cháy túi -> Vào Nghĩa trang.
   - **Tầng 3 - Chính thức (Active - 15 ngày đến 6 tháng):** Được hệ thống tin tưởng. M4 lấy toàn bộ dự báo để tính toán. Vốn được cấp theo chuẩn Fractional Kelly (1/4 Kelly).
   - **Tầng 4 - Huyền thoại (Legendary - Sau 6 tháng):** Đã chứng minh bộ gen "bất tử" qua nhiều đợt đổi Trend (Regime Shifts). M4 ưu tiên trọng số cao nhất (x1.2) và hệ thống mở khóa **Full Kelly** (Cho phép Allocate lớn tối đa) để tối ưu lợi nhuận.
4. **Machine Learning => Team Chốt Số (Meta-Learner M4):**
   - Quá trình "Chốt số" không bị chi phối bởi tâm lý con người. M4 (Hội đồng Chốt Số) đóng vai trò Nhạc trưởng. M4 thu thập tín hiệu mù (OOF Predictions) của các Agent `active` và `legendary`, kết hợp với hệ số Elo của chúng để ra quyết định "Xuống tiền" cuối cùng một cách máu lạnh, kỷ luật và chính xác nhất.

---

## 5. Đầu Tư Thật & Tiến Hóa Gen (Evolutionary Graveyard)

1. **Thuật Toán Kelly (Fractional Kelly):**
   - Không All-in. Allocate 1/4 Kelly. M7 kết hợp với thuật toán Drawdown Protection sẽ bóp vốn cực gắt nếu rơi vào chuỗi thua.
2. **Genetic Crossover (Lai ghép Gen):**
   - Khi một Agent thua lỗ đến mức Bankroll < 20% (Sắp chết), nó được trao cơ hội cuối: **Lai ghép (50/50 + 10% đột biến)** với vị vua đang đứng đầu Leaderboard để đẻ ra F1.
3. **Nghĩa trang (Graveyard Registry) & Fuzzy Hashing:**
   - Nếu F1 thất bại hoặc Agent cháy túi hoàn toàn (Bankroll = 0) -> Đẩy vào Nghĩa trang.
   - **Anti-Zombie:** Hệ thống không dùng Hash MD5 tĩnh. Nó dùng `Fuzzy Similarity (Threshold = 0.85)`. Đêm hôm sau, nếu Optuna đẻ ra một Agent có bộ Gen (Hyperparams) giống 85% với một Kẻ thất bại trong Nghĩa trang -> Hủy diệt ngay lập tức. Đảm bảo bầy đàn liên tục tiến hóa sang các nhánh tư duy mới mẻ hơn.

---

## 6. Frontend Dashboard & Visualization (Trung Tâm Chỉ Huy)

Để con người có thể giám sát toàn bộ hệ sinh thái phức tạp này, Frontend (React) sẽ được nâng cấp với 3 màn hình chiến lược:

1. **Monitor Vĩ Mô (M5 & M7):**
   - **Widget Thời Tiết:** Báo động trạng thái thị trường hiện tại bằng màu sắc (Trending: Xanh lá, Ranging: Vàng, Chaos: Đỏ).
   - **Circuit Breaker Status:** Hiển thị chỉ số KL Divergence theo thời gian thực. Báo động nháy đỏ nếu Cầu Dao Tổng bị ngắt (Hệ thống ngừng vào lệnh do phát hiện Thiên Nga Đen).
2. **Leaderboard Đa Chiều (PRUDEX-Compass):**
   - Không dùng bảng xếp hạng AUC nhàm chán. Mỗi Agent sẽ có một **Radar Chart (Biểu đồ mạng nhện)** hiển thị sức mạnh 5 trục (PnL, Risk, Consistency, Recovery, Diversity).
   - Có các Badge trạng thái phân cấp bậc rõ ràng: `Probation` (Thử việc - Xám), `Active` (Chính thức - Xanh), `Legend` (Huyền thoại - Tím).
3. **Evolution & Graveyard Metrics (Chỉ số Sinh tử):**
   - Biểu đồ line chart thống kê số Agent bị đào thải hàng ngày.
   - Thống kê tỷ lệ chặn Zombie (Bao nhiêu Agent lỗi bị Optuna từ chối sinh ra).
   - Biểu đồ cây (Tree chart) theo dõi Lineage (Phả hệ) lai ghép Gen của các Agent xuất sắc.
