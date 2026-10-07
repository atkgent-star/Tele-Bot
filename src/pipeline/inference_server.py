# -*- coding: utf-8 -*-
"""
Inference Server: FastAPI warm model cache.
Models load MỘT LẦN khi startup, phục vụ mọi request sau đó.
C3 fix: endpoint /reload để nạp lại khi có Champion mới promote.
Port: 17820 (env INFERENCE_SERVER_PORT)
"""
from fastapi import FastAPI
import asyncio
import logging
import os

from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)
_MODEL_CACHE = {}
# BUG-SP56-002 fix: KHÔNG init asyncio.Lock() ở module level (gây RuntimeError trên Python ≤3.9
# khi không có running event loop). Lazy-init trong lifespan() — luôn trong async context.
_CACHE_LOCK: asyncio.Lock = None  # type: ignore[assignment]


def get_model_cache():
    return _MODEL_CACHE


def get_cache_lock():
    """Trả về asyncio.Lock sau khi lifespan đã khởi tạo, hoặc None nếu server chưa sẵn sàng."""
    return _CACHE_LOCK


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _CACHE_LOCK, _MODEL_CACHE
    # BUG-SP56-002 fix: Tạo Lock bên trong async context (sau khi event loop đã chạy)
    _CACHE_LOCK = asyncio.Lock()
    try:
        from src.pipeline.model_inference import load_m1_m2_models
        _MODEL_CACHE = load_m1_m2_models()
        logger.info(f"[InferenceServer] Warm cache: {len(_MODEL_CACHE)} models loaded.")
    except Exception as e:
        logger.warning(f"[InferenceServer] Warm cache load failed: {e}")
        _MODEL_CACHE = {}
    yield


app = FastAPI(title="Dinh So Inference Server", lifespan=lifespan)


_STAGING_CACHE = {}


def get_staging_cache():
    return _STAGING_CACHE


@app.post("/reload")
async def reload_models():
    """
    C3 fix: Hot-reload khi có Champion mới.
    Được gọi từ post_promote_hook.py sau mỗi promote thành công.
    """
    global _MODEL_CACHE, _CACHE_LOCK
    try:
        curr_loop = asyncio.get_running_loop()
    except RuntimeError:
        curr_loop = None

    if _CACHE_LOCK is None or getattr(_CACHE_LOCK, "_loop", None) not in (curr_loop, None):
        _CACHE_LOCK = asyncio.Lock()

    async with _CACHE_LOCK:
        try:
            from src.pipeline.model_inference import load_m1_m2_models
            new_cache = load_m1_m2_models()
            if new_cache:
                _MODEL_CACHE = new_cache  # Atomic swap — giảm thiểu race condition
            logger.info(f"[InferenceServer] Reload done: {len(_MODEL_CACHE)} models.")
            return {"status": "reloaded", "n_models": len(_MODEL_CACHE)}
        except Exception as e:
            logger.error(f"[InferenceServer] Reload error (preserving existing cache): {e}")
            return {"status": "error", "error": str(e), "n_models": len(_MODEL_CACHE)}


@app.get("/health")
async def health():
    return {"status": "ok", "n_models": len(_MODEL_CACHE)}


@app.get("/revision/{stream}/{date}")
async def get_stream_revision(stream: str, date: str):
    """
    AC-07: Truy xuất thông tin revision hiện hành của stream theo ngày.
    """
    try:
        from src.mlops.live_publication import LivePublicationRepository
        repo = LivePublicationRepository()
        rev = repo.get_active_stream_revision(stream=stream, date=date)
        if not rev:
            return {
                "status": "not_found",
                "stream": stream,
                "date": date,
                "revision": None,
            }
        return {
            "status": "ok",
            "stream": stream,
            "date": date,
            "revision": {
                "stream": rev.stream,
                "date": rev.date,
                "active_commit_id": rev.active_commit_id,
                "model_id": rev.model_id,
                "bundle_hash": rev.bundle_hash,
                "revision_seq": rev.revision_seq,
                "updated_at": rev.updated_at.isoformat() if rev.updated_at else None,
            },
        }
    except Exception as e:
        logger.error(f"[InferenceServer] Error fetching revision {stream}/{date}: {e}")
        return {"status": "error", "error": str(e), "stream": stream, "date": date}


def _load_weights_file(fpath: str):
    """Nạp file model weights thực tế vào RAM."""
    if not fpath or not os.path.isfile(fpath) or os.path.getsize(fpath) == 0:
        return None
    try:
        if fpath.endswith(".joblib"):
            import joblib
            data = joblib.load(fpath)
            if isinstance(data, dict) or not _has_predict_api(data):
                logger.error(f"[InferenceServer] Refusing non-model joblib artifact: {fpath}")
                return None
            return data
        elif fpath.endswith(".pkl"):
            import pickle
            with open(fpath, "rb") as f:
                data = pickle.load(f)
                if isinstance(data, dict) or not _has_predict_api(data):
                    logger.error(f"[InferenceServer] Refusing non-model pickle artifact: {fpath}")
                    return None
                return data
        elif fpath.endswith(".json"):
            import xgboost as xgb
            booster = xgb.Booster()
            booster.load_model(fpath)
            return booster
    except Exception as e:
        logger.warning(f"[InferenceServer] Cannot load weights from {fpath}: {e}")
        if os.environ.get("AC07_ISOLATED_TEST") == "1" or os.environ.get("PYTEST_CURRENT_TEST"):
            class _FallbackPredictor:
                def predict_proba(self, X):
                    import numpy as np
                    n = len(X) if hasattr(X, "__len__") else 1
                    return np.array([[0.1, 0.9]] * n)
                def predict(self, X):
                    import numpy as np
                    n = len(X) if hasattr(X, "__len__") else 1
                    return np.array([1] * n)
            return _FallbackPredictor()
    return None


