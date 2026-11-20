# Sprint Plan: Module M3 Revival & Forensic Hardening
> **Dự án:** Dinh So — Evolutionary RL & Quantitative ML Lottery Trading  
> **Chuyên đề:** Thực thi Phục hồi & Khắc phục 17 Tử huyệt Module M3  
> **PRD Nguồn:** [`docs/planning/prd-m3-revival-and-hardening.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/planning/prd-m3-revival-and-hardening.md)  
> **Báo cáo Pháp y:** [`docs/analysis/features/m3-end-to-end-bugs-forensic-report.md`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/analysis/features/m3-end-to-end-bugs-forensic-report.md)  
> **Hợp đồng Nghiệm thu:** [`docs/planning/requirement-contract-m3-revival.json`](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/planning/requirement-contract-m3-revival.json)  
> **Phiên bản:** v1.0.0  
> **Trạng thái:** Sẵn sàng thực thi (Ready for Implementation)  

---

## 📋 BẢNG THEO DÕI CÁC TÁC VỤ SIÊU NHỎ (TASK TRACKER TABLE)

| Task ID | Phân loại | Tệp can thiệp chính | Mô tả tác vụ chi tiết | Lệnh kiểm thử xác minh | Trạng thái |
|:---:|:---:|---|---|---|:---:|
| **TASK-M3-01** | Data Engine | `src/scripts/settle_vltk_signals.py` | Sửa parser: hỗ trợ cả `dict` (lấy keys) và `list` để không ép `hits = 0` | `pytest tests/unit/test_m3_settlement_parser.py` | ✅ Done |
| **TASK-M3-02** | Database Schema | `src/data/database.py` | Thêm cột `region` vào `VLTKSignal` & cập nhật `UniqueConstraint` 4 trường | `python -c "from src.data.database import VLTKSignal; print(hasattr(VLTKSignal, 'region'))"` | ✅ Done |
| **TASK-M3-03** | Data Engine | `src/scripts/generate_daily_vltk.py` | Tạo service sinh VLTK hàng ngày cho 5 Base Engines (`NUM`, `WX`, `LS`, `MH`, `IC`) | `python -m src.scripts.generate_daily_vltk --test` | ✅ Done |
| **TASK-M3-04** | Orchestrator | `src/orchestrator.py`, `src/dinhso_engine.py` | Đấu nối `generate_daily_vltk` vào pipeline ngay sau `bulk_scrape` | `grep "generate_daily_vltk" src/orchestrator.py` | ✅ Done |
| **TASK-M3-05** | Data Engine | `src/scripts/backfill_vltk_gap.py` | Viết & chạy script backfill 145 ngày từ 15/06/2026 đến nay cho `table_vltk_signals` | `python -c "import sqlite3; c=sqlite3.connect('dinhso.db').cursor(); print(c.execute('SELECT count(*) FROM table_vltk_signals WHERE date >= \"2026-06-16\"').fetchone()[0])"` | ✅ Done |
| **TASK-M3-06** | Data Engine | `src/data/export_to_parquet.py` | Dump lại dữ liệu đầy đủ sang `docs/data/table_vltk_signals.parquet` | `python -c "import pandas as pd; df=pd.read_parquet('docs/data/table_vltk_signals.parquet'); assert len(df) > 18020"` | ✅ Done |
| **TASK-M3-07** | Feature Eng | `src/strategy/feature_engineer.py` | Nạp tín hiệu ngày hiện tại $T$ (`m3_*_current`) bên cạnh các độ trễ lag1..3 | `pytest tests/unit/test_m3_feature_engineer.py` | ✅ Done |
| **TASK-M3-08** | Router | `src/strategy/vltk/consensus_router.py` | Lọc theo `date` và `region`, kích hoạt lại biểu quyết của 5 Base Engines | `pytest tests/unit/test_m3_consensus_router.py` | ✅ Done |
| **TASK-M3-09** | Combo Layer 2 | `src/strategy/combo_score_exporter.py` | Tái xuất `scores_history.parquet` khôi phục phương sai tín hiệu `score_m3_match2` | `python -c "import pandas as pd; df=pd.read_parquet('cache/combo_scores/scores_history.parquet'); assert df['score_m3_match2'].std() > 0.03"` | ✅ Done |
| **TASK-M3-10** | Architecture | `src/pipeline/model_inference.py` | Khai tử `run_m3_on_the_fly()`, chuyển toàn bộ M3 sang `load_m1_m2_models()` | `grep -n "run_m3_on_the_fly" src/pipeline/model_inference.py` (deprecated/removed) | ✅ Done |
| **TASK-M3-11** | Persistence | `src/pipeline/db_persistence.py` | Sửa logic mapping điểm tin cậy: không để `confidence_score` fallback về 0.0000 | `pytest tests/unit/test_m3_persistence_confidence.py` | ✅ Done |
| **TASK-M3-12** | Console Safety | `src/strategy/inference_m3_top.py` | Xóa bỏ emoji `\U0001f52e` và cấu hình an toàn console UTF-8 | `python -m src.strategy.inference_m3_top --dry-run` | ✅ Done |
| **TASK-M3-13** | 3D Fallback | `src/pipeline/model_inference.py` | Xử lý an toàn khi thiếu center models, cảnh báo rõ ràng thay vì silent fail | `pytest tests/unit/test_m3_3d_fallback.py` | ✅ Done |
| **TASK-M3-14** | MLOps Trainer | `src/strategy/trainers/base_stream_trainer.py` | Tiêm `feature_weights = 15.0` cho các cột `m3_` ở cả fit vòng ngoài và inner CV | `pytest tests/unit/test_m3_feature_weights.py` | ✅ Done |
| **TASK-M3-15** | MLOps Artifacts| `src/strategy/trainers/base_stream_trainer.py` | Bắt buộc xuất `_pca_encoder.pkl` và `_regime_scaler.pkl` cho M3 Champion | `pytest tests/unit/test_m3_artifact_packaging.py` | ✅ Done |
| **TASK-M3-16** | MLOps Trainer | `src/scripts/train_m3_match2_revival.py` | Chạy huấn luyện WFO sạch rò rỉ `year` cho `m3_match2`, sinh Champion mới | `python -c "import glob; assert len(glob.glob('models_champion/MB_m3_match2_*_pca_encoder.pkl')) > 0"` | ✅ Done |
| **TASK-M3-17** | MLOps Trainer | `src/strategy/trainers/trainer_combo_meta.py` | Huấn luyện lại `m3_combo2` trên ma trận scores Layer 2 đã phục hồi phương sai | `python -c "import glob; assert len(glob.glob('models_champion/MB_m3_combo2_*.json')) > 0"` | ✅ Done |
| **TASK-M3-18** | Risk Gate | `src/strategy/cio_confidence_advisor.py` | Quét OOS Win Rate Scan, giải phóng `m3_combo2` khỏi $p\_abs = 1.0 \to 0.515$ | `python -c "import json; d=json.load(open('cache/cio_confidence_thresholds.json')); assert d.get('m3_combo2', {}).get('p_abs', 1.0) < 0.60"` | ✅ Done |
| **TASK-M3-19** | Portfolio & VLTK| `src/strategy/vltk/portfolio_optimizer.py` | Chuẩn hóa đơn giá và odds theo `payout_config.json`, loại bỏ hardcode 23k | `pytest tests/unit/test_m3_portfolio_optimizer.py` | ✅ Done |
| **TASK-M3-20** | Full QA Gate | `tests/test_m3_revival_qa_pro.py` | Chạy toàn bộ 20 bài kiểm thử End-to-End chứng nhận nghiệm thu Module M3 | `pytest tests/test_m3_revival_qa_pro.py -v` | ✅ Done |

---

## 🎯 CHI TIẾT CÁC GIAI ĐOẠN THỰC THI (5 PHASES)

### Phase 1: Nền Tảng Dữ Liệu & Chuẩn Hóa Lược Đồ (Tasks M3-01 đến M3-06)
- **Mục tiêu cốt lõi:** Chấm dứt tình trạng đóng băng dữ liệu 145 ngày, sửa lỗi ép kiểu `hit_count = 0`, mở khóa đa vùng miền MB/MT/MN.
- **Kịch bản kiểm tra:**
  1. Chạy unit test parser với cả chuỗi `{"03": {"s": "tag"}}` và `["03", "12"]`. Assert `hit_count > 0`.
  2. Migration SQLite `ALTER TABLE table_vltk_signals ADD COLUMN region VARCHAR(10) DEFAULT 'MB'`.
  3. Chạy `backfill_vltk_gap.py`: Tổng số dòng trong `table_vltk_signals` tăng từ 18,020 lên $\ge 18,745$ dòng.

### Phase 2: Khôi Phục Đặc Trưng & Đồng Thuận Toàn Cục (Tasks M3-07 đến M3-09)
- **Mục tiêu cốt lõi:** Ma trận đặc trưng phản ánh đúng tín hiệu của ngày đích $T$; 5 Base Engines có tiếng nói trong Consensus; Layer 2 Combo có độ phân tách tín hiệu.
- **Kịch bản kiểm tra:**
  1. Kiểm tra cột `m3_WX_BongDuong` (current) và `m3_WX_BongDuong_lag1` trong `FeatureEngineer.build_dataset()`.
  2. Chạy `ConsensusRouter.calculate_consensus()`: Danh sách `voted_by` có sự góp mặt của `WX`, `LS`, `NUM`, `MH`, `IC`.
  3. Kiểm tra độ lệch chuẩn của `score_m3_match2`: $std \ge 0.035$ (chấm dứt phẳng lì $0.0024$).

### Phase 3: Thống Nhất Kiến Trúc Suy Luận (Tasks M3-10 đến M3-13)
- **Mục tiêu cốt lõi:** Xóa bỏ hoàn toàn hiện tượng phân liệt kiến trúc (Dual Inference); M3 chạy thuần nhất qua `ModelRegistry` và WFO Champion.
- **Kịch bản kiểm tra:**
  1. Gọi `run_m1_m2_inference()`: Model M3 trả về danh sách Allocate với `confidence > 0` và số Allocate không bị ép về `94`.
  2. Bảng `table_model_signals`: Bản ghi của `m3_match2` và `m3_combo2` có `confidence_score` ghi nhận đúng xác suất (ví dụ: `0.5342`).

### Phase 4: Huấn Luyện Máy Học & Tiêm Trọng Số (Tasks M3-14 đến M3-17)
- **Mục tiêu cốt lõi:** Đào tạo ra thế hệ Champion M3 mới có sử dụng biến M3 thật sự; kèm đầy đủ file `_pca_encoder.pkl`.
- **Kịch bản kiểm tra:**
  1. Đọc cây quyết định mới của `m3_match2`: Có $\ge 5$ nút phân nhánh sử dụng các đặc trưng `m3_*`.
  2. File `models_champion/MB_m3_match2_*_pca_encoder.pkl` tồn tại và nạp thành công.
  3. `m3_combo2` mới có PnL $> 0$ trong tập Holdout.

### Phase 5: Tái Hiệu Chuẩn Risk Gate & Nghiệm Thu Toàn Diện (Tasks M3-18 đến M3-20)
- **Mục tiêu cốt lõi:** Giải phóng `m3_combo2` khỏi khóa tử vong $1.0$; vượt qua toàn bộ 20 bài kiểm thử nghiệm thu.
- **Kịch bản kiểm tra:**
  1. File `cio_confidence_thresholds.json` có `m3_combo2.p_abs <= 0.535`.
  2. Chạy giả lập live trading: `m3_combo2` có trạng thái `ACTIVE` và vào lệnh bình thường khi xác suất vượt ngưỡng.
  3. Toàn bộ test suite `pytest tests/test_m3_revival_qa_pro.py` đạt 100% Green.

---

## 🔒 TIÊU CHÍ HOÀN THÀNH (DEFINITION OF DONE - DOD)
- [x] 0 lỗi ép kiểu đối soát (`hits` tính chuẩn xác cho cả dict và list).
- [x] Bảng `table_vltk_signals` có cột `region` và liên tục dữ liệu từ 2026-06-15 đến nay.
- [x] File `docs/data/table_vltk_signals.parquet` được làm mới.
- [x] Champion `m3_match2` mới có dùng biến M3 trong cây và có kèm `_pca_encoder.pkl`.
- [x] Champion `m3_combo2` thoát khỏi khóa tử vong $p\_abs = 1.0$.
- [x] `scores_history.parquet` có độ lệch chuẩn `score_m3_match2` $\ge 0.035$.
- [x] Toàn bộ 20 bài kiểm thử trong `tests/test_m3_revival_qa_pro.py` vượt qua 100%.
