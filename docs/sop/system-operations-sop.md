---
title: System Operations Standard Operating Procedures (SOP)
description: Quy trình vận hành tiêu chuẩn toàn diện của hệ thống Định Số Quant ML Engine
keywords: [sop, runbook, live-trading, mlops, cloud-train, rollback, incident-response]
robots: index, follow
---

# 📋 Quy Trình Vận Hành Tiêu Chuẩn (System Operations SOP)

> **Metadata**:
> - **Mã Tài Liệu**: `SOP-OPS-MASTER-01`
> - **Phiên Bản**: v2.12.1
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Đối Tượng Thực Hiện**: Quant Operations, MLOps Engineers, System Administrators

---

## 🧭 Khung Vận Hành Thời Gian Thực (Daily Operational Timeline)

```mermaid
gantt
    title Khung Giờ Vận Hành Hệ Thống Định Số Hàng Ngày
    dateFormat HH:mm
    axisFormat %H:%M

    section Thu Thập & Chấm Điểm
    Đồng bộ dữ liệu mở thưởng & Chấm điểm PnL :18:30, 19:15
    Lưu trữ kết quả vào daily_draws & SQLite   :18:35, 19:20

    section MLOps & Quản Trị Gen
    Quét & Gặt Candidate (CandidateHarvester) :19:30, 20:30
    Đánh giá Reality Gap & Kiểm toán Decay    :20:30, 21:00

    section Huấn Luyện Cloud
    Đóng gói Payload < 50MB & Gửi lên Kaggle  :22:00, 23:00
    Kaggle GPU Multi-Shard WFO Training        :23:00, 08:00

    section Giao Dịch Thực Chiến
    Live Inference & Nạp Champion Genes        :14:00, 15:30
    A_Allocator 2.0 Phán quyết danh mục vốn    :15:30, 16:30
    Bắn tín hiệu Telegram & Chốt lệnh         :16:30, 17:30
```

---

## 1. Quy Trình Thu Thập Dữ Liệu & Chấm Điểm (18:30 hàng ngày)

### Mục tiêu
Cập nhật đầy đủ 27 giải mở thưởng Match miền Bắc và tự động chấm điểm hiệu quả thực chiến của các mô hình đã phát lệnh.

### Các bước thực hiện
1. **Kiểm tra dữ liệu mở thưởng**:
   ```bash
   python -m src.scripts.sync_daily_draws
   ```
2. **Kích hoạt tự động chấm điểm PnL**:
   Gửi yêu cầu tới endpoint:
   ```bash
   curl -X POST http://localhost:8000/api/grading/run
   ```
3. **Xác thực kết quả**:
   - Truy cập Dashboard hoặc gọi `GET /api/grading/daily`.
   - Đảm bảo toàn bộ 27 giải được lưu đầy đủ vào bảng `daily_draws` trong `dinhso.db`.

---

## 2. Quy Trình Suy Diễn Thực Chiến & Phân Bổ Vốn (14:00 – 17:30)

### Mục tiêu
Sử dụng các Champion Models đương nhiệm để tính toán phân phối xác suất 100 số, áp dụng bộ lọc Confidence Gate và để **A_Allocator 2.0** phán quyết danh mục vốn.

### Các bước thực hiện
1. **Chạy suy luận Live Trading**:
   ```bash
   python src/scripts/run_live_trading.py --region MB
   ```
2. **Kiểm tra phán quyết A_Allocator 2.0**:
   - Xác nhận trạng thái phân bổ (`SNIPER_OVERDRIVE`, `BALANCED` hoặc `NO_TRADE`).
   - Kiểm tra trần vốn an toàn:
     $$\text{Total Cost} \le \text{Bankroll} \times 0.15$$
   - Xác nhận lý do nếu phân hệ đứng ngoài: $P_{\max} < P_{\text{abs}}$.
3. **Phát tín hiệu Telegram**:
   - Hệ thống tự động biên soạn báo cáo chuẩn Taxonomy và gửi về kênh Telegram quản trị.

---

## 3. Quy Trình MLOps Khép Kín & Thăng Cấp Champion

### Mục tiêu
Tìm kiếm, thu hoạch và thăng hạng các bộ gen mới vượt trội, thay thế các mô hình bị suy thoái hiệu suất.

