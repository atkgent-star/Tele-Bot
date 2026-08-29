"""
artifact_naming.py — Chuẩn hóa format tên artifact cho MỌI module Stage 2/3.
Convention: {module}_{stream}_{type}_fold{fold_id}_mask{mask_hash}[_sub{n}].ext
(Đóng H5, C1).
"""
import hashlib
from pathlib import Path
from typing import Sequence, Optional, Union

ARTIFACT_BASE_DIR = Path("models_champion")
STAGING_DIR = Path("models_staging")


def compute_feature_mask_hash(feature_groups: Sequence[str]) -> str:
    """
    Hash tổ hợp feature groups đang bật.
    Đây là giá trị ĐÚNG cho feature_mask_hash trong EliteEntry.
    KHÔNG phải pca_ev_ratio (C1 FIX).
    """
    canonical = sorted(str(g).strip() for g in feature_groups)
    return hashlib.md5("|".join(canonical).encode("utf-8")).hexdigest()[:8]


def champion_artifact_path(
    module: str,
    stream: str,
    artifact_type: str,
    fold_id: int,
    mask_hash: str,
    sub_index: Optional[int] = None,
    ext: str = "pkl",
    base_dir: Union[Path, str] = ARTIFACT_BASE_DIR,
) -> Path:
    """
    Tạo đường dẫn artifact chuẩn hóa.
    Ví dụ:
      MB_m1_match2_model_fold3_mask4a2b8c1d.pkl
      MB_m1_match2_de_sub_fold3_mask4a2b8c1d_sub2.pkl
    """
    base_path = Path(base_dir)
    base_path.mkdir(parents=True, exist_ok=True)
    sub_suffix = f"_sub{sub_index}" if sub_index is not None else ""
    filename = f"{module}_{stream}_{artifact_type}_fold{fold_id}_mask{mask_hash}{sub_suffix}.{ext}"
    return base_path / filename


def double_ensemble_artifact_path(
    module: str,
    stream: str,
    fold_id: Union[int, str],
    mask_hash: str,
    sub_index: Optional[int] = None,
    ext: str = "pkl",
    base_dir: Union[Path, str] = ARTIFACT_BASE_DIR,
) -> Path:
    """Shortcut tạo đường dẫn DoubleEnsemble sub-model artifact."""
    return champion_artifact_path(
        module=module,
        stream=stream,
        artifact_type="de_sub" if sub_index is not None else "double_ensemble",
        fold_id=fold_id,
        mask_hash=mask_hash,
        sub_index=sub_index,
        ext=ext,
        base_dir=base_dir,
    )


def pca_encoder_artifact_path(
    module: str,
    stream: str,
    fold_id: int,
    mask_hash: str,
    base_dir: Union[Path, str] = ARTIFACT_BASE_DIR,
) -> Path:
    """Shortcut tạo đường dẫn PCA encoder artifact."""
    return champion_artifact_path(
        module=module,
        stream=stream,
        artifact_type="pca_enc",
        fold_id=fold_id,
        mask_hash=mask_hash,
        ext="pkl",
        base_dir=base_dir,
    )
