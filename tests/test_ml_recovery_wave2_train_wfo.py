"""TDD tests for Wave 2: ML Training Core, Hierarchical Scoring, Causal WFO & ComboScoreExporter."""
import inspect
import json
import warnings
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def test_hierarchical_wrapper_strictly_monotonic_across_055_boundary():
    """REC-08: HierarchicalWrapper.predict_proba must be strictly monotonic in (p_macro, p_micro) with no >=0.55 cliff."""
    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper

    class _StubModel:
        def __init__(self, p1):
            self.p1 = p1

        def predict_proba(self, X):
            return np.column_stack([np.full(len(X), 1.0 - self.p1), np.full(len(X), self.p1)])

    df = pd.DataFrame({"number": [15, 25]})
    X = pd.DataFrame({"f1": [1.0, 2.0]}, index=df.index)
    micro = {0: _StubModel(0.70), 1: _StubModel(0.70)}

    w_low = HierarchicalWrapper(_StubModel(0.54), micro, "match2", df)
    w_high = HierarchicalWrapper(_StubModel(0.56), micro, "match2", df)
    w_very_high = HierarchicalWrapper(_StubModel(0.80), micro, "match2", df)

    p_low = float(w_low.predict_proba(X)[0, 1])
    p_high = float(w_high.predict_proba(X)[0, 1])
    p_very_high = float(w_very_high.predict_proba(X)[0, 1])

    assert p_high > p_low, f"Rank inversion across 0.55 boundary: {p_high} <= {p_low}"
    assert p_very_high > p_high, f"Higher macro confidence must increase score: {p_very_high} <= {p_high}"

    # Verify monotonicity across full grid of p_macro and p_micro
    for p_mic in (0.2, 0.5, 0.8):
        prev = -1.0
        for p_mac in np.linspace(0.1, 0.9, 9):
            w = HierarchicalWrapper(_StubModel(float(p_mac)), {0: _StubModel(p_mic), 1: _StubModel(p_mic)}, "match2", df)
            cur = float(w.predict_proba(X)[0, 1])
            assert cur > prev
            prev = cur


