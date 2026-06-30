# Product Requirements Document: Dashboard Control Center

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: Dashboard Control Center
**Goal**: Build a centralized web interface to monitor, configure, and control the DestinyQuant Auto-Evolution Engine, as well as to manage the Telegram Bot configuration.
**Target Users**: Administrator, Quant Researcher.

### User Stories (English)
- As an admin, I want to see a leaderboard of champion models so that I know which models are performing best.
- As an admin, I want to trigger training pipelines from the UI so that I don't have to SSH into the server.
- As an admin, I want to securely configure my Telegram Bot token via the UI so that the bot can start broadcasting signals.
- As an admin, I want to view live logs of the orchestrator so that I can debug issues in real-time.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Trung tâm Điều khiển (Dashboard)
**Mục tiêu**: Xây dựng một giao diện tập trung để giám sát, điều khiển engine DestinyQuant và quản lý cấu hình (bao gồm Telegram Bot).
**Đối tượng sử dụng**: Quản trị viên, Nhà nghiên cứu Quant.

### User Stories (Vietnamese)
- Là quản trị viên, tôi muốn xem bảng xếp hạng các model để biết AI nào đang có lãi cao nhất.
- Là quản trị viên, tôi muốn bật/tắt luồng Training trên giao diện để tiện vận hành mà không cần gõ lệnh.
- Là quản trị viên, tôi muốn cấu hình Telegram Bot Token an toàn để hệ thống gửi tín hiệu PnL.
- Là quản trị viên, tôi muốn xem Live Logs để theo dõi tiến trình của hệ thống.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL display a Leaderboard fetching data from backend `/api/v1/models`.
**REQ-F-002**: System SHALL provide explicit execution controls to:
- **Run Data Scraping**: Option to specify `days` and `region` (MB, MT, MN, ALL).
- **Run ML Training**: Option to choose model stream, optuna trial loop size, Holdout ratio.
- **Generate Inference (Predictions)**: Trigger daily predictions database save and Telegram broadcast.
**REQ-F-003**: System SHALL support comprehensive Telegram Bot configuration:
- Secure **Bot Token** mask field.
- **Chat IDs**: Allow adding and managing **multiple Chat IDs** (comma-separated or list structure) for broadcasting.
- Connection test button (Test broadcast to all registered chat IDs).
**REQ-F-004**: System SHALL connect to a WebSocket endpoint to stream real-time logs.
**REQ-F-005**: System SHALL provide forms to modify system-level parameters dynamically:
- **Daily Cron Schedule**: Hours/minutes for nightly automation triggers.
- **Payout Configurations**: Dynamic editing of `top2_cost`, `top2_payout`, `top3_cost`, `top3_payout` across MB, MT, MN.
**REQ-F-006**: System SHALL implement a Real-World Grading Dashboard (Chấm điểm thực tế):
- Configuration for "Top N Models" and "Ensemble Strategy" (Union/Intersection).
- Dynamic grading table showing hit/miss status and real PnL based on daily actual lotto results.
**REQ-F-007**: System SHALL display the latest Inference predictions ("Dự báo hôm nay"):
- Backend MUST persist AI predictions to `ModelSignal` table.
- Frontend MUST display the Top predictions from Match, Top 2, and Ensemble directly on the UI.

### Data Validation Rules
- **Telegram Token**: Must match Regex format `^[0-9]+:[a-zA-Z0-9_-]+$`.
- **Chat IDs**: Each ID must be a valid integer, e.g., `-100123456789` or `123456789`.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ
1. **Truy cập Dashboard**: Người dùng vào trang chủ, xem ngay thống kê PnL và Leaderboard.
2. **Cấu hình Bot & Mạng lưới Chat IDs**: Người dùng vào tab Settings -> Bot Config, nhập Token và danh sách nhiều Chat ID. Hệ thống mã hóa thông qua `security-sdk.js`.
3. **Thay đổi tham số Vận hành**: Cho phép điều chỉnh giờ cào số hàng ngày (setup giờ) và bảng giá Payout (`top3_cost`, `top3_payout`) tùy chỉnh theo từng đài.
4. **Điều khiển AI & Task Runner**: Người dùng có thể click kích hoạt:
   - "Scrape Data" (Cào số tự chọn số ngày và miền).
   - "Retrain AI" (Huấn luyện lại AI với số vòng Optuna tùy chỉnh).
   - "Inference Prediction" (Chạy dự đoán kết quả và xuất số gửi cho các Chat ID).
5. **Theo dõi Logs**: Người dùng mở Terminal view, Websocket kết nối và hiển thị log real-time từ server.

---

## 5. Giải đáp thắc mắc: Có cần chạy lại /architect do đã có frontend Telegram?
**Trả lời**: **CÓ**. 
Mặc dù đã có phần frontend cấu hình Telegram (Vanilla HTML + JS nằm ở `/bot-setup`), nhưng tính năng của Phase E yêu cầu một Control Center toàn diện (Leaderboard, Live Logs qua WebSocket, Pipeline Control). 
Nếu tiếp tục dùng Vanilla JS + HTML tĩnh, mã nguồn sẽ trở thành "spaghetti code", khó maintain state. 
**Hướng giải quyết của Architect**: Tạo một SPA (React/Vite), sau đó **chuyển đổi (migrate)** giao diện và logic của `/bot-setup` (kế thừa `security-sdk.js`) vào thành 1 component bên trong React Dashboard (ví dụ: `<TelegramConfig />`). Như vậy ta không lãng phí công sức cũ mà vẫn đảm bảo kiến trúc mở rộng được.

---

## 6. Goals & Success Metrics
- Tích hợp 100% các tính năng quản lý vào giao diện thay vì CLI.
- Giao diện phản hồi < 1s cho các thao tác chuyển trang.

## 7. Non-Functional Requirements

### 7.1 Performance
- **NFR-P01**: WebSocket connection for live logs MUST support at least 10 messages/second without freezing UI.

### 7.2 Security
- **NFR-S01**: Bot Token must be masked in the UI. 

## 8. Next Steps
- Dựa trên PRD này, chuyển sang cập nhật file Kiến trúc (`dashboard-design.md`) theo chuẩn Architect.
