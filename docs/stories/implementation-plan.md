---
title: Implementation Plan — Sprint 2 (Post-Audit Fix)
description: Kế hoạch triển khai chi tiết để sửa toàn bộ lỗi phát hiện từ Technical Audit 29/05/2026
created: 2026-05-29
references:
  - docs/planning/prd.md (Section 7 - Technical Audit)
  - docs/architecture/system-design.md
tags: [implementation, plan, sprint-2]
---

# Implementation Plan — Sprint 2: Post-Audit Fix

> **Mục tiêu**: Sửa toàn bộ 5 vấn đề từ Technical Audit, đưa hệ thống về trạng thái
> "Data đúng → DB lưu được → Strategy chạy thật → Backtest có ý nghĩa".

---

## Phase 1: Data Foundation (Ưu tiên tuyệt đối)

### Task 2.1: Viết lại Scraper Parser [BUG-001]
- **File**: `src/services/sequence_scraper.py`
- **Vấn Top**: HTML của xskt.com.vn bọc mỗi chữ số trong `<span>` riêng. Hàm `re.findall(r'\d+', last_td.text)` bị tách rời thành từng ký tự đơn lẻ (`["0", "0", "6"]`) thay vì lấy nguyên cụm (`["38006"]`).
- **Giải pháp**:
  1. Phân tích lại cấu trúc HTML thực tế của xskt (dùng browser DevTools hoặc tải raw HTML về).
  2. Viết parser mới: duyệt qua từng `<span>` trong mỗi ô `<td>`, ghép nối ký tự thành cụm số hoàn chỉnh.
  3. **Output chuẩn** phải đạt định dạng sau:
     ```json
     {
       "DB": ["38006"],
       "G1": ["66669"],
       "G2": ["54321", "12345"],
       "G3": ["12345", "67890", "11111", "22222", "33333", "44444"],
       "G4": ["1234", "5678", "9012", "3456"],
       "G5": ["1234", "5678", "9012", "3456", "7890", "1234"],
       "G6": ["123", "456", "789"],
       "G7": ["12", "23", "34", "45"]
     }
     ```
  4. **Quan trọng**: Mỗi giải phải trả về đúng SỐ LƯỢNG con số theo chuẩn XSMB:
     - DB: 1 số (5 chữ số)
     - G1: 1 số (5 chữ số)
     - G2: 2 số (5 chữ số)
     - G3: 6 số (5 chữ số)
     - G4: 4 số (4 chữ số)
     - G5: 6 số (4 chữ số)
     - G6: 3 số (3 chữ số)
     - G7: 4 số (2 chữ số)
     - **Tổng cộng: 27 con số / ngày**
- **Acceptance Criteria**:
  - [ ] Parse đúng ≥ 30 ngày liên tục không lỗi
  - [ ] Mỗi giải trả đúng số lượng con số
  - [ ] Mỗi con số có đúng số chữ số theo chuẩn (DB=5, G7=2, ...)

### Task 2.2: Gắn Scraper → Database [BUG-003]
- **File**: `src/data/database.py`, `src/runner.py`
- **Vấn Top**: Dữ liệu cào xong chỉ nằm trong RAM, không lưu vào SQLite.
- **Giải pháp**:
  1. Viết hàm `save_daily_draw(date, results)` trong `database.py`.
  2. Hàm này nhận output từ Scraper, tạo record `DailyDraw` với:
     - `special_prize`: lấy từ `results["DB"][0]`
     - `first_prize`: lấy từ `results["G1"][0]`
     - `all_prizes`: JSON serialize toàn bộ `results`
  3. Xử lý trùng lặp (upsert): nếu ngày đã tồn tại trong DB → skip hoặc update.
  4. Cập nhật `runner.py`: sau khi Scraper trả về → gọi `save_daily_draw()`.
- **Acceptance Criteria**:
  - [ ] Cào 30 ngày → DB có đúng 30 records
  - [ ] Chạy lại lần 2 → không bị duplicate
  - [ ] Query `SELECT * FROM daily_draws WHERE date='2026-05-28'` trả về data đúng

