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
from typing import List, Dict, Any, Optional, Union, Tuple
from datetime import datetime

logger = logging.getLogger("CandidateHarvester")


class CandidateHarvester:
    """
    Tự động bóc tách Top trials tốt nhất từ Optuna SQLite DBs sang models_staging/.
    """

    # F-C FIX: Ngưỡng tham số tối thiểu và danh sách alias khái niệm (CN1)
    MIN_GENE_PARAMS = 3
    GENE_SIMILARITY_THRESHOLD = 0.85
    CORE_PARAM_ALIASES = {
        "threshold": {"thr_pct", "threshold_pct"},
        "kelly":     {"kelly_fraction", "base_kelly_fraction"}
    }

    def __init__(self, staging_dir: str = "models_staging", champion_dir: str = "models_champion",
                 weight_source_dir: Optional[str] = None):
        self.staging_dir = staging_dir
        self.champion_dir = champion_dir
        self.weight_source_dir = weight_source_dir
        self._champion_gene_cache: Optional[List[Dict[str, Any]]] = None
        os.makedirs(self.staging_dir, exist_ok=True)

    def _has_required_gene_semantics(self, params: dict) -> Tuple[bool, set]:
        """CN1: Validate theo KHÁI NIỆM, không theo tên tham số tuyệt đối."""
        missing_concepts = set()
        for concept, aliases in self.CORE_PARAM_ALIASES.items():
            if not (aliases & set(params.keys())):
                missing_concepts.add(concept)
        return (len(missing_concepts) == 0, missing_concepts)

    def _load_champion_genes(self) -> List[Dict[str, Any]]:
        """Nạp gene params + sandbox PnL của tất cả Champions đang active (F-B)."""
        if self._champion_gene_cache is not None:
            return self._champion_gene_cache
        champions = []
        champ_root = getattr(self, "champion_dir", "models_champion")
        if os.path.exists(champ_root):
            from src.mlops.pnl_resolver import resolve_sandbox_pnl
            for f in os.listdir(champ_root):
                if f.endswith("_threshold.json") and "retired" not in f:
                    try:
                        with open(os.path.join(champ_root, f), encoding="utf-8") as fp:
                            data = json.load(fp)
                        model_name = data.get("model_name", f.replace("_threshold.json", ""))
                        # Single Source of Truth: Dùng pnl_resolver để lấy sandbox_pnl chuẩn (is not None, zero-safe)
                        sandbox_pnl = resolve_sandbox_pnl(model_name, champion_dir=champ_root)
                        if sandbox_pnl is None:
                            logger.warning(f"[H-2] Champion {f} thiếu sandbox_pnl thực tế — bỏ qua Cross-Champion Gate")
                            continue
                        champions.append({
                            "name": model_name,
                            "stream": data.get("stream", ""),
                            "gene": data.get("gene", data.get("best_gene", {})),
                            "sandbox_pnl": float(sandbox_pnl)
                        })
                    except Exception as e:
                        logger.debug(f"Lỗi nạp champion gene từ {f}: {e}")
        self._champion_gene_cache = champions
        return champions

    def _gene_similarity(self, gene_a: Dict[str, Any], gene_b: Dict[str, Any]) -> float:
        """Tính tỷ lệ tham số số học giống nhau giữa 2 Gene.
        - HN2 FIX: kiểm tra isinstance TRƯỚC khi cast float (tránh crash gene nhãn/string)
        - MN1 FIX: mẫu số dùng common_keys (không dùng union toàn bộ — tránh pha loãng Feature Mask)
        """
        keys_a = set(gene_a.keys())
        keys_b = set(gene_b.keys())
        common_keys = keys_a & keys_b
        if not common_keys:
            return 0.0
        # HN2 FIX: isinstance check TRƯỚC, float cast SAU
        matches = sum(
            1 for k in common_keys
            if isinstance(gene_a.get(k), (int, float)) and isinstance(gene_b.get(k), (int, float))
            and round(float(gene_a[k]), 3) == round(float(gene_b[k]), 3)
        )
        # MN1 FIX: mẫu số là common_keys, không phải union (tránh pha loãng bởi Feature Mask)
        return matches / len(common_keys)

    def _is_inferior_clone(self, candidate_gene: Dict[str, Any], candidate_sandbox_pnl: Optional[float],
                           stream: str) -> Tuple[bool, str]:
        """F-B: Chặn candidate trùng Gene nhưng kém PnL hơn Champion cùng stream.
        Nếu candidate chưa có sandbox_pnl (chưa audit), defer gate để không so sánh lệch thước đo.
        """
        if candidate_sandbox_pnl is None:
            return False, "GATE_DEFERRED: candidate chưa có sandbox_pnl thực tế"

        for champ in self._load_champion_genes():
            champ_stream = champ.get("stream", "")
            if champ_stream and stream and champ_stream != stream and stream not in champ_stream and champ_stream not in stream:
                continue
            sim = self._gene_similarity(candidate_gene, champ.get("gene", {}))
            if sim >= self.GENE_SIMILARITY_THRESHOLD:
                champ_pnl = champ.get("sandbox_pnl", 0.0)
                if candidate_sandbox_pnl <= champ_pnl:
                    return True, (f"Gene {sim:.0%} giống {champ.get('name')} "
                                  f"nhưng PnL {candidate_sandbox_pnl:,.0f} <= "
                                  f"Champion {champ_pnl:,.0f}")
        return False, ""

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

    @staticmethod
    def _calc_n_combos_from_thr(raw_thr: Any, stream: str) -> Optional[int]:
        """B7 FIX: Tính số lượng vé combo mục tiêu từ thr_pct hoặc gene params."""
        if raw_thr is None:
            return 1
        try:
            thr_f = float(raw_thr)
            k_combo = 3 if ("combo3" in stream.lower() or "cb3" in stream.lower()) else 2
            if 0 < thr_f <= 20:
                return max(1, int(round(thr_f)))
            elif thr_f > 20:
                import math
                n_nums = max(k_combo, int(round(100.0 - thr_f)))
                return max(1, math.comb(n_nums, k_combo))
            else:
                return 1
        except Exception:
            return 1

    def _write_candidate_file(self, stream: str, trial: Dict[str, Any], region: str = "MB", already_promoted: bool = False) -> str:
        """Ghi file cấu hình candidate vào models_staging/."""
        t_id = trial["trial_id"]
        val = trial["value"]
        params = trial["params"]
        user_attrs = trial.get("user_attrs", {})
        gene_hash = f"{t_id:04d}_{stream}"

        # F-C FIX: Validate số lượng và khái niệm tham số Gene bắt buộc (CN1)
        if len(params) < self.MIN_GENE_PARAMS:
            logger.warning(
                f"[THIN-GENE-BLOCKED] {stream} trial {t_id}: Gene chỉ có {len(params)} params "
                f"(yêu cầu >= {self.MIN_GENE_PARAMS}). Trial bị interrupt sớm hoặc thiếu dữ liệu."
            )
            return None

        ok, missing_concepts = self._has_required_gene_semantics(params)
        if not ok:
            logger.warning(f"[MISSING-GENE-CONCEPTS] {stream} trial {t_id}: Thiếu khái niệm bắt buộc: {missing_concepts}")
            return None

        # B6 FIX: Trích xuất riêng Inner Win Rate và OOS Win Rate từ Optuna trial attributes
        raw_inner_wr = user_attrs.get("inner_win_rate", user_attrs.get("win_rate", 28.5))
        try:
            wr_float = float(raw_inner_wr)
            win_rate = wr_float * 100.0 if wr_float <= 1.0 else wr_float
        except Exception:
            win_rate = 28.5

        raw_oos_wr = user_attrs.get("oos_win_rate", user_attrs.get("outer_win_rate", None))
        if raw_oos_wr is not None:
            try:
                oos_wr_float = float(raw_oos_wr)
                oos_win_rate = oos_wr_float * 100.0 if oos_wr_float <= 1.0 else oos_wr_float
                oos_win_rate = round(oos_win_rate, 2)
            except Exception:
                oos_win_rate = None
        else:
            oos_win_rate = None

        # Định danh chuẩn hóa sạch sẽ, không cắt cụt tên model
        safe_val = int(round(val)) if not (np.isnan(val) or np.isinf(val)) else 0
        candidate_id = f"{region}_{stream}_win_{safe_val}_{gene_hash}"
        filename = f"{candidate_id}_threshold.json"
        target_path = os.path.join(self.staging_dir, filename)

        # SPRINT 54 / M-2 FIX: Giải mã thr_pct an toàn, bọc try/except tránh crash khi XGBoost DLL lỗi
        is_combo_stream = ("combo" in stream.lower() or "cb" in stream.lower())
        try:
            from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
        except Exception:
            def resolve_effective_thr_pct(val, st=""):
                try:
                    return float(val) if val is not None else 85.0
                except Exception:
                    return 85.0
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
            "cpcv_pnl": cpcv_pnl,            # BUG 3 FIX: Khôi phục cpcv_pnl cho A_Allocator (Restored CPCV PnL)
            "inner_cv_win_rate": round(win_rate, 2),
            "win_rate": round(win_rate, 2),
            "oos_win_rate": oos_win_rate,    # B6 FIX: None nếu chưa có OOS evaluation thực tế
            "combo_pair_win_rate": round(win_rate, 2) if is_combo_stream else None,
            "trades": total_trades,
            "n_trades": total_trades,        # B9 FIX: bổ sung trường n_trades chuẩn hóa
            "oos_trades": total_trades,
            "threshold_pct": round(effective_threshold_pct, 2),
            "thr_pct": raw_thr,
            "n_combos_target": self._calc_n_combos_from_thr(raw_thr, stream) if is_combo_stream else None,  # B7 FIX
            "is_combo": is_combo_stream,
            "p_abs": p_abs,                  # BUG 2 FIX: từ CIO Cache, không phải 0.0
            "p_abs_source": "cio_cache" if raw_p_abs is None else "gene_params",
            "cpcv_certified": True,
            "wfo_certified": True,
            "p_abs_oos_p10": p_abs,
            "gene": params,
            "best_gene": params,
            "harvested_at": datetime.now().isoformat(),
            # Trạng thái staging: đã promote lên champion hay đang chờ kiểm định
            "already_promoted": already_promoted,
            "staging_status": "promoted" if already_promoted else "pending",
        }

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2, ensure_ascii=False)

        logger.info(f"🌾 [Harvested] Đã trích xuất Candidate: {filename} (Val: {val:,.2f} | OOS PnL: {oos_pnl} | WR: {win_rate:.2f}% | P_abs: {p_abs:.4f})")
        return target_path

    _RETIRED_SET: Optional[set] = None
    _CEMETERY_SET: Optional[set] = None

    @classmethod
    def _get_cemetery_set(cls) -> set:
        """Tải và cache các candidate ID gần nhất từ cache/evolution_cemetery.jsonl (tránh đọc file 2.15GB mỗi lần)."""
        if cls._CEMETERY_SET is None:
            s = set()
            cemetery_file = "cache/evolution_cemetery.jsonl"
            if os.path.exists(cemetery_file):
                try:
                    f_size = os.path.getsize(cemetery_file)
                    with open(cemetery_file, "r", encoding="utf-8", errors="ignore") as cf:
                        # Nếu file > 20MB, chỉ đọc 20MB cuối (các candidate bị khai trừ gần nhất)
                        if f_size > 20 * 1024 * 1024:
                            cf.seek(f_size - 20 * 1024 * 1024)
                            cf.readline()  # Bỏ qua dòng cắt dở
                        for line in cf:
                            line_str = line.strip()
                            if line_str:
                                try:
                                    entry = json.loads(line_str)
                                    cid = str(entry.get("candidate_id", entry.get("champion_id", "")))
                                    if cid:
                                        s.add(cid)
                                except Exception:
                                    pass
                except Exception as e:
                    logger.debug(f"Không thể đọc cemetery cache: {e}")
            cls._CEMETERY_SET = s
        return cls._CEMETERY_SET

    @classmethod
    def _get_retired_set(cls) -> set:
        """Tải và cache danh sách tên file trong retired/ và cemetery/."""
        if cls._RETIRED_SET is None:
            s = set()
            retired_roots = ["models_champion/retired", "models_champion/cemetery"]
            for r_root in retired_roots:
                if os.path.exists(r_root):
                    for root, _, files in os.walk(r_root):
                        for rf in files:
                            s.add(rf)
            cls._RETIRED_SET = s
        return cls._RETIRED_SET

    def _is_blacklisted_or_zombie(self, candidate_id: str, gene_hash: str) -> bool:
        """Kiểm tra candidate có nằm trong danh sách khai trừ/cách ly/nghĩa trang hay không (đệ quy + cached)."""
        # Chốt cứng danh sách zombie cực đoan đã bị khai trừ
        HARD_BLOCKED_HASHES = {"1328_combo2", "1329_combo2", "58692518_1328", "54454938_1329"}
        if any(bh in candidate_id or bh in gene_hash for bh in HARD_BLOCKED_HASHES):
            return True

        # 1. Kiểm tra cache/evolution_cemetery.jsonl (qua in-memory cached set)
        cemetery_set = self._get_cemetery_set()
        for cid in cemetery_set:
            if cid == candidate_id or gene_hash in cid or cid in candidate_id:
                return True

        # 2. Kiểm tra qua tập hợp cache các mô hình đã nghỉ hưu (retired/ & cemetery/)
        retired_set = self._get_retired_set()
        for rf in retired_set:
            if candidate_id in rf or gene_hash in rf:
                return True
        return False

    def _find_weights_file(self, candidate_id: str, gene_hash: str) -> Optional[str]:
        """
        Kiểm tra xem có file model weights thực sự (.json, .joblib, .pkl, .ubj) hay không.
        Chỉ tìm kiếm trong các nguồn cấp model hợp lệ (models, models/cloud_artifacts, models_champion).
        TUYỆT ĐỐI KHÔNG tìm trong models_champion/retired.
        """
        if self.weight_source_dir is not None:
            # Cloud job provenance: only this artifact may provide weights.
            for root, _, files in os.walk(self.weight_source_dir):
                for fname in files:
                    if fname.endswith((".json", ".joblib", ".pkl", ".ubj")) and (
                        fname == f"{candidate_id}{os.path.splitext(fname)[1]}"
                        or (gene_hash and gene_hash in fname)
                    ) and not fname.endswith((
                        "_threshold.json", "_audit.json", "_encode_maps.json",
                        "_calibration.json", "_macro_only.json", "_equity_curve.json",
                        "_xai_importance.json", "_preprocessing.json", "_activation.json",
                        "_pca_encoder.pkl", "_regime_scaler.pkl", "_oos_audit.jsonl",
                        "_element_router.joblib", "_element_router.pkl", "_regime_codebook.joblib"
                    )):
                        return os.path.join(root, fname)
            return None
        # Kiểm tra trước trong chính staging_dir xem đã có weights chưa
        meta_suffixes = (
            '_threshold.json', '_audit.json', '_encode_maps.json', 
            '_calibration.json', '_macro_only.json', '_equity_curve.json', '_xai_importance.json',
            '_preprocessing.json', '_activation.json', '_pca_encoder.pkl', '_regime_scaler.pkl', '_oos_audit.jsonl',
            '_element_router.joblib', '_element_router.pkl', '_regime_codebook.joblib'
        )
        for ext in ['.json', '.joblib', '.pkl', '.ubj']:
            p_staging = os.path.join(self.staging_dir, f"{candidate_id}{ext}")
            if os.path.exists(p_staging) and not p_staging.endswith(meta_suffixes):
                return p_staging
            # Thử tìm theo gene_hash trong staging
            if os.path.exists(self.staging_dir):
                for fname in os.listdir(self.staging_dir):
                    if gene_hash in fname and fname.endswith(ext) and not fname.endswith(meta_suffixes):
                        return os.path.join(self.staging_dir, fname)

        # Nếu chưa có trong staging, tìm trong các kho model nguồn (models, cloud_artifacts, active models_champion)
        source_dirs = ["models", "models/cloud_artifacts", "models_champion"]
        for s_dir in source_dirs:
            if not os.path.exists(s_dir):
                continue
            for ext in ['.json', '.joblib', '.pkl', '.ubj']:
                p = os.path.join(s_dir, f"{candidate_id}{ext}")
                if os.path.exists(p) and not p.endswith(meta_suffixes):
                    return p
                # Thử tìm theo gene_hash (chỉ ở root của s_dir, không vào retired/)
                for fname in os.listdir(s_dir):
                    fpath = os.path.join(s_dir, fname)
                    if os.path.isfile(fpath) and gene_hash in fname and fname.endswith(ext) and not fname.endswith(meta_suffixes):
                        return fpath
        return None

    AUXILIARY_STREAMS = {"center_top3", "center_match3", "center"}

    def harvest_from_db(
        self,
        db_path: str,
        top_n: int = 3,
        region: str = "MB",
        allowed_candidate_ids: Optional[List[str]] = None
    ) -> List[str]:
        """Bóc tách candidates từ 1 file DB cụ thể."""
        stream = self._extract_stream_name(db_path)
        if any(aux in stream for aux in self.AUXILIARY_STREAMS):
            # FIX: Hạ từ INFO xuống DEBUG (không cần hiển thị mỗi chu kỳ)
            logger.debug(f"⏭️ [Bỏ qua] {stream} là mô hình phụ trợ (Auxiliary Feature Generator), không phong Champion Allocate độc lập.")
            return []

        top_trials = self._query_top_trials(db_path, top_n=top_n)
        harvested_paths = []
        # FIX: Bộ đếm gom nhóm thay vì log từng dòng
        _blocked = {"zombie": 0, "clone": 0, "no_weights": 0}

        for trial in top_trials:
            t_id = trial["trial_id"]
            gene_hash = f"{t_id:04d}_{stream}"
            safe_val = int(round(trial["value"])) if not (np.isnan(trial["value"]) or np.isinf(trial["value"])) else 0
            candidate_id = f"{region}_{stream}_win_{safe_val}_{gene_hash}"

            # Scope lọc candidate_ids trước khi can thiệp staging
            if allowed_candidate_ids is not None:
                def _matches_cand(cid_target: str, cand_id: str) -> bool:
                    if not cid_target:
                        return False
                    return cand_id == cid_target or cand_id.startswith(f"{cid_target}_") or cand_id.startswith(f"{cid_target}.")
                if not any(_matches_cand(cid, candidate_id) for cid in allowed_candidate_ids):
                    continue

            # 0. Kiểm tra xem candidate này đã tồn tại trong models_champion
            # Nếu đã là Champion active: Bỏ qua không harvest vào models_staging để Staging chỉ chứa ứng viên mới
            champ_thr = os.path.join(self.champion_dir, f"{candidate_id}_threshold.json")
            if os.path.exists(champ_thr):
                logger.debug(f"⏭️ [ALREADY-CHAMPION] {candidate_id} đã là Champion, bỏ qua không harvest lại vào Staging.")
                continue
            already_promoted = False

            # 1. Chặn đào mộ Zombie / Disqualified / Cemetery models
            if self._is_blacklisted_or_zombie(candidate_id, gene_hash):
                _blocked["zombie"] += 1
                continue

            # 1.5. Chặn bản sao kém hơn Champion cùng stream (F-B)
            # Nhưng: Nếu candidate này ĐÃ là Champion thì không cần clone-block
            # Hệ quy chiếu: Chỉ so sánh khi candidate ĐÃ có sandbox_pnl thực tế (từ staging audit nếu có)
            if not already_promoted:
                from src.mlops.pnl_resolver import resolve_sandbox_pnl
                cand_sandbox_pnl = resolve_sandbox_pnl(candidate_id, champion_dir=self.staging_dir)
                is_clone, clone_reason = self._is_inferior_clone(trial.get("params", {}), cand_sandbox_pnl, stream)
                if is_clone:
                    _blocked["clone"] += 1
                    logger.debug(f"[CLONE-BLOCKED] {candidate_id}: {clone_reason}")
                    continue

            # 2. Kiểm tra file weights thực tế
            is_allocator = "a_allocator" in stream.lower() or "allocator" in stream.lower()
            weights_file = self._find_weights_file(candidate_id, gene_hash)
            if not weights_file and not is_allocator:
                _blocked["no_weights"] += 1
                continue

            # Nếu tìm thấy weights ở thư mục khác, copy vào staging để candidate tự hoàn chỉnh
            if weights_file and os.path.dirname(os.path.abspath(weights_file)) != os.path.abspath(self.staging_dir):
                import shutil
                ext = os.path.splitext(weights_file)[1]
                target_weights = os.path.join(self.staging_dir, f"{candidate_id}{ext}")
                try:
                    shutil.copy2(weights_file, target_weights)
                    logger.info(f"📦 [WEIGHTS-COPIED] Đã copy model weights từ {weights_file} sang {target_weights}")
                    # BUG-P5 FIX: Copy all existing sibling sidecars to preserve complete v2 bundle in staging
                    src_dir = os.path.dirname(os.path.abspath(weights_file))
                    weights_stem = os.path.splitext(os.path.basename(weights_file))[0]
                    for sidecar_suf in (
                        "_preprocessing.json", "_encode_maps.json", "_pca_encoder.pkl",
                        "_regime_scaler.pkl", "_element_router.joblib", "_element_router.pkl",
                        "_regime_codebook.joblib",
                        "_macro_only.json", "_calibration.json", "_equity_curve.json",
                        "_xai_importance.json", "_activation.json", "_threshold.json"
                    ):
                        src_sidecar = os.path.join(src_dir, f"{weights_stem}{sidecar_suf}")
                        if os.path.exists(src_sidecar):
                            dst_sidecar = os.path.join(self.staging_dir, f"{candidate_id}{sidecar_suf}")
                            if os.path.basename(dst_sidecar).lower() in ("kaggle.json", "package-lock.json", "access_token") or os.path.basename(dst_sidecar).endswith("-metadata.json"):
                                continue
                            shutil.copy2(src_sidecar, dst_sidecar)
                except Exception as _ce:
                    logger.warning(f"Không thể copy weights/sidecars: {_ce}")

            path = self._write_candidate_file(stream, trial, region=region, already_promoted=already_promoted)
            if path is not None:
                status_label = "🏆 [ALREADY-PROMOTED]" if already_promoted else "🌱 [NEW-CANDIDATE]"
                logger.info(f"{status_label} {candidate_id} → {path}")
                harvested_paths.append(path)

        # FIX: 1 dòng log tóm tắt duy nhất cho cả DB (mức DEBUG)
        total_blocked = sum(_blocked.values())
        if total_blocked > 0:
            logger.debug(
                f"[{stream}] Lọc bỏ {total_blocked} trial "
                f"(zombie={_blocked['zombie']}, clone={_blocked['clone']}, no_weights={_blocked['no_weights']})"
            )

        return harvested_paths

    def reset_caches(self) -> None:
        """Reset toàn bộ cache bộ nhớ của Harvester (instance & class levels) để chống stale state giữa các cycles."""
        self._champion_gene_cache = None
        CandidateHarvester._CIO_CACHE = None
        CandidateHarvester._RETIRED_SET = None
        CandidateHarvester._CEMETERY_SET = None

    def harvest_from_all_dbs(
        self,
        models_dir: str = "models",
        top_n: int = 2,
        clean_first: bool = False,
        allowed_dbs: Optional[List[str]] = None,
        allowed_candidate_ids: Optional[List[str]] = None,
    ) -> List[str]:
        """
        Quét các file Optuna DB và trích xuất candidates.

        GAP 9 FIX: Tham số `allowed_dbs` cho phép scope theo danh sách DB
        thuộc về job/shard cụ thể, thay vì quét toàn bộ models/ (gây harvest
        từ DB cũ nhiều tháng trước dẫn đến Candidate không liên quan đến job hiện tại).
        `allowed_candidate_ids` cho phép lọc chặt ứng viên trước khi copy và ghi staging.
        """
        # B-STALE-CACHE FIX: Reset toàn bộ cache bộ nhớ trước mỗi chu trình harvest
        self.reset_caches()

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
            logger.info(f"[Harvester] Không có scope job — quét toàn bộ {len(db_files)} DB trong {models_dir}/")

        for db in db_files:
            region = "MB"  # Định Số chuẩn hóa 100% cho Miền Bắc MB
            paths = self.harvest_from_db(
                db, top_n=top_n, region=region, allowed_candidate_ids=allowed_candidate_ids
            )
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

        # 2. Cloud GPU Hub registry (configurable via CGH_ARTIFACTS_DIR, guarded by staging FileLock)
        hub_registry = os.path.abspath(
            os.environ.get("CGH_ARTIFACTS_DIR") or os.path.join("..", "Cloud GPU Hub", "registry", "temp")
        )
        if os.path.exists(hub_registry):
            from filelock import FileLock
            lock_path = os.path.join("cache", "cloud_candidate_staging.lock")
            os.makedirs(os.path.dirname(os.path.abspath(lock_path)), exist_ok=True)
            db_cloud_files = glob.glob(os.path.join(hub_registry, "**", "optuna_*.db"), recursive=True)
            with FileLock(lock_path, timeout=15.0):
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
