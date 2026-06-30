---
title: Dashboard Architecture & UI Design
description: Kiến trúc và thiết kế giao diện cho Frontend Control Center (Phase E)
tags: [architecture, design, frontend, dashboard]
---

# Dashboard Architecture & UI Design

## 1. Mục tiêu (Objective)
Xây dựng một Frontend Control Center (Web Dashboard) cho DestinyQuant (Dự án Định Số) để:
- Giám sát toàn bộ hệ thống Multi-Stream Betting Engine.
- Quản lý cấu hình (Config Manager) và điều khiển các Pipeline (Train/Inference).
- Hiển thị Bảng xếp hạng Models (Leaderboard) và Live Logs của Orchestrator.

## 2. Lựa chọn Công nghệ (Tech Stack)
- **Framework**: React.js (khởi tạo qua Vite) để đảm bảo tốc độ build nhanh và tối ưu hiệu suất.
- **Styling**: Tailwind CSS cho phép phát triển UI nhanh chóng, hỗ trợ Dark Mode và các hiệu ứng hiện đại.
- **State Management**: Zustand hoặc React Context API (do ứng dụng tập trung vào Dashboard quản lý, không quá phức tạp).
- **Data Fetching**: Axios hoặc Fetch API (giao tiếp với FastAPI Backend qua REST/WebSockets).
- **Charts**: Recharts hoặc Chart.js để vẽ biểu đồ Win-Rate, PnL.

## 3. Cấu trúc Giao diện (UI/UX Layout)
Giao diện sẽ tuân theo thiết kế hiện đại (Modern Dark Theme, Glassmorphism, Micro-animations) để mang lại cảm giác "Premium" cho một hệ thống Quant Trading.

### 3.1. Các Màn Hình Chính (Screens)
1. **Tổng quan (Overview/Home)**:
   - Thống kê nhanh: Tổng số model (Champions), Tổng PnL hiện tại, Trạng thái hệ thống (Running/Idle).
   - Biểu đồ tăng trưởng PnL tổng thể.
2. **Quản lý AI Streams (Stream Manager)**:
   - Danh sách 8 Luồng (Intraday, Top_2, 3 Center Digit...).
   - Nút Trigger Pipeline: Start Training, Run Inference, Stop.
3. **Bảng Xếp Hạng (Leaderboard)**:
   - Bảng danh sách các Champion Models từ `models_champion/`.
   - Các chỉ số: Win Rate, PnL, Drawdown.
4. **Cấu hình & Nhật ký (Settings & Live Logs)**:
   - Tích hợp Terminal ảo hiển thị Live Logs từ FastAPI Backend.
   - Form cấu hình Hyperparameters, Telegram Bot, Database Connection.

## 4. Kiến trúc Tích hợp (Integration Architecture)
- **Backend API (FastAPI)**: Cung cấp các RESTful endpoints (ví dụ: `/api/v1/models`, `/api/v1/system/status`).
- **WebSocket (Real-time)**: Kết nối tới `/ws/logs` để stream Live Logs trực tiếp từ `dinhso_engine.py` ra màn hình Dashboard.
- **CORS**: Cần cấu hình CORS Middleware trên FastAPI để cho phép Frontend (chạy ở cổng 5174 - Vite) có thể truy cập API.

## 5. Chiến lược chuyển đổi Telegram Bot UI (Migration Strategy)
Hiện tại dự án đã có phần cấu hình Bot sử dụng HTML/JS tĩnh (`/bot-setup`). Trong quá trình xây dựng Dashboard bằng React/Vite, chúng ta sẽ **kế thừa toàn bộ logic** (Zero-Trust) của màn hình đó bằng cách:
1. Tạo một Component `<TelegramConfig />` trong React.
2. Chuyển logic mã hóa/masking từ `security-sdk.js` sang một Utils Service trong React.
3. Thay thế các lệnh Fetch cũ bằng Axios/Fetch Hook.
4. Mount Dashboard SPA vào FastAPI (thay thế `/bot-setup` bằng `/dashboard` bao gồm toàn bộ tính năng).

## 6. Tính Năng & Kiến Trúc Nâng Cao (Advanced Features & Evaluation)

Dựa trên quá trình rà soát Gap, chúng ta bổ sung 3 thiết kế kiến trúc nâng cao nhằm đảm bảo Dashboard đạt chuẩn Enterprise. Dưới đây là mô tả và **Tiêu chí đánh giá (Evaluation Criteria)** trước khi tiến hành code:

### 6.1. Reverse Proxy tích hợp trên Vite
- **Thiết kế**: Sử dụng tính năng `server.proxy` của Vite để định tuyến ngầm các request có tiền tố `/api` và `/ws` từ cổng `5174` sang `127.0.0.1:8888` (FastAPI).
- **Tiêu chí đánh giá (How to evaluate)**:
  - Frontend có thể gọi fetch/axios tới `/api/status` mà không dính lỗi CORS chặn từ trình duyệt.
  - Không cần config cứng base URL `http://127.0.0.1:8888` trong mã nguồn React (chỉ dùng relative path).

### 6.2. Model Management (Quản lý trạng thái Model)
- **Thiết kế**: Bảng Leaderboard không chỉ để xem mà sẽ có cột "Action" với các nút:
  - **Deploy**: Đẩy model lên production (đánh dấu trong database/config là model đang dùng để phát tín hiệu).
  - **Archive**: Đóng băng model nếu thấy có dấu hiệu drawdown thực tế.
- **Tiêu chí đánh giá (How to evaluate)**:
  - Click nút Deploy/Archive sẽ gọi thành công API `POST /api/v1/models/{id}/status`.
  - Backend thay đổi file trạng thái hoặc database và trả về 200 OK.
  - Giao diện cập nhật ngay lập tức badge trạng thái (Active / Archived) mà không cần reload trang.

### 6.3. WebSocket Log Buffering (Chống nghẽn UI)
- **Thiết kế**: Tạo một mảng tạm thời `logBuffer` ở React. Khi nhận message qua WebSocket, push vào buffer. Sử dụng `setInterval` (ví dụ 300ms) để flush buffer vào State chính và giới hạn mảng State ở 500 phần tử (dùng `slice(-500)`).
- **Tiêu chí đánh giá (How to evaluate)**:
  - Khi Backend bắn 100 dòng log/giây, React Profile Tool không báo hiệu Component re-render 100 lần/giây (chỉ re-render ~3 lần/giây).
  - Giao diện cuộn mượt mà, không giật lag.
  - Số lượng DOM node trong Terminal ảo không vượt quá 500 dòng.

## 7. Lộ trình Triển khai (Implementation Steps)
1. **Khởi tạo Frontend**: Chạy lệnh `npm create vite@latest src/frontend_app -- --template react`.
2. **Setup Tailwind & Components**: Cấu hình TailwindCSS và xây dựng bộ Component UI tĩnh.
3. **Migration Telegram UI**: Đưa chức năng nhập liệu Telegram vào React Component.
4. **Phát triển Tầng Backend API**: Lập trình bổ sung các API và WebSocket còn thiếu trên `dinhso_engine.py` (Scrape, Train, Config, Logs, Payout).
5. **API Integration (Frontend)**: Viết service layer kết nối các Component tới FastAPI.
6. **Testing & Tối ưu hóa**: Đánh giá 3 tính năng nâng cao dựa trên các tiêu chí (Evaluation Criteria) đã Top 2 ra ở mục 6.
