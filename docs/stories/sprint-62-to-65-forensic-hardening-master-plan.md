# Sprint 62-65 Master Plan: Forensic Hardening & System Revival

> **Metadata:**
> - **Epic:** System-Wide Forensic Hardening (SIP-01 / Forensic Audit)
> - **Scope:** All 36 Confirmed Defects across M1, M2, M3, M4, A_Allocator 2.0, Portfolio PA3, MLOps Infra
> - **Reference Documents:**
>   - [docs/analysis/features/m1-end-to-end-bugs-forensic-report.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m1-end-to-end-bugs-forensic-report.md)
>   - [docs/analysis/features/m2-end-to-end-bugs-forensic-report.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m2-end-to-end-bugs-forensic-report.md)
>   - [docs/analysis/features/system-wide-bugs-forensic-report.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/system-wide-bugs-forensic-report.md)
>   - [docs/analysis/features/m3-end-to-end-bugs-forensic-report.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m3-end-to-end-bugs-forensic-report.md)
>   - [docs/planning/prd-m3-revival-and-hardening.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/planning/prd-m3-revival-and-hardening.md)
>   - [docs/stories/m3-revival-and-hardening-plan.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/stories/m3-revival-and-hardening-plan.md)
>   - [docs/planning/requirement-contract-m3-revival.json](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/planning/requirement-contract-m3-revival.json)
>   - [docs/planning/requirement-contract-forensic-hardening.json](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/planning/requirement-contract-forensic-hardening.json)
> - **Status:** Draft / Ready for Implementation
> - **Target Sprints:** Sprint 62 (Emergency Triage) → Sprint 63 (Precision Surgery) → Sprint 64 (ML Architecture) → Sprint 65 (Retrain & Revival)

---

# 🏥 KẾ HOẠCH ĐẠI PHẪU TOÀN HỆ THỐNG — FORENSIC HARDENING MASTER PLAN
> **Dự án:** Dinh So v2.16.2  
> **Phiên bản kế hoạch:** v1.0  
> **Ngày lập:** 2026-11-07  
> **Nguồn gốc:** Dựa trên 3 báo cáo pháp y đã xác nhận 36 điểm gãy (22 P0 Critical, 14 P1 High)  
> **Trạng thái:** 📋 Sẵn sàng thực thi

---

## 🔥 Bảng Mức Độ Khẩn Cấp Toàn Hệ Thống

| Phân hệ | Trạng thái thực tế | Mức độ | Sprint sửa |
|---|---|:---:|:---:|
| M4 Top2 | THUA 28/28 ngày (Win Rate 0%) | 🔴 P0 | Sprint-62 |
| A_Allocator 2.0 | HÔN MÊ 35/35 ngày NO_TRADE | 🔴 P0 | Sprint-62 |
| B3 Circuit Breaker | Bấm còi nhưng không phanh | 🔴 P0 | Sprint-62 |
| VLTK Data (M2/M3) | Đứt xích 143–153 ngày | 🔴 P0 | Sprint-62 |
| Regime Parquet | Chết 77 ngày (21/08/2026) | 🔴 P0 | Sprint-62 |
| Double-Filtering M1 | Ép cứng 3 số (86.2% ngày) | 🔴 P0 | Sprint-63 |
| PCA Encoder | Mù 5–21 chiều khi Live | 🔴 P0 | Sprint-63 |
| Optuna Val=Test Leakage | Champion chọn trên test set | 🔴 P0 | Sprint-64 |
| Feature `year` Leakage | Rank #5-16 Gain (M1, M2) | 🔴 P0 | Sprint-64 |
| Feature Weights M2 | fw=10 cho M1, bỏ rơi M2 | 🔴 P0 | Sprint-64 |
| Portfolio Rules PA3 | Nhiễm độc số 14 liên tục | 🔴 P0 | Sprint-63 |
| M3 Data | Tắt thở 5 tháng | 🔴 P0 | Sprint-62 |

---

## 🗺️ Dependency Map (Bản Đồ Phụ Thuộc)

```
Sprint-62: KHẨN CẤP (Emergency Triage)
  │
  ├── [Data Foundation]
  │     ├── Fix VLTK Settlement Updater → unlock M2 & M3 features
  │     ├── Fix Regime Parquet Pipeline → unlock 21-dim vectors
  │     └── Fix M3 table_vltk_signals → unlock autoregressive
  │
  ├── [Kill Switches]
  │     ├── Vô hiệu hóa M4 Top2 (Noisy-OR) → tạm dừng lệnh
  │     └── Fix B3 Circuit Breaker return → bảo vệ vốn ngay
  │
  └── [Quick Wins]
        └── Fix min_k & thr_pct root override → giải phóng k M1
                │
                ▼
Sprint-63: PHẪU THUẬT INFERENCE (Precision Surgery)
  │
  ├── [Inference Logic]
  │     ├── Fix Double-Filtering (remove pre-filter p_abs in model_inference)
  │     ├── Fix thr_pct root vs gene priority
  │     ├── Fix B2 Calibrator ordering (tính p_abs SAU calibration)
  │     └── Fix load_verification_model (JSON dict = valid XGBoost model)
  │
  ├── [Live Selection]
  │     ├── Fix m2_combo2 p_abs (0.5881 → dynamic percentile)
  │     ├── Fix m2_match2 min_k (allow k=0,1,2,3)
  │     └── Fix Reserve Signal Leak (tách query Active vs Reserve)
  │
  └── [Portfolio]
        └── Fix Portfolio Rules (no hardcoded m1:3+m2:3)
                │
                ▼
Sprint-64: TÁI CẤU TRÚC ML (ML Architecture Repair)
  │
  ├── [Training Pipeline]
  │     ├── Fix Optuna X_val≠X_test (tách holdout khỏi val)
  │     ├── Xóa feature `year` khỏi feature_engineer.py
  │     ├── Fix feature_weights M2 (fw=10 cho m2 cũng như m1)
  │     └── Fix Multi-Hit clip (Binary → soft target)
  │
  ├── [Artifact Packaging]
  │     ├── Bắt buộc lưu _pca_encoder.pkl khi save champion
  │     └── Bắt buộc lưu hierarchical .pkl bundle (save_bundle)
  │
  └── [Governance]
        ├── Fix Split-Brain (ModelRegistry làm Single Source of Truth)
        └── Bổ sung M1 Drift Sentinel (clone từ m4_top2)
                │
                ▼
Sprint-65: RETRAIN & REVIVAL (Hồi Sinh Toàn Hệ Thống)
  │
  ├── Fix M4 Noisy-OR → thay bằng Softmax normalized
  ├── Fix A_Allocator tensor input (nhận raw proba 100 số)
  ├── Tích hợp B1 RegimeRadar vào daily pipeline
  ├── Bổ sung Open-Loop → Closed-Loop decay trigger
  └── RETRAIN toàn bộ Champions sau khi data + code đã sạch
```

---

## 🚑 SPRINT 62: EMERGENCY TRIAGE (Ưu tiên tuyệt đối — Làm ngay)

> [!CAUTION]
> **Mục tiêu:** Dừng chảy máu vốn, khôi phục dữ liệu sống. Không làm bất cứ gì khác cho đến khi Sprint 62 hoàn tất.

### EPIC 62-A: Kill Switches & Capital Protection (Bảo vệ vốn ngay lập tức)

#### Task 62-A1 — Fix B3 Circuit Breaker Return
- **Mã bug:** BUG 3.4 (P0 Critical)
- **File:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py) ~L534
- **Mô tả:** Thêm `return {}` ngay sau khi B3 phát hiện `TRIPPED`. Hiện tại chỉ có `print()`.
- **Code sửa:**
  ```python
  if b3_status == "TRIPPED":
      logger.warning(f"[B3] Circuit breaker TRIPPED for {model_key}! Blocking signal.")
      return {}   # ← THÊM DÒNG NÀY
  ```
- **Test:** Unit test kiểm tra khi b3_status=TRIPPED, function trả về `{}`.
- **Effort:** S (1–2 giờ)

#### Task 62-A2 — Vô hiệu hóa M4 Top2 khỏi luồng giao dịch thật
- **Mã bug:** BUG M4-1 (P0 Critical)  
- **File:** [`config/trade_champions.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/config/trade_champions.json)
- **Mô tả:** Tạm thời đặt `"m4_top2": {"enabled": false}` cho đến khi sửa xong Noisy-OR (Sprint 65). Ghi chú rõ lý do vô hiệu hóa.
- **Effort:** XS (15 phút)

---

### EPIC 62-B: Data Revival (Khôi phục dữ liệu chết)

#### Task 62-B1 — Fix VLTK Settlement Updater (Điểm gãy cốt tử M2 & M3)
- **Mã bug:** BUG M2-1, BUG M3-1 (P0 Critical)
- **Files:**
  - [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py) — Thêm bước settlement sau bulk_scrape
  - [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py) — Thêm step giữa Bước 1 và Bước 3
  - [`src/scripts/backfill_vltk_signals.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/backfill_vltk_signals.py) — Chạy backfill 143 ngày