def test_default_fold_strategy_is_forward_and_vault_60_days():
    """REC-09 & REC-10 (Sprint 59 AC-RC-014): Default fold_strategy must be 'forward' and default vault window 60d with day-count embargo."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    sig = inspect.signature(BaseStreamTrainer.run_infinite_loop)
    assert sig.parameters["fold_strategy"].default == "forward"

    src = Path("src/strategy/trainers/base_stream_trainer.py").read_text(encoding="utf-8")
    assert 'str(_yaml_vault_days or 60)' in src or 'CPCV_VAULT_DAYS", "60"' in src
    assert "n_clean_days" in src
    assert 'fold_strategy == "forward"' in src


def test_extract_only_rejects_losing_oos_even_when_inner_cv_positive(tmp_path, monkeypatch):
    """REC-11: Extract-Only (loops==0) must compute real_oos_pnl from OOS predictions and reject losing models."""
    import optuna
    from src.strategy.trainers.trainer_match2 import Match2Trainer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "models").mkdir(parents=True)

    # Create mock Optuna DB whose inner-CV trial claims net_pnl=+5000 even though real OOS loses
    db_file = tmp_path / "models" / "optuna_wfo_m1_match2.db"
    storage = f"sqlite:///{db_file.as_posix()}"
    dates = pd.date_range("2022-01-01", periods=1300, freq="D").strftime("%Y-%m-%d").tolist()
    df_syn = pd.DataFrame({
        "date": np.repeat(dates, 4),
        "number": np.tile([1, 2, 3, 4], len(dates)),
        "gan_days": np.linspace(0, 1, len(dates) * 4),
        "match_2_hits": np.zeros(len(dates) * 4, dtype=int),  # Always 0 hits -> losing OOS!
    })

    # Seed fold 1 study so loops==0 finds an extractable trial
    from src.strategy.causal_wfo import build_causal_folds
    folds, _ = build_causal_folds(df_syn, n_folds=3, vault_days=120, gap_days=30)
    study = optuna.create_study(study_name=f"wfo_m1_match2_fold{folds[0].fold_id}", storage=storage, direction="maximize")
    trial = optuna.trial.create_trial(
        params={"max_depth": 2, "lr": 0.05, "sub": 0.8, "col": 0.8, "lambda": 2.0, "thr_pct": 75},
        distributions={
            "max_depth": optuna.distributions.IntDistribution(2, 4),
            "lr": optuna.distributions.FloatDistribution(0.01, 0.1),
            "sub": optuna.distributions.FloatDistribution(0.7, 0.9),
            "col": optuna.distributions.FloatDistribution(0.7, 0.9),
            "lambda": optuna.distributions.FloatDistribution(1.0, 5.0),
            "thr_pct": optuna.distributions.IntDistribution(70, 95),
        },
        value=5000.0,
        user_attrs={"net_pnl": 5000.0},
    )
    study.add_trial(trial)

    trainer = Match2Trainer(module_name="m1")
    dummy_model = MagicMock()
    dummy_model.feature_names_in_ = np.array(["gan_days"])
    dummy_model.predict_proba.side_effect = lambda X: np.column_stack([np.full(len(X), 0.4), np.full(len(X), 0.6)])

    with patch.object(trainer, "_get_dataframe", return_value=df_syn), \
         patch.object(trainer, "train", side_effect=lambda *a, **kw: setattr(trainer, "model", dummy_model)), \
         patch.object(trainer, "_save_swarm_champion_with_audit") as mock_save:
        trainer.run_infinite_loop(loops=0, cpcv_folds=3, enable_post_promote=False, fold_strategy="forward")
        mock_save.assert_not_called()

    assert list((tmp_path / "models_champion").glob("*_threshold.json")) == []


def test_combo_meta_writes_to_staging_with_v2_preprocessing_manifest(tmp_path, monkeypatch):
    """REC-12: ComboMetaTrainer must stage v2 bundles into models_staging/ with architecture='ComboMeta' and pass validation."""
    from src.mlops import preprocessing_bundle as pb
    from src.strategy.trainers.trainer_combo_meta import ComboMetaTrainer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "models_staging").mkdir()
    live_dir = tmp_path / "models_champion"
    live_dir.mkdir()

    # Create synthetic pair dataset with 60 days * 20 pairs = 1200 rows (>= 500 train) where pairs often win
    dates = pd.date_range("2025-01-01", periods=60, freq="D").strftime("%Y-%m-%d").tolist()
    rng = np.random.default_rng(42)
    rows = []
    for d in dates:
        for idx in range(20):
            sig = float(idx == 0)
            rows.append({
                "date": d,
                "num_a": idx,
                "num_b": (idx + 1) % 100,
                "p_num1": 0.45 + 0.4 * sig + rng.normal(0, 0.01),
                "p_num2": 0.45 + 0.4 * sig + rng.normal(0, 0.01),
                "p_prod": 0.20 + 0.5 * sig,
                "p_min": 0.45 + 0.4 * sig,
                "p_max": 0.45 + 0.4 * sig,
                "p_diff": 0.0,
                "co_occur_30d": 5.0 * sig,
                "co_occur_90d": 10.0 * sig,
                "cb2_won": int(sig == 1.0),
            })
    df_pairs = pd.DataFrame(rows)

    trainer = ComboMetaTrainer(module_name="m1", stream_name="cb2")
    with patch.object(trainer.combo_fe, "build_cb2_dataset", return_value=df_pairs):
        trainer.run_infinite_loop(loops=1)

    staged_preproc = list((tmp_path / "models_staging").glob("*_preprocessing.json"))
    assert len(staged_preproc) >= 1, "ComboMetaTrainer must stage _preprocessing.json into models_staging/"
    assert list((tmp_path / "models_champion").glob("*")) == [], "ComboMetaTrainer must NEVER write directly to models_champion/"

    pre_data = json.loads(staged_preproc[0].read_text(encoding="utf-8"))
    cid = pre_data["candidate_id"]
    assert pre_data["architecture"] == "ComboMeta"
    thr_data = json.loads((tmp_path / "models_staging" / f"{cid}_threshold.json").read_text(encoding="utf-8"))
    assert thr_data["is_pair_bet_mode"] is True
    assert thr_data["settlement_version"] == "ONCE_PER_DAY"
    assert thr_data["p_abs_oos_p10"] > 0.0

    # Copy staged files to live_dir and verify validate_live_preprocessing() accepts ComboMeta without _pca_encoder.pkl
    import shutil
    for f in (tmp_path / "models_staging").glob(f"{cid}*"):
        shutil.copy2(f, live_dir / f.name)
    monkeypatch.setattr(pb, "LIVE_DIRECTORY", live_dir)
    ok, reason = pb.validate_live_preprocessing(str(live_dir / f"{cid}.json"))
    assert ok is True, f"ComboMeta v2 bundle should validate cleanly: {reason}"


def test_get_features_excludes_year_and_combo_uses_once_per_day():
    """REC-13: year/draw_year/calendar_year excluded; zero legacy min(sub) multi-hit leftovers."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    trainer = BaseStreamTrainer(stream_name="match2", module_name="m1")
    cols = ["date", "number", "year", "draw_year", "calendar_year", "gan_days", "hit_rate_3d"]
    feats = trainer.get_features(cols)
    assert "year" not in feats
    assert "draw_year" not in feats
    assert "calendar_year" not in feats
    assert feats == ["gan_days", "hit_rate_3d"]

    trainer_src = Path("src/strategy/trainers/base_stream_trainer.py").read_text(encoding="utf-8")
    assert "min(sub)" not in trainer_src

    fe_src = Path("src/strategy/feature_engineer.py").read_text(encoding="utf-8")
    assert '"year"' in fe_src[fe_src.index("exclude_cols = ["):fe_src.index("keep_cols = [")]


