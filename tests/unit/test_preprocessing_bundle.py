import hashlib
import json

from src.mlops import preprocessing_bundle as bundle


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_legacy_snapshot_allows_only_the_original_file(tmp_path, monkeypatch):
    live = tmp_path / "models_champion"
    live.mkdir()
    model = live / "MB_m1_match2_win_old.json"
    model.write_bytes(b"original")
    snapshot = tmp_path / "legacy.json"
    snapshot.write_text(json.dumps({"models": {model.name: _hash(model)}}), encoding="utf-8")
    monkeypatch.setattr(bundle, "LIVE_DIRECTORY", live)
    monkeypatch.setattr(bundle, "LEGACY_SNAPSHOT", snapshot)
    assert bundle.validate_live_preprocessing(str(model))[0]
    model.write_bytes(b"replacement")
    assert not bundle.validate_live_preprocessing(str(model))[0]


def test_new_bundle_requires_matching_files_and_manifest(tmp_path, monkeypatch):
    live = tmp_path / "models_champion"
    live.mkdir()
    monkeypatch.setattr(bundle, "LIVE_DIRECTORY", live)
    monkeypatch.setattr(bundle, "LEGACY_SNAPSHOT", tmp_path / "missing.json")
    model = live / "MB_m1_match2_win_new.json"
    maps = live / f"{model.stem}_encode_maps.json"
    pca = live / f"{model.stem}_pca_encoder.pkl"
    model.write_bytes(b"model")
    maps.write_text("{}", encoding="utf-8")
    pca.write_bytes(b"pca")
    assert not bundle.validate_live_preprocessing(str(model))[0]
    manifest = live / f"{model.stem}_preprocessing.json"
    manifest.write_text(json.dumps({
        "version": 2, "candidate_id": model.stem, "feature_columns": ["f1"],
        "sha256": {"model": _hash(model), "encode_maps": _hash(maps), "pca_encoder": _hash(pca)},
    }), encoding="utf-8")
    assert bundle.validate_live_preprocessing(str(model))[0]
    pca.write_bytes(b"wrong pca")
    assert not bundle.validate_live_preprocessing(str(model))[0]


def test_registry_rejects_nonfinite_quality_metrics_before_saving(tmp_path, monkeypatch):
    from src.mlops import model_registry

    monkeypatch.setattr(model_registry, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(model_registry, "REGISTRY_PATH", tmp_path / "registry.json")
    registry = model_registry.ModelRegistry()
    for kwargs in ({"auc_score": float("nan")}, {"auc_score": 0.6, "holdout_pnl": float("inf")}, {"auc_score": 0.6, "max_drawdown": float("nan")}):
        assert not registry.save_and_promote(object(), "m1", "match2", **kwargs)
    assert list(tmp_path.glob("*.pkl")) == []


def test_new_live_candidate_requires_current_activation_and_audit_provenance(tmp_path, monkeypatch):
    from datetime import date
    from src.mlops.model_registry import is_model_audit_safe
    from src.mlops.promotion_gate import resolve_candidate_bundle

    live = tmp_path / "models_champion"
    live.mkdir()
    monkeypatch.setattr(bundle, "LIVE_DIRECTORY", live)
    monkeypatch.setattr(bundle, "LEGACY_SNAPSHOT", tmp_path / "missing.json")
    name = "MB_m1_match2_win_candidate"
    model = live / f"{name}.json"
    maps = live / f"{name}_encode_maps.json"
    pca = live / f"{name}_pca_encoder.pkl"
    model.write_bytes(b"model")
    maps.write_text("{}", encoding="utf-8")
    pca.write_bytes(b"pca")
    (live / f"{name}_threshold.json").write_text(json.dumps({"stream": "match2"}), encoding="utf-8")
    (live / f"{name}_preprocessing.json").write_text(json.dumps({
        "version": 2, "candidate_id": name, "feature_columns": ["f1"],
        "sha256": {"model": _hash(model), "encode_maps": _hash(maps), "pca_encoder": _hash(pca)},
    }), encoding="utf-8")
    audit = {"production_safe": True, "audit_version": "v2", "as_of": str(date.today()), "pnl": 1}
    audit_path = live / f"{name}_audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    assert not is_model_audit_safe(str(model), stream="match2")
    digest = resolve_candidate_bundle(str(live), name).bundle_hash
    (live / f"{name}_activation.json").write_text(json.dumps({
        "candidate_id": name, "active": True, "pending_verification": False, "bundle_hash": digest,
    }), encoding="utf-8")
    assert not is_model_audit_safe(str(model), stream="match2")
    audit.update({"candidate_id": name, "bundle_hash": digest})
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    assert is_model_audit_safe(str(model), stream="match2")
    (live / f"{name}_threshold.json").write_text('{"stream":"match2","changed":true}', encoding="utf-8")
    assert not is_model_audit_safe(str(model), stream="match2")
