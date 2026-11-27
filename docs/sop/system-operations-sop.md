---
title: System Operations Standard Operating Procedures (SOP)
description: Quy trình vận hành tiêu chuẩn toàn diện của hệ thống Định Số Quant ML Engine
keywords: [sop, runbook, live-trading, mlops, cloud-train, rollback, incident-response]
robots: index, follow
---

# 📋 Quy Trình Vận Hành Tiêu Chuẩn (System Operations SOP)

> **Metadata**:
> - **Mã Tài Liệu**: `SOP-OPS-MASTER-01`
> - **Phiên Bản**: v2.18.0 (Sprint 59 v5.3)
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Đối Tượng Thực Hiện**: Quant Operations, MLOps Engineers, System Administrators

---

## 🧭 Khung Vận Hành Thời Gian Thực (Daily Operational Timeline)

```mermaid
gantt
    title Khung Giờ Vận Hành Hệ Thống Định Số Hàng Ngày (Sprint 59 v5.3)
    dateFormat HH:mm
    axisFormat %H:%M

    section Thu Thập & Chấm Điểm
    Đồng bộ dữ liệu mở thưởng & Chấm điểm PnL (OFFLINE 23k/80k) :18:30, 19:15
    Lưu trữ kết quả vào daily_draws & SQLite                    :18:35, 19:20

    section MLOps & Kiểm Toán Drift
    Quét & Gặt Candidate (CandidateHarvester)                   :19:30, 20:20
    Daily Drift & Throttle Check (UnifiedDriftMonitor + B1)     :20:20, 20:50

    section Huấn Luyện Cloud (14d / Drift RED)
    Kiểm tra Lịch Retrain 3 Tầng (cadence_days=14 | Drift RED)  :21:00, 21:30
    Đóng gói Payload < 50MB & Kaggle GPU (match2 + PF_MB_*)     :22:00, 08:00

    section Giao Dịch Thực Chiến
    Live Inference & Nạp Champion Genes (kèm Legacy Grandfather) :14:00, 15:30
    PF_MB_pa3 Primary / x2 / x7 + Graduated Throttle             :15:30, 16:30
    Bắn tín hiệu Telegram (OFFLINE + Throttle + NO_TRADE reason) :16:30, 17:30
```

---

## 1. Quy Trình Thu Thập Dữ Liệu & Chấm Điểm (18:30 hàng ngày)

### Mục tiêu
Cập nhật đầy đủ 27 giải mở thưởng Match miền Bắc và tự động chấm điểm hiệu quả thực chiến theo bảng giá **`OFFLINE` SSoT (`23k/80k` qua `resolve_payout_mode()`)**.

### Các bước thực hiện
1. **Kiểm tra dữ liệu mở thưởng**:
   ```bash
   python -m src.scripts.sync_daily_draws
   ```
2. **Kích hoạt tự động chấm điểm PnL**:
   Gửi yêu cầu tới endpoint (API Port `:8888`):
   ```bash
   curl -X POST http://localhost:8888/api/grading/run
   ```
3. **Xác thực kết quả**:
   - Truy cập Dashboard hoặc gọi `GET http://localhost:8888/api/grading/daily`.
   - Đảm bảo toàn bộ 27 giải được lưu đầy đủ vào bảng `daily_draws` trong `dinhso.db`.

---

## 2. Quy Trình Suy Diễn Thực Chiến, Drift & Phân Bổ Vốn (14:00 – 20:50)

### Mục tiêu
Sử dụng các Champion Models đương nhiệm (và tối đa 3 Champion cũ mang cờ `legacy_grandfathered`) trên bảng giá **`OFFLINE` (`23k/80k`)**, thực thi qua phương tiện chính **`PF_MB_pa3` (`Primary Vehicle`)** cùng `PF_MB_x2` / `PF_MB_x7` dưới sự bảo vệ của `UnifiedDriftMonitor`, `Graduated Throttle`, `B1_RegimeRadar`, `B2_Calibrator` và `B3_CircuitBreaker`.

### Các bước thực hiện
1. **Chạy suy luận Live Trading**:
   ```bash
   python src/scripts/run_live_trading.py --region MB
   ```