### Task 2.3: Viết hàm Bulk Scrape lịch sử
- **File**: `src/services/sequence_scraper.py`
- **Mô tả**: Thêm hàm `fetch_range(start_date, end_date)` để cào hàng loạt ngày và lưu vào DB.
- **Giải pháp**:
  1. Lặp qua mỗi ngày trong khoảng `[start, end]`.
  2. Gọi `fetch_results()` → `save_daily_draw()`.
  3. Thêm delay 0.5s giữa mỗi request để tránh bị block.
  4. Bỏ qua ngày Chủ nhật (XSMB không quay Chủ nhật — kiểm tra lại).
- **Acceptance Criteria**:
  - [ ] Cào thành công 365 ngày gần nhất
  - [ ] DB chứa ≥ 300 records hợp lệ (trừ CN nếu không quay)

---

## Phase 2: Strategy Engine (Trái tim hệ thống)

### Task 2.4: Viết Statistical Strategy Module
- **File mới**: `src/strategy/statistical_strategy.py`
- **Mô tả**: Module phân tích thuần thống kê dựa trên lịch sử.
- **Các phương pháp cần implement**:
  1. **Tần suất (Frequency Analysis)**: Đếm số lần xuất hiện của mỗi cặp số (00-99) trong N ngày gần nhất → xếp hạng.
  2. **Số Gan (Overdue Numbers)**: Tính số ngày liên tục mà một cặp số chưa xuất hiện → số gan Center Digit lớn, xác suất về Center Digit tăng (theo lý thuyết).
  3. **Cặp nóng/lạnh (Hot/Cold)**: Phân loại 00-99 thành nhóm nóng (về nhiều gần đây) và lạnh (lâu chưa về).
  4. **Markov Chain (nâng cao)**: Xác suất chuyển đổi giữa các số liên tiếp.
- **Input**: Query dữ liệu từ bảng `daily_draws` (N ngày).
- **Output**:
  ```python
  {
      "top_broad_matches": ["12", "45", "89", ...],  # Top 10 Broad Match
      "top_exact_matches": ["06", "12"],               # Top 3 Exact Match
      "overdue_numbers": {"78": 45, "23": 38, ...},    # Số gan kèm số ngày
      "hot_numbers": ["12", "45", ...],
      "cold_numbers": ["78", "23", ...],
      "confidence": 0.65
  }
  ```
- **Acceptance Criteria**:
  - [ ] Chạy được trên ≥ 300 ngày lịch sử
  - [ ] Output có đúng format trên
  - [ ] Backtest trên 1 năm cho kết quả Win Rate ≥ 25% cho Broad Match (baseline)

### Task 2.5: Dọn dẹp astro_synthesis.py [BUG-002]
- **File**: `src/astro/astro_synthesis.py`
- **Vấn Top**: Import 4 module không tồn tại → crash.
- **Giải pháp** (2 lựa chọn, chọn 1):
  - **Lựa chọn A (Recommended)**: Viết `AstroSynthesisLite` — phiên bản rút gọn chỉ dùng `meihua_oracle.py` + `vanly_client.py` (2 module đã có sẵn). Bỏ 4 import chết.
  - **Lựa chọn B**: Copy thêm 4 file từ AI Trading sang. Rủi ro: kéo thêm dependency chain phức tạp.
- **Output mong muốn từ AstroSynthesisLite**:
  ```python
  {
      "meihua_score": 72,      # Điểm từ quẻ Mai Hoa
      "vanly_qimen_score": 65, # Điểm từ Kỳ Môn (Vanly API)
      "suggested_elements": ["Kim", "Thủy"],  # Ngũ Hành gợi ý
      "suggested_numbers": ["1", "6", "4", "9"],  # Số ứng với Ngũ Hành
      "total_astro_score": 68.5
  }
  ```
- **Acceptance Criteria**:
  - [ ] `AstroSynthesisLite.calculate()` chạy không crash
  - [ ] Trả về score hợp lệ khi Vanly đang chạy (localhost:5173)
  - [ ] Trả về fallback score khi Vanly offline

