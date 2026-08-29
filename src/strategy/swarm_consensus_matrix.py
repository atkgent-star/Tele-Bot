"""
Swarm Genetic Harvester & 100-D Cross-Sectional Tensor Matrix (Sprint 51 - Epic 1)
Tự động thu hoạch toàn bộ Gene từ 15 Grand Champions + 500 Swarm Sub-Champions + M8 Consensus,
và xây dựng ma trận đặc trưng bầy đàn 100 chiều (00-99) cho từng phiên giao dịch.
"""

import os
import glob
import json
import logging
import numpy as np
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class SwarmGeneticHarvester:
    """
    Trình thu hoạch Gene Bầy Đàn (Swarm Genetic Harvester).
    Nạp toàn bộ Grand Champions từ models_champion/, Sub-Champions từ registry,
    và nạp tín hiệu Meta-Ensemble từ M8 Consensus model.
    """

    def __init__(
        self,
        champions_dir: str = "models_champion",
        registry_path: str = "cache/swarm_subchampions_registry.json",
        m8_path: str = "cache/models/m8_consensus_latest.pkl",
        active_only: bool = True,
        min_pnl: float = 0.0
    ):
        self.champions_dir = champions_dir
        self.registry_path = registry_path
        self.m8_path = m8_path
        self.active_only = active_only
        self.min_pnl = min_pnl
        self.total_active_champions = 0
        self.total_quarantined_champions = 0
        self._cached_genes: Optional[Dict[str, Any]] = None

    def harvest_all_genes(self, force_reload: bool = False) -> Dict[str, Any]:
        """
        Quét và trả về toàn bộ Gene của Grand Champions, Sub-Champions và M8.
        """
        if self._cached_genes is not None and not force_reload:
            return self._cached_genes

        grand_champs = self._load_grand_champions()
        sub_champs = self._load_sub_champions()
        m8_consensus = self._load_m8_consensus()

        self._cached_genes = {
            "grand_champions": grand_champs,
            "sub_champions": sub_champs,
            "m8_consensus": m8_consensus,
            "total_grand_champions": len(grand_champs),
            "total_active_champions": self.total_active_champions,
            "total_quarantined_champions": self.total_quarantined_champions,
            "total_sub_champions": len(sub_champs),
            "m8_available": m8_consensus is not None
        }

        logger.info(
            f"[SWARM HARVESTER] Đã thu hoạch {len(grand_champs)} Grand Champions (Active: {self.total_active_champions}, Quarantined: {self.total_quarantined_champions}), "
            f"{len(sub_champs)} Sub-Champions, M8 Available: {self._cached_genes['m8_available']}"
        )
        return self._cached_genes

    def _load_grand_champions(self) -> List[Dict[str, Any]]:
        """Quét và chuẩn hóa các file json trong models_champion/ với bộ lọc Active / Quarantine."""
        if not os.path.exists(self.champions_dir):
            logger.warning(f"[SWARM HARVESTER] Thư mục {self.champions_dir} không tồn tại.")
            self.total_active_champions = 0
            self.total_quarantined_champions = 0
            return []

        champ_files = glob.glob(os.path.join(self.champions_dir, "*.json"))
        champions = []
        self.total_active_champions = 0
        self.total_quarantined_champions = 0

        # Đọc cấu hình tick chọn nếu ở thư mục mặc định models_champion
        selected_set = None
        if self.champions_dir == "models_champion":
            trade_cfg_path = "config/trade_champions.json"
            if os.path.exists(trade_cfg_path):
                try:
                    with open(trade_cfg_path, "r", encoding="utf-8") as f:
                        cfg = json.load(f)
                    s_list = cfg.get("selected_models", [])
                    if isinstance(s_list, list) and s_list:
                        selected_set = set(s_list)
                except Exception:
                    pass

        for fpath in champ_files:
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)

                fname = os.path.basename(fpath)
                champ_id = data.get("champion_id", fname.replace(".json", "").replace("_threshold", ""))
                
                # Trích xuất stream và region từ tên file hoặc content
                stream = data.get("stream", self._infer_stream(fname))
                region = data.get("region", self._infer_region(fname))
                pnl = float(data.get("oos_pnl", data.get("pnl", self._infer_pnl(fname))))
                threshold_pct = int(data.get("threshold_pct", data.get("best_gene", {}).get("thr_pct", 95)))
                folds = int(data.get("n_folds", data.get("folds", 5)))
                cpcv_certified = bool(data.get("cpcv_certified", False))

                # Phân loại trạng thái Active vs Quarantined theo cơ chế Tick chọn
                if selected_set is not None:
                    is_ticked = any(s in fname or s in champ_id or s == stream for s in selected_set)
                    is_active = is_ticked and (pnl > self.min_pnl)
                else:
                    # Mặc định: bỏ tick các model có PnL <= min_pnl
                    is_active = pnl > self.min_pnl

                if is_active:
                    status = "ACTIVE"
                    self.total_active_champions += 1
                    # Tính trọng số W = 2^(folds-1) hoặc điểm phân hạng
                    if "n_folds" in data or "folds" in data:
                        weight = float(2 ** max(0, folds - 1))
                    elif cpcv_certified or pnl > 10000:
                        weight = 4.0
                    else:
                        weight = 2.0
                else:
                    status = "QUARANTINED"
                    self.total_quarantined_champions += 1
                    weight = 0.0

                # Nếu active_only=True thì chỉ lấy các active champions
                if self.active_only and not is_active:
                    continue

                champions.append({
                    "champion_id": champ_id,
                    "file_name": fname,
                    "stream": stream,
                    "region": region,
                    "pnl": pnl,
                    "threshold_pct": threshold_pct,
                    "best_gene": data.get("best_gene", {}),
                    "weight": weight,
                    "status": status,
                    "wfo_certified": data.get("wfo_certified", False),
                    "cpcv_certified": cpcv_certified,
                    "p_abs": data.get("p_abs_oos_p10", 0.50)
                })
            except Exception as e:
                logger.debug(f"[SWARM HARVESTER] Bỏ qua file {fpath}: {e}")

        return champions

    def _load_sub_champions(self) -> List[Dict[str, Any]]:
        """Nạp danh sách Sub-Champions từ registry."""
        if not os.path.exists(self.registry_path):
            return []
        try:
            with open(self.registry_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and "subchampions" in data:
                return data["subchampions"]
            return []
        except Exception as e:
            logger.warning(f"[SWARM HARVESTER] Không đọc được sub-champions registry: {e}")
            return []

    def _load_m8_consensus(self) -> Optional[Dict[str, Any]]:
        """Nạp M8 Consensus model nếu tồn tại."""
        if os.path.exists(self.m8_path):
            try:
                import pickle
                with open(self.m8_path, "rb") as f:
                    m8_model = pickle.load(f)
                return {"model": m8_model, "path": self.m8_path, "status": "LOADED"}
            except Exception as e:
                logger.warning(f"[SWARM HARVESTER] Lỗi nạp M8 model: {e}")
                return None
        return None

    def get_active_grand_champions(self, region: str = "MB") -> Dict[str, Dict[str, Any]]:
        """
        Lấy Grand Champion tốt nhất (PnL cao nhất) cho từng stream của một vùng (Region).
        """
        all_champs = self._load_grand_champions()
        active_map: Dict[str, Dict[str, Any]] = {}

        for champ in all_champs:
            if champ["region"] != region:
                continue
            st = champ["stream"]
            if st not in active_map or champ["pnl"] > active_map[st]["pnl"]:
                active_map[st] = champ

        return active_map

    @staticmethod
    def _infer_stream(filename: str) -> str:
        name_lower = filename.lower()
        if "combo4" in name_lower or "cb4" in name_lower or "xien4" in name_lower:
            return "combo4"
        if "combo3" in name_lower or "cb3" in name_lower or "xien3" in name_lower:
            return "combo3"
        if "combo2" in name_lower or "cb2" in name_lower or "xien2" in name_lower:
            return "combo2"
        if "top3" in name_lower or "match3" in name_lower:
            return "top3" if "top3" in name_lower else "match3"
        if "top2" in name_lower:
            return "top2"
        if "match2" in name_lower:
            return "match2"
        return "match2"

    @staticmethod
    def _infer_region(filename: str) -> str:
        name_upper = filename.upper()
        if "MT" in name_upper:
            return "MT"
        if "MN" in name_upper:
            return "MN"
        return "MB"

    @staticmethod
    def _infer_pnl(filename: str) -> float:
        try:
            if "_win_" in filename:
                part = filename.split("_win_")[-1]
                val_str = part.split("_")[0].split(".")[0]
                return float(val_str)
        except Exception:
            pass
        return 0.0


class SwarmConsensusMatrix:
    """
    Bộ xây dựng Ma Trận Đồng Thuận Bầy Đàn (100-D Number-Level Tensor Matrix).
    Biến đổi phân phối xác suất của toàn bộ các Base Models và Sub-Champions
    thành ma trận không gian 100 con số (00-99) cùng các tín hiệu giao thoa Alpha.
    """

    def __init__(self, harvester: Optional[SwarmGeneticHarvester] = None):
        self.harvester = harvester or SwarmGeneticHarvester()
        self.feature_names: List[str] = [
            "mean_proba",
            "max_proba",
            "min_proba",
            "std_proba",
            "reciprocal_rank_sum",
            "weighted_consensus_vote",
            "top1_vote_count",
            "top3_vote_count",
            "top5_vote_count",
            "top7_vote_count",
            "inter_m2_cb2_m2_t2",
            "inter_m1_t3_m2_cb2",
            "inter_m1_cb1_m2_cb2",
            "super_sniper_top2",
            "vote_count_ge_2",
            "vote_count_ge_3",
            "consensus_score"
        ]
        # Thêm 16 đặc trưng regime nếu có
        for i in range(16):
            self.feature_names.append(f"regime_dim_{i}")

    def compute_number_tensor(
        self,
        model_predictions: Dict[str, np.ndarray],
        date: Optional[str] = None,
        regime_vector: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        Tính toán ma trận 100 dòng cho 100 con số (00-99).
        
        Args:
            model_predictions: Dict[model_name -> np.ndarray(shape=(100,))]
            date: Ngày giao dịch (YYYY-MM-DD)
            regime_vector: Vector 16 chiều Market Regime (tuỳ chọn)
            
        Returns:
            Dict chứa tensor_matrix (100, N_FEATURES), feature_names, number_ranks, synergy_signals
        """
        if not model_predictions:
            logger.warning("[SWARM MATRIX] Không có model_predictions, trả về ma trận zeros.")
            tensor = np.zeros((100, len(self.feature_names)), dtype=np.float32)
            return {
                "tensor_matrix": tensor,
                "feature_names": self.feature_names,
                "number_ranks": list(range(100)),
                "synergy_signals": {}
            }

        n_models = len(model_predictions)
        proba_matrix = np.zeros((n_models, 100), dtype=np.float32)
        model_names = list(model_predictions.keys())

        # Nạp ma trận dự đoán và tính rank per model
        rank_matrix = np.zeros((n_models, 100), dtype=np.int32)
        for m_idx, name in enumerate(model_names):
            p = np.asarray(model_predictions[name], dtype=np.float32)
            if len(p) != 100:
                p = np.resize(p, 100)
            proba_matrix[m_idx, :] = p
            # Rank giảm dần: vị trí 1 là xác suất cao nhất
            order = np.argsort(-p)
            ranks = np.empty_like(order)
            ranks[order] = np.arange(1, 101)
            rank_matrix[m_idx, :] = ranks

        # Khởi tạo ma trận kết quả 100 con số
        n_features = len(self.feature_names)
        tensor = np.zeros((100, n_features), dtype=np.float32)

        # 1. Thống kê cơ bản per number
        tensor[:, 0] = np.mean(proba_matrix, axis=0)       # mean_proba
        tensor[:, 1] = np.max(proba_matrix, axis=0)        # max_proba
        tensor[:, 2] = np.min(proba_matrix, axis=0)        # min_proba
        tensor[:, 3] = np.std(proba_matrix, axis=0)        # std_proba
        tensor[:, 4] = np.sum(1.0 / rank_matrix, axis=0)  # reciprocal_rank_sum

        # 2. Weighted consensus vote
        # Trích xuất trọng số W cho từng model nếu có từ harvester
        weights = np.ones(n_models, dtype=np.float32)
        active_genes = self.harvester.get_active_grand_champions()
        for m_idx, name in enumerate(model_names):
            for st, champ in active_genes.items():
                if champ.get("champion_id") in name or st in name.lower():
                    weights[m_idx] = champ.get("weight", 1.0)
                    break
        norm_weights = weights / (np.sum(weights) + 1e-8)
        tensor[:, 5] = np.sum(proba_matrix * norm_weights[:, None], axis=0)  # weighted_consensus_vote

        # 3. Vote Counts
        tensor[:, 6] = np.sum(rank_matrix == 1, axis=0)   # top1_vote_count
        tensor[:, 7] = np.sum(rank_matrix <= 3, axis=0)   # top3_vote_count
        tensor[:, 8] = np.sum(rank_matrix <= 5, axis=0)   # top5_vote_count
        tensor[:, 9] = np.sum(rank_matrix <= 7, axis=0)   # top7_vote_count

        # 4. Nhận diện các mô hình chủ chốt để tính giao thoa
        m1_top3_idx = self._find_model_idx(model_names, ["m1_top3", "top3"])
        m2_cb2_idx  = self._find_model_idx(model_names, ["m2_combo2", "m2_cb2", "combo2"])
        m2_t2_idx   = self._find_model_idx(model_names, ["m2_top2", "top2"])
        m1_cb1_idx  = self._find_model_idx(model_names, ["m1_combo2", "m1_cb2"])
        m1_t2_idx   = self._find_model_idx(model_names, ["m1_top2"])

        # Chỉ số giao thoa
        # inter_m2_cb2_m2_t2: Top 3 của cả m2_combo2 và m2_top2
        if m2_cb2_idx is not None and m2_t2_idx is not None:
            c1 = rank_matrix[m2_cb2_idx, :] <= 3
            c2 = rank_matrix[m2_t2_idx, :] <= 3
            tensor[:, 10] = (c1 & c2).astype(np.float32)

        # inter_m1_t3_m2_cb2: Top 3 của cả m1_top3 và m2_combo2
        if m1_top3_idx is not None and m2_cb2_idx is not None:
            c1 = rank_matrix[m1_top3_idx, :] <= 3
            c2 = rank_matrix[m2_cb2_idx, :] <= 3
            tensor[:, 11] = (c1 & c2).astype(np.float32)

        # inter_m1_cb1_m2_cb2: Top 3 của cả m1_combo2 và m2_combo2
        if m1_cb1_idx is not None and m2_cb2_idx is not None:
            c1 = rank_matrix[m1_cb1_idx, :] <= 3
            c2 = rank_matrix[m2_cb2_idx, :] <= 3
            tensor[:, 12] = (c1 & c2).astype(np.float32)

        # super_sniper_top2: Top 7 của top3, m1_top2 và m2_top2
        if m1_top3_idx is not None and m2_t2_idx is not None:
            c1 = rank_matrix[m1_top3_idx, :] <= 7
            c2 = rank_matrix[m2_t2_idx, :] <= 7
            c3 = rank_matrix[m1_t2_idx, :] <= 7 if m1_t2_idx is not None else c2
            tensor[:, 13] = (c1 & c2 & c3).astype(np.float32)

        # vote_count_ge_2 (Top 5 >= 2) và vote_count_ge_3 (Top 7 >= 3)
        tensor[:, 14] = (tensor[:, 8] >= 2).astype(np.float32)
        tensor[:, 15] = (tensor[:, 9] >= 3).astype(np.float32)

        # 5. Điểm đồng thuận tổng hợp (consensus_score)
        # Kết hợp weighted vote + rank reciprocal + synergy bonus
        tensor[:, 16] = (
            tensor[:, 5] * 0.5 + 
            (tensor[:, 4] / (np.max(tensor[:, 4]) + 1e-8)) * 0.3 + 
            tensor[:, 10] * 0.1 + 
            tensor[:, 13] * 0.1
        )

        # 6. Ghép 16-D Market Regime Vectors nếu có
        if regime_vector is not None and len(regime_vector) >= 16:
            r_vec = np.asarray(regime_vector[:16], dtype=np.float32)
            tensor[:, 17:33] = r_vec[None, :]

        # 7. Xếp hạng 100 con số từ cao xuống thấp
        number_ranks = list(np.argsort(-tensor[:, 16]))

        # 8. Trích xuất danh sách tín hiệu Synergy đặc biệt
        alpha_king_m2 = [int(i) for i in np.where(tensor[:, 10] > 0.5)[0]]
        super_sniper = [int(i) for i in np.where(tensor[:, 13] > 0.5)[0]]
        t3_combo_synergy = [int(i) for i in np.where(tensor[:, 11] > 0.5)[0]]

        synergy_signals = {
            "alpha_king_match2": alpha_king_m2,
            "super_sniper_top2": super_sniper,
            "t3_combo_synergy": t3_combo_synergy,
            "top_consensus_numbers": number_ranks[:10]
        }

        return {
            "tensor_matrix": tensor,
            "feature_names": self.feature_names,
            "number_ranks": number_ranks,
            "synergy_signals": synergy_signals
        }

    @staticmethod
    def _find_model_idx(model_names: List[str], keywords: List[str]) -> Optional[int]:
        for kw in keywords:
            for idx, name in enumerate(model_names):
                if kw in name.lower():
                    return idx
        return None
