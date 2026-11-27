---
title: "Deep ML Audit & Live Inference Forensic Report (Match2 Champions)"
date: "2026-11-27"
audit_version: "v2"
settlement_version: "MULTI_HIT_PER_NUMBER"
payout_mode: "offline (115k/400k per 5 HD; 23k/80k per 1 HD)"
scope: "All 37 unique Match2 JSON Champions + End-to-End Live Inference & Portfolio Pipeline"
status: "COMPLETED"
---

# Báo Cáo Kiểm Toán Sâu (`/ml-audit`) Champion Match2 & Rà Soát Chuỗi Live Inference (2026-11-27)

> **Mục tiêu cốt lõi**: Kiểm toán thực chứng toàn bộ kho Champion `match2` lịch sử (đang active, quarantine, retired, cemetery) trên cửa sổ OOS hậu-tạo nghiêm ngặt (`date > harvested_at → 2026-11-26`, `0` ngày chồng lấn), khôi phục các Champion đạt chuẩn thống kê (`p < 0.01`, đa nháy `OFFLINE`), đồng thời truy vết và vá triệt để các lỗi trong chuỗi Live Inference & Portfolio Execution gây suy giảm hiệu quả giao dịch thực tế.

---

## 1. Kết Quả Deep `/ml-audit` Toàn Bộ 37 Champion `match2`