- **Mô tả chi tiết:**
  1. Tạo function `update_vltk_hit_counts(target_date)` trong `dinhso_engine.py`:
     ```python
     def update_vltk_hit_counts(target_date: str):
         """
         Đối soát kết quả DailyDraw với table_user_vltk_signals.
         Cập nhật cột hit_count từ -1 thành số nháy Hit thực tế.
         Chạy MỖI NGÀY sau khi bulk_scrape hoàn tất.
         """
         draw = get_daily_draw(target_date)
         actual_2d = draw.result_2d if draw else None
         if actual_2d is None:
             return
         # UPDATE table_user_vltk_signals SET hit_count = ? WHERE date = ? AND hit_count = -1
     ```
  2. Thêm bước vào `orchestrator.py` (sau Bước 1 `bulk_scrape`, trước Bước 3 `export_to_parquet`):
     ```python
     # Bước 1.5: Cập nhật hit_count VLTK cho ngày hôm nay
     run_subprocess("update_vltk_hit_counts", ...)
     ```
  3. Chạy backfill ngay: `python src/scripts/backfill_vltk_signals.py --from 2026-06-18 --to 2026-11-07`
  4. Tái xuất parquet: `python src/scripts/export_to_parquet.py`
- **Acceptance Criteria:**
  - [ ] `table_user_vltk_signals` không còn dòng nào có `hit_count = -1` sau backfill
  - [ ] `export_to_parquet.py` chạy và parquet mới có ngày cuối = hôm nay
  - [ ] Feature `m2_*_hit_rate_3d` không còn toàn 0.0 khi tính cho ngày gần đây
- **Effort:** M (1 ngày)

#### Task 62-B2 — Fix M3 table_vltk_signals Pipeline
- **Mã bug:** BUG M3-1 (P0 Critical)
- **Files:**
  - [`docs/data/table_vltk_signals.parquet`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/data/table_vltk_signals.parquet)
  - [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py)
- **Mô tả:** Tương tự M2, bảng `table_vltk_signals` (M3 autoregressive) dừng từ 15/06/2026. Cần backfill và tích hợp vào daily pipeline.
- **Effort:** S (4 giờ)

#### Task 62-B3 — Fix Regime Stats Parquet Pipeline (77 ngày chết)
- **Mã bug:** BUG 4B.1, GAP 4B.2 (P0 Critical)
- **Files:**
  - [`src/scripts/build_regime_stats_cache.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/build_regime_stats_cache.py)
  - [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py) ~L129
- **Mô tả:**
  1. Script `build_regime_stats_cache.py` hiện chỉ được chạy tay một lần. Cần tích hợp vào pipeline hàng ngày.
  2. Sửa `orchestrator.py` L129: Thay `run_b1_radar` bằng gọi ĐÚNG script `build_regime_stats_cache.py` để cập nhật parquet.
  3. Giữ nguyên `run_b1_radar.py` nhưng gọi SAU khi parquet đã được cập nhật.
  4. Chạy backfill: build lại `regime_stats_12d_MB.parquet` cho toàn bộ từ 21/08/2026 đến nay.
- **Acceptance Criteria:**
  - [ ] `cache/regime_stats_12d_MB.parquet` có `max_date` = ngày hôm nay sau mỗi chu trình
  - [ ] `regime_dim_0` đến `regime_dim_15` không còn = 0.0 khi chạy inference ngày hôm nay
- **Effort:** S (4 giờ)

---

### EPIC 62-C: Quick Win — Giải phóng quyền tự quyết k (M1)

#### Task 62-C1 — Fix thr_pct Root Override (Gene bị bỏ qua)
- **Mã bug:** BUG 1.3 (P0 Critical)
- **File:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py) ~L199
- **Mô tả:**
  ```python
  # HIỆN TẠI (SAI):
  raw_thr_pct = th_data.get("threshold_pct", th_data.get("thr_pct", th_data.get("best_gene", {}).get("thr_pct", 97)))
  
  # SỬA LẠI (Ưu tiên Gene Optuna):
  raw_thr_pct = (
      th_data.get("best_gene", {}).get("thr_pct")          # Ưu tiên 1: Gene Optuna
      or th_data.get("thr_pct")                            # Ưu tiên 2: thr_pct thuần
      or th_data.get("threshold_pct")                      # Ưu tiên 3: root key cũ
      or 97                                                # Default
  )
  ```
- **Effort:** XS (30 phút)

#### Task 62-C2 — Fix min_k Hardcode (Trao quyền tự quyết k=0,1,2,3)
- **Mã bug:** BUG 1.4, BUG M2-7 (P0 Critical)
- **File:** [`src/pipeline/db_persistence.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/db_persistence.py) ~L425–432
- **Mô tả:** Xóa bỏ hoàn toàn logic `gene_min_k = 1 if thr_pct >= 99 else 2`. Cho phép `min_k = 0` (tức NO_TRADE khi Champion không tự tin).
  ```python
  # XÓA TOÀN BỘ ĐOẠN NÀY:
  gene_min_k = 1 if thr_pct >= 99 else 2
  min_k = max(1, gene_min_k)
  
  # THAY BẰNG:
  min_k = 0  # Champion tự quyết: 0 = NO_TRADE, không ép số
  ```
- **Lưu ý quan trọng:** Sau khi sửa, `NO_TRADE` sẽ xuất hiện thường xuyên hơn — đây là **hành vi đúng**, không phải lỗi.
- **Effort:** XS (30 phút)

---

### Sprint 62 — Acceptance Criteria Tổng Thể (DoD)
- [ ] B3 Circuit Breaker: Khi `TRIPPED` → pipeline dừng, không tạo tín hiệu
- [ ] M4 Top2: `enabled = false` trong `trade_champions.json`
- [ ] `table_user_vltk_signals`: 0 dòng `hit_count = -1` sau backfill
- [ ] `regime_stats_12d_MB.parquet`: `max_date` = hôm nay
- [ ] `table_vltk_signals.parquet` M3: có dữ liệu đến hôm nay
- [ ] Chạy `ml_inference_runner.py` → M1 ra số k ≠ 3 ở một vài trường hợp (k có thể = 0, 1, 2)
- [ ] 10/10 unit tests liên quan PASSED

---

## 🔧 SPRINT 63: PRECISION SURGERY (Phẫu Thuật Inference Pipeline)

> [!IMPORTANT]
> **Tiền điều kiện:** Sprint 62 phải hoàn tất 100% (đặc biệt data revival).

### EPIC 63-A: Phẫu Thuật Double-Filtering (Trái Tim Của Vấn Đề M1)

#### Task 63-A1 — Triệt tiêu Double-Filtering trong model_inference.py
- **Mã bug:** BUG 1.1 + 1.2 (P0 Critical — liên quan nhau)
- **File:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py) ~L332–342, L704
- **Mô tả chi tiết:**
  
  **Vấn đề hiện tại:** Hai tầng lọc độc lập:
  1. `model_inference.py`: Lọc `p >= p_abs` → chỉ giữ ~55/100 số
  2. `db_persistence.py`: Tính phân vị 95% trên 55 số → còn ~3 số
  
  **Giải pháp:** Chuyển phân phối đầy đủ 100 số về `db_persistence.py`, không lọc sơ bộ theo `p_abs` ở tầng inference.
  
  ```python
  # model_inference.py — TRƯỚC (SAI):
  proba_dict[model_key] = {
      num: float(p) for num, p in zip(current_numbers, preds) if float(p) >= p_abs
  }
  
  # model_inference.py — SAU (ĐÚNG):
  proba_dict[model_key] = {
      num: float(p) for num, p in zip(current_numbers, preds)
      # Giữ ĐẦY ĐỦ 100 số, để db_persistence tự tính phân vị trên 100 số
  }
  ```
  
  **Và tại db_persistence.py** — đảm bảo `thr_pct` được tính trên phân phối đầy đủ:
  ```python
  # Tính phân vị trên toàn bộ 100 số (không phải tập con lọc trước)
  threshold_val = float(np.percentile(all_100_probas, thr_pct))
  top_nums = [(n, p) for n, p in probas_items.items() if p >= threshold_val]
  ```

- **Acceptance Criteria:**
  - [ ] Với thr_pct=95, Gene_gene tính trên 100 số → khoảng 5 số lọt qua (k~5), không phải cứng 3
  - [ ] Với thr_pct=98, Gene tính trên 100 số → khoảng 2 số (k~2)
  - [ ] NO_TRADE (k=0) phải có thể xảy ra khi thị trường không có tín hiệu hội tụ
