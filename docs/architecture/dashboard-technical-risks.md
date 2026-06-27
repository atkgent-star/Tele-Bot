# Dashboard Control Center - Technical Risk Assessment (Đánh Giá Rủi Ro)

## 1. Mục Đích
Tài liệu này đánh giá các rủi ro kỹ thuật liên quan đến việc xây dựng Frontend Control Center (Phase E) bằng React/Vite và di chuyển (migrate) Telegram Bot Config từ Vanilla HTML/JS sang SPA.

---

## 2. High Priority Risks (Rủi ro ưu tiên cao)

### Risk 1: Xung Đột WebSockets khi Streaming Live Logs
**Scenario**: FastAPI chạy `dinhso_engine.py` sinh ra hàng ngàn dòng log mỗi phút (đặc biệt khi ML Training). Khi truyền qua WebSocket sang React Frontend, ứng dụng React có thể bị giật lag (freeze) do DOM phải re-render liên tục.
**Impact**: HIGH (Đứng trình duyệt, không thể thao tác).
**Likelihood**: HIGH (Chắc chắn xảy ra khi train XGBoost).
**Mitigation (Khắc phục)**:
1. **Frontend Virtualization**: Sử dụng thư viện như `react-window` hoặc `react-virtuoso` để chỉ render những dòng log đang hiển thị trên màn hình.
2. **Throttling/Debouncing**: Ở backend, gom nhóm (batch) log cứ mỗi 500ms thay vì gửi từng dòng một qua WebSocket.
3. **Log Limit**: Frontend chỉ giữ tối đa 1000 dòng log gần nhất trong memory.

---

### Risk 2: Thất thoát Token (Security Risk) trong Zero-Trust
**Scenario**: `security-sdk.js` mã hóa dữ liệu ở Client trước khi gửi. Tuy nhiên, việc lưu trữ tạm thời Token trong React State (trước khi mã hóa) hoặc trong LocalStorage có thể bị rò rỉ nếu bị XSS attack.
**Impact**: CRITICAL (Kẻ gian lấy được Telegram Bot Token).
**Likelihood**: LOW (Ứng dụng chạy local, không public).
**Mitigation**:
1. Tuân thủ tuyệt đối **Zero-Trust**: Không lưu Bot Token dưới dạng plaintext trong LocalStorage/SessionStorage.
2. Chuyển logic mã hóa của `security-sdk.js` thành một Web Worker trong React để cô lập bộ nhớ.
3. Chỉ cho phép cấu hình Token khi truy cập từ `localhost` hoặc mạng nội bộ.

---

## 3. Medium Priority Risks (Rủi ro trung bình)

### Risk 3: Khởi động lại Polling Loop gây treo hệ thống
**Scenario**: Khi User nhấn "Lưu Cấu Hình Mới", Backend API `/api/bot/config` gọi hàm hủy luồng Polling cũ và chạy luồng mới. Nếu không xử lý async/await tốt, tiến trình FastAPI có thể bị Zombie (chết giả).
**Impact**: MEDIUM (Cần khởi động lại toàn bộ engine thủ công).
**Likelihood**: MEDIUM.
**Mitigation**:
1. Sử dụng tính năng `asyncio.Task.cancel()` một cách an toàn.
2. Bọc try-catch xung quanh quá trình tắt Bot và đảm bảo giải phóng port.

### Risk 4: CORS (Cross-Origin Resource Sharing) Issues
**Scenario**: Frontend chạy Vite ở cổng `5174`, Backend chạy FastAPI ở cổng `8888`. Browser chặn kết nối do vi phạm chính sách CORS.
**Impact**: MEDIUM (Lỗi mạng, Frontend không thể gọi API).
**Likelihood**: HIGH.
**Mitigation**:
1. Cấu hình `CORSMiddleware` trên FastAPI `main.py` và `dinhso_engine.py` một cách tường minh, cho phép `http://localhost:5174`.
2. Có thể set proxy trong file `vite.config.js` để tránh lỗi CORS khi dev.

---

## 4. Đánh Giá Khả Thi (Feasibility Check)
**Kết luận chung**: Việc xây dựng Dashboard React/Vite hoàn toàn **Khả thi và Cần thiết**.
Việc giữ lại giao diện HTML tĩnh cũ sẽ gây cản trở cho khả năng tích hợp WebSocket và các biểu đồ Leaderboard phức tạp sau này. Giao diện React sẽ giúp code modular hơn (chia component), dễ maintain.

- [x] Đánh giá hoàn tất bởi ABI / Architect Agent.