2. **Kiểm tra phán quyết Portfolio & Defenses (`:8888`)**:
   ```bash
   curl http://localhost:8888/api/portfolio/status
   curl http://localhost:8888/api/system/defenses
   ```
   - Xác nhận `payout_mode = "offline"` (`23k/80k`) và `primary_vehicle = "PF_MB_pa3"`.
   - Xác nhận trạng thái **Graduated Throttle**: `GREEN (1.0x)`, `YELLOW (0.5x)`, hoặc `RED (0x - NO_TRADE)`.
   - Nếu L1 `LIVE` đứng ngoài (`NO_TRADE`), `PortfolioExecutor` phải trả `NO_TRADE (UPSTREAM_L1_LOW_CONVICTION)` và áp quy tắc **Throttle-at-1HD**.
   - Kiểm tra trần vốn an toàn:
     $$\text{Total Cost} \le \text{Bankroll} \times 0.15$$
3. **Phát tín hiệu Telegram**:
   - Hệ thống tự động gửi tiêu đề chuẩn gồm chế độ giá (`OFFLINE 23/80`), trạng thái Throttle (`1.0x / 0.5x / 0x`), phương tiện chính (`PF_MB_pa3`), và lý do nếu `NO_TRADE` (`LOW_CONVICTION / DRIFT_RED / CIRCUIT_BREAKER`).
4. **Daily Drift & Throttle Check (`20:20` hàng ngày)**:
   - Hệ thống chạy kiểm toán `UnifiedDriftMonitor` (`CUSUM`, `SPRT`, `z_live`, `PSI`) đồng bộ cùng `B1_RegimeRadar` sau giờ đối soát.
   - Nếu trạng thái chuyển sang `RED`, tự động ngắt phơi nhiễm (`0x`) và kích hoạt cờ Drift-Triggered Retrain (tôn trọng `cooldown=7d`).

---

## 3. Quy Trình MLOps Khép Kín & Thăng Cấp Champion

### Mục tiêu
Tìm kiếm, thu hoạch và thăng hạng các bộ gen mới vượt trội (`v2.7_domain_clean`), thay thế các mô hình bị suy thoái hiệu suất hoặc `legacy_grandfathered`.

### Các bước thực hiện
1. **Kích hoạt gặt Gene mới**:
   ```bash
   curl -X POST http://localhost:8888/api/pipeline/harvest-now
   ```
2. **Kiểm tra danh sách Staging Candidates**:
   ```bash
   curl http://localhost:8888/api/pipeline/staging-candidates
   ```
3. **Thăng cấp Candidate đạt chuẩn**:
   - Candidate bắt buộc phải vượt qua **Selection-Bias & Survival Hard Gate** (`config/evolution_engine.yaml`):
     $$\text{roi\_lcb} > 0 \quad \text{AND} \quad \text{DSR} \ge 0.80 \quad \text{AND} \quad p_{\text{perm}} < 0.05$$
     *(kèm Gate 13 `require_promotion_evidence: true` bắt buộc cho các luồng WFO `v2.7` `m1_`/`m2_`/`m3_`, miễn cho `legacy_grandfathered`)*.
   - Vượt qua Vault Holdout **60 ngày** (`CPCV_VAULT_DAYS=60`, `MonthlyVaultRotator`) và đạt `ROI_offline (2023–26) > 0` khi bật Time-Decay.
   - Nút **Kiểm Toán Ngay** (`POST /api/pipeline/run-audit`) chạy `daily_champion_auditor --full` trên các Champion; để tái kiểm toán candidate trong Staging (`models_staging/` hoặc bị cách ly oan do lỗi hạ tầng), chạy:
     ```bash
     .\.venv\Scripts\python.exe -m src.scripts.reaudit_staging_candidates --mode review
     ```
   - Candidate không được trùng lặp cặp `(stream, thr_pct)` với Champion đang chạy.
   - Gọi API thăng hạng:
     ```bash
     curl -X POST http://localhost:8888/api/pipeline/promote-candidate \
          -H "Content-Type: application/json" \
          -d '{"candidate_name": "MB_m1_match2_candidate_xxx", "stream": "m1_match2"}'
     ```

---

## 4. Quy Trình Huấn Luyện Trên Cloud GPU Hub (Retrain 3 Tầng: 14 Ngày & Drift RED)