def test_xgboost_feature_weights_no_deprecation_spam():
    """REC-14: Fitting BaseStreamTrainer with feature_weights must emit zero XGBoost deprecation warnings."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    trainer = BaseStreamTrainer(stream_name="match2", module_name="m1")
    rng = np.random.default_rng(7)
    X_tr = pd.DataFrame({
        "gan_days": rng.normal(size=120),
        "vltk_score": rng.normal(size=120),
        "noise_col": rng.normal(size=120),
    })
    y_tr = pd.Series(rng.integers(0, 2, size=120))
    X_v = X_tr.iloc[:30].copy()
    y_v = y_tr.iloc[:30].copy()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        trainer.train(X_tr, y_tr, X_v, y_v)

    fw_warnings = [w for w in caught if "feature_weights" in str(w.message).lower() and "deprecated" in str(w.message).lower()]
    assert fw_warnings == [], f"Unexpected XGBoost feature_weights deprecation warnings: {fw_warnings}"


def test_survival_gate_allows_challenger_when_incumbent_dsr_saturated_at_099():
    """REC-15: _survival_gate must not fail due to impossible dsr >= 1.01 when incumbent DSR >= 0.98."""
    from src.strategy.trainers.base_stream_trainer import _survival_gate

    passed, dsr_val = _survival_gate(
        candidate_metrics={
            "sharpe": 3.5,
            "skew": 0.2,
            "kurtosis": 3.0,
            "n_obs": 250,
            "best_existing_sharpe": 2.0,
        },
        n_trials_this_session=15,
        best_existing_dsr=0.99,
        min_dsr=0.95,
        min_improvement_dsr=0.02,
    )
    assert passed is True and dsr_val >= 0.95

    # If challenger has worse Sharpe under saturation, reject
    rejected, _ = _survival_gate(
        candidate_metrics={
            "sharpe": 1.8,
            "skew": 0.2,
            "kurtosis": 3.0,
            "n_obs": 250,
            "best_existing_sharpe": 2.5,
        },
        n_trials_this_session=15,
        best_existing_dsr=0.99,
        min_dsr=0.95,
        min_improvement_dsr=0.02,
    )
    assert rejected is False


class _JoblibStubModel:
    def __init__(self):
        self.feature_names_in_ = np.array(["gan_days", "pca_dim_0"])
        self.saw_pca = None

    def predict_proba(self, X):
        self.saw_pca = X["pca_dim_0"].values.copy()
        p1 = np.clip(0.3 + 0.1 * self.saw_pca, 0.05, 0.95)
        return np.column_stack([1.0 - p1, p1])


class _StubPCA:
    def transform(self, X):
        return (X[:, [0]] * 0.5)


class _FlatStubModel:
    feature_names_in_ = np.array(["gan_days"])

    def predict_proba(self, X):
        return np.tile([0.5, 0.5], (len(X), 1))


def test_combo_score_exporter_uses_registry_loads_pca_and_supports_joblib(tmp_path, monkeypatch, caplog):
    """REC-33: ComboScoreExporter uses ModelRegistry SSoT, supports .joblib, applies sibling PCA, and warns on flat scores."""
    import joblib
    from src.strategy.combo_score_exporter import ComboScoreExporter

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "combo_scores").mkdir(parents=True)

    cand_path = tmp_path / "models_champion" / "MB_m1_match2_win_500_abcd.joblib"
    pca_path = tmp_path / "models_champion" / "MB_m1_match2_win_500_abcd_pca_encoder.pkl"

    joblib.dump(_JoblibStubModel(), cand_path)
    joblib.dump(_StubPCA(), pca_path)

    df_hist = pd.DataFrame({
        "date": ["2026-11-18"] * 50,
        "number": list(range(50)),
        "gan_days": np.linspace(0.0, 4.0, 50),
    })

    exporter = ComboScoreExporter()
    mock_reg = MagicMock()
    mock_reg.get_best_model_path.side_effect = lambda mod, st: str(cand_path) if (mod == "m1" and st == "match2") else None

    with patch("src.mlops.model_registry.ModelRegistry", return_value=mock_reg), \
         patch.object(exporter.fe, "build_dataset", return_value=df_hist):
        base_models = exporter._find_base_models()
        assert base_models == [str(cand_path)]
        out_df = exporter.export_historical_scores(days=30)

    assert "score_m1_match2" in out_df.columns
    assert float(out_df["score_m1_match2"].std()) >= 0.05

    joblib.dump(_FlatStubModel(), cand_path)
    with patch("src.mlops.model_registry.ModelRegistry", return_value=mock_reg), \
         patch.object(exporter.fe, "build_dataset", return_value=df_hist):
        exporter.export_historical_scores(days=30)
    assert "COMBO-SCORE-COLLAPSE" in caplog.text
