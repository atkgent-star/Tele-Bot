"""
Reality Gap Sandbox Evaluator (90-Day Live Simulation Engine)
============================================================
Đo lường và đối soát độc lập khoảng cách thực tế giữa Kỳ vọng trong Phòng Thí Nghiệm (ML OOS)
và Mô phỏng Thực Chiến Live Sandbox trên 90 ngày giao dịch gần nhất.

UPGRADE P0 — Real XGBoost Inference Backtest (2026-09-07):
- Thay thế hoàn toàn Synthetic Fallback số học bằng inference thực tế.
- Load XGBoost Booster (.json) + encode_maps → predict_proba() trên 90 ngày feature.
- Match dự đoán với kết quả mở thưởng thực trong dinhso.db → PnL thực 100%.
- Chuẩn hóa đơn vị: tất cả PnL output là VNĐ (nhân × 1000 từ k VND).
- Hoàn toàn xác định (Deterministic 100%), không sử dụng bất kỳ hàm ngẫu nhiên nào.
"""

import os
import json
import sqlite3
import logging
import math
import itertools
import hashlib
from collections import Counter
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path

from src.data.prize_contract import settle_match2_day, settlement_version_for_stream

logger = logging.getLogger("RealityGapEvaluator")

try:
    from src.strategy.trainers.base_stream_trainer import (
        _append_cross_sectional_day_features as _bst_append_cross_sectional_day_features,
        _append_regime_cross_interactions as _bst_append_regime_cross_interactions,
    )
except Exception:
    _bst_append_cross_sectional_day_features = None
    _bst_append_regime_cross_interactions = None


def _resolve_payout_mode_safe(explicit_mode: Optional[str] = None) -> str:
    """Resolve active payout mode via evolutionary_gym SSoT with safe 'offline' fallback.
    (Xác định chế độ bảng giá qua SSoT evolutionary_gym, fallback an toàn về 'offline'.)
    """
    try:
        from src.strategy.evolutionary_gym import resolve_payout_mode
        return resolve_payout_mode(explicit_mode=explicit_mode)
    except Exception:
        if isinstance(explicit_mode, str) and explicit_mode.strip().lower() in ("offline", "online"):
            return explicit_mode.strip().lower()
        return "offline"


def _extract_booster_feature_names(booster: Any) -> Optional[List[str]]:
    """Safely extract feature names from Booster, sklearn estimator, DailyRanker, or wrapper."""
    import numpy as np
    for owner in (booster, getattr(booster, "macro_model", None)):
        if owner is None:
            continue
        for attr in ("feature_names", "feature_names_in_"):
            val = getattr(owner, attr, None)
            if isinstance(val, (list, tuple, np.ndarray)) and len(val) > 0:
                return [str(c) for c in val]
    if hasattr(booster, "get_booster"):
        try:
            inner = booster.get_booster()
            val = getattr(inner, "feature_names", None)
            if isinstance(val, (list, tuple, np.ndarray)) and len(val) > 0:
                return [str(c) for c in val]
        except Exception:
            pass
    return None


def _append_cross_sectional_day_features_safe(
    df,
    expected_cs_cols: Optional[List[str]] = None,
):
    """Compute within-day cross-sectional z-score features (cs_z_*) consistently with Train.
    (Tính đặc trưng z-score nội ngày cs_z_* đồng bộ với Train.)
    """
    import numpy as np
    import pandas as pd

    if df is None or df.empty:
        return df

    out = df.copy()
    if _bst_append_cross_sectional_day_features is not None:
        try:
            res = _bst_append_cross_sectional_day_features(out, out)
            if isinstance(res, pd.DataFrame):
                out = res
        except Exception as _cs_err:
            logger.debug(f"[CS-Z] Fallback local cs_z_* computation: {_cs_err}")

    cs_targets = [str(c) for c in (expected_cs_cols or []) if str(c).startswith("cs_z_")]
    if not cs_targets:
        return out

    date_groups = (
        out["date"].astype(str)
        if "date" in out.columns
        else pd.Series("eval_day", index=out.index)
    )
    new_cols: Dict[str, Any] = {}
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