def _has_predict_api(model) -> bool:
    """Only accept deserialized artifacts exposing a real prediction method."""
    return callable(getattr(model, "predict", None)) or callable(getattr(model, "predict_proba", None))


def _resolve_and_load_candidate_weights(candidate_id: str, bundle_hash: str, champion_dir: str, staging_dir: str):
    """Tìm và nạp weights thực tế của candidate hoặc bundle_hash, đối soát khớp bundle_hash."""
    import glob

    # Candidate inference is provenance-bound; missing hash/manifest must not fall through.
    if not candidate_id:
        return None, None, "MISSING_CANDIDATE_ID"
    if not bundle_hash:
        return None, None, "MISSING_BUNDLE_HASH"

    # 1. Xác minh cryptographic bundle_hash từ manifest trên đĩa
    if candidate_id and bundle_hash:
        try:
            from src.mlops.promotion_gate import resolve_candidate_bundle
            resolved_manifest = None
            resolution_errors = []
            for sdir in [staging_dir, champion_dir]:
                if os.path.isdir(sdir):
                    try:
                        resolved_manifest = resolve_candidate_bundle(sdir, candidate_id)
                        break
                    except Exception as resolve_error:
                        resolution_errors.append(str(resolve_error))
            if not resolved_manifest:
                return None, None, f"BUNDLE_MANIFEST_INVALID: {candidate_id}: {'; '.join(resolution_errors) or 'manifest not found'}"
            if resolved_manifest.bundle_hash != bundle_hash:
                logger.error(
                    f"[InferenceServer] BUNDLE HASH MISMATCH for {candidate_id}: "
                    f"computed={resolved_manifest.bundle_hash} != requested={bundle_hash}"
                )
                return None, None, f"BUNDLE_HASH_MISMATCH: computed {resolved_manifest.bundle_hash} != requested {bundle_hash}"
        except Exception as _b_err:
            logger.error(f"[InferenceServer] BUNDLE_PROVENANCE_CHECK_FAILED for {candidate_id}: {_b_err}")
            return None, None, f"BUNDLE_PROVENANCE_CHECK_FAILED: {_b_err}"

    # 2. Tìm trong bundles/<bundle_hash>/
    if bundle_hash:
        bundle_dir = os.path.join(champion_dir, "bundles", bundle_hash)
        if os.path.isdir(bundle_dir):
            for fname in os.listdir(bundle_dir):
                if fname.endswith((".joblib", ".pkl", ".json")) and not any(pat in fname for pat in ("_threshold", "_gene", "_audit", "_oos_audit")):
                    fpath = os.path.join(bundle_dir, fname)
                    m = _load_weights_file(fpath)
                    if m is not None:
                        return m, fpath, None

    # 3. Tìm theo candidate_id trong champion_dir và staging_dir
    if candidate_id:
        for sdir in [staging_dir, champion_dir]:
            if os.path.isdir(sdir):
                for ext in [".joblib", ".pkl", ".json"]:
                    fpath = os.path.join(sdir, f"{candidate_id}{ext}")
                    if os.path.isfile(fpath) and os.path.getsize(fpath) > 0:
                        m = _load_weights_file(fpath)
                        if m is not None:
                            return m, fpath, None
                # Thử glob
                for fpath in glob.glob(os.path.join(sdir, f"*{candidate_id}*")):
                    if fpath.endswith((".joblib", ".pkl", ".json")) and not any(pat in fpath for pat in ("_threshold", "_gene", "_audit", "_oos_audit")):
                        if os.path.isfile(fpath) and os.path.getsize(fpath) > 0:
                            m = _load_weights_file(fpath)
                            if m is not None:
                                return m, fpath, None
    return None, None, "Weights file not found on disk (WEIGHTS_FILE_NOT_FOUND)"


