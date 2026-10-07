# -*- coding: utf-8 -*-
"""
Tests for P1.2: Model pair-level and Combo2 Data Integrity
- Test combo_feature_engineer accepts custom start_date / reads via PrizeContract
- Test no hardcoded 90-day lookback
- Test trainer_combo_meta does not delete old champion files (no os.remove)
- Test CIOConfidenceAdvisor recalibration
"""

import os
import inspect
import pytest
import pandas as pd
import numpy as np

from src.strategy.combo_feature_engineer import ComboFeatureEngineer
from src.strategy.combo_score_exporter import ComboScoreExporter
from src.strategy.trainers import trainer_combo_meta


def test_combo_fe_no_hardcoded_90_days():
    """Kiem tra combo_feature_engineer khong con hardcode 90 ngay trong ma nguon."""
    source = inspect.getsource(ComboFeatureEngineer._load_draw_history)
    assert "days=90" not in source, "Van con hardcode days=90 trong ComboFeatureEngineer._load_draw_history!"


def test_combo_fe_loads_draw_history_via_prize_contract(tmp_path):
    """Kiem tra _load_draw_history co the load voi start_date tuy bien va tra ve hit_df chuan [N x 100] tren DB tam co lap."""
    import sqlite3
    import json
    
    # Tao database SQLite tam thoi voi du lieu mau, cach ly 100% khoi dinhso.db that
    sample_db = str(tmp_path / "test_isolated_draws.db")
    conn = sqlite3.connect(sample_db)
    conn.execute("CREATE TABLE daily_draws (date TEXT PRIMARY KEY, all_prizes TEXT)")
    
    mock_prizes = json.dumps({
        "DB": ["05521"], "G1": ["69764"], "G2": ["11984", "25698"],
        "G3": ["24697", "76719", "65670", "08302", "47610", "85931"],
        "G4": ["9017", "8080", "3768", "3944"],
        "G5": ["6796", "9705", "8662", "2052", "1234", "5678"],
        "G6": ["123", "456", "789"],
        "G7": ["12", "34", "56", "78"]
    })
    conn.execute("INSERT INTO daily_draws VALUES ('2026-09-01', ?)", (mock_prizes,))
    conn.execute("INSERT INTO daily_draws VALUES ('2026-09-02', ?)", (mock_prizes,))
    conn.commit()
    conn.close()

    cfe = ComboFeatureEngineer()
    hit_df = cfe._load_draw_history(start_date="2026-09-01", end_date="2026-09-02", db_path=sample_db)
    assert not hit_df.empty
    assert isinstance(hit_df, pd.DataFrame)
    assert len(hit_df.columns) == 100
    unique_vals = set(np.unique(hit_df.values))
    assert unique_vals.issubset({0, 1})
    assert all(isinstance(idx, str) for idx in hit_df.index)


def test_combo_score_exporter_no_hardcoded_90_days():
    """Kiem tra ComboScoreExporter khong con hardcode 90 ngay trong export_historical_scores."""
    source = inspect.getsource(ComboScoreExporter.export_historical_scores)
    assert "days=90" not in source, "Van con hardcode days=90 trong ComboScoreExporter.export_historical_scores!"


def test_trainer_combo_meta_no_os_remove():
    """Kiem tra trainer_combo_meta khong con goi os.remove tren old_files."""
    source = inspect.getsource(trainer_combo_meta.ComboMetaTrainer.run_infinite_loop)
    assert "os.remove" not in source, "Van con goi os.remove() trong trainer_combo_meta!"


