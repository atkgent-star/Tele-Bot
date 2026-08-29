import pytest
from pathlib import Path
from src.mlops.artifact_naming import (
    compute_feature_mask_hash,
    champion_artifact_path,
    double_ensemble_artifact_path,
    pca_encoder_artifact_path,
    ARTIFACT_BASE_DIR,
)


def test_compute_feature_mask_hash_is_deterministic():
    groups1 = ["bazi", "tech", "astro"]
    groups2 = ["astro", "bazi", "tech"]
    hash1 = compute_feature_mask_hash(groups1)
    hash2 = compute_feature_mask_hash(groups2)

    assert len(hash1) == 8
    assert hash1 == hash2
    assert not hash1.replace(".", "").isnumeric(), "Mask hash must be hex string, not numeric float"


def test_champion_artifact_path_structure(tmp_path):
    p = champion_artifact_path(
        module="MB",
        stream="m1_match2",
        artifact_type="model",
        fold_id=3,
        mask_hash="4a2b8c1d",
        ext="joblib",
        base_dir=tmp_path,
    )
    assert p.name == "MB_m1_match2_model_fold3_mask4a2b8c1d.joblib"
    assert p.parent == tmp_path


def test_double_ensemble_artifact_path_structure(tmp_path):
    p = double_ensemble_artifact_path(
        module="MB",
        stream="m1_match2",
        fold_id=2,
        mask_hash="4a2b8c1d",
        sub_index=4,
        base_dir=tmp_path,
    )
    assert p.name == "MB_m1_match2_de_sub_fold2_mask4a2b8c1d_sub4.pkl"


def test_pca_encoder_artifact_path_structure(tmp_path):
    p = pca_encoder_artifact_path(
        module="MB",
        stream="m1_match2",
        fold_id=1,
        mask_hash="4a2b8c1d",
        base_dir=tmp_path,
    )
    assert p.name == "MB_m1_match2_pca_enc_fold1_mask4a2b8c1d.pkl"
