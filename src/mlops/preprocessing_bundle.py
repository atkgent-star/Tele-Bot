"""Validate live model preprocessing bundles and the frozen legacy inventory."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEGACY_SNAPSHOT = ROOT / "config" / "ml_legacy_champions.json"
LIVE_DIRECTORY = ROOT / "models_champion"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_live_preprocessing(model_path: str) -> tuple[bool, str]:
    """Require a bound manifest for new live files; preserve snapshotted legacy files."""
    path = Path(model_path)
    if path.is_symlink():
        return False, "model is a symbolic link"
    manifest = path.with_name(path.stem + "_preprocessing.json")
    if path.absolute().parent.resolve() != LIVE_DIRECTORY.resolve() and not manifest.exists():
        return True, "outside live champion directory"
    if not path.is_file():
        return False, "model missing or symbolic link"
    if not manifest.exists():
        try:
            legacy = json.loads(LEGACY_SNAPSHOT.read_text(encoding="utf-8"))["models"]
            if legacy.get(path.name) == _sha256(path):
                return True, "snapshotted legacy model"
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return False, "missing preprocessing manifest or matching legacy snapshot"
    try:
        if manifest.is_symlink():
            return False, "preprocessing manifest is a symbolic link"
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        if meta.get("version") != 2 or meta.get("candidate_id") != path.stem:
            return False, "invalid preprocessing manifest identity/version"
        columns = meta.get("feature_columns")
        hashes = meta.get("sha256")
        if not isinstance(columns, list) or not columns or not isinstance(hashes, dict):
            return False, "missing preprocessing schema or file hashes"
        required = {"model": path, "encode_maps": path.with_name(path.stem + "_encode_maps.json")}
        if meta.get("architecture") != "ComboMeta" and any(f"_{module}_" in path.stem for module in ("m1", "m2", "m3")):
            required["pca_encoder"] = path.with_name(path.stem + "_pca_encoder.pkl")
        if "element_router" in hashes:
            required["element_router"] = path.with_name(path.stem + "_element_router.joblib")
        if "regime_codebook" in hashes:
            required["regime_codebook"] = path.with_name(path.stem + "_regime_codebook.joblib")
        for key, artifact in required.items():
            if artifact.is_symlink() or not artifact.is_file() or hashes.get(key) != _sha256(artifact):
                return False, f"missing or mismatched {key} artifact"
        return True, "bound preprocessing bundle"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return False, f"invalid preprocessing bundle: {exc}"