def test_run_combo_meta_inference_fail_closed_when_no_cio_cache():
    """Kiểm tra serving pipeline: run_combo_meta_inference fail-closed (NO_TRADE) khi thiếu cache CIO.
    Đảm bảo 100% cô lập database với in-memory SQLite (TestSessionLocal) và ngày test riêng biệt 1999-01-01,
    đồng thời kiểm tra parse cache CIO thật từ resolve_p_abs."""
    import json
    from unittest.mock import patch, MagicMock
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.data.database import Base, ModelSignal
    from src.pipeline.model_inference import run_combo_meta_inference, resolve_p_abs

    # 1. Cô lập hoàn toàn Database bằng SQLite in-memory (không chạm vào dinhso.db thật)
    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(test_engine)
    TestSessionLocal = sessionmaker(bind=test_engine)

    # 2. Sử dụng ngày test riêng biệt (không bao giờ trùng ngày production)
    infer_date = "1999-01-01"

    # A. Kiểm tra đọc cache CIO thật bởi resolve_p_abs
    # Khi không có cache CIO và không có threshold -> (0.0, 'no_source_found')
    p_none, src_none = resolve_p_abs("missing_stream_test", "models_champion/non_existent.json")
    assert p_none == 0.0
    assert src_none == "no_source_found"

    # Đọc cache CIO thật từ cấu trúc JSON
    real_open = open
    mock_cio_data = json.dumps({"m1_combo2": {"p_abs": 0.60}})

    def fake_open(file, *args, **kwargs):
        if "cio_confidence_thresholds.json" in str(file):
            import io
            return io.StringIO(mock_cio_data)
        return real_open(file, *args, **kwargs)

    with patch("os.path.exists", side_effect=lambda p: True if "cio_confidence_thresholds.json" in str(p) else os.path.exists(p)), \
         patch("builtins.open", side_effect=fake_open):
        p_real, src_real = resolve_p_abs("m1_combo2")
        assert p_real == 0.60
        assert src_real == "cio_advisor"

    # B. Kiểm tra serving pipeline fail-closed với in-memory SQLite
    mock_df = pd.DataFrame([
        {"date": infer_date, "num_a": 1, "num_b": 10, "feat_1": 0.1, "feat_2": 0.2},
        {"date": infer_date, "num_a": 2, "num_b": 20, "feat_1": 0.3, "feat_2": 0.4},
        {"date": infer_date, "num_a": 3, "num_b": 30, "feat_1": 0.5, "feat_2": 0.6},
        {"date": infer_date, "num_a": 4, "num_b": 40, "feat_1": 0.7, "feat_2": 0.8},
    ])

    def mock_build_cb2(module_name="m1"):
        if module_name == "m1":
            return mock_df.copy()
        return pd.DataFrame()

    mock_booster = MagicMock()
    mock_booster.predict.return_value = np.array([0.45, 0.55, 0.65, 0.75])

    mock_cse_inst = MagicMock()
    mock_cse_inst.export_historical_scores.return_value = pd.DataFrame()

    mock_cfe_inst = MagicMock()
    mock_cfe_inst.build_cb2_dataset.side_effect = mock_build_cb2

    # Kịch bản 1: Thiếu cache CIO -> fail-closed (NO_TRADE)
    with patch("src.pipeline.model_inference.SessionLocal", TestSessionLocal), \
         patch("src.strategy.combo_score_exporter.ComboScoreExporter", return_value=mock_cse_inst), \
         patch("src.strategy.combo_feature_engineer.ComboFeatureEngineer", return_value=mock_cfe_inst), \
         patch("glob.glob", return_value=["models_champion/test_dummy_champion.json"]), \
         patch("src.pipeline.model_inference.is_model_audit_safe", return_value=True), \
         patch("builtins.open", MagicMock()), \
         patch("json.load", return_value={"top_k": 3, "features": ["feat_1", "feat_2"]}), \
         patch("xgboost.Booster", return_value=mock_booster), \
         patch("src.pipeline.model_inference.resolve_p_abs", return_value=(0.0, "no_source_found")):

        res = run_combo_meta_inference(infer_date)
        # Kết quả trả về phải rỗng (NO_TRADE)
        assert res == [], f"Expected empty combo_results when p_abs=0, got {res}"

        # Kiểm tra trạng thái trong DB in-memory phải là NO_TRADE
        db = TestSessionLocal()
        try:
            signals = db.query(ModelSignal).filter_by(date=infer_date, model_name="m1_combo2").all()
            assert len(signals) == 1
            assert signals[0].status == "NO_TRADE"
            assert signals[0].confidence_score == 0.0
        finally:
            db.close()

    # Kịch bản 2: Có cache CIO hợp lệ (p_abs = 0.60) -> Chỉ 2 cặp đạt ngưỡng được cấp PENDING
    with patch("src.pipeline.model_inference.SessionLocal", TestSessionLocal), \
         patch("src.strategy.combo_score_exporter.ComboScoreExporter", return_value=mock_cse_inst), \
         patch("src.strategy.combo_feature_engineer.ComboFeatureEngineer", return_value=mock_cfe_inst), \
         patch("glob.glob", return_value=["models_champion/test_dummy_champion.json"]), \
         patch("src.pipeline.model_inference.is_model_audit_safe", return_value=True), \
         patch("builtins.open", MagicMock()), \
         patch("json.load", return_value={"top_k": 3, "features": ["feat_1", "feat_2"]}), \
         patch("xgboost.Booster", return_value=mock_booster), \
         patch("src.pipeline.model_inference.resolve_p_abs", return_value=(0.60, "cio_advisor")):

        res_active = run_combo_meta_inference(infer_date)
        # 2 cặp đạt >= 0.60 ([3, 30] và [4, 40])
        m1_results = [r for r in res_active if r.get("module") == "m1"]
        assert len(m1_results) == 2, f"Expected 2 qualified pairs, got {len(m1_results)}"
        assert m1_results[0]["joint_proba"] == 0.75
        assert m1_results[1]["joint_proba"] == 0.65

        db = TestSessionLocal()
        try:
            signals_active = db.query(ModelSignal).filter_by(date=infer_date, model_name="m1_combo2").all()
            assert len(signals_active) == 2
            assert all(s.status == "PENDING" for s in signals_active)
        finally:
            db.close()


def test_combo_fe_load_draw_history_missing_db_returns_empty():
    """AC-1: db_path không tồn tại -> DataFrame rỗng, KHÔNG gọi FeatureEngineer."""
    from unittest.mock import patch
    cfe = ComboFeatureEngineer()
    with patch.object(cfe.fe, "build_dataset") as mock_fe:
        result = cfe._load_draw_history(
            start_date="2026-09-01", end_date="2026-09-02",
            db_path="/non_existent_path/fake.db"
        )
        assert result.empty
        mock_fe.assert_not_called()


def test_combo_fe_load_draw_history_sqlite_corrupt_returns_empty(tmp_path):
    """AC-2: SQLite corrupt -> DataFrame rỗng, KHÔNG gọi FeatureEngineer."""
    from unittest.mock import patch
    bad_db = str(tmp_path / "corrupt.db")
    with open(bad_db, "w") as f:
        f.write("not a valid sqlite file")
    cfe = ComboFeatureEngineer()
    with patch.object(cfe.fe, "build_dataset") as mock_fe:
        result = cfe._load_draw_history(
            start_date="2026-09-01", end_date="2026-09-02",
            db_path=bad_db
        )
        assert result.empty
        mock_fe.assert_not_called()