### Các bước thực hiện
1. **Kích hoạt gặt Gene mới**:
   ```bash
   curl -X POST http://localhost:8000/api/pipeline/harvest-now
   ```
2. **Kiểm tra danh sách Staging Candidates**:
   ```bash
   curl http://localhost:8000/api/pipeline/staging-candidates
   ```
3. **Thăng cấp Candidate đạt chuẩn**:
   - Candidate bắt buộc phải vượt qua **Two-Tier Hard Gate**:
     $$\text{PnL}_{\text{10Y}} > 0 \quad \text{AND} \quad \text{DSR} \ge 0.95$$
   - Candidate không được trùng lặp cặp `(stream, thr_pct)` với Champion đang chạy.
   - Gọi API thăng hạng:
     ```bash
     curl -X POST http://localhost:8000/api/pipeline/promote-candidate \
          -H "Content-Type: application/json" \
          -d '{"candidate_name": "MB_m1_match2_candidate_xxx", "stream": "m1_match2"}'
     ```

---

## 4. Quy Trình Huấn Luyện Trên Cloud GPU Hub (Kaggle Multi-Shard)

### Nguyên tắc bất di bất dịch (Payload Guardrail)
> **CẢNH BÁO**: Tuyệt đối không upload file `.jsonl` (OOS Audit), file `.db` hoặc file $> 50\text{MB}$ lên Kaggle. Payload zip bắt buộc phải $< 50\text{MB}$ để tránh lỗi Kaggle `HTTP 408` hoặc `REJECTED`.

### Các bước thực hiện
1. **Kiểm tra dung lượng gói staging**:
   ```powershell
   python -c "
   from src.mlops.hub_client import _package_dataset
   import os
   zip_path = _package_dataset()
   print(f'Payload Size: {os.path.getsize(zip_path)/(1024*1024):.2f} MB')
   "
   ```
   *Yêu cầu*: Kích thước file zip phải $< 50.0\text{MB}$.
2. **Kích hoạt lệnh Dispatch qua API**:
   ```bash
   curl -X POST http://localhost:8000/api/pipeline/train_cloud \
        -H "Content-Type: application/json" \
        -d '{"n_trials": 500, "timeout_hours": 10.5}'
   ```
3. **Theo dõi tiến trình Shards**:
   - Truy cập `http://localhost:8000/api/pipeline/cloud_status`.
   - Khi hoàn tất, hệ thống tự động tải các artifact `.json`, `.joblib`, `.pkl` về thư mục `models_champion/`.

---

## 5. Quy Trình Ứng Phó Sự Cố & Rollback (Incident Response)

### Kịch bản 1: Kích hoạt Dynamic Circuit Breaker (Bảo vệ vốn)
* **Dấu hiệu**: Drawdown 20 ngày chạm mốc $10\%, 20\%$ hoặc $30\%$. Hệ thống tự động hạ đòn bẩy hoặc ngắt toàn bộ lệnh (`NO_TRADE`).
* **Hành động**:
  1. Kiểm tra log tại `audit_log/circuit_breaker_events.jsonl`.
  2. Xác định nguyên nhân (Regime Shift hoặc biến động bất thường).
  3. Chỉ thực hiện Reset Circuit Breaker khi đã kiểm toán và thị trường ổn định trở lại:
     ```bash
     curl -X POST http://localhost:8000/api/defenses/b3/reset
     ```

### Kịch bản 2: Rollback phiên bản khẩn cấp
* **Thao tác nhanh**:
  1. Dừng engine:
     ```bash
     curl -X POST http://localhost:8000/api/pipeline/stop
     ```
  2. Khôi phục từ bản sao lưu sạch tạo bởi `/release`:
     ```powershell
     Expand-Archive -Path releases/backups/v2.12.1-pre-release.zip -DestinationPath . -Force
     ```
  3. Khởi động lại engine:
     ```bash
     python -m src.dinhso_engine
     ```

---

## 🔗 Liên Kết Tài Liệu Chuyên Sâu
- [SOP Huấn luyện WFO & DSR Gate](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-wfo-training.md)
- [SOP Quản trị & Vận hành A_Allocator 2.0](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-a-allocator-v2-governance.md)
- [SOP Đóng gói Cloud Train Hub](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cloud-train-hub.md)
- [SOP Zero Data Leakage](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-zero-data-leakage-and-target-parity.md)
