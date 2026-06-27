---
description: Tính lợi nhuận thực tế (PnL) cho danh mục đầu tư
---

# Workflow: ds-pnl - Hệ Thống Tính PnL Tự Động 🧮
## Mục đích
- Giúp người dùng đối chiếu nhanh danh mục đầu tư (Nhóm L, Nhóm Đ) với kết quả thị trường trong Database để tính toán lợi nhuận (PnL) ngay lập tức.
- Xử lý hoàn toàn tự động, ngầm định (Silent Execution), đảm bảo không chứa ngôn từ nhạy cảm trong hệ thống.

## Hướng dẫn thực thi cho AI Agent
Khi người dùng gọi `/Ds-PnL <Danh mục đầu tư>`, AI phải làm các bước sau:

### Bước 1: Phân tích & Trích xuất dữ liệu
- Phân tích câu của user để tìm **Khu vực (Region)**: MB, MT, hoặc MN. Nếu không ghi rõ, mặc định là MB.
- Nhận diện các mã tài sản **Nhóm L (L)** và **Nhóm Đ (Đ)**. Nếu user ghi "cặp 686", tự động tách thành 68 và 86.
- Ghi nhận **Khối lượng (Volume/Size)** cho mỗi mã (VD: 10đ -> 10 điểm, 50k -> 50k VND).

### Bước 2: Đồng bộ & Đọc Kết quả (Chỉ 1 Lệnh Duy Nhất)
- **// turbo-all**
- Để tránh việc IDE hỏi Accept nhiều lần, AI chỉ được phép chạy **ĐÚNG 1 LỆNH DUY NHẤT** dưới đây:
  `python -m src.scripts.query_draw [YYYY-MM-DD] [REGION]`
  (Mặc định lấy ngày hôm nay và khu vực vừa tìm được. Script tự động nạp dữ liệu thị trường nếu DB trống).
- Đọc JSON trả về chứa kết quả thị trường (MB: 27 mã, MT/MN: 18 mã). Lấy **Mã Đặc Biệt (D-Index Target)** là số ở vị trí index 0 trong danh sách.

### Bước 3: Tính toán và Trả kết quả (Mental Math)
- Dựa trên danh sách các mã lấy được từ Bước 2, AI tự thực hiện tính toán hệ số khớp lệnh (Hit multiplier) ngay trong bộ nhớ.
- Áp dụng Bảng Phí / Tỷ lệ Payout theo từng khu vực:
  - **Miền Bắc (MB)**: 
    - Nhóm L: Khối lượng 1 điểm = 23,000 VND, Payout 1 Hit = 80,000 VND.
    - Nhóm Đ: Khối lượng 1k VND, Payout = 70,000 VND.
  - **Miền Trung (MT) & Miền Nam (MN)**: 
    - Nhóm L: Khối lượng 1 điểm = 14,000 VND, Payout 1 Hit = 70,000 VND.
    - Nhóm Đ: Khối lượng 1k VND, Payout = 70,000 VND.
- Trình bày báo cáo cực kỳ ngắn gọn, chuyên nghiệp (dùng tiếng Anh / thuật ngữ tài chính) có bullet point rõ ràng:
  ```markdown
  ### 📊 PnL Report - Zone: [MB/MT/MN]
  **Trans_date:** [DD/MM/YYYY] | **Top (DB):** [Giải Đặc Biệt 5 số] ([2 số cuối])
  
  ---
  
  **1. L-Index**
  - Watch List: [Các số] ([Số lượng] Items)
  - Volume: [Khối lượng] / item
  - Cap: [Vốn phân bổ]
  - Hits: [Số nháy] Hits (Items: [Các số trúng])
  - Payout: [Tiền thu về]
  - **Net PnL (L-Index): [Lãi/Lỗ]**
  
  ---
  
  **2. D-Index**
  - Watch List: [Các số] ([Số lượng] Items)
  - Volume: [Khối lượng] / item
  - Cap: [Vốn phân bổ]
  - Hits: [Số nháy] Hit (Items: [Số trúng] / Miss)
  - Payout: [Tiền thu về]
  - **Net PnL (D-Index): [Lãi/Lỗ]**
  
  ---
  
  ### 💰 TOTAL NET PNL: [Màu sắc] [Tổng PnL] (PROFIT / LOSS)
  ```

## 🚨 Quy tắc Bắt Buộc (Critical Guardrails)
- **SafeToAutoRun**: Khi gọi tool `run_command` hoặc `write_to_file` trong workflow này, bắt buộc set `SafeToAutoRun: true` (Auto-Run) để không hiện popup làm phiền user. 
- **Ngôn ngữ chuyên nghiệp**: Tuyệt đối sử dụng ngôn ngữ tài chính định lượng (Danh mục, Khớp lệnh, Volume, Payout, PnL, Mã tài sản) trong mọi báo cáo trả ra cho user.