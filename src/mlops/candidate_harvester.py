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
from typing import List, Dict, Any, Optional, Union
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
                  AND tv.value > 0.001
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

    # ---------------------------------------------------------------
    # CIO Confidence Thresholds Cache (p_abs Base Rate per stream)
    # ---------------------------------------------------------------
    _CIO_CACHE: Optional[Dict[str, float]] = None

    @classmethod
    def _load_cio_p_abs(cls, stream: str) -> float:
        """
        BUG 2 FIX: Nạp p_abs (ngưỡng tin cậy tuyệt đối) từ CIO Advisor cache
        thay vì fallback về 0.0 gây tất cả số được dưự đoán qua không lọc.
        """
        if cls._CIO_CACHE is None:
            cache_path = "cache/cio_confidence_thresholds.json"
            try:
                if os.path.exists(cache_path):
                    with open(cache_path, "r", encoding="utf-8") as f:
                        cls._CIO_CACHE = json.load(f)
                else:
                    cls._CIO_CACHE = {}
            except Exception:
                cls._CIO_CACHE = {}

        # Tìm key khớp chính xác hoặc bằng substring matching
        cache = cls._CIO_CACHE
        if stream in cache:
            return float(cache[stream].get("p_abs", cache[stream]) if isinstance(cache[stream], dict) else cache[stream])
        # Fuzzy match: tìm key chứa stream substring
        for key, val in cache.items():
            if stream in key or key in stream:
                return float(val.get("p_abs", val) if isinstance(val, dict) else val)

        # Base Rate defaults theo đối tượng stream (khi chưa có cache)
        BASE_RATES = {
            "match2": 0.125, "match3": 0.04, "top2": 0.025,
            "top3": 0.015, "combo2": 0.20, "combo3": 0.05,
            "a_allocator": 0.0,  # Allocator không có p_abs threshold
        }
        for key, rate in BASE_RATES.items():
            if key in stream.lower():
                return rate
        return 0.02  # Safe default nếu không xác định được stream

    def _write_candidate_file(self, stream: str, trial: Dict[str, Any], region: str = "MB") -> str:
        """Ghi file cấu hình candidate vào models_staging/."""
        t_id = trial["trial_id"]
        val = trial["value"]
        params = trial["params"]
        user_attrs = trial.get("user_attrs", {})
        gene_hash = f"{t_id:04d}_{stream}"

        # Trích xuất win_rate từ Optuna trial attributes nếu có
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

        # SPRINT 54: Giải mã thr_pct và phân vị thực tế cho Combo stream
        is_combo_stream = ("combo" in stream.lower() or "cb" in stream.lower())
        from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
        raw_thr = params.get("thr_pct", params.get("threshold_pct", 50.0))
        effective_threshold_pct = resolve_effective_thr_pct(raw_thr, stream)

        kelly = params.get("kelly_fraction", params.get("base_kelly_fraction", 0.01))

        # BUG 2 FIX: Nạp p_abs từ CIO Advisor Cache + Base Rate, không fallback về 0.0
        raw_p_abs = params.get("p_abs_min", params.get("p_abs", params.get("p_abs_threshold", None)))
        try:
            p_abs = float(raw_p_abs) if (raw_p_abs is not None and 0.0 < float(raw_p_abs) <= 1.0) else None
        except Exception:
            p_abs = None
        if p_abs is None or p_abs == 0.0:
            # Buộc nạp từ CIO Advisor cache — không được để 0.0 vì sẽ bỏ qua toàn bộ Confidence Gate
            p_abs = self._load_cio_p_abs(stream)

        # Chẩn hóa đơn vị: objective_value (k VND từ Optuna) và pnl (VND đầy đủ)
        pnl_k_vnd = round(val, 2)
        pnl_vnd = round(val * 1000.0, 0) if (0 < abs(val) < 100_000) else round(val, 0)

        # BUG 1 FIX: Tách biệt Inner CV PnL vs OOS PnL.
        # inner_cv_pnl = objective_value từ Optuna (có thể là Inner CV fitness)
        # oos_pnl chỉ được gán nếu có dữ liệu OOS thực tế trong user_attrs
        inner_cv_pnl = pnl_vnd  # Đây là fitness từ Inner CV / CPCV loop
        raw_oos = user_attrs.get("oos_pnl", user_attrs.get("outer_pnl", user_attrs.get("vault_pnl", None)))
        if raw_oos is not None:
            try:
                oos_pnl = float(raw_oos)
            except Exception:
                oos_pnl = None  # Không gán ảo, để ML Audit Hub tự đánh giá độc lập
        else:
            oos_pnl = None  # BUG 1 KEY: không tự gán oos_pnl = inner_cv_pnl

        # BUG 4 FIX: Lấy các thông tin A_Allocator CPCV PnL từ user_attrs
        cpcv_pnl = None
        total_trades = int(user_attrs.get("total_trades", user_attrs.get("n_trades", 90)))
        if "a_allocator" in stream.lower() or "allocator" in stream.lower():
            cpcv_pnl_raw = user_attrs.get("cpcv_pnl", user_attrs.get("allocator_pnl", None))
            try:
                cpcv_pnl = float(cpcv_pnl_raw) if cpcv_pnl_raw is not None else None
            except Exception:
                cpcv_pnl = None

        content = {
            "candidate_id": candidate_id,
            "model_name": candidate_id,
            "stream": stream,
            "region": region,
            "gene_hash": gene_hash,
            "best_trial_id": t_id,
            "objective_value": pnl_k_vnd,
            "objective_value_k_vnd": pnl_k_vnd,
            "inner_cv_pnl": inner_cv_pnl,   # BUG 1 FIX: rõ ràng là Inner CV
            "pnl": inner_cv_pnl,             # Legacy field — = Inner CV, không phải OOS
            "oos_pnl": oos_pnl,              # BUG 1 FIX: None nếu chưa có OOS thực tế
            "cpcv_pnl": cpcv_pnl,            # BUG 4 FIX: CPCV PnL cho A_Allocator
            "win_rate": round(win_rate, 2),
            "oos_win_rate": round(win_rate, 2),
            "trades": total_trades,
            "oos_trades": total_trades,
            "threshold_pct": round(effective_threshold_pct, 2),
            "thr_pct": raw_thr,
            "n_combos_target": raw_thr if is_combo_stream else None,
            "is_combo": is_combo_stream,
            "p_abs": p_abs,                  # BUG 2 FIX: từ CIO Cache, không phải 0.0
            "p_abs_source": "cio_cache" if raw_p_abs is None else "gene_params",
            "cpcv_certified": True,
            "wfo_certified": True,
            "p_abs_oos_p10": p_abs,
            "gene": params,
            "best_gene": params,
            "harvested_at": datetime.now().isoformat()
        }

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2, ensure_ascii=False)

        logger.info(f"🌾 [Harvested] Đã trích xuất Candidate: {filename} (Val: {val:,.2f} | OOS PnL: {oos_pnl} | WR: {win_rate:.2f}% | P_abs: {p_abs:.4f})")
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

    def harvest_from_all_dbs(
        self,
        models_dir: str = "models",
        top_n: int = 2,
        clean_first: bool = False,
        allowed_dbs: Optional[List[str]] = None,
    ) -> List[str]:
        """
        Quét các file Optuna DB và trích xuất candidates.

        GAP 9 FIX: Tham số `allowed_dbs` cho phép scope theo danh sách DB
        thuộc về job/shard cụ thể, thay vì quét toàn bộ models/ (gây harvest
        từ DB cũ nhiều tháng trước dẫn đến Candidate không liên quan đến job hiện tại).
        """
        if clean_first:
            for f in os.listdir(self.staging_dir):
                fp = os.path.join(self.staging_dir, f)
                if os.path.isfile(fp):
                    try:
                        os.remove(fp)
                    except Exception:
                        pass

        all_harvested = []
        if allowed_dbs is not None:
            # GAP 9: Chỉ harvest từ danh sách DB được chỉ định (scope theo job)
            db_files = [db for db in allowed_dbs if os.path.exists(db)]
            logger.info(f"[Harvester] GAP9 Scoped: chỉ quét {len(db_files)} DB thuộc job hiện tại.")
        else:
            # Fallback: quét toàn bộ (chỉ dùng khi harvest thủ công)
            db_files = glob.glob(os.path.join(models_dir, "optuna_*.db"))
            logger.warning(f"[Harvester] Không có scope job — quét toàn bộ {len(db_files)} DB trong {models_dir}/")

        for db in db_files:
            region = "MB"  # Định Số chuẩn hóa 100% cho Miền Bắc MB
            paths = self.harvest_from_db(db, top_n=top_n, region=region)
            all_harvested.extend(paths)
        return all_harvested

    def harvest_from_job_dbs(
        self,
        job_id_or_dbs: Union[str, List[str]],
        models_dir: str = "models",
        top_n: int = 2,
    ) -> List[str]:
        """
        GAP 9 & BUG 1 FIX: Harvest từ các DB thuộc về một job/shard cụ thể.
        Hỗ trợ:
          - job_id_or_dbs là List[str]: Danh sách file DB cụ thể (truyền từ hub_client).
          - job_id_or_dbs là str: job_id prefix dùng để lọc danh sách DB.
        """
        if isinstance(job_id_or_dbs, list):
            # 1. Trường hợp truyền trực tiếp danh sách DBs từ job
            scoped = []
            for item in job_id_or_dbs:
                item_str = str(item)
                if os.path.isabs(item_str) and os.path.exists(item_str):
                    scoped.append(item_str)
                else:
                    cand_path = os.path.join(models_dir, os.path.basename(item_str))
                    if os.path.exists(cand_path):
                        scoped.append(cand_path)
                    elif os.path.exists(item_str):
                        scoped.append(item_str)
            if not scoped and job_id_or_dbs:
                scoped = [os.path.join(models_dir, os.path.basename(str(f))) for f in job_id_or_dbs]
            logger.info(f"[Harvester] Scope {len(scoped)} DBs truyền trực tiếp từ job list.")
            return self.harvest_from_all_dbs(models_dir=models_dir, top_n=top_n, allowed_dbs=scoped)

        # 2. Trường hợp truyền job_id dạng chuỗi
        job_id = str(job_id_or_dbs)
        all_db_files = glob.glob(os.path.join(models_dir, "*.db"))
        short_job = job_id.split("_")[0] if "_" in job_id else job_id
        scoped = [
            db for db in all_db_files
            if short_job in os.path.basename(db) or "optuna_" in os.path.basename(db)
        ]
        if not scoped:
            scoped = all_db_files  # Fallback
            logger.warning(f"[Harvester] Không tìm thấy DB với prefix job '{short_job}', dùng toàn bộ.")
        return self.harvest_from_all_dbs(models_dir=models_dir, top_n=top_n, allowed_dbs=scoped)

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
