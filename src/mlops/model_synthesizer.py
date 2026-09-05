"""
src/mlops/model_synthesizer.py
==============================
Mô-đun tổng hợp trọng số mô hình (Model Weight Synthesizer):
Tự động huấn luyện Single-Pass XGBoost Booster từ Gene tham số (Threshold JSON)
cho các ứng viên (candidates) được bóc tách từ Optuna SQLite DBs, triệt tiêu
hoàn toàn hiện tượng "Ghost Champions" (mô hình ma không có file trọng số thực tế).
"""

import os
import re
import glob
import json
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


def is_policy_gene_candidate(cand_base: str) -> bool:
    """
    Kiểm tra xem ứng viên có phải là PolicyGene (như A_Allocator) hay không.
    Đối với PolicyGene, file threshold JSON chính là mô hình tham số hoàn chỉnh,
    không yêu cầu file trọng số XGBoost Booster (.json).
    """
    clean_name = str(cand_base).lower()
    return "a_allocator" in clean_name or "allocator" in clean_name


def parse_candidate_stream_info(cand_base: str) -> Dict[str, str]:
    """
    Trích xuất region, module_name, và stream_name từ tên ứng viên.
    Ví dụ:
        'MB_m1_match2_win_146_0225_m1_match2' -> {'region': 'MB', 'module': 'm1', 'stream': 'match2'}
        'MB_m3_combo2_win_99_0686' -> {'region': 'MB', 'module': 'm3', 'stream': 'combo2'}
        'MB_m1_top2_win_0_0019_m1_top2' -> {'region': 'MB', 'module': 'm1', 'stream': 'top2'}
    """
    name = str(cand_base).replace("_threshold", "").replace("_audit", "")
    parts = name.split("_")

    region = parts[0] if parts else "MB"
    if region not in ("MB", "MT", "MN"):
        region = "MB"

    module = "m1"
    for m in ("m1", "m2", "m3", "m4", "m8"):
        if m in parts:
            module = m
            break

    stream = "match2"
    known_streams = ["combo2", "combo3", "match2", "match3", "top2", "top3"]
    for ks in known_streams:
        if ks in name.lower():
            stream = ks
            break

    return {"region": region, "module": module, "stream": stream}


def synthesize_booster_weights(
    cand_base: str,
    staging_dir: str = "models_staging",
    output_dir: Optional[str] = None,
    fast_mode: bool = False,
) -> Optional[str]:
    """
    Huấn luyện Single-Pass XGBoost Booster từ gene tham số của candidate:
    1. Đọc Gene từ threshold JSON trong staging_dir.
    2. Nạp dữ liệu qua BaseStreamTrainer (đã có Feature Matrix cache).
    3. Huấn luyện XGBoost với siêu tham số của Gene.
    4. Xuất file <cand_base>.json và <cand_base>_encode_maps.json vào target_dir.

    Trả về đường dẫn tới file Booster .json nếu thành công, hoặc None nếu thất bại.
    """
    if is_policy_gene_candidate(cand_base):
        logger.info(f"ℹ️ [SYNTH] {cand_base} là PolicyGene (không cần tổng hợp Booster .json).")
        return None

    target_dir = output_dir or staging_dir
    os.makedirs(target_dir, exist_ok=True)

    # 1. Tìm file threshold JSON
    threshold_patterns = [
        os.path.join(staging_dir, f"{cand_base}_threshold.json"),
        os.path.join(staging_dir, f"{cand_base}*_threshold.json"),
        os.path.join("models_champion", f"{cand_base}_threshold.json"),
        os.path.join("models_champion", f"{cand_base}*_threshold.json"),
    ]
    threshold_files = []
    for p in threshold_patterns:
        threshold_files.extend(glob.glob(p))

    if not threshold_files:
        logger.warning(f"⚠️ [SYNTH] Không tìm thấy threshold JSON cho {cand_base} tại {staging_dir}")
        return None

    threshold_path = threshold_files[0]
    try:
        with open(threshold_path, "r", encoding="utf-8") as tf:
            t_data = json.load(tf)
    except Exception as e:
        logger.error(f"❌ [SYNTH] Lỗi đọc {threshold_path}: {e}")
        return None

    # 2. Trích xuất thông tin stream & gene
    info = parse_candidate_stream_info(cand_base)
    stream_name = t_data.get("stream") or info["stream"]
    module_name = t_data.get("module") or info["module"]
    region = t_data.get("region") or info["region"]

    gene = t_data.get("best_gene") or t_data.get("gene") or {}
    if not gene:
        logger.warning(f"⚠️ [SYNTH] Không tìm thấy gene trong {threshold_path}")
        return None

    logger.info(f"🧬 [SYNTH] Bắt đầu tổng hợp trọng số Booster cho {cand_base} ({module_name}_{stream_name})...")

    # 3. Nạp dữ liệu qua BaseStreamTrainer
    try:
        from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
        import xgboost as xgb

        trainer = BaseStreamTrainer(stream_name=stream_name, module_name=module_name)
        df = trainer._get_dataframe()
        target_col = trainer.get_target_col()

        # Áp dụng data sample nếu fast_mode
        if fast_mode and len(df) > 5000:
            df = df.tail(5000).copy()

        X, y = trainer.prepare_data(df, target_col, fit_encoders=True)

        # 4. Thiết lập siêu tham số từ Gene
        max_depth = int(gene.get("max_depth", 3))
        learning_rate = float(gene.get("lr", gene.get("learning_rate", 0.05)))
        colsample = float(gene.get("col", gene.get("colsample_bytree", 0.7)))
        subsample = float(gene.get("sub", gene.get("subsample", 0.8)))
        reg_lambda = float(gene.get("lambda", gene.get("reg_lambda", 2.0)))
        n_estimators = int(gene.get("n_estimators", 30 if fast_mode else 100))

        xgb_params = {
            "max_depth": max_depth,
            "learning_rate": learning_rate,
            "colsample_bytree": colsample,
            "subsample": subsample,
            "reg_lambda": reg_lambda,
            "n_estimators": n_estimators,
            "random_state": 42,
            "n_jobs": 2,
            "verbosity": 0,
        }

        # Scale pos weight dynamically
        try:
            spw = trainer.compute_scale_pos_weight(y)
            xgb_params["scale_pos_weight"] = spw
        except Exception:
            pass

        # 5. Huấn luyện model
        model = xgb.XGBClassifier(**xgb_params)
        model.fit(X, y)

        # 6. Lưu Booster .json
        booster_filename = f"{cand_base}.json"
        booster_path = os.path.join(target_dir, booster_filename)
        model.get_booster().save_model(booster_path)
        logger.info(f"✅ [SYNTH] Đã lưu thành công file Booster: {booster_path}")

        # 7. Lưu _encode_maps.json đi kèm
        if getattr(trainer, "encode_maps", None):
            maps_filename = f"{cand_base}_encode_maps.json"
            maps_path = os.path.join(target_dir, maps_filename)
            with open(maps_path, "w", encoding="utf-8") as mf:
                json.dump(trainer.encode_maps, mf, indent=2, ensure_ascii=False)
            logger.info(f"🗺️ [SYNTH] Đã lưu bảng mã hóa: {maps_path}")

        return booster_path

    except Exception as e:
        logger.error(f"❌ [SYNTH] Huấn luyện tổng hợp thất bại cho {cand_base}: {e}")
        return None
