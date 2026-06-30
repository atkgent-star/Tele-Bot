# Product Requirements Document (PRD): Sprint 5 - RL Trading Gym

## 1. Feature Overview
**Feature Name**: Reinforcement Learning (RL) Trading Gym & Association Rule Miner
**Goal**: Dịch chuyển từ mô hình "Hộp đen" (Black-box XGBoost) sang mô hình "Luật kết hợp + Học tăng cường" (White-box Rule Mining + RL). AI sẽ tự quét quá khứ, tìm ra các quy luật có lãi (Edge > 0), và mô phỏng giao dịch (Paper Trading) để tối đa hóa PnL.

## 2. Technical Requirements
- **REQ-01 (Rule Mining)**: Hệ thống phải quét ma trận 72,000 dòng để tìm ra các luật (VD: Gan > 15 & Cửa Sinh -> Target = 1).
- **REQ-02 (Anti-Cheat 1 - Min Support)**: Một luật chỉ được chấp nhận nếu nó xuất hiện tối thiểu `min_occurrences` (VD: 20 lần) trong quá khứ.
- **REQ-03 (Anti-Cheat 2 - No Martingale)**: Bot giao dịch trong Gym phải Allocate với tỷ lệ vốn cố định (Flat Betting), không được phép gấp thếp.
- **REQ-04 (Anti-Cheat 3 - PnL Focus)**: Lợi nhuận phải trừ đi fee nhà cái (Allocate 1 điểm mất 23k, Hit được 80k).
- **REQ-05 (Out-of-sample)**: Hệ thống chia dữ liệu làm 2 tập: Train (để dò luật) và Test (để Allocate thử nghiệm xác thực).

## 3. Epic Breakdown
### E-008: Lò Luyện Đan (RL Gym)
- **US-081**: Xây dựng module `rl_trading_gym.py`.
- **US-082**: Load dataset từ `FeatureEngineer`.
- **US-083**: Khai phá luật (Association Rule) trên tập Train.
- **US-084**: Chạy Backtest vòng lặp trên tập Test với số vốn ban đầu 10,000,000 VND.
