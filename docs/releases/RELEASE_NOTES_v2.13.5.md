# Release Notes — DestinyQuant v2.13.5

> **Metadata**
> - **Phiên bản:** `v2.13.5`
> - **Ngày phát hành:** 2026-10-07
> - **Trạng thái:** STABLE / PRODUCTION-READY
> - **Loại release:** Patch / Minor Architectural Extension (Sprint 59 Portfolio Champions)
> - **Kiểm định:** QA Pro v4.0 (10/10 Layers Passed) · 32 Regression Tests Passed (100%)
> - **Tài liệu liên quan:** [sprint57-pa-portfolio-champion-plan.md](../stories/sprint57-pa-portfolio-champion-plan.md) · [qa-pro-sprint59.md](../reports/qa-pro-sprint59.md) · [requirement-contract-sprint59-portfolio.json](../planning/requirement-contract-sprint59-portfolio.json)

---

## 🌟 Điểm Nổi Bật Của Bản Phát Hành (Key Highlights)

Phiên bản `v2.13.5` chính thức hoàn thiện và đưa vào vận hành **Kiến trúc Danh mục Đầu tư Đa Tài Sản (Portfolio Champions Architecture)** được phát triển trong Sprint 59. Thay vì chỉ Allocate từng model đơn lẻ, hệ thống giờ đây có khả năng kết hợp đa tầng 3 phương án phối hợp chiến lược thành các ứng viên Champion hoàn chỉnh có định danh, hash và quản trị rủi ro độc lập.

---

## 🚀 Các Tính Năng Mới (New Features)

### 1. Bộ Ba Portfolio Champions (`PF_MB_x7`, `PF_MB_x2`, `PF_MB_pa3`)
* **PF_MB_x7 (Multi-Vote $\ge 2$):** Lọc đồng thuận khắt khe từ 3 bộ não độc lập (M1, M2, M3 CB2). Đạt tỷ lệ ROI 5.874% trên cửa sổ kiểm toán 738 ngày OOS với Max Drawdown chỉ 1.356.000đ.
* **PF_MB_x2 (Triple Brain Union):** Đa dạng hóa danh mục theo phép hợp Union Top-2 của 3 model, áp dụng cơ chế Base Stake 3 HĐ + Consensus Boost +2 HĐ/phiếu đồng thuận. Đạt Hit Rate vượt trội 89.0%.
* **PF_MB_pa3 (Baseline Benchmark):** Danh mục chuẩn đối chiếu theo tỷ lệ truyền thống của M1 & M2.

### 2. Động Cơ Thuần Hàm Portfolio Spec ([portfolio_spec.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_spec.py))
* Thiết kế thuần hàm (pure functional, không phụ thuộc I/O).
* Đạt chuẩn **100% Parity** với kết quả mô phỏng gốc trên 738 ngày kiểm toán (2024-08-24 -> 2026-09-08).

### 3. Động Cơ Chụp Ảnh Xác Suất Hàng Ngày ([component_snapshot.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/component_snapshot.py))
* Tự động lưu trữ danh sách Top-K số và xác suất đã qua bộ lọc Gene của từng component champion vào `cache/portfolio/snapshots/{date}.json`.
* Khắc phục triệt để tình trạng mất mát proba và sai lệch Top-K khi replay dữ liệu từ cơ sở dữ liệu live.

### 4. Trung Tâm Kiểm Toán 8 Chặng Danh Mục ([portfolio_auditor.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_auditor.py))
* Tích hợp quy trình kiểm toán khép kín:
  1. **Harvest:** Thu nhận candidate manifest từ `models_staging/`.
  2. **Staging:** Kiểm tra tính toàn vẹn của tất cả component con và chứng chỉ `production_safe`.
  3. **Reality Gap Dual-Window:** Kiểm toán trên 2 cửa sổ độc lập (OOS 90 ngày và Forward Window).
  4. **Eight Metrics:** Đo lường 8 chỉ số tài chính chuẩn định chế.
  5. **Sensitivity Grid 3x3x3:** Kiểm tra tính bền vững của tham số qua 27 ô kịch bản.
  6. **Telegram Digest:** Phát sinh báo cáo tổng hợp.
  7. **Promotion Gate:** Chốt chặn kép bằng Deflated Sharpe Ratio (DSR $\ge 0.95$) và Benchmark Gate vs PA3.
  8. **Artifact Promotion:** Tự động thăng hạng ứng viên vào `models_champion/`.

### 5. Động Cơ Thực Thi Live & Chốt Chặn Khẩn Cấp ([portfolio_executor.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_executor.py))
* Tích hợp cơ chế **Atomic Kill-Switch Rollback to `NO_TRADE`**: Khi có sự cố hoặc kích hoạt khẩn cấp, portfolio chuyển sang `NO_TRADE` mà không làm ngắt quãng các component con.

### 6. Giao Diện Người Dùng Đa Tài Sản (Frontend UI)
* [Leaderboard.jsx](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/Leaderboard.jsx): Hiển thị thẻ Multi-Asset Portfolio Cards kèm badge SHADOW mode cho các nhánh đang thử nghiệm.
* [MlAuditHub.jsx](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx): Bổ sung bản đồ nhiệt kiểm toán tham số Sensitivity Heatmap và khung nhìn Reality Gap Dual-Window.

---

## 🛠️ Các Lỗi Đã Được Khắc Phục (Bug Fixes)

1. **Khắc phục lỗi hardcode file OOS audit:** Áp dụng dynamic glob `_find_latest_oos_audit()` tự động dò tìm file mới nhất theo `st_mtime`, chấm dứt lỗi đứt gãy sau mỗi đợt Cloud Train retrain.
2. **Khắc phục lỗi Python late-binding closure trong Sensitivity Grid:** Cố định biến vòng lặp qua default arguments binding, bảo đảm 27 ô lưới phản ánh trung thực 27 kịch bản độc lập.
3. **Chuẩn hóa Kill-Switch Timestamp:** Thay thế file mtime bằng chuỗi UTC ISO 8601 hiện thời.
4. **Hỗ trợ Component Shadow Gate:** Xử lý linh hoạt component `mode=SHADOW` (với stake = 0đ) thông qua mã `COMPONENT_SHADOW_ONLY`, bảo vệ an toàn vốn tuyệt đối.

---

## 🧪 Kết Quả Kiểm Thử Nghiệm Thu (Quality Verification)

* **QA Pro v4.0:** 10/10 Layer PASSED.
* **Unit & Negative Path Tests:** 12/12 tests PASSED.
* **Core Regression Tests:** 32/32 tests PASSED (0 regression).
* **Vite Production Build:** Exit code 0 (4.04s).
* **Live Inference SLA:** Median latency 0.63ms (< 200ms target).

---

## 📦 Hướng Dẫn Vận Hành & Triển Khai (Deployment Guide)

```bash
# 1. Khởi động Backend Engine
./start-backend.ps1
# hoặc: python -m src.dinhso_engine

# 2. Khởi động Frontend Dev / Preview
cd src/frontend_app
npm run build
npm run preview

# 3. Kiểm tra trạng thái Portfolio qua API
curl http://localhost:8000/api/portfolio/status?portfolio_id=PF_MB_x7
```
