---
title: Operational Playbook & Standard Operating Procedures
description: Cẩm nang vận hành chuẩn (SOP) cho hệ thống định lượng Định Số v2.9.0
tags: [sop, operations, playbook, runbook, maintenance]
---

# 📖 Operational Playbook & Standard Operating Procedures (SOP v2.9.0)

> **Mục tiêu:** Chuẩn hóa quy trình vận hành hàng ngày, chu kỳ hàng tháng, điều phối Cloud MLOps và ứng phó sự cố cho hệ thống Định Số.

---

## 1. Chu Kỳ Vận Hành Hàng Ngày (Daily Operations — Lean Ops v3.0)

```mermaid
sequenceDiagram
    autonumber
    participant Engine as DinhSo Engine (FastAPI)
    participant Scraper as Sequence Scraper
    participant DB as SQLite dinhso.db
    participant Inference as Model Inference Runner
    participant Tele as Telegram Notifier

    Note over Engine: 18:35 — GIAI ĐOẠN 1: THU THẬP DỮ LIỆU
    Engine->>Scraper: Kích hoạt cào kết quả ngày hôm nay
    Scraper->>DB: Lưu DailyDraw & Invalidate Parquet Feature Cache

    Note over Engine: 18:40 — GIAI ĐOẠN 2: CHẤM ĐIỂM THỰC TẾ (GRADING)
    Engine->>DB: Đối chiếu tín hiệu hôm qua với kết quả thực tế
    Engine->>DB: Tính toán Actual PnL, WinRate, cập nhật bảng ModelSignal

    Note over Engine: 18:50 — GIAI ĐOẠN 3: SUY LUẬN MÔ HÌNH (INFERENCE)
    Engine->>Inference: Trích xuất 16-D Market Regime Vector tại T-1
    Inference->>Inference: DynamicSizingController xác định K_T (Alpha / Defensive / Pass)
    Inference->>Inference: Nạp 15 Champion Models (M1, M2, M3, M8, Allocator)
    Inference->>DB: Lưu các bộ số khuyến nghị hôm nay

    Note over Engine: 19:00 — GIAI ĐOẠN 4: PHÁT LỆNH & TELEGRAM
    Engine->>Tele: Gửi báo cáo định lượng qua Telegram Bot
```

---

## 2. Chu Kỳ Trượt Phân Vùng Hàng Tháng (Monthly Vault Rotation SOP)

### 2.1. Thời điểm thực thi
* **Lịch trình:** Ngày 01 hàng tháng lúc **00:00 AM**.
* **Lệnh kích hoạt:**
  ```powershell
  python -c "from src.data.vault_rotator import run_monthly_rotation; run_monthly_rotation()"
  ```

### 2.2. Chuỗi 6 bước bất biến (The 6-Step Invariant Sequence)

| Bước | Tên Giai Đoạn | Hành Động Kỹ Thuật | Tiêu Chuẩn Gate (Stop if Fail) |
|---|---|---|---|
| **1** | `MANIFEST_SHIFT` | Mở khóa 1 tháng Active mới, đẩy Vault tiến 1 block (120d). | `test_partition_manifest_calendar_continuity` exit 0 |
| **2** | `PCA_REFIT` | Tái khớp không gian ẩn 4D PCA và lưu `cache/regime_pca/pca_YYYYMM.pkl`. | File snapshot tồn tại, n_components = 4 |
| **3** | `RETRAIN_M1_M2_M3` | Huấn luyện lại các luồng cơ sở trên tập Active Pool mới. | `verify_post_cpcv_retrain.py` exit 0 |
| **4** | `RETRAIN_M8` | Huấn luyện lại M8 Consensus Swarm Ranker. | Out-Of-Sample AUC $> 0.52$ |
| **5** | `RETRAIN_ALLOCATOR` | Huấn luyện lại A_Allocator MultiOutputRegressor. | `verify_post_cpcv_retrain.py --check-p-abs` exit 0 |
| **6** | `CIO_ADVISORY` | Cập nhật CIO Confidence Advisor toàn hệ thống. | `today_confidence_status.json` được làm mới |

---

## 3. Quy Trình Cloud Train MLOps (Hub & Kaggle GPU SOP)

### 3.1. Đóng gói an toàn (Pre-Flight Payload Guard)
Trước khi gửi dữ liệu lên Cloud, bắt buộc kiểm tra dung lượng:
```powershell
# Xác nhận payload < 50MB
Get-ChildItem -Path export_to_kaggle -File | Select-Object Name, Length
```
* **Tuyệt đối cấm:** Upload file `*.jsonl` (OOS Audit), `*.db` (Optuna database), hoặc bất kỳ file nào $> 50\text{MB}$.

### 3.2. Kích hoạt Cloud Train
```powershell
python -c "from src.mlops.hub_client import submit_ml_job; submit_ml_job(n_trials=1000, project_name='Dinh_SO')"
```

### 3.3. Tự động thăng hạng Champion (Promotion Pipeline)
* Khi Webhook báo về hoàn tất:
  1. Tải `artifact.zip` về thư mục `models/cloud_artifacts/`.
  2. Chạy `src/quality_gate.py` đánh giá ứng viên:
     * $10Y \text{ PnL} > \text{Current Champion PnL}$.
     * Pass Two-Tier Soft-Gate trên tập Vault 120 ngày.
  3. Ghi đè file model `.joblib` và `_threshold.json` vào `models_champion/`.

---

## 4. Ứng Phó Sự Cố & Kế Hoạch Dự Phòng (Incident Response & Rollback SOP)

### 4.1. Sự cố B3 Circuit Breaker Trip (Thị trường biến động dị thường)
* **Hiện tượng:** B3 phát hiện dị thường phân phối tần suất, exit code 3 $\to$ ngắt giao dịch khẩn cấp.
* **Xử lý:**
  1. Kiểm tra nguyên nhân qua `system_state.json`.
  2. Sau khi thị trường ổn định, gửi lệnh Reset qua API:
     ```powershell
     curl -X POST http://127.0.0.1:8000/api/defenses/b3/reset -H "Content-Type: application/json" -d '{"reason": "Recovered"}'
     ```

### 4.2. Rollback Model Champion
* Nếu Champion mới phát sinh chuỗi thua bất thường trong Live Trade:
  1. Nạp lại backup Champion từ `cache/evolution_cemetery.jsonl` hoặc `models_champion/backup/`.
  2. Cập nhật `cache/regime_pca/` trỏ về file `pca_YYYYMM.pkl` của tháng trước.
  3. Khởi động lại `dinhso_engine.py`.
