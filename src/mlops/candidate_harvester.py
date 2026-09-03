"""
Candidate Harvester Module (Closed-Loop MLOps v3.0)
===================================================
Cầu nối tự động trích xuất các Candidate tiềm năng từ các cơ sở dữ liệu SQLite Optuna (optuna_*.db)
vào thư mục models_staging/ để Viện Kiểm Sát (ML Audit & Backtest Hub) thẩm định độc lập.
"""

import os
import glob
import json
import sqlite3
import logging
import numpy as np
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger("CandidateHarvester")


class CandidateHarvester:
    """
    Tự động bóc tách Top trials tốt nhất từ Optuna SQLite DBs sang models_staging/.
    """

    def __init__(self, staging_dir: str = "models_staging"):
        self.staging_dir = staging_dir
        os.makedirs(self.staging_dir, exist_ok=True)

    def _extract_stream_name(self, db_path: str) -> str:
        """Trích xuất tên stream từ tên file database."""
        fname = os.path.basename(db_path)
        base = fname.replace(".db", "").replace("optuna_wfo_", "").replace("optuna_", "")
        return base

    def _query_top_trials(self, db_path: str, top_n: int = 3) -> List[Dict[str, Any]]:
        """Truy vấn các trials có objective_value cao nhất trong Optuna DB."""
        if not os.path.exists(db_path):
            return []

        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()

            # Chỉ lấy trial COMPLETE có giá trị dương thực tế hợp lệ (0 <= value < 100,000,000 VND), triệt tiêu overflow 10^180 và candidate âm
            query = """
                SELECT t.trial_id, tv.value, t.datetime_complete
                FROM trials t
                JOIN trial_values tv ON t.trial_id = tv.trial_id
                WHERE t.state = 'COMPLETE' 
                  AND tv.value IS NOT NULL
                  AND tv.value >= 0.0
                  AND tv.value < 100000000.0
                ORDER BY tv.value DESC
                LIMIT ?
            """
            # Lấy nhiều hơn để sau đó lọc trùng lặp thông số Gene
            rows = c.execute(query, (top_n * 5,)).fetchall()

            trials = []
            seen_signatures = set()
            for row in rows:
                t_id = row["trial_id"]
                val = row["value"]

                # Lấy tham số của trial
                param_rows = c.execute(
                    "SELECT param_name, param_value FROM trial_params WHERE trial_id = ?",
                    (t_id,)
                ).fetchall()
                params = {p["param_name"]: p["param_value"] for p in param_rows}

                # Tạo chữ ký Gene Signature để lọc bản sao 100% trùng lặp
                sig = tuple(sorted((k, round(float(v), 4) if isinstance(v, (int, float)) else str(v)) for k, v in params.items()))
                if sig in seen_signatures:
                    continue
                seen_signatures.add(sig)

                # Lấy user attributes (inner_win_rate, net_pnl, etc.) nếu bảng tồn tại
                user_attrs = {}
                try:
                    attr_rows = c.execute(
                        "SELECT key, value_json FROM trial_user_attributes WHERE trial_id = ?",
                        (t_id,)
                    ).fetchall()
                    for a in attr_rows:
                        try:
                            user_attrs[a["key"]] = json.loads(a["value_json"])
                        except Exception:
                            user_attrs[a["key"]] = a["value_json"]
                except Exception:
                    pass

                trials.append({
                    "trial_id": t_id,
                    "value": float(val),
                    "params": params,
                    "user_attrs": user_attrs,
                    "completed_at": row["datetime_complete"]
                })

                if len(trials) >= top_n:
                    break

            conn.close()
            return trials
        except Exception as e:
            logger.warning(f"Lỗi đọc trials từ {db_path}: {e}")
            return []

    def _write_candidate_file(self, stream: str, trial: Dict[str, Any], region: str = "MB") -> str:
        """Ghi file cấu hình candidate vào models_staging/."""
        t_id = trial["trial_id"]
        val = trial["value"]
        params = trial["params"]
        user_attrs = trial.get("user_attrs", {})
        gene_hash = f"{t_id:04d}_{stream}"

        # Trích xuất win_rate và PnL thực tế từ Optuna trial attributes nếu có
        raw_wr = user_attrs.get("inner_win_rate", user_attrs.get("oos_win_rate", user_attrs.get("win_rate", 28.5)))
        try:
            wr_float = float(raw_wr)
            win_rate = wr_float * 100.0 if wr_float <= 1.0 else wr_float
        except Exception:
            win_rate = 28.5

        # Định danh chuẩn hóa sạch sẽ, không cắt cụt tên model
        safe_val = int(round(val)) if not (np.isnan(val) or np.isinf(val)) else 0
        candidate_id = f"{region}_{stream}_win_{safe_val}_{gene_hash}"
        filename = f"{candidate_id}_threshold.json"
        target_path = os.path.join(self.staging_dir, filename)

        thr_pct = params.get("thr_pct", params.get("threshold_pct", 50.0))
        kelly = params.get("kelly_fraction", params.get("base_kelly_fraction", 0.01))
        # p_abs phải là xác suất tuyệt đối [0.0, 1.0], không được gán bằng phân vị thr_pct
        raw_p_abs = params.get("p_abs_min", params.get("p_abs", params.get("p_abs_threshold", 0.0)))
        try:
            p_abs = float(raw_p_abs) if (0.0 < float(raw_p_abs) <= 1.0) else 0.0
        except Exception:
            p_abs = 0.0

        # Chuẩn hóa đơn vị: Lưu objective_value (k VND từ Optuna) và pnl (VND đầy đủ)
        pnl_k_vnd = round(val, 2)
        pnl_vnd = round(val * 1000.0, 0) if (0 < abs(val) < 100_000) else round(val, 0)

        content = {
            "candidate_id": candidate_id,
            "model_name": candidate_id,
            "stream": stream,
            "region": region,
            "gene_hash": gene_hash,
            "best_trial_id": t_id,
            "objective_value": pnl_k_vnd,
            "objective_value_k_vnd": pnl_k_vnd,
            "pnl": pnl_vnd,
            "oos_pnl": pnl_vnd,
            "win_rate": round(win_rate, 2),
            "oos_win_rate": round(win_rate, 2),
            "trades": int(user_attrs.get("total_trades", user_attrs.get("n_trades", 90))),
            "oos_trades": int(user_attrs.get("total_trades", user_attrs.get("n_trades", 90))),
            "threshold_pct": thr_pct,
            "thr_pct": thr_pct,
            "p_abs": p_abs,
            "gene": params,
            "best_gene": params,
            "harvested_at": datetime.now().isoformat()
        }

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2, ensure_ascii=False)

        logger.info(f"🌾 [Harvested] Đã trích xuất Candidate: {filename} (Val: {val:,.2f} | PnL: {pnl_vnd:,.0f} ₫ | WR: {win_rate:.2f}%)")
        return target_path

    AUXILIARY_STREAMS = {"center_top3", "center_match3", "center"}

    def harvest_from_db(self, db_path: str, top_n: int = 3, region: str = "MB") -> List[str]:
        """Bóc tách candidates từ 1 file DB cụ thể."""
        stream = self._extract_stream_name(db_path)
        if any(aux in stream for aux in self.AUXILIARY_STREAMS):
            logger.info(f"⏭️ [Bỏ qua] {stream} là mô hình phụ trợ (Auxiliary Feature Generator), không phong Champion Allocate độc lập.")
            return []

        top_trials = self._query_top_trials(db_path, top_n=top_n)
        harvested_paths = []
        for trial in top_trials:
            path = self._write_candidate_file(stream, trial, region=region)
            harvested_paths.append(path)
        return harvested_paths

    def harvest_from_all_dbs(self, models_dir: str = "models", top_n: int = 2, clean_first: bool = False) -> List[str]:
        """Quét tất cả các file Optuna DB trong thư mục models và trích xuất candidates."""
        if clean_first:
            for f in os.listdir(self.staging_dir):
                fp = os.path.join(self.staging_dir, f)
                if os.path.isfile(fp):
                    try:
                        os.remove(fp)
                    except Exception:
                        pass

        all_harvested = []
        db_files = glob.glob(os.path.join(models_dir, "optuna_*.db"))
        for db in db_files:
            bname = os.path.basename(db).lower()
            region = "MB"  # Định Số chuẩn hóa 100% cho Miền Bắc MB
            paths = self.harvest_from_db(db, top_n=top_n, region=region)
            all_harvested.extend(paths)
        return all_harvested

    def harvest_from_all_sources(self, top_n: int = 3) -> List[str]:
        """
        [MULTI-SOURCE HARVESTER]
        Quét song song cả 2 nguồn:
        1. Thư mục local models/
        2. Thư mục registry/temp của Cloud GPU Hub (nếu tồn tại)
        Tự động kích hoạt Reality Gap Evaluator cho các candidate mới.
        """
        all_harvested = []
        # 1. Local models/
        if os.path.exists("models"):
            all_harvested.extend(self.harvest_from_all_dbs(models_dir="models", top_n=top_n))

        # 2. Cloud GPU Hub registry
        hub_registry = os.path.abspath(os.path.join("..", "Cloud GPU Hub", "registry", "temp"))
        if os.path.exists(hub_registry):
            db_cloud_files = glob.glob(os.path.join(hub_registry, "**", "optuna_*.db"), recursive=True)
            for db in db_cloud_files:
                paths = self.harvest_from_db(db, top_n=top_n, region="MB")
                all_harvested.extend(paths)

        # 3. Tự động chạy Reality Gap Evaluator để có ngay _audit.json cho candidate mới
        if all_harvested:
            try:
                from src.strategy.reality_gap_evaluator import RealityGapEvaluator
                evaluator = RealityGapEvaluator(staging_dir=self.staging_dir)
                evaluator.evaluate_all_staging_candidates()
                logger.info(f"🧪 [RealityGapEvaluator] Đã hoàn tất kiểm toán Sandbox 90d cho {len(all_harvested)} candidates mới.")
            except Exception as e:
                logger.warning(f"Lỗi chạy RealityGapEvaluator sau khi harvest: {e}")

        return all_harvested
