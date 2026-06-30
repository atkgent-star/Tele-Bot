---
title: Tóm tắt Phase C & Hướng dẫn Vận hành
description: Bài học kinh nghiệm, tiến độ và tài liệu HDSD cho Phase C Orchestrator
created: 2026-05-31
tags: [phase-c, operations, lessons-learned]
---

# Tóm tắt Phase C & Hướng dẫn Vận hành Orchestrator

## 1. Tiến độ Hiện tại (Trạng thái: ✅ HOÀN THÀNH)
Phase C (Tự động hóa luồng chạy 5 Bước SOP) đã được code xong với các cải tiến về Data Science và System Architecture để làm "Case Study" chuẩn mực cho dự án AI Trading.

**Các tính năng đã triển khai:**
- **FastAPI + AsyncIOScheduler:** Chạy nền an toàn, mở cổng API `:8888` để có thể nhận lệnh Trigger thủ công.
- **Tuần tự hóa Subprocess (Sequential Execution):** Các luồng Train XGBoost hiện chạy nối tiếp, loại bỏ vĩnh viễn rủi ro OOM (Out of Memory) và SQLite Locked.
- **Webhook Alerting:** Tự động bắn cảnh báo qua Telegram (Không dính Asyncio) khi pipeline thất bại hoặc ổ cứng đầy.
- **Anti-Data Leakage (is_inference):** Cập nhật `feature_engineer.py` không bao giờ gán nhãn 0 giả cho các ngày tương lai vào tập Train. Chặn đứng lỗi Training-Serving Skew.
- **Inference Ready:** Tự động in ra 3 Match, 3 Top 2 đẹp nhất cho tương lai nếu Bát Tự đã được cập nhật.

---

## 2. Hướng dẫn Vận hành (SOP Mới)

### A. Cài đặt Môi trường (Cần thiết sau Phase C)
Do chuyển sang kiến trúc API-First và Background Job, cần cài đủ thư viện:
```bash
pip install fastapi uvicorn xgboost optuna apscheduler requests pandas
```

### B. Khởi chạy Hệ thống
Bật 2 cửa sổ Terminal (hoặc 2 process PM2/Screen trên VPS):

**Terminal 1 (Telegram Bot):**
```bash
uvicorn src.main:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 (DinhSo Master Engine):**
```bash
uvicorn src.dinhso_engine:app --host 127.0.0.1 --port 8888
```

### C. Cơ chế Chạy Tự Động
Chỉ cần để Terminal 2 sống, hệ thống sẽ tự động:
- **19:00 Mỗi ngày:** Cào draw_result mới nhất, cào Bát tự, sau đó tự chạy Inference chốt số ngày mai.
- **02:00 Sáng Thứ 7:** Quét lại toàn bộ 5 năm data, Train lại 100% Model, lọc Champion, và đưa vào sản xuất.

### D. Điều khiển Thủ công qua API
Nếu muốn ép hệ thống chạy ngay lập tức mà không chờ đến lịch:
```bash
# Kích hoạt luồng Cào Data + Chốt số
curl -X POST http://127.0.0.1:8888/api/pipeline/trigger -H "Content-Type: application/json" -d "{\"mode\": \"daily\"}"

# Kích hoạt luồng Train lại AI (Cực nặng)
curl -X POST http://127.0.0.1:8888/api/pipeline/trigger -H "Content-Type: application/json" -d "{\"mode\": \"weekly\"}"
```

---

## 3. Lesson Learned (Bài học Kinh nghiệm cho AI Trading)

### 3.1 Bài học 1: ProcessPool vs Subprocess Sequential
- **Sai lầm:** Ban đầu ném các hàm Train XGBoost (vốn đã đa luồng) vào `ProcessPoolExecutor` khiến số Thread bùng nổ, CPU 100% gây chết server.
- **Kinh nghiệm:** Khi làm AI Trading, các tác vụ nặng (Backtest, Train Model) phải được đưa vào Background Queue và xử lý **nối tiếp (Sequential)** bằng `subprocess.run()`. Tốc độ chậm đi một chút nhưng hệ thống không bao giờ bị Crash.

### 3.2 Bài học 2: SQLite Concurrency
- **Sai lầm:** Để hàm Scrape draw_result và hàm Ghi Signal Inference chạy song song cùng lúc → Gây lỗi `database is locked`.
- **Kinh nghiệm:** Tại AI Trading, nếu vẫn dùng SQLite, hãy bật `PRAGMA journal_mode=WAL;` và luôn thiết kế mô hình **1 Writer - Many Readers**. Tức là chỉ có 1 Cronjob được phép ghi vào DB tại một thời điểm.

### 3.3 Bài học 3: Tách bạch Cảnh báo (Decoupled Alerting)
- **Sai lầm:** Gọi thẳng module `TelegramBot` từ bên trong Background Job khiến Async Event Loop bị xung đột.
- **Kinh nghiệm:** Dùng Webhook nội bộ. Background Task sẽ gọi `requests.post()` lên API của Telegram (hoặc Discord) theo mô hình "Fire and Forget" (Bắn xong bỏ đó), không làm ảnh hưởng tới luồng Train AI chính.

### 3.4 Bài học 4: Lookahead Bias trong Feature Engineering
- **Sai lầm:** Gom Data Quá khứ (đã có draw_result) và Data Tương lai (Chưa có KQ, gán 0) vào chung một Ma trận và thả vào `model.fit()`. Model sẽ học nhầm rằng Dữ liệu Tương lai là "Ngày trượt Match".
- **Kinh nghiệm:** Cho AI Trading, luôn phải thiết kế cờ `is_inference`. Dữ liệu đưa vào `train` phải ép `is_inference == 0`. Chỉ Dữ liệu tương lai (Ngày mai) mới mang cờ `is_inference == 1` và đưa cho hàm `model.predict()`.

---
*Tài liệu này đóng vai trò chốt sổ Phase C và là Case Study bản lề trước khi triển khai Data Pipeline cho AI Trading (Phase D).*