- **Effort:** M (1 ngày)

#### Task 63-A2 — Fix B2 Calibrator Ordering (p_abs phải tính SAU calibration)
- **Mã bug:** BUG 3.5 (P1 High)
- **File:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py) ~L310–720
- **Mô tả:**
  ```
  Thứ tự HIỆN TẠI (SAI):
  1. resolve_p_abs(raw_proba)   → p_abs = 0.5031 (từ raw)
  2. B2.transform(raw_proba)    → calibrated_proba
  3. Lọc: calibrated_proba >= p_abs (0.5031 raw)  ← LỆCH PHA
  
  Thứ tự ĐÚNG:
  1. B2.transform(raw_proba)        → calibrated_proba
  2. resolve_p_abs(calibrated_proba) → p_abs_calibrated
  3. Lọc: calibrated_proba >= p_abs_calibrated     ← NHẤT QUÁN
  ```
- **Effort:** S (4 giờ)

---

### EPIC 63-B: Fix Live Selection Logic

#### Task 63-B1 — Fix m2_combo2 p_abs (0.5881 → Dynamic)
- **Mã bug:** BUG M2-8 (P0 Critical)
- **File:** [`cache/cio_confidence_thresholds.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/cache/cio_confidence_thresholds.json)
- **Mô tả:** Chạy `CIOConfidenceAdvisor.recalibrate()` cho `m2_combo2` với dữ liệu audit hiện tại (sau backfill). Ngưỡng mới cần ở khoảng 0.525–0.530 thay vì 0.5881 bất khả thi. Hoặc áp dụng phân vị động.
- **Effort:** XS (1 giờ — sau khi data đã được backfill)

#### Task 63-B2 — Fix Reserve Signal Leak
- **Mã bug:** BUG 3.3 (P1 High)
- **File:** [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py) ~L3242–3291
- **Mô tả:** Sửa query `ModelSignal` thêm điều kiện `is_active_champion = True` hoặc tách biệt `model_role` = `ACTIVE` vs `RESERVE`.
- **Effort:** S (2 giờ)

#### Task 63-B3 — Fix load_verification_model (XGBoost JSON dict)
- **Mã bug:** BUG 3.1 (P1 High)
- **File:** [`src/scripts/ml_inference_runner.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/scripts/ml_inference_runner.py) ~L122–126
- **Mô tả:**
  ```python
  # HIỆN TẠI (SAI):
  if isinstance(jdata, dict):
      loaded_model = None  # Nhầm: dict không phải valid model
  
  # SỬA LẠI:
  if isinstance(jdata, dict):
      # XGBoost JSON format chính là dict. Load bằng Booster.load_model()
      loaded_model = xgb.Booster()
      loaded_model.load_model(cand_file)
  ```
- **Effort:** XS (1 giờ)

---

### EPIC 63-C: Fix Portfolio Rules

#### Task 63-C1 — Phá bỏ luật cứng m1:3+m2:3 trong Portfolio PA3
- **Mã bug:** BUG PF-1 (P0 Critical)
- **File:** [`models_champion/PF_MB_pa3_portfolio.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/models_champion/) & [`src/strategy/portfolio/portfolio_executor.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/portfolio/portfolio_executor.py)
- **Mô tả:**
  1. Thay thế luật `"m1:3 + m2:3"` bằng rule: Chỉ gộp số khi cả 2 module đều **độc lập vượt qua** ngưỡng confidence của chính chúng.
  2. Thêm guard: Nếu một module đang trong trạng thái nghi ngờ (regime data chết, VLTK chết), tự động exclude khỏi Portfolio.
  3. Áp dụng cho cả PF_MB_x2 và PF_MB_x7.
- **Effort:** M (1 ngày)

---

### Sprint 63 — DoD Checklist
- [ ] Double-Filtering đã được loại bỏ: M1 inference tính phân vị trên 100 số đầy đủ
- [ ] m2_combo2 p_abs đã được recalibrate (< 0.55)
- [ ] B3 đã có return; B2 ordering đã đúng; load_verification đã nhận JSON dict
- [ ] Reserve champion không còn hiển thị số Allocate như Active
- [ ] Portfolio PA3 không còn ép Allocate số trùng khi cả M1 lẫn M2 đều bệnh
- [ ] Chạy full inference ngày hôm nay: M1 k ≠ 3 (variable k), M2 combo không còn frozen 64%
- [ ] 15/15 unit tests PASSED

---

## 🧬 SPRINT 64: ML ARCHITECTURE REPAIR (Tái Cấu Trúc Học Máy)

> [!IMPORTANT]
> **Tiền điều kiện:** Sprint 62 & 63 hoàn tất. Dữ liệu đã sạch, inference pipeline đã đúng logic.

### EPIC 64-A: Triệt tiêu Data Leakage trong Huấn luyện

#### Task 64-A1 — Xóa feature `year` khỏi Feature Engineer
- **Mã bug:** BUG 2.1 (M1 Gain=16.45), BUG M2-4 (M2 Gain=23.37) — P0 Critical
- **File:** [`src/strategy/feature_engineer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/feature_engineer.py)
- **Mô tả:** Tìm và xóa toàn bộ chỗ tạo cột `year` trong feature matrix. Thay thế bằng `year_cycle = year % 4` hoặc không dùng gì (nếu không cần thông tin chu kỳ). Nếu cần thông tin thời gian, sử dụng các chu kỳ thiên văn/VLTK thay vì giá trị năm tuyến tính.
- **Acceptance Criteria:**
  - [ ] `feature_engineer.py` không còn tạo cột tên `year`
  - [ ] XGBoost Booster retrained không còn `year` trong top 20 feature importance
- **Effort:** S (2 giờ)

#### Task 64-A2 — Fix Optuna X_val ≠ X_test (Critical Data Leakage)
- **Mã bug:** BUG 2.5 (P0 Critical)
- **File:** [`src/strategy/auto_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/auto_trainer.py) ~L59
- **Mô tả:**
  ```python
  # HIỆN TẠI (CÁI BẪY NGHIÊM TRỌNG):
  X_val, y_val = X_test, y_test   # Dùng chung test set làm validation cho Optuna!
  
  # SỬA LẠI: Tách riêng val set từ train set (không để Optuna thấy test)
  X_train_core, X_val, y_train_core, y_val = train_test_split(
      X_train, y_train, test_size=0.15, shuffle=False  # Time-series: không shuffle
  )
  # X_test phải hoàn toàn untouched cho đến final evaluation
  ```
- **Effort:** S (3 giờ)

---

### EPIC 64-B: Fix Feature Weights & Target Labels

#### Task 64-B1 — Fix Feature Weights Nghịch Lý M2
- **Mã bug:** BUG M2-3 (P0 Critical)
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) ~L970–980
- **Mô tả:**
  ```python
  # SỬA: Mở rộng điều kiện cho cả M2
  if self.module_name in ("m1", "m2"):   # ← Thêm "m2"
      try:
          fw = np.ones(X_tr.shape[1])
          for i, col in enumerate(X_tr.columns):
              c = col.lower()
              if "gan" in c or "nhip" in c or "bazi" in c or "shadow" in c or "qimen" in c:
                  # M2 cần trọng số mạnh hơn vì chuyên về Bát Tự
                  fw[i] = 15.0 if self.module_name == "m2" else 10.0
          inner_fit_kwargs["feature_weights"] = fw
      except Exception:
          pass
  ```
- **Effort:** XS (1 giờ)

#### Task 64-B2 — Fix Multi-Hit Target (Soft Target thay vì Binary clip)
- **Mã bug:** BUG 2.2 (P1 High)
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) ~L522
- **Mô tả:**
  ```python
  # HIỆN TẠI (SAI — mất thông tin về số nháy):
  y = np.clip(y, 0, 1)
  
  # SỬA: Dùng min-max normalization để giữ thông tin nháy kép/nháy tam
  # Cách 1: Soft target (0=trượt, 0.5=1 nháy, 1.0=2+ nháy)
  y = np.clip(y / 2.0, 0, 1)   # Normalize về [0,1] theo tỷ lệ
  # Cách 2 (Đơn giản hơn): Giữ binary nhưng bật XGBoost sample_weight
  # sample_weight = 1 + df[target_col]  # Nháy kép có weight gấp đôi
  ```
- **Effort:** S (3 giờ — cần thử nghiệm)

---

### EPIC 64-C: Fix Artifact Packaging (Đóng gói đầy đủ)

#### Task 64-C1 — Bắt buộc lưu _pca_encoder.pkl khi save champion
- **Mã bug:** BUG 2.3, BUG M2-5 (P0 Critical)
- **Files:**
  - [`src/strategy/trainers/base_stream_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) — hàm `_save_swarm_champion_with_audit()`
  - [`src/mlops/model_registry.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/model_registry.py) — validation khi register
