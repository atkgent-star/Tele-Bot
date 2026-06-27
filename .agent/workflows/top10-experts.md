---
title: "Top 10 Experts (AI Models) Report"
description: "Trích xuất và đánh giá danh sách dự báo từ 10 Chuyên gia (AI Models) có PnL cao nhất trong kho vũ khí của hệ thống Dinh SO."
command: "/top10-experts"
---

# Workflow: Top 10 Chuyên Gia Dự Báo 🔮

## Mục đích
- Tìm kiếm và tải top 10 mô hình AI (chuyên gia) có **Lợi nhuận thực chiến (PnL)** cao nhất.
- Yêu cầu các chuyên gia này đưa ra dự đoán số cho ngày hôm nay.
- Báo cáo rõ Số chốt (Top 3), Độ tự tin (Tỷ lệ phân bổ) và Quyết định cuối cùng (Đánh / Quan Sát).

## Các bước thực hiện (AI Agent Execution)

### Bước 1: Cập nhật dữ liệu mới nhất (Nạp đạn)
Tránh việc thiếu dữ liệu xổ số của ngày hôm qua hoặc dữ liệu Vận lý của ngày hôm nay, hãy luôn chạy 2 script nền tảng:
- `python -m src.scripts.bulk_scrape --days 2 --region ALL`
- `python -m src.scripts.astro_aggregator --days 2`

> **Agent Note:** Sử dụng `run_command` để thực thi 2 lệnh này nhằm đảm bảo DB được backfill toàn vẹn trước khi Inference.

### Bước 2: Chạy Báo Cáo Chuyên Gia
Thực thi script đã được chuẩn hóa để sinh báo cáo:
- `python -m src.scripts.report_top10_experts`

> **Agent Note:** Script này sẽ quét thư mục `models_champion`, load 10 model vô địch, và tạo file báo cáo tại `docs/reports/top10_experts_[date].md`.

### Bước 3: Trình bày cho Người dùng
Đọc nội dung file Markdown vừa được script sinh ra (hoặc lấy trực tiếp từ stdout terminal) và hiển thị bảng Markdown cho người dùng. Kèm theo một vài dòng phân tích (Ví dụ: Sự bùng nổ của độ tự tin, sự đồng thuận giữa các mô hình).

## Ghi chú cho User
- **Tại sao số lãi lên tới 7-9 triệu?** Đó là nhờ mô hình Ensemble chỉ đánh khi độ tự tin >33% và biết né những ngày thị trường nhiễu sóng, chứ không phải đánh mù quáng.
- **Tại sao không đưa tỷ lệ Thắng (Win Rate) vào báo cáo?** Vì dữ liệu Win Rate nằm rải rác ở các file holdout report phụ không đồng nhất, PnL (dòng tiền thật) là thước đo tin cậy và mạnh mẽ nhất để xếp hạng chuyên gia. 
