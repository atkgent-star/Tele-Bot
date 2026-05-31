# Định Số (DestinyQuant) - AI Handover & Bootstrap Document

> **AI INSTRUCTION (Mệnh lệnh cho AI ở Workspace mới):**
> Khi bạn (AI) được user yêu cầu đọc file này trong một Workspace mới, hãy đọc thật kỹ toàn bộ nội dung. Đây là bản thiết kế kiến trúc và yêu cầu hệ thống. Sau khi đọc xong, hãy đề xuất khởi tạo dự án với lệnh `/init` và bắt đầu lập kế hoạch triển khai dựa trên các yêu cầu dưới đây.

## 1. Project Context (Bối cảnh)
- **Tên dự án:** Định Số Engine (DestinyQuant).
- **Mục tiêu:** Xây dựng hệ thống Data Scraping, Backtester và Machine Learning để dự đoán các chuỗi số ngẫu nhiên/bán ngẫu nhiên (KQXS, Vietlott, Crypto hashes) dựa trên thuật toán Huyền Học (Mai Hoa, Bát Tự, Kỳ Môn).
- **Ngôn ngữ:** Python 3.11+
- **Kiến trúc:** Microservice. Ứng dụng này sẽ tự động gọi API sang hệ thống Vanly (chạy ở cổng `localhost:5173`) để lấy thông số Huyền học, không viết lại logic Bát Tự/Kỳ Môn bên Python.

## 2. Files Cần Kế Thừa (Sao chép từ AI Trading)
User đã có sẵn một hệ thống tên là `AI Trading`. AI ở workspace mới cần yêu cầu user copy các file sau từ repo `AI Trading` sang repo `DinhSo` để tái sử dụng code:

1. **Kết nối Vanly API:**
   - Nguồn: `[AI Trading]/src/astro/vanly_client.py`
   - Nhiệm vụ: Tái sử dụng Async HTTP Client gọi API sang Vanly.
2. **Tổng hợp Huyền Học:**
   - Nguồn: `[AI Trading]/src/astro/astro_synthesis.py` và `src/astro/meihua_oracle.py`.
   - Nhiệm vụ: Giữ lại thuật toán khởi quẻ Mai Hoa và chuẩn hóa prompt.
3. **Lõi Backtester:**
   - Nguồn: `[AI Trading]/src/backtest/backtest_engine.py` và `src/backtest/vectorized_backtester.py`.
   - Nhiệm vụ: Tái sử dụng lõi tính toán kiểm thử chiến lược trên Data lịch sử.

## 3. Tech Stack (Các thư viện cần thiết)
Yêu cầu AI setup `requirements.txt` bao gồm:
- **Data & ML:** `pandas`, `numpy`, `scikit-learn`, `vectorbt` (tối ưu hóa backtest triệu kịch bản).
- **Database:** `sqlalchemy`, `aiosqlite` (lưu data lịch sử xổ số).
- **Crawler:** `httpx`, `beautifulsoup4` (cào dữ liệu kqxs).
- **Bot/UI:** `python-telegram-bot`.

## 4. Phase 1: MVP Task List (Dành cho AI lập kế hoạch)
Khi bắt đầu, AI hãy hướng dẫn user làm theo 4 bước sau:
- [ ] **Task 1: Setup Môi trường.** Khởi tạo `venv`, cài thư viện, thiết lập cấu trúc thư mục (MVC).
- [ ] **Task 2: Migrate Code.** Import các file từ `AI Trading` sang và sửa đổi các đường dẫn import (ví dụ bỏ `src.` nếu cần).
- [ ] **Task 3: Data Scraper.** Viết module `kqxs_crawler.py` để tự động lấy dữ liệu lịch sử Xổ số miền Bắc từ web vào SQLite.
- [ ] **Task 4: Chạy thử Pipeline đầu tiên.** Viết file `main.py`, gọi Vanly lấy quẻ Mai Hoa ngày hôm nay, so sánh với kết quả XSMB trong DB.

---
**End of Handover.** 
AI hãy phản hồi lại cho user: *"Tôi đã hiểu toàn bộ bối cảnh của dự án Định Số. Bạn có muốn tôi thực thi Task 1: Setup Môi trường ngay bây giờ không?"*
