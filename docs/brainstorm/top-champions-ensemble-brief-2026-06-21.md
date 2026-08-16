# Brief: Top Champions Consensus (Ensemble) Module

## Executive Summary
Khai thác "Trí tuệ đám đông" (Wisdom of the Crowd) từ các mô hình xuất sắc nhất. Thay vì Allocate dựa trên 1 mô hình đơn lẻ, hệ thống sẽ tự động trích xuất các dự đoán từ **Top 10-20 Champions** (từ Leaderboard), tìm ra các điểm giao thoa (Overlap) và Re-train một mô hình Meta để Allocate các luồng mang tính sát thương cao như: M2 nhồi Volume, T2 (Top 2), Combo 2 (Combo 2), Combo 3 (Combo 3).

**Người dùng:** Hệ thống Auto Trading (Sniper Mode).
**Nền tảng:** Tích hợp vào kiến trúc MLOps V2 (đóng vai trò là Module M4/M5).

## Problem Statement
- Các model đơn lẻ tuy có PnL dương nhưng vẫn có độ nhiễu và đôi khi Allocate dàn trải (nhiều lệnh).
- Backtest trước đó chứng minh việc "Nhồi Volume" (Allocate gấp thếp) khi có sự Đồng thuận (Consensus) đem lại PnL +3000 đến +4000 Units.
- **Vấn Top:** Cần một quy trình tự động hóa (ML Pipeline) để liên tục chọn ra Top K chuyên gia, gom số trùng của họ lại và quyết định có nên Allocate hay không (và Allocate bao nhiêu tiền).

## Core Features (Prioritized)

### MVP (Must-Have)
1. **Dynamic Top-K Selection by ML:** Danh sách số lượng K chuyên gia (Top 10-20 Champions) sẽ do Machine Learning tự động xác định và tối ưu (không hardcode).
2. **Cross-Stream Meta Learner (Học bọc lót M2 & T2):** 
   - Chuyên gia M2 chuyên dự báo M2, chuyên gia T2 chuyên dự báo T2.
   - Nếu cả 2 chuyên gia đều báo cùng một số (Sự tự tin cao ở cả 2 mặt trận), hệ thống sẽ vào lệnh cả M2 lẫn T2.
   - Sử dụng thuật toán ML (Meta-Model) để tự động học và quyết định xem: *Liệu có nên lấy con số tự tin cao của chuyên gia T2 để mang sang Allocate M2 hay không?* (Cross-betting logic).
3. **Combo Generator (Trình ghép Combo từ nền tảng M2):** Luồng Allocate Combo (Combo 2, Combo 3, Combo 4, ...) sẽ được xây dựng và ghép hoàn toàn từ các con số đạt chuẩn của luồng M2.

### Out of Scope (v1)
- ❌ Train lại các mô hình gốc (Base Models). Luồng này chỉ lấy File `.pkl` đã có sẵn của các Champions để chạy Inference & Ensemble.
- ❌ Dùng Neural Networks phức tạp cho Meta-Model (vì dữ liệu Overlap khá đơn giản, dùng Linear/XGBoost để tránh Overfitting).

## Success Metrics
- **PnL Outperformance:** PnL của Luồng Combo/M2 (sau Ensemble) phải vượt ít nhất 20% so với PnL của Champion Top 1 hiện tại.
- **Drawdown Reduction:** Chuỗi thua (Max Drawdown) giảm mạnh nhờ việc lọc nhiễu qua nhiều lớp chuyên gia.
- **Hit Rate:** Tỷ lệ Hit của Combo 2 (Combo 2) đạt mức có lãi (>= 4-5% win rate cho payout 1:17).

## Technical Constraints & Considerations
- **Tốc độ Inference:** Phải Load cùng lúc 10-20 models lên RAM để predict. Cần tối ưu Memory (có thể chỉ Load Booster).
- **Data Leakage:** Khi train mô hình Meta, phải dùng kỹ thuật K-Fold Cross-Validation (Stacking) để tránh việc mô hình Meta "học vẹt" (Overfit) kết quả của mô hình con.

## Next Steps
- Đã chốt xong định hướng `/brainstorm`. 
- Sẵn sàng chuyển sang giai đoạn `/plan` hoặc `/analyze` để bắt đầu phân tích dữ liệu và thiết kế kiến trúc Pipeline cho luồng Meta-Model (Ensemble) mới này.
