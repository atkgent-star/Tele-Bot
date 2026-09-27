---
title: System API Reference - Định Số Quant ML Engine
description: Toàn bộ đặc tả kỹ thuật REST API và Real-time Stream của Định Số Quant ML Engine
keywords: [api-reference, fastapi, sse, mlops, autotrain, leaderboard, capital-allocation]
robots: index, follow
---

# 🔌 Tài Liệu Tham Chiếu API Hệ Thống (System API Reference)

> **Metadata**:
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Phiên Bản**: v2.12.1
> - **Framework**: FastAPI (AsyncIO ASGI), WebSockets, SSE
> - **Cổng Mặc Định**: `http://localhost:8000` (hoặc cấu hình qua biến môi trường)
> - **Xác Thực (Auth)**: Token-based hoặc Intranet Loopback

---

## 🧭 Mục Lục API

1. [Bảng Xếp Hạng & Tín Hiệu Dự Báo (Leaderboard & Signals)](#1-bảng-xếp-hạng--tín-hiệu-dự-báo)
2. [Vòng Lặp MLOps Tự Trị & Quản Trị Gen (Closed-Loop MLOps)](#2-vòng-lặp-mlops-tự-trị--quản-trị-gen)
3. [Cloud GPU Hub & Quản Trị Huấn Luyện (Cloud Training)](#3-cloud-gpu-hub--quản-trị-huấn-luyện)
4. [Quản Trị Rủi Ro & Vệ Tinh Phòng Thủ (Defenses & Capital Allocation)](#4-quản-trị-rủi-ro--vệ-tinh-phòng-thủ)
5. [Cấu Hình Hệ Thống & Bộ Lập Lịch (Configuration & Scheduler)](#5-cấu-hình-hệ-thống--bộ-lập-lịch)
6. [Hệ Thống Chấm Điểm Thực Chiến (Grading & History)](#6-hệ-thống-chấm-điểm-thực-chiến)
7. [Telegram Bot & Thông Báo (Bot & Notifications)](#7-telegram-bot--thông-báo)

---

## 1. Bảng Xếp Hạng & Tín Hiệu Dự Báo

### `GET /api/leaderboard`
* **Mô Tả**: Lấy bảng xếp hạng các mô hình vô địch (Champions Leaderboard), bao gồm số liệu Holdout 10 năm, Out-of-Sample Vault, Sharpe Ratio, Deflated Sharpe Ratio (DSR), Max Drawdown và phán quyết giao dịch hôm nay (`today_status`).
* **Query Parameters**:
  - `include_reserve` (bool, optional, default: `false`): Bao gồm các mô hình dự bị (Reserve Models).
* **Chú Ý Đơn Vị (Unit Convention — ADR-007)**: Toàn bộ giá trị tài chính trong response đều là **VNĐ nguyên (integer)**. Frontend chia `/ 1_000_000` để hiển thị đơn vị triệu đồng.
* **Response `200 OK`**:
```json
{
  "champions": [
    {
      "name": "MB_m1_match2_win_114786",
      "stream": "m1_match2",
      "rank": 1,
      "pnl_vnd": 247000000,
      "vault_6m_pnl": 53000000,
      "win_rate": 0.425,
      "sharpe": 1.84,
      "dsr": 0.965,
      "max_dd_vnd": 14200000,
      "max_dd_pct": 14.2,
      "actual_capital_required": 5000000,
      "capital_turnover": 85000000,
      "prudex": 2.94,
      "today_status": "TRADE",
      "today_reason": "Confidence P >= P_abs",
      "is_active": true,
      "is_live_active": true,
      "live_trade_status": "ACTIVE",
      "latest_active_date": "2026-09-17",
      "live_trade_days": 28,
      "live_trade_count": 109
    }
  ],
  "summary": {
    "total_active": 14,
    "total_trading_today": 8
  }
}
```

**Mô Tả Các Fields Quan Trọng**:
| Field | Kiểu | Đơn Vị | Mô Tả |
|---|---|---|---|
| `pnl_vnd` | int | VNĐ | PnL OOS Holdout 10 năm |
| `vault_6m_pnl` | int / null | VNĐ | PnL 6 tháng Vault gần nhất. `null` nếu chưa có live data |
| `max_dd_vnd` | int | VNĐ | Max Drawdown tuyệt đối |
| `max_dd_pct` | float | % | Max Drawdown tính theo % bankroll |
| `actual_capital_required` | int | VNĐ | Vốn thực bỏ tối đa 1 phiên |
| `capital_turnover` | int | VNĐ | Tổng vốn luân chuyển |
| `prudex` | float | — | PnL / Vốn thực bỏ |
| `is_live_active` | bool | — | `True` nếu đã có live trade thực sự |
| `live_trade_status` | string | — | `ACTIVE` / `READY` / `NO_DATA` |
| `latest_active_date` | string / null | ISO date (UTC+7) | Ngày tín hiệu gần nhất trong DB |


### `GET /api/predictions/latest`
* **Mô Tả**: Trích xuất toàn bộ bộ số dự báo mới nhất cho ngày giao dịch hiện tại từ các chuyên gia AI.
* **Response `200 OK`**:
```json
{
  "date": "2026-09-06",
  "predictions": {
    "m1_match2": ["18", "52", "64"],
    "m2_combo2": [["18", "52"], ["52", "64"]]
  },
  "status": "READY"
}
```

### `GET /api/confidence-status`
* **Mô Tả**: Cung cấp trạng thái cổng tự tin ($P_{\text{abs}}$) của từng phân hệ, đảm bảo an toàn vốn. Nếu $P_{\max} < P_{\text{abs}}$, phân hệ sẽ kích hoạt trạng thái Đứng ngoài (`NO_TRADE`).
* **Response `200 OK`**:
```json
{
  "timestamp": "2026-09-06T14:30:00",
  "streams": {
    "m1_match2": { "p_abs": 0.2000, "p_max": 0.2845, "action": "TRADE" },
    "m2_combo2": { "p_abs": 0.2000, "p_max": 0.1420, "action": "NO_TRADE", "reason": "P_max < P_abs" }
  }
}
```

### `GET /api/stream/dashboard`
* **Mô Tả**: Kênh truyền tải thời gian thực bằng công nghệ **Server-Sent Events (SSE)**, cung cấp thông tin cập nhật trạng thái tiến trình huấn luyện, tài nguyên CPU/RAM, và tín hiệu giao dịch cho Frontend React.
* **Headers**: `Content-Type: text/event-stream`

---

## 2. Vòng Lặp MLOps Tự Trị & Quản Trị Gen

### `POST /api/pipeline/promote-candidate`
* **Mô Tả**: Thăng hạng một mô hình từ thư mục Staging thành Champion chính thức trong `models_champion/`. Tự động kiểm tra trùng lặp Gene (Deduplication Gate) và cách ly nếu không đạt tiêu chuẩn.
* **Request Body**:
```json
{
  "candidate_name": "MB_m2_match2_candidate_4821",
  "stream": "m2_match2",
  "force": false
}
```
* **Response Status**:
  - `200 OK`: Thăng hạng thành công.
  - `409 Conflict`: Trùng lặp cặp `(stream, thr_pct)` với Champion hiện hành.
  - `422 Unprocessable Entity`: Vi phạm Two-Tier Hard Gate (DSR < 0.95 hoặc PnL <= 0).

### `POST /api/pipeline/harvest-now`
* **Mô Tả**: Kích hoạt khẩn cấp tiến trình quét và gặt các bộ gen có triển vọng từ Optuna DB, thư mục Shard và Staging.
* **Response `200 OK`**:
```json
{
  "status": "SUCCESS",
  "harvested_count": 5,
  "details": ["Harvested 2 candidates from Shard 1", "Harvested 3 candidates from Local DB"]
}
```

### `POST /api/pipeline/evaluate-reality-gap`
* **Mô Tả**: So sánh đối chiếu hiệu suất Out-of-Sample (OOS) với kết quả Live Trading thực tế để phát hiện sớm hiện tượng suy thoái mô hình (Model Degradation / Reality Gap).
* **Response `200 OK`**:
```json
{
  "evaluation_date": "2026-09-06",
  "divergence_index": 0.082,
  "quarantine_recommended": false
}
```

### `POST /api/pipeline/run-autonomous-cycle`
* **Mô Tả**: Khởi động 1 chu kỳ hoàn chỉnh của cỗ máy MLOps tự trị: Quét Gene $\rightarrow$ Khảo thí Holdout $\rightarrow$ Sát hạch Two-Tier Gate $\rightarrow$ Thăng hạng hoặc Chôn cất vào Cemetery.

---

## 3. Cloud GPU Hub & Quản Trị Huấn Luyện

### `POST /api/pipeline/train_cloud`
* **Mô Tả**: Đóng gói mã nguồn lõi (`dinhso_core.zip`) tuân thủ nghiêm ngặt **Payload Guardrail (< 50MB)** và gửi yêu cầu huấn luyện lên Cloud GPU Hub (Kaggle Multi-Shard).
* **Request Body**:
```json
{
  "n_trials": 500,
  "timeout_hours": 10.5,
  "selected_models": ["m1_match2", "m2_combo2", "a_allocator"]
}
```
* **Response `200 OK`**:
```json
{
  "master_job_id": "master_20260906_143000_wfo_v1",
  "shards": ["shard_1", "shard_2", "shard_3", "shard_4", "shard_5"],
  "payload_size_mb": 46.85
}
```

### `GET /api/pipeline/cloud_status`
* **Mô Tả**: Truy vấn trạng thái tiến trình chạy trên Cloud của toàn bộ các Shards.
* **Response `200 OK`**:
```json
{
  "master_job_id": "master_20260906_143000_wfo_v1",
  "status": "RUNNING",
  "shards": {
    "shard_1": "COMPLETED",
    "shard_2": "RUNNING",
    "shard_3": "RUNNING",
    "shard_4": "PENDING",
    "shard_5": "PENDING"
  }
}
```

### `POST /api/dinhso/training-callback`
* **Mô Tả**: Webhook tiếp nhận tín hiệu từ Cloud GPU Hub khi các Shard huấn luyện xong, tự động kích hoạt tải xuống artifacts và giải nén an toàn.

---

## 4. Quản Trị Rủi Ro & Vệ Tinh Phòng Thủ

### `GET /api/allocator/status`
* **Mô Tả**: Lấy kết quả phán quyết danh mục phân bổ vốn của **A_Allocator 2.0**, bao gồm ma trận đồng thuận 100 số, mức đòn bẩy động và trần vốn an toàn.
* **Response `200 OK`**:
```json
{
  "stance": {
    "mode": "SNIPER_OVERDRIVE",
    "effective_exposure": 0.15,
    "max_exposure_cap": 0.15
  },
  "total_portfolio_cost": 1500000.0,
  "targets": {
    "match2": { "allocated_cost": 600000.0, "picks": ["18", "52"] },
    "combo2": { "allocated_cost": 450000.0, "combos": [["18", "52"]] }
  }
}
```

### `GET /api/system/defenses`
* **Mô Tả**: Kiểm tra trạng thái sức khỏe của 3 tuyến phòng thủ:
  - **B1 Regime Radar**: Nhận diện trạng thái biến động thị trường.
  - **B2 Calibrator**: Nắn chỉnh độ lệch xác suất (Platt Scaling).
  - **B3 Circuit Breaker**: Đo đạc độ lệch phân phối KL-Divergence.
* **Response `200 OK`**:
```json
{
  "regime": "NORMAL",
  "calibration_active": true,
  "circuit_breaker": {
    "status": "ARMED",
    "is_triggered": false,
    "drawdown_20d_pct": 4.2
  }
}
```

### `POST /api/defenses/b3/reset`
* **Mô Tả**: Đặt lại trạng thái Circuit Breaker về bình thường sau khi quản trị viên đã kiểm toán và phê duyệt an toàn.

---

## 5. Cấu Hình Hệ Thống & Bộ Lập Lịch

### `GET /api/autotrain/config` & `POST /api/autotrain/config`
* **Mô Tả**: Lấy và cập nhật file cấu hình huấn luyện Round-Robin nội bộ (`autotrain_config.json`), quản lý số lượng luồng CPU và danh mục mô hình huấn luyện xoay vòng.

### `GET /api/settings/trade-champions` & `POST /api/settings/trade-champions`
* **Mô Tả**: Quản lý danh sách các mô hình được phép phát lệnh thực chiến. Cho phép người dùng bật/tắt (Tick/Untick) từng mô hình linh hoạt qua giao diện.

### `GET /api/settings/payout` & `POST /api/settings/payout`
* **Mô Tả**: Quản lý ma trận trả thưởng (Payout Matrix) chuẩn Offline và Online, triệt tiêu việc hardcode tỷ lệ Allocate trong code.

---

## 6. Hệ Thống Chấm Điểm Thực Chiến

### `GET /api/grading/daily`
* **Mô Tả**: Lấy bảng kết quả chấm điểm đối soát giữa dự báo của AI và kết quả quay thực tế 27 giải mở thưởng.

### `POST /api/grading/run`
* **Mô Tả**: Kích hoạt quy trình tự động chấm điểm tức thì sau khi có kết quả quay thưởng mới từ SQLite (`daily_draws`).

---

## 7. Telegram Bot & Thông Báo

### `POST /api/bot/test`
* **Mô Tả**: Gửi tin nhắn thử nghiệm đến Telegram Channel quản trị để kiểm tra kết nối Webhook và Token.
* **Request Body**:
```json
{
  "message": "Kiểm tra kết nối hệ thống Định Số v2.12.1"
}
```

### `WS /ws/logs`
* **Mô Tả**: Kênh WebSocket truyền tải các bản ghi log trực tiếp từ file `dinhso_engine.log` lên màn hình Console của Web Dashboard.
