# 🔍 BÁO CÁO PHÂN TÍCH GAP GIỮA BACKEND & FRONTEND (DESTINYQUANT SYSTEM)

> **Metadata:**
> - **Chuyên đề:** Deep Analysis — Full-Stack API, Routing, Data Schema, and State Synchronization Audit.
> - **Tác giả:** ABI Council / Full-Stack Architecture Team.
> - **Ngày lập:** 2026-08-15.
> - **Tệp nguồn điều tra:**
>   - **Backend:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py), [`src/telegram_bot/router.py`](file:///e:/GrowMindset/Dinh%20so/src/telegram_bot/router.py), [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py).
>   - **Frontend:** [`src/frontend_app/src/services/api.js`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/services/api.js), [`src/frontend_app/src/App.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/App.jsx), [`src/frontend_app/src/components/*`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components).

---

## Executive Summary (Tóm Tắt Dành Cho Hội Đồng)

Hội đồng đã tiến hành rà soát chéo **100% các Endpoint của Backend FastAPI (31 Routes)** với toàn bộ **14 Component và API Service của Frontend React/Vite**.

Kết quả tổng quan:
- **Tỷ lệ kết nối thành công:** **84%** (26/31 routes hoạt động trơn tru).
- **Phát hiện 1 Lỗ hổng Trọng yếu (Critical Routing Conflict)**: Trùng định nghĩa Route `/api/pipeline/cloud_status` gây ghi đè logic trạng thái Shard của Kaggle Cloud Train.
- **Phát hiện 4 Lỗ hổng Trung bình & Nhỏ (Minor Gaps & Schema Misalignment)**:
  1. Trùng lặp & sai lệch schema cấu hình AutoTrain giữa `StreamManager.jsx` và `AutoTrainManager.jsx`.
  2. Component `VltkDashboard.jsx` gọi trực tiếp `axios.get` thay vì qua `services/api.js`.
  3. Thiếu nút kích hoạt `POST /api/defenses/b3/reset` trên giao diện `DefensiveGuards.jsx`.
  4. Danh mục Stream trong `StreamManager.jsx` chưa cập nhật các stream mới (`combo2`, `combo3`, `top3`).

---

## 📊 1. BẢNG MA TRẬN ĐỐI CHIẾU ENDPOINT BACKEND VS FRONTEND

| STT | Endpoint | Method | Backend Handler | Frontend Caller | Trạng Thái | Đánh Giá & Ghi Chú |
|:---:|---|:---:|---|---|:---:|---|
| **1** | `/api/confidence-status` | GET | `get_confidence_status` | `Overview.jsx` via `api.js` | 🟢 **SYNC** | **Sprint 47 Task 5**: Giám sát P_abs và cảnh báo Agent PASS. |
| **2** | `/api/stream/dashboard` | GET (SSE) | `stream_dashboard` | `App.jsx` (EventSource) | 🟢 **SYNC** | Stream thời gian thực 30s + đẩy tín hiệu `confidence_gate`. |
| **3** | `/ws/logs` | WS | `websocket_logs` | `ConfigManager.jsx` | 🟢 **SYNC** | Live log streaming qua WebSocket. |
| **4** | `/api/predictions/latest` | GET | `get_latest_predictions` | `Overview.jsx` via `api.js` | 🟢 **SYNC** | Nạp dự báo mới nhất cho bảng Overview. |
| **5** | `/api/leaderboard` | GET | `get_leaderboard` | `Leaderboard.jsx`, `ChampionSelector.jsx` | 🟢 **SYNC** | Đọc `holdout_results.json` + tính pending numbers từ DB. |
| **6** | `/api/system/stats` | GET | `get_system_stats` | `Overview.jsx` via `api.js` | 🟢 **SYNC** | Cung cấp số liệu cho 4 thẻ StatCards trên Overview. |
| **7** | `/api/system/defenses` | GET | `get_system_defenses` | `Overview.jsx`, `DefensiveGuards.jsx` | 🟢 **SYNC** | Trạng thái B1 Regime, B2 Calibrator, B3 Circuit Breaker. |
| **8** | `/api/defenses/b3/reset` | POST | `reset_b3_defense` | **Chưa có UI button** | 🟡 **GAP** | Backend có hàm mở khóa B3 nhưng Frontend chưa có nút bấm. |
| **9** | `/api/allocator/status` | GET | `get_allocator_status` | `AllocatorWidget.jsx` via `api.js` | 🟢 **SYNC** | Trọng số phân bổ vốn Kelly và quyết định chốt. |
| **10** | `/api/agents/lifecycle` | GET | `get_agents_lifecycle` | `SwarmGraveyard.jsx` via `api.js` | 🟢 **SYNC** | Danh sách Agent Dead/Probation/Hibernate 7 ngày qua. |
| **11** | `/api/grading/daily` | GET | `get_daily_grades` | `Grading.jsx` via `api.js` | 🟢 **SYNC** | Chấm điểm kết quả theo ngày đã chọn. |
| **12** | `/api/grading/history` | GET | `get_grading_history` | `Overview.jsx` via `api.js` | 🟢 **SYNC** | Biểu đồ lịch sử PnL tích lũy. |
| **13** | `/api/grading/run` | POST | `trigger_grading` | `Grading.jsx` via `api.js` | 🟢 **SYNC** | Kích hoạt chấm điểm thủ công. |
| **14** | `/api/pipeline/cloud_status` | GET | `get_cloud_status` (L1186) & `get_cloud_job_status` (L1979) | `AutoTrainManager.jsx` via `api.js` | 🔴 **CRITICAL GAP** | **Route bị ghi đè!** Line 1979 đè mất logic tổng hợp 5 Shard của Line 1186. |
| **15** | `/api/pipeline/train_cloud` | POST | `trigger_cloud_training` | `AutoTrainManager.jsx` via `api.js` | 🟢 **SYNC** | Đẩy payload và tạo job lên Cloud GPU Hub. |
| **16** | `/api/pipeline/train` | POST | `trigger_training` | `StreamManager.jsx`, `AutoTrainManager.jsx` | 🟢 **SYNC** | Kích hoạt Local Train. |
| **17** | `/api/pipeline/status` | GET | `get_pipeline_status` | `StreamManager.jsx` via `api.js` | 🟢 **SYNC** | Trạng thái trainer đang chạy. |
| **18** | `/api/pipeline/trigger` | POST | `trigger_pipeline` | `StreamManager.jsx` via `api.js` | 🟢 **SYNC** | Nút bấm "Chạy Suy Luận Ngay". |
| **19** | `/api/pipeline/stop` | POST | `stop_pipeline` | `StreamManager.jsx`, `AutoTrainManager.jsx` | 🟢 **SYNC** | Dừng tiến trình train. |
| **20** | `/api/pipeline/scrape` | POST | `trigger_scraping` | `StreamManager.jsx` via `api.js` | 🟢 **SYNC** | Kích hoạt scraper cào dữ liệu kết quả mới nhất. |
| **21** | `/api/settings/autotrain` | GET, POST | `get_autotrain_config`, `save_autotrain_config` | `AutoTrainManager.jsx`, `StreamManager.jsx` | 🟡 **GAP** | `StreamManager.jsx` gửi sai format flat thay vì nested `full_train`. |
| **22** | `/api/settings/schedule` | GET, POST | `get_schedule_settings`, `save_schedule_settings` | `ConfigManager.jsx` via `api.js` | 🟢 **SYNC** | Cài đặt giờ chạy pipeline tự động. |
| **23** | `/api/settings/cron` | POST | `save_cron_settings` | `ConfigManager.jsx` via `api.js` | 🟢 **SYNC** | Cài đặt cấu hình crontab. |
| **24** | `/api/settings/payout` | GET, POST | `get_payout_settings`, `save_payout_settings` | `ConfigManager.jsx` via `api.js` | 🟢 **SYNC** | Cài đặt tỷ lệ trả thưởng 3 miền (MB/MT/MN). |
| **25** | `/api/bot/config` | GET, POST | `get_bot_config`, `save_bot_config` | `ConfigManager.jsx` via `api.js` | 🟢 **SYNC** | Token và Chat IDs Telegram. |
| **26** | `/api/bot/test` | POST | `test_bot` | `ConfigManager.jsx` via `api.js` | 🟢 **SYNC** | Gửi tin nhắn test Telegram. |
| **27** | `/api/vltk/signals` | GET | `get_vltk_signals` | `VltkDashboard.jsx` (direct axios) | 🟡 **GAP** | Gọi trực tiếp `axios.get` thay vì `api.js`. |
| **28** | `/api/vltk/consensus` | GET | `get_vltk_consensus` | **Chưa có UI component** | ⚪ **UNUSED** | Endpoint backend tồn tại nhưng không có trang nào hiển thị. |
| **29** | `/api/health` | GET | `health_check` | DevOps monitoring | 🟢 **OK** | Endpoint kiểm tra sức khỏe hệ thống. |
| **30** | `/api/status` | GET | `get_system_status` | DevOps monitoring | 🟢 **OK** | Endpoint trạng thái tài nguyên RAM/CPU. |
| **31** | `/api/dinhso/training-callback` | POST | `cgh_training_callback` | Kaggle / Cloud GPU Hub Webhook | 🟢 **OK** | Nhận kết quả train từ Cloud qua chữ ký HMAC. |

---

## 🔬 2. CHI TIẾT CÁC GAPS & GIẢI PHÁP KHẮC PHỤC

### 🔴 GAP-1 (CRITICAL): Trùng Lặp & Ghi Đè Route `/api/pipeline/cloud_status`
* **Vị trí lỗi:**
  - Định nghĩa 1 (Đầy đủ 5 Shard): [`src/dinhso_engine.py#L1186`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L1186)
  - Định nghĩa 2 (Lỗi ghi đè ở cuối file): [`src/dinhso_engine.py#L1979`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L1979)
* **Hậu quả:**
  - Trong FastAPI, hàm định nghĩa sau (L1979) sẽ **đè bẹp** hàm trước (L1186).
  - Hàm L1979 đọc từ biến memory `_cloud_job_state` (vốn rỗng sau khi server khởi động lại), trả về `{"status": "idle", "job_id": None}`.
  - Khiến `AutoTrainManager.jsx` không thể hiển thị tiến trình 5 Shard GPU của Kaggle (Shard 1..5, Epochs, Loss, PnL).
* **Giải pháp:** Xóa bỏ khối duplicate `get_cloud_job_status` ở Line 1979, giữ lại duy nhất hàm tổng hợp `get_cloud_status` ở Line 1186.

---

### 🟡 GAP-2: Lệch Chuẩn Schema Cấu Hình AutoTrain Trong `StreamManager.jsx`
* **Vị trí lỗi:** [`src/frontend_app/src/components/StreamManager.jsx#L82-L86`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/StreamManager.jsx#L82-L86)
* **Cơ chế lỗi:**
  - `StreamManager.jsx` gửi payload dạng cũ: `{ start_hour: 0, end_hour: 4, models: [...] }`.
  - Backend `save_autotrain_config` yêu cầu schema Pydantic v3.0: `{ full_train: {...}, background_train: {...}, models: [...] }`.
  - Dẫn đến khi bấm lưu ở tab StreamManager, cấu hình giờ chạy không cập nhật vào `full_train`.
* **Giải pháp:** Đồng bộ `StreamManager.jsx` dùng chung schema với `AutoTrainManager.jsx` hoặc chuyển việc quản lý lịch train hoàn toàn sang `AutoTrainManager.jsx`.

---

### 🟡 GAP-3: `VltkDashboard.jsx` Bypass Centralized API Client
* **Vị trí lỗi:** [`src/frontend_app/src/components/VltkDashboard.jsx#L17`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/VltkDashboard.jsx#L17)
* **Cơ chế lỗi:**
  - Thay vì dùng `import { getVltkSignals } from '../services/api'`, file này tự import `axios` và gọi cứng `axios.get('/api/vltk/signals')`.
  - Làm mất tính thống nhất về cấu hình BaseURL, Interceptor và Error Handling tập trung.
* **Giải pháp:** Thêm `getVltkSignals = () => api.get('/vltk/signals')` vào `services/api.js` và refactor `VltkDashboard.jsx`.

---

### 🟡 GAP-4: Thiếu Thao Tác Reset B3 Circuit Breaker Trên Giao Diện
* **Vị trí:** [`src/dinhso_engine.py#L1746`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L1746) vs [`DefensiveGuards.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/DefensiveGuards.jsx)
* **Cơ chế:**
  - Backend hỗ trợ `POST /api/defenses/b3/reset` để mở khóa hệ thống sau khi bị ngắt khẩn cấp do dị thường (Anomaly Score cao).
  - Nhưng trên tab `DefensiveGuards.jsx` chỉ có chế độ xem (View-only), không có nút "Reset B3 Circuit Breaker" khi trạng thái chuyển sang màu đỏ (Lockdown).
* **Giải pháp:** Bổ sung nút "Mở Khóa B3" trên `DefensiveGuards.jsx` kích hoạt `POST /api/defenses/b3/reset`.

---

### 🟡 GAP-5: Đồng Bộ Danh Mục Stream Mới (Combo2/3, Top3) Vào `StreamManager.jsx`
* **Vị trí:** [`src/frontend_app/src/components/StreamManager.jsx#L5-L15`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/StreamManager.jsx#L5-L15)
* **Cơ chế:**
  - Mảng `initialStreams` trong `StreamManager.jsx` còn thiếu các stream cốt lõi của Sprint 47 như `m1_combo2`, `m2_combo2`, `m3_combo2`, `m1_top3`, `m2_top3`, `m3_top3`.
* **Giải pháp:** Bổ sung đầy đủ 18 streams chuẩn hóa theo đúng danh mục của `AutoTrainManager.jsx`.

---

## 🗺️ 3. LỘ TRÌNH KHẮC PHỤC (ACTIONABLE REPAIR PLAN)

```
[1. Xóa Duplicate Route] ────► Loại bỏ /api/pipeline/cloud_status thừa ở L1979 của dinhso_engine.py
           │
[2. Chuẩn Hóa API Client] ───► Bổ sung getVltkSignals, resetB3Defense vào services/api.js
           │
[3. Refactor VltkDashboard] ──► Dùng getVltkSignals() qua API client tập trung
           │
[4. Thêm Nút Reset B3] ──────► Bổ sung Action Button "Reset Circuit Breaker" trên DefensiveGuards.jsx
           │
[5. Cập Nhật Streams Map] ───► Đồng bộ danh mục 18 core streams vào StreamManager.jsx
```

---
*Tài liệu được lưu trữ chính thức tại: [`docs/analysis/features/backend-frontend-gap-analysis.md`](file:///e:/GrowMindset/Dinh%20so/docs/analysis/features/backend-frontend-gap-analysis.md)*