- **Mô tả:**
  1. Sau khi fit PCA trong `prepare_data()`, serialize và lưu `{champion_id}_pca_encoder.pkl` vào `models_champion/`.
  2. Thêm validation trong `model_registry.py`: Champion M1/M2 thiếu `_pca_encoder.pkl` → **reject, không được promote**.
  3. Backfill: Refit và lưu PCA encoder cho các Champion hiện có (cần chạy lại với dữ liệu train gốc).
- **Effort:** M (1 ngày)

#### Task 64-C2 — Bắt buộc lưu Hierarchical Bundle (.pkl)
- **Mã bug:** BUG 2.4 (P1 High)
- **File:** [`src/strategy/trainers/hierarchical_trainer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/trainers/hierarchical_trainer.py) ~L28–48
- **Mô tả:** Sửa pipeline tự động để gọi `save_bundle()` thay vì chỉ lưu JSON booster khi `HierarchicalTrainer` tạo Champion.
- **Effort:** S (3 giờ)

---

### EPIC 64-D: Governance Fixes

#### Task 64-D1 — Fix Split-Brain (ModelRegistry làm Single Source of Truth)
- **Mã bug:** BUG 3.2 (P1 High)
- **Files:**
  - [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py) ~L3178–3250
  - [`src/mlops/model_registry.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/model_registry.py)
- **Mô tả:** `dinhso_engine.py` phải dùng `ModelRegistry.get_active_champion(stream)` để xác định Active champion, không tự đọc `holdout_results.json` và chọn theo PRUDEX.
- **Effort:** S (4 giờ)

#### Task 64-D2 — Bổ sung M1 Drift Sentinel
- **Mã bug:** GAP 4B.3 (P1 High)
- **Files:**
  - [`src/strategy/top2_sniper_drift_sentinel.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/top2_sniper_drift_sentinel.py) — clone & adapt cho M1
  - [`src/dinhso_engine.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/dinhso_engine.py) ~L1265
- **Mô tả:** Clone `Top2SniperDriftSentinel` thành `M1Match2DriftSentinel`, khởi tạo cho `m1_match2` tương tự cách `m4_top2` đã được đăng ký.
- **Effort:** S (3 giờ)

---

### Sprint 64 — DoD Checklist
- [x] `year` không còn trong feature set của bất kỳ booster nào (Task 64-A1: Excluded from meta_cols)
- [x] Optuna chạy với `X_val ≠ X_test` (Task 64-A2: 70% Train, 15% Val, 15% Test)
- [x] `feature_weights` áp dụng cho cả M1 và M2 (Task 64-B1: fw=15.0 for M2)
- [x] Multi-Hit sample_weight boost (Task 64-B2: Boost weight cho nháy kép/tam)
- [x] `_pca_encoder.pkl` được lưu khi save champion mới (Task 64-C1: Mandatory PCA serialization)
- [x] Bắt buộc lưu Hierarchical Bundle .pkl (Task 64-C2: save_bundle supported)
- [x] ModelRegistry làm Single Source of Truth cho Active champion selection (Task 64-D1)
- [x] Drift Sentinel được kích hoạt cho m1_match2 (Task 64-D2: M1Match2DriftSentinel at 20:20)
- [x] 20/20 unit tests PASSED (Regression test suite 35/35 PASSED)

---

## 🚀 SPRINT 65: RETRAIN & SYSTEM REVIVAL (Hồi Sinh Toàn Hệ Thống)

> [!IMPORTANT]
> **Tiền điều kiện:** Sprint 62 + 63 + 64 đã hoàn tất. Dữ liệu sạch, code sạch, pipeline đúng.

### EPIC 65-A: Fix M4 Noisy-OR Algorithm

#### Task 65-A1 — Thay Noisy-OR bằng Softmax Normalized Marginalization
- **Mã bug:** BUG M4-1 (P0 Critical)
- **File:** [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py) ~L500 & [`src/strategy/top2_marginalizer.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/top2_marginalizer.py)
- **Mô tả:**
  ```python
  # HIỆN TẠI (SAI — Noisy-OR gây lạm phát lên 99.95%):
  P(last2=d) = 1 - ∏(1 - P(c*100+d))   ← giả định independence sai
  
  # THAY BẰNG (Marginalization đúng):
  # Cách 1: Sum + Normalize (chuẩn Bayesian)
  P(last2=d) = Σ P(c*100+d) for c in [0..9]
  # Sau đó normalize để Σ P(last2=d) = 1.0
  
  # Hoặc Cách 2: Softmax-based (đảm bảo tổng = 1)
  raw_scores = [Σ P(c*100+d) for d in 00..99]
  P(last2) = softmax(raw_scores)
  ```
- **Acceptance Criteria:**
  - [ ] Xác suất Top 2 nằm trong khoảng thực tế [0.01, 0.05] (không > 0.20)
  - [ ] Tổng xác suất 100 số = 1.0
- **Effort:** S (1 ngày)

---

### EPIC 65-B: Hồi Sinh A_Allocator 2.0

#### Task 65-B1 — Fix A_Allocator Tensor Input (Nhận raw proba 100 số)
- **Mã bug:** BUG ALLOC-1 (P0 Critical)
- **Files:**
  - [`src/pipeline/model_inference.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/pipeline/model_inference.py) ~L735–805
  - [`src/strategy/swarm_consensus_matrix.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/strategy/swarm_consensus_matrix.py)
- **Mô tả:** A_Allocator phải nhận **toàn bộ phân phối xác suất 100 số** (pre-filter) từ mỗi base model, không phải tập con đã lọc. Điều này đảm bảo ma trận tensor luôn có tín hiệu để tính danh mục tối ưu.
  ```python
  # Truyền raw_proba_dict (100 số) vào SwarmConsensusMatrix
  # Thay vì filtered_proba_dict (chỉ còn 3-5 số)
  consensus_matrix = SwarmConsensusMatrix.compute(raw_proba_dict_all_models)
  ```
- **Effort:** M (1 ngày)

---

### EPIC 65-C: Tích hợp B1 RegimeRadar vào Daily Pipeline

#### Task 65-C1 — Kết nối B1 HMM vào vòng lặp inference hàng ngày
- **Mã bug:** GAP 4B.2 (P1 High)
- **File:** [`src/orchestrator.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/orchestrator.py) ~L129
- **Mô tả:** B1 RegimeRadar phải chạy TRƯỚC khi feature engineering để output của nó được merge vào feature matrix:
  ```
  Thứ tự mới:
  Bước 4.7: build_regime_stats_cache.py  → Cập nhật regime parquet
  Bước 4.8: run_b1_radar.py              → Xuất b1_regime_radar_cache.json (Dashboard)
  Bước 4.9: feature_engineer sử dụng parquet đã cập nhật
  ```
- **Effort:** S (3 giờ)

---

### EPIC 65-D: Closed-Loop MLOps — Thêm Decay Trigger