### Lịch Trình & Phạm Vi Focus (Sprint 59 v5.3)
- **Chu kỳ định kỳ (`cadence_days: 14`)**: Hệ thống chạy Cloud Retrain định kỳ mỗi **`14 ngày`** thay vì train mù hàng đêm lúc 22:00.
- **Kích hoạt theo Drift (`Drift-Triggered`)**: Tự động kích hoạt sớm khi `UnifiedDriftMonitor` báo trạng thái `RED` (với `cooldown=7d`).
- **Phạm vi tập trung (`GO` streams)**: Dồn tài nguyên GPU cho luồng `match2` (`m1_match2`, `m2_match2`, `m3_match2`) và danh mục `PF_MB_*` (`PF_MB_pa3`, `PF_MB_x2`, `PF_MB_x7`); dừng đốt GPU cho nhánh 2D `top2`.

### Nguyên tắc bất di bất dịch (Payload Guardrail)
> **CẢNH BÁO**: Tuyệt đối không upload file `.jsonl` (OOS Audit), file `.db` hoặc file $> 50\text{MB}$ từ `models_champion/` lên Kaggle (`BAD_CHAMP = 0`). Payload zip (`dinhso_core.zip`) phải đạt mục tiêu **$< 50\text{MB}$** (và tuyệt đối **$< 500\text{MB}$** hard cap của CGH) để tránh lỗi Kaggle `HTTP 408` hoặc `REJECTED`.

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
   *Yêu cầu*: Kích thước file zip mục tiêu $< 50.0\text{MB}$ (`< 500.0\text{MB}` hard cap, `0` file `.jsonl`/`.db`/`>50MB`).
2. **Kích hoạt lệnh Dispatch qua API** (`selected_models` phải khác rỗng, mọi model thuộc `TRAINER_SCRIPT_MAP`):
   ```bash
   curl -X POST http://localhost:8888/api/pipeline/train_cloud \
        -H "Content-Type: application/json" \
        -d '{"n_trials": 300, "timeout_seconds": 10800, "selected_models": ["m1_match2", "m2_match2", "m3_match2"], "promotion_mode": "review"}'
   ```
3. **Theo dõi tiến trình Shards & Mở khóa khẩn cấp**:
   - Truy cập `http://localhost:8888/api/pipeline/cloud_status` và `http://localhost:8888/api/pipeline/cloud_shards_detail`.
   - Nếu khóa dispatch bị treo (khi không còn job thực chạy), dùng `POST http://localhost:8888/api/cloud-train/reset-lock` (hoặc nút **Reset Cloud Lock** trên UI).
   - Khi hoàn tất, hệ thống tải các artifact (`.json`, `.joblib`, `.pkl`) vào `models_staging/` để kiểm toán Stage 3/4 trước khi vào `models_champion/`.

---

## 5. Quy Trình Ứng Phó Sự Cố & Rollback (Incident Response)

### Kịch bản 1: Kích hoạt Dynamic Circuit Breaker (`B3`) hoặc Drift `RED`
* **Dấu hiệu**: Drawdown 20 ngày (`'LOSE'` trong `table_model_signals`) chạm mốc $10\%, 20\%$ hoặc $30\%$; hoặc `UnifiedDriftMonitor` kích hoạt `RED` (`0x` `NO_TRADE`).
* **Hành động**:
  1. Kiểm tra log tại `audit_log/circuit_breaker_events.jsonl` và trạng thái tại `GET http://localhost:8888/api/system/defenses`.
  2. Xác định nguyên nhân (Regime Shift trên `B1_RegimeRadar` hoặc suy thoái Drift).
  3. Chỉ thực hiện Reset Circuit Breaker khi đã kiểm toán và thị trường ổn định trở lại:
     ```bash
     curl -X POST http://localhost:8888/api/defenses/b3/reset
     ```

### Kịch bản 2: Rollback phiên bản khẩn cấp
* **Thao tác nhanh**:
  1. Dừng engine:
     ```bash
     curl -X POST http://localhost:8888/api/pipeline/stop
     ```
  2. Khôi phục từ bản sao lưu sạch tạo bởi `/release`:
     ```powershell
     Expand-Archive -Path releases/backups/v2.18.0-pre-release.zip -DestinationPath . -Force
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
