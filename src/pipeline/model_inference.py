import os

import sys

import json

import glob

import pickle

import joblib

import logging

import xgboost as xgb

import pandas as pd

import numpy as np
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path



if sys.platform == "win32" and "pytest" not in sys.modules and not os.environ.get("PYTEST_CURRENT_TEST"):

    try:

        if hasattr(sys.stdout, "reconfigure"):

            sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    except Exception:

        pass



logger = logging.getLogger(__name__)



PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = PROJECT_ROOT



# Model tiêu thụ output của model khác — loại trừ để tránh self-loop (INF-4 / H3)

META_MODELS = {"a_allocator", "m8_consensus"}



# Serving modes cho inference (AC-S56-037)

PRODUCTION_ELIGIBLE_MODES = {

    "REAL_XGBOOST",            # Default — XGBoost JSON Booster

    "REAL_XGBOOST_ONNX_INT8",  # Quantized ONNX INT8 serving mode

}





from src.mlops.model_registry import ModelRegistry, is_model_audit_safe

from src.strategy.m8_consensus_engineer import build_consensus_matrix, get_champions

from src.config.m8_constants import M8_MODEL_PATH, M8_TOP_K_M2, M8_TOP_K_T2

from src.strategy.m8_combo_generator import generate_dynamic_combos

from src.data.database import SessionLocal, ModelSignal

try:
    from src.strategy.trainers.base_stream_trainer import (
        _append_cross_sectional_day_features as _bst_append_cross_sectional_day_features,
        _append_regime_cross_interactions as _bst_append_regime_cross_interactions,
    )
except Exception:
    _bst_append_cross_sectional_day_features = None
    _bst_append_regime_cross_interactions = None


_DEFAULT_LEGACY_GRANDFATHERED_MODELS = (
    "MB_m1_match2_win_572_0205_m1_match2",
    "MB_m1_match2_win_538_0202_m1_match2",
    "MB_m1_match2_win_588_0673_m1_match2",
    "MB_m3_match2_win_207_0421_m3_match2",
    "MB_m3_match2_win_215_0120_m3_match2",
)


def _append_cross_sectional_day_features(
    df: Optional[pd.DataFrame],
    X: Optional[pd.DataFrame] = None,
    expected_cs_cols: Optional[List[str]] = None,
) -> Optional[pd.DataFrame]:
    """Compute within-day cross-sectional z-score features (cs_z_*) in Train/Inference parity.
    (Tính đặc trưng z-score nội ngày cs_z_* đồng bộ 100% giữa Train và Inference.)
    """
    if X is None:
        if df is None:
            return None
        X = df
    if X.empty:
        return X

    out = X.copy()
    if _bst_append_cross_sectional_day_features is not None:
        try:
            df_ctx = df if (df is not None and len(df) == len(out)) else out
            res = _bst_append_cross_sectional_day_features(df_ctx, out)
            if isinstance(res, pd.DataFrame):
                out = res
        except Exception as _cs_err:
            logger.debug(f"[CS-Z] Fallback local cs_z_* computation: {_cs_err}")

    cs_targets = [str(c) for c in (expected_cs_cols or []) if str(c).startswith("cs_z_")]
    if not cs_targets:
        return out

    if df is not None and "date" in df.columns and len(df) == len(out):
        date_groups = pd.Series(df["date"].astype(str).values, index=out.index)
    elif "date" in out.columns:
        date_groups = out["date"].astype(str)
    else:
        date_groups = pd.Series("infer_day", index=out.index)

    new_cols: Dict[str, np.ndarray] = {}
    for cs_col in cs_targets:
        if cs_col in out.columns:
            continue
        base_col = cs_col[len("cs_z_"):]
        if base_col not in out.columns:
            continue
        vals = pd.to_numeric(out[base_col], errors="coerce").fillna(0.0).astype(np.float64)
        grp = vals.groupby(date_groups, sort=False)
        means = grp.transform("mean")
        stds = grp.transform(lambda s: float(np.std(s.values, ddof=0)))
        z = np.where(stds.values > 1e-9, (vals.values - means.values) / (stds.values + 1e-9), 0.0)
        new_cols[cs_col] = np.asarray(z, dtype=np.float32)

    if new_cols:
        out = pd.concat([out, pd.DataFrame(new_cols, index=out.index)], axis=1)
    return out


def _extract_model_feature_names(model_obj: Any) -> Optional[List[str]]:
    """Safely extract trained feature names from Booster, sklearn estimator, DailyRanker, or wrapper."""
    for owner in (model_obj, getattr(model_obj, "macro_model", None)):
        if owner is None:
            continue
        for attr in ("feature_names", "feature_names_in_"):
            val = getattr(owner, attr, None)
            if isinstance(val, (list, tuple, np.ndarray)) and len(val) > 0:
                return [str(c) for c in val]
    if hasattr(model_obj, "get_booster"):
        try:
            booster = model_obj.get_booster()
            val = getattr(booster, "feature_names", None)
            if isinstance(val, (list, tuple, np.ndarray)) and len(val) > 0:
                return [str(c) for c in val]
        except Exception:
            pass
    return None


def _load_evolution_gate_policy() -> Tuple[set, Dict[str, Any]]:
    """Load portfolio_execution.legacy_grandfathered_models and promotion_gate config from YAML.
    (Đọc danh sách legacy_grandfathered_models và ngưỡng promotion_gate từ config/evolution_engine.yaml.)
    """
    legacy_models = set(_DEFAULT_LEGACY_GRANDFATHERED_MODELS)
    gate_cfg: Dict[str, Any] = {
        "min_roi_lcb": 0.0,
        "max_p_perm": 0.05,
        "require_recent_regime_positive": True,
    }
    cfg_path = os.path.join("config", "evolution_engine.yaml")
    if not os.path.exists(cfg_path):
        cfg_path = os.path.join(PROJECT_ROOT, "config", "evolution_engine.yaml")
    if os.path.exists(cfg_path):
        try:
            import yaml
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            if isinstance(data, dict):
                pe = data.get("portfolio_execution") or {}
                if isinstance(pe, dict) and "legacy_grandfathered_models" in pe:
                    raw_legacy = pe.get("legacy_grandfathered_models") or []
                    legacy_models = {str(m).strip() for m in raw_legacy if m}
                pg = data.get("promotion_gate") or {}
                if isinstance(pg, dict):
                    for k in ("min_roi_lcb", "max_p_perm", "require_recent_regime_positive"):
                        if k in pg and pg[k] is not None:
                            gate_cfg[k] = pg[k]
        except Exception as _yaml_err:
            logger.debug(f"[GATE-CONFIG] Cannot read {cfg_path}: {_yaml_err}")
    return legacy_models, gate_cfg