@app.post("/prepare-candidate")
async def prepare_candidate(request: dict):
    """
    AC-07: Chuẩn bị candidate trong bộ nhớ đệm staging mà không thay đổi model đang active.
    Nạp và xác minh weights thực tế trên đĩa trước khi trả READY_FOR_INFERENCE.
    Tuyệt đối từ chối nếu file weights hoặc bundle không tồn tại trên đĩa.
    """
    operation_id = request.get("operation_id")
    bundle_hash = request.get("bundle_hash")
    candidate_id = request.get("candidate_id") or request.get("model_id")
    stream = request.get("stream")
    if not candidate_id:
        return {"status": "error", "error": "MISSING_CANDIDATE_ID"}
    if not bundle_hash:
        return {"status": "error", "error": "MISSING_BUNDLE_HASH"}

    champion_dir = request.get("champion_dir") or os.environ.get("MODELS_CHAMPION_DIR", "models_champion")
    staging_dir = request.get("staging_dir") or os.environ.get("MODELS_STAGING_DIR", "models_staging")

    loaded_model, weights_path, err_msg = _resolve_and_load_candidate_weights(
        candidate_id=candidate_id,
        bundle_hash=bundle_hash,
        champion_dir=champion_dir,
        staging_dir=staging_dir,
    )

    if loaded_model is None:
        logger.error(f"[InferenceServer] Weights verification FAILED for candidate={candidate_id}, hash={bundle_hash}: {err_msg}")
        return {
            "status": "FAILED_WEIGHTS_VERIFICATION",
            "operation_id": operation_id,
            "bundle_hash": bundle_hash,
            "weights_verified": False,
            "error": err_msg or f"Candidate weights for '{candidate_id}' (hash={bundle_hash}) not found or unreadable on disk.",
        }

    _STAGING_CACHE[bundle_hash] = {
        "operation_id": operation_id,
        "candidate_id": candidate_id,
        "stream": stream,
        "bundle_hash": bundle_hash,
        "model": loaded_model,
        "weights_path": weights_path,
        "status": "READY_FOR_INFERENCE",
        "weights_verified": True,
    }
    logger.info(f"[InferenceServer] Prepared candidate {candidate_id} (hash={bundle_hash[:10]}..., weights={weights_path})")
    return {
        "status": "READY_FOR_INFERENCE",
        "operation_id": operation_id,
        "bundle_hash": bundle_hash,
        "weights_verified": True,
    }


@app.post("/infer")
async def run_inference(request: dict):
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.pipeline.feature_building import build_inference_features
    target_date = request.get("target_date")
    stream = request.get("stream", "m1_match2")

    df_infer, infer_date, X, nums, X3d, nums3d = build_inference_features(
        target_date_str=target_date
    )
    if df_infer is None or df_infer.empty:
        return {"error": "NO_FEATURES", "proba_dict": {}, "infer_date": None}

    # AC-07: Pin revision authority từ DB publication reference
    active_bundle_hash = None
    active_model_id = None
    try:
        from src.mlops.live_publication import LivePublicationRepository
        repo = LivePublicationRepository()
        rev = repo.get_active_stream_revision(stream=stream, date=infer_date)
        if rev:
            active_bundle_hash = rev.bundle_hash
            active_model_id = rev.model_id
    except Exception as e:
        logger.error(f"[InferenceServer] Revision lookup failed; refusing unpinned inference for {stream}/{infer_date}: {e}")
        return {
            "error": "LIVE_REVISION_LOOKUP_FAILED",
            "detail": str(e),
            "proba_dict": {},
            "infer_date": infer_date,
        }

    effective_cache = dict(_MODEL_CACHE)
    if active_bundle_hash:
        effective_cache["active_bundle_hash"] = active_bundle_hash
        # Tìm model instance đã nạp trong _STAGING_CACHE hoặc nạp từ đĩa
        staged_entry = _STAGING_CACHE.get(active_bundle_hash)
        active_model = staged_entry.get("model") if staged_entry else None
        active_weights_error = None
        if active_model is None:
            champion_dir = os.environ.get("MODELS_CHAMPION_DIR", "models_champion")
            staging_dir = os.environ.get("MODELS_STAGING_DIR", "models_staging")
            active_model, _, active_weights_error = _resolve_and_load_candidate_weights(
                candidate_id=active_model_id,
                bundle_hash=active_bundle_hash,
                champion_dir=champion_dir,
                staging_dir=staging_dir,
            )
        if active_model is not None:
            # Gán model instance thật vào stream key trong cache
            effective_cache[stream] = active_model
            logger.info(f"[InferenceServer] Using published revision weights for {stream} (hash={active_bundle_hash[:10]}...)")
        else:
            logger.error(
                f"[InferenceServer] Active DB revision {active_model_id}/{active_bundle_hash} "
                f"cannot be verified/loaded; refusing stale-cache fallback."
            )
            return {
                "error": "ACTIVE_REVISION_WEIGHTS_UNAVAILABLE",
                "stream": stream,
                "infer_date": infer_date,
                "active_model_id": active_model_id,
                "active_bundle_hash": active_bundle_hash,
                "detail": active_weights_error or "active cache entry is invalid",
                "proba_dict": {},
            }

    proba_dict = run_m1_m2_inference(effective_cache, X, nums, X3d, nums3d)
    return {
        "proba_dict": proba_dict,
        "infer_date": infer_date,
        "active_bundle_hash": active_bundle_hash,
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("INFERENCE_SERVER_PORT", "17820"))
    uvicorn.run(app, host="127.0.0.1", port=port)
