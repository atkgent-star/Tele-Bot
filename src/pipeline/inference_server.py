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


@app.post("/reload")
async def reload_models():
    """
    C3 fix: Hot-reload khi có Champion mới.
    Được gọi từ post_promote_hook.py sau mỗi promote thành công.
    """
    global _MODEL_CACHE
    # BUG-SP56-002 fix: Guard nếu _CACHE_LOCK chưa được init (ví dụ: gọi trước lifespan)
    if _CACHE_LOCK is None:
        return {"status": "error", "error": "server_not_ready", "n_models": 0}
    async with _CACHE_LOCK:
        try:
            from src.pipeline.model_inference import load_m1_m2_models
            new_cache = load_m1_m2_models()
            _MODEL_CACHE = new_cache  # Atomic swap — giảm thiểu race condition
            logger.info(f"[InferenceServer] Reload done: {len(_MODEL_CACHE)} models.")
            return {"status": "reloaded", "n_models": len(_MODEL_CACHE)}
        except Exception as e:
            logger.error(f"[InferenceServer] Reload error: {e}")
            return {"status": "error", "error": str(e), "n_models": len(_MODEL_CACHE)}


@app.get("/health")
async def health():
    return {"status": "ok", "n_models": len(_MODEL_CACHE)}


@app.post("/infer")
async def run_inference(request: dict):
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.pipeline.feature_building import build_inference_features
    df_infer, infer_date, X, nums, X3d, nums3d = build_inference_features(
        target_date_str=request.get("target_date")
    )
    if df_infer is None or df_infer.empty:
        return {"error": "NO_FEATURES", "proba_dict": {}, "infer_date": None}
    proba_dict = run_m1_m2_inference(_MODEL_CACHE, X, nums, X3d, nums3d)
    return {"proba_dict": proba_dict, "infer_date": infer_date}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("INFERENCE_SERVER_PORT", "17820"))
    uvicorn.run(app, host="127.0.0.1", port=port)