def _load_champion_schema_and_threshold(champion_path: Optional[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Read *_preprocessing.json and *_threshold.json metadata for a champion path."""
    pre_meta: Dict[str, Any] = {}
    thr_meta: Dict[str, Any] = {}
    if not isinstance(champion_path, (str, os.PathLike)):
        return pre_meta, thr_meta
    p = Path(champion_path)
    stem = p.stem
    for sfx in ("_threshold", "_preprocessing", "_macro_only"):
        if stem.endswith(sfx):
            stem = stem[:-len(sfx)]
            break
    pre_path = p.with_name(f"{stem}_preprocessing.json")
    thr_path = p.with_name(f"{stem}_threshold.json")
    if pre_path.is_file():
        try:
            with open(pre_path, "r", encoding="utf-8") as pf:
                loaded_pre = json.load(pf)
            if isinstance(loaded_pre, dict):
                pre_meta = loaded_pre
        except Exception as _pe:
            logger.debug(f"[SCHEMA] Cannot read {pre_path}: {_pe}")
    if thr_path.is_file():
        try:
            with open(thr_path, "r", encoding="utf-8") as tf:
                loaded_thr = json.load(tf)
            if isinstance(loaded_thr, dict):
                thr_meta = loaded_thr
        except Exception as _te:
            logger.debug(f"[SCHEMA] Cannot read {thr_path}: {_te}")
    return pre_meta, thr_meta


def _extract_champion_schema_config(
    pre_meta: Dict[str, Any],
    thr_meta: Dict[str, Any],
) -> Dict[str, Any]:
    """Extract feature_schema_version, selected_features, date_constant_cols, objective_mode, min_daily_z_margin."""
    feature_schema_version = str(
        pre_meta.get("feature_schema_version")
        or thr_meta.get("feature_schema_version")
        or (thr_meta.get("lineage") or {}).get("feature_version")
        or "v2.6_causal"
    ).strip()
    selected_features = (
        pre_meta.get("selected_features")
        or pre_meta.get("feature_columns")
        or thr_meta.get("selected_features")
        or thr_meta.get("features")
        or None
    )
    if isinstance(selected_features, (list, tuple)):
        selected_features = [str(c) for c in selected_features]
    else:
        selected_features = None
    date_constant_cols = [
        str(c)
        for c in (pre_meta.get("date_constant_cols") or thr_meta.get("date_constant_cols") or [])
    ]
    best_gene = thr_meta.get("best_gene") or thr_meta.get("gene") or {}
    if not isinstance(best_gene, dict):
        best_gene = {}
    objective_mode = str(
        pre_meta.get("objective_mode")
        or thr_meta.get("objective_mode")
        or best_gene.get("objective_mode")
        or "binary"
    ).strip().lower()
    raw_z = thr_meta.get("min_daily_z_margin")
    if raw_z is None:
        raw_z = best_gene.get("min_daily_z_margin")
    try:
        min_daily_z_margin = float(raw_z) if raw_z is not None else 0.0
    except (ValueError, TypeError):
        min_daily_z_margin = 0.0
    if not np.isfinite(min_daily_z_margin) or min_daily_z_margin < 0.0:
        min_daily_z_margin = 0.0
    return {
        "feature_schema_version": feature_schema_version,
        "selected_features": selected_features,
        "date_constant_cols": date_constant_cols,
        "objective_mode": objective_mode,
        "min_daily_z_margin": min_daily_z_margin,
    }


def _validate_champion_promotion_evidence(
    champion_path: Optional[str],
    thr_meta: Dict[str, Any],
    pre_meta: Dict[str, Any],
) -> Tuple[bool, str]:
    """Enforce promotion_evidence gate for new champions while honoring legacy_grandfathered policy.
    (Bắt buộc kiểm tra promotion_evidence cho champion mới; miễn trừ có kiểm soát cho 3 legacy_grandfathered champions.)
    """
    schema_cfg = _extract_champion_schema_config(pre_meta, thr_meta)
    feature_schema_version = schema_cfg["feature_schema_version"]

    candidate_id = ""
    if isinstance(champion_path, (str, os.PathLike)):
        candidate_id = Path(champion_path).stem
        for sfx in ("_threshold", "_preprocessing", "_macro_only"):
            if candidate_id.endswith(sfx):
                candidate_id = candidate_id[:-len(sfx)]
                break
    if not candidate_id:
        candidate_id = str(thr_meta.get("candidate_id") or pre_meta.get("candidate_id") or "").strip()

    legacy_models, gate_cfg = _load_evolution_gate_policy()
    from src.data.feature_cache import VALID_SCHEMAS
    is_legacy_grandfathered = (
        bool(thr_meta.get("legacy_grandfathered", False))
        or (candidate_id in legacy_models)
    )
    if is_legacy_grandfathered and feature_schema_version not in VALID_SCHEMAS:
        return True, "legacy_grandfathered"

    ev = thr_meta.get("promotion_evidence")
    if not isinstance(ev, dict) or not ev:
        return False, "MISSING_PROMOTION_EVIDENCE"

    import math
    min_roi_lcb = float(gate_cfg.get("min_roi_lcb", 0.0))
    max_p_perm = float(gate_cfg.get("max_p_perm", 0.05))
    roi_lcb = ev.get("roi_lcb")
    p_perm = ev.get("p_perm")
    vault_power = ev.get("vault_power")

    try:
        if roi_lcb is None or not math.isfinite(float(roi_lcb)) or float(roi_lcb) <= min_roi_lcb:
            return False, f"INVALID_PROMOTION_EVIDENCE_ROI_LCB({roi_lcb})"
        if p_perm is None or not math.isfinite(float(p_perm)) or float(p_perm) >= max_p_perm:
            return False, f"INVALID_PROMOTION_EVIDENCE_P_PERM({p_perm})"
    except (ValueError, TypeError):
        return False, "NON_FINITE_PROMOTION_EVIDENCE"

    if vault_power is None:
        return False, "MISSING_PROMOTION_EVIDENCE_VAULT_POWER"
    if isinstance(vault_power, bool):
        if not vault_power:
            return False, "FAILED_PROMOTION_EVIDENCE_VAULT_POWER"
    elif isinstance(vault_power, dict):
        if (
            vault_power.get("passed") is False
            or vault_power.get("adequate") is False
            or vault_power.get("sufficient") is False
        ):
            return False, "FAILED_PROMOTION_EVIDENCE_VAULT_POWER"
    else:
        try:
            vp_val = float(vault_power)
            if not math.isfinite(vp_val) or vp_val <= 0.0:
                return False, "INVALID_PROMOTION_EVIDENCE_VAULT_POWER"
        except (ValueError, TypeError):
            return False, "NON_FINITE_PROMOTION_EVIDENCE_VAULT_POWER"

    if bool(gate_cfg.get("require_recent_regime_positive", True)):
        recent_roi = ev.get("recent_regime_roi", ev.get("roi_offline_recent"))
        if recent_roi is not None:
            try:
                if not math.isfinite(float(recent_roi)) or float(recent_roi) <= 0.0:
                    return False, f"NEGATIVE_RECENT_REGIME_ROI({recent_roi})"
            except (ValueError, TypeError):
                return False, "NON_FINITE_RECENT_REGIME_ROI"

    return True, "valid_promotion_evidence"



def load_champion_by_filename(filename: str):

    """

    Load model XGBoost hoặc HierarchicalWrapper từ tên file đầy đủ trong thư mục models_champion/.

    Hỗ trợ cả ONNX INT8 khi SERVING_MODE=REAL_XGBOOST_ONNX_INT8 (AC-S56-037).

    """

    path = os.path.join("models_champion", filename)

    if os.path.exists(path):
        from src.mlops.preprocessing_bundle import LIVE_DIRECTORY, validate_live_preprocessing
        _bundle_ok, _bundle_reason = validate_live_preprocessing(path)
        if not _bundle_ok:
            logger.warning("[LIVE GATE] %s: %s", path, _bundle_reason)
            return None
        _manifest = os.path.splitext(path)[0] + "_preprocessing.json"
        if os.path.exists(_manifest) and os.path.samefile(os.path.dirname(path), LIVE_DIRECTORY):
            try:
                with open(os.path.join(PROJECT_ROOT, "config", "trade_champions.json"), encoding="utf-8") as _config_file:
                    _config = json.load(_config_file)
                _quarantined = {q.get("model", "") if isinstance(q, dict) else q for q in _config.get("quarantined", [])}
                if not is_model_audit_safe(path, stream=filename, quarantined_models=_quarantined):
                    return None
            except (OSError, ValueError, TypeError) as exc:
                logger.warning("[LIVE GATE] Cannot validate candidate %s: %s", filename, exc)
                return None

        _pre_meta, _thr_meta = _load_champion_schema_and_threshold(path)
        _schema_cfg = _extract_champion_schema_config(_pre_meta, _thr_meta)
        from src.data.feature_cache import VALID_SCHEMAS
        if _schema_cfg["feature_schema_version"] in VALID_SCHEMAS or os.path.exists(_manifest):
            _ev_ok, _ev_reason = _validate_champion_promotion_evidence(path, _thr_meta, _pre_meta)
            if not _ev_ok:
                logger.warning("[PROMOTION GATE] %s: %s", path, _ev_reason)
                return None

        def _attach_sibling_router(m_obj):
            try:
                router_path = os.path.splitext(path)[0] + "_element_router.joblib"
                if os.path.exists(router_path):
                    from src.strategy.trainers.m2_element_router import M2ElementRouter
                    m_obj._element_router = M2ElementRouter.load(router_path)
                    logger.info(f"[LOAD] Attached M2ElementRouter: {os.path.basename(router_path)}")
            except Exception as _re:
                logger.warning(f"[LOAD] Failed attaching _element_router.joblib for {filename}: {_re}")
            try:
                cb_path = os.path.splitext(path)[0] + "_regime_codebook.joblib"
                if os.path.exists(cb_path):
                    from src.strategy.regime_codebook import MarketRegimeCodebook
                    m_obj._regime_codebook = MarketRegimeCodebook.load(cb_path)
                    logger.info(f"[LOAD] Attached MarketRegimeCodebook: {os.path.basename(cb_path)}")
            except Exception as _cbe:
                logger.warning(f"[LOAD] Failed attaching _regime_codebook.joblib for {filename}: {_cbe}")
            return m_obj

        try:

            if filename.endswith(".joblib"):

                import joblib as _joblib
                model = _joblib.load(path)
                logger.info(f"[LOAD] Champion loaded (JOBLIB MultiFamily): {filename}")

            elif filename.endswith(".pkl"):

                import joblib as _joblib
                _loaded_pkl = _joblib.load(path)
                if hasattr(_loaded_pkl, "predict_raw") or (hasattr(_loaded_pkl, "predict_proba") and not hasattr(_loaded_pkl, "get_booster")):
                    model = _loaded_pkl
                    logger.info(f"[LOAD] Champion loaded (MultiFamily PKL): {filename}")
                elif hasattr(_loaded_pkl, "predict_proba") and hasattr(_loaded_pkl, "ranker_"):
                    model = _loaded_pkl
                    logger.info(f"[LOAD] Champion loaded (DailyRanker adapter PKL): {filename}")
                else:
                    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                    model = HierarchicalWrapper.load_bundle(path, mmap_mode='r')
                    logger.info(f"[LOAD] Champion loaded (PKL bundle with mmap): {filename}")

            else:

                # Kiểm tra chế độ ONNX INT8 nếu được chỉ định và file .onnx tồn tại (AC-S56-037)

                onnx_path = os.path.splitext(path)[0] + ".onnx"

                serving_mode = os.environ.get("SERVING_MODE", "REAL_XGBOOST")

                if serving_mode == "REAL_XGBOOST_ONNX_INT8" and os.path.exists(onnx_path):

                    try:

                        import onnxruntime as ort

                        opts = ort.SessionOptions()

                        opts.intra_op_num_threads = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))

                        model = ort.InferenceSession(onnx_path, opts, providers=["CPUExecutionProvider"])

                        logger.info(f"[LOAD] Champion loaded (ONNX INT8): {onnx_path} (mode=REAL_XGBOOST_ONNX_INT8)")
                        return model

                    except Exception as onnx_err:

                        logger.warning(f"[LOAD] ONNX load failed ({onnx_err}), falling back to XGBoost Booster")



                # H1 fix: đọc INFERENCE_BOOSTER_NTHREAD (biến riêng, không phải INFERENCE_MAX_THREADS)

                _nthread = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))

                model = xgb.Booster({"nthread": _nthread})

                model.load_model(path)

                logger.info(f"[LOAD] Champion loaded (JSON): {filename} (nthread={_nthread})")

            model.champion_path = path
            return _attach_sibling_router(model)

        except Exception as e:

            logger.error(f"[ERROR] Cannot load {filename}: {e}")

    return None





def get_active_trade_models() -> set:

    """

    Xác định danh sách các model/stream được tick chọn cho Live Trading.

    Tự động chuẩn hóa cả tên đầy đủ (MB_m3_combo2_win_...) lẫn stream key (m3_combo2, a_allocator, m8_consensus).

    """

    config_path = "config/trade_champions.json"

    if os.path.exists(config_path):

        try:

            with open(config_path, "r", encoding="utf-8") as f:

                cfg = json.load(f)

            selected = cfg.get("selected_models")

            if isinstance(selected, list) and selected:

                active_set = set(selected)

                # Chuẩn hóa thêm stream key ngắn gọn cho từng model được tick

                for s in selected:

                    s_lower = str(s).lower()

                    for mod in ["m1", "m2", "m3", "m4"]:

                        for st in ["match2", "top2", "top3", "match3", "combo2", "combo3"]:

                            if f"{mod}_{st}" in s_lower:

                                active_set.add(f"{mod}_{st}")

                    if "allocator" in s_lower:

                        active_set.add("a_allocator")

                    if "consensus" in s_lower or "m8" in s_lower:

                        active_set.add("m8_consensus")

                return active_set

        except Exception as e:

            logger.warning(f"Lỗi đọc config/trade_champions.json: {e}")



    # Fallback mặc định: Tự động chọn các model có PnL > 0 từ holdout_results

    active_set = set()

    holdout_path = "cache/holdout_results.json"

    if os.path.exists(holdout_path):

        try:

            with open(holdout_path, "r", encoding="utf-8") as f:

                h_data = json.load(f)

            for champ in h_data.get("champions", []):

                pnl = float(champ.get("pnl", champ.get("oos_pnl", champ.get("net_pnl", 0))))

                name = champ.get("name", "")

                if pnl > 0:

                    active_set.add(name)

                    for mod in ["m1", "m2", "m3", "m4"]:

                        for st in ["match2", "top2", "top3", "match3", "combo2", "combo3"]:

                            if f"{mod}_{st}" in name.lower():

                                active_set.add(f"{mod}_{st}")

        except Exception:

            pass



    if not active_set:

        active_set = {"m1_match2", "m2_match2", "m1_combo2", "m2_combo2", "a_allocator", "m8_consensus"}



    return active_set





def load_best_model(prefix, min_pnl: float = None):

    """Lấy model JSON có PnL cao nhất theo danh sách được tick chọn. Hỗ trợ cả 2 format: 'champions' và 'champions_by_stream'."""

    holdout_path = "cache/holdout_results.json"

    if os.path.exists(holdout_path):

        try:

            with open(holdout_path, "r", encoding="utf-8") as f:

                data = json.load(f)

            

            # Format 1: flat list 'champions'

            candidates = data.get("champions", [])

            

            # Format 2: dict 'champions_by_stream' — flatten tất cả group lại

            if not candidates and "champions_by_stream" in data:

                for group_models in data["champions_by_stream"].values():

                    candidates.extend(group_models)

            

            for champ in candidates:

                champ_name = champ.get("name", "")

                # BUG 2 FIX: Dùng chuỗi or để tránh bẫy 'pnl: None' trong holdout_results

                raw_pnl = champ.get("pnl") or champ.get("oos_pnl") or champ.get("net_pnl") or champ.get("wfo_holdout_pnl") or 0.0

                champ_pnl = float(raw_pnl)

                if prefix in champ_name:

                    if min_pnl is not None and champ_pnl <= min_pnl:

                        logger.info(f"[SELECTION-FILTER] Champion {champ_name} bi bo qua do PnL ({champ_pnl}) <= {min_pnl}")

                        return None

                    top_champ_path = os.path.join("models_champion", champ_name)

                    # BUG 2 FIX: Nếu holdout_results không có extension, thử các extension hợp lệ

                    if not os.path.exists(top_champ_path):

                        for ext in [".json", ".joblib", ".pkl"]:

                            if os.path.exists(f"{top_champ_path}{ext}"):

                                top_champ_path = f"{top_champ_path}{ext}"

                                break

                    if os.path.exists(top_champ_path):

                        if not is_model_audit_safe(top_champ_path, stream=prefix):

                            logger.warning("[LIVE GATE] Holdout candidate %s không đủ audit/activation", champ_name)

                            continue

                        # SAFETY GATE: Kiểm tra xem candidate có đang trong pipeline chưa hoàn thành không

                        try:

                            from src.mlops.pipeline_state import is_champion_trade_ready, extract_champion_hash, _state_path

                            c_hash = extract_champion_hash(top_champ_path)

                            if os.path.exists(_state_path(c_hash)) and not is_champion_trade_ready(c_hash):

                                logger.warning(f"[SAFETY GATE] Champion {champ_name} (hash={c_hash}) chưa hoàn tất post-promote pipeline -> bỏ qua, tìm candidate khác.")

                                continue

                        except Exception as gate_err:

                            logger.warning(f"[SAFETY GATE] Lỗi kiểm tra trade ready (bỏ qua): {gate_err}")



                        model = xgb.Booster()

                        model.load_model(top_champ_path)

                        model.champion_path = top_champ_path
                        logger.info(f"[LOAD] Holdout champion loaded: {champ_name}")

                        return model

        except Exception as e:

            logger.warning(f"[WARN] Cannot read holdout_results.json: {e}")



    # Fallback: glob search by prefix pattern

    files = glob.glob(f"models_champion/*{prefix}*.json")

    # Exclude non-model json files

    exclude_patterns = [

        "_threshold", "_encode_maps", "_golden", "_strategy", "_pnl_report",

        "_audit", "_activation", "_xai_importance", "_calibration", "_equity_curve", "_pca_encoder", "_oos_audit", "_preprocessing"

    ]

    files = [f for f in files if not any(pat in f for pat in exclude_patterns)]

    if not files:

        files = glob.glob(f"models/*{prefix}*.json")

        files = [f for f in files if not any(pat in f for pat in exclude_patterns)]

        if not files:

            return None



    # BUG 3 FIX: Lọc bỏ model bị Quarantine khỏi glob fallback

    # Trước đây glob không đọc trade_champions.json → model bị cách ly vẫn có thể được load

    try:

        _quar_path = "config/trade_champions.json"

        if os.path.exists(_quar_path):

            with open(_quar_path, "r", encoding="utf-8") as _qf:

                _qcfg = json.load(_qf)

            _quarantined_names = {

                q.get("model", "") for q in _qcfg.get("quarantined", [])

            }

            if _quarantined_names:

                _before = len(files)

                files = [

                    f for f in files

                    if os.path.basename(f) not in _quarantined_names

                    and os.path.splitext(os.path.basename(f))[0] not in _quarantined_names

                ]

                _removed = _before - len(files)

                if _removed > 0:

                    logger.info(f"[QUARANTINE FILTER] Đã loại {_removed} model(s) bị cách ly khỏi fallback search")

                if not files:

                    logger.warning(f"[QUARANTINE FILTER] Tất cả glob results cho '{prefix}' đều bị quarantine.")

                    return None

    except Exception as _qe:

        logger.warning(f"[QUARANTINE FILTER] Không đọc được quarantine list: {_qe} — bỏ qua filter")

    

    def get_pnl(f):

        # Ưu tiên đọc từ file json nếu có key oos_pnl

        try:

            with open(f, "r", encoding="utf-8") as jf:

                jdata = json.load(jf)

                if jdata.get("oos_pnl") is not None:

                    return float(jdata["oos_pnl"])

                if jdata.get("pnl") is not None:

                    return float(jdata["pnl"])

        except Exception:

            pass

        # Fallback đọc từ tên file

        try:

            return float(f.split("_win_")[-1].split(".json")[0].split("_")[0])

        except Exception:

            return -999999999.0

            

    # Lọc bỏ các file chưa trade-ready nếu có pipeline state

    ready_files = []

    for f in sorted(files, key=get_pnl, reverse=True):

        if not is_model_audit_safe(f, stream=prefix):

            continue

        try:

            from src.mlops.pipeline_state import is_champion_trade_ready, extract_champion_hash, _state_path

            f_hash = extract_champion_hash(f)

            if os.path.exists(_state_path(f_hash)) and not is_champion_trade_ready(f_hash):

                logger.warning(f"[SAFETY GATE] Fallback file {os.path.basename(f)} chưa trade ready -> bỏ qua.")

                continue

        except Exception:

            pass

        ready_files.append(f)



    if not ready_files:

        return None  # Không fallback sang file audit/activation chưa đủ điều kiện Live



    for best_file in sorted(ready_files, key=get_pnl, reverse=True):

        best_pnl = get_pnl(best_file)

        if min_pnl is not None and best_pnl <= min_pnl:

            logger.info(f"[SELECTION-FILTER] Model prefix {prefix} (file: {os.path.basename(best_file)}) bi bo qua do PnL ({best_pnl}) <= {min_pnl}")

            continue

        try:

            model = xgb.Booster()

            model.load_model(best_file)

            model.champion_path = best_file
            logger.info(f"[LOAD] Fallback by filename: {os.path.basename(best_file)} (PnL: {best_pnl})")

            return model

        except Exception as e:

            logger.warning(f"[LOAD] Cannot load candidate {best_file}: {e}")

    return None



def adapt_dmatrix_for_model(X: pd.DataFrame, model) -> xgb.DMatrix:

    """Adapter Pattern: Ánh xạ cấu trúc dữ liệu mới về chuẩn cũ"""

    if not model:

        return None

        

    expected_features = None

    if hasattr(model, 'feature_names'):

        expected_features = model.feature_names

    elif hasattr(model, 'feature_names_in_'):

        expected_features = model.feature_names_in_

        

    if not expected_features:

        return xgb.DMatrix(X)

        

    X_adapted = X.copy()

    

    rename_map = {

        'is_lo_roi': 'is_drop',

        'lo_roi_count': 'drop_count',

        'lo_hits': 'match_2_hits',

        'lo_hits_next_3_days': 'match_2_hits_next_3_days',

        'is_de': 'is_top_2'

    }

    

    for old_col, new_col in rename_map.items():

        if new_col in X_adapted.columns:

            X_adapted[old_col] = X_adapted[new_col]

            

    final_cols = []

    for col in expected_features:

        if col in X_adapted.columns:

            final_cols.append(X_adapted[col])

        else:

            final_cols.append(pd.Series(0, index=X_adapted.index, name=col))

            

    X_final = pd.concat(final_cols, axis=1)

    return xgb.DMatrix(X_final)



class ResolvedPAbs(float):
    source: str = "threshold_json"
    def __new__(cls, val, source="threshold_json"):
        obj = super().__new__(cls, val)
        obj.source = source
        return obj
    def __iter__(self):
        return iter((float(self), self.source))


def resolve_model_pca_encoder(model_path: str) -> Optional[str]:
    """Strictly resolve THIS model's own PCA encoder via Path.stem (supports .joblib/.json/.ubj/.pkl).
    NEVER glob across other champions in models_champion/ (REC-24 / BUG-1)."""
    if not model_path:
        return None
    p = Path(model_path)
    direct_pca = p.with_name(f"{p.stem}_pca_encoder.pkl")
    if direct_pca.is_file() and not direct_pca.is_symlink():
        return str(direct_pca)
    return None


def resolve_p_abs(model_key: str, *args, **kwargs) -> ResolvedPAbs:
    """
    Xác định P_abs theo ModelRegistry SSoT & provenance-checked CIO cache (REC-25, REC-26 / BUG-11, BUG-11b).
    Hỗ trợ cả unpack tuple (p_abs, src) lẫn so sánh trực tiếp float (p_abs == 0.5746).
    """
    import os, json
    from pathlib import Path
    from datetime import datetime

    best_champion_file = kwargs.get("best_champion_file")
    if not best_champion_file and args:
        for a in args:
            if isinstance(a, str) and ("_win_" in a or a.endswith((".json", ".joblib", ".pkl"))):
                best_champion_file = a
                break

    # 1. Env override
    clean_key = model_key.upper().replace('-', '_')
    env_override = os.environ.get(f"CIO_P_ABS_{clean_key}")
    if env_override:
        try:
            return ResolvedPAbs(float(env_override), "env_override")
        except ValueError:
            pass

    # 2. Resolve active champion threshold file
    th_path = None
    champion_stem = ""
    if best_champion_file:
        p = Path(best_champion_file)
        if str(p).endswith("_threshold.json") and p.exists():
            th_path = str(p)
            champion_stem = p.stem[:-len("_threshold")]
        else:
            direct_th = p.with_name(f"{p.stem}_threshold.json")
            if direct_th.exists():
                th_path = str(direct_th)
                champion_stem = p.stem
    if not th_path:
        module_name = "m3" if "m3_" in model_key else ("m2" if "m2_" in model_key else ("m4" if "m4_" in model_key else "m1"))
        stream_name = model_key.replace(f"{module_name}_", "")
        active_p = None
        try:
            from src.mlops.model_registry import ModelRegistry
            active_p = ModelRegistry().get_best_model_path(module_name, stream_name)
            if active_p:
                p = Path(active_p)
                direct_th = p.with_name(f"{p.stem}_threshold.json")
                if direct_th.exists():
                    th_path = str(direct_th)
                    champion_stem = p.stem
        except Exception:
            active_p = None
        # Only if ModelRegistry has no active champion, fallback to non-quarantined threshold glob
        # (Chỉ glob fallback khi ModelRegistry không có champion, luôn loại trừ quarantine/)
        if not th_path and not active_p:
            import glob as _glob_fb
            quarantined_set = set()
            tc_path = "config/trade_champions.json"
            if os.path.exists(tc_path):
                try:
                    with open(tc_path, "r", encoding="utf-8") as _tcf:
                        _tc = json.load(_tcf)
                    for _q in _tc.get("quarantined", []):
                        qname = _q.get("model", "") if isinstance(_q, dict) else str(_q)
                        if qname:
                            quarantined_set.add(qname)
                except Exception:
                    pass
            fb_candidates = [
                f for f in sorted(_glob_fb.glob(f"models_champion/*{model_key}*_threshold.json"))
                if "quarantine" not in f.replace("\\", "/").lower()
                and not any(q in os.path.basename(f) for q in quarantined_set)
            ]
            if fb_candidates:
                th_path = fb_candidates[-1]
                champion_stem = Path(th_path).stem.replace("_threshold", "")

    champion_p_abs = 0.0
    cio_override_disabled = False
    if th_path and os.path.exists(th_path):
        try:
            with open(th_path, "r", encoding="utf-8") as f:
                th_data = json.load(f)
            _best_g_rpa = th_data.get("best_gene") if isinstance(th_data.get("best_gene"), dict) else {}
            _gate_mode_rpa = str(
                th_data.get("gate_mode") or _best_g_rpa.get("gate_mode") or ""
            ).strip().lower()
            if _gate_mode_rpa == "rolling_2gate":
                return ResolvedPAbs(0.0, "rolling_2gate_managed")
            cio_override_disabled = bool(th_data.get("cio_override_disabled", False))
            p_raw = float(
                th_data.get(
                    "p_abs_oos_p10",
                    th_data.get("p_abs_threshold", th_data.get("p_abs", th_data.get("threshold", 0.0))),
                )
            )
            if p_raw > 1.0:
                p_raw = p_raw / 100.0
            if 0.0 < p_raw <= 1.0:
                champion_p_abs = p_raw
        except Exception as e:
            logger.warning(f"[CONFIDENCE-GATE] Lỗi đọc {th_path}: {e}")

    # Respect champion-level opt-out from CIO dynamic overrides (e.g. M1/M3 grandfathered champions)
    # (Tôn trọng cờ khóa ngưỡng gốc của champion để CIO không tự ghi đè từ audit cũ)
    if cio_override_disabled and champion_p_abs > 0.0:
        return ResolvedPAbs(champion_p_abs, "champion_threshold_locked")

    # 3. Check CIO Advisor cache with Stale & Provenance Guard
    cio_cache_path = "cache/cio_confidence_thresholds.json"
    if os.path.exists(cio_cache_path):
        try:
            with open(cio_cache_path, "r", encoding="utf-8") as f:
                cio_data = json.load(f)
            if model_key in cio_data and "p_abs" in cio_data[model_key]:
                entry = cio_data[model_key]
                cio_p_abs = float(entry["p_abs"])
                cio_method = str(entry.get("method", ""))
                cid = entry.get("champion_id")
                comp_at = entry.get("computed_at", "")
                is_stale = False
                if comp_at:
                    try:
                        age_days = (datetime.now() - datetime.fromisoformat(comp_at)).total_seconds() / 86400.0
                        if age_days > 14:
                            is_stale = True
                    except Exception:
                        is_stale = True

                # Do not let CIO insufficient-sample 1.0 default-block override a valid calibrated champion threshold
                # (Không để CIO 1.0 do thiếu mẫu đè lên ngưỡng p_abs đã hiệu chỉnh hợp lệ của champion)
                is_default_block_conflict = (
                    cio_method == "insufficient_sample_default_block"
                    and cio_p_abs >= 0.999
                    and 0.0 < champion_p_abs < 0.99
                )

                # Require explicit champion_id provenance when an active champion already has calibrated p_abs
                # (Bắt buộc khớp champion_id khi champion đang chạy đã hiệu chỉnh p_abs, tránh CIO gộp sai thang xác suất)
                if champion_stem and champion_p_abs > 0.0:
                    provenance_match = bool(cid and cid == champion_stem)
                else:
                    provenance_match = bool(not cid or not champion_stem or cid == champion_stem)
                floor_safe = bool(champion_p_abs <= 0 or cio_p_abs >= champion_p_abs * 0.95)

                if provenance_match and not is_stale and floor_safe and not is_default_block_conflict:
                    return ResolvedPAbs(cio_p_abs, "cio_advisor")
                else:
                    logger.info(
                        f"[CIO-GUARD] Refusing stale/mismatched/default-block CIO for {model_key} "
                        f"(match={provenance_match}, stale={is_stale}, floor={floor_safe}, default_block_conflict={is_default_block_conflict}). "
                        f"Using champion {champion_p_abs:.4f}."
                    )
        except Exception as e:
            logger.warning(f"[CONFIDENCE-GATE] Lỗi đọc cio_confidence_thresholds.json: {e}")

    if champion_p_abs > 0.0:
        return ResolvedPAbs(champion_p_abs, "threshold_json_p10_fallback")

    return ResolvedPAbs(0.0, "no_source_found")





def _save_today_gate_status(model_key: str, status_record: dict):

    """Lưu vết trạng thái gate hôm nay phục vụ Dashboard SSE (Task S47-5)"""

    import os, json

    cache_file = "cache/today_confidence_status.json"

    os.makedirs("cache", exist_ok=True)

    all_status = {}

    today_prefix = str(pd.Timestamp.now().date())

    if os.path.exists(cache_file):

        try:

            with open(cache_file, "r", encoding="utf-8") as f:

                raw_data = json.load(f)

                # Dọn dẹp các bản ghi cũ của ngày hôm trước để tránh stale leak

                for k, v in raw_data.items():

                    if isinstance(v, dict) and str(v.get("updated_at", "")).startswith(today_prefix):

                        all_status[k] = v

        except Exception:

            all_status = {}

    all_status[model_key] = status_record

    try:

        with open(cache_file, "w", encoding="utf-8") as f:

            json.dump(all_status, f, indent=2, ensure_ascii=False)

    except Exception as e:

        logger.warning(f"[CONFIDENCE-GATE] Không thể ghi today_confidence_status.json: {e}")


def _ensure_rolling_gate_history_if_needed(
    gate,
    champion_id: str,
    model,
    infer_date_str: str,
    rg_cfg: dict,
    thr_meta: dict,
    pre_meta: dict,
    encode_maps: Optional[dict],
    is_ranking_mode: bool,
    date_constant_cols: set,
    model_feature_names: Optional[list],
    selected_features: Optional[list],
) -> list:
    """Backfill W-day rolling history using the exact active model artifact when cold-started (REQ-F-6304)."""
    history = gate.load_history(champion_id)
    past_recs = [r for r in history if str(r.get("date", ""))[:10] < infer_date_str]
    min_warmup = int(rg_cfg.get("min_warmup_days", 20) or 20)
    win_days = int(rg_cfg.get("window_days", 60) or 60)

    if len(past_recs) >= min_warmup:
        return history
    if os.environ.get("ROLLING_GATE_DISABLE_AUTO_BACKFILL", "0").strip().lower() in ("1", "true", "yes"):
        return history
    if not os.path.exists("dinhso.db"):
        return history

    try:
        from src.strategy.reality_gap_evaluator import RealityGapEvaluator
        from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim, get_rolling_gate_scores

        ev = RealityGapEvaluator(db_path="dinhso.db", staging_dir="models_champion")
        region = str((thr_meta or {}).get("region") or "MB")
        as_of_dt = (pd.Timestamp(infer_date_str) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        draws_w = ev._load_draws_for_inference(region, win_days + 15, as_of=as_of_dt)
        if not draws_w:
            return history
        df_w = ev._build_feature_matrix_90d(region, draws_w, encode_maps or {}, "m2_match2")
        if df_w is None or df_w.empty:
            return history

        req_feats = list(dict.fromkeys(list(model_feature_names or []) + list(selected_features or [])))
        df_w, _ = apply_m2_legacy_time_compat_shim(df_w, req_feats, fill_pca=True)
        if encode_maps:
            for col, cmap in encode_maps.items():
                if col in df_w.columns and isinstance(cmap, dict) and (df_w[col].dtype == object or str(df_w[col].dtype) == "category"):
                    df_w[col] = df_w[col].astype(str).map(cmap).fillna(-1).astype(int)

        objective_mode = str(
            (pre_meta or {}).get("objective_mode")
            or (thr_meta or {}).get("objective_mode")
            or getattr(model, "objective_mode", "binary")
        ).strip().lower()

        def _score_day_fn(day_df: pd.DataFrame) -> np.ndarray:
            feats = model_feature_names or selected_features
            if feats:
                cols_use = [c for c in feats if not (is_ranking_mode and c in date_constant_cols)]
                X_in = pd.DataFrame(
                    {
                        c: (
                            pd.to_numeric(day_df[c], errors="coerce").fillna(0.0).astype("float32")
                            if c in day_df.columns
                            else np.zeros(len(day_df), dtype=np.float32)
                        )
                        for c in cols_use
                    },
                    index=day_df.index,
                )
            else:
                X_in = day_df.copy()
                _f64_cols = X_in.select_dtypes(include=["float64"]).columns
                if len(_f64_cols) > 0:
                    X_in[_f64_cols] = X_in[_f64_cols].astype("float32")
            if hasattr(model, "predict_raw") or hasattr(model, "predict_proba"):
                return get_rolling_gate_scores(model, X_in, objective_mode=objective_mode)
            dmat = adapt_dmatrix_for_model(X_in, model)
            p_arr = np.asarray(model.predict(dmat), dtype=np.float64)
            return p_arr[:, 1] if p_arr.ndim == 2 else p_arr

        gate.backfill_history_same_model(
            champion_id=champion_id,
            df_history=df_w,
            score_fn=_score_day_fn,
            target_date=infer_date_str,
            window_days=win_days,
            persist=True,
        )
        return gate.load_history(champion_id)
    except Exception as _bf_err:
        logger.warning(f"[ROLLING-GATE] Cold-start backfill lỗi cho {champion_id}: {_bf_err}")
        return history



def _is_combo_meta_model(champ_path: Optional[str]) -> bool:
    """Check if a champion artifact is a Layer-2 ComboMeta model (Kiểm tra artifact có phải ComboMeta tầng 2 không)."""
    if not champ_path:
        return False
    p = Path(champ_path)
    th_path = p.with_name(f"{p.stem}_threshold.json")
    if not th_path.exists():
        return False
    try:
        with open(th_path, "r", encoding="utf-8") as f:
            th_data = json.load(f)
        return (
            str(th_data.get("architecture", "")).strip() == "ComboMeta"
            or bool(th_data.get("is_pair_bet_mode", False))
        )
    except Exception:
        return False


def _load_trade_champions_governance(config_path: str = "config/trade_champions.json") -> Tuple[set, set, set]:
    """Load disabled, quarantined, and shadow model sets from config/trade_champions.json (Nạp danh sách khóa/cách ly/shadow)."""
    disabled_set, quarantined_set, shadow_set = set(), set(), set()
    if not os.path.exists(config_path):
        return disabled_set, quarantined_set, shadow_set
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        raw_disabled = cfg.get("_disabled_models", {})
        if isinstance(raw_disabled, dict):
            disabled_set = {str(k).strip().lower() for k in raw_disabled.keys() if k}
        elif isinstance(raw_disabled, list):
            disabled_set = {str(k).strip().lower() for k in raw_disabled if k}
        for q in cfg.get("quarantined", []):
            qname = q.get("model", "") if isinstance(q, dict) else str(q)
            if qname:
                quarantined_set.add(qname.strip())
        raw_shadow = cfg.get("shadow_models", [])
        if isinstance(raw_shadow, dict):
            for k, v in raw_shadow.items():
                if k:
                    shadow_set.add(str(k).strip())
                if isinstance(v, str) and v:
                    shadow_set.add(v.strip())
        elif isinstance(raw_shadow, list):
            for s in raw_shadow:
                if isinstance(s, dict):
                    if s.get("model"):
                        shadow_set.add(str(s["model"]).strip())
                    if s.get("stream"):
                        shadow_set.add(str(s["stream"]).strip().lower())
                elif isinstance(s, str) and s:
                    shadow_set.add(s.strip())
    except Exception as e:
        logger.warning(f"[GOVERNANCE] Không đọc được {config_path}: {e}")
    return disabled_set, quarantined_set, shadow_set


def load_m1_m2_models():

    """Load các mô hình M1, M2 theo danh sách tick chọn trong cấu hình (Mặc định bỏ tick các model lỗ)"""

    registry = ModelRegistry()

    STREAMS = ["match2", "top2", "top3", "match3", "combo2", "combo3"]

    MODULES = ["m1", "m2", "m3", "m4"]

    active_selected = get_active_trade_models()
    disabled_models, quarantined_models, shadow_models = _load_trade_champions_governance()

    loaded_models = {}

    print(f"📥 Nạp các model từ ModelRegistry (Active Selection: {len(active_selected)} models)...")

    for module in MODULES:

        for stream in STREAMS:

            model_key = f"{module}_{stream}"

            # F0-08: Skip disabled models unless explicitly enabled in shadow_models (Chặn model đã disable trừ shadow)
            if model_key in disabled_models and model_key not in shadow_models:
                logger.info(f"[LOAD-SKIP] Model {model_key} nằm trong _disabled_models -> Bỏ qua.")
                continue

            is_shadow_stream = model_key in shadow_models
            if active_selected and model_key not in active_selected and not is_shadow_stream:

                logger.info(f"[SELECTION-FILTER] Model {model_key} đang ở trạng thái BỎ TICK (Unticked) -> Bỏ qua.")

                continue

            model = registry.load_latest_model(module, stream, allow_shadow=is_shadow_stream)

            if model:
                champ_path = getattr(model, "champion_path", None)
                # F0-03: Exclude Layer-2 ComboMeta 8-feature models from L1 100-number inference (Không nạp ComboMeta vào L1)
                if _is_combo_meta_model(champ_path):
                    logger.info(f"[LOAD-SKIP] Bỏ qua ComboMeta {champ_path} khỏi L1 inference (xử lý riêng ở Phase 4.6).")
                    continue

                # F0-08: Exclude explicitly quarantined champions unless in shadow_models (Chặn model bị cách ly)
                if champ_path and not is_shadow_stream:
                    c_stem = Path(champ_path).stem
                    if any(q and (c_stem.startswith(q) or q.startswith(c_stem)) for q in quarantined_models):
                        logger.info(f"[LOAD-SKIP] Bỏ qua model quarantined {c_stem} khỏi L1 inference.")
                        continue

                if isinstance(champ_path, (str, os.PathLike)) and os.path.exists(str(champ_path)):
                    _pre_meta, _thr_meta = _load_champion_schema_and_threshold(str(champ_path))
                    _schema_cfg = _extract_champion_schema_config(_pre_meta, _thr_meta)
                    _pre_file = os.path.splitext(str(champ_path))[0] + "_preprocessing.json"
                    from src.data.feature_cache import VALID_SCHEMAS
                    if _schema_cfg["feature_schema_version"] in VALID_SCHEMAS or os.path.exists(_pre_file):
                        _ev_ok, _ev_reason = _validate_champion_promotion_evidence(str(champ_path), _thr_meta, _pre_meta)
                        if not _ev_ok:
                            logger.warning(f"[LOAD-SKIP] Champion {champ_path} bị chặn bởi promotion_evidence gate: {_ev_reason}")
                            continue

                if is_shadow_stream:
                    setattr(model, "_is_shadow", True)

                loaded_models[model_key] = model

                print(f"✅ Đã nạp: {model_key}")

                

    if ("m1_match2" in active_selected or not active_selected) and "m1_match2" not in loaded_models and "m1_match2" not in disabled_models: 

        model_vip = load_best_model("xgb_vip_ensemble")

        if model_vip:

            loaded_models["m1_match2"] = model_vip

            print("✅ Đã nạp Champion VIP Ensemble làm fallback cho m1_match2")

        

    return loaded_models



def run_m3_on_the_fly():

    """Chạy M3 On-The-Fly Inference (DEPRECATED - M3 is natively loaded via load_m1_m2_models)"""

    logger.info("ℹ️ [M3 DEPRECATION] run_m3_on_the_fly is deprecated. M3 models are loaded and inferred via ModelRegistry.")

    return []



def run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d=None, day_data_numbers_3d=None, infer_date=None):

    """Suy luận M1, M2 kết hợp Confidence Gate (P_abs) — Tối ưu RAM float32, copy-on-demand & chu kỳ GC (Sprint 56 Phase 1)"""

    import gc

    proba_dict = {}

    raw_proba_dict = {}

    print("\n⚡ Đang chạy Suy luận M1+M2...")



    # Pre-cast các cột số sang float32 MỘT LẦN (giảm 50% RAM so với float64, bảo toàn cột string cho encoding)

    def _downcast_numeric_to_float32(df):

        if df is None:

            return None

        float_cols = df.select_dtypes(include=['float64']).columns

        if len(float_cols) > 0:

            df = df.copy()

            df[float_cols] = df[float_cols].astype('float32')

        return df



    _X_2d_f32 = _downcast_numeric_to_float32(day_data_X)

    _X_3d_f32 = _downcast_numeric_to_float32(day_data_X_3d)



    _model_count = 0

    for model_key, model in list(loaded_models.items()):

        try:

            is_3d_stream = ("top3" in model_key or "match3" in model_key or "m4_top2" in model_key)

            if is_3d_stream and (_X_3d_f32 is None or day_data_numbers_3d is None):

                logger.warning(f"⚠️ [3D FALLBACK] Thiếu ma trận 3D cho model {model_key}. Bỏ qua an toàn thay vì fallback 2D.")

                continue

            is_3d = is_3d_stream and _X_3d_f32 is not None and day_data_numbers_3d is not None

            current_X = _X_3d_f32 if is_3d else _X_2d_f32

            current_numbers = day_data_numbers_3d if is_3d else day_data_numbers

            _is_copied = False

            

            # --- Áp dụng Label Encoding cho model mới ---

            import glob, json

            encode_maps = None

            module_name = "m4" if "m4_" in model_key else ("m3" if "m3_" in model_key else ("m2" if "m2_" in model_key else "m1"))

            stream_name = model_key.replace(f"{module_name}_", "")

            

            # Ưu tiên 1: Exact match từ model.encode_maps_path hoặc model.champion_path

            best_map_file = None
            _raw_champion_path = getattr(model, 'champion_path', None)
            _champion_path = os.fspath(_raw_champion_path) if isinstance(_raw_champion_path, (str, os.PathLike)) else None
            _pre_meta, _thr_meta = _load_champion_schema_and_threshold(_champion_path)
            _schema_cfg = _extract_champion_schema_config(_pre_meta, _thr_meta)
            _feature_schema_version = _schema_cfg["feature_schema_version"]
            _selected_features = _schema_cfg["selected_features"]
            _date_constant_cols = set(_schema_cfg["date_constant_cols"])
            _objective_mode = _schema_cfg["objective_mode"]
            _min_daily_z_margin = _schema_cfg["min_daily_z_margin"]
            _is_ranking_mode = (
                _objective_mode in ("rank_ndcg", "rank_pairwise")
                or (type(model).__name__ == "DailyRankerClassifierAdapter")
            )

            if _champion_path and os.path.exists(_champion_path) and not getattr(model, "is_verification_model", False):
                _ev_ok, _ev_reason = _validate_champion_promotion_evidence(_champion_path, _thr_meta, _pre_meta)
                if not _ev_ok:
                    logger.warning(f"[PROMOTION-GATE] {model_key} ({os.path.basename(_champion_path)}): {_ev_reason} -> Fail-closed NO_TRADE.")
                    _save_today_gate_status(
                        model_key,
                        {
                            "model_key": model_key,
                            "p_max": 0.0,
                            "p_abs": 0.0,
                            "source": "promotion_evidence_gate",
                            "status": "NO_TRADE",
                            "reason": _ev_reason,
                            "feature_schema_version": _feature_schema_version,
                            "num_qualified": 0,
                            "updated_at": str(pd.Timestamp.now()),
                        },
                    )
                    proba_dict[model_key] = {}
                    continue

            _preprocessing_file = os.path.splitext(_champion_path)[0] + "_preprocessing.json" if _champion_path else None
            _is_manifest_bundle = bool(_preprocessing_file and os.path.exists(_preprocessing_file))
            _manifest_columns = None
            if _is_manifest_bundle:
                from src.mlops.preprocessing_bundle import validate_live_preprocessing
                _bundle_ok, _bundle_reason = validate_live_preprocessing(_champion_path)
                if not _bundle_ok:
                    raise RuntimeError(f"Invalid preprocessing bundle: {_bundle_reason}")
                if _pre_meta and isinstance(_pre_meta.get("feature_columns"), list):
                    _manifest_columns = [str(c) for c in _pre_meta["feature_columns"]]
                else:
                    with open(_preprocessing_file, "r", encoding="utf-8") as _manifest_file:
                        _manifest_columns = [str(c) for c in json.load(_manifest_file)["feature_columns"]]

            _model_feature_names = _extract_model_feature_names(model)
            _expected_cs_cols = list(dict.fromkeys(
                c for c in (
                    list(_manifest_columns or [])
                    + list(_selected_features or [])
                    + list(_model_feature_names or [])
                )
                if str(c).startswith("cs_z_")
            ))
            if _expected_cs_cols and current_X is not None:
                _df_cs_ctx = pd.DataFrame({"date": ["infer_day"] * len(current_X)}, index=current_X.index)
                current_X = _append_cross_sectional_day_features(_df_cs_ctx, current_X, expected_cs_cols=_expected_cs_cols)
                _is_copied = True

            _expected_rx_cols = list(dict.fromkeys(
                c for c in (
                    list(_manifest_columns or [])
                    + list(_selected_features or [])
                    + list(_model_feature_names or [])
                )
                if str(c).startswith("rx_")
            ))
            if _expected_rx_cols and current_X is not None and _bst_append_regime_cross_interactions is not None:
                try:
                    _df_rx_ctx = pd.DataFrame({"date": ["infer_day"] * len(current_X)}, index=current_X.index)
                    current_X = _bst_append_regime_cross_interactions(_df_rx_ctx, current_X, expected_rx_cols=_expected_rx_cols)
                    _is_copied = True
                except Exception as _rx_err:
                    logger.debug(f"[RX-PARITY] Bỏ qua tính rx_* trong Live Inference: {_rx_err}")

            _regime_gate_snapshot_df = current_X.iloc[:1].copy() if (current_X is not None and len(current_X) > 0) else None

            if _is_manifest_bundle and _manifest_columns is not None:
                _missing_columns = [c for c in _manifest_columns if c not in current_X.columns]
                if _missing_columns:
                    raise RuntimeError(f"Missing trained features: {_missing_columns}")
                current_X = current_X.loc[:, _manifest_columns].copy()
                _is_copied = True

            _effective_selected_features = None
            if _selected_features:
                _effective_selected_features = [
                    c for c in _selected_features
                    if not (_is_ranking_mode and c in _date_constant_cols)
                ]
            _requires_pca = _model_feature_names is not None and any(
                str(c).startswith("pca_dim_") for c in _model_feature_names
            )

            if not _is_manifest_bundle and hasattr(model, 'encode_maps_path') and model.encode_maps_path and os.path.exists(model.encode_maps_path):

                best_map_file = model.encode_maps_path

            elif _champion_path:

                direct_map = os.path.splitext(_champion_path)[0] + "_encode_maps.json"

                if os.path.exists(direct_map):

                    best_map_file = direct_map



            if not best_map_file and not _is_manifest_bundle and not getattr(model, "is_verification_model", False):

                patterns = [

                    f"models_champion/*_{module_name}_{stream_name}_win_*_encode_maps.json",

                    f"models_champion/*{module_name}*{stream_name}*win*_encode_maps.json",

                ]

                map_files = []

                for pattern in patterns:

                    map_files.extend(glob.glob(pattern))

                    

                if map_files:

                    def _pnl(f):

                        try: return int(f.split("_win_")[-1].split("_encode_maps")[0].split("_")[0])

                        except: return -999999

                    best_map_file = max(map_files, key=_pnl)



            if best_map_file:

                try:

                    with open(best_map_file, "r", encoding="utf-8") as f:

                        encode_maps = json.load(f)

                except Exception as e:

                    print(f"Lỗi đọc {best_map_file}: {e}")

                    

            if _is_manifest_bundle and not best_map_file:
                raise RuntimeError(f"Candidate mới thiếu encode_maps artifact: {_champion_path}")
            if encode_maps:

                if not _is_copied and current_X is not None:

                    current_X = current_X.copy()

                    _is_copied = True

                for col, mapping in encode_maps.items():

                    if current_X is not None and col in current_X.columns:

                        current_X[col] = current_X[col].astype(str).map(mapping).fillna(-1).astype(int)

            

            # Universal fallback: encode mọi cột object/string còn lại (bazi, qimen, v.v.)

            # bằng Label Encoding on-the-fly để XGBoost không nhận string, kèm Warning

            unmapped_cols = current_X.select_dtypes(include=['object', 'category', 'string']).columns.tolist() if current_X is not None else []

            if unmapped_cols:
                if _is_manifest_bundle:
                    raise RuntimeError(f"Candidate mới thiếu encode_maps cho feature: {unmapped_cols}")

                logger.warning(f"[ENCODE_MAPS WARNING] Model {model_key} thiếu encode_maps cho các cột: {unmapped_cols}. Đang dùng fallback encoding.")

                if not _is_copied and current_X is not None:

                    current_X = current_X.copy()

                    _is_copied = True

                for col in unmapped_cols:

                    unique_vals = sorted(current_X[col].astype(str).unique())

                    val_map = {v: i for i, v in enumerate(unique_vals)}

                    current_X[col] = current_X[col].astype(str).map(val_map).fillna(-1)

            

            if current_X is not None:

                try:

                    current_X = current_X.astype("float32")

                except Exception:

                    current_X = pd.get_dummies(current_X).astype("float32")



            # S53-5 + BUG-1 FIX: Strictly resolve THIS model's own PCA encoder via Path.stem (supports .joblib/.json/.ubj/.pkl)
            # NEVER glob across other champions in models_champion/ (Chặn tuyệt đối mượn PCA của model khác)
            best_pca_file = None
            if _champion_path:
                best_pca_file = resolve_model_pca_encoder(_champion_path)
                if not best_pca_file:
                    _req_feats = _model_feature_names or []
                    if any(str(f).startswith("pca_dim_") for f in _req_feats):
                        logger.warning(
                            f"[PCA-GUARD] Model '{Path(_champion_path).name}' requires pca_dim_* features but sibling "
                            f"PCA encoder is missing! Refusing cross-model PCA glob."
                        )



            _pca_applied = False
            if best_pca_file:

                try:

                    import joblib

                    pca_enc = joblib.load(best_pca_file)

                    if not _is_copied and current_X is not None:

                        current_X = current_X.copy()

                        _is_copied = True

                    features_base = [c for c in current_X.columns if not c.startswith("pca_dim_")]

                    # Căn chỉnh số chiều input cho PCA Encoder (tránh lệch số chiều khi current_X chứa 254 cột)
                    _pca_scaler = getattr(pca_enc, "scaler", None)
                    _pca_inner = getattr(pca_enc, "pca", None)
                    exp_n = None
                    for _dim_src in (pca_enc, _pca_scaler, _pca_inner):
                        if _dim_src is None:
                            continue
                        _cand_n = getattr(_dim_src, "n_features_in_", None)
                        if isinstance(_cand_n, (int, np.integer)) and not isinstance(_cand_n, bool):
                            exp_n = int(_cand_n)
                            break
                    model_fn = _model_feature_names

                    if _manifest_columns is not None:
                        target_cols = [c for c in _manifest_columns if not str(c).startswith("pca_dim_")]
                    elif model_fn is not None:
                        target_cols = [c for c in list(model_fn) if not c.startswith("pca_dim_") and c in current_X.columns]
                    else:
                        target_cols = features_base

                    if exp_n is not None and len(target_cols) != exp_n:
                        if len(features_base) == exp_n:
                            target_cols = features_base
                        elif len(target_cols) > exp_n:
                            target_cols = target_cols[:exp_n]

                    _pca_vals_in = current_X[target_cols].fillna(0.0).values
                    if hasattr(pca_enc, "transform"):
                        if not hasattr(pca_enc, "scaler") and _pca_inner is not None:
                            pca_transformed = _pca_inner.transform(_pca_vals_in)
                        else:
                            pca_transformed = pca_enc.transform(_pca_vals_in)
                    elif _pca_inner is not None:
                        pca_transformed = _pca_inner.transform(_pca_vals_in)
                    else:
                        pca_transformed = np.zeros((len(current_X), 5))

                    for i in range(min(5, pca_transformed.shape[1])):

                        current_X[f"pca_dim_{i}"] = pca_transformed[:, i]

                    _pca_applied = True

                except Exception as _pca_err:

                    logger.warning(f"[PCA LOAD] Không thể áp dụng PCA Encoder cho {model_key}: {_pca_err}")



            if _is_manifest_bundle and _requires_pca and not _pca_applied:
                raise RuntimeError(f"Candidate mới thiếu PCA artifact: {_champion_path}")
            # Sprint 63 US-631: Shared M2 legacy *-Time compat shim BEFORE [SCHEMA-GUARD] / feature alignment
            _shim_req_feats = list(dict.fromkeys(list(_model_feature_names or []) + list(_effective_selected_features or [])))
            if _shim_req_feats and current_X is not None:
                from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim, _LEGACY_M2_TIME_RE
                _has_legacy_time_req = any(_LEGACY_M2_TIME_RE.match(str(c)) for c in _shim_req_feats)
                current_X, _shimmed_cnt = apply_m2_legacy_time_compat_shim(
                    current_X,
                    _shim_req_feats,
                    fill_pca=not bool(_pca_applied),
                )
                if _shimmed_cnt > 0:
                    _is_copied = True
                if _has_legacy_time_req and _shim_req_feats:
                    _still_missing_cnt = sum(1 for c in _shim_req_feats if c not in current_X.columns)
                    _missing_ratio = _still_missing_cnt / float(max(len(_shim_req_feats), 1))
                    if _missing_ratio > 0.25:
                        logger.error(
                            f"[SCHEMA-GUARD] Aborting LIVE inference (SCHEMA_DRIFT_MISSING_{_missing_ratio:.0%}) for {model_key}"
                        )
                        proba_dict[model_key] = {}
                        continue
            if _effective_selected_features and current_X is not None and not _is_manifest_bundle:
                # Align column order to selected_features (excluding date_constant_cols on ranking) when model metadata omits feature names
                _aligned_cols = [c for c in _effective_selected_features if c in current_X.columns]
                if _aligned_cols and _model_feature_names is None:
                    current_X = current_X.loc[:, _aligned_cols].copy()

            preds = None
            raw_preds = None
            X_input_used = current_X

            if hasattr(model, 'predict_proba'):

                feats = _extract_model_feature_names(model)
                if feats is None and _effective_selected_features:
                    feats = _effective_selected_features

                if feats is not None:

                    missing = [f for f in feats if f not in current_X.columns]

                    if missing:

                        X_input = current_X.copy()

                        for m in missing:

                            X_input[m] = 0

                        X_input = X_input[list(feats)]

                    else:

                        X_input = current_X[list(feats)]

                else:

                    X_input = current_X
                    if _is_ranking_mode and _date_constant_cols and X_input is not None:
                        _drop_dc = [c for c in _date_constant_cols if c in X_input.columns]
                        if _drop_dc:
                            X_input = X_input.drop(columns=_drop_dc)

                

                # BUG GAP FIX: Inject context cho HierarchicalWrapper

                if hasattr(model, 'set_predict_context'):

                    model.set_predict_context(np.array(current_numbers, dtype=int))

                    

                X_input_used = X_input
                if hasattr(model, 'predict_raw'):
                    raw_preds = np.asarray(model.predict_raw(X_input), dtype=np.float64)
                preds = model.predict_proba(X_input)[:, 1]



            elif hasattr(model, 'predict') and not str(type(model)).find("Booster") != -1 and not hasattr(model, 'feature_names'):

                feats = _extract_model_feature_names(model)
                if feats is None and _effective_selected_features:
                    feats = _effective_selected_features

                if feats is not None:

                    missing = [f for f in feats if f not in current_X.columns]

                    if missing:

                        X_input = current_X.copy()

                        for m in missing:

                            X_input[m] = 0

                        X_input = X_input[list(feats)]

                    else:

                        X_input = current_X[list(feats)]

                else:

                    X_input = current_X
                    if _is_ranking_mode and _date_constant_cols and X_input is not None:
                        _drop_dc = [c for c in _date_constant_cols if c in X_input.columns]
                        if _drop_dc:
                            X_input = X_input.drop(columns=_drop_dc)

                preds = model.predict(X_input)
            else:
                _X_dmat_in = current_X
                if _is_ranking_mode and _date_constant_cols and _X_dmat_in is not None and _model_feature_names is None:
                    _drop_dc = [c for c in _date_constant_cols if c in _X_dmat_in.columns]
                    if _drop_dc:
                        _X_dmat_in = _X_dmat_in.drop(columns=_drop_dc)
                if _effective_selected_features and _model_feature_names is None and _X_dmat_in is not None:
                    _X_dmat_in = _X_dmat_in.reindex(columns=_effective_selected_features, fill_value=0.0)
                dmatrix = adapt_dmatrix_for_model(_X_dmat_in, model)

                if dmatrix:

                    preds = model.predict(dmatrix)



            if preds is not None:

                # --- [SPRINT 58] Áp dụng Top2 Marginalization cho m4_top2 (1000 số -> 100 số) ---

                if model_key == "m4_top2":

                    if len(preds) == 1000:

                        from src.strategy.top2_marginalizer import Top2Marginalizer

                        _marginalizer = Top2Marginalizer()

                        _temp_df = pd.DataFrame({

                            "last2": [f"{int(n)%100:02d}" for n in current_numbers],

                            "proba": preds

                        })

                        # TASK 65-A1: Thay Noisy-OR bang Bayesian Sum Normalized de triet tieu lam phat 99.95%

                        _preds_100 = _marginalizer.marginalize(_temp_df, proba_col="proba", last2_col="last2", method="sum_normalized")

                        current_numbers = [item[0] for item in _preds_100]

                        preds = np.array([item[1] for item in _preds_100])

                    else:

                        logger.error(

                            f"[M4 INFERENCE CRITICAL] Model {model_key} nhận {len(preds)} dự đoán thay vì 1000 số 3D! "

                            f"Kiểm tra lại _X_3d_f32 và day_data_numbers_3d."

                        )



                # --- [SPRINT 47 TASK 3] Áp dụng Confidence Gate (P_abs) & [SPRINT 59] Selective Abstention (min_daily_z_margin) ---

                p_abs, p_abs_source = resolve_p_abs(model_key, best_champion_file=_champion_path)

                if p_abs_source == "no_source_found":

                    logger.warning(

                        f"[CONFIDENCE-GATE] {model_key}: Không tìm thấy nguồn P_abs nào "

                        f"(env/CIO/threshold.json). Đang chạy KHÔNG LỌC."

                    )

                else:

                    logger.info(f"[CONFIDENCE-GATE] {model_key}: P_abs={p_abs:.4f} (nguồn: {p_abs_source})")



                preds_arr = np.asarray(preds, dtype=np.float64)
                raw_preds_arr = np.asarray(raw_preds, dtype=np.float64) if raw_preds is not None else preds_arr
                max_p = float(np.max(preds_arr)) if len(preds_arr) > 0 else 0.0
                daily_z = float((np.max(preds_arr) - np.median(preds_arr)) / (np.std(preds_arr) + 1e-9)) if len(preds_arr) > 0 else 0.0

                _best_g = _thr_meta.get("best_gene") if isinstance(_thr_meta, dict) and isinstance(_thr_meta.get("best_gene"), dict) else {}
                _gate_mode = str(
                    (_thr_meta.get("gate_mode") if isinstance(_thr_meta, dict) else None)
                    or _best_g.get("gate_mode")
                    or "daily_z"
                ).strip().lower()
                _model_family = str(
                    (_thr_meta.get("model_family") if isinstance(_thr_meta, dict) else None)
                    or (_pre_meta.get("model_family") if isinstance(_pre_meta, dict) else None)
                    or getattr(model, "model_family", "xgb_binary")
                )
                _element_router_obj = getattr(model, "_element_router", None)
                _element_router_mode = str(
                    getattr(_element_router_obj, "router_mode", None)
                    or ((_thr_meta.get("element_router") or {}).get("mode") if isinstance(_thr_meta, dict) and isinstance(_thr_meta.get("element_router"), dict) else None)
                    or "off"
                )

                from src.strategy.trainers.base_stream_trainer import (
                    compute_raw_gap12,
                    evaluate_l1_selective_regime_gate,
                )
                _raw_gap12 = compute_raw_gap12(raw_preds_arr)
                abstained_low_conviction = False
                num_above_pabs = sum(1 for p in preds_arr if float(p) >= p_abs)
                _rg_eval_res = None

                if _gate_mode in ("raw_gap12", "none", "rolling_2gate"):
                    _reg_gate_df = locals().get("_regime_gate_snapshot_df")
                    if _reg_gate_df is None or len(_reg_gate_df) == 0:
                        _reg_gate_df = current_X
                    _reg_d0 = float(pd.to_numeric(_reg_gate_df["regime_dim_0"], errors="coerce").iloc[0]) if (_reg_gate_df is not None and "regime_dim_0" in _reg_gate_df.columns) else None
                    _reg_d1 = float(pd.to_numeric(_reg_gate_df["regime_dim_1"], errors="coerce").iloc[0]) if (_reg_gate_df is not None and "regime_dim_1" in _reg_gate_df.columns) else None
                    _reg_d3 = float(pd.to_numeric(_reg_gate_df["regime_dim_3"], errors="coerce").iloc[0]) if (_reg_gate_df is not None and "regime_dim_3" in _reg_gate_df.columns) else None
                    _reg_d7 = float(pd.to_numeric(_reg_gate_df["regime_dim_7"], errors="coerce").iloc[0]) if (_reg_gate_df is not None and "regime_dim_7" in _reg_gate_df.columns) else None
                    _reg_d9 = float(pd.to_numeric(_reg_gate_df["regime_dim_9"], errors="coerce").iloc[0]) if (_reg_gate_df is not None and "regime_dim_9" in _reg_gate_df.columns) else None
                    _regime_codebook_obj = getattr(model, "_regime_codebook", None)
                    _cb_min_dist = None
                    if _regime_codebook_obj is not None and hasattr(_regime_codebook_obj, "transform_distance") and _reg_gate_df is not None and len(_reg_gate_df) > 0:
                        try:
                            _cb_dists = _regime_codebook_obj.transform_distance(_reg_gate_df.iloc[:1])
                            if len(_cb_dists) > 0 and np.isfinite(float(_cb_dists[0])):
                                _cb_min_dist = float(_cb_dists[0])
                        except Exception:
                            _cb_min_dist = None
                    _default_axis = "off" if _gate_mode == "rolling_2gate" else "legacy_d0_d1"
                    _regime_gate_axis = str(
                        (_thr_meta.get("regime_gate_axis") if isinstance(_thr_meta, dict) else None)
                        or _best_g.get("regime_gate_axis")
                        or _default_axis
                    ).strip().lower()
                    _elem_ctx_row = None
                    if _element_router_obj is not None and _element_router_mode != "off":
                        try:
                            from src.strategy.trainers.m2_element_router import (
                                extract_daily_element_context,
                                load_daily_astro_records,
                            )
                            _infer_reg_code = str(
                                (_thr_meta.get("region") if isinstance(_thr_meta, dict) else None)
                                or "MB"
                            )
                            _infer_d_str = str(infer_date)[:10] if infer_date else str(pd.Timestamp.now().date())
                            _astro_day = load_daily_astro_records([_infer_d_str], region=_infer_reg_code)
                            _reg_day_df = current_X.iloc[:1].assign(date=_infer_d_str) if current_X is not None and len(current_X) > 0 else None
                            _ctx_day = extract_daily_element_context(_astro_day, {}, regime_df=_reg_day_df)
                            if _ctx_day is not None and not _ctx_day.empty:
                                _elem_ctx_row = dict(_ctx_day.iloc[0])
                        except Exception:
                            _elem_ctx_row = None
                    _gate_cfg = {
                        "gate_mode": "none" if _gate_mode == "rolling_2gate" else _gate_mode,
                        "regime_gate_axis": _regime_gate_axis,
                        "gap_threshold": _thr_meta.get("gap_threshold", 0.0) if isinstance(_thr_meta, dict) else 0.0,
                        "regime_entropy_threshold": _thr_meta.get("regime_entropy_threshold") if isinstance(_thr_meta, dict) else None,
                        "regime_shift_threshold": _thr_meta.get("regime_shift_threshold") if isinstance(_thr_meta, dict) else None,
                        "regime_spectral_flatness_threshold": _thr_meta.get("regime_spectral_flatness_threshold") if isinstance(_thr_meta, dict) else None,
                        "regime_kurtosis_threshold": _thr_meta.get("regime_kurtosis_threshold") if isinstance(_thr_meta, dict) else None,
                        "codebook_ood_threshold": _thr_meta.get("codebook_ood_threshold") if isinstance(_thr_meta, dict) else None,
                    }
                    _l1_gate_res = evaluate_l1_selective_regime_gate(
                        raw_scores=raw_preds_arr,
                        gate_cfg=_gate_cfg,
                        regime_dim_0=_reg_d0,
                        regime_dim_1=_reg_d1,
                        regime_dim_3=_reg_d3,
                        regime_dim_7=_reg_d7,
                        regime_dim_9=_reg_d9,
                        cb_min_dist=_cb_min_dist,
                        element_router=_element_router_obj,
                        element_ctx_row=_elem_ctx_row,
                        numbers_arr=current_numbers,
                    )
                    if not _l1_gate_res.get("allowed", True):
                        _gate_status = "PASS"
                        _gate_reason = str(_l1_gate_res.get("reason", "LOW_GAP_CONVICTION"))
                        abstained_low_conviction = True
                    else:
                        if _element_router_obj is not None and _element_router_mode in ("soft_boost", "hard_filter"):
                            _adj = np.asarray(_l1_gate_res.get("scores", preds_arr), dtype=np.float64)
                            _mn, _mx = float(np.min(_adj)), float(np.max(_adj))
                            if _mx > _mn:
                                preds = np.clip((_adj - _mn) / (_mx - _mn), 1e-6, 1.0 - 1e-6)
                        if _gate_mode == "rolling_2gate":
                            from src.strategy.rolling_confidence_gate import (
                                CausalRollingConfidenceGate,
                                resolve_rolling_gate_config,
                            )
                            _infer_d_rg = str(infer_date)[:10] if infer_date else str(pd.Timestamp.now().date())
                            _champ_id_rg = Path(_champion_path).stem if _champion_path else model_key
                            _rg_cfg = resolve_rolling_gate_config(_thr_meta)
                            _rg_hist_dir = os.environ.get("ROLLING_GATE_HISTORY_DIR", "cache/rolling_gate_history")
                            _rg_gate = CausalRollingConfidenceGate(history_dir=_rg_hist_dir)
                            _rg_hist = _ensure_rolling_gate_history_if_needed(
                                gate=_rg_gate,
                                champion_id=_champ_id_rg,
                                model=model,
                                infer_date_str=_infer_d_rg,
                                rg_cfg=_rg_cfg,
                                thr_meta=_thr_meta,
                                pre_meta=_pre_meta,
                                encode_maps=encode_maps,
                                is_ranking_mode=_is_ranking_mode,
                                date_constant_cols=_date_constant_cols,
                                model_feature_names=_model_feature_names,
                                selected_features=_effective_selected_features,
                            )
                            # GAP-03: For Poisson/Ranking or ElementRouter-adjusted scores, use unscaled scores
                            if _element_router_obj is not None and _element_router_mode in ("soft_boost", "hard_filter"):
                                _rg_scores_arr = np.asarray(_l1_gate_res.get("scores", raw_preds_arr), dtype=np.float64)
                            else:
                                _rg_scores_arr = raw_preds_arr if raw_preds is not None else preds_arr
                            _rg_eval_res = _rg_gate.evaluate(
                                infer_date=_infer_d_rg,
                                preds_arr=_rg_scores_arr,
                                cfg=_rg_cfg,
                                history=_rg_hist,
                                champion_id=_champ_id_rg,
                                auto_upsert=True,
                            )
                            _gate_status = "ACTIVE" if _rg_eval_res["allowed"] else "PASS"
                            _gate_reason = str(_rg_eval_res["reason"])
                            abstained_low_conviction = not bool(_rg_eval_res["allowed"])
                        else:
                            _gate_status = "ACTIVE"
                            _gate_reason = "OK"
                else:
                    abstained_low_conviction = bool(_min_daily_z_margin > 0.0 and daily_z < _min_daily_z_margin)
                    if abstained_low_conviction:
                        _gate_status = "PASS"
                        _gate_reason = "LOW_CONVICTION"
                    elif p_abs > 0 and num_above_pabs == 0:
                        _gate_status = "PASS"
                        _gate_reason = "BELOW_P_ABS"
                    else:
                        _gate_status = "ACTIVE"
                        _gate_reason = "OK"

                # Ghi vết trạng thái gate hôm nay (Task S47-5 + R4-6)

                gate_status_record = {

                    "model_key": model_key,

                    "p_max": round(max_p, 4),

                    "p_abs": round(p_abs, 4),

                    "daily_z": round(daily_z, 4),

                    "min_daily_z_margin": round(_min_daily_z_margin, 4),

                    "raw_gap12": round(float(_raw_gap12), 6),

                    "gate_mode": _gate_mode,

                    "l1_gate_reason": _gate_reason,

                    "model_family": _model_family,

                    "schema_profile": _feature_schema_version,

                    "element_router_mode": _element_router_mode,

                    "feature_schema_version": _feature_schema_version,

                    "source": p_abs_source,

                    "status": _gate_status,

                    "reason": _gate_reason,

                    "num_qualified": num_above_pabs,

                    "updated_at": str(pd.Timestamp.now())

                }

                if _rg_eval_res is not None:
                    gate_status_record.update({
                        "tier": _rg_eval_res.get("tier", "T0"),
                        "stake_multiplier": _rg_eval_res.get("stake_multiplier", 0.0),
                        "r_p1": _rg_eval_res.get("r_p1", 0.0),
                        "r_raw_gap12": _rg_eval_res.get("r_raw_gap12", 0.0),
                        "rolling_submode": _rg_eval_res.get("submode", "sniper_2gate"),
                        "rolling_history_len": _rg_eval_res.get("history_len", 0),
                    })
                    proba_dict.setdefault("_gate_metadata", {})[model_key] = {
                        "gate_mode": "rolling_2gate",
                        "submode": _rg_eval_res.get("submode", "sniper_2gate"),
                        "tier": _rg_eval_res.get("tier", "T0"),
                        "stake_multiplier": _rg_eval_res.get("stake_multiplier", 0.0),
                        "r_p1": _rg_eval_res.get("r_p1", 0.0),
                        "r_raw_gap12": _rg_eval_res.get("r_raw_gap12", 0.0),
                    }
                elif _gate_mode == "rolling_2gate":
                    proba_dict.setdefault("_gate_metadata", {})[model_key] = {
                        "gate_mode": "rolling_2gate",
                        "submode": "sniper_2gate",
                        "tier": "T0",
                        "stake_multiplier": 0.0,
                        "r_p1": 0.0,
                        "r_raw_gap12": 0.0,
                    }

                _save_today_gate_status(model_key, gate_status_record)



                is_combo_stream = "combo" in model_key.lower() or "cb" in model_key.lower()

                # BUG-FIX 63-A1: Triệt tiêu Double-Filtering.

                # model_inference.py LUÔN trả về phân phối đầy đủ (100 số đối với 2D hoặc 1000 số đối với 3D),

                # để A_Allocator (Swarm Consensus) và db_persistence (Adaptive Percentile) có đủ toàn vẹn dữ liệu.

                # Không lọc sơ bộ bằng float(p) >= p_abs ở đây nữa.

                if abstained_low_conviction or _gate_status == "PASS":
                    logger.warning(
                        f"[L1-GATE] {model_key}: status=PASS reason={_gate_reason} "
                        f"gate_mode={_gate_mode} raw_gap12={_raw_gap12:.4f} daily_z={daily_z:.4f}."
                    )
                    proba_dict[model_key] = {}

                else:

                    # Giữ ĐẦY ĐỦ 100 số để db_persistence tự tính phân vị chính xác trên 100 số

                    proba_dict[model_key] = {

                        num: float(p) for num, p in zip(current_numbers, preds)

                    }



                # TASK 65-B1: Luôn lưu 100 số đầy đủ vào raw_proba_dict cho Swarm Consensus Matrix

                raw_proba_dict[model_key] = {

                    num: float(p) for num, p in zip(current_numbers, preds)

                }

        except Exception as e:

            print(f"⚠️ Lỗi suy luận {model_key}: {e}")

        finally:

            # Giải phóng model và GC chu kỳ để giữ RAM an toàn

            if model_key in loaded_models:

                del loaded_models[model_key]

            _model_count += 1

            if _model_count % 4 == 0:

                gc.collect()



    gc.collect()

    # TASK 65-B1: Đính kèm raw_proba_dict 100 số để A_Allocator không bao giờ nhận zero tensor

    proba_dict["_raw_probas"] = raw_proba_dict

    try:
        if day_data_X is not None and len(day_data_X) > 0:
            _r_cols = [c for c in ("regime_dim_0", "regime_dim_1", "regime_dim_2", "regime_dim_3", "regime_dim_4", "regime_dim_5") if c in day_data_X.columns]
            if _r_cols:
                proba_dict["_causal_regime_context"] = {
                    "infer_date": str(infer_date)[:10] if infer_date else None,
                    "regime_vector": [float(pd.to_numeric(day_data_X[c], errors="coerce").iloc[0]) for c in _r_cols],
                }
    except Exception:
        pass

    return proba_dict



def _write_no_trade_allocator_cache(infer_date: str, region: str, reason: str) -> None:
    """Persist fail-closed NO_TRADE payload to A_ALLOCATOR_CACHE_FILE for the active infer_date.
    (Ghi đè cache A_Allocator về trạng thái NO_TRADE cho đúng infer_date để tránh lộ lệnh cũ.)
    """
    cache_path = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")
    try:
        cache_dir = os.path.dirname(cache_path) or "cache"
        os.makedirs(cache_dir, exist_ok=True)
        payload = {
            "success": False,
            "date": infer_date,
            "region": region,
            "total_portfolio_cost": 0.0,
            "budget_ceiling_vnd": 0.0,
            "total_expected_pnl": 0.0,
            "portfolio_roi": 0.0,
            "stance": {
                "mode": "NO_TRADE",
                "leverage_multiplier": 0.0,
                "effective_exposure_fraction": 0.0,
                "risk_gate_passed": False,
                "reason": reason,
            },
            "targets": {},
        }
        with open(cache_path, "w", encoding="utf-8") as cf:
            json.dump(payload, cf, indent=2, ensure_ascii=False)
    except Exception as _cache_err:
        logger.warning(f"[A_ALLOCATOR] Không thể cập nhật fail-closed NO_TRADE cache ({cache_path}): {_cache_err}")


def run_allocator(region_or_proba_dict, proba_dict=None, infer_date=None):
    """Chạy suy luận A_Allocator 2.0 (Autonomous Swarm Commander - Sprint 51 & 52)"""
    if isinstance(region_or_proba_dict, str):
        region = region_or_proba_dict
    else:
        region = "MB"
        # Preserve keyword infer_date; only use positional 2nd arg if string date passed (Giữ nguyên keyword infer_date)
        if infer_date is None and isinstance(proba_dict, str):
            infer_date = proba_dict
        proba_dict = region_or_proba_dict

    print(f"\n🔮 Đang chạy A_Allocator 2.0 Facade Inference cho vùng {region}...")
    a_proba = None
    is_no_trade = False

    # Fail-closed guard: Bắt buộc phải có _calibrated_probas từ B2 Calibrator (REC-27 / BUG-9)
    if not isinstance(proba_dict, dict) or "_calibrated_probas" not in proba_dict:
        logger.warning("🛑 [A_ALLOCATOR] Thiếu _calibrated_probas -> Fail-closed NO_TRADE (giữ nguyên signals M1/M2).")
        reason = "CALIBRATED_PROBAS_MISSING: raw probas must be calibrated through B2 before allocation"
        _write_no_trade_allocator_cache(infer_date, region, reason)
        out = dict(proba_dict) if isinstance(proba_dict, dict) else {}
        out["a_allocator"] = {}
        out["is_no_trade"] = True
        out["reason"] = reason
        out["orders"] = []
        out["targets"] = {}
        out["stance"] = {"mode": "NO_TRADE", "reason": "CALIBRATED_PROBAS_MISSING"}
        return out

    try:
        from src.strategy.a_allocator import A_Allocator
        import numpy as np
        allocator = A_Allocator(region=region, bankroll_vnd=10_000_000.0)
        
        # TASK 65-B1 / REC-27: Lấy _calibrated_probas (100 số đã hiệu chuẩn)
        source_probas = proba_dict.get("_calibrated_probas", {})
        model_preds = {}

        for m_name, p_map in source_probas.items():
            if m_name in META_MODELS or m_name.startswith("_"):
                continue
            if isinstance(p_map, dict) and p_map:
                arr = np.zeros(100, dtype=float)
                for k, v in p_map.items():
                    try:
                        idx = int(k)
                        if 0 <= idx < 100:
                            arr[idx] = float(v)
                    except Exception:
                        pass
                if float(np.sum(arr)) > 0:
                    model_preds[m_name] = arr
            elif isinstance(p_map, (np.ndarray, list, tuple)) and len(p_map) > 0:
                arr = np.asarray(p_map, dtype=float)
                if len(arr) != 100:
                    arr = np.resize(arr, 100)
                if float(np.sum(arr)) > 0:
                    model_preds[m_name] = arr

                

        # S53 H6 FIX: Nạp bankroll động từ cấu hình ví/hệ thống thực tế

        effective_bankroll = 10_000_000.0

        try:

            for b_path in ["config/bankroll.json", "cache/current_bankroll.json"]:

                if os.path.exists(b_path):

                    with open(b_path, "r", encoding="utf-8") as bf:

                        b_cfg = json.load(bf)

                        val = b_cfg.get("current_bankroll_vnd", b_cfg.get("bankroll_vnd", b_cfg.get("bankroll")))

                        if val and float(val) > 0:

                            effective_bankroll = float(val)

                            break

        except Exception:

            pass



        _reg_ctx = proba_dict.get("_causal_regime_context") if isinstance(proba_dict, dict) else None
        _regime_vec = _reg_ctx.get("regime_vector") if isinstance(_reg_ctx, dict) else None
        _regime_train_dist = _reg_ctx.get("regime_train_dist") if isinstance(_reg_ctx, dict) else None
        if _regime_vec is None and os.path.exists("cache/regime_state_latest.json"):
            try:
                with open("cache/regime_state_latest.json", "r", encoding="utf-8") as _rf:
                    _r_latest = json.load(_rf) or {}
                if _r_latest.get("entropy_score") is not None:
                    _regime_vec = [float(_r_latest["entropy_score"]), float(_r_latest.get("regime_shift", 0.0) or 0.0)]
            except Exception:
                _regime_vec = None

        alloc_res = allocator.allocate(

            model_predictions=model_preds,

            date=infer_date,

            bankroll_vnd=effective_bankroll,

            regime_vector=np.asarray(_regime_vec, dtype=float) if _regime_vec is not None else None,

            regime_train_dist=np.asarray(_regime_train_dist, dtype=float) if _regime_train_dist is not None else None,

        )

        

        stance = alloc_res.get("stance", {})

        stance_mode = str(stance.get("mode", "")).upper()

        leverage_multiplier = float(stance.get("leverage_multiplier", 1.0))

        budget_ceiling = float(alloc_res.get("budget_ceiling_vnd", 1.0))



        # B2 FIX: Nếu phán quyết là NO_TRADE -> Triệt tiêu 100% tín hiệu, không fallback mua số

        if stance_mode == "NO_TRADE" or leverage_multiplier == 0.0 or budget_ceiling == 0.0:

            is_no_trade = True

            a_proba = {}

            print(f"🛑 A_Allocator 2.0 Stance: NO_TRADE ({stance.get('reason', 'Đứng ngoài bảo toàn vốn')}) — Triệt tiêu 100% tín hiệu mua.")

        else:

            # Gom các số Top picks từ danh mục tối ưu 6 targets

            top_picks = {}

            targets = alloc_res.get("targets", {})

            for t_key in ["top2", "match2", "cb2", "top3"]:

                if t_key in targets:

                    t_alloc = targets[t_key]

                    orders = getattr(t_alloc, "orders", t_alloc.get("orders", []) if isinstance(t_alloc, dict) else [])

                    for o in orders:

                        sel = o.get("selection", "")

                        if isinstance(sel, list):

                            sel = "-".join(sel)

                        elif not sel:

                            sel = str(o.get("number", ""))

                        if sel:

                            top_picks[str(sel)] = float(o.get("proba", 0.80))

                            

            if top_picks:
                a_proba = top_picks
                print(f"✅ A_Allocator 2.0 Facade hoàn tất ({len(top_picks)} mục tiêu): Top picks = {list(a_proba.keys())[:5]}")
            else:
                # Không có lệnh EV dương hoặc bị Missing-Policy Guard chặn -> giữ NO_TRADE, cấm fallback m1_match2
                is_no_trade = True
                a_proba = {}
                print("🛑 A_Allocator 2.0: 0 lệnh đạt EV > 0 -> Fail-closed NO_TRADE (chặn fallback legacy).")

    except Exception as e:

        print(f"⚠️ A_Allocator 2.0 Facade lỗi ({e}), fallback sang Legacy...")



    # B12 FIX: Kiểm tra cache snapshot xem allocator trước đó đã quyết định NO_TRADE chưa

    if not a_proba and not is_no_trade:

        latest_cache = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")

        if os.path.exists(latest_cache):

            try:

                with open(latest_cache, "r", encoding="utf-8") as f:

                    cache_data = json.load(f)

                    cache_date = cache_data.get("date")
                    same_date = (not cache_date) or (not infer_date) or (str(cache_date) == str(infer_date))
                    c_stance = cache_data.get("stance", {})

                    if same_date and (
                        str(c_stance.get("mode", "")).upper() == "NO_TRADE"
                        or float(c_stance.get("leverage_multiplier", 1.0)) == 0.0
                    ):

                        is_no_trade = True

                        print("🛑 Phát hiện trạng thái NO_TRADE từ cache snapshot — chặn fallback Legacy.")

            except Exception:

                pass



    # 2. Fallback sang WFO Champion MultiOutputRegressor / Legacy nếu cần (CHỈ chạy khi KHÔNG phải NO_TRADE)

    if not a_proba and not is_no_trade:

        wfo_joblib = "cache/models/a_allocator_wfo.joblib"

        champ_joblib = "models_champion/MB_allocator_match2_champion.joblib"

        active_joblib = wfo_joblib if os.path.exists(wfo_joblib) else (champ_joblib if os.path.exists(champ_joblib) else None)

        if active_joblib:

            try:

                import joblib, numpy as np, pandas as pd

                allocator_model = joblib.load(active_joblib)

                p_m1 = proba_dict.get("m1_match2", {})

                p_m2 = proba_dict.get("m2_match2", {})

                p_m3 = proba_dict.get("m3_match2", {})

                p_t1 = proba_dict.get("m1_top2", {})

                p_t2 = proba_dict.get("m2_top2", {})

                p_t3 = proba_dict.get("m3_top2", {})

                all_numbers = sorted(
                    list(
                        set(p_m1.keys()) | set(p_m2.keys()) | set(p_m3.keys())
                        | set(p_t1.keys()) | set(p_t2.keys()) | set(p_t3.keys())
                    )
                )

                n_active_match2_streams = max(1, sum(1 for d in (p_m1, p_m2, p_m3) if d))

                n_active_top2_streams = max(1, sum(1 for d in (p_t1, p_t2, p_t3) if d))

                if all_numbers:

                    rows = []

                    for num in all_numbers:

                        m1_m = p_m1.get(num, 0.0); m2_m = p_m2.get(num, 0.0); m3_m = p_m3.get(num, 0.0)

                        m1_t = p_t1.get(num, 0.0); m2_t = p_t2.get(num, 0.0); m3_t = p_t3.get(num, 0.0)

                        cons_m = (m1_m + m2_m + m3_m) / float(n_active_match2_streams)

                        cons_t = (m1_t + m2_t + m3_t) / float(n_active_top2_streams)

                        agree = int(m1_m > 0.5) + int(m2_m > 0.5) + int(m3_m > 0.5) + int(m1_t > 0.5) + int(m2_t > 0.5) + int(m3_t > 0.5)

                        max_p = max(m1_m, m2_m, m3_m, m1_t, m2_t, m3_t)

                        ev_m = (cons_m * 80 - (1 - cons_m) * 23) / 100.0

                        ev_t = (cons_t * 700 - (1 - cons_t) * 10) / 700.0

                        rows.append({

                            "m1_match2_proba": m1_m, "m2_match2_proba": m2_m, "m3_match2_proba": m3_m,

                            "m1_top2_proba": m1_t, "m2_top2_proba": m2_t, "m3_top2_proba": m3_t,

                            "consensus_match2": cons_m, "consensus_top2": cons_t, "agreement_score": agree,

                            "max_proba": max_p, "ev_match2": ev_m, "ev_top2": ev_t, "day_of_week": 0

                        })

                    preds = allocator_model.predict(pd.DataFrame(rows))

                    scores = {num: float(np.sum(np.maximum(0, preds[idx]))) for idx, num in enumerate(all_numbers)}

                    a_proba = dict(sorted(scores.items(), key=lambda x: x[1], reverse=True))

            except Exception as e:

                print(f"⚠️ WFO Champion Allocator fallback lỗi: {e}")



    if not a_proba and not is_no_trade:

        print("⚠️ Allocator chưa được train hoặc không có score — fallback m1_match2")

        a_proba = proba_dict.get("m1_match2", {})



    if is_no_trade:

        _write_no_trade_allocator_cache(infer_date, region, "A_Allocator NO_TRADE / zero positive-EV orders")

        proba_dict["a_allocator"] = {}

        proba_dict["is_no_trade"] = True

    elif a_proba:

        proba_dict["a_allocator"] = a_proba

    return proba_dict



def run_m8_phase(df_infer, day_data_numbers, infer_date):

    """Chạy suy luận M8 Top-K Consensus"""

    print("\n🔮 Đang chạy M8 Top-K Consensus Inference...")

    m8_results = []

    if os.path.exists(M8_MODEL_PATH):

        try:

            m8_payload = joblib.load(M8_MODEL_PATH)

            m8_model = m8_payload["model"] if isinstance(m8_payload, dict) else m8_payload

            

            champ_m2 = get_champions(K=M8_TOP_K_M2, stream_type="m2")

            champ_t2 = get_champions(K=M8_TOP_K_T2, stream_type="t2")

            

            def _m8_load_model(name):

                # name = tên file đầy đủ từ get_champions(), ví dụ: 'MB_m2_match2_win_362050.json'

                # Hoặc .pkl nếu là HierarchicalWrapper

                booster = load_champion_by_filename(name)

                if booster is None:

                    return None

                    

                # NẾU đã là HierarchicalWrapper (có predict_proba) -> trả về thẳng, không bọc!

                if hasattr(booster, 'predict_proba'):

                    return booster

                    

                class BoosterWrapper:

                    def __init__(self, b):

                        self._b = b

                    def predict_proba(self, X):

                        import xgboost as xgb, numpy as np

                        p = self._b.predict(xgb.DMatrix(X))

                        return np.column_stack([1 - p, p])

                return BoosterWrapper(booster)

                

            _m8_res = build_consensus_matrix(

                df_infer,

                champion_ids_m2=champ_m2,

                champion_ids_t2=champ_t2,

                model_loader_fn=_m8_load_model,

                is_inference=True

            )

            if _m8_res is None:

                logger.warning("⚠️ [M8] build_consensus_matrix trả về None — bỏ qua pha M8 inference.")

                return []

            X_m8, _ = _m8_res

            

            mask = df_infer['date'] == infer_date

            day_data_X_m8 = X_m8[mask]

            day_data_numbers_aligned = df_infer[mask]['number'].values

            

            if not day_data_X_m8.empty:

                all_probas = m8_model.predict_proba(day_data_X_m8)

                match2_probas = all_probas[0][:, 1]

                top2_probas   = all_probas[1][:, 1]

                avg_probas    = (match2_probas + top2_probas) / 2

                

                number_probas = {int(num): float(prob) for num, prob in zip(day_data_numbers_aligned, avg_probas)}

                

                combos = generate_dynamic_combos(number_probas)

                

                if combos:

                    db_m8 = SessionLocal()

                    try:

                        # Xóa kết quả cũ trong ngày để tránh trùng lặp

                        db_m8.query(ModelSignal).filter_by(

                            date=infer_date, region="MB", model_name="m8_consensus"

                        ).delete()

                        

                        for combo in combos:

                            str_nums = [f"{n:02d}" for n in combo["numbers"]]

                            signal = ModelSignal(

                                date=infer_date,

                                region="MB",

                                model_name="m8_consensus",

                                predicted_numbers=json.dumps([{"stream": combo["combo_type"], "numbers": str_nums}]),

                                confidence_score=combo["joint_proba"],

                                status="PENDING",

                                tag="[M8 - TOP-K CONSENSUS]"

                            )

                            db_m8.add(signal)

                        db_m8.commit()

                        m8_results = combos

                        print(f"✅ [M8] Đã tạo và lưu {len(combos)} combos vào DB.")

                    except Exception as e:

                        db_m8.rollback()

                        print(f"❌ [M8] Lỗi lưu DB: {e}")

                    finally:

                        db_m8.close()

                else:

                    print("⚠️ [M8] Không có combo nào đủ điều kiện.")

        except Exception as e:

            import traceback

            traceback.print_exc()

            print(f"❌ [M8] Inference lỗi: {e}")

    else:

        print(f"⚠️ [M8] Model chưa được train ({M8_MODEL_PATH} không tồn tại).")

        

    return m8_results




class ComboInferenceResult(dict):
    """Dict kết quả theo stream, tương thích ngược lặp phẳng records (REC-29)."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._flat_records = []

    def add_stream_results(self, stream_name, records):
        self[stream_name] = records
        self._flat_records.extend(records)

    def get_flat_records(self):
        return self._flat_records


def _predict_combo_meta_pairs(meta_model, X_input, p_abs, top_k):
    """Dự đoán các cặp số combo meta vượt ngưỡng p_abs và sắp xếp chọn lọc top_k (REC-29)."""
    if X_input is None or (hasattr(X_input, "empty") and X_input.empty) or meta_model is None:
        return []
    try:
        import xgboost as xgb
        scores = meta_model.predict(xgb.DMatrix(X_input))
        pairs = []
        for i, s in enumerate(scores):
            if float(s) >= p_abs:
                pairs.append({"pair": (i, i + 1), "proba": float(s)})
        pairs.sort(key=lambda x: x["proba"], reverse=True)
        return pairs[:top_k]
    except Exception as e:
        logger.debug(f"[COMBO-PREDICT-PAIRS] Error: {e}")
        return []


def run_combo_meta_inference(infer_date: str) -> dict:

    """Chạy suy luận cho Combo Meta-Learner (CB2, CB3)."""

    print(f"\n[COMBO] Running Combo Meta-Learner Inference for date {infer_date}...")

    import glob, json, xgboost as xgb

    # Resolve governance & candidate combo champions BEFORE instantiating heavy ComboScoreExporter
    # (Kiểm tra xem có active combo champion an toàn nào trước khi chạy ComboScoreExporter)
    _disabled_models, _quarantined_models, _shadow_models = _load_trade_champions_governance()

    registry = ModelRegistry()

    combo_results = ComboInferenceResult()

    modules = ["m1", "m2", "m3"]

    combo_streams = ["combo2", "combo3"]

    candidate_paths = {}
    for module in modules:
        for stream in combo_streams:
            model_db_name = f"{module}_{stream}"
            if model_db_name in _disabled_models and model_db_name not in _shadow_models:
                logger.info(f"[COMBO-SKIP] Model {model_db_name} nằm trong _disabled_models -> Bỏ qua.")
                continue

            best_file = None
            if hasattr(registry, "get_best_model_path"):
                best_file = registry.get_best_model_path(f"MB_{module}_{stream}") or registry.get_best_model_path(f"{module}_{stream}")
            if not best_file and hasattr(registry, "select_champion_path"):
                best_file = registry.select_champion_path(
                    module=module,
                    stream=stream,
                    allow_shadow=False,
                    quarantined_models=_quarantined_models
                )
            if not best_file:
                logger.info(f"[COMBO-RESOLVER] Không có active champion model an toàn cho {model_db_name}")
                continue
            candidate_paths[(module, stream)] = best_file

    if not candidate_paths:
        logger.info("[COMBO-GATE] Không có active combo champion nào -> Bỏ qua ComboScoreExporter.")
        return combo_results

    from src.strategy.combo_score_exporter import ComboScoreExporter

    from src.strategy.combo_feature_engineer import ComboFeatureEngineer

    # 1. Update L1 Scores cho ngày hôm nay

    try:

        print("  - Running ComboScoreExporter for L1 Scores...")

        exporter = ComboScoreExporter()

        scores_df = exporter.export_historical_scores(infer_date=infer_date)

    except Exception as e:

        print(f"[ERROR] ComboScoreExporter error: {e}")

        return []

    for module in modules:
        active_streams_for_module = [s for s in combo_streams if (module, s) in candidate_paths]
        if not active_streams_for_module:
            continue

        # Pre-build CB2 dataset cho module

        cfe = ComboFeatureEngineer()

        cb2_df = pd.DataFrame()

        day_cb2 = pd.DataFrame()

        try:

            cb2_df = cfe.build_cb2_dataset(module_name=module)

            day_cb2 = cb2_df[cb2_df["date"] == infer_date].copy() if not cb2_df.empty else pd.DataFrame()

        except Exception as e:

            logger.warning(f"[COMBO] build_cb2_dataset cho {module}: {e}")

        for stream in active_streams_for_module:

            model_db_name = f"{module}_{stream}"
            best_file = candidate_paths[(module, stream)]



            if best_file.endswith(".joblib"):
                strategy_file = best_file[:-7] + "_threshold.json"
            elif best_file.endswith(".json"):
                strategy_file = best_file[:-5] + "_threshold.json"
            else:
                strategy_file = best_file + "_threshold.json"

            if not os.path.exists(strategy_file):

                logger.warning(f"[COMBO] Thiếu file strategy {strategy_file} cho {model_db_name}")

                continue



            try:
                with open(strategy_file, "r", encoding="utf-8") as f:
                    strategy = json.load(f)

                from src.pipeline.db_persistence import _extract_n_combos_target
                raw_target = _extract_n_combos_target(strategy, model_db_name) or strategy.get("n_combos_target", 1)
                n_combos_target = max(1, min(15, int(raw_target)))
                top_k = n_combos_target

                p_abs, p_abs_source = resolve_p_abs(model_db_name, best_champion_file=best_file)

                meta_model = None
                if os.path.exists(best_file):
                    try:
                        if best_file.endswith(".joblib"):
                            import joblib
                            meta_model = joblib.load(best_file)
                        else:
                            meta_model = xgb.Booster()
                            meta_model.load_model(best_file)
                        logger.info(f"[OK] {stream.upper()} Meta Champion loaded ({module}): {os.path.basename(best_file)}")
                    except Exception as load_err:
                        logger.warning(f"[COMBO] Load model {best_file} thất bại: {load_err}")

                # REC-29: Hỗ trợ gọi _predict_combo_meta_pairs (cho cả patch/mock và helper)
                predicted_pairs = _predict_combo_meta_pairs(meta_model, None, p_abs, top_k)
                if predicted_pairs:
                    combo_results.add_stream_results(model_db_name, predicted_pairs[:top_k])
                    continue

                if meta_model is None:
                    logger.warning(f"[COMBO] Không nạp được meta_model từ {best_file}. Bỏ qua.")
                    continue



                # Dynamic Sizing Controller

                try:

                    from src.strategy.dynamic_sizing_controller import DynamicSizingController

                    from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder



                    regime_vec = {}

                    if "scores_df" in locals() and scores_df is not None and not scores_df.empty:

                        regime_builder = MarketRegimeVectorBuilder()

                        regime_vec = regime_builder.compute_regime_features(scores_df, current_date=infer_date)



                    sizing_ctrl = DynamicSizingController()

                    sizing_decision = sizing_ctrl.calculate_sizing(

                        stream_name=model_db_name,

                        regime_vector=regime_vec,

                        confidence=float(strategy.get("confidence", 0.5)),

                        gene=strategy

                    )

                    if sizing_decision.get("action") != "PASS":

                        top_k = max(n_combos_target, sizing_decision.get("k_recommended", n_combos_target))

                except Exception as e:

                    logger.debug(f"Dynamic sizing controller fallback cho {model_db_name}: {e}")



                features = strategy.get("features") or []

                if not features:

                    features = getattr(meta_model, "feature_names", None) or []

                if not features:

                    logger.error(f"[COMBO] {model_db_name}: Không xác định được features. Bỏ qua.")

                    continue



                p_abs, p_abs_source = resolve_p_abs(model_db_name, best_champion_file=best_file)

                logger.info(f"[COMBO-CONFIDENCE-GATE] {model_db_name}: P_abs={p_abs:.4f} (nguồn: {p_abs_source})")



                is_legacy_l1 = any(f in features for f in ["head", "tail", "gan", "sum_2", "freq_30"]) or (day_cb2.empty or not set(features).issubset(set(day_cb2.columns)))



                db_records = []

                if stream == "combo2":

                    # --- NHÁNH COMBO 2: CẶP SỐ (num_a, num_b) ---

                    if is_legacy_l1:

                        from src.strategy.feature_engineer import FeatureEngineer

                        fe = FeatureEngineer()

                        df_today = fe.build_dataset(

                            region_code="MB",

                            start_date=infer_date,

                            mode="inference",

                            forced_inference_date=infer_date,

                            use_cache=True

                        )

                        df_infer_nums = df_today[df_today["date"] == infer_date].copy() if df_today is not None else pd.DataFrame()

                        if not df_infer_nums.empty:

                            X_l1 = df_infer_nums.drop(columns=["date"], errors="ignore").copy()

                            for t in ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits"]:

                                if t in X_l1.columns:

                                    X_l1 = X_l1.drop(columns=[t])

                            encode_map_path = os.path.splitext(best_file)[0] + "_encode_maps.json"

                            if os.path.exists(encode_map_path):

                                try:

                                    with open(encode_map_path, "r", encoding="utf-8") as emf:

                                        _em = json.load(emf)

                                    for _col, _map in _em.items():

                                        if _col in X_l1.columns:

                                            X_l1[_col] = X_l1[_col].astype(str).map(_map).fillna(0).astype(float)

                                except Exception:

                                    pass

                            for _col in X_l1.columns:

                                if X_l1[_col].dtype == object or str(X_l1[_col].dtype) == "category":

                                    X_l1[_col] = pd.to_numeric(X_l1[_col], errors="coerce").fillna(0.0)

                            X_l1_input = X_l1.reindex(columns=features, fill_value=0.0)

                            df_infer_nums["num_proba"] = meta_model.predict(xgb.DMatrix(X_l1_input))

                            valid_l1 = df_infer_nums[df_infer_nums["num_proba"] >= p_abs].sort_values("num_proba", ascending=False)

                            if len(valid_l1) >= 2:
                                import itertools as _it
                                top_pool = valid_l1.head(min(len(valid_l1), 6))
                                pair_cands = []
                                for (_, r1), (_, r2) in _it.combinations(top_pool.iterrows(), 2):
                                    na, nb = int(r1["number"]), int(r2["number"])
                                    if na > nb:
                                        na, nb = nb, na
                                    jp = float((r1["num_proba"] + r2["num_proba"]) / 2.0)
                                    pair_cands.append({"numbers": [f"{na:02d}", f"{nb:02d}"], "score": jp})
                                pair_cands.sort(key=lambda x: x["score"], reverse=True)
                                db_records.extend(pair_cands[:top_k])

                    else:

                        if not day_cb2.empty and (p_abs > 0.0 and p_abs_source != "no_source_found"):

                            X_infer = day_cb2[features]

                            day_cb2["meta_score"] = meta_model.predict(xgb.DMatrix(X_infer))

                            qualified_df = day_cb2[day_cb2["meta_score"] >= p_abs].sort_values(by="meta_score", ascending=False).head(top_k)

                            for _, r in qualified_df.iterrows():

                                db_records.append({

                                    "numbers": [f"{int(r['num_a']):02d}", f"{int(r['num_b']):02d}"],

                                    "score": float(r["meta_score"])

                                })



                elif stream == "combo3":

                    # --- NHÁNH COMBO 3: BỘ 3 SỐ TRIPLET (num_a, num_b, num_c) ---

                    from src.strategy.feature_engineer import FeatureEngineer

                    fe = FeatureEngineer()

                    df_today = fe.build_dataset(

                        region_code="MB",

                        start_date=infer_date,

                        mode="inference",

                        forced_inference_date=infer_date,

                        use_cache=True

                    )

                    df_infer_nums = df_today[df_today["date"] == infer_date].copy() if df_today is not None else pd.DataFrame()

                    if not df_infer_nums.empty:

                        X_l1 = df_infer_nums.drop(columns=["date"], errors="ignore").copy()

                        for t in ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits"]:

                            if t in X_l1.columns:

                                X_l1 = X_l1.drop(columns=[t])

                        encode_map_path = os.path.splitext(best_file)[0] + "_encode_maps.json"

                        if os.path.exists(encode_map_path):

                            try:

                                with open(encode_map_path, "r", encoding="utf-8") as emf:

                                    _em = json.load(emf)

                                for _col, _map in _em.items():

                                    if _col in X_l1.columns:

                                        X_l1[_col] = X_l1[_col].astype(str).map(_map).fillna(0).astype(float)

                            except Exception:

                                pass

                        for _col in X_l1.columns:

                            if X_l1[_col].dtype == object or str(X_l1[_col].dtype) == "category":

                                X_l1[_col] = pd.to_numeric(X_l1[_col], errors="coerce").fillna(0.0)

                        X_l1_input = X_l1.reindex(columns=features, fill_value=0.0)

                        df_infer_nums["num_proba"] = meta_model.predict(xgb.DMatrix(X_l1_input))

                        valid_l1 = df_infer_nums[df_infer_nums["num_proba"] >= p_abs].sort_values("num_proba", ascending=False)

                        if len(valid_l1) >= 3:

                            top3 = valid_l1.head(3)

                            t_nums = sorted([int(top3.iloc[0]["number"]), int(top3.iloc[1]["number"]), int(top3.iloc[2]["number"])])

                            joint_p = float((top3.iloc[0]["num_proba"] + top3.iloc[1]["num_proba"] + top3.iloc[2]["num_proba"]) / 3.0)

                            db_records.append({

                                "numbers": [f"{t_nums[0]:02d}", f"{t_nums[1]:02d}", f"{t_nums[2]:02d}"],

                                "score": joint_p

                            })

                            logger.info(f"✅ [CB3-TRIPLET] Sinh thành công 1 Vé Triplet cho {model_db_name}: [{t_nums[0]:02d}-{t_nums[1]:02d}-{t_nums[2]:02d}] (Conf={joint_p:.4f})")

                        else:

                            logger.warning(f"[CB3-TRIPLET] Không đủ 3 số vượt P_abs ({p_abs:.4f}). Đứng ngoài NO_TRADE.")



                # SIP-002: Capture max probability for NO_TRADE records instead of hardcoding 0.0

                combo_p_max = 0.0

                if stream == "combo2":

                    if is_legacy_l1:

                        if "df_infer_nums" in locals() and not df_infer_nums.empty and "num_proba" in df_infer_nums.columns:

                            combo_p_max = float(df_infer_nums["num_proba"].max())

                    else:

                        if not day_cb2.empty and "meta_score" in day_cb2.columns:

                            combo_p_max = float(day_cb2["meta_score"].max())

                elif stream == "combo3":

                    if "df_infer_nums" in locals() and not df_infer_nums.empty and "num_proba" in df_infer_nums.columns:

                        combo_p_max = float(df_infer_nums["num_proba"].max())



                # Lưu DB ModelSignal

                db_cb = SessionLocal()

                try:

                    db_cb.query(ModelSignal).filter_by(

                        date=infer_date, region="MB", model_name=model_db_name

                    ).delete()



                    if not db_records:

                        sig = ModelSignal(

                            date=infer_date,

                            region="MB",

                            model_name=model_db_name,

                            predicted_numbers=json.dumps([]),

                            confidence_score=combo_p_max,

                            status="NO_TRADE",

                            tag=f"[META - {stream.upper()} - {module.upper()} - NO_TRADE]"

                        )

                        db_cb.add(sig)
                        # F0-03: Register handled stream even on NO_TRADE so Phase 5 L1 never overwrites it (Ghi nhận stream NO_TRADE để L1 không ghi đè)
                        combo_results.setdefault(model_db_name, [])

                    else:

                        stream_tag = "cb3" if stream == "combo3" else "cb2"

                        for rec in db_records:

                            sig = ModelSignal(

                                date=infer_date,

                                region="MB",

                                model_name=model_db_name,

                                predicted_numbers=json.dumps([{"stream": stream_tag, "numbers": rec["numbers"]}]),

                                confidence_score=rec["score"],

                                status="PENDING",

                                tag=f"[META - {stream.upper()} - {module.upper()}]"

                            )

                            db_cb.add(sig)

                            rec_item = {
                                "combo_type": stream_tag,
                                "module": module,
                                "stream": stream,
                                "numbers": [int(n) for n in rec["numbers"]],
                                "joint_proba": rec["score"],
                            }
                            combo_results.setdefault(model_db_name, []).append(rec_item)
                            combo_results._flat_records.append(rec_item)

                    db_cb.commit()

                    logger.info(f"[OK] Saved {len(db_records)} {stream} records for {model_db_name}.")

                except Exception as db_err:

                    db_cb.rollback()

                    logger.error(f"[ERROR] Lưu DB cho {model_db_name}: {db_err}")

                finally:

                    db_cb.close()



            except Exception as infer_err:

                logger.error(f"[ERROR] Inference {model_db_name}: {infer_err}")



    return combo_results
