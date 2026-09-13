---
title: Quant & MLOps User Personas
description: Hồ sơ chân dung người dùng và vai trò vận hành hệ sinh thái Định Số Quant ML Engine
keywords: [personas, quant-researcher, risk-manager, devops-operator, user-profile]
robots: index, follow
---

# 👤 Chân Dung Người Dùng & Vai Trò Vận Hành
### (Personas: Quant Researcher, Risk Governor & Production Operator)

> **Mục tiêu cốt lõi**: Định hình rõ ràng 3 chân dung người dùng chủ chốt tương tác với hệ thống Định Số, làm cơ sở thiết kế tính năng, giao diện Dashboard và luồng vận hành tự động.
> **Áp dụng tại**: [`src/frontend_app/`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/), [`src/mlops/`](file:///e:/GrowMindset/Dinh%20so/src/mlops/), [`src/strategy/`](file:///e:/GrowMindset/Dinh%20so/src/strategy/).

---

## 1. Persona 1: Kỹ Sư Học Máy Định Lượng (Quant ML Researcher)

| Tiêu Chí | Chi Tiết Đặc Điểm |
|:---|:---|
| **Họ và tên đại diện** | **Alex Trương** (Senior Quantitative ML Engineer) |
| **Mục tiêu cốt lõi** | Tìm kiếm Alpha bền vững, mở rộng không gian tìm kiếm siêu tham số (Hyperparameter Search Space), và triệt tiêu 100% rò rỉ dữ liệu (Zero Data Leakage). |
| **Nỗi đau (Pain Points)** | - Mô hình Overfit trên tập huấn luyện nhưng thua lỗ khi chạy Out-Of-Sample.<br>- Dữ liệu Lookahead Bias làm sai lệch PnL kiểm toán.<br>- Thời gian huấn luyện WFO kéo dài ngốn tài nguyên GPU/CPU. |
| **Công cụ tương tác** | - `BaseStreamTrainer`, `WFOSplitter`, `CPCVBlockSplitter`.<br>- Kaggle Cloud GPU Hub (5 Shards song song).<br>- Module `/ml-analyze`, `/ml-audit` và Optuna SQLite DB. |
| **Chỉ số thành công (KPIs)**| - Deflated Sharpe Ratio ($\text{DSR} \ge 0.95$).<br>- Out-of-Sample PnL 10 năm $> 0$.<br>- Tỷ lệ vượt qua Two-Tier Soft-Gate $\ge 70\%$. |

---

## 2. Persona 2: Giám Đốc Quản Trị Rủi Ro Vốn (Fund Risk Governor)

| Tiêu Chí | Chi Tiết Đặc Điểm |
|:---|:---|
| **Họ và tên đại diện** | **Hải Đặng** (Chief Risk Officer - CRO) |
| **Mục tiêu cốt lõi** | Bảo toàn vốn thực, khống chế mức sụt giảm tối đa (Max Drawdown), và ngăn chặn Allocate liều khi thị trường biến động bất lợi (Regime Drift). |
| **Nỗi đau (Pain Points)** | - Thua lỗ chuỗi dài liên tiếp do mô hình rơi vào vùng chết (decay).<br>- Vốn thực yêu cầu bị phóng đại ảo hoặc tính sai lệch so với thực tế.<br>- Thuật toán Kelly phân bổ quá tay vượt mức an toàn tài khoản. |
| **Công cụ tương tác** | - `DynamicLeveragePolicy`, `A_Allocator 2.0 Facade`.<br>- 3 tầng Circuit Breaker ($10\% \rightarrow 20\% \rightarrow 30\%$).<br>- Báo cáo PnL thực tế YTD, Vốn Thực Bỏ trên Leaderboard. |
| **Chỉ số thành công (KPIs)**| - Khống chế trần rủi ro vốn: $\text{MAX\_EFFECTIVE\_EXPOSURE} \le 0.15$ (15%).<br>- Max Drawdown toàn hệ thống $\le 20\%$.<br>- Cơ chế bảo vệ vốn tự động kích hoạt `NO_TRADE` khi độ lệch phân kỳ vượt ngưỡng. |

---

## 3. Persona 3: Quản Trị Viên Vận Hành Tự Động (Production DevOps Operator)

| Tiêu Chí | Chi Tiết Đặc Điểm |
|:---|:---|
| **Họ và tên đại diện** | **Minh Vũ** (Site Reliability Engineer - SRE / MLOps Operator) |
| **Mục tiêu cốt lõi** | Đảm bảo hệ thống vận hành 24/7 ổn định, tự động hóa đóng gói Cloud Train $< 50\text{MB}$, thông báo kịp thời qua Telegram. |
| **Nỗi đau (Pain Points)** | - Lỗi HTTP 408 khi tải payload lên Cloud do thư mục models phình to.<br>- Tiến trình zombie ngốn RAM khiến server bị treo.<br>- Giao diện Web hiển thị số cũ do cache không tự làm mới. |
| **Công cụ tương tác** | - `hub_client.py`, `dinhso_engine.py` (FastAPI), Telegram Bot Notifier.<br>- Dashboard Control Center (React/Vite).<br>- Quy trình kiểm định `/qa-pro` Institutional Quality Gate. |
| **Chỉ số thành công (KPIs)**| - Zero Downtime trong phiên dự báo thời gian thực (16:00 - 18:30 hàng ngày).<br>- 100% Payload Cloud Train $< 50\text{MB}$, sạch mã độc và an toàn bảo mật.<br>- Tự động kích hoạt thông báo Telegram khi hoàn tất vòng đời MLOps. |

---

## 🔗 Liên Kết Tri Thức Liên Quan
- [Mục tiêu công việc MLOps (JTBD)](file:///e:/GrowMindset/Dinh%20so/docs/jtbd/mlops-continuous-learning.md)
- [Quy trình luồng dữ liệu khép kín (Process Flows)](file:///e:/GrowMindset/Dinh%20so/docs/flows/mlops-closed-loop-flow.md)
- [Bản đồ kiến trúc tổng thể](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)
