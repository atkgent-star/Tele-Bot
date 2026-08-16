---
title: API Reference & Network Contracts
description: Tài liệu tham chiếu chi tiết các API Endpoints và Network Contracts của hệ thống Định Số (v2.9.0)
tags: [api, fastapi, endpoints, contracts, webhook]
---

# 🌐 API Reference & Network Contracts: Định Số (DestinyQuant)

> **Phiên bản:** v2.9.0  
> **Backend Framework:** FastAPI (Async Python)  
> **Cổng mặc định:** `http://127.0.0.1:8000` (Backend API) · `http://127.0.0.1:8090` (Cloud GPU Hub)

---

## 1. Bảng Tổng Hợp Endpoints

| Phương Thức | Đường Dẫn (URI) | Mục Đích | Quyền Hạn |
|---|---|---|---|
| `GET` | `/api/confidence-status` | Lấy trạng thái điểm tin cậy và khuyến nghị CIO của 15 models | Public / Dashboard |
| `GET` | `/api/stream/dashboard` | SSE Stream đẩy real-time telemetry (CPU, RAM, Status, PnL) | Dashboard |
| `GET` | `/api/leaderboard` | Lấy danh sách Top Champions, PnL Khảo thí 10Y, Vault 120d | Public / UI |
| `GET` | `/api/grading/daily` | Lấy kết quả chấm điểm thực tế (Actual PnL) hôm nay | Dashboard |
| `GET` | `/api/autotrain/config` | Lấy cấu hình Auto-Train (v3.0 schema) | Dashboard |
| `POST` | `/api/autotrain/config` | Cập nhật cấu hình Auto-Train, CPU slider, model selection | Admin |
| `GET` | `/api/autotrain/status` | Lấy trạng thái các tiến trình Train đang chạy ngầm | Dashboard |
| `POST` | `/api/defenses/b3/reset` | Đặt lại trạng thái ngắt mạch B3 Circuit Breaker | Admin |
| `POST` | `/api/dinhso/training-callback` | Webhook nhận tín hiệu hoàn tất từ Kaggle / Cloud GPU Hub | System Webhook |
| `POST` | `/api/v1/jobs/submit` (Hub) | Gửi yêu cầu Cloud Train lên Cloud GPU Hub | Hub Client |
| `GET` | `/api/v1/jobs/{id}/status` (Hub) | Tra cứu trạng thái Shard trên Cloud GPU Hub | Hub Client |
| `GET` | `/api/v1/jobs/{id}/download-artifact` | Tải về file `artifact.zip` chứa model Champion mới | Hub Client |

---

## 2. Đặc Tả Chi Tiết Từng Endpoint

### 2.1. CIO Confidence Status API
* **Endpoint:** `GET /api/confidence-status`
* **Response Model:**
  ```json
  {
    "status": "success",
    "updated_at": "2026-08-16T23:20:00",
    "streams": {
      "m1_match2": {
        "confidence": 0.65,
        "p_abs": 0.48,
        "status": "HEALTHY",
        "action": "ALLOCATE",
        "sizing_mode": "CONCENTRATED_ALPHA",
        "k_recommended": 2
      },
      "m2_combo2": {
        "confidence": 0.58,
        "p_abs": 0.52,
        "status": "HEALTHY",
        "action": "ALLOCATE",
        "sizing_mode": "DEFENSIVE_SHIELD",
        "k_recommended": 4
      }
    },
    "market_regime": {
      "wasserstein_w1": 0.0412,
      "entropy_h": 0.9850,
      "state": "MILD_DRIFT"
    }
  }
  ```

---

### 2.2. Real-Time Dashboard Server-Sent Events (SSE)
* **Endpoint:** `GET /api/stream/dashboard`
* **Content-Type:** `text/event-stream`
* **Cơ chế:** Đẩy payload mỗi 30 giây mà không làm reset trạng thái cuộn của người dùng (Silent Sync):
  ```
  event: telemetry
  data: {"cpu_usage": 24.5, "ram_mb": 1840, "active_jobs": 0, "b3_status": "NORMAL"}

  event: pnl_update
  data: {"today_pnl": 53000, "total_live_pnl": 1250000, "win_rate": 0.289}
  ```

---

### 2.3. B3 Circuit Breaker Reset API
* **Endpoint:** `POST /api/defenses/b3/reset`
* **Request Body:**
  ```json
  {
    "reason": "Thị trường đã qua đợt thiên nga đen, nối lại giao dịch bình thường",
    "operator": "CIO Agent"
  }
  ```
* **Response:**
  ```json
  {
    "success": true,
    "message": "B3 Circuit Breaker reset thành công. Trạng thái: NORMAL",
    "timestamp": "2026-08-17T00:20:00"
  }
  ```

---

### 2.4. Cloud GPU Hub Webhook Callback
* **Endpoint:** `POST /api/dinhso/training-callback`
* **Header bắt buộc:** `X-Hub-Signature: sha256=...` (HMAC verification)
* **Request Body:**
  ```json
  {
    "master_job_id": "master_20260816_165332_xgboost_optuna_wfo_v1",
    "job_id": "job_20260816_165332_xgboost_optuna_wfo_v1_f3a7_shard1",
    "status": "COMPLETED",
    "account": "atkser",
    "completed_trials": 1000,
    "has_new_champion": true,
    "best_holdout_pnl": 1850000
  }
  ```
* **Xử lý nội bộ:** Tự động kích hoạt `download_and_promote(job_id)`, thẩm định qua Quality Gate, copy file vào `models_champion/` và gửi báo cáo Telegram.