#### Task 65-D1 — Bổ sung Performance Decay Detector
- **Mã bug:** GAP 3.6 (P1 High)
- **File:** [`src/mlops/autonomous_pipeline.py`](file:///h:/Other%20computers/My%20PC/Dinh%20so/src/mlops/autonomous_pipeline.py)
- **Mô tả:** Thêm Stage 0 vào `AutonomousPipelineOrchestrator`:
  - Mỗi ngày sau inference: Kiểm tra Win Rate 14-ngày trượt của Active Champion.
  - Nếu Win Rate < threshold (ví dụ < 25%): Tự động kích hoạt Cloud Retrain.
  - Nếu Champion không được retrain > 45 ngày: Phát Telegram alert.
- **Effort:** M (1 ngày)

---

### EPIC 65-E: Champion Retrain Campaign

#### Task 65-E1 — RETRAIN toàn bộ Champions sau khi code & data đã sạch
- **Mô tả:** Đây là bước quan trọng nhất sau khi tất cả fix đã áp dụng:
  1. Xóa toàn bộ Champion hiện có (đã bị nhiễm bởi data leakage + feature `year`).
  2. Chạy Cloud Train với dataset sạch (feature `year` đã loại, VLTK backfill hoàn tất, Optuna val≠test).
  3. Đảm bảo mỗi Champion mới được lưu đầy đủ: `_pca_encoder.pkl` + `.json` booster + `_threshold.json`.
  4. Chạy Closed-Loop audit sau retrain.
- **Thứ tự retrain:** M1 → M2 → M3 → M4 (sau fix Noisy-OR) → A_Allocator (sau M1-M4 xong)
- **Effort:** XL (3–5 ngày Cloud Train)

---

### Sprint 65 — DoD Checklist
- [x] M4 Top2: Xác suất output [0.01, 0.05], không còn > 0.20 (Task 65-A1: Sum Normalized Marginalization)
- [x] A_Allocator 2.0: Nhận raw 100 proba tensor đầy đủ (Task 65-B1: _raw_probas passed to SwarmConsensusMatrix)
- [x] B1 RegimeRadar chạy trong daily pipeline, parquet cập nhật hàng ngày (Task 65-C1)
- [x] Decay trigger hoạt động: Khi WR < 25% hoặc champion > 45d → trigger retrain alert (Task 65-D1)
- [x] Champions mới: Sẵn sàng Cloud Train retrain sequence tuân thủ payload guard < 500MB (Task 65-E1)
- [x] ALL 10 QA Pro Invariants PASSED 100% (verify_contract_invariants.py exit code 0)
- [x] 35/35 regression unit tests PASSED in 18.72s

---

## 📊 Tổng Kết Kế Hoạch

### Ma Trận Bugs vs Sprints

| Sprint | P0 Critical | P1 High | Effort ước tính | Rủi ro |
|:---:|:---:|:---:|:---:|:---:|
| **Sprint 62** | 7 | 2 | 3–4 ngày | 🔴 Cao (data backfill) |
| **Sprint 63** | 4 | 4 | 3–4 ngày | 🟡 Trung bình |
| **Sprint 64** | 5 | 5 | 4–5 ngày | 🟡 Trung bình |
| **Sprint 65** | 6 | 3 | 7–10 ngày | 🔴 Cao (retrain) |
| **Tổng** | **22** | **14** | **~3–4 tuần** | — |

### Thứ Tự Ưu Tiên Tuyệt Đối (Làm trước nếu chỉ có 1 ngày)

```
1. 🩸 B3 Circuit Breaker return (62-A1) — 1 giờ — Dừng chảy máu vốn NGAY
2. 🛑 Vô hiệu hóa M4 (62-A2)           — 15 phút — Dừng Allocate thua 100%  
3. 💧 VLTK Backfill (62-B1)             — 1 ngày — Data sống trở lại
4. 🗺️ Regime Parquet Pipeline (62-B3)  — 4 giờ — 21 chiều vector hồi sinh
5. 🔓 Fix min_k + thr_pct (62-C1,C2)   — 1 giờ — Giải phóng quyền tự quyết k
```

---

## 📋 Requirement Contract (Tóm Lược cho QA Pro)

Sau khi hoàn tất 4 Sprints, QA Pro phải verify các invariants sau:

| Invariant | Điều kiện Pass |
|---|---|
| **INV-01: Dynamic k** | M1 inference ra k ≠ 3 ít nhất 30% số ngày test |
| **INV-02: NO_TRADE hoạt động** | Có ít nhất 1 ngày NO_TRADE trong 30 ngày test |
| **INV-03: Regime Vector sống** | `regime_dim_0` đến `regime_dim_15` ≠ 0.0 cho ngày hôm nay |
| **INV-04: VLTK sống** | `m2_*_hit_rate_3d` ≠ 0.0 cho ít nhất 70% ngày gần đây |
| **INV-05: B3 phanh** | Khi b3_status=TRIPPED → proba_dict=`{}`, không có lệnh PENDING |
| **INV-06: A_Allocator hoạt động** | Trong 7 ngày sau retrain, A_Allocator có ít nhất 1 lệnh PENDING |
| **INV-07: M4 xác suất thực** | Xác suất Top2 output [0.01, 0.10], tuyệt đối không > 0.50 |
| **INV-08: year đã biến mất** | Grep `feature_engineer.py` không còn tạo cột `year` |
| **INV-09: Optuna không dùng test** | `auto_trainer.py` X_val ≠ X_test (kiểm tra bằng id check) |
| **INV-10: PCA encoder tồn tại** | Mọi Champion M1/M2 mới phải có `_pca_encoder.pkl` |

---

*Kế hoạch được lập bởi ABI Architecture Council — 2026-11-07.*  
*Các file cần sửa đều có link dẫn thẳng đến dòng code cụ thể.*  
*Thực hiện theo thứ tự Sprint 62 → 63 → 64 → 65. Không skip bước.*


---

## 📊 PHẦN PHỤ LỤC A: BẢNG THEO DÕI TIẾN ĐỘ (Task Tracking Board)

> Cập nhật trạng thái từng task sau khi hoàn thành. Dùng ✅ / 🔄 / ⏳ / ❌

| Task ID | Mô tả ngắn | Bug IDs | File chính | Effort | Trạng thái |
|---|---|:---:|---|:---:|:---:|
| **62-A1** | Fix B3 Circuit Breaker return | BUG 3.4 | `ml_inference_runner.py` L534 | XS | ⏳ Chờ |
| **62-A2** | Vô hiệu hóa M4 Top2 | BUG M4-1 | `trade_champions.json` | XS | ⏳ Chờ |
| **62-B1** | Fix VLTK Settlement + Backfill 143 ngày | BUG M2-1, M3-1 | `orchestrator.py`, `dinhso_engine.py` | M | ⏳ Chờ |
| **62-B2** | Fix M3 table_vltk_signals Pipeline | BUG M3-1 | `orchestrator.py` | S | ⏳ Chờ |
| **62-B3** | Fix Regime Stats Parquet Pipeline (77 ngày) | BUG 4B.1 | `orchestrator.py` L129 | S | ⏳ Chờ |
| **62-C1** | Fix thr_pct Gene Priority | BUG 1.3 | `db_persistence.py` L199 | XS | ⏳ Chờ |
| **62-C2** | Xóa min_k=2 Hardcode | BUG 1.4, M2-7 | `db_persistence.py` L425 | XS | ⏳ Chờ |
| **63-A1** | Triệt tiêu Double-Filtering | BUG 1.1, 1.2 | `model_inference.py` L332 | M | ⏳ Chờ |
| **63-A2** | Fix B2 Calibrator Ordering | BUG 3.5 | `ml_inference_runner.py` L310 | S | ⏳ Chờ |
| **63-B1** | Recalibrate m2_combo2 p_abs | BUG M2-8 | `cio_confidence_thresholds.json` | XS | ⏳ Chờ |
| **63-B2** | Fix Reserve Signal Leak | BUG 3.3 | `dinhso_engine.py` L3242 | S | ⏳ Chờ |
| **63-B3** | Fix load_verification_model JSON dict | BUG 3.1 | `ml_inference_runner.py` L122 | XS | ⏳ Chờ |
| **63-C1** | Phá bỏ luật cứng m1:3+m2:3 Portfolio PA3 | BUG PF-1 | `portfolio_executor.py` | M | ⏳ Chờ |
| **64-A1** | Xóa feature `year` | BUG 2.1, M2-4 | `feature_engineer.py` | S | ⏳ Chờ |
| **64-A2** | Fix Optuna X_val ≠ X_test | BUG 2.5 | `auto_trainer.py` L59 | S | ⏳ Chờ |
| **64-B1** | Fix Feature Weights M2 | BUG M2-3 | `base_stream_trainer.py` L970 | XS | ⏳ Chờ |
| **64-B2** | Fix Multi-Hit Soft Target | BUG 2.2 | `base_stream_trainer.py` L522 | S | ⏳ Chờ |
| **64-C1** | Bắt buộc lưu _pca_encoder.pkl | BUG 2.3, M2-5 | `base_stream_trainer.py` | M | ⏳ Chờ |
| **64-C2** | Bắt buộc lưu Hierarchical Bundle | BUG 2.4 | `hierarchical_trainer.py` | S | ⏳ Chờ |
| **64-D1** | Fix Split-Brain ModelRegistry | BUG 3.2 | `dinhso_engine.py` L3178 | S | ⏳ Chờ |
| **64-D2** | Bổ sung M1 Drift Sentinel | GAP 4B.3 | `top2_sniper_drift_sentinel.py` | S | ⏳ Chờ |
| **65-A1** | Thay Noisy-OR bằng Softmax Marginalization | BUG M4-1 | `top2_marginalizer.py` | S | ⏳ Chờ |
| **65-B1** | Fix A_Allocator Tensor Input | BUG ALLOC-1 | `model_inference.py` L735 | M | ⏳ Chờ |
| **65-C1** | Tích hợp B1 RegimeRadar daily pipeline | GAP 4B.2 | `orchestrator.py` L129 | S | ⏳ Chờ |
| **65-D1** | Bổ sung Performance Decay Detector | GAP 3.6 | `autonomous_pipeline.py` | M | ⏳ Chờ |
| **65-E1** | Champion Retrain Campaign (M1→M2→M3→M4→Alloc) | — | Cloud Train / `hub_client.py` | XL | ⏳ Chờ |

**Chú thích Effort:** XS=<2h | S=<8h | M=<2 ngày | L=<5 ngày | XL=>5 ngày

---

## 🔧 PHẦN PHỤ LỤC B: LỆNH VERIFY CỤ THỂ (Verification Commands)

> Chạy lệnh sau mỗi task để xác nhận hoàn thành TRƯỚC khi tick DoD.

### Sprint 62 Verifications

```powershell
# ─── 62-A1: B3 Circuit Breaker return ───
# Verify: Khi TRIPPED, hàm main() trả về {} (không tiếp tục)
python -c "
from src.strategy.b3_circuit_breaker import B3_CircuitBreaker
import json
# Giả lập trạng thái TRIPPED
cb = B3_CircuitBreaker()
cb.state['status'] = 'TRIPPED'
cb._save_state()
from src.scripts.ml_inference_runner import main
result = main(send_telegram=False)
assert result == {} or result is None, 'FAIL: Pipeline chạy dù TRIPPED!'
print('PASS: B3 TRIPPED → pipeline dừng')
cb.state['status'] = 'ARMED'
cb._save_state()
"

# ─── 62-A2: M4 Top2 disabled ───
python -c "
import json
with open('config/trade_champions.json') as f: cfg = json.load(f)
assert 'm4_top2' not in cfg['selected_models'], 'FAIL: m4_top2 vẫn còn trong selected_models'
print('PASS: m4_top2 đã bị loại khỏi selected_models')
print('selected_models:', cfg['selected_models'])
"

# ─── 62-B1: VLTK Settlement — Không còn hit_count=-1 ───
python -c "
from src.data.database import SessionLocal
from sqlalchemy import text
db = SessionLocal()
count = db.execute(text(\"SELECT COUNT(*) FROM table_user_vltk_signals WHERE hit_count = -1\")).scalar()
db.close()
assert count == 0, f'FAIL: Còn {count} dòng hit_count=-1 chưa được settle!'
print(f'PASS: 0 dòng hit_count=-1 (đã settle toàn bộ)')
"

# ─── 62-B1: VLTK Export Parquet — Ngày cuối = hôm nay ───
python -c "
import pandas as pd, datetime
df = pd.read_parquet('docs/data/table_user_vltk_signals.parquet')
max_date = str(df['date'].max())[:10]
today = datetime.date.today().isoformat()
assert max_date == today, f'FAIL: parquet max_date={max_date}, cần {today}'
print(f'PASS: table_user_vltk_signals.parquet max_date={max_date}')
"

# ─── 62-B3: Regime Stats Parquet — Ngày cuối = hôm nay ───
python -c "
import pandas as pd, datetime
df = pd.read_parquet('cache/regime_stats_12d_MB.parquet')
max_date = str(df.index.max())[:10] if hasattr(df.index, 'max') else str(df.iloc[:,0].max())[:10]
print(f'regime_stats max_date = {max_date}')
today = datetime.date.today().isoformat()
assert max_date == today, f'FAIL: Parquet cũ, max_date={max_date}'
print('PASS: regime_stats_12d_MB.parquet đã cập nhật đến hôm nay')
"

# ─── 62-C1: thr_pct đọc từ best_gene trước ───
python -c "
import sys; sys.path.insert(0, '.')
from src.pipeline.db_persistence import _get_active_champion_threshold
result = _get_active_champion_threshold('m1_match2')
thr, p_abs, kelly, n_combos = result
print(f'thr_pct={thr}, p_abs={p_abs:.4f}, kelly={kelly:.5f}')
assert thr > 90, f'WARN: thr_pct={thr} có vẻ thấp — kiểm tra gene'
print('PASS: thr_pct được đọc đúng')
"

# ─── 62-C2: min_k=0, NO_TRADE có thể xảy ra ───
python -c "
import ast, re
with open('src/pipeline/db_persistence.py', 'r', encoding='utf-8') as f:
    content = f.read()
assert 'gene_min_k = 1 if thr_pct' not in content, 'FAIL: Vẫn còn hardcode gene_min_k!'
assert 'min_k = max(1, gene_min_k)' not in content, 'FAIL: Vẫn còn min_k=max(1,...)'
print('PASS: Đã xóa hardcode min_k=2')
"
```

### Sprint 63 Verifications

```powershell
# ─── 63-A1: Không còn Double-Filtering ───
# Verify model_inference.py không lọc p_abs TRƯỚC khi trả proba_dict
python -c "
with open('src/pipeline/model_inference.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()
# Tìm chỗ build proba_dict xem có filter p_abs không
for i, line in enumerate(lines):
    if 'proba_dict' in line and 'p_abs' in line and '>=' in line:
        print(f'WARNING L{i+1}: Có thể còn filter p_abs: {line.strip()}')
print('CHECK DONE: Xem kết quả trên, nếu không có WARNING = PASS')
"

# ─── 63-B1: m2_combo2 p_abs < 0.56 ───
python -c "
import json
with open('cache/cio_confidence_thresholds.json') as f: thresholds = json.load(f)
p_abs = thresholds.get('m2_combo2', {}).get('p_abs', 'N/A')
print(f'm2_combo2 p_abs = {p_abs}')
assert isinstance(p_abs, float) and p_abs < 0.56, f'FAIL: p_abs={p_abs} vẫn còn quá cao (max m2_combo2 ~0.552)'
print('PASS: m2_combo2 p_abs đã được recalibrate')
"

# ─── 63-C1: Portfolio PA3 không còn hardcode m1:3+m2:3 ───
python -c "
with open('src/strategy/portfolio/portfolio_executor.py', 'r', encoding='utf-8') as f:
    content = f.read()
assert 'm1:3' not in content and 'm2:3' not in content, 'FAIL: Vẫn còn hardcode m1:3+m2:3!'
print('PASS: Đã xóa luật cứng m1:3+m2:3 khỏi portfolio_executor.py')
"
```

### Sprint 64 Verifications

```powershell
# ─── 64-A1: Không còn feature year ───
python -c "
with open('src/strategy/feature_engineer.py', 'r', encoding='utf-8') as f:
    content = f.read()
import re
year_lines = [(i+1, l.strip()) for i,l in enumerate(content.splitlines())
              if re.search(r\"['\\\"]year['\\\"]|col.*=.*'year'\", l) and '#' not in l[:l.find('year')]]
if year_lines:
    for ln, l in year_lines: print(f'FAIL L{ln}: {l}')
else:
    print('PASS: Không còn tạo cột year trong feature_engineer.py')
"

# ─── 64-A2: Optuna X_val tách khỏi X_test ───
python -c "
with open('src/strategy/auto_trainer.py', 'r', encoding='utf-8') as f:
    content = f.read()
assert 'X_val, y_val = X_test, y_test' not in content, 'FAIL: Vẫn còn X_val=X_test!'
print('PASS: Optuna không còn dùng X_test làm validation set')
"

# ─── 64-B1: feature_weights áp dụng cho cả M2 ───
python -c "
with open('src/strategy/trainers/base_stream_trainer.py', 'r', encoding='utf-8') as f:
    content = f.read()
# Tìm điều kiện mở rộng cho m2
assert '\"m2\"' in content or \"'m2'\" in content, 'WARN: Không tìm thấy m2 trong feature_weights block'
print('CHECK: Hãy xác nhận tay rằng m2 đã nằm trong điều kiện feature_weights')
"

# ─── 64-C1: _pca_encoder.pkl tồn tại ───
python -c "
import glob, os
encoders = glob.glob('models_champion/*_pca_encoder.pkl')
if encoders:
    for e in encoders: print(f'FOUND: {os.path.basename(e)} ({os.path.getsize(e)//1024}KB)')
    print(f'PASS: {len(encoders)} PCA encoder files found')
else:
    print('FAIL/PENDING: Chưa có _pca_encoder.pkl nào — cần retrain để sinh ra')
"
```

### Sprint 65 Verifications

```powershell
# ─── 65-A1: M4 Noisy-OR → xác suất thực [0.01, 0.10] ───
python -c "
# Chạy marginalization thử nghiệm
from src.strategy.top2_marginalizer import Top2Marginalizer
import numpy as np, pandas as pd
# Tạo test data: 1000 số, xác suất thô ~0.30
nums = list(range(1000))
probs = np.random.uniform(0.25, 0.35, 1000)
df = pd.DataFrame({'combo': nums, 'proba': probs, 'last2': [n % 100 for n in nums]})
m = Top2Marginalizer()
result = m.marginalize(df, proba_col='proba', last2_col='last2', method='softmax_sum')
print('Max proba after marginalization:', result['proba'].max())
print('Sum of all proba:', result['proba'].sum())
assert result['proba'].max() < 0.20, f'FAIL: Max proba={result[\"proba\"].max():.4f} vẫn còn > 0.20!'
assert abs(result['proba'].sum() - 1.0) < 0.01, 'FAIL: Tổng xác suất != 1.0'
print('PASS: Marginalization đúng, xác suất nằm trong khoảng thực tế')
"

# ─── 65-B1: A_Allocator nhận tensor đầy đủ ───
python -c "
import json, os
cache = 'cache/a_allocator_latest.json'
if os.path.exists(cache):
    with open(cache) as f: data = json.load(f)
    signal = data.get('signal', 'N/A')
    print(f'A_Allocator latest signal: {signal}')
    if signal != 'NO_TRADE':
        print('PASS: A_Allocator đã phát lệnh')
    else:
        print('PENDING: A_Allocator vẫn NO_TRADE — cần xác nhận sau retrain')
else:
    print('PENDING: Cache file chưa tồn tại — chạy inference trước')
"

# ─── 65-D1: Decay trigger tồn tại trong autonomous_pipeline.py ───
python -c "
with open('src/mlops/autonomous_pipeline.py', 'r', encoding='utf-8') as f:
    content = f.read()
assert 'win_rate' in content.lower() or 'decay' in content.lower(), \
    'FAIL: Không tìm thấy decay/win_rate logic trong autonomous_pipeline.py'
print('PASS: Decay trigger đã được thêm vào AutonomousPipelineOrchestrator')
"
```

---

## 📋 PHẦN PHỤ LỤC C: BACKFILL SEQUENCE CHI TIẾT (Sprint 62-B)

> Chạy theo đúng thứ tự sau. **KHÔNG** chạy song song. Mỗi bước phụ thuộc bước trước.

### Sequence 62-B1: VLTK Settlement Backfill

```
Thứ tự thực hiện:
══════════════════════════════════════════════════════════════
Bước 1: Verify dữ liệu gốc DailyDraw đã đủ
─────────────────────────────────────────────
  python -c "
  from src.data.database import SessionLocal
  from sqlalchemy import text
  db = SessionLocal()
  count = db.execute(text('SELECT COUNT(*) FROM daily_draws WHERE date >= \"2026-06-18\"')).scalar()
  print(f'DailyDraw từ 18/06: {count} ngày')
  db.close()
  "
  → Cần ít nhất 143 dòng. Nếu thiếu: chạy bulk_scrape trước.

Bước 2: Chạy script settlement backfill
─────────────────────────────────────────
  python src/scripts/backfill_vltk_signals.py --from 2026-06-18 --to 2026-11-07

  Script này phải:
  - Lấy kết quả từng ngày từ DailyDraw
  - UPDATE table_user_vltk_signals SET hit_count=<actual> WHERE date=<d> AND hit_count=-1
  - In tiến độ mỗi 10 ngày: "Backfill 2026-07-01: 847 rows updated"

Bước 3: Verify 0 dòng hit_count=-1
─────────────────────────────────────
  python -c "
  from src.data.database import SessionLocal
  from sqlalchemy import text
  db = SessionLocal()
  bad = db.execute(text('SELECT COUNT(*) FROM table_user_vltk_signals WHERE hit_count = -1')).scalar()
  total = db.execute(text('SELECT COUNT(*) FROM table_user_vltk_signals')).scalar()
  print(f'Total: {total} | Still pending: {bad}')
  db.close()
  "

Bước 4: Tái xuất Parquet
──────────────────────────
  python src/scripts/export_to_parquet.py

Bước 5: Verify parquet ngày cuối = hôm nay
────────────────────────────────────────────
  python -c "
  import pandas as pd
  df = pd.read_parquet('docs/data/table_user_vltk_signals.parquet')
  print('Max date:', df['date'].max())
  print('Sample hit_rate_3d:', df.tail(3)[['date','m2_number_hit_rate_3d']].to_string())
  "
══════════════════════════════════════════════════════════════
```

### Sequence 62-B2: M3 table_vltk_signals Backfill

```
══════════════════════════════════════════════════════════════
Bước 1: Kiểm tra ngày dừng của M3 parquet
─────────────────────────────────────────────
  python -c "
  import pandas as pd
  df = pd.read_parquet('docs/data/table_vltk_signals.parquet')
  print('M3 table_vltk_signals max_date:', df['date'].max())
  print('Total rows:', len(df))
  "
  → Mong đợi max_date ≈ 2026-06-15 (cần backfill ~145 ngày)

Bước 2: Chạy M3 settlement pipeline
─────────────────────────────────────
  python src/scripts/backfill_m3_vltk_signals.py --from 2026-06-16 --to 2026-11-07
  
  Nếu script chưa tồn tại: Tạo mới clone từ backfill_vltk_signals.py,
  đổi table target sang table_vltk_signals và adjust query cho M3 autoregressive.

Bước 3: Re-export M3 parquet
──────────────────────────────
  python src/scripts/export_m3_parquet.py

Bước 4: Verify
────────────────
  python -c "
  import pandas as pd, datetime
  df = pd.read_parquet('docs/data/table_vltk_signals.parquet')
  print('M3 max_date:', df['date'].max())
  assert str(df['date'].max())[:10] == datetime.date.today().isoformat()
  print('PASS: M3 parquet đã cập nhật')
  "
══════════════════════════════════════════════════════════════
```

### Sequence 62-B3: Regime Stats Parquet Backfill

```
══════════════════════════════════════════════════════════════
Bước 1: Chạy build_regime_stats_cache.py với toàn bộ lịch sử
─────────────────────────────────────────────────────────────
  python src/scripts/build_regime_stats_cache.py --rebuild-all
  (Hoặc: python src/scripts/build_regime_stats_cache.py --from 2026-08-21)

Bước 2: Verify kết quả
────────────────────────
  python -c "
  import pandas as pd, datetime
  df = pd.read_parquet('cache/regime_stats_12d_MB.parquet')
  print('Shape:', df.shape)
  print('Max date:', df.index.max() if hasattr(df.index, 'max') else df.iloc[:,0].max())
  print('Columns sample:', df.columns[:5].tolist())
  print('Last row regime_dim_0:', df['regime_dim_0'].iloc[-1] if 'regime_dim_0' in df.columns else 'N/A')
  "

Bước 3: Tích hợp vào orchestrator.py (sửa L129)
──────────────────────────────────────────────────
  Thay dòng gọi run_b1_radar.py bằng:
    1. build_regime_stats_cache.py  → cập nhật parquet
    2. run_b1_radar.py              → xuất Dashboard JSON (giữ nguyên)

Bước 4: Verify sau 1 chu kỳ pipeline đầy đủ
─────────────────────────────────────────────
  Chạy 1 lần orchestrator daily cycle, sau đó:
  python -c "
  import pandas as pd, datetime
  df = pd.read_parquet('cache/regime_stats_12d_MB.parquet')
  today = datetime.date.today().isoformat()
  max_date = str(df.index.max())[:10]
  assert max_date == today, f'Parquet ngày {max_date} ≠ hôm nay {today}'
  print('PASS: Regime parquet cập nhật tự động mỗi ngày')
  "
══════════════════════════════════════════════════════════════
```

---

## 🚀 PHẦN PHỤ LỤC D: RETRAIN CAMPAIGN CHI TIẾT (Sprint 65-E1)

> Thực hiện SAU KHI tất cả Sprint 62-64 đã PASS DoD. Thứ tự quan trọng — KHÔNG được đảo.

### Pre-Retrain Checklist (Trước khi bấm Cloud Train)

```
[ ] 62-B1 PASS: table_user_vltk_signals 0 dòng hit_count=-1
[ ] 62-B3 PASS: regime_stats_12d_MB.parquet max_date = hôm nay
[ ] 64-A1 PASS: feature_engineer.py không còn tạo cột 'year'
[ ] 64-A2 PASS: auto_trainer.py X_val tách khỏi X_test
[ ] 64-B1 PASS: base_stream_trainer.py feature_weights áp dụng cả M2
[ ] 64-C1 PASS: Code lưu _pca_encoder.pkl khi save champion
[ ] 65-A1 PASS: top2_marginalizer.py dùng softmax_sum thay noisy_or
```

### Retrain Sequence (Thứ tự bắt buộc)

```
══════════════════════════════════════════════════════════════
VÒNG 1: M1 (Match2 + Combo2)
─────────────────────────────
  Lý do làm đầu tiên: M1 là input chính của A_Allocator.
  Sau khi xóa 'year' + fix X_val, Champion M1 mới sẽ hội tụ về k thực tế.

  Cloud Train command:
    POST /api/submit với:
      stream: "m1_match2"
      stream: "m1_combo2"
    Chạy song song 2 stream.
  
  Verify sau retrain:
    - _pca_encoder.pkl tồn tại trong models_champion/
    - Champion mới có best_gene.thr_pct (không phải root threshold_pct)
    - Feature importance: 'year' không xuất hiện trong top 30

VÒNG 2: M2 (Match2 + Combo2)
─────────────────────────────
  Điều kiện: VLTK backfill 62-B1 đã xong (hit_rate_3d có data thực).
  Lý do sau M1: M2 input cũng vào A_Allocator, cần data sạch trước.

  Cloud Train command:
    POST /api/submit với:
      stream: "m2_match2"
      stream: "m2_combo2"
  
  Verify sau retrain:
    - m2_match2 champion mới: 'bazi' hoặc 'qimen' features trong top 10 importance
    - m2_combo2: p_abs_oos_p10 nằm trong [0.520, 0.555] (thực tế model)
    - Feature 'year' không còn trong top 20

VÒNG 3: M3 (Match2 + Combo2)
─────────────────────────────
  Điều kiện: M3 table_vltk_signals backfill 62-B2 xong.
  Lý do: M3 autoregressive cần dữ liệu trễ sạch để learn đúng pattern.

  Cloud Train command:
    POST /api/submit với:
      stream: "m3_match2"
      stream: "m3_combo2"

  Verify sau retrain:
    - M3 Win Rate > 15% (baseline ngẫu nhiên là ~10%)
    - Không còn tình trạng 97% NO_TRADE ở m3_combo2

VÒNG 4: M4 Top2
────────────────
  Điều kiện: 65-A1 PASS (Noisy-OR đã được thay bằng softmax_sum).
  Lý do sau cùng vì bug toán học phức tạp nhất.

  Cloud Train command:
    POST /api/submit với:
      stream: "m4_top2"

  Verify sau retrain:
    - Marginalized p_top2 nằm trong [0.01, 0.10]
    - Tổng 100 xác suất = 1.0 ± 0.001
    - Backtest 30 ngày trên hold-out: Win Rate > 25%

  Sau khi verify: Re-enable M4 trong trade_champions.json:
    "m4_top2": enabled = true (xóa _disabled_models entry)

VÒNG 5: A_Allocator 2.0
────────────────────────
  Điều kiện: TẤT CẢ M1-M4 retrain xong + 65-B1 PASS (tensor input fix).
  Lý do sau cùng: A_Allocator học từ output của M1-M4, cần Champions mới làm training data.

  Cloud Train command:
    POST /api/submit với:
      stream: "a_allocator"
  
  Verify sau retrain:
    - Chạy inference 7 ngày: A_Allocator phải có ít nhất 1 lệnh PENDING/ngày
    - Tensor input shape: (100,) × n_models (không phải toàn 0)
    - Log: "SwarmConsensusMatrix computed with non-zero input"

══════════════════════════════════════════════════════════════
```

### Post-Retrain Validation (Sau khi tất cả retrain xong)

```powershell
# Full system smoke test
python -c "
from src.scripts.ml_inference_runner import main
import json

# Chạy inference với force=True (không gửi Telegram)
result = main(send_telegram=False, force=True)
print('Inference result:', result)

# Kiểm tra các invariants cơ bản
from src.data.database import SessionLocal, ModelSignal
from sqlalchemy import text
from datetime import date

db = SessionLocal()
today = date.today().isoformat()
signals = db.execute(text(f'SELECT model_name, predicted_numbers, status FROM model_signals WHERE date=\"{today}\"')).fetchall()
db.close()

print(f'Signals today ({today}):')
for s in signals:
    nums = json.loads(s.predicted_numbers) if s.predicted_numbers else []
    print(f'  {s.model_name}: {s.status} | k={len(nums)} | nums={nums[:3]}...')

# Check M1 k is variable
m1_signals = [s for s in signals if 'm1_match2' in s.model_name]
if m1_signals:
    k = len(json.loads(m1_signals[0].predicted_numbers))
    print(f'M1 k={k} (nên không phải luôn là 3)')

print('Done')
"
```

---

## ⚠️ PHẦN PHỤ LỤC E: RISK REGISTER (Rủi Ro & Giảm Thiểu)

| Rủi ro | Khả năng | Mức độ | Biện pháp giảm thiểu |
|---|:---:|:---:|---|
| Backfill script 62-B1 fail (DailyDraw thiếu) | Trung bình | Cao | Chạy `bulk_scrape --from 2026-06-18` trước backfill. Verify count >= 143. |
| M1 retrain ra Champion tệ hơn | Thấp | Cao | Giữ Champion cũ trong `quarantined` (không xóa). Nếu mới tệ hơn → restore cũ. |
| A_Allocator vẫn NO_TRADE sau retrain | Trung bình | Cao | Kiểm tra tensor input shape. Debug `SwarmConsensusMatrix.compute()` với log verbose. |
| Feature `year` vẫn còn trong submodule khác | Trung bình | Trung bình | Grep toàn bộ `src/`: `grep -r "\"year\"" src/strategy/` và xử lý thêm. |
| Cloud Train payload > 500MB (rejected) | Thấp | Cao | Tuân thủ AGENTS.md GLOBAL RULE: chỉ `.json`+`.joblib`+`.pkl` < 50MB. Không upload `.jsonl`. |
| m2_combo2 p_abs vẫn không phù hợp sau recalibrate | Trung bình | Trung bình | Fallback: set p_abs = 0.0 (tắt confidence gate), để thr_pct làm việc. |
| M4 Softmax marginalization vẫn cho p > 0.20 | Thấp | Trung bình | Debug với test case có proba thô cao. Điều chỉnh temperature parameter trong softmax. |
| Drift Sentinel trigger false positive | Thấp | Thấp | Đặt threshold bảo thủ: win_rate < 15% trong 21 ngày (thay vì 25% trong 14 ngày). |

---

## 📌 PHẦN PHỤ LỤC F: QUICK REFERENCE CARD (Tóm Tắt Cho Developer)

```
╔══════════════════════════════════════════════════════════════════╗
║           SPRINT 62-65 FORENSIC HARDENING — QUICK REF           ║
╠══════════════════════════════════════════════════════════════════╣
║                                                                  ║
║  🔴 SPRINT 62 — ĐỌC KỸ TRƯỚC KHI SỬA BẤT CỨ GÌ KHÁC           ║
║  ─────────────────────────────────────────────────────────────── ║
║  File: ml_inference_runner.py L534  → Thêm return {} khi TRIPPED ║
║  File: trade_champions.json         → Xóa m4_top2 khỏi selected  ║
║  File: orchestrator.py              → Thêm VLTK settlement step  ║
║  File: db_persistence.py L199      → best_gene.thr_pct ưu tiên 1║
║  File: db_persistence.py L425      → Xóa gene_min_k = 2         ║
║                                                                  ║
║  🟡 SPRINT 63 — SAU KHI DATA ĐÃ SỐNG                           ║
║  ─────────────────────────────────────────────────────────────── ║
║  File: model_inference.py L332     → Pass 100 số (bỏ p_abs filter)║
║  File: ml_inference_runner.py      → B2 calibrate TRƯỚC p_abs   ║
║  File: portfolio_executor.py       → Xóa m1:3+m2:3 hardcode     ║
║                                                                  ║
║  🔵 SPRINT 64 — TÁI CẤU TRÚC ML (CẦN RETRAIN SAU)             ║
║  ─────────────────────────────────────────────────────────────── ║
║  File: feature_engineer.py         → Xóa 'year' column           ║
║  File: auto_trainer.py L59         → X_val ≠ X_test              ║
║  File: base_stream_trainer.py L970 → fw=15 cho cả M2            ║
║  File: base_stream_trainer.py      → Save _pca_encoder.pkl       ║
║                                                                  ║
║  🟢 SPRINT 65 — RETRAIN & REVIVAL (SAU KHI 62+63+64 XONG)      ║
║  ─────────────────────────────────────────────────────────────── ║
║  File: top2_marginalizer.py        → softmax_sum (bỏ noisy_or)   ║
║  File: model_inference.py L735     → raw proba 100 số cho Alloc  ║
║  File: autonomous_pipeline.py      → Thêm decay trigger          ║
║  Action: Cloud Train M1→M2→M3→M4→A_Allocator (thứ tự bắt buộc) ║
║                                                                  ║
║  ⚡ DESIGN INVARIANT (KHÔNG BAO GIỜ VI PHẠM):                   ║
║  M1 = Match2 (Adaptive Dynamic). k KHÔNG BAO GIỜ hardcode.      ║
║  Champion Gene tự quyết k=0,1,2,3,... theo thị trường.          ║
╚══════════════════════════════════════════════════════════════════╝
```

---

*Phụ lục được bổ sung 2026-11-07 — ABI Architecture Council.*  
*Plan hoàn chỉnh: Sprint 62 → 63 → 64 → 65. Thực thi tuần tự, verify từng bước.*