def _compute_sha256_str(content: str) -> str:
    """Tính SHA256 cho chuỗi UTF-8."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def _compute_file_sha256(filepath: str) -> str:
    """Tính SHA256 cho file trên đĩa."""
    if not filepath or not os.path.exists(filepath):
        return "N/A"
    try:
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            while chunk := f.read(8192):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return "N/A"


# Hệ số quy đổi đơn vị: toàn bộ cost/payout trong payout_config là k VND
# Nhân × 1000 để ra VNĐ thực khi hiển thị.
_K_VND_TO_VND = 1000.0


class ModelArtifactMissingError(Exception):
    """Raised when no real booster file found — NO silent synthesis allowed."""
    pass


PRODUCTION_ELIGIBLE_MODES = {
    "REAL_XGBOOST",
    "REAL_XGBOOST_ONNX_INT8",  # H2 fix: thêm mode mới cho ONNX quantized serving
    "REAL_XGBOOST_COMBO_META",  # F2-01: ComboMeta 8-feature native sandbox backtest
    "PORTFOLIO_ALLOCATOR",
    "TRADE_LOG",
}

COMBO_META_FEATURE_NAMES = {
    "mean_score_a",
    "mean_score_b",
    "mean_pair",
    "min_pair",
    "max_pair",
    "co_occur_30d",
    "sum_mod_10",
    "is_double_head",
    "sum_score",
    "prod_score",
    "diff_score",
    "co_occur_90d",
}
# SYNTHESIZED_PLACEHOLDER TUYỆT ĐỐI KHÔNG có mặt trong set này


def _resolve_model_for_audit(champion_hash: str) -> Tuple[str, str]:
    """
    H2 fix + BUG-SP56-003 fix: Audit đúng bản model ĐANG ĐƯỢC SERVE thật.
    Đọc onnx_path từ status JSON (do onnx_exporter ghi khi SUCCESS) thay vì hardcode.
    Đảm bảo path convention không bị mismatch dù exporter đặt file ở đâu.
    """
    onnx_status_path = "cache/onnx_export_status.json"
    champ_key = f"{champion_hash}.json"
    if os.path.exists(onnx_status_path):
        try:
            with open(onnx_status_path, "r", encoding="utf-8") as f:
                status = json.load(f)
            entry = status.get(champ_key, {})
            if entry.get("state") == "SUCCESS":
                # BUG-SP56-003 fix: Đọc onnx_path thực tế từ status, fallback về convention
                onnx_path = entry.get("onnx_path") or f"models_champion/{champion_hash}.onnx"
                if os.path.exists(onnx_path):
                    return onnx_path, "REAL_XGBOOST_ONNX_INT8"
                else:
                    logger.warning(
                        f"[ResolveModel] ONNX status=SUCCESS nhưng file không tồn tại: {onnx_path}"
                        f" — fallback về FP32"
                    )
        except Exception as _e:
            logger.debug(f"[ResolveModel] Lỗi đọc onnx_export_status.json: {_e}")
    return f"models_champion/{champion_hash}.json", "REAL_XGBOOST"


class RealityGapEvaluator:
    """
    Evaluator mô phỏng giao dịch thực tế trên 90 ngày cho các Champion Candidates
    trước khi được cấp phép thăng hạng vào Production Live Trading.

    P0 UPGRADE: Sử dụng Real XGBoost Inference thay vì Synthetic Fallback.
    """

    def __init__(self, staging_dir: str = "models_staging", db_path: str = "dinhso.db"):
        self.staging_dir = staging_dir
        self.db_path = db_path
        self.bankroll_vnd = 10_000_000.0
        self.payout_mode = _resolve_payout_mode_safe()
        self.payout_config = self._load_payout_config(payout_mode=self.payout_mode)

    # ------------------------------------------------------------------
    # SECTION 1: CONFIG HELPERS
    # ------------------------------------------------------------------

    def _load_payout_config(self, payout_mode: Optional[str] = None) -> Dict[str, Any]:
        """Tải cấu hình Payout chuẩn hóa theo resolve_payout_mode() từ payout_config.json."""
        mode = _resolve_payout_mode_safe(payout_mode)
        payout_file = "payout_config.json"
        if os.path.exists(payout_file):
            try:
                with open(payout_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get(mode, data.get("offline", data))
            except Exception as e:
                logger.warning(f"Lỗi đọc payout_config.json: {e}")
        try:
            from src.strategy.evolutionary_gym import get_payout_config
            return {
                r: get_payout_config(r, bookmaker=mode)
                for r in ("MB", "MT", "MN")
            }
        except Exception:
            pass
        is_online = (mode == "online")
        return {
            "MB": {
                "top2_cost": 10.0, "top2_payout": 990.0 if is_online else 700.0,
                "top3_cost": 10.0, "top3_payout": 9700.0 if is_online else 4000.0,
                "center_top3_cost": 10.0, "center_top3_payout": 95.0 if is_online else 90.0,
                "match2_cost": 135.0 if is_online else 115.0, "match2_payout": 495.0 if is_online else 400.0,
                "match3_cost": 115.0, "match3_payout": 4850.0 if is_online else 2000.0,
                "center_match3_cost": 10.0, "center_match3_payout": 38.0 if is_online else 35.0,
                "combo2_cost": 50.0, "combo2_payout": 850.0 if is_online else 500.0,
                "combo3_cost": 50.0, "combo3_payout": 3700.0 if is_online else 2000.0,
                "combo4_cost": 50.0, "combo4_payout": 10000.0,
            }
        }

    def _get_stream_payout(self, region: str, stream: str, payout_mode: Optional[str] = None) -> tuple:
        """Trích xuất (cost, payout) cho từng stream theo vùng theo hợp đồng Allocate tối thiểu chuẩn.
        Đơn vị: k VND (cần nhân × 1000 khi hiển thị ra VNĐ)."""
        cfg_source = (
            self._load_payout_config(payout_mode=payout_mode)
            if payout_mode and _resolve_payout_mode_safe(payout_mode) != getattr(self, "payout_mode", "offline")
            else self.payout_config
        )
        r_cfg = cfg_source.get(region, cfg_source.get("MB", {}))
        s_clean = stream.lower()
        if "combo4" in s_clean:
            return float(r_cfg.get("combo4_cost", 50.0)), float(r_cfg.get("combo4_payout", 10000.0))
        elif "combo3" in s_clean or "cb3" in s_clean:
            return float(r_cfg.get("combo3_cost", 50.0)), float(r_cfg.get("combo3_payout", 3650.0))
        elif "combo2" in s_clean or "cb2" in s_clean:
            return float(r_cfg.get("combo2_cost", 50.0)), float(r_cfg.get("combo2_payout", 800.0))
        elif "center_match3" in s_clean:
            return float(r_cfg.get("center_match3_cost", 10.0)), float(r_cfg.get("center_match3_payout", 35.0))
        elif "match3" in s_clean:
            return float(r_cfg.get("match3_cost", 115.0)), float(r_cfg.get("match3_payout", 2000.0))
        elif "match2" in s_clean:
            return float(r_cfg.get("match2_cost", 115.0)), float(r_cfg.get("match2_payout", 400.0))
        elif "center_top3" in s_clean:
            return float(r_cfg.get("center_top3_cost", 10.0)), float(r_cfg.get("center_top3_payout", 90.0))
        elif "top3" in s_clean:
            return float(r_cfg.get("top3_cost", 10.0)), float(r_cfg.get("top3_payout", 4000.0))
        else:  # top2
            return float(r_cfg.get("top2_cost", 10.0)), float(r_cfg.get("top2_payout", 700.0))

    # ------------------------------------------------------------------
    # SECTION 2: DATABASE HELPERS
    # ------------------------------------------------------------------

    def load_real_draws(self, region: str = "MB", days: int = 90, as_of: Optional[str] = None) -> list:
        """Đọc kết quả mở thưởng thực tế từ database dinhso.db (hỗ trợ as_of để pin snapshot)."""
        if not os.path.exists(self.db_path):
            return []
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            table_name = "daily_draws_mt" if region == "MT" else "daily_draws_mn" if region == "MN" else "daily_draws"
            if as_of:
                rows = c.execute(
                    f"SELECT date, special_prize, first_prize, all_prizes FROM {table_name} WHERE date <= ? ORDER BY date DESC LIMIT ?",
                    (str(as_of)[:10], days)
                ).fetchall()
            else:
                rows = c.execute(
                    f"SELECT date, special_prize, first_prize, all_prizes FROM {table_name} ORDER BY date DESC LIMIT ?",
                    (days,)
                ).fetchall()
            conn.close()
            return [dict(r) for r in reversed(rows)]
        except Exception as e:
            logger.warning(f"Lỗi đọc {self.db_path}: {e}")
            return []

    def _load_draws_for_inference(self, region: str, days: int, as_of: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Tải draws với all_prizes đã parse thành list số (2 chữ số).
        Trả về list[{date, numbers, special_2d, special_prize, first_prize, prizes_by_rank, parser_version}] theo thứ tự cũ→mới.
        """
        draws = self.load_real_draws(region=region, days=days, as_of=as_of)
        result = []
        for row in draws:
            all_p = row.get("all_prizes") or "[]"
            try:
                prizes_raw = json.loads(all_p) if isinstance(all_p, str) else all_p
            except Exception:
                prizes_raw = {}

            # Trích xuất tất cả số 2 chữ số (đuôi) từ prizes_raw qua PrizeContract (P0.4 Unification)
            from src.data.prize_contract import PrizeContract
            if isinstance(prizes_raw, dict):
                p_contract = PrizeContract.parse_draw(row.get("date", ""), region=region, raw_prizes=prizes_raw)
            elif isinstance(prizes_raw, list):
                p_contract = PrizeContract.parse_flat_tokens(row.get("date", ""), region=region, flat_tokens=prizes_raw)
            else:
                p_contract = PrizeContract.parse_flat_tokens(row.get("date", ""), region=region, flat_tokens=[])

            # Giữ nguyên toàn bộ 27 giải (multi-hit multiplicity) từ prize_list_2d (KHÔNG dùng set())
            raw_list_2d = list(getattr(p_contract, "prize_list_2d", ()) or ())
            if not raw_list_2d:
                raw_list_2d = [
                    str(p).strip()[-2:].zfill(2)
                    for p_list in (getattr(p_contract, "prizes_by_rank", None) or {}).values()
                    if isinstance(p_list, (list, tuple))
                    for p in p_list
                    if len(str(p).strip()) >= 2
                ]

            # Đặc biệt: 2 chữ số cuối giải đặc biệt
            special_raw = str(row.get("special_prize", "") or "")
            first_raw = str(row.get("first_prize", "") or "")
            special_2d = special_raw.zfill(5)[-2:] if special_raw else ""

            result.append({
                "date": row.get("date", ""),
                "numbers": raw_list_2d,
                "prize_counts": dict(Counter(raw_list_2d)),
                "special_2d": special_2d,
                "special_prize": special_raw,
                "first_prize": first_raw,
                "prizes_by_rank": p_contract.prizes_by_rank if hasattr(p_contract, "prizes_by_rank") else {},
                "parser_version": getattr(p_contract, "parser_version", "v2.0.0"),
                "all_prizes": prizes_raw,
            })
        return result

    # ------------------------------------------------------------------
    # SECTION 3: REAL XGBOOST INFERENCE ENGINE (P0 UPGRADE)
    # ------------------------------------------------------------------

    def _locate_real_booster(self, base_name: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Định vị file model booster XGBoost thật (.json, .joblib, .pkl, .ubj) và encode_maps.json cho model base_name.
        Trả về (model_path, encode_maps_path).
        """
        search_dirs = [self.staging_dir, "models_champion", "models", "models/cloud_artifacts"]
        meta_suffixes = (
            '_threshold.json', '_audit.json', '_encode_maps.json', 
            '_calibration.json', '_macro_only.json', '_equity_curve.json', '_xai_importance.json'
        )

        model_path = None
        encode_maps_path = None

        for search_dir in search_dirs:
            if not os.path.exists(search_dir):
                continue
            if model_path is None:
                for ext in [".json", ".joblib", ".pkl", ".ubj"]:
                    candidate_model = os.path.join(search_dir, f"{base_name}{ext}")
                    if os.path.exists(candidate_model) and not candidate_model.endswith(meta_suffixes):
                        model_path = candidate_model
                        break

            if encode_maps_path is None:
                candidate_enc = os.path.join(search_dir, f"{base_name}_encode_maps.json")
                if os.path.exists(candidate_enc):
                    encode_maps_path = candidate_enc

            if model_path and encode_maps_path:
                break

        return model_path, encode_maps_path

    def _find_model_files(self, base_name: str) -> Tuple[str, Optional[str]]:
        """
        Tìm file model XGBoost thật.
        Nếu không tìm thấy booster thật -> raise ModelArtifactMissingError.
        KHÔNG tự ý synthesize để lấp chỗ trống.
        """
        model_path, encode_maps_path = self._locate_real_booster(base_name)
        if model_path is not None:
            return model_path, encode_maps_path

        logger.error(f"[RealityGap] Không tìm thấy booster thật cho {base_name}.")
        raise ModelArtifactMissingError(f"{base_name}: thiếu file booster thật.")

    def _load_xgb_booster(self, model_path: str):
        """Nạp XGBoost Booster hoặc MultiFamilyModelAdapter từ .json native, .joblib hoặc .pkl format."""
        def _attach_sibling_router(m_obj):
            try:
                router_path = os.path.splitext(model_path)[0] + "_element_router.joblib"
                if os.path.exists(router_path):
                    from src.strategy.trainers.m2_element_router import M2ElementRouter
                    m_obj._element_router = M2ElementRouter.load(router_path)
            except Exception as _re:
                logger.debug(f"[INFERENCE] Bỏ qua load sibling element_router cho {model_path}: {_re}")
            try:
                cb_path = os.path.splitext(model_path)[0] + "_regime_codebook.joblib"
                if os.path.exists(cb_path):
                    from src.strategy.regime_codebook import MarketRegimeCodebook
                    m_obj._regime_codebook = MarketRegimeCodebook.load(cb_path)
            except Exception as _cbe:
                logger.debug(f"[INFERENCE] Bỏ qua load sibling regime_codebook cho {model_path}: {_cbe}")
            return m_obj

        try:
            import xgboost as xgb
            if model_path.endswith(('.joblib', '.pkl')):
                import joblib
                loaded = joblib.load(model_path)
                if hasattr(loaded, "predict_raw") or (hasattr(loaded, "predict_proba") and not hasattr(loaded, "get_booster")):
                    return _attach_sibling_router(loaded)
                if hasattr(loaded, "predict_proba") and hasattr(loaded, "ranker_"):
                    return _attach_sibling_router(loaded)
                if isinstance(loaded, dict) and "macro_model" in loaded and "micro_models" in loaded:
                    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                    return _attach_sibling_router(HierarchicalWrapper(
                        macro_model=loaded["macro_model"],
                        micro_models=loaded["micro_models"],
                        stream_name=loaded.get("stream_name", "match2"),
                        original_df=None,
                    ))
                if hasattr(loaded, "get_booster"):
                    return _attach_sibling_router(loaded.get_booster())
                elif isinstance(loaded, xgb.Booster):
                    return _attach_sibling_router(loaded)
                elif hasattr(loaded, "_Booster"):
                    return _attach_sibling_router(loaded._Booster)
                return _attach_sibling_router(loaded)

            booster = xgb.Booster()
            booster.load_model(model_path)
            logger.info(f"[INFERENCE] Loaded XGBoost model: {model_path}")
            return _attach_sibling_router(booster)
        except ImportError:
            logger.error("[INFERENCE] xgboost không được cài đặt. Không thể chạy Real Inference.")
            return None
        except Exception as e:
            logger.error(f"[INFERENCE] Lỗi load model {model_path}: {e}")
            return None

    def _build_feature_matrix_90d(
        self,
        region: str,
        draws_data: List[Dict[str, Any]],
        encode_maps: Optional[Dict],
        stream: str,
    ):
        """
        Xây dựng Feature Matrix từ parquet cache hoặc raw DB (lightweight fallback).
        Trả về DataFrame với index theo (date, number) hoặc (date,) tùy stream.

        Chiến lược:
        1. Thử load từ parquet cache (cache/features/*.parquet) — nhanh, đầy đủ features
        2. Fallback: Lightweight features từ raw draws (chỉ statistical features)
        """
        import pandas as pd
        import numpy as np

        date_list = [d["date"] for d in draws_data]
        if not date_list:
            return None

        start_date = str(date_list[0])
        end_date = str(date_list[-1])

        # Bước 1: Thử load parquet cache
        df = self._try_load_feature_cache(region, start_date, end_date)

        # Bước 2: Load qua FeatureEngineer nếu chưa có cache parquet (thêm 120d lookback warmup cho chỉ số rolling/Markov)
        if df is None or df.empty:
            try:
                from src.strategy.feature_engineer import FeatureEngineer
                warmup_start = (pd.Timestamp(start_date) - pd.Timedelta(days=120)).strftime("%Y-%m-%d")
                logger.info(f"[INFERENCE] Trích xuất Feature Matrix từ FeatureEngineer ({region}, warmup={warmup_start}, target={start_date}→{end_date})...")
                df = FeatureEngineer.build_dataset(
                    start_date=warmup_start,
                    end_date=end_date,
                    region_code=region,
                    mode="train",
                    use_cache=True,
                )
                if df is not None and not df.empty and "date" in df.columns:
                    df = df[df["date"].astype(str).str.slice(0, 10) >= start_date].copy()
            except Exception as fe_err:
                logger.warning(f"[INFERENCE] FeatureEngineer.build_dataset gặp lỗi: {fe_err}")

        # Bước 3: Fallback lightweight nếu không có cache và không build được
        if df is None or df.empty:
            logger.warning(f"[INFERENCE] Cache không có cho {region} [{start_date}→{end_date}], dùng lightweight fallback.")
            df = self._build_lightweight_features(region, draws_data, stream)

        if df is None or df.empty:
            logger.error("[INFERENCE] Không thể build feature matrix.")
            return None

        # Bước 4: Áp dụng encode_maps cho categorical columns (hoặc universal fallback)
        df = self._apply_encode_maps(df, encode_maps or {})

        logger.info(f"[INFERENCE] Feature matrix: {len(df)} rows, {len(df.columns)} cols, dates={start_date}→{end_date}")
        return df

    def _try_load_feature_cache(self, region: str, start_date: str, end_date: str):
        """Thử load feature matrix từ parquet cache."""
        try:
            import pandas as pd
            cache_patterns = [
                f"cache/features/features_{region}_{start_date}_{end_date}.parquet",
                f"cache/features/features_{region}_train.parquet",
                f"cache/features/features_{region}.parquet",
                f"cache/feature_matrix_{region}.parquet",
            ]
            for p in cache_patterns:
                if os.path.exists(p):
                    df = pd.read_parquet(p)
                    if "date" in df.columns:
                        df["date"] = df["date"].astype(str)
                        df = df[(df["date"] >= start_date) & (df["date"] <= end_date)]
                    if not df.empty:
                        logger.info(f"[INFERENCE] Cache hit: {p} ({len(df)} rows)")
                        return df

            # Thử glob search
            import glob
            found = glob.glob(f"cache/features/*{region}*.parquet")
            for p in sorted(found)[-1:]:  # Lấy file mới nhất
                if os.path.exists(p):
                    df = pd.read_parquet(p)
                    if "date" in df.columns:
                        df["date"] = df["date"].astype(str)
                        df = df[(df["date"] >= start_date) & (df["date"] <= end_date)]
                    if not df.empty:
                        logger.info(f"[INFERENCE] Cache hit (glob): {p} ({len(df)} rows)")
                        return df
        except Exception as e:
            logger.warning(f"[INFERENCE] Lỗi đọc cache: {e}")

        return None

    def _build_lightweight_features(self, region: str, draws_data: List[Dict], stream: str):
        """
        Xây dựng minimal feature set từ raw draws (không cần Astro/VLTK).
        Chỉ dùng khi không có parquet cache.
        Bao gồm: lag features số học + day-of-week + month.
        """
        import pandas as pd
        import numpy as np

        rows = []
        for i, draw in enumerate(draws_data):
            date_str = draw["date"]
            numbers = draw["numbers"]  # List các số 2 chữ số Hit

            try:
                dt = datetime.strptime(str(date_str), "%Y-%m-%d")
            except Exception:
                continue

            for num in [f"{n:02d}" for n in range(100)]:
                head = int(num[0])
                tail = int(num[1])
                sum_2 = head + tail
                is_hit = 1 if num in numbers else 0

                # Lag features: số có xuất hiện trong 5 ngày trước không?
                lag_hits = []
                for lag in range(1, 6):
                    if i >= lag:
                        lag_nums = draws_data[i - lag]["numbers"]
                        lag_hits.append(1 if num in lag_nums else 0)
                    else:
                        lag_hits.append(0)

                rows.append({
                    "date": date_str,
                    "number": int(num),
                    "head": head,
                    "tail": tail,
                    "sum_2": sum_2,
                    "dow": dt.weekday(),  # 0=Monday
                    "month": dt.month,
                    "dayofmonth": dt.day,
                    "lag_hit_1": lag_hits[0],
                    "lag_hit_2": lag_hits[1],
                    "lag_hit_3": lag_hits[2],
                    "lag_hit_4": lag_hits[3],
                    "lag_hit_5": lag_hits[4],
                    "is_hit": is_hit,
                })

        if not rows:
            return None

        df = pd.DataFrame(rows)
        return df

    def _apply_encode_maps(self, df, encode_maps: Dict):
        """Áp dụng categorical encoding từ encode_maps.json vào DataFrame."""
        import pandas as pd
        for col, mapping in encode_maps.items():
            if col in df.columns:
                df[col] = df[col].astype(str).map(mapping).fillna(-1).astype(int)

        # Universal fallback cho các cột object/category còn lại
        unmapped_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        for col in unmapped_cols:
            if col not in ['date']:
                unique_vals = sorted(df[col].astype(str).unique())
                val_map = {v: i for i, v in enumerate(unique_vals)}
                df[col] = df[col].astype(str).map(val_map).fillna(-1)
        return df

    @staticmethod
    def _resolve_strict_oos_cutoff_with_ref(
        gene_data: Optional[Dict[str, Any]],
        model_path: Optional[str] = None,
    ) -> Tuple[Optional[str], str]:
        """Resolve pure-OOS cutoff date prioritizing Tier-1 data-split keys over Tier-2 timestamps.
        (Ưu tiên khóa cắt dữ liệu Tier-1 thay vì trained_at=hôm nay để diệt bẫy STRICT_OOS_ZERO_DAYS;
        hỗ trợ Tier-1 Rescue bảo thủ max(design_cutoff_date, get_vault_cutoff_date) cho bundle Sprint 60.1.)
        """
        gd = gene_data if isinstance(gene_data, dict) else {}
        sources = [("root", gd)]
        for nested_k in ("best_gene", "gene", "meta", "lineage"):
            nested_v = gd.get(nested_k)
            if isinstance(nested_v, dict):
                sources.append((nested_k, nested_v))

        # Tier 1: Explicit data-split cutoff keys
        tier1_candidates: List[Tuple[str, str]] = []
        for src_name, src_dict in sources:
            for key in ("vault_cutoff_date", "train_end", "train_end_date", "cutoff_date"):
                val = src_dict.get(key)
                if not val:
                    continue
                s_val = str(val).strip()[:10]
                try:
                    datetime.strptime(s_val, "%Y-%m-%d")
                    tier1_candidates.append((s_val, f"metadata:{src_name}.{key}"))
                except ValueError:
                    continue

        if tier1_candidates:
            max_date = max(d for d, _ in tier1_candidates)
            refs = "+".join(sorted({r for d, r in tier1_candidates if d == max_date}))
            return max_date, refs

        # Tier 1 Rescue (D1 + R1-3): Sprint 60.1 bundle with design_cutoff_date in promotion_evidence
        prom_ev = gd.get("promotion_evidence")
        if isinstance(prom_ev, dict) and prom_ev.get("design_cutoff_date"):
            d_cut = str(prom_ev.get("design_cutoff_date", "")).strip()[:10]
            try:
                datetime.strptime(d_cut, "%Y-%m-%d")
                manifest_cut = None
                try:
                    from src.data.partition_loader import get_vault_cutoff_date
                    m_raw = str(get_vault_cutoff_date() or "").strip()[:10]
                    datetime.strptime(m_raw, "%Y-%m-%d")
                    manifest_cut = m_raw
                except Exception:
                    manifest_cut = None
                conservative = max(d_cut, manifest_cut) if manifest_cut else d_cut
                return conservative, "metadata:legacy_vault_manifest"
            except ValueError:
                pass

        # Tier 2: Legacy fallback ONLY when Tier 1 & Rescue are absent
        tier2_candidates: List[Tuple[str, str]] = []
        for src_name, src_dict in sources:
            for key in ("trained_at", "harvested_at"):
                val = src_dict.get(key)
                if not val:
                    continue
                s_val = str(val).strip()[:10]
                try:
                    datetime.strptime(s_val, "%Y-%m-%d")
                    tier2_candidates.append((s_val, f"metadata:{src_name}.{key}"))
                except ValueError:
                    continue

        if model_path and os.path.exists(model_path):
            try:
                mtime_date = datetime.fromtimestamp(os.path.getmtime(model_path)).strftime("%Y-%m-%d")
                today_str = datetime.now().strftime("%Y-%m-%d")
                if not tier2_candidates:
                    tier2_candidates.append((mtime_date, "model_mtime"))
                elif mtime_date < today_str:
                    tier2_candidates.append((mtime_date, "model_mtime"))
            except Exception:
                pass

        if not tier2_candidates:
            return None, "none"

        max_date = max(d for d, _ in tier2_candidates)
        refs = "+".join(sorted({r for d, r in tier2_candidates if d == max_date}))
        return max_date, refs

    @staticmethod
    def _compute_downside_win_rate_drift(lab_win_rate: float, live_sim_win_rate: float) -> float:
        """Compute downside-only win-rate drift so sandbox outperformance never causes false FAIL (D4)."""
        return round(max(0.0, float(lab_win_rate) - float(live_sim_win_rate)), 2)

    @staticmethod
    def _resolve_holdout_daily_series(
        base_name: str,
        gene_data: Optional[Dict[str, Any]] = None,
        search_dirs: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Resolve holdout daily PnLs & Kelly-invariant turnover ROIs without inventing fake series (R1-2)."""
        gd = gene_data if isinstance(gene_data, dict) else {}
        dirs = [d for d in (search_dirs or ["models_staging", "models_champion", "models"]) if d]

        # Priority 1: pre-Kelly flat-bet daily arrays in *_threshold.json
        raw_pnls = gd.get("oos_daily_pnls")
        raw_rois = gd.get("oos_daily_turnover_rois")
        if isinstance(raw_pnls, list) and len(raw_pnls) > 0:
            daily_pnls = [float(x) for x in raw_pnls if x is not None and math.isfinite(float(x))]
            if isinstance(raw_rois, list) and len(raw_rois) == len(daily_pnls):
                daily_rois = [float(x) for x in raw_rois if x is not None and math.isfinite(float(x))]
            else:
                daily_rois = []
            if daily_pnls:
                return {"daily_pnls": daily_pnls, "daily_turnover_rois": daily_rois, "source": "oos_daily_pnls"}

        # Priority 2: {base_name}_equity_curve.json consecutive diffs
        for d in dirs:
            eq_path = os.path.join(d, f"{base_name}_equity_curve.json")
            if os.path.isfile(eq_path):
                try:
                    with open(eq_path, "r", encoding="utf-8") as ef:
                        eq_rows = json.load(ef)
                    if isinstance(eq_rows, list) and len(eq_rows) > 0:
                        eq_sorted = sorted(
                            [r for r in eq_rows if isinstance(r, dict) and r.get("cumulative_pnl") is not None],
                            key=lambda r: str(r.get("date", "")),
                        )
                        daily_pnls = []
                        daily_rois = []
                        prev_pnl = 0.0
                        prev_cost = 0.0
                        for r in eq_sorted:
                            cur_pnl = float(r.get("cumulative_pnl", 0.0))
                            cur_cost = float(r.get("cumulative_cost", 0.0))
                            dp = cur_pnl - prev_pnl
                            dc = cur_cost - prev_cost
                            if math.isfinite(dp):
                                daily_pnls.append(round(dp, 4))
                                if dc > 0 and math.isfinite(dc):
                                    daily_rois.append(round(dp / dc, 6))
                            prev_pnl = cur_pnl
                            prev_cost = cur_cost
                        if daily_pnls:
                            return {
                                "daily_pnls": daily_pnls,
                                "daily_turnover_rois": daily_rois,
                                "source": "equity_curve",
                            }
                except Exception:
                    pass

        # Priority 3: {base_name}_oos_audit.jsonl grouped by date
        for d in dirs:
            aud_jl = os.path.join(d, f"{base_name}_oos_audit.jsonl")
            if os.path.isfile(aud_jl):
                try:
                    by_day_pnl: Dict[str, float] = {}
                    by_day_cost: Dict[str, float] = {}
                    with open(aud_jl, "r", encoding="utf-8") as jf:
                        for line in jf:
                            line = line.strip()
                            if not line:
                                continue
                            rec = json.loads(line)
                            if not isinstance(rec, dict) or rec.get("_type") == "AUDIT_HEADER":
                                continue
                            if not rec.get("allocated", True):
                                continue
                            dt = str(rec.get("date", ""))[:10]
                            if not dt:
                                continue
                            p_val = float(rec.get("pnl", 0.0) or 0.0)
                            c_val = float(rec.get("cost") or abs(p_val) or 115.0)
                            by_day_pnl[dt] = by_day_pnl.get(dt, 0.0) + p_val
                            by_day_cost[dt] = by_day_cost.get(dt, 0.0) + max(c_val, 1.0)
                    if by_day_pnl:
                        s_days = sorted(by_day_pnl.keys())
                        daily_pnls = [round(by_day_pnl[dt], 4) for dt in s_days]
                        daily_rois = [round(by_day_pnl[dt] / max(by_day_cost[dt], 1.0), 6) for dt in s_days]
                        return {
                            "daily_pnls": daily_pnls,
                            "daily_turnover_rois": daily_rois,
                            "source": "oos_audit_jsonl",
                        }
                except Exception:
                    pass

        return {"daily_pnls": [], "daily_turnover_rois": [], "source": "none"}

    @classmethod
    def _resolve_strict_oos_cutoff(
        cls,
        gene_data: Optional[Dict[str, Any]],
        model_path: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve pure-OOS cutoff date (YYYY-MM-DD) from training metadata or model mtime (F1-08)."""
        cutoff, _ = cls._resolve_strict_oos_cutoff_with_ref(gene_data, model_path)
        return cutoff

    def _build_rolling_warmup_history(
        self,
        booster: Any,
        region: str,
        eval_start_date: str,
        encode_maps: Optional[Dict],
        stream: str,
        gene_data: Dict[str, Any],
        pre_data: Dict[str, Any],
        pca_encoder: Any,
        has_pca_cols: bool,
        booster_features: Optional[List[str]],
        selected_features: Optional[List[str]],
        date_constant_cols: set,
        is_ranking_mode: bool,
    ) -> List[Dict[str, Any]]:
        """Build strictly causal W-day warmup history before eval_start_date for Sandbox rolling_2gate parity."""
        import numpy as np
        import pandas as pd
        import xgboost as xgb
        from src.strategy.rolling_confidence_gate import (
            apply_m2_legacy_time_compat_shim,
            compute_day_p1_and_raw_gap12,
            resolve_rolling_gate_config,
        )
        from src.strategy.trainers.base_stream_trainer import evaluate_l1_selective_regime_gate

        if not eval_start_date:
            return []
        try:
            rg_cfg = resolve_rolling_gate_config(gene_data)
            win_days = int(rg_cfg.get("window_days", 60) or 60)
            as_of_dt = (pd.Timestamp(eval_start_date) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            draws_w = self._load_draws_for_inference(region, win_days + 15, as_of=as_of_dt)
            draws_w = [d for d in draws_w if str(d.get("date", ""))[:10] < eval_start_date]
            if not draws_w:
                return []
            draws_w = draws_w[-win_days:]
            df_w = self._build_feature_matrix_90d(region, draws_w, encode_maps, stream)
            if df_w is None or df_w.empty:
                return []

            req_feats = list(dict.fromkeys(list(booster_features or []) + list(selected_features or [])))
            expected_cs = [c for c in req_feats if str(c).startswith("cs_z_")]
            if expected_cs:
                df_w = _append_cross_sectional_day_features_safe(df_w, expected_cs_cols=expected_cs)
            expected_rx = [c for c in req_feats if str(c).startswith("rx_")]
            if expected_rx and _bst_append_regime_cross_interactions is not None:
                try:
                    df_w = _bst_append_regime_cross_interactions(df_w, df_w, expected_rx_cols=expected_rx)
                except Exception:
                    pass
            if has_pca_cols and pca_encoder is not None:
                raw_feats = [c for c in (pre_data.get("feature_columns") or booster_features or []) if not str(c).startswith("pca_dim_")]
                raw_feats = [c for c in raw_feats if c in df_w.columns]
                if raw_feats:
                    try:
                        vals = pca_encoder.transform(df_w[raw_feats].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float).values)
                        for idx_p in range(vals.shape[1]):
                            df_w[f"pca_dim_{idx_p}"] = vals[:, idx_p]
                    except Exception:
                        pass
            df_w, _ = apply_m2_legacy_time_compat_shim(df_w, req_feats, fill_pca=True)

            target_feats = booster_features if (isinstance(booster_features, (list, tuple)) and len(booster_features) > 0) else (
                [c for c in selected_features if not (is_ranking_mode and c in date_constant_cols)]
                if selected_features
                else None
            )
            element_router = getattr(booster, "_element_router", None)
            er_mode = getattr(element_router, "router_mode", "off") if element_router is not None else "off"
            element_ctx_map = {}
            if element_router is not None and er_mode != "off":
                try:
                    from src.strategy.trainers.m2_element_router import extract_daily_element_context, load_daily_astro_records
                    u_days = sorted(df_w["date"].astype(str).str.slice(0, 10).unique())
                    astro_stub = load_daily_astro_records(u_days, region=region)
                    ctx_df = extract_daily_element_context(astro_stub, {}, regime_df=df_w)
                    if ctx_df is not None and not ctx_df.empty:
                        element_ctx_map = {str(r["date"])[:10]: dict(r) for _, r in ctx_df.iterrows()}
                except Exception:
                    element_ctx_map = {}

            hist_out: List[Dict[str, Any]] = []
            for d_val in sorted(df_w["date"].astype(str).str.slice(0, 10).unique()):
                if d_val >= eval_start_date:
                    continue
                day_df = df_w[df_w["date"].astype(str).str.slice(0, 10) == d_val]
                if day_df.empty:
                    continue
                if target_feats:
                    X_day = pd.DataFrame(
                        {
                            c: pd.to_numeric(day_df[c], errors="coerce").fillna(0.0).astype("float32")
                            if c in day_df.columns
                            else np.zeros(len(day_df), dtype=np.float32)
                            for c in target_feats
                        },
                        index=day_df.index,
                    )
                else:
                    X_day = day_df.copy()
                    _f64_w = X_day.select_dtypes(include=["float64"]).columns
                    if len(_f64_w) > 0:
                        X_day[_f64_w] = X_day[_f64_w].astype("float32")
                if hasattr(booster, "predict_raw"):
                    day_scores = np.asarray(booster.predict_raw(X_day), dtype=np.float64)
                elif hasattr(booster, "predict_proba"):
                    raw_s = booster.predict_proba(X_day)
                    day_scores = raw_s[:, 1] if raw_s.ndim == 2 else raw_s
                else:
                    day_scores = np.asarray(booster.predict(xgb.DMatrix(X_day)), dtype=np.float64)
                    if day_scores.ndim == 2:
                        day_scores = day_scores[:, 1]
                if element_router is not None and er_mode in ("soft_boost", "hard_filter"):
                    nums_arr = day_df["number"].values if "number" in day_df.columns else np.arange(len(day_scores))
                    g_res = evaluate_l1_selective_regime_gate(
                        raw_scores=day_scores,
                        gate_cfg={"gate_mode": "none", "regime_gate_axis": "off"},
                        element_router=element_router,
                        element_ctx_row=element_ctx_map.get(d_val),
                        numbers_arr=nums_arr,
                    )
                    day_scores = np.asarray(g_res.get("scores", day_scores), dtype=np.float64)
                p1, rg, is_valid = compute_day_p1_and_raw_gap12(day_scores)
                if is_valid:
                    hist_out.append({"date": d_val, "p1": p1, "raw_gap12": rg})
            return hist_out
        except Exception as _wb_err:
            logger.debug(f"[ROLLING-GATE] Warmup history build skipped: {_wb_err}")
            return []

    def _run_real_inference_backtest(
        self,
        booster,
        df: "pd.DataFrame",
        draws_data: List[Dict],
        p_abs: float,
        cost: float,
        payout: float,
        stream: str,
        gene_data: Dict,
        preprocessing_data: Optional[Dict[str, Any]] = None,
        warmup_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Chạy inference XGBoost thực tế trên 90 ngày, match với kết quả mở thưởng.
        Trả về dict với: trades, hits, pnl_kvnd, pnl_vnd, win_rate, drawdown_kvnd.

        Logic:
        1. Với mỗi ngày: lọc df theo date → predict_proba()
        2. Kiểm tra Confidence Gate (max_p >= p_abs) & Selective Abstention (min_daily_z_margin)
        3. Chọn các số có P >= percentile(thr_pct)
        4. Match các số đã phát lệnh với numbers Hit của ngày đó trong draws_data
        5. Tính PnL theo flat-bet chuẩn hóa
        """
        import pandas as pd
        import numpy as np
        import xgboost as xgb

        pre_data = preprocessing_data if isinstance(preprocessing_data, dict) else {}
        gd = gene_data if isinstance(gene_data, dict) else {}
        best_gene = gd.get("best_gene") or gd.get("gene") or {}
        if not isinstance(best_gene, dict):
            best_gene = {}

        feature_schema_version = str(
            pre_data.get("feature_schema_version")
            or gd.get("feature_schema_version")
            or (gd.get("lineage") or {}).get("feature_version")
            or "v2.6_causal"
        ).strip()
        selected_features = (
            pre_data.get("selected_features")
            or pre_data.get("feature_columns")
            or gd.get("selected_features")
            or gd.get("features")
            or None
        )
        if isinstance(selected_features, (list, tuple)):
            selected_features = [str(c) for c in selected_features]
        else:
            selected_features = None
        date_constant_cols = {
            str(c)
            for c in (pre_data.get("date_constant_cols") or gd.get("date_constant_cols") or [])
        }
        objective_mode = str(
            pre_data.get("objective_mode")
            or gd.get("objective_mode")
            or best_gene.get("objective_mode")
            or "binary"
        ).strip().lower()
        is_ranking_mode = (
            objective_mode in ("rank_ndcg", "rank_pairwise")
            or (type(booster).__name__ == "DailyRankerClassifierAdapter")
        )
        raw_z_margin = gd.get("min_daily_z_margin")
        if raw_z_margin is None:
            raw_z_margin = best_gene.get("min_daily_z_margin")
        try:
            min_daily_z_margin = float(raw_z_margin) if raw_z_margin is not None else 0.0
        except (ValueError, TypeError):
            min_daily_z_margin = 0.0
        if not math.isfinite(min_daily_z_margin) or min_daily_z_margin < 0.0:
            min_daily_z_margin = 0.0

        stream_l = (stream or "").strip().lower()
        is_combo = ("combo" in stream_l) or (stream_l in ("cb2", "cb3", "cb4")) or ("_cb2" in stream_l) or ("_cb3" in stream_l)
        is_top = "top" in stream_l
        n_combo_legs = 2 if ("combo2" in stream_l or "cb2" in stream_l) else (3 if ("combo3" in stream_l or "cb3" in stream_l) else 4)

        # Tạo lookup ngày → draw
        draw_map = {str(d["date"]): d for d in draws_data}

        raw_b_feats = _extract_booster_feature_names(booster)
        expected_cs_cols = list(dict.fromkeys(
            c for c in (list(raw_b_feats or []) + list(selected_features or []))
            if str(c).startswith("cs_z_")
        ))
        if expected_cs_cols and df is not None and not df.empty:
            df = _append_cross_sectional_day_features_safe(df, expected_cs_cols=expected_cs_cols)

        expected_rx_cols = list(dict.fromkeys(
            c for c in (list(raw_b_feats or []) + list(selected_features or []))
            if str(c).startswith("rx_")
        ))
        if expected_rx_cols and df is not None and not df.empty and _bst_append_regime_cross_interactions is not None:
            try:
                df = _bst_append_regime_cross_interactions(df, df, expected_rx_cols=expected_rx_cols)
            except Exception as _rx_e:
                logger.debug(f"[RX-PARITY] Bỏ qua tính rx_* trong RealityGapEvaluator: {_rx_e}")

        # Sprint 63 US-631: Shared M2 legacy *-Time compat shim BEFORE [SCHEMA-GUARD]
        _shim_req_feats = list(dict.fromkeys(list(raw_b_feats or []) + list(selected_features or [])))
        if _shim_req_feats and df is not None and not df.empty:
            try:
                from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim
                df, _ = apply_m2_legacy_time_compat_shim(df, _shim_req_feats, fill_pca=True)
            except Exception as _shim_e:
                logger.warning(f"[M2-COMPAT-SHIM] Lỗi áp dụng compat shim trong Sandbox: {_shim_e}")

        # Chuẩn bị feature columns (loại bỏ metadata/label columns)
        EXCLUDE_COLS = {"date", "number", "is_hit", "label", "target",
                        "match2_hit", "top2_hit", "combo2_hit", "combo3_hit",
                        "match3_hit", "is_top_2", "is_top_3"}
        if selected_features:
            feature_cols = [
                c for c in selected_features
                if c in df.columns and not (is_ranking_mode and c in date_constant_cols)
            ]
        else:
            feature_cols = [
                c for c in df.columns
                if c not in EXCLUDE_COLS and not (is_ranking_mode and c in date_constant_cols)
            ]

        from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
        raw_thr = (
            best_gene.get("thr_pct")
            or gd.get("thr_pct")
            or gd.get("threshold_pct")
            or 95.0
        )
        thr_pct = float(resolve_effective_thr_pct(raw_thr, stream))

        # Sanity Guard: Combo stream thr_pct < 80 nghĩa là chọn quá nhiều số (> 190 cặp/ngày)
        if is_combo and thr_pct < 80.0:
            logger.warning(
                f"[SANITY-GUARD] Sandbox: thr_pct={thr_pct}% bất thường cho combo stream {stream} (< 80%). "
                f"Tự động fallback 95.0% để tránh bùng nổ số lượng cặp Allocate."
            )
            thr_pct = 95.0

        gate_mode = str(gd.get("gate_mode") or best_gene.get("gate_mode") or "daily_z").strip().lower()
        _default_axis_sb = "off" if gate_mode == "rolling_2gate" else "legacy_d0_d1"
        regime_gate_axis = str(
            gd.get("regime_gate_axis")
            or best_gene.get("regime_gate_axis")
            or _default_axis_sb
        ).strip().lower()
        gap_threshold = gd.get("gap_threshold", best_gene.get("gap_threshold", 0.0))
        regime_entropy_threshold = gd.get("regime_entropy_threshold", best_gene.get("regime_entropy_threshold"))
        regime_shift_threshold = gd.get("regime_shift_threshold", best_gene.get("regime_shift_threshold"))
        regime_spectral_flatness_threshold = gd.get("regime_spectral_flatness_threshold", best_gene.get("regime_spectral_flatness_threshold"))
        regime_kurtosis_threshold = gd.get("regime_kurtosis_threshold", best_gene.get("regime_kurtosis_threshold"))
        codebook_ood_threshold = gd.get("codebook_ood_threshold", best_gene.get("codebook_ood_threshold"))
        element_router = getattr(booster, "_element_router", None)
        regime_codebook = getattr(booster, "_regime_codebook", None)
        element_ctx_map = {}
        if element_router is not None and getattr(element_router, "router_mode", "off") != "off" and df is not None and not df.empty:
            try:
                from src.strategy.trainers.m2_element_router import (
                    extract_daily_element_context,
                    load_daily_astro_records,
                )
                dvecs = {}
                for dr in draws_data:
                    d10 = str(dr.get("date", ""))[:10]
                    vec = np.zeros(100, dtype=np.int32)
                    for nm in (dr.get("numbers") or []):
                        try:
                            n_i = int(nm) % 100
                            vec[n_i] += 1
                        except Exception:
                            pass
                    dvecs[d10] = vec
                _unique_days = sorted(df["date"].astype(str).str.slice(0, 10).unique())
                _region_hint = str((gene_data or {}).get("region", "MB") or "MB")
                astro_stub = load_daily_astro_records(_unique_days, region=_region_hint)
                ctx_df = extract_daily_element_context(astro_stub, dvecs, regime_df=df)
                if ctx_df is not None and not ctx_df.empty:
                    element_ctx_map = {str(r["date"])[:10]: dict(r) for _, r in ctx_df.iterrows()}
            except Exception:
                element_ctx_map = {}

        gate_cfg_l1 = {
            "gate_mode": "none" if gate_mode == "rolling_2gate" else gate_mode,
            "regime_gate_axis": regime_gate_axis,
            "gap_threshold": gap_threshold,
            "regime_entropy_threshold": regime_entropy_threshold,
            "regime_shift_threshold": regime_shift_threshold,
            "regime_spectral_flatness_threshold": regime_spectral_flatness_threshold,
            "regime_kurtosis_threshold": regime_kurtosis_threshold,
            "codebook_ood_threshold": codebook_ood_threshold,
        }
        _rg_gate = None
        _rg_cfg = None
        _rg_in_mem_hist: List[Dict[str, Any]] = []
        if gate_mode == "rolling_2gate":
            from src.strategy.rolling_confidence_gate import (
                CausalRollingConfidenceGate,
                resolve_rolling_gate_config,
            )
            _rg_gate = CausalRollingConfidenceGate()
            _rg_cfg = resolve_rolling_gate_config(gd)
            _rg_in_mem_hist = [
                {
                    "date": str(r.get("date", ""))[:10],
                    "p1": float(r.get("p1", 0.0)),
                    "raw_gap12": float(r.get("raw_gap12", 0.0)),
                }
                for r in (warmup_history or [])
                if r.get("date")
            ]

        total_trades = 0
        total_hits = 0
        binary_hits = 0
        total_pnl_k = 0.0
        total_wagered_k = 0.0
        peak_pnl_k = 0.0
        max_dd_k = 0.0
        cum_pnl_k = 0.0
        days_with_action = 0
        day_pnl_log = []
        trade_tickets = []

        schema_drift_reason = None
        max_observed_proba = 0.0
        p_abs_blocked_days = 0
        z_margin_blocked_days = 0
        l1_gate_blocked_days = {}
        dates_in_df = sorted(df["date"].unique()) if "date" in df.columns else []

        for date_str in dates_in_df:
            draw = draw_map.get(str(date_str))
            if draw is None:
                continue

            day_df = df[df["date"] == date_str].copy()
            if day_df.empty:
                continue

            # Giữ lại cột number để map sau khi predict
            numbers_series = day_df.get("number", None)

            # Chuẩn bị DMatrix khớp hoàn hảo với feature_names / selected_features của Model (kèm Schema Drift Guard)
            final_cols = []
            target_feats = raw_b_feats if (isinstance(raw_b_feats, (list, tuple)) and len(raw_b_feats) > 0) else (
                [c for c in selected_features if not (is_ranking_mode and c in date_constant_cols)]
                if selected_features
                else None
            )
            if isinstance(target_feats, (list, tuple)) and len(target_feats) > 0:
                missing_cnt = 0
                for col in target_feats:
                    if col in day_df.columns:
                        col_series = pd.to_numeric(day_df[col], errors='coerce').fillna(0.0)
                        final_cols.append(col_series.astype(float))
                    else:
                        missing_cnt += 1
                        final_cols.append(pd.Series(0.0, index=day_df.index, name=col, dtype=float))
                missing_ratio = missing_cnt / max(len(target_feats), 1)
                if missing_ratio > 0.25:
                    schema_drift_reason = f"SCHEMA_DRIFT_MISSING_{missing_ratio:.0%}"
                    logger.error(f"[SCHEMA-GUARD] Aborting sandbox backtest ({schema_drift_reason}) for stream={stream}")
                    return {
                        "trades": 0,
                        "hits": 0,
                        "pnl_kvnd": 0.0,
                        "pnl_vnd": 0.0,
                        "win_rate": 0.0,
                        "max_drawdown_kvnd": 0.0,
                        "max_drawdown_vnd": 0.0,
                        "total_wagered_kvnd": 0.0,
                        "total_wagered_vnd": 0.0,
                        "days_with_action": 0,
                        "inference_mode": "SCHEMA_DRIFT_ABORTED",
                        "schema_drift_reason": schema_drift_reason,
                        "feature_schema_version": feature_schema_version,
                        "z_margin_blocked_days": z_margin_blocked_days,
                        "trade_log": [],
                    }
                X_day = pd.concat(final_cols, axis=1) if final_cols else pd.DataFrame(index=day_df.index)
            else:
                X_day = day_df[feature_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0).astype(float) if feature_cols else pd.DataFrame(index=day_df.index)

            if X_day.empty or X_day.shape[1] == 0:
                continue

            # Align rolling_2gate input dtype with LIVE run_m1_m2_inference float32 downcast (Đồng bộ float32 với LIVE cho rolling_2gate)
            if gate_mode == "rolling_2gate" and not X_day.empty:
                _f64_sb = X_day.select_dtypes(include=["float64"]).columns
                if len(_f64_sb) > 0:
                    X_day = X_day.copy()
                    X_day[_f64_sb] = X_day[_f64_sb].astype("float32")

            try:
                if hasattr(booster, "set_predict_context"):
                    if numbers_series is not None:
                        numbers_arr = numbers_series.reset_index(drop=True).values
                    else:
                        numbers_arr = day_df.index.values
                    booster.set_predict_context(numbers_arr)

                raw_for_gate = None
                if hasattr(booster, "predict_raw"):
                    raw_for_gate = np.asarray(booster.predict_raw(X_day), dtype=np.float64)
                if hasattr(booster, "predict_proba"):
                    raw_scores = booster.predict_proba(X_day)
                else:
                    dmatrix = xgb.DMatrix(X_day)
                    raw_scores = booster.predict(dmatrix)  # shape (n_rows,) hoặc (n_rows, n_classes)
            except Exception as e:
                logger.debug(f"[INFERENCE] predict lỗi ngày {date_str}: {e}")
                continue

            # Với binary classifier: raw_scores là prob class=1
            if raw_scores.ndim == 2:
                proba = raw_scores[:, 1]
            else:
                proba = raw_scores
            if raw_for_gate is None:
                raw_for_gate = np.asarray(proba, dtype=np.float64)

            # Degenerate constant probability guard (Chặn lỗi toàn bộ 100 số cùng xác suất -> chọn cả 100 số)
            if len(proba) > 1 and float(np.std(proba)) < 1e-9:
                schema_drift_reason = schema_drift_reason or "CONSTANT_PROBA_DEGENERATE"
                logger.warning(f"[SCHEMA-GUARD] Degenerate constant probabilities on {date_str} for stream={stream} -> skipping day")
                continue

            if numbers_series is not None:
                numbers_arr = numbers_series.reset_index(drop=True).values
            else:
                numbers_arr = day_df.index.values

            day_max_p = float(np.max(proba)) if len(proba) > 0 else 0.0
            if day_max_p > max_observed_proba:
                max_observed_proba = day_max_p

            from src.strategy.trainers.base_stream_trainer import (
                _select_daily_mask_by_thr_pct,
                evaluate_l1_selective_regime_gate,
            )
            scores_for_select = proba
            day_stake_mult = 1.0
            day_tier = ""
            if gate_mode in ("raw_gap12", "none", "rolling_2gate"):
                reg_d0 = float(pd.to_numeric(day_df["regime_dim_0"], errors="coerce").iloc[0]) if "regime_dim_0" in day_df.columns else None
                reg_d1 = float(pd.to_numeric(day_df["regime_dim_1"], errors="coerce").iloc[0]) if "regime_dim_1" in day_df.columns else None
                reg_d3 = float(pd.to_numeric(day_df["regime_dim_3"], errors="coerce").iloc[0]) if "regime_dim_3" in day_df.columns else None
                reg_d7 = float(pd.to_numeric(day_df["regime_dim_7"], errors="coerce").iloc[0]) if "regime_dim_7" in day_df.columns else None
                reg_d9 = float(pd.to_numeric(day_df["regime_dim_9"], errors="coerce").iloc[0]) if "regime_dim_9" in day_df.columns else None
                cb_dist = None
                if regime_codebook is not None and hasattr(regime_codebook, "transform_distance") and day_df is not None and len(day_df) > 0:
                    try:
                        dists = regime_codebook.transform_distance(day_df.iloc[:1])
                        if len(dists) > 0 and np.isfinite(float(dists[0])):
                            cb_dist = float(dists[0])
                    except Exception:
                        cb_dist = None
                gate_res = evaluate_l1_selective_regime_gate(
                    raw_scores=raw_for_gate,
                    gate_cfg=gate_cfg_l1,
                    regime_dim_0=reg_d0,
                    regime_dim_1=reg_d1,
                    regime_dim_3=reg_d3,
                    regime_dim_7=reg_d7,
                    regime_dim_9=reg_d9,
                    cb_min_dist=cb_dist,
                    element_router=element_router,
                    element_ctx_row=element_ctx_map.get(str(date_str)[:10]),
                    numbers_arr=numbers_arr,
                )
                if not gate_res.get("allowed", True):
                    r_key = str(gate_res.get("reason", "L1_GATE_BLOCKED"))
                    l1_gate_blocked_days[r_key] = l1_gate_blocked_days.get(r_key, 0) + 1
                    continue
                if element_router is not None and getattr(element_router, "router_mode", "off") in ("soft_boost", "hard_filter"):
                    scores_for_select = gate_res.get("scores", proba)
                if gate_mode == "rolling_2gate" and _rg_gate is not None:
                    if element_router is not None and getattr(element_router, "router_mode", "off") in ("soft_boost", "hard_filter"):
                        _rg_day_scores = np.asarray(gate_res.get("scores", raw_for_gate), dtype=np.float64)
                    else:
                        _rg_day_scores = raw_for_gate if hasattr(booster, "predict_raw") else proba
                    _rg_res = _rg_gate.evaluate(
                        infer_date=str(date_str)[:10],
                        preds_arr=_rg_day_scores,
                        cfg=_rg_cfg,
                        history=_rg_in_mem_hist,
                        auto_upsert=False,
                    )
                    # Append today's observation AFTER evaluate() so future days see it without leakage
                    _rg_in_mem_hist.append({
                        "date": str(date_str)[:10],
                        "p1": float(_rg_res["p1"]),
                        "raw_gap12": float(_rg_res["raw_gap12"]),
                    })
                    if not _rg_res.get("allowed", False):
                        r_key = str(_rg_res.get("reason", "ROLLING_2GATE_BLOCKED"))
                        l1_gate_blocked_days[r_key] = l1_gate_blocked_days.get(r_key, 0) + 1
                        continue
                    day_stake_mult = float(_rg_res.get("stake_multiplier", 1.0))
                    day_tier = str(_rg_res.get("tier", ""))
            else:
                # BUG-R4 FIX: Kiểm tra Confidence Gate (max_p >= p_abs) nhất quán 100% với Production Confidence Gate
                if p_abs and p_abs > 0.0:
                    if day_max_p < p_abs:
                        p_abs_blocked_days += 1
                        continue

                # Selective Abstention Gate (min_daily_z_margin)
                if min_daily_z_margin > 0.0 and len(proba) > 0:
                    daily_z = float((np.max(proba) - np.median(proba)) / (np.std(proba) + 1e-9))
                    if daily_z < min_daily_z_margin:
                        z_margin_blocked_days += 1
                        continue

            if numbers_series is not None:
                numbers_arr = numbers_series.reset_index(drop=True).values
            else:
                numbers_arr = day_df.index.values

            # Lấy các số có xác suất >= ngưỡng phân vị thr_pct do Gene quy định (nhất quán 100% với Trainer qua _select_daily_mask_by_thr_pct)
            if gate_mode == "rolling_2gate" and float(thr_pct) >= 99.0 and len(scores_for_select) > 0:
                _pairs = [
                    (i, float(scores_for_select[i]), f"{int(numbers_arr[i]):02d}")
                    for i in range(len(scores_for_select))
                    if i < len(numbers_arr) and numbers_arr[i] is not None
                ]
                _pairs.sort(key=lambda t: (-t[1], t[2]))
                selected_numbers = [_pairs[0][2]] if _pairs else []
            else:
                _sel_mask, day_th = _select_daily_mask_by_thr_pct(scores_for_select, thr_pct, min_z_margin=0.0)
                selected_numbers = []
                for idx in np.flatnonzero(_sel_mask):
                    num = numbers_arr[idx] if idx < len(numbers_arr) else None
                    if num is not None:
                        selected_numbers.append(f"{int(num):02d}")

            if not selected_numbers:
                continue

            days_with_action += 1
            hit_numbers = set(draw["numbers"])
            special_2d = draw.get("special_2d", "")

            if is_combo:
                # Combo: đặt tổ hợp C(n, legs)
                combos = list(itertools.combinations(selected_numbers, n_combo_legs))
                if not combos:
                    continue
                day_bets = len(combos)
                day_cost_k = day_bets * cost
                day_hits = 0
                for combo in combos:
                    # Combo Hit nếu tất cả số trong combo nằm trong hit_numbers
                    hit = all(n in hit_numbers for n in combo)
                    if hit:
                        day_hits += 1
                    t_cost_vnd = cost * _K_VND_TO_VND
                    t_payout_vnd = (payout * _K_VND_TO_VND) if hit else 0.0
                    t_pnl_vnd = t_payout_vnd - t_cost_vnd
                    c_probs = []
                    for n in combo:
                        try:
                            n_idx = np.where(numbers_arr == int(n))[0]
                            if len(n_idx) > 0:
                                c_probs.append(float(proba[n_idx[0]]))
                        except Exception:
                            pass
                    combo_p = round(float(np.mean(c_probs)), 4) if c_probs else 0.5
                    trade_tickets.append({
                        "date": date_str,
                        "pair": list(combo),
                        "proba": combo_p,
                        "hit": hit,
                        "cost_vnd": t_cost_vnd,
                        "payout_vnd": t_payout_vnd,
                        "pnl_vnd": t_pnl_vnd,
                    })

                day_payout_k = day_hits * payout
                day_pnl_k = day_payout_k - day_cost_k
                day_binary_hits = day_hits

            elif is_top:
                # Top: đặt từng số, Hit nếu số nằm trong 2 (hoặc 3) số đầu
                day_bets = len(selected_numbers)
                day_cost_k = day_bets * cost
                day_hits = 0
                for n_str in selected_numbers:
                    if "top2" in stream.lower():
                        hit = (n_str == special_2d)
                    elif "top3" in stream.lower():
                        special_3d = str(draw.get("special_prize", "") or "")[-3:]
                        hit = (n_str == special_3d)
                    else:
                        hit = (n_str in hit_numbers)
                    if hit:
                        day_hits += 1
                    t_cost_vnd = cost * _K_VND_TO_VND
                    t_payout_vnd = (payout * _K_VND_TO_VND) if hit else 0.0
                    t_pnl_vnd = t_payout_vnd - t_cost_vnd
                    p_val = 0.5
                    try:
                        n_idx = np.where(numbers_arr == int(n_str))[0]
                        if len(n_idx) > 0:
                            p_val = float(proba[n_idx[0]])
                    except Exception:
                        pass
                    trade_tickets.append({
                        "date": date_str,
                        "pair": [n_str],
                        "proba": round(p_val, 4),
                        "hit": hit,
                        "cost_vnd": t_cost_vnd,
                        "payout_vnd": t_payout_vnd,
                        "pnl_vnd": t_pnl_vnd,
                    })
                day_payout_k = day_hits * payout
                day_pnl_k = day_payout_k - day_cost_k
                day_binary_hits = day_hits

            else:
                # Match2: đặt từng số, chấm multi-hit theo số lần xuất hiện trong bộ kết quả (F1-04 + Sprint 63 US-632)
                _raw_pc = draw.get("prize_counts")
                if isinstance(_raw_pc, dict) and _raw_pc:
                    _hit_counts_map = Counter({str(k).strip().zfill(2): int(v) for k, v in _raw_pc.items() if str(k).strip()})
                    _draw_nums_list = []
                    for _k, _cnt in _hit_counts_map.items():
                        _draw_nums_list.extend([_k] * max(0, int(_cnt)))
                else:
                    _draw_nums_list = [str(x).strip().zfill(2) for x in (draw.get("numbers") or []) if str(x).strip()]
                    _hit_counts_map = Counter(_draw_nums_list)
                eff_cost = float(cost) * float(day_stake_mult)
                eff_payout = float(payout) * float(day_stake_mult)
                _m2_settle = settle_match2_day(selected_numbers, _draw_nums_list, eff_payout, eff_cost)
                day_bets = int(_m2_settle["bets"])
                day_cost_k = float(_m2_settle["cost"])
                day_hits = int(_m2_settle["hits"])
                day_binary_hits = 0
                for n_str in selected_numbers:
                    _n_norm = str(n_str).strip().zfill(2)
                    n_hits = int(_hit_counts_map.get(_n_norm, 0))
                    hit = n_hits > 0
                    if hit:
                        day_binary_hits += 1
                    t_cost_vnd = eff_cost * _K_VND_TO_VND
                    t_payout_vnd = float(n_hits * eff_payout * _K_VND_TO_VND)
                    t_pnl_vnd = t_payout_vnd - t_cost_vnd
                    p_val = 0.5
                    try:
                        n_idx = np.where(numbers_arr == int(n_str))[0]
                        if len(n_idx) > 0:
                            p_val = float(proba[n_idx[0]])
                    except Exception:
                        pass
                    _tk = {
                        "date": date_str,
                        "pair": [n_str],
                        "proba": round(p_val, 4),
                        "hit": hit,
                        "raw_hit_count": n_hits,
                        "cost_vnd": t_cost_vnd,
                        "payout_vnd": t_payout_vnd,
                        "pnl_vnd": t_pnl_vnd,
                    }
                    if gate_mode == "rolling_2gate":
                        _tk["tier"] = day_tier
                        _tk["stake_multiplier"] = day_stake_mult
                    trade_tickets.append(_tk)
                day_payout_k = float(_m2_settle["payout"])
                day_pnl_k = float(_m2_settle["net_pnl"])

            total_trades += day_bets
            total_hits += day_hits
            binary_hits += day_binary_hits
            total_wagered_k += day_cost_k
            total_pnl_k += day_pnl_k
            cum_pnl_k += day_pnl_k

            if cum_pnl_k > peak_pnl_k:
                peak_pnl_k = cum_pnl_k
            dd = peak_pnl_k - cum_pnl_k
            if dd > max_dd_k:
                max_dd_k = dd

            day_pnl_log.append({
                "date": date_str,
                "bets": day_bets,
                "hits": day_hits,
                "binary_hits": day_binary_hits,
                "cost_k": day_cost_k,
                "pnl_k": day_pnl_k,
            })

        win_rate = round(binary_hits / max(total_trades, 1) * 100.0, 2)
        multi_hit_rate_pct = round(total_hits / max(total_trades, 1) * 100.0, 2)

        stale_p_abs_blocked = bool(
            total_trades == 0
            and p_abs
            and p_abs > 0.0
            and max_observed_proba > 0.0
            and p_abs > max_observed_proba
        )

        return {
            "trades": total_trades,
            "hits": total_hits,
            "binary_hits": int(binary_hits),
            "win_rate_binary": win_rate,
            "total_nhay": int(total_hits),
            "nhay_rate": multi_hit_rate_pct,
            "pnl_kvnd": round(total_pnl_k, 4),            # k VND (đơn vị nội bộ)
            "pnl_vnd": round(total_pnl_k * _K_VND_TO_VND, 0),   # VNĐ thực (để hiển thị)
            "win_rate": win_rate,
            "multi_hit_rate_pct": multi_hit_rate_pct,
            "max_drawdown_kvnd": round(max_dd_k, 4),
            "max_drawdown_vnd": round(max_dd_k * _K_VND_TO_VND, 0),
            "total_wagered_kvnd": round(total_wagered_k, 4),
            "total_wagered_vnd": round(total_wagered_k * _K_VND_TO_VND, 0),
            "days_with_action": days_with_action,
            "day_pnl_log": day_pnl_log,
            "inference_mode": "REAL_XGBOOST",
            "schema_drift_reason": schema_drift_reason,
            "stale_p_abs_blocked": stale_p_abs_blocked,
            "max_observed_proba": round(max_observed_proba, 4),
            "p_abs_blocked_days": p_abs_blocked_days,
            "z_margin_blocked_days": z_margin_blocked_days,
            "min_daily_z_margin": min_daily_z_margin,
            "feature_schema_version": feature_schema_version,
            "objective_mode": objective_mode,
            "trade_log": trade_tickets,
        }

    def _run_synthetic_fallback(
        self,
        lab_win_rate: float,
        lab_trades: int,
        n_days_active: int,
        days: int,
        cost: float,
        payout: float,
        stream: str,
    ) -> Dict[str, Any]:
        """
        Synthetic Fallback: Tính PnL dựa trên Gene metrics khi không thể load model.
        CẢNH BÁO: Đây chỉ là ước tính số học, KHÔNG phải kết quả inference thực.
        Kết quả trả về có nhãn 'inference_mode': 'SYNTHETIC_FALLBACK'.
        """
        simulated_trades = max(int(lab_trades * (n_days_active / max(days, 1))), 1) if lab_trades > 0 else n_days_active
        simulated_win_rate = lab_win_rate if lab_win_rate > 0 else 24.0
        simulated_hits = int(simulated_trades * (simulated_win_rate / 100.0))

        is_combo = "combo" in stream.lower()
        if is_combo:
            possible_combos = max(simulated_trades, 1)
            total_wagered_k = possible_combos * cost
            total_payout_k = simulated_hits * payout
        else:
            total_wagered_k = simulated_trades * cost
            total_payout_k = simulated_hits * payout

        sim_pnl_k = round(total_payout_k - total_wagered_k, 4)
        max_dd_k = round(max(total_wagered_k * 0.35, abs(sim_pnl_k) * 0.5), 4)

        return {
            "trades": simulated_trades,
            "hits": simulated_hits,
            "pnl_kvnd": sim_pnl_k,
            "pnl_vnd": round(sim_pnl_k * _K_VND_TO_VND, 0),
            "win_rate": round(simulated_hits / max(simulated_trades, 1) * 100.0, 2),
            "max_drawdown_kvnd": max_dd_k,
            "max_drawdown_vnd": round(max_dd_k * _K_VND_TO_VND, 0),
            "total_wagered_kvnd": round(total_wagered_k, 4),
            "total_wagered_vnd": round(total_wagered_k * _K_VND_TO_VND, 0),
            "days_with_action": simulated_trades,
            "inference_mode": "SYNTHETIC_FALLBACK",
        }

    # ------------------------------------------------------------------
    # SECTION 4: MISC HELPERS
    # ------------------------------------------------------------------

    def check_horizon_alignment(
        self,
        model_name: str,
        days: int = 90,
        holdout_daily_pnls: Optional[List[float]] = None,
        sandbox_daily_pnls: Optional[List[float]] = None,
        confidence: float = 0.95,
        random_seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        HN3 & H2 FIX (AC-01 / T1.1 / T1.4): Bootstrap 95% Confidence Interval.
        - Nhận sandbox_daily_pnls tường minh hoặc fallback sang get_daily_pnl_series().
        - Nếu một trong 2 vế rỗng: Trả về status='NOT_EVALUABLE', within_ci=False.
        - Hỗ trợ random_seed cho kiểm thử tất định (deterministic).
        """
        import numpy as np
        from src.mlops.signal_replay import get_daily_pnl_series

        if sandbox_daily_pnls is None:
            series = get_daily_pnl_series(model_name, days=days, db_path=self.db_path)
            sandbox_daily_pnls = [float(r["pnl"]) for r in series]

        if not sandbox_daily_pnls or not holdout_daily_pnls or len(sandbox_daily_pnls) == 0 or len(holdout_daily_pnls) == 0:
            return {
                "status": "NOT_EVALUABLE",
                "evaluable": False,
                "within_ci": False,
                "reason": "INSUFFICIENT_SAMPLE_DAYS",
                "ci_lower": 0.0,
                "ci_upper": 0.0,
                "sandbox_mean": float(np.mean(sandbox_daily_pnls)) if sandbox_daily_pnls else 0.0,
                "n_sandbox_days": len(sandbox_daily_pnls) if sandbox_daily_pnls else 0,
                "n_holdout_days": len(holdout_daily_pnls) if holdout_daily_pnls else 0,
            }

        rng = np.random.default_rng(random_seed) if random_seed is not None else np.random.default_rng()
        sample_size = min(len(holdout_daily_pnls), days)
        holdout_arr = np.array(holdout_daily_pnls, dtype=float)

        boot_means = [
            float(np.mean(rng.choice(holdout_arr, size=sample_size, replace=True)))
            for _ in range(2000)
        ]
        alpha = (1.0 - confidence) / 2.0 * 100.0
        lower = float(np.percentile(boot_means, alpha))
        upper = float(np.percentile(boot_means, 100.0 - alpha))
        sandbox_mean = float(np.mean(sandbox_daily_pnls))
        within = bool(lower <= sandbox_mean <= upper)

        return {
            "status": "PASS" if within else "FAIL",
            "evaluable": True,
            "within_ci": within,
            "ci_lower": lower,
            "ci_upper": upper,
            "sandbox_mean": sandbox_mean,
            "n_sandbox_days": len(sandbox_daily_pnls),
            "n_holdout_days": len(holdout_daily_pnls),
        }

    def _check_daily_breadth(self, trades_count: int, stream: str, max_centers: int = 1) -> List[str]:
        """Kiểm tra độ rộng lệnh và cảnh báo nếu phát sinh cào dàn quá mức."""
        warnings = []
        if ("top3" in stream.lower() or "center_top3" in stream.lower()) and max_centers > 2:
            warnings.append("TURNOVER_DRAG_WARNING: Top 3 bao quá 2 chữ số tâm mỗi đuôi")
        if trades_count > 20:
            warnings.append(f"EXCESSIVE_BREADTH_DRAG: Phát sinh {trades_count} vị thế trong ngày")
        return warnings

    def _run_allocator_portfolio_simulation(
        self,
        gene_data: Dict[str, Any],
        recent_draws: List[Dict[str, Any]],
        days: int = 90
    ) -> Dict[str, Any]:
        """
        Task 55.3 (C1/M2): Portfolio Simulation thực tế cho A_Allocator.
        Mô phỏng chuỗi 90 ngày với PolicyGene, tính toán Drawdown và PnL thực tế
        qua compute_final_stake_fraction() và DynamicLeveragePolicy.
        """
        from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2, PolicyGene
        from src.strategy.dynamic_leverage_policy import compute_final_stake_fraction, MAX_EFFECTIVE_EXPOSURE

        trainer = AllocatorTrainerV2(bankroll_vnd=self.bankroll_vnd)
        
        # PolicyGene từ gene_data (ưu tiên best_gene / gene trước root fallback)
        _ag = gene_data.get("best_gene") or gene_data.get("gene") or {}
        if not isinstance(_ag, dict):
            _ag = {}
        gene = PolicyGene(
            threshold_pct=int(_ag.get("threshold_pct", _ag.get("thr_pct", gene_data.get("threshold_pct", gene_data.get("thr_pct", 45))))),
            base_kelly_fraction=float(_ag.get("base_kelly_fraction", _ag.get("kelly_fraction", gene_data.get("base_kelly_fraction", gene_data.get("kelly_fraction", 0.05))))),
            leverage_cap=float(_ag.get("leverage_cap", gene_data.get("leverage_cap", 1.5))),
            divergence_gate=float(_ag.get("divergence_gate", gene_data.get("divergence_gate", 0.35))),
            regime_gate=float(_ag.get("regime_gate", gene_data.get("regime_gate", 0.50))),
            synergy_boost_weight=float(_ag.get("synergy_boost_weight", gene_data.get("synergy_boost_weight", 0.15))),
            anti_sniper_gate=float(_ag.get("anti_sniper_gate", gene_data.get("anti_sniper_gate", 0.30))),
        )

        draw_map = {}
        for d in recent_draws:
            d_str = str(d.get("date"))
            sp = str(d.get("special_prize", "") or "")
            top2_str = sp[-2:] if len(sp) >= 2 else str(d.get("special_2d", "") or "")
            top3_str = sp[-3:] if len(sp) >= 3 else ""
            top2_num = int(top2_str) if top2_str.isdigit() else None
            
            m2_list = []
            all_p = d.get("all_prizes", [])
            if isinstance(all_p, str):
                try:
                    all_p = json.loads(all_p)
                except Exception:
                    all_p = []
            if isinstance(all_p, dict):
                for p_key in ["DB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]:
                    for p_val in all_p.get(p_key, []):
                        p_s = str(p_val).strip()
                        if len(p_s) >= 2 and p_s[-2:].isdigit():
                            m2_list.append(int(p_s[-2:]))
            elif isinstance(all_p, list):
                for p_val in all_p:
                    p_s = str(p_val).strip()
                    if len(p_s) >= 2 and p_s[-2:].isdigit():
                        m2_list.append(int(p_s[-2:]))

            # Fallback nếu all_prizes rỗng: lấy từ d["numbers"] (list số 2d đã parse)
            if not m2_list and d.get("numbers"):
                for n_val in d["numbers"]:
                    if str(n_val).isdigit():
                        m2_list.append(int(n_val))

            if not m2_list and top2_num is not None:
                m2_list.append(top2_num)

            draw_map[d_str] = {
                "top2": top2_num,
                "top3": top3_str,
                "match2_list": m2_list
            }

        eval_dates = [str(d.get("date")) for d in recent_draws if str(d.get("date"))]
        preds_cache = trainer._build_real_preds_cache(
            eval_dates=eval_dates,
            active_dates=eval_dates,
            draw_map=draw_map,
            vault_cutoff="9999-12-31"
        )

        total_trades = 0
        total_hits = 0
        total_cost = 0.0
        daily_pnls = []
        days_with_action = 0
        allocator_tickets = []

        bankroll = float(self.bankroll_vnd)
        peak = bankroll
        curr = bankroll
        max_dd_vnd = 0.0

        for d_str in eval_dates:
            preds = preds_cache.get(d_str, {})
            actual = draw_map.get(d_str, {})
            
            # Tính drawdown hiện tại để truyền vào Circuit Breaker của Kelly
            curr_dd_pct = (peak - curr) / peak if peak > 0 else 0.0
            
            # Gọi compute_final_stake_fraction để tính hệ số phơi nhiễm theo drawdown
            stake_frac = compute_final_stake_fraction(
                base_kelly_fraction=gene.base_kelly_fraction,
                leverage_multiplier=min(gene.leverage_cap, 2.0),
                trading_stance=1.0,
                recent_drawdown_pct=curr_dd_pct
            )

            res = trainer.simulate_single_day(
                date=d_str,
                model_predictions=preds,
                actual_draw=actual,
                gene=gene,
                bankroll_vnd=bankroll,
                recent_drawdown_pct=curr_dd_pct,
                stake_frac=stake_frac,
            )

            pnl = float(res.get("realized_pnl", 0.0))
            cost = float(res.get("portfolio_cost", 0.0))
            daily_pnls.append(pnl)
            total_cost += cost

            if cost > 0:
                days_with_action += 1
                total_trades += 1
                if pnl > 0:
                    total_hits += 1
                allocator_tickets.append({
                    "date": d_str,
                    "pair": ["portfolio"],
                    "proba": 1.0,
                    "hit": bool(pnl > 0),
                    "cost_vnd": cost,
                    "payout_vnd": cost + pnl,
                    "pnl_vnd": pnl,
                })

            curr += pnl
            if curr > peak:
                peak = curr
            dd = peak - curr
            if dd > max_dd_vnd:
                max_dd_vnd = dd

        total_pnl_vnd = sum(daily_pnls)
        total_pnl_k = total_pnl_vnd / 1000.0
        max_dd_k = max_dd_vnd / 1000.0
        total_wagered_k = total_cost / 1000.0
        wr = round((total_hits / max(total_trades, 1)) * 100.0, 2)

        return {
            "trades": total_trades,
            "hits": total_hits,
            "pnl_kvnd": round(total_pnl_k, 4),
            "pnl_vnd": round(total_pnl_vnd, 0),
            "win_rate": wr,
            "max_drawdown_kvnd": round(max_dd_k, 4),
            "max_drawdown_vnd": round(max_dd_vnd, 0),
            "total_wagered_kvnd": round(total_wagered_k, 4),
            "total_wagered_vnd": round(total_cost, 0),
            "days_with_action": days_with_action,
            "inference_mode": "PORTFOLIO_ALLOCATOR",
            "simulation_source": "portfolio_simulation_v2",
            "trade_log": allocator_tickets,
        }

    def _run_combo_meta_backtest(
        self,
        booster,
        module_name: str,
        region: str,
        recent_draws: List[Dict[str, Any]],
        cost: float,
        payout: float,
        gene_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """F2-01: Thực thi sandbox 90d native cho mô hình ComboMeta 8-feature trên dữ liệu cặp thực."""
        import numpy as np
        import pandas as pd
        import xgboost as xgb
        from src.strategy.combo_feature_engineer import ComboFeatureEngineer
        from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl

        window_start = str(recent_draws[0].get("date", ""))[:10] if recent_draws else None
        window_end = str(recent_draws[-1].get("date", ""))[:10] if recent_draws else None

        cb2_df = ComboFeatureEngineer(region=region).build_cb2_dataset(
            module_name=module_name,
            start_date=window_start,
            end_date=window_end,
        )
        valid_dates = {str(d.get("date", ""))[:10] for d in recent_draws if d.get("date")}
        if cb2_df is not None and not cb2_df.empty and valid_dates and "date" in cb2_df.columns:
            cb2_df = cb2_df[cb2_df["date"].astype(str).str[:10].isin(valid_dates)].copy()
        if cb2_df is None or cb2_df.empty:
            return {
                "trades": 0,
                "hits": 0,
                "pnl_kvnd": 0.0,
                "pnl_vnd": 0.0,
                "win_rate": 0.0,
                "max_drawdown_kvnd": 0.0,
                "max_drawdown_vnd": 0.0,
                "total_wagered_kvnd": 0.0,
                "total_wagered_vnd": 0.0,
                "days_with_action": 0,
                "inference_mode": "REAL_XGBOOST_COMBO_META",
                "simulation_source": "combo_meta_native_v1",
                "trade_log": [],
            }

        default_feats = [
            "mean_score_a", "mean_score_b", "mean_pair", "min_pair",
            "max_pair", "co_occur_30d", "sum_mod_10", "is_double_head",
        ]
        booster_feats = getattr(booster, "feature_names", None)
        feat_cols = list(booster_feats) if booster_feats else [c for c in default_feats if c in cb2_df.columns]
        X_cb = cb2_df.reindex(columns=feat_cols, fill_value=0.0).apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
        preds = np.asarray(booster.predict(xgb.DMatrix(X_cb)), dtype=float).ravel()

        top_k = max(1, int(gene_data.get("n_combos_target") or gene_data.get("top_k") or 2))
        pair_indices = list(zip(cb2_df["num_a"].values, cb2_df["num_b"].values))
        res = evaluate_combo_pnl(
            val_preds=preds,
            pair_labels=cb2_df["cb2_won"].values.astype(int),
            val_dates=cb2_df["date"].values,
            pair_indices=pair_indices,
            top_k=top_k,
            cost_per_ticket=float(cost),
            win_payout=float(payout),
        )

        curr_k = 0.0
        peak_k = 0.0
        max_dd_k = 0.0
        for _, dpnl in sorted(res.get("daily_pnl", {}).items()):
            curr_k += float(dpnl)
            if curr_k > peak_k:
                peak_k = curr_k
            dd_k = peak_k - curr_k
            if dd_k > max_dd_k:
                max_dd_k = dd_k

        trade_log = []
        active_dates = set()
        for t in res.get("trades", []):
            is_hit = bool(t.get("hit"))
            c_vnd = round(float(cost) * _K_VND_TO_VND, 0)
            p_vnd = round(float(payout) * _K_VND_TO_VND, 0) if is_hit else 0.0
            pnl_vnd_item = round(float(t.get("pnl", 0.0)) * _K_VND_TO_VND, 0)
            if t.get("date"):
                active_dates.add(str(t.get("date")))
            trade_log.append({
                "date": t.get("date"),
                "pair": t.get("pair"),
                "proba": float(t.get("proba", 0.0)),
                "hit": is_hit,
                "cost_vnd": c_vnd,
                "payout_vnd": p_vnd,
                "pnl_vnd": pnl_vnd_item,
            })

        total_wagered_vnd = float(sum(t["cost_vnd"] for t in trade_log))
        total_pnl_vnd = float(sum(t["pnl_vnd"] for t in trade_log))
        return {
            "trades": int(res.get("n_bets", 0)),
            "hits": int(res.get("n_wins", 0)),
            "pnl_kvnd": round(total_pnl_vnd / _K_VND_TO_VND, 4),
            "pnl_vnd": round(total_pnl_vnd, 0),
            "win_rate": float(res.get("win_rate", 0.0)),
            "max_drawdown_kvnd": round(max_dd_k, 4),
            "max_drawdown_vnd": round(max_dd_k * _K_VND_TO_VND, 0),
            "total_wagered_kvnd": round(total_wagered_vnd / _K_VND_TO_VND, 4),
            "total_wagered_vnd": round(total_wagered_vnd, 0),
            "days_with_action": len(active_dates),
            "inference_mode": "REAL_XGBOOST_COMBO_META",
            "simulation_source": "combo_meta_native_v1",
            "trade_log": trade_log,
        }

    # ------------------------------------------------------------------
    # SECTION 5: MAIN EVALUATION ENTRY POINT
    # ------------------------------------------------------------------

    def calculate_candidate_audit(
        self,
        candidate_name_or_file: str,
        days: int = 90,
        as_of: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Thực hiện tính toán đánh giá Sandbox 90 ngày cho 1 Candidate (READ-ONLY).
        Tuyệt đối không ghi file ra đĩa. Trả về audit payload theo chuẩn Schema v2.
        """
        # --- Kiểm tra input hợp lệ ---
        if not candidate_name_or_file or not str(candidate_name_or_file).strip():
            raise ValueError("Tên candidate không được để trống")

        # --- Tìm base_name và threshold_file ---
        threshold_file = None
        if os.path.isfile(candidate_name_or_file):
            threshold_file = candidate_name_or_file
            base_name = os.path.basename(candidate_name_or_file)
        else:
            base_name = os.path.basename(candidate_name_or_file)

        for ext in ['_threshold.json', '_macro_only.json', '_audit.json', '.json', '.pkl', '.joblib']:
            if base_name.endswith(ext):
                base_name = base_name[:-len(ext)]
                break

        if not threshold_file:
            for search_dir in [self.staging_dir, "models_champion", "models"]:
                t_path = os.path.join(search_dir, f"{base_name}_threshold.json")
                if os.path.exists(t_path):
                    threshold_file = t_path
                    break
                if os.path.exists(search_dir):
                    for f in os.listdir(search_dir):
                        if f.startswith(base_name) and f.endswith("_threshold.json"):
                            threshold_file = os.path.join(search_dir, f)
                            break
                if threshold_file:
                    break

        # --- Đọc gene/threshold data & preprocessing manifest ---
        gene_data = {}
        if threshold_file and os.path.exists(threshold_file):
            try:
                with open(threshold_file, "r", encoding="utf-8") as f:
                    gene_data = json.load(f)
            except Exception as e:
                logger.warning(f"Không thể đọc threshold file {threshold_file}: {e}")

        pre_data = {}
        _pre_cand_dir = os.path.dirname(threshold_file) if threshold_file else self.staging_dir
        for _p_dir in [_pre_cand_dir, self.staging_dir, "models_champion", "models"]:
            if not _p_dir:
                continue
            _p_file = os.path.join(_p_dir, f"{base_name}_preprocessing.json")
            if os.path.exists(_p_file):
                try:
                    with open(_p_file, "r", encoding="utf-8") as pf:
                        _loaded_pre = json.load(pf)
                    if isinstance(_loaded_pre, dict):
                        pre_data = _loaded_pre
                    break
                except Exception as pe:
                    logger.warning(f"Không thể đọc preprocessing file {_p_file}: {pe}")

        stream = gene_data.get("stream", "match2")
        region = gene_data.get("region", "MB")
        effective_payout_mode = _resolve_payout_mode_safe(gene_data.get("payout_mode"))
        cost, payout = self._get_stream_payout(region, stream, payout_mode=effective_payout_mode)

        feature_schema_version = str(
            pre_data.get("feature_schema_version")
            or gene_data.get("feature_schema_version")
            or (gene_data.get("lineage") or {}).get("feature_version")
            or "v2.6_causal"
        ).strip()
        selected_features = (
            pre_data.get("selected_features")
            or pre_data.get("feature_columns")
            or gene_data.get("selected_features")
            or gene_data.get("features")
            or None
        )
        if isinstance(selected_features, (list, tuple)):
            selected_features = [str(c) for c in selected_features]
        else:
            selected_features = None
        date_constant_cols = [
            str(c)
            for c in (pre_data.get("date_constant_cols") or gene_data.get("date_constant_cols") or [])
        ]
        _bg_meta = gene_data.get("best_gene") or gene_data.get("gene") or {}
        if not isinstance(_bg_meta, dict):
            _bg_meta = {}
        objective_mode = str(
            pre_data.get("objective_mode")
            or gene_data.get("objective_mode")
            or _bg_meta.get("objective_mode")
            or "binary"
        ).strip().lower()
        _raw_zm = gene_data.get("min_daily_z_margin")
        if _raw_zm is None:
            _raw_zm = _bg_meta.get("min_daily_z_margin")
        try:
            min_daily_z_margin = float(_raw_zm) if _raw_zm is not None else 0.0
        except (ValueError, TypeError):
            min_daily_z_margin = 0.0
        if not math.isfinite(min_daily_z_margin) or min_daily_z_margin < 0.0:
            min_daily_z_margin = 0.0

        # --- Lab Metrics từ gene (chỉ dùng WinRate/Trades, không dùng Kelly PnL) ---
        is_combo_stream = "combo" in stream.lower() or "cb" in stream.lower() or gene_data.get("is_combo", False)
        if is_combo_stream:
            lab_win_rate = float(
                gene_data.get("combo_pair_win_rate")
                or gene_data.get("win_rate")
                or gene_data.get("oos_win_rate")
                or 0.0
            )
        else:
            lab_win_rate = float(gene_data.get("oos_win_rate") or gene_data.get("win_rate") or 0.0)
        lab_trades = int(gene_data.get("oos_trades") or gene_data.get("trades") or 0)
        p_abs = float(gene_data.get("p_abs") or 0.5)

        # Lab flat-bet PnL để so sánh (tính theo k VND, sau đó quy VNĐ)
        _lab_hits_equiv = lab_trades * (lab_win_rate / 100.0)
        _lab_turnover_equiv = lab_trades * cost
        _lab_payout_equiv = _lab_hits_equiv * payout
        lab_flatbet_pnl_k = round(_lab_payout_equiv - _lab_turnover_equiv, 4)
        lab_flatbet_pnl_vnd = round(lab_flatbet_pnl_k * _K_VND_TO_VND, 0)
        lab_flatbet_roi_pct = round((lab_flatbet_pnl_k / max(_lab_turnover_equiv, 1.0)) * 100.0, 2)

        # Kelly PnL (từ Optuna, chỉ để hiển thị — không dùng so sánh)
        lab_pnl_kelly = float(gene_data.get("oos_pnl") or gene_data.get("pnl") or gene_data.get("objective_value") or 0.0)

        # --- Đọc 90 ngày draws (hỗ trợ as_of để pin snapshot) ---
        recent_draws = self._load_draws_for_inference(region, days, as_of=as_of)
        _is_alloc_hint = "a_allocator" in stream.lower() or "allocator" in base_name.lower()
        _model_path_hint = None
        if not _is_alloc_hint:
            try:
                _model_path_hint, _ = self._find_model_files(base_name)
            except Exception:
                _model_path_hint = None
        cutoff_date_val, oos_cutoff_ref = self._resolve_strict_oos_cutoff_with_ref(gene_data, _model_path_hint)
        in_sample_overlap_days = 0
        strict_oos_start = None
        _strict_zero_oos = False
        if recent_draws:
            _max_draw_date = max((str(d.get("date", ""))[:10] for d in recent_draws if d.get("date")), default="")
            _apply_cutoff = bool(
                cutoff_date_val
                and (
                    oos_cutoff_ref.startswith("metadata:")
                    or (_max_draw_date and cutoff_date_val <= _max_draw_date)
                )
            )
            if _apply_cutoff:
                _orig_draws_count = len(recent_draws)
                recent_draws = [
                    d for d in recent_draws if str(d.get("date", ""))[:10] > cutoff_date_val
                ]
                if _orig_draws_count > 0 and not recent_draws:
                    _strict_zero_oos = True
            strict_oos_start = str(recent_draws[0].get("date", ""))[:10] if recent_draws else None
        n_days_active = len(recent_draws)

        # --- Bước 1: Thử tìm trade log file (_oos_audit.jsonl) làm fallback nếu cần ---
        trade_log_file = None
        cand_dir = os.path.dirname(threshold_file) if threshold_file else self.staging_dir
        for s_dir in [cand_dir, "models_champion", "models", self.staging_dir]:
            p1 = os.path.join(s_dir, f"{base_name}_oos_audit.jsonl")
            if os.path.exists(p1):
                trade_log_file = p1
                break

        sandbox_result = None
        inference_mode = "NONE"
        model_path = None
        pca_missing_issue = None

        # KIỂM TRA ĐẶC BIỆT CHO A_ALLOCATOR (Meta-Policy Portfolio, không phải model XGBoost)
        is_allocator = "a_allocator" in stream.lower() or "allocator" in base_name.lower()
        if is_allocator:
            if recent_draws:
                try:
                    sandbox_result = self._run_allocator_portfolio_simulation(
                        gene_data=gene_data,
                        recent_draws=recent_draws,
                        days=days
                    )
                    inference_mode = "PORTFOLIO_ALLOCATOR"
                    logger.info(f"[INFERENCE] ✅ Portfolio Simulation V2 hoàn tất cho Allocator: {base_name} → PnL={sandbox_result['pnl_vnd']:,.0f} VNĐ, MaxDD={sandbox_result['max_drawdown_vnd']:,.0f} VNĐ")
                except Exception as alloc_sim_err:
                    logger.warning(f"Lỗi mô phỏng Allocator Portfolio: {alloc_sim_err}")
            if sandbox_result is None:
                logger.warning(f"[INFERENCE] ⚠️ Không thể chạy Portfolio Simulation cho {base_name} (Thiếu dữ liệu mở thưởng hoặc lỗi mô phỏng)")
                sandbox_result = {
                    "trades": 0,
                    "hits": 0,
                    "pnl_kvnd": 0.0,
                    "pnl_vnd": None,
                    "win_rate": 0.0,
                    "max_drawdown_kvnd": 0.0,
                    "max_drawdown_vnd": 0.0,
                    "total_wagered_kvnd": 0.0,
                    "total_wagered_vnd": 0.0,
                    "days_with_action": 0,
                    "inference_mode": "PORTFOLIO_ALLOCATOR_FAILED",
                    "simulation_source": "legacy_hardcoded",
                }
                inference_mode = "PORTFOLIO_ALLOCATOR_FAILED"

        # PATH B: Real XGBoost Inference Backtest (P0 UPGRADE — Primary Path cho ML Models)
        if sandbox_result is None:
            model_missing_err = None
            try:
                model_path, encode_maps_path = self._find_model_files(base_name)
            except ModelArtifactMissingError as me:
                model_path, encode_maps_path = None, None
                model_missing_err = me

            booster = None
            if model_path and os.path.exists(model_path):
                booster = self._load_xgb_booster(model_path)

                encode_maps = None
                if encode_maps_path and os.path.exists(encode_maps_path):
                    try:
                        with open(encode_maps_path, "r", encoding="utf-8") as f:
                            encode_maps = json.load(f)
                    except Exception:
                        pass

                if booster is not None and recent_draws:
                    booster_features = _extract_booster_feature_names(booster)
                    _is_combo_meta_feats = (
                        isinstance(booster_features, (list, tuple))
                        and len(booster_features) > 0
                        and set(str(c) for c in booster_features).issubset(COMBO_META_FEATURE_NAMES)
                    )
                    if gene_data.get("architecture") == "ComboMeta" or _is_combo_meta_feats:
                        _mod_name = str(gene_data.get("module") or "").strip()
                        if not _mod_name:
                            for _tok in str(base_name).lower().split("_"):
                                if _tok in {"m1", "m2", "m3", "m4", "m8"}:
                                    _mod_name = _tok
                                    break
                        _mod_name = _mod_name or "m1"
                        sandbox_result = self._run_combo_meta_backtest(
                            booster=booster,
                            module_name=_mod_name,
                            region=region,
                            recent_draws=recent_draws,
                            cost=cost,
                            payout=payout,
                            gene_data=gene_data,
                        )
                        inference_mode = sandbox_result.get("inference_mode", "REAL_XGBOOST_COMBO_META")
                        logger.info(
                            f"[INFERENCE] ✅ ComboMeta Native Backtest hoàn tất: {base_name} → PnL={sandbox_result['pnl_vnd']:,.0f} VNĐ"
                        )
                    else:
                        df_features = self._build_feature_matrix_90d(region, recent_draws, encode_maps, stream)

                        # Cross-sectional cs_z_* parity before PCA and inference
                        _expected_cs = list(dict.fromkeys(
                            c for c in (
                                list(pre_data.get("feature_columns") or [])
                                + list(selected_features or [])
                                + list(booster_features or [])
                            )
                            if str(c).startswith("cs_z_")
                        ))
                        if _expected_cs and df_features is not None and not df_features.empty:
                            df_features = _append_cross_sectional_day_features_safe(df_features, expected_cs_cols=_expected_cs)

                        _expected_rx = list(dict.fromkeys(
                            c for c in (
                                list(pre_data.get("feature_columns") or [])
                                + list(selected_features or [])
                                + list(booster_features or [])
                            )
                            if str(c).startswith("rx_")
                        ))
                        if _expected_rx and df_features is not None and not df_features.empty and _bst_append_regime_cross_interactions is not None:
                            try:
                                df_features = _bst_append_regime_cross_interactions(df_features, df_features, expected_rx_cols=_expected_rx)
                            except Exception as _rx_e2:
                                logger.debug(f"[RX-PARITY] Bỏ qua tính rx_* trong evaluate sandbox: {_rx_e2}")

                        # Nạp PCA Encoder đi kèm nếu model sử dụng pca_dim_* (Model-specific PCA Guard — no cross-model glob)
                        pca_encoder = None
                        search_dirs = [cand_dir, self.staging_dir, "models_champion", "models"]
                        for s_dir in search_dirs:
                            if not s_dir:
                                continue
                            pca_file = os.path.join(s_dir, f"{base_name}_pca_encoder.pkl")
                            if os.path.exists(pca_file):
                                try:
                                    import joblib
                                    pca_encoder = joblib.load(pca_file)
                                    logger.info(f"[INFERENCE] Đã nạp PCA Encoder đi kèm: {pca_file}")
                                    break
                                except Exception as pe_err:
                                    logger.warning(f"Lỗi nạp PCA Encoder {pca_file}: {pe_err}")

                        has_pca_cols = (
                            isinstance(booster_features, (list, tuple))
                            and any(str(c).startswith("pca_dim_") for c in booster_features)
                        )
                        if has_pca_cols:
                            if pca_encoder is not None and df_features is not None and not df_features.empty:
                                import pandas as pd
                                import numpy as np
                                _pre_feat_cols = pre_data.get("feature_columns")
                                if isinstance(_pre_feat_cols, list) and _pre_feat_cols:
                                    raw_feats = [str(c) for c in _pre_feat_cols if not str(c).startswith("pca_dim_")]
                                else:
                                    raw_feats = [c for c in booster_features if not str(c).startswith("pca_dim_")]

                                # Transparent VectorGeneEncoder dimension & scaler handling (new scaled vs legacy unscaled .pkl)
                                _scaler_obj = getattr(pca_encoder, "scaler", None)
                                _pca_obj = getattr(pca_encoder, "pca", None)
                                exp_n = None
                                for _dim_src in (pca_encoder, _scaler_obj, _pca_obj):
                                    if _dim_src is None:
                                        continue
                                    _cand_n = getattr(_dim_src, "n_features_in_", None)
                                    if isinstance(_cand_n, (int, np.integer)) and not isinstance(_cand_n, bool):
                                        exp_n = int(_cand_n)
                                        break
                                if exp_n is not None and len(raw_feats) != exp_n:
                                    _fallback_b = [c for c in booster_features if not str(c).startswith("pca_dim_") and c in df_features.columns]
                                    if len(_fallback_b) == exp_n:
                                        raw_feats = _fallback_b
                                    elif len(raw_feats) > exp_n:
                                        raw_feats = raw_feats[:exp_n]

                                missing_raw = [c for c in raw_feats if c not in df_features.columns]
                                if not missing_raw:
                                    X_raw = df_features[raw_feats].apply(pd.to_numeric, errors='coerce').fillna(0.0).astype(float)
                                    if hasattr(pca_encoder, "transform"):
                                        if not hasattr(pca_encoder, "scaler"):
                                            # Very old pickled VectorGeneEncoder without scaler attribute
                                            pca_vals = _pca_obj.transform(X_raw.values) if _pca_obj is not None else np.zeros((len(X_raw), 5))
                                        else:
                                            pca_vals = pca_encoder.transform(X_raw.values)
                                    elif _pca_obj is not None:
                                        if _scaler_obj is not None:
                                            _scaled = np.clip(_scaler_obj.transform(X_raw.values), -10.0, 10.0)
                                            pca_vals = _pca_obj.transform(_scaled)
                                        else:
                                            pca_vals = _pca_obj.transform(X_raw.values)
                                    else:
                                        pca_vals = np.zeros((len(X_raw), 5))
                                    n_comps = pca_vals.shape[1]
                                    for i in range(n_comps):
                                        df_features[f"pca_dim_{i}"] = pca_vals[:, i]
                                    logger.info(
                                        f"[INFERENCE] Đã biến đổi và gán {n_comps} chiều PCA vào feature matrix "
                                        f"(scaler={'scaled' if _scaler_obj is not None else 'legacy_unscaled'})."
                                    )
                                else:
                                    pca_missing_issue = f"MISSING_MODEL_PCA_ENCODER: missing raw PCA input columns ({len(missing_raw)})"
                                    logger.warning(f"[INFERENCE] {pca_missing_issue}")
                            else:
                                # Allow snapshotted legacy models (SHA-256 verified in config/ml_legacy_champions.json)
                                # to run consistent zero-filled PCA parity; keep strict fail-closed for all new bundles.
                                # (Cho phép model legacy đã khóa hash SHA-256 chạy nhất quán; vẫn khóa cứng với mọi bundle mới)
                                _is_snapshotted_legacy = False
                                try:
                                    from src.mlops.preprocessing_bundle import validate_live_preprocessing
                                    _ok_leg, _reason_leg = validate_live_preprocessing(model_path)
                                    _is_snapshotted_legacy = bool(_ok_leg and _reason_leg == "snapshotted legacy model")
                                except Exception:
                                    _is_snapshotted_legacy = False
                                if _is_snapshotted_legacy:
                                    logger.info(
                                        f"[INFERENCE] Snapshotted legacy model {base_name} has no sibling _pca_encoder.pkl; "
                                        f"using deterministic zero-filled pca_dim_* parity."
                                    )
                                else:
                                    pca_missing_issue = f"MISSING_MODEL_PCA_ENCODER: {base_name} requires pca_dim_* but sibling _pca_encoder.pkl missing"
                                    logger.warning(f"[INFERENCE] {pca_missing_issue}")

                        if df_features is not None and not df_features.empty:
                            _warmup_hist_sb = None
                            _sb_gate_mode = str(gene_data.get("gate_mode") or _bg_meta.get("gate_mode") or "").strip().lower()
                            if _sb_gate_mode == "rolling_2gate" and recent_draws:
                                _warmup_hist_sb = self._build_rolling_warmup_history(
                                    booster=booster,
                                    region=region,
                                    eval_start_date=str(recent_draws[0].get("date", ""))[:10],
                                    encode_maps=encode_maps,
                                    stream=stream,
                                    gene_data=gene_data,
                                    pre_data=pre_data,
                                    pca_encoder=pca_encoder,
                                    has_pca_cols=has_pca_cols,
                                    booster_features=booster_features,
                                    selected_features=selected_features,
                                    date_constant_cols=set(date_constant_cols),
                                    is_ranking_mode=(objective_mode in ("rank_ndcg", "rank_pairwise") or type(booster).__name__ == "DailyRankerClassifierAdapter"),
                                )
                            sandbox_result = self._run_real_inference_backtest(
                                booster, df_features, recent_draws,
                                p_abs, cost, payout, stream, gene_data,
                                preprocessing_data=pre_data,
                                warmup_history=_warmup_hist_sb,
                            )
                            inference_mode = "REAL_XGBOOST"
                            logger.info(f"[INFERENCE] ✅ Real XGBoost Backtest hoàn tất: {base_name} → PnL={sandbox_result['pnl_vnd']:,.0f} VNĐ")

            # PATH A: Parse trade log (Fallback khi không chạy được Real XGBoost hoặc dùng cho legacy)
            if sandbox_result is None and trade_log_file and os.path.exists(trade_log_file):
                try:
                    lines = []
                    with open(trade_log_file, "r", encoding="utf-8") as tf:
                        for line in tf:
                            if line.strip():
                                lines.append(json.loads(line.strip()))

                    trade_records = [
                        l for l in lines 
                        if isinstance(l, dict) and l.get("_type") != "AUDIT_HEADER"
                    ]
                    all_dates = sorted(list(set(t.get("date") for t in trade_records if t.get("date"))))
                    if days > 0 and len(all_dates) > days:
                        target_dates = set(all_dates[-days:])
                        recent_trades = [t for t in trade_records if t.get("date") in target_dates]
                    else:
                        recent_trades = trade_records

                    cum_pnl_k = 0.0
                    peak_pnl_k = 0.0
                    max_dd_k = 0.0
                    total_wagered_k = 0.0
                    total_hits = 0
                    total_trades = 0
                    total_pnl_k = 0.0
                    trade_tickets = []

                    for t in recent_trades:
                        t_pnl_k = float(t.get("pnl", 0.0))
                        t_bets = int(t.get("bets", 1))
                        t_hits = int(t.get("hits", 1 if t_pnl_k > 0 else 0))
                        t_cost_vnd = float(t.get("cost_vnd") or round(t_bets * cost * _K_VND_TO_VND, 0))
                        t_pnl_vnd = float(t.get("pnl_vnd") or round(t_pnl_k * _K_VND_TO_VND, 0))
                        t_payout_vnd = float(t.get("payout_vnd") or (t_cost_vnd + t_pnl_vnd))
                        trade_tickets.append({
                            "date": t.get("date"),
                            "pair": t.get("pair") or t.get("numbers") or t.get("selected_numbers") or [],
                            "proba": float(t.get("proba") or t.get("confidence") or 0.5),
                            "hit": bool(t_hits > 0),
                            "cost_vnd": t_cost_vnd,
                            "payout_vnd": t_payout_vnd,
                            "pnl_vnd": t_pnl_vnd,
                        })
                        total_trades += t_bets
                        total_hits += t_hits
                        total_pnl_k += t_pnl_k
                        total_wagered_k += t_bets * cost
                        cum_pnl_k += t_pnl_k
                        if cum_pnl_k > peak_pnl_k:
                            peak_pnl_k = cum_pnl_k
                        dd = peak_pnl_k - cum_pnl_k
                        if dd > max_dd_k:
                            max_dd_k = dd

                    sandbox_result = {
                        "trades": total_trades,
                        "hits": total_hits,
                        "pnl_kvnd": round(total_pnl_k, 4),
                        "pnl_vnd": round(total_pnl_k * _K_VND_TO_VND, 0),
                        "win_rate": round(total_hits / max(total_trades, 1) * 100.0, 2),
                        "max_drawdown_kvnd": round(max_dd_k, 4),
                        "max_drawdown_vnd": round(max_dd_k * _K_VND_TO_VND, 0),
                        "total_wagered_kvnd": round(total_wagered_k, 4),
                        "total_wagered_vnd": round(total_wagered_k * _K_VND_TO_VND, 0),
                        "days_with_action": len(set(t.get("date") for t in recent_trades if t.get("date"))),
                        "inference_mode": "TRADE_LOG",
                        "trade_log": trade_tickets,
                    }
                    inference_mode = "TRADE_LOG"
                except Exception as e:
                    logger.warning(f"Lỗi đọc Trade Log {trade_log_file}: {e}")

            # Nếu không có model weights và cũng không có trade log -> ném lỗi theo Sprint 55
            if sandbox_result is None and model_missing_err is not None:
                raise model_missing_err

            # Nếu model booster có mặt nhưng không có draws trong DB để chạy
            if sandbox_result is None and booster is not None:
                sandbox_result = {
                    "trades": 0,
                    "hits": 0,
                    "pnl_kvnd": 0.0,
                    "pnl_vnd": 0.0,
                    "win_rate": 0.0,
                    "max_drawdown_kvnd": 0.0,
                    "max_drawdown_vnd": 0.0,
                    "total_wagered_kvnd": 0.0,
                    "total_wagered_vnd": 0.0,
                    "days_with_action": 0,
                    "inference_mode": "REAL_XGBOOST",
                }
                inference_mode = "REAL_XGBOOST"

        if sandbox_result is None:
            # PATH C: Missing Model Weights (Chỉ có Gene, không tự bịa số PnL ảo)
            logger.warning(f"[INFERENCE] ⚠️ Không tìm được model weights cho {base_name} (Missing Model Weights)")
            sandbox_result = {
                "trades": 0,
                "hits": 0,
                "pnl_kvnd": 0.0,
                "pnl_vnd": None,
                "win_rate": 0.0,
                "max_drawdown_kvnd": 0.0,
                "max_drawdown_vnd": 0.0,
                "total_wagered_kvnd": 0.0,
                "total_wagered_vnd": 0.0,
                "days_with_action": 0,
                "inference_mode": "MISSING_MODEL_WEIGHTS",
            }
            inference_mode = "MISSING_MODEL_WEIGHTS"

        # --- Tổng hợp kết quả ---
        live_sim_pnl_k = sandbox_result["pnl_kvnd"]
        live_sim_pnl_vnd = sandbox_result["pnl_vnd"]
        live_sim_win_rate = sandbox_result["win_rate"]
        live_sim_trades = sandbox_result["trades"]
        max_drawdown_k = sandbox_result["max_drawdown_kvnd"]
        max_drawdown_vnd = sandbox_result["max_drawdown_vnd"]
        total_wagered_k = sandbox_result["total_wagered_kvnd"]
        total_wagered_vnd = sandbox_result["total_wagered_vnd"]

        # Chỉ số tài chính (tính theo VNĐ thực)
        upside_wr_warn = None
        if live_sim_pnl_vnd is not None:
            required_capital_vnd = round(max(float(max_drawdown_vnd) * 1.2, float(cost * _K_VND_TO_VND * 10), 1_000_000.0), 0)
            turnover_roi_pct = round((live_sim_pnl_vnd / max(total_wagered_vnd, 1.0)) * 100.0, 2)
            capital_roe_pct = round((live_sim_pnl_vnd / max(required_capital_vnd, 1.0)) * 100.0, 2)
            is_combo = "combo" in stream.lower()
            if is_combo:
                delta_win_rate_pct = 0.0
            else:
                delta_win_rate_pct = self._compute_downside_win_rate_drift(lab_win_rate, live_sim_win_rate)
                if (live_sim_win_rate - lab_win_rate) > 35.0:
                    upside_wr_warn = (
                        f"WARN_UPSIDE_WINRATE_DRIFT: Sandbox WinRate ({live_sim_win_rate}%) "
                        f"vượt Lab ({lab_win_rate}%) > 35%"
                    )
            lab_roi_pct = lab_flatbet_roi_pct

            if is_combo:
                delta_roi_pct = 0.0 if turnover_roi_pct > 0 else round(abs(turnover_roi_pct), 2)
            elif lab_roi_pct > 0 and turnover_roi_pct < lab_roi_pct:
                delta_roi_pct = round(lab_roi_pct - turnover_roi_pct, 2)
            elif lab_roi_pct <= 0 and turnover_roi_pct < lab_roi_pct:
                delta_roi_pct = round(abs(lab_roi_pct - turnover_roi_pct), 2)
            else:
                delta_roi_pct = 0.0
            delta_pnl_pct = delta_roi_pct
            _lab_days = len(gene_data.get("oos_daily_pnls") or [])
            if _lab_days <= 0 and isinstance(gene_data.get("promotion_evidence"), dict):
                try:
                    _lab_days = int(gene_data["promotion_evidence"].get("n_active_days") or 0)
                except (ValueError, TypeError):
                    _lab_days = 0
            if _lab_days > 0 and n_days_active > 0 and lab_trades > 0:
                lab_tpd = float(lab_trades) / float(_lab_days)
                live_tpd = float(live_sim_trades) / float(n_days_active)
                participation_drift_pct = round(abs(lab_tpd - live_tpd) / max(lab_tpd, 1e-6) * 100.0, 2)
            else:
                participation_drift_pct = round(
                    abs(lab_trades - live_sim_trades) / (abs(lab_trades) + 1e-6) * 100.0, 2
                ) if lab_trades != 0 else 0.0
        else:
            required_capital_vnd = 0.0
            turnover_roi_pct = 0.0
            capital_roe_pct = 0.0
            delta_win_rate_pct = 0.0
            delta_roi_pct = 0.0
            delta_pnl_pct = 0.0
            participation_drift_pct = 0.0

        # Breadth Warnings
        breadth_warnings = self._check_daily_breadth(
            live_sim_trades // max(n_days_active, 1), stream
        ) if live_sim_trades > 0 else []
        issues = list(breadth_warnings)
        if upside_wr_warn:
            issues.append(upside_wr_warn)
        if pca_missing_issue:
            issues.append(pca_missing_issue)
        if isinstance(sandbox_result, dict) and sandbox_result.get("schema_drift_reason"):
            issues.append(str(sandbox_result["schema_drift_reason"]))

        # Đánh giá tiêu chuẩn an toàn
        status = "PASS"
        if inference_mode == "MISSING_MODEL_WEIGHTS":
            issues.append("⚠️ MISSING_MODEL_WEIGHTS: Ứng viên chỉ có thông số Gene, không có file trọng số model (.json/.joblib/.pkl) — Chưa thể chạy Sandbox thực chiến!")
            status = "UNCHECKED"
            production_ready = False
        elif "_strict_zero_oos" in locals() and _strict_zero_oos:
            issues.append(f"STRICT_OOS_ZERO_DAYS: Không có ngày OOS nào sau cutoff {cutoff_date_val} ({oos_cutoff_ref})")
            status = "FAIL"
            production_ready = False
        elif inference_mode == "PORTFOLIO_ALLOCATOR":
            status = "PASS" if (live_sim_pnl_vnd and live_sim_pnl_vnd > 0) else "FAIL"
            if status == "FAIL":
                issues.append(f"A_Allocator PnL không đạt dương: {live_sim_pnl_vnd:,.0f} VNĐ")
            production_ready = (status == "PASS")
        elif isinstance(sandbox_result, dict) and sandbox_result.get("stale_p_abs_blocked"):
            # Zero trades caused by stale p_abs exceeding model's observed proba range -> INCONCLUSIVE (not FAIL/auto-quarantine)
            # (0 lệnh do p_abs lỗi thời vượt quá phân phối xác suất thực -> INCONCLUSIVE, không quy lỗi cho weights)
            status = "INCONCLUSIVE"
            issues.append(
                f"STALE_P_ABS_ZERO_TRADES: p_abs vượt quá max_observed_proba "
                f"({sandbox_result.get('max_observed_proba', 0.0):.4f}) dẫn tới 0 lệnh trong Sandbox — cần hiệu chỉnh lại p_abs."
            )
            production_ready = False
        else:
            if delta_win_rate_pct > 25.0:
                status = "FAIL"
                issues.append(f"WinRate Drift quá lớn (> 25%): {delta_win_rate_pct}% → Không an toàn để promote")
            elif delta_win_rate_pct > 15.0:
                status = "WARN"
                issues.append(f"WinRate Drift cao (> 15%): {delta_win_rate_pct}%")

            if delta_pnl_pct > 35.0:
                status = "FAIL"
                issues.append(f"PnL Divergence quá lớn (> 35%): {delta_pnl_pct}% → Không an toàn để promote")

            if live_sim_pnl_vnd is not None and live_sim_pnl_vnd <= 0:
                status = "FAIL"
                issues.append(f"PnL Thực chiến Sandbox không đạt dương: {live_sim_pnl_vnd:,.0f} VNĐ")

            if capital_roe_pct > 2500.0:
                issues.append("ROE_CAPITAL_DISTORTION: ROE bị phóng đại bất thường")
                status = "FAIL"

            if pca_missing_issue or (isinstance(sandbox_result, dict) and sandbox_result.get("schema_drift_reason")):
                status = "FAIL"

            production_ready = (
                status == "PASS"
                and not pca_missing_issue
                and not (isinstance(sandbox_result, dict) and sandbox_result.get("schema_drift_reason"))
                and inference_mode in PRODUCTION_ELIGIBLE_MODES
                and live_sim_pnl_vnd is not None
                and live_sim_pnl_vnd > 0
                and delta_pnl_pct <= 35.0
                and "TURNOVER_DRAG_WARNING" not in " ".join(issues)
            )

        # --- Invariant Hash Tracking & Audit v2 Metadata ---
        payout_config_hash = _compute_sha256_str(json.dumps(self.payout_config, sort_keys=True))
        if threshold_file and os.path.exists(threshold_file):
            gene_hash = _compute_file_sha256(threshold_file)
        else:
            gene_hash = _compute_sha256_str(json.dumps(gene_data, sort_keys=True))

        model_hash = _compute_file_sha256(model_path) if (model_path and os.path.exists(model_path)) else "N/A"
        if recent_draws:
            # P0.5 FIX: Hash toàn bộ kết quả chuẩn hóa theo từng hạng giải kèm parser_version
            prize_fingerprints = [
                f"{d.get('date', '')}|{d.get('parser_version', 'v2.0.0')}|{d.get('special_prize', '')}|{d.get('first_prize', '')}|{json.dumps(d.get('prizes_by_rank', {}), sort_keys=True)}"
                for d in recent_draws
            ]
            data_snapshot_hash = _compute_sha256_str("_".join(prize_fingerprints))
            window_start = str(recent_draws[0].get("date", ""))
            window_end = str(recent_draws[-1].get("date", ""))
        else:
            data_snapshot_hash = _compute_sha256_str("empty")
            window_start = ""
            window_end = ""

        as_of_val = str(as_of) if as_of else (window_end or datetime.now().strftime("%Y-%m-%d"))

        total_pnl_vnd_val = float(live_sim_pnl_vnd) if live_sim_pnl_vnd is not None else 0.0
        total_cost_vnd_val = float(total_wagered_vnd) if total_wagered_vnd is not None else 0.0
        total_payout_vnd_val = total_pnl_vnd_val + total_cost_vnd_val

        # P0.5 FIX: Per-ticket ledger — lấy từ sandbox_result.trade_log nếu có
        _trade_log = sandbox_result.get("trade_log", []) if sandbox_result else []
        _tickets = [
            {
                "date": t.get("date"),
                "pair": t.get("pair") or t.get("numbers"),
                "proba": t.get("proba") or t.get("confidence") or t.get("joint_proba"),
                "hit": t.get("hit"),
                "cost_vnd": float(t.get("cost_vnd") or t.get("cost") or 0.0),
                "payout_vnd": float(t.get("payout_vnd") or t.get("payout") or 0.0),
                "pnl_vnd": float(t.get("pnl_vnd") or t.get("pnl") or 0.0),
            }
            for t in _trade_log
        ] if _trade_log else []

        # P1.3 Kiểm tra đối soát ledger và tickets trước khi cấp PASS:
        if _tickets:
            sum_ticket_cost = sum(t["cost_vnd"] for t in _tickets)
            sum_ticket_pnl = sum(t["pnl_vnd"] for t in _tickets)
            if len(_tickets) != int(live_sim_trades or 0):
                issues.append(f"LEDGER_COUNT_MISMATCH: Số vé ledger ({len(_tickets)}) không khớp trades_count ({live_sim_trades})")
                status = "FAIL"
                production_ready = False
            elif abs(sum_ticket_cost - total_cost_vnd_val) > 1.0 or abs(sum_ticket_pnl - total_pnl_vnd_val) > 1.0:
                issues.append(f"LEDGER_SUM_MISMATCH: Tổng vé (cost={sum_ticket_cost:,.0f}, pnl={sum_ticket_pnl:,.0f}) lệch ledger (cost={total_cost_vnd_val:,.0f}, pnl={total_pnl_vnd_val:,.0f})")
                status = "FAIL"
                production_ready = False
        elif int(live_sim_trades or 0) > 0 and inference_mode in PRODUCTION_ELIGIBLE_MODES:
            issues.append(f"LEDGER_TICKETS_MISSING: Có {live_sim_trades} giao dịch nhưng danh sách ledger.tickets bị rỗng")
            status = "FAIL"
            production_ready = False

        _resolved_sv = settlement_version_for_stream(stream or base_name)
        ledger = {
            "total_pnl": total_pnl_vnd_val,
            "total_cost": total_cost_vnd_val,
            "total_payout": total_payout_vnd_val,
            "trades_count": int(live_sim_trades or 0),
            "settlement_version": _resolved_sv,
            "tickets": _tickets,  # P0.5: per-ticket log để tái lập snapshot
        }

        bundle_hash_val = None
        try:
            from src.mlops.promotion_gate import resolve_candidate_bundle
            target_bundle_dir = cand_dir if (cand_dir and os.path.isdir(cand_dir)) else self.staging_dir
            resolved_manifest = resolve_candidate_bundle(target_bundle_dir, base_name)
            bundle_hash_val = resolved_manifest.bundle_hash
        except Exception as _bh_err:
            logger.debug(f"[AUDIT] Cannot compute PromotionGate bundle_hash for {base_name}: {_bh_err}")

        # Daily PnLs & Kelly-invariant ROIs for Stage 4 Horizon Alignment (T-61-02 / R1-2)
        _sb_daily_pnls: List[float] = []
        _sb_daily_rois: List[float] = []
        _day_log = sandbox_result.get("day_pnl_log") if isinstance(sandbox_result, dict) else None
        if isinstance(_day_log, list) and _day_log:
            for _dl in sorted(_day_log, key=lambda r: str(r.get("date", ""))):
                _dp_vnd = float(_dl.get("pnl_k", 0.0) or 0.0) * _K_VND_TO_VND
                _dc_vnd = float(_dl.get("cost_k", 0.0) or 0.0) * _K_VND_TO_VND
                _sb_daily_pnls.append(round(_dp_vnd, 2))
                if _dc_vnd > 0:
                    _sb_daily_rois.append(round(_dp_vnd / _dc_vnd, 6))
        elif _tickets:
            _by_d_p: Dict[str, float] = {}
            _by_d_c: Dict[str, float] = {}
            for _tk in _tickets:
                _d10 = str(_tk.get("date") or "")[:10]
                if not _d10:
                    continue
                _by_d_p[_d10] = _by_d_p.get(_d10, 0.0) + float(_tk.get("pnl_vnd") or 0.0)
                _by_d_c[_d10] = _by_d_c.get(_d10, 0.0) + float(_tk.get("cost_vnd") or 0.0)
            for _d10 in sorted(_by_d_p.keys()):
                _sb_daily_pnls.append(round(_by_d_p[_d10], 2))
                if _by_d_c[_d10] > 0:
                    _sb_daily_rois.append(round(_by_d_p[_d10] / _by_d_c[_d10], 6))

        _holdout_resolved = self._resolve_holdout_daily_series(
            base_name=base_name,
            gene_data=gene_data,
            search_dirs=[cand_dir, self.staging_dir, "models_champion", "models"],
        )

        audit_payload = {
            "candidate_id": base_name,
            "model_name": base_name,
            "bundle_hash": bundle_hash_val,
            "audit_version": "v2",
            "settlement_version": _resolved_sv,
            "strict_oos_start": strict_oos_start if "strict_oos_start" in locals() else (window_start or None),
            "in_sample_overlap_days": int(in_sample_overlap_days) if "in_sample_overlap_days" in locals() else 0,
            "oos_cutoff_reference": oos_cutoff_ref if "oos_cutoff_ref" in locals() else "none",
            "oos_cutoff_date": cutoff_date_val if "cutoff_date_val" in locals() else None,
            "strict_oos_cutoff": cutoff_date_val if "cutoff_date_val" in locals() else None,
            "strict_oos_cutoff_source": oos_cutoff_ref if "oos_cutoff_ref" in locals() else "none",
            "sandbox_daily_pnls": _sb_daily_pnls,
            "sandbox_daily_turnover_rois": _sb_daily_rois,
            "daily_pnls": _holdout_resolved["daily_pnls"],
            "holdout_daily_turnover_rois": _holdout_resolved["daily_turnover_rois"],
            "daily_pnls_source": _holdout_resolved["source"],
            "parser_version": "v2.0.0",
            "feature_version": "v2.0",
            "feature_schema_version": feature_schema_version,
            "objective_mode": objective_mode,
            "min_daily_z_margin": min_daily_z_margin,
            "payout_mode": effective_payout_mode,
            "target_version": "v2.0",
            "payout_config_hash": payout_config_hash,
            "model_hash": model_hash,
            "gene_hash": gene_hash,
            "data_snapshot_hash": data_snapshot_hash,
            "as_of": as_of_val,
            "window_start": window_start,
            "window_end": window_end,
            "timezone": "Asia/Ho_Chi_Minh",
            "units": "VND",
            "ledger": ledger,
            "production_safe": production_ready,
            "status": status,
            "audit_date": datetime.now().isoformat(),
            "evaluated_at": datetime.now().isoformat(),
            "days_evaluated": days,
            "stream": stream,
            "region": region,
            "inference_mode": inference_mode,
            "simulation_source": sandbox_result.get("simulation_source", "portfolio_simulation_v2" if inference_mode in ["REAL_XGBOOST", "PORTFOLIO_ALLOCATOR", "TRADE_LOG"] else "legacy_hardcoded"),
            "bug_patterns": issues,
            "issues": issues,
            "max_diff_pct": delta_pnl_pct,
            "lab_metrics": {
                "pnl": lab_pnl_kelly,
                "pnl_kelly": lab_pnl_kelly,
                "pnl_flatbet_kvnd": lab_flatbet_pnl_k,
                "pnl_flatbet_vnd": lab_flatbet_pnl_vnd,
                "roi_pct": lab_flatbet_roi_pct,
                "win_rate": lab_win_rate,
                "trades": lab_trades,
                "p_abs": p_abs,
            },
            "sandbox_simulated": {
                "pnl": live_sim_pnl_vnd,
                "pnl_kvnd": live_sim_pnl_k,
                "win_rate": live_sim_win_rate,
                "win_rate_binary": sandbox_result.get("win_rate_binary", live_sim_win_rate) if isinstance(sandbox_result, dict) else live_sim_win_rate,
                "binary_hits": sandbox_result.get("binary_hits", sandbox_result.get("hits", 0)) if isinstance(sandbox_result, dict) else 0,
                "total_nhay": sandbox_result.get("total_nhay", sandbox_result.get("hits", 0)) if isinstance(sandbox_result, dict) else 0,
                "nhay_rate": sandbox_result.get("nhay_rate", sandbox_result.get("multi_hit_rate_pct", live_sim_win_rate)) if isinstance(sandbox_result, dict) else live_sim_win_rate,
                "multi_hit_rate_pct": sandbox_result.get("multi_hit_rate_pct", live_sim_win_rate) if isinstance(sandbox_result, dict) else live_sim_win_rate,
                "trades": live_sim_trades,
                "days_with_action": sandbox_result.get("days_with_action", 0),
                "max_drawdown_vnd": max_drawdown_vnd,
                "max_drawdown_kvnd": max_drawdown_k,
                "required_capital": required_capital_vnd,
                "turnover": total_wagered_vnd,
                "turnover_kvnd": total_wagered_k,
                "turnover_roi_pct": turnover_roi_pct,
                "capital_roe_pct": capital_roe_pct,
                "inference_mode": inference_mode,
                "simulation_source": sandbox_result.get("simulation_source", "portfolio_simulation_v2" if inference_mode in ["REAL_XGBOOST", "PORTFOLIO_ALLOCATOR", "TRADE_LOG"] else "legacy_hardcoded"),
            },
            "reality_gap": {
                "delta_win_rate_pct": delta_win_rate_pct,
                "delta_roi_pct": delta_roi_pct,
                "delta_pnl_pct": delta_pnl_pct,
                "participation_drift_pct": participation_drift_pct,
            },
            "production_ready": production_ready,
            "_cand_dir": cand_dir,
        }

        return audit_payload

    def persist_candidate_audit(
        self,
        audit_payload: Dict[str, Any],
        save_dirs: Optional[List[str]] = None
    ) -> List[str]:
        """
        Lưu audit_payload vào file _audit.json tại các thư mục hợp lệ.
        Trả về danh sách đường dẫn các file đã được ghi.
        """
        base_name = audit_payload.get("candidate_id") or audit_payload.get("model_name")
        if not base_name:
            raise ValueError("audit_payload thiếu candidate_id hoặc model_name")

        cand_dir = audit_payload.get("_cand_dir")
        if save_dirs is None:
            target_dirs = set()
            if cand_dir and os.path.exists(cand_dir):
                target_dirs.add(cand_dir)
            target_dirs.add(self.staging_dir)
            if os.path.exists(os.path.join("models_champion", f"{base_name}.json")) or \
               os.path.exists(os.path.join("models_champion", f"{base_name}_threshold.json")):
                target_dirs.add("models_champion")
        else:
            target_dirs = set(save_dirs)

        saved_paths = []
        payload_to_save = {k: v for k, v in audit_payload.items() if not k.startswith("_")}

        for s_dir in target_dirs:
            if not s_dir:
                continue
            os.makedirs(s_dir, exist_ok=True)
            audit_file_path = os.path.join(s_dir, f"{base_name}_audit.json")
            try:
                with open(audit_file_path, "w", encoding="utf-8") as af:
                    json.dump(payload_to_save, af, indent=2, ensure_ascii=False)
                logger.info(f"💾 [AUDIT-SAVED] Đã ghi nhận _audit.json tại {s_dir} cho {base_name}")
                saved_paths.append(audit_file_path)
            except Exception as _we:
                logger.warning(f"Không thể ghi _audit.json tại {s_dir} cho {base_name}: {_we}")

        return saved_paths

    def evaluate_candidate(self, candidate_name_or_file: str, days: int = 90, dry_run: bool = False) -> Dict[str, Any]:
        """
        Thực hiện đánh giá Sandbox 90 ngày cho 1 Candidate cụ thể trên dữ liệu thực tế và lưu file audit.
        Khi dry_run=True: CHỈ trả về audit payload, tuyệt đối không ghi đè _audit.json lên đĩa.
        """
        audit_payload = self.calculate_candidate_audit(candidate_name_or_file, days=days)
        if not dry_run:
            self.persist_candidate_audit(audit_payload)
        else:
            logger.info(f"[REALITY-GAP] dry_run=True — bỏ qua ghi _audit.json cho {audit_payload.get('candidate_id')}")
        return audit_payload

    # ------------------------------------------------------------------
    # SECTION 6: BULK EVALUATION
    # ------------------------------------------------------------------

    # Các prefix/pattern được loại trừ khỏi vòng quét
    SCANNER_EXCLUDED_PREFIXES = (
        ".",                  # .last_encode_maps, .last_*, hidden files
    )
    SCANNER_EXCLUDED_PATTERNS = (
        "_encode_maps",       # Encode map metadata
        "_calibration",       # Calibration files
    )

    def evaluate_all_staging_candidates(self) -> List[Dict[str, Any]]:
        """
        Đánh giá toàn bộ các ML model Candidates và Allocators hiện có trong models_staging/.
        Tự động loại bỏ ghost files (encode_maps, hidden) và các metadata không phải model.
        """
        results = []
        if not os.path.exists(self.staging_dir):
            return results

        candidates = set()
        for f in os.listdir(self.staging_dir):
            if not f.endswith("_threshold.json"):
                continue
            if f.startswith(self.SCANNER_EXCLUDED_PREFIXES):
                logger.debug(f"Scanner skip (hidden/ghost): {f}")
                continue

            skip = False
            for pat in self.SCANNER_EXCLUDED_PATTERNS:
                if pat in f:
                    logger.debug(f"Scanner skip (excluded pattern '{pat}'): {f}")
                    skip = True
                    break
            if skip:
                continue

            # C3-1 FIX: Kiểm tra nếu candidate đã được thăng hạng (already_promoted) thì bỏ qua, không chạy lại Sandbox 90d
            thr_path = os.path.join(self.staging_dir, f)
            try:
                with open(thr_path, "r", encoding="utf-8") as tf:
                    tdata = json.load(tf)
                if tdata.get("already_promoted"):
                    logger.debug(f"Scanner skip (already promoted): {f}")
                    continue
            except Exception:
                pass

            base = f[:-len("_threshold.json")]
            candidates.add(base)

        logger.info(f"Scanner tìm thấy {len(candidates)} candidates trong {self.staging_dir}/")

        for cand in sorted(candidates):
            try:
                res = self.evaluate_candidate(cand)
                results.append(res)
            except ModelArtifactMissingError as me:
                logger.error(f"❌ [RealityGap] Bỏ qua candidate {cand} do thiếu booster artifact: {me}")
            except Exception as e:
                logger.error(f"Lỗi đánh giá Reality Gap cho candidate {cand}: {e}")

        return results
