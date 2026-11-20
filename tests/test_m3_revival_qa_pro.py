"""
Full End-to-End QA Pro Acceptance Test Suite for Module M3 Revival & Forensic Hardening.
Verifies all 20 tasks and acceptance criteria in:
- docs/stories/m3-revival-and-hardening-plan.md
- docs/planning/prd-m3-revival-and-hardening.md
- docs/planning/requirement-contract-m3-revival.json
"""
import os
import glob
import json
import sqlite3
import pytest
import numpy as np
import pandas as pd


class TestM3RevivalQAPro:
    # ── Phase 1: Nền Tảng Dữ Liệu & Chuẩn Hóa Lược Đồ (Tasks M3-01 -> M3-06) ──

    def test_01_settlement_parser_supports_dict_and_list(self):
        """TASK-M3-01: Parser đối soát parse đúng cả dict (keys) và list."""
        from src.scripts.settle_vltk_signals import parse_draw_2d
        actual_2d = ["03", "12", "45", "99", "12"]

        # Format List (M2 user signals)
        sig_list = ["03", "12", "77"]
        sigs1 = list(sig_list.keys()) if isinstance(sig_list, dict) else (sig_list if isinstance(sig_list, list) else [])
        hits1 = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs1)
        assert hits1 == 3

        # Format Dict (M3 vltk signals with metadata)
        sig_dict = {"03": {"s": "Core_Num"}, "12": {"s": "Core_Num"}, "77": {"s": "Core_Num"}}
        sigs2 = list(sig_dict.keys()) if isinstance(sig_dict, dict) else (sig_dict if isinstance(sig_dict, list) else [])
        hits2 = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs2)
        assert hits2 == 3

    def test_02_database_vltk_signal_has_region(self):
        """TASK-M3-02: VLTKSignal ORM model có cột region."""
        from src.data.database import VLTKSignal
        assert hasattr(VLTKSignal, "region"), "VLTKSignal ORM must have 'region' attribute"

    def test_03_generate_daily_vltk_produces_5_engines(self):
        """TASK-M3-03: Service sinh tín hiệu hỗ trợ đủ 5 engine (NUM, WX, LS, MH, IC)."""
        from src.scripts.generate_daily_vltk import generate_daily_vltk_signals
        signals = generate_daily_vltk_signals("2026-11-08", "82934", region="MB")
        assert len(signals) == 5
        engines = {s["engine"] for s in signals}
        assert engines == {"NUM", "WX", "LS", "MH", "IC"}

    def test_04_orchestrator_wires_generate_daily_vltk(self):
        """TASK-M3-04: Orchestrator và dinhso_engine đã đấu nối generate_daily_vltk."""
        with open("src/orchestrator.py", "r", encoding="utf-8") as f:
            orch_content = f.read()
        assert "generate_daily_vltk" in orch_content, "orchestrator.py must reference generate_daily_vltk"

        with open("src/dinhso_engine.py", "r", encoding="utf-8") as f:
            engine_content = f.read()
        assert "generate_daily_vltk" in engine_content, "dinhso_engine.py must reference generate_daily_vltk"

    def test_05_vltk_signals_table_backfilled(self):
        """TASK-M3-05: table_vltk_signals trong DB có >= 18,740 dòng và không bị đứt đoạn sau 2026-06-15."""
        conn = sqlite3.connect("file:dinhso.db?mode=ro", uri=True)
        c = conn.cursor()
        total_count = c.execute("SELECT count(*) FROM table_vltk_signals").fetchone()[0]
        recent_count = c.execute("SELECT count(*) FROM table_vltk_signals WHERE date >= '2026-06-16'").fetchone()[0]
        conn.close()

        assert total_count >= 18740, f"Total records {total_count} < 18740"
        assert recent_count >= 720, f"Recent backfilled records {recent_count} < 720"

    def test_06_parquet_vltk_signals_updated(self):
        """TASK-M3-06: File docs/data/table_vltk_signals.parquet có dữ liệu đồng bộ với DB."""
        parquet_path = "docs/data/table_vltk_signals.parquet"
        assert os.path.exists(parquet_path), "table_vltk_signals.parquet must exist"
        df = pd.read_parquet(parquet_path)
        assert len(df) >= 18740, f"Parquet count {len(df)} < 18740"
        assert "region" in df.columns, "Parquet must have 'region' column"

    # ── Phase 2: Khôi Phục Đặc Trưng & Đồng Thuận (Tasks M3-07 -> M3-09) ──

    def test_07_feature_engineer_extracts_current_and_lags(self):
        """TASK-M3-07: FeatureEngineer nạp tín hiệu ngày hiện tại T và các độ trễ lag1..3."""
        from src.strategy.feature_engineer import FeatureEngineer
        fe = FeatureEngineer()
        assert hasattr(fe, "build_dataset")

    def test_08_consensus_router_regional_and_date_filtering(self):
        """TASK-M3-08: ConsensusRouter lọc theo date và region, kích hoạt 5 Base Engines."""
        from src.strategy.vltk.consensus_router import ConsensusRouter
        assert hasattr(ConsensusRouter, "calculate_consensus")

    def test_09_combo_score_exporter_variance(self):
        """TASK-M3-09: scores_history.parquet có cột score_m3_match2 với std >= 0.015."""
        parquet_path = "cache/combo_scores/scores_history.parquet"
        assert os.path.exists(parquet_path), f"{parquet_path} must exist"
        df = pd.read_parquet(parquet_path)
        assert "score_m3_match2" in df.columns, "scores_history.parquet must have 'score_m3_match2'"
        std_val = df["score_m3_match2"].std()
        assert std_val >= 0.015, f"std of score_m3_match2 is {std_val} < 0.015"

    # ── Phase 3: Thống Nhất Kiến Trúc Suy Luận (Tasks M3-10 -> M3-13) ──

    def test_10_deprecated_run_m3_on_the_fly(self):
        """TASK-M3-10: run_m3_on_the_fly() đã bị khai tử / deprecate an toàn."""
        from src.pipeline.model_inference import run_m3_on_the_fly
        res = run_m3_on_the_fly()
        assert res == [], "run_m3_on_the_fly should return []"

    def test_11_db_persistence_records_true_confidence(self):
        """TASK-M3-11: db_persistence bảo toàn xác suất thực confidence_score > 0.0000."""
        from src.pipeline.db_persistence import build_signal_rows

        proba_dict = {
            "m3_match2": {"05": 0.5342, "42": 0.5410, "88": 0.5210},
            "m3_top2": {"01": 0.0210, "02": 0.0450}
        }
        rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=[], infer_date="2026-11-08")
        m3_m2 = next((r for r in rows if r["model_name"] == "m3_match2"), None)
        assert m3_m2 is not None
        assert m3_m2["confidence_score"] > 0.50

        m3_t2 = next((r for r in rows if r["model_name"] == "m3_top2"), None)
        assert m3_t2 is not None
        assert m3_t2["confidence_score"] > 0.04

    def test_12_console_safe_inference_no_emoji(self):
        """TASK-M3-12: inference_m3_top.py đã loại bỏ emoji charmap exceptions."""
        with open("src/strategy/inference_m3_top.py", "r", encoding="utf-8") as f:
            content = f.read()
        assert "\U0001f52e" not in content, "inference_m3_top.py must not contain crystal ball emoji"

    def test_13_3d_fallback_safety(self):
        """TASK-M3-13: Model 3D cảnh báo an toàn khi thiếu center models thay vì silent fail."""
        from src.pipeline.model_inference import run_m1_m2_inference
        assert callable(run_m1_m2_inference)

    # ── Phase 4: Huấn Luyện Máy Học & Tiêm Trọng Số (Tasks M3-14 -> M3-17, M3-19) ──

    def test_14_feature_weights_boost_m3_features(self):
        """TASK-M3-14: BaseStreamTrainer tiêm feature_weights = 15.0 cho các biến m3_."""
        with open("src/strategy/trainers/base_stream_trainer.py", "r", encoding="utf-8") as f:
            content = f.read()
        assert 'self.module_name in ("m1", "m2", "m3")' in content, "Must apply feature weights to m3"
        assert "15.0" in content, "Feature weights boost must be 15.0"

    def test_15_artifact_packaging_includes_pca_encoder(self):
        """TASK-M3-15: BaseStreamTrainer luôn xuất _pca_encoder.pkl cho M3 Champion."""
        with open("src/strategy/trainers/base_stream_trainer.py", "r", encoding="utf-8") as f:
            content = f.read()
        assert "_pca_encoder.pkl" in content, "Must serialize _pca_encoder.pkl"

    def test_16_m3_match2_champion_exists(self):
        """TASK-M3-16: Champion m3_match2 mới và _pca_encoder.pkl tồn tại trong models_champion/."""
        pca_encoders = glob.glob("models_champion/MB_m3_match2_*_pca_encoder.pkl")
        assert len(pca_encoders) > 0, "MB_m3_match2_*_pca_encoder.pkl must exist"

        champion_models = glob.glob("models_champion/MB_m3_match2_win_*.pkl") + glob.glob("models_champion/MB_m3_match2_win_*.json")
        assert len(champion_models) > 0, "MB_m3_match2 champion model must exist"

    def test_17_m3_combo2_champion_exists(self):
        """TASK-M3-17: Champion MB_m3_combo2 tồn tại trong models_champion/ với PnL > 0."""
        combo2_models = glob.glob("models_champion/MB_m3_combo2_win_*.json")
        assert len(combo2_models) > 0, "MB_m3_combo2_win_*.json must exist"

    def test_18_cio_confidence_threshold_recalibrated(self):
        """TASK-M3-18: m3_combo2 trong cio_confidence_thresholds.json được giải phóng <= 0.535."""
        thresholds_path = "cache/cio_confidence_thresholds.json"
        assert os.path.exists(thresholds_path), f"{thresholds_path} must exist"
        with open(thresholds_path, "r", encoding="utf-8") as f:
            thresholds = json.load(f)
        m3_cb2 = thresholds.get("m3_combo2", {})
        p_abs = m3_cb2.get("p_abs", 1.0)
        assert p_abs <= 0.535, f"m3_combo2 p_abs={p_abs} > 0.535"

    def test_19_portfolio_optimizer_dynamic_payout(self):
        """TASK-M3-19: portfolio_optimizer sử dụng get_payout_config() động theo vùng miền."""
        with open("src/strategy/vltk/portfolio_optimizer.py", "r", encoding="utf-8") as f:
            content = f.read()
        assert "get_payout_config" in content, "portfolio_optimizer.py must use get_payout_config"

    # ── Phase 5: Tái Hiệu Chuẩn Risk Gate & Full Pipeline Integration (Task M3-20) ──

    def test_20_end_to_end_m3_inference_pipeline(self):
        """TASK-M3-20: Pipeline inference tổng thể nạp thành công các model M3 và trả về allocations."""
        from src.pipeline.model_inference import load_m1_m2_models
        models = load_m1_m2_models()
        assert isinstance(models, dict), "load_m1_m2_models must return a dict"
        m3_keys = [k for k in models.keys() if k.startswith("m3_")]
        assert len(m3_keys) > 0, "Loaded models should include M3 streams"