### Task 2.6: Viết Dual-Scoring Pipeline (Kết hợp Thống kê + Huyền học)
- **File mới**: `src/strategy/dual_scoring_pipeline.py`
- **Mô tả**: Module kết hợp kết quả từ Statistical Strategy (Task 2.4) và AstroSynthesisLite (Task 2.5).
- **Luồng xử lý**:
  1. Gọi `StatisticalStrategy.analyze()` → nhận Top 15 số có xác suất cao nhất.
  2. Gọi `AstroSynthesisLite.calculate()` → nhận Ngũ Hành/Can Chi năng lượng ngày.
  3. **Boost Score**: Với mỗi số trong Top 15, nếu số đó thuộc hành đang vượng → cộng thêm điểm.
  4. **Sắp xếp lại** → Chốt Top 5 số cuối cùng.
- **Bảng quy đổi Ngũ Hành → Số** (dùng cho Boost):
  | Ngũ Hành | Số tương ứng (2 chữ số cuối) |
  |----------|------------------------------|
  | Kim | Kết thúc bằng 4, 9 |
  | Mộc | Kết thúc bằng 3, 8 |
  | Thủy | Kết thúc bằng 1, 6 |
  | Hỏa | Kết thúc bằng 2, 7 |
  | Thổ | Kết thúc bằng 0, 5 |
- **Acceptance Criteria**:
  - [ ] Output là list Top 5 số kèm tổng điểm
  - [ ] Khi Vanly offline → fallback về pure Statistical (không crash)

---

## Phase 3: Backtest Validation (Chứng minh hiệu quả)

### Task 2.7: Sửa Runner thành Real Pipeline [BUG-004]
- **File**: `src/runner.py`
- **Vấn Top**: Hiện dùng số hardcoded.
- **Giải pháp**:
  1. Thay số cố định bằng output từ `DualScoringPipeline`.
  2. Chạy Pipeline cho mỗi ngày lịch sử (dùng data N-1 ngày trước để dự đoán ngày N).
  3. So khớp kết quả dự đoán với thực tế (từ DB).
  4. In báo cáo tổng hợp: Win Rate, PnL, Drawdown, Sharpe-like ratio.
- **Acceptance Criteria**:
  - [ ] Chạy Backtest ≥ 180 ngày không crash
  - [ ] Báo cáo hiển thị Win Rate cho từng loại Match
  - [ ] Kết quả lưu vào bảng `predictions` trong DB

### Task 2.8: Cập nhật Checklist [BUG-005]
- **File**: `docs/planning/checklist.md`
- **Mô tả**: Viết lại checklist phản ánh đúng Sprint 2 với trạng thái thực tế.

---

## Phase 4: Future (Chưa triển khai — ghi nhận để không quên)

| Task | Mô tả | Phụ thuộc |
|------|-------|-----------|
| Hyperopt / ML Optimizer | Tự động tìm trọng số tối ưu cho Dual-Scoring | Phase 3 done |
| Event-Driven Signals | Tích hợp tin tức/sự kiện nổi bật (từ News Crawler) vào Pipeline | Phase 3 done |
| Telegram Bot | Giao diện nhận/gửi dự đoán tự động | Phase 3 done |
| FinRL Agent | Reinforcement Learning tự học từ lịch sử | Phase 4 research |

---

## Dependency Graph

```mermaid
graph TD
    A[Task 2.1: Fix Scraper] --> B[Task 2.2: Scraper → DB]
    B --> C[Task 2.3: Bulk Scrape 365 ngày]
    C --> D[Task 2.4: Statistical Strategy]
    A2[Task 2.5: Fix AstroSynthesis] --> E[Task 2.6: Dual-Scoring Pipeline]
    D --> E
    E --> F[Task 2.7: Real Backtest Runner]
    F --> G[Task 2.8: Update Checklist]
```

**Đường găng (Critical Path)**: 2.1 → 2.2 → 2.3 → 2.4 → 2.6 → 2.7

> Song song: Task 2.5 (Fix Astro) có thể làm đồng thời với 2.1-2.4.
