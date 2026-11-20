"""
Unit tests for Module M3 Artifact Packaging (TASK-M3-15)
Verifies _pca_encoder.pkl is always saved when saving M3 Champion.
"""
import os
import glob
import pytest
import pandas as pd
import numpy as np
from unittest.mock import MagicMock
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyM3Trainer(BaseStreamTrainer):
    def __init__(self):
        super().__init__(stream_name="match2", module_name="m3")
        self.region = "MB"


class TestM3ArtifactPackaging:
    def test_m3_pca_encoder_saved_with_champion(self):
        """Test that _pca_encoder.pkl is produced when saving M3 Champion."""
        trainer = DummyM3Trainer()
        trainer.model = MagicMock()
        mock_booster = MagicMock()
        trainer.model.get_booster.return_value = mock_booster
        mock_booster.save_model.side_effect = lambda path: __import__("pathlib").Path(path).write_bytes(b"mock model")
        from src.strategy.vector_gene_encoder import VectorGeneEncoder
        trainer.pca_encoder = VectorGeneEncoder(n_components=5)
        trainer.pca_encoder.fit_transform(np.arange(40, dtype=float).reshape(8, 5))
        trainer.feature_columns_before_pca = [f"f{i}" for i in range(5)]

        gene = {"thr_pct": 50, "max_depth": 3}
        oos_log = [{"allocated": True, "proba": 0.55, "date": "2026-11-01", "pnl": 10.0}]
        dummy_df = pd.DataFrame({"target": [0, 1], "date": ["2026-11-01", "2026-11-02"]})

        save_res = trainer._save_swarm_champion_with_audit(
            oos_pnl=999999.0,
            oos_log=oos_log,
            gene=gene,
            df_full=dummy_df,
            n_folds=5,
            schema_hash="schematest",
            gene_hash="genetest"
        )

        assert save_res is not None, "Champion should be saved"
        saved_model_path, _ = save_res
        base_path = os.path.splitext(saved_model_path)[0]
        expected_pca_path = f"{base_path}_pca_encoder.pkl"

        try:
            assert os.path.exists(expected_pca_path), f"Expected {expected_pca_path} to exist"
            from src.mlops.preprocessing_bundle import validate_live_preprocessing
            assert validate_live_preprocessing(saved_model_path)[0]
            with open(f"{base_path}_encode_maps.json", "w", encoding="utf-8") as f:
                f.write('{"tampered": true}')
            assert not validate_live_preprocessing(saved_model_path)[0]
        finally:
            # Cleanup created test artifacts
            for f in glob.glob(f"{base_path}*"):
                try:
                    os.remove(f)
                except Exception:
                    pass
