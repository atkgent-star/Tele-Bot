# Product Requirements Document (PRD): M3 Revival & Forensic Hardening
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** Phục hồi toàn diện & Khắc phục triệt để 17 Tử huyệt Module M3 (Autoregressive VLTK & Ecosystem)  
> **Tài liệu tham chiếu:** [`docs/analysis/features/m3-end-to-end-bugs-forensic-report.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m3-end-to-end-bugs-forensic-report.md)  
> **Phiên bản:** v1.0.0 (Bilingual Standard)  
> **Trạng thái:** Approved by ABI Architecture Council  

---

## 1. Feature Overview (English — For AI Agent)
**Feature Name**: Module M3 (Autoregressive VLTK Feedback, M3_Match2, M3_Combo2, M3_Top) End-to-End Revival & Hardening.  
**Goal**: Completely eliminate all 17 forensic defects discovered in Module M3, bridge the 145-day data blackout, standardize data structures (Dict vs List), enable multi-region support (MB/MT/MN), restore signal variance in Layer 2 Combo datasets, abolish architectural dual-inference split-brain, inject feature weights ($fw=15.0$) to end tree collapse on static number `94`, and unfreeze `m3_combo2` by recalibrating CIO Risk Gate threshold $p\_abs$ from $1.0$ down to viable breakeven ranges.  
**Target Users**: Quantitative Trading Engine, Automated Daily Orchestrator, Telegram Broadcast Bot, Risk Advisory System.

### User Stories (English)
- **US-M3-01**: As an MLOps automated pipeline, I want daily draw results to automatically trigger VLTK signal generation for day $T$ and settle previous day $T-1$ signals accurately, so that feature matrices are never starved of data.
- **US-M3-02**: As the feature engineering pipeline, I want VLTK signals to be ingested in both Dictionary and List formats, so that settlement never coerces actual winning hits to zero.
- **US-M3-03**: As the multi-region inference system, I want `table_vltk_signals` to support a `region` column (`MB`, `MT`, `MN`), so that Central and Southern draws can participate in metaphysical momentum modeling.
- **US-M3-04**: As a machine learning model trainer, I want M3 features to receive a $15.0\times$ feature weight boost during XGBoost training and require `_pca_encoder.pkl` serialization, so that decision trees branch on real metaphysical momentum instead of collapsing into static fallback number `94`.
- **US-M3-05**: As the live trading coordinator, I want a single unified inference path for M3 via `ModelRegistry` (abolishing disjoint on-the-fly execution), so that predictions and confidence scores are consistent and auditable.

---

## 2. Mô Tả Tính Năng (Vietnamese — For Developers)
**Tên tính năng**: Đại phẫu & Hồi sinh toàn diện Module M3 (Autoregressive VLTK, M3_Match2, M3_Combo2, M3_Top).  
**Mục tiêu**: Loại bỏ triệt để 17 tử huyệt kỹ thuật đã được bóc tách trong Báo cáo Pháp y M3, chấm dứt tình trạng đóng băng dữ liệu 145 ngày, sửa lỗi ép kiểu đối soát phá hủy nhãn Hit thưởng, mở rộng lược đồ hỗ trợ đa vùng miền, khôi phục phương sai điểm số cho Layer 2 Combo, chấm dứt hiện tượng phân liệt kiến trúc (Dual Inference), tiêm trọng số $fw=15.0$ để chấm dứt việc cây sụp đổ vào số tĩnh `94`, và giải phóng `m3_combo2` khỏi khóa tử vong $p\_abs = 1.0$.  
**Đối tượng sử dụng**: Đường ống MLOps tự động, Bộ chỉ huy A_Allocator 2.0, CIO Risk Gate, Bot Telegram và Nhà đầu tư định lượng.

### User Stories (Vietnamese)
- **US-M3-01**: Là hệ thống MLOps tự động, tôi muốn mỗi khi có kết quả quay thưởng mới, hệ thống tự động sinh tín hiệu VLTK cho ngày $T$ và đối soát ngày $T-1$, để ma trận đặc trưng luôn có dữ liệu sống hàng ngày.
- **US-M3-02**: Là đường ống trích xuất đặc trưng, tôi muốn hàm đối soát chấp nhận cả kiểu dữ liệu Dictionary lẫn List, để không bao giờ bị ép nhầm số nháy Hit về 0.
- **US-M3-03**: Là hệ thống dự báo đa vùng miền, tôi muốn bảng `table_vltk_signals` có cột `region` (`MB`, `MT`, `MN`), để mở khóa dự báo VLTK cho Miền Trung và Miền Nam.
- **US-M3-04**: Là huấn luyện viên máy học WFO, tôi muốn các đặc trưng M3 được tiêm trọng số $fw = 15.0$ và bắt buộc lưu file `_pca_encoder.pkl`, để cây quyết định phân nhánh trên tín hiệu thực chiến thay vì sụp đổ vào số tĩnh `94`.
- **US-M3-05**: Là bộ điều phối giao dịch trực tiếp, tôi muốn M3 chỉ có 1 luồng suy luận duy nhất qua `ModelRegistry` (khai tử luồng On-the-fly chắp vá), để điểm tin cậy và số Allocate luôn đồng nhất và minh bạch.

---

## 3. Technical Requirements (English — For AI Agent)

### Functional Requirements
- **REQ-M3-F01 (Settlement Type Safety)**: The function `settle_table()` in `src/scripts/settle_vltk_signals.py` SHALL handle both JSON Dictionary (`{"03": {"s": "..."}}`) and JSON List (`["03", "12"]`) by parsing signal tokens as `list(signals.keys())` if `isinstance(signals, dict)`.
- **REQ-M3-F02 (Database Schema Multi-Region)**: The SQLAlchemy model `VLTKSignal` in `src/data/database.py` SHALL include `region = Column(String(10), default='MB', index=True)` and update `UniqueConstraint('date', 'region', 'engine', 'variant', name='_date_region_engine_variant_uc')`.
- **REQ-M3-F03 (Automated Daily VLTK Generation)**: `src/orchestrator.py` and `src/dinhso_engine.py` SHALL trigger `generate_daily_vltk_signals(today_date, prev_special, region)` immediately after `bulk_scrape`, producing 5 records (`NUM`, `WX`, `LS`, `MH`, `IC`) per region per draw day.
- **REQ-M3-F04 (Historical Backfill)**: The gap from `2026-06-15` to current date SHALL be completely backfilled into `table_vltk_signals` and exported to `docs/data/table_vltk_signals.parquet`.
- **REQ-M3-F05 (Target Day T Signal Inclusion)**: `FeatureEngineer.build_dataset()` SHALL extract `vltk_dict.get(date_str)` as current signals (`row[f"{m3_key}"] = 1 if num_str in signals_curr else 0`) in addition to rolling lags ($T-1, T-2, T-3$).
- **REQ-M3-F06 (Consensus Router Active Restoration)**: `ConsensusRouter.calculate_consensus()` SHALL filter by both `date == date_str` and `region == region`, actively incorporating base engine votes when data is present.
- **REQ-M3-F07 (Signal Variance Recovery in Combo)**: `ComboScoreExporter.export_historical_scores()` SHALL be executed over the restored dataset so that `score_m3_match2` standard deviation exceeds $0.05$ (recovering dynamic range from $0.0024$).
- **REQ-M3-F08 (Architectural Unification)**: `run_m3_on_the_fly()` in `src/pipeline/model_inference.py` SHALL be completely retired. All M3 streams (`m3_match2`, `m3_combo2`, `m3_top2`) SHALL execute exclusively through `load_m1_m2_models()` via `ModelRegistry`.
- **REQ-M3-F09 (Feature Weights Injection)**: `BaseStreamTrainer` fit parameters SHALL inject `feature_weights = 15.0` for all feature columns matching `m3_` when `self.module_name in ("m1", "m2", "m3")`.
- **REQ-M3-F10 (PCA Encoder Guard)**: When saving M3 Champion artifacts, `_pca_encoder.pkl` and `_regime_scaler.pkl` MUST be persisted to `models_champion/` alongside the `.json` tree dump.
- **REQ-M3-F11 (Risk Gate Recalibration)**: `cio_confidence_thresholds.json` SHALL reset `m3_combo2` `p_abs` from `1.0` to the calibrated OOS percentile value between `0.510` and `0.535`.
- **REQ-M3-F12 (Windows Unicode Safety)**: All terminal print statements in M3 inference and evaluation SHALL use standard ASCII or UTF-8 safe logging to prevent `UnicodeEncodeError: 'charmap'` crashes on Windows console.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese — For Developers)

### Quy Tắc Xử Lý Dữ Liệu
1. **Quy tắc an toàn ép kiểu:** Khi bóc tách chuỗi JSON `signal_list`, bắt buộc kiểm tra kiểu: nếu là `dict` thì lấy danh sách key `list(dict.keys())`; nếu là `list` thì giữ nguyên; nếu rỗng hoặc lỗi thì trả về `[]`. Tuyệt đối không để `hits = 0` do sai kiểu dữ liệu.
2. **Quy tắc bảo toàn đa miền:** Mọi câu lệnh truy vấn `VLTKSignal` bắt buộc phải có điều kiện lọc theo `region`. Không được hardcode `'MB'` trong logic nghiệp vụ.
3. **Quy tắc bảo toàn tính nhân quả:** Tín hiệu VLTK gieo cho ngày $T$ sinh ra từ giải đặc biệt ngày $T-1$ là hoàn toàn nhân quả, không bị rò rỉ dữ liệu tương lai. Do đó, ma trận ngày $T$ phải được nạp cả tín hiệu ngày $T$ (`m3_*_current`) làm biến độc lập chính, kết hợp với các biến độ trễ ($T-1, T-2, T-3$).

### Luồng Nghiệp Vụ Tác Chiến Hàng Ngày
```
18:40 Cào giải DailyDraw MB/MT/MN
  │
  ├── 1. Đối soát hit_count ngày T-1 (settle_vltk_signals) -> hỗ trợ cả Dict & List
  ├── 2. Lấy Giải Đặc Biệt ngày T-1 sinh 5 bộ tín hiệu M3 ngày T (DailyVLTKGenerator)
  ├── 3. Lưu vào table_vltk_signals và đồng bộ docs/data/table_vltk_signals.parquet
  │
19:00 Suy luận tự động (ML Inference)
  │
  ├── Nạp Champion WFO M3 qua ModelRegistry (Chấm dứt hoàn toàn On-The-Fly)
  ├── Áp dụng đúng _pca_encoder.pkl và _encode_maps.json (Chống sụp đổ số 94)
  ├── So khớp ngưỡng CIO Gate p_abs (m3_combo2: 0.515, m3_match2: 0.503)
  └── Lưu vào table_model_signals với điểm tin cậy thực tế (confidence > 0)
```

---

## 5. Goals & Success Metrics

| Chỉ số (KPI) | Hiện trạng (Trước phẫu thuật) | Mục tiêu Cam kết (Sau phục hồi) |
|---|---|---|
| **Dữ liệu `table_vltk_signals`** | Đóng băng tại 15/06/2026 (18,020 dòng) | **100% liên tục đến ngày hiện tại (≥ 18,800 dòng)** |
| **Tỷ lệ nhận diện đối soát M3** | 0% (Ép chết `hits = 0` do lỗi `dict`) | **100% tính đúng số nháy Hit thực tế** |
| **Hỗ trợ Đa vùng miền (MT/MN)** | 0% (Không có cột `region`) | **100% hỗ trợ đầy đủ MB, MT, MN** |
| **Số biến M3 được cây quyết định dùng** | 0/15 biến (Model rỗng) | **≥ 8/15 biến M3 xuất hiện trong splits** |
| **Hiện tượng sụp đổ số tĩnh `94`** | Allocate duy nhất số 94 trong 29/33 ngày | **Triệt tiêu 100% (Phân bổ linh hoạt theo xác suất)** |
| **Trạng thái `m3_combo2` tại Risk Gate** | 33/34 ngày `NO_TRADE` ($p\_abs = 1.0$) | **Giải phóng khỏi khóa tử vong ($p\_abs \in [0.510, 0.535]$)** |
| **Độ lệch chuẩn điểm `score_m3_match2`** | $0.0024$ (Sụp đổ phương sai quanh 0.500) | **$\ge 0.0500$ (Khôi phục độ phân tách tín hiệu)** |
| **Tính nhất quán kiến trúc Inference** | Phân liệt (WFO vs On-the-fly) | **100% hợp nhất về ModelRegistry duy nhất** |

---

## 6. Feature Breakdown (Epics & User Stories)

### Epic E-M3-01: Data Engine & Database Schema Modernization (P0)
- **US-M3-01**: Sửa lỗi parser trong `settle_vltk_signals.py` chấp nhận `dict` và `list`.
- **US-M3-02**: Thêm cột `region` vào `table_vltk_signals` trong `src/data/database.py` và cập nhật UniqueConstraint.
- **US-M3-03**: Xây dựng service sinh VLTK tự động `generate_daily_vltk_signals` và tích hợp vào `orchestrator.py` & `dinhso_engine.py`.
- **US-M3-04**: Viết và chạy script `src/scripts/backfill_vltk_history_gap.py` bù đắp dữ liệu 145 ngày từ 15/06/2026 đến nay.
- **US-M3-05**: Cập nhật `export_to_parquet.py` làm mới `docs/data/table_vltk_signals.parquet`.

### Epic E-M3-02: Feature Engineering & Consensus Restoration (P0)
- **US-M3-06**: Bổ sung tín hiệu ngày đích $T$ (`m3_*_current`) vào ma trận đặc trưng của `src/strategy/feature_engineer.py`.
- **US-M3-07**: Khôi phục 5 Base Engines trong `src/strategy/vltk/consensus_router.py` với bộ lọc ngày và vùng miền.
- **US-M3-08**: Chạy tái xuất ma trận điểm `cache/combo_scores/scores_history.parquet` khôi phục phương sai tín hiệu cho Layer 2 Combo.

### Epic E-M3-03: Architectural Unification & Inference Hardening (P0)
- **US-M3-09**: Khai tử hàm `run_m3_on_the_fly()` và class `M3TopInference` trong `src/pipeline/model_inference.py`.
- **US-M3-10**: Quy chuẩn toàn bộ suy luận M3 về `load_m1_m2_models()` và `ModelRegistry`.
- **US-M3-11**: Khắc phục lỗi ghi nhận điểm tin cậy `confidence_score = 0.0000` trong `src/pipeline/db_persistence.py`.
- **US-M3-12**: Dọn dẹp lỗi Unicode emoji `\U0001f52e` trên Windows console.
- **US-M3-13**: Chuẩn hóa luồng fallback 3D khi thiếu center models.

### Epic E-M3-04: MLOps Training & Feature Weights Injection (P1)
- **US-M3-14**: Tiêm trọng số $fw = 15.0$ cho các biến `m3_` trong `src/strategy/trainers/base_stream_trainer.py`.
- **US-M3-15**: Bắt buộc lưu trữ `_pca_encoder.pkl` và `_regime_scaler.pkl` cho M3 Champion trong `models_champion/`.
- **US-M3-16**: Tái huấn luyện WFO cho `m3_match2` và `m3_combo2` trên tập dữ liệu đã phục hồi.
- **US-M3-17**: Chuẩn hóa `portfolio_optimizer.py` và `meta_learner.py` theo `payout_config.json` và B1 16D Regime Vectors.

### Epic E-M3-05: CIO Risk Gate Recalibration (P0)
- **US-M3-18**: Tái quét OOS Win Rate Scan cho `m3_combo2`, hạ $p\_abs$ từ $1.0$ xuống khoảng $[0.510, 0.535]$.
- **US-M3-19**: Cập nhật `cache/cio_confidence_thresholds.json` và kiểm thử End-to-End.

---

## 7. Use Cases Chi Tiết

### Use Case UC-M3-01: Tự Động Sinh & Đối Soát Tín Hiệu Hàng Ngày
- **Actor:** Orchestrator Daemon (`src/orchestrator.py`).
- **Preconditions:** Cào số giải đặc biệt 5 số hôm nay thành công.
- **Main Flow:**
  1. Orchestrator gọi `settle_table()` đối soát ngày hôm trước, trích xuất key nếu `signal_list` là `dict`, cập nhật `hit_count` thực.
  2. Orchestrator gọi `generate_daily_vltk_signals()` truyền giải đặc biệt hôm nay và mã vùng `MB`.
  3. 5 Engine sinh tín hiệu tương ứng cho ngày mai, lưu vào `table_vltk_signals` với `date = tomorrow`, `hit_count = -1`.
  4. Hệ thống dump dữ liệu ra file `docs/data/table_vltk_signals.parquet`.
- **Postconditions:** Không có dòng nào bị ép `hit_count = 0` sai; ma trận Parquet có đủ dữ liệu cho ngày mai.

### Use Case UC-M3-02: Suy Luận Hợp Nhất M3 Live (Zero Split-Brain)
- **Actor:** Inference Runner (`src/pipeline/model_inference.py`).
- **Preconditions:** Đã có kết quả mở thưởng và file Champion `models_champion/MB_m3_match2_*.json`.
- **Main Flow:**
  1. `run_inference_all_modules()` gọi `load_m1_m2_models()` nạp model `m3_match2` và file `_pca_encoder.pkl`.
  2. Áp dụng PCA Encoder chuyển đổi đặc trưng chiều cao sang `pca_dim_0..4` (không bị ép về 0.0).
  3. XGBoost Booster dự báo xác suất cho 100 số từ 00 đến 99.
  4. Bộ lọc so sánh xác suất với ngưỡng `p_abs` từ `_threshold.json`.
  5. Ghi nhận vào `table_model_signals` với `confidence_score` thực (ví dụ: `0.5420`).
- **Postconditions:** Model không bị ép Allocate duy nhất số `94`; điểm tin cậy ghi nhận chuẩn xác.

---

## 8. Non-Functional Requirements (NFRs)

### Performance & Latency
- **NFR-M3-P01**: Thời gian sinh tín hiệu 5 Engine VLTK hàng ngày SHALL be $< 500\text{ms}$.
- **NFR-M3-P02**: Thời gian đối soát batch 1,000 bản ghi VLTK SHALL be $< 2.0\text{s}$.
- **NFR-M3-P03**: Thời gian inference của M3 qua `ModelRegistry` SHALL be $< 350\text{ms}$.

### Reliability & Resilience
- **NFR-M3-R01**: Zero Unicode Crash: Mọi câu lệnh in terminal MUST safe-encode với UTF-8 trên Windows.
- **NFR-M3-R02**: Type Resilience: Parser `signal_list` MUST xử lý an toàn cả String, List, Dict, None mà không bao giờ ném Exception.

---

## 9. Acceptance Sign-Off & Next Steps
- [ ] Product Manager / Quant Council Lead: Approved
- [ ] MLOps / Core Developer Lead: Ready to Implement
- [ ] QA Pro Lead: Ready for Verification via `docs/planning/requirement-contract-m3-revival.json`