### 1.1 Phương pháp kiểm toán chuẩn hóa
- **Dữ liệu kiểm định**: Cửa sổ OOS tuyệt đối sau thời điểm tạo model (`date > harvested_at` đến `2026-11-26`, 78–82 phiên, `in_sample_overlap_days = 0`).
- **Tương đương Feature Live (`LIVE-EXACT`)**: Sử dụng đúng cấu trúc đặc trưng thực chiến (`year = 2026`, `MN/MT` trễ 1 ngày `date_lag1`, `pca_dim_0..4 = 0.0` đồng nhất vì cả 4 legacy Champions không có `_pca_encoder.pkl`, `encode_maps` riêng từng model).
- **Hạch toán thực chiến**: Bảng giá `OFFLINE` (`115,000 VND / 400,000 VND` cho 5 HĐ), chế độ **đa nháy** (`MULTI_HIT_PER_NUMBER`, đếm đủ 2–3 nháy/số), dùng đúng ngưỡng `gene.thr_pct = 99.0%` (`k = 1`).
- **Kiểm định thống kê**: Within-day permutation test (`5,000` lần hoán vị trong từng ngày), phân tách nửa kỳ (`H1 → H2`), 30 ngày gần nhất (`L30`), loại trừ Top-3 ngày lãi lớn nhất (`Excl-Top3`), và đối chiếu SHA-256 trong [ml_legacy_champions.json](file:///e:/GrowMindset/Dinh%20so/config/ml_legacy_champions.json).

### 1.2 Bảng Kiểm Toán 8 Chỉ Số Tài Chính & Trạng Thái Quyết Định

| Champion | Stream | Trạng Thái Trước | Nguyên Nhân Cách Ly Cũ | OOS (Phiên/Lệnh) | WR% | E[hit] | Perm p-val | PnL OOS (no `p_abs`) | Audit v2 Official PnL (có `p_abs`) | ROI% (v2) | MaxDD (VND) | H1% → H2% | L30% | Excl-Top3 | Quyết Định |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| `MB_m1_match2_win_572_0205_m1_match2` | `m1_match2` | Active | — | 80d / 72tr | 37.50% | **0.500** | **0.0002** | +6,400,000 | **+6,120,000** | **+73.9%** | **575,000** | +73.9% → +65.2% | **+62.3%** | +44.6% | ✅ **GIỮ ACTIVE (#1 Live M1)** |
| `MB_m1_match2_win_538_0202_m1_match2` | `m1_match2` | `quarantine/` | **OAN**: `root_thr=95.0` (467 lệnh) + `p_abs=0.5746` (`cio_cache`) + đơn nháy cũ | 80d / 76tr | **39.47%** | **0.474** | **0.0004** | **+6,800,000** | **+5,660,000** | **+64.8%** | **635,000** | +91.3% → +39.1% | +4.3% | **+44.6%** | ✅ **KHÔI PHỤC ACTIVE (#2 M1)** |
| `MB_m1_match2_win_588_0673_m1_match2` | `m1_match2` | `quarantine/` | **OAN**: `root_thr=95.0` + `p_abs=0.5746` (`0` lệnh) | 80d / 75tr | 36.00% | **0.453** | **0.0010** | +5,600,000 | **+4,975,000** | **+57.7%** | 1,325,000 | +65.2% → +47.8% | **+62.3%** | +35.5% | ✅ **KHÔI PHỤC ACTIVE (#3 M1 đa dạng, 47–57% overlap)** |
| `MB_m3_match2_win_207_0421_m3_match2` | `m3_match2` | Active | — | 82d / 80tr | 35.00% | **0.438** | **0.0074** | +4,570,000 | **+4,800,000** | **+52.2%** | 1,035,000 | +61.2% → +35.7% | +4.3% | +27.7% | ✅ **GIỮ ACTIVE (#1 Live M3)** |
| `MB_m3_match2_win_215_0120_m3_match2` | `m3_match2` | Active (`shadow`) | Đang ở nhánh `shadow_models` | 78d / 71tr | 29.58% | 0.352 | 0.1160 | +1,830,000 | +1,835,000 | +22.5% | 980,000 | +42.7% → -1.9% | -18.8% | -2.6% | 🟡 **GIỮ SHADOW (không đưa Live)** |
| `MB_m1_match2_win_588_0196_m1_match2` | `m1_match2` | `quarantine/` | Trùng SHA-256 (`a1f198d6...`) 100% với `588_0673` | 78d / 78tr | 35.90% | 0.449 | 0.0020 | +5,030,000 | — | +56.1% | 1,325,000 | +51.6% → +51.6% | +62.3% | +29.9% | ⛔ **GIỮ QUARANTINE (bản trùng SHA-256)** |
| `MB_m1_match2_win_42_0097_m1_match2` | `m1_match2` | `quarantine/` | Kiểm toán đơn nháy cũ `-230k` | 80d / 80tr | 32.50% | 0.375 | 0.0508 | +2,800,000 | — | +30.4% | 1,275,000 | +30.4% → +30.4% | +27.5% | +8.4% | ⛔ **GIỮ QUARANTINE (`p = 0.0508 > 0.05`)** |
| `MB_m3_match2_win_264_0283_m3_match2` | `m3_match2` | `quarantine/` | `p_abs=0.5795` (`0` lệnh) | 78d / 78tr | 33.30% | 0.359 | 0.0834 | +2,230,000 | — | +24.9% | 1,210,000 | +7.0% → +42.7% | +4.3% | +6.7% | ⛔ **GIỮ QUARANTINE (`p = 0.0834`, MaxStreak=10d)** |
| `MB_m3_match2_win_87_0060_m3_match2` | `m3_match2` | `retired/` | Hòa vốn `+0 VND` dưới `LIVE-EXACT (date_lag1 MN/MT)` | 80d / 80tr | 23.80% | 0.287 | >0.40 | +0 | — | +0.0% | — | — | — | — | ⛔ **KHÔNG KHÔI PHỤC (0% edge khi chạy Live)** |

> **Tổng kết kho Champion**: Đã khôi phục **2 Champion `m1_match2` bị cách ly oan** (`538_0202`, `588_0673`), giữ nguyên 2 Champion active chuẩn (`572_0205`, `207_0421`) và 1 shadow (`215_0120`), tạo mới toàn bộ file `*_audit.json` chuẩn `v2` (`MULTI_HIT_PER_NUMBER`, `production_safe=true`, `in_sample_overlap_days=0`), và giữ nguyên cách ly toàn bộ 32 model còn lại (kém hiệu quả / không có ý nghĩa thống kê / trùng SHA-256).

---

## 2. Rà Soát & Khắc Phục 6 Lỗi Thực Chiến Trong Chuỗi Live Inference

### 2.1 Nguyên nhân cốt lõi khiến Live Portfolio kém hiệu quả dù Champion lãi `+48%` đến `+74%`

Phân tích đối chiếu chất lượng từng thứ hạng (`Rank #1` vs `Rank #2` vs `Rank #3`) trên 80 phiên OOS thực chiến cho thấy:
- **`572_0205`** (`thr_pct=99.0 → k=1`): **Rank #1 = `+6,400,000 (+69.6%)`** | Rank #2 = **`-1,600,000 (-17.4%)`** | Rank #3 = **`-2,000,000 (-21.7%)`**.
- **`207_0421`** (`thr_pct=99.0 → k=1`): **Rank #1 = `+4,570,000 (+48.5%)`** | Rank #2 = **`-1,430,000 (-15.2%)`** | Rank #3 = **`-1,430,000 (-15.2%)`**.

Mô phỏng tác động của **BUG-2** trên 3 danh mục thực chiến (1 HĐ = 23k/80k, 80 phiên OOS, `M1=572_0205 + M3=207_0421`):

| Danh Mục | Trước Fix (Snapshot 100 số thô → k=2..3) | Sau Fix (Snapshot lọc đúng Gene k=1) | Cải Thiện Thực Tế |
|---|---|---|---|
| **`PF_MB_pa3` (Primary)** | 240 lệnh (3.0/d) · Net **+560k** · ROI **+10.1%** · MaxDD **398k** | 80 lệnh (1.0/d) · Net **+1,280k** · ROI **+69.6%** · MaxDD **115k** | **+129% PnL · 6.9× ROI · -71% MaxDD** |
| **`PF_MB_x2`** | 237 lệnh (3.0/d) · Net **+789k** · ROI **+14.5%** · MaxDD **276k** | 123 lệnh (1.5/d) · Net **+1,491k** · ROI **+52.7%** · MaxDD **161k** | **+89% PnL · 3.6× ROI · -42% MaxDD** |
| **`PF_MB_x7`** | 109 lệnh (1.4/d) · Net **+853k** · ROI **+34.0%** · MaxDD **230k** | 80 lệnh (1.0/d) · Net **+1,280k** · ROI **+69.6%** · MaxDD **115k** | **+50% PnL · 2.0× ROI · -50% MaxDD** |

### 2.2 Danh sách 6 lỗi đã phát hiện & vá triệt để

1. **BUG-1 (P0) — Cộng dồn Drawdown chéo giữa 3 danh mục & nhiễm đỏ chéo (`DRIFT_THROTTLE_RED` ảo)**:
   - *Hiện tượng*: [m1_match2_drift_sentinel.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/m1_match2_drift_sentinel.py) nối toàn bộ PnL của 6 stream (trộn `kVND` với 3 danh mục `VND` trùng ngày) thành `max_cum_dd_vnd = 5,700,155 > 3,000,000`, đồng thời [portfolio_executor.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_executor.py) đọc `drift_status = RED` tổng thay vì nhánh riêng `streams[portfolio_id]`, đe dọa đóng băng toàn bộ `PF_MB_pa3 / x2 / x7` dù cả 3 đều đang `GREEN` (`z_live = +1.27 .. +2.03`).
   - *Bản vá*: Không cộng dồn PnL chồng chéo giữa nhiều luồng (dùng `max` DD theo từng stream); `_resolve_graduated_throttle(portfolio_id)` ưu tiên nhánh `streams[portfolio_id]`.
2. **BUG-2 (P0) — Snapshot danh mục bỏ qua bộ lọc Gene `thr_pct` (lọt Rank #2/#3 âm EV)**:
   - *Hiện tượng*: [component_snapshot.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/component_snapshot.py) ghi cả 100 số thô từ `proba_dict` xuống `cache/portfolio/snapshots/{date}.json`, khiến `PF_MB_pa3` mua 3 số/ngày (bao gồm Rank #2/-17.4% và Rank #3/-21.7%) trên Champion chuẩn `k=1`.
   - *Bản vá*: Bổ sung `_resolve_active_gene_max_k(model_name)` đọc `thr_pct` của Champion active, cắt snapshot đúng giới hạn Gene, bỏ qua khóa nội bộ `_` và lọc bỏ dòng `NO_TRADE` ở nhánh SQL fallback.
3. **BUG-3 (P0) — `CIOConfidenceAdvisor` gộp `oos_audit.jsonl` nhiều Champion không ghi `champion_id`**:
   - *Hiện tượng*: [cio_confidence_advisor.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/cio_confidence_advisor.py) gộp `207_0421` và `215_0120` vào chung một ngưỡng `p_abs` và không ghi `champion_id`; [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) lại cho qua khi `cid is None` (`not cid == True`), làm sai thang xác suất giữa các Champion (đặc biệt khi khôi phục thêm `538_0202`, `588_0673`).
   - *Bản vá*: `CIOConfidenceAdvisor` chỉ đọc `_oos_audit.jsonl` của đúng 1 Champion active theo `ModelRegistry` và đóng dấu `"champion_id"`; `resolve_p_abs()` bắt buộc khớp `champion_id` khi Champion đang chạy đã hiệu chỉnh `p_abs_oos_p10`.
4. **BUG-4 (P1) — `NameError` im lặng trong `run_m1_m2_inference` làm mất `_causal_regime_context`**:
   - *Hiện tượng*: [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) tham chiếu `infer_date` và `self` dù hàm không nhận tham số này, bị `except Exception: pass` nuốt lỗi.
   - *Bản vá*: Thêm tham số tùy chọn `infer_date=None`, loại bỏ `getattr(self, ...)` lỗi, và truyền `infer_date=infer_date` từ [ml_inference_runner.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py).
5. **BUG-5 (P1) — Thứ tự ưu tiên `gene.thr_pct` vs root `threshold_pct` sai lệch**:
   - *Hiện tượng*: [db_persistence.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) chỉ kiểm tra `best_gene` mà bỏ qua `gene` (dẫn tới rơi xuống root `95.0` sai); [reality_gap_evaluator.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) ở nhánh Allocator ưu tiên root `threshold_pct` trước `best_gene`/`gene`.
   - *Bản vá*: Chuẩn hóa thứ tự ưu tiên `best_gene → gene → root thr_pct → root threshold_pct`.
6. **BUG-6 (P1) — Nhánh Polars 2D Fast Path thiếu kiểm tra `target_date` trong cache**:
   - *Hiện tượng*: [feature_building.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/feature_building.py) nạp parquet 2D cũ mà không kiểm tra `target_date in df_infer['date']`, có thể suy luận nhầm ngày cũ.
   - *Bản vá*: Bắt buộc xác thực sự tồn tại của `target_date` trước khi dùng Polars 2D cache, tự động fallback sang `FeatureEngineer.build_dataset(..., forced_inference_date=target_date)`.

### 2.3 Các hạng mục đã kiểm tra và xác nhận SẠCH (không có bug)
- **Tính đồng nhất `year` và `MN/MT` `date_lag1`**: Live `day_X` có đầy đủ `year=2026`, `MN cols sum=3000.0`, `MT cols sum=3000.0`, `0` cột thiếu so với `df_train`, `0` NaN trên `regime_dim_0..15`.
- **`B2_Calibrator` vs `db_persistence.py`**: Đã dùng `_raw_probas` để so `p_abs` ở tầng L1 nên không bị nén xác suất gây `NO_TRADE` giả.
- **`grading_engine.py`**: Chấm đúng đa nháy (`actuals.count(p)`) cho cả `match2` và danh mục `PF_MB_*`.

---

## 3. Liên Kết File Đã Cập Nhật & Kiểm Chứng
- Bộ test TDD mới: [test_live_inference_champion_audit_fixes.py](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_live_inference_champion_audit_fixes.py)
- Cấu hình Champion & Grandfathering: [trade_champions.json](file:///e:/GrowMindset/Dinh%20so/config/trade_champions.json), [evolution_engine.yaml](file:///e:/GrowMindset/Dinh%20so/config/evolution_engine.yaml)
- Cache thực chiến đã làm mới: [cio_confidence_thresholds.json](file:///e:/GrowMindset/Dinh%20so/cache/cio_confidence_thresholds.json), [m1_match2_drift_report.json](file:///e:/GrowMindset/Dinh%20so/cache/m1_match2_drift_report.json)
