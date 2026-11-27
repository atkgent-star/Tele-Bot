"""
Autonomous Multi-Target Combinatorial Portfolio Engine (Sprint 51 - Epic 2)
Tự động khai phá hiệp đồng giao thoa (Set Synergy Miner) và sinh danh mục tối ưu
cho cả 6 Targets: Top2, Top3, Match2, CB2, CB3, CB4 theo chuẩn Payout Offline.
"""

import logging
import itertools
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum

from src.strategy.evolutionary_gym import get_payout_config

logger = logging.getLogger(__name__)

MAX_CENTERS_PER_TAIL = 2


class TargetType(str, Enum):
    """Các mã định danh Target chuẩn hóa theo Taxonomy của dự án."""
    TOP2 = "top2"
    TOP3 = "top3"
    MATCH2 = "match2"
    MATCH3 = "match3"
    CB2 = "cb2"
    CB3 = "cb3"
    CB4 = "cb4"


@dataclass
class TargetAllocationResult:
    """Kết quả phân bổ vốn và lệnh cho một Target cụ thể."""
    target_type: str
    orders: List[Dict[str, Any]] = field(default_factory=list)
    total_cost: float = 0.0
    expected_pnl: float = 0.0
    expected_roi: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class CombinatorialPortfolioEngine:
    """
    Bộ Giải Danh Mục Đa Mục Tiêu & Khai Phá Giao Thoa Alpha.
    Tự động hóa hoàn toàn các phân tích thủ công H3-H6 thành thuật toán
    tối ưu hóa tổ hợp có kỳ vọng toán học dương (EV > 0).
    """

    # Sanity probability ceiling per stream (Trần xác suất hợp lý chặn raw uncalibrated logits)
    PROBABILITY_CEILING = {
        TargetType.TOP2: 0.15,
        TargetType.TOP3: 0.03,
        TargetType.MATCH2: 0.65,
        TargetType.MATCH3: 0.25,
        TargetType.CB2: 0.45,
        TargetType.CB3: 0.25,
        TargetType.CB4: 0.15,
    }

    def __init__(
        self,
        region: str = "MB",
        mode: str = "offline",
        payout_cfg: Optional[Dict[str, Any]] = None
    ):
        self.region = region
        self.mode = mode
        self.payout_cfg = payout_cfg or get_payout_config(region, bookmaker=mode)
        self._init_payout_parameters()

    def _init_payout_parameters(self):
        """Trích xuất chi phí và tỷ lệ thưởng từ cấu hình."""
        cfg = self.payout_cfg
        self.top2_cost = float(cfg.get("top2_cost", 10.0))
        self.top2_payout = float(cfg.get("top2_payout", 700.0))
        
        self.top3_cost = float(cfg.get("top3_cost", 10.0))
        self.top3_payout = float(cfg.get("top3_payout", 4000.0))
        
        self.match2_cost = float(cfg.get("match2_cost", 115.0))
        self.match2_payout = float(cfg.get("match2_payout", 400.0))
        
        self.match3_cost = float(cfg.get("match3_cost", 115.0))
        self.match3_payout = float(cfg.get("match3_payout", 2000.0))
        
        self.cb2_cost = float(cfg.get("combo2_cost", cfg.get("cb2_cost", 50.0)))
        self.cb2_payout = float(cfg.get("combo2_payout", cfg.get("cb2_payout", 800.0)))
        
        self.cb3_cost = float(cfg.get("combo3_cost", cfg.get("cb3_cost", 50.0)))
        self.cb3_payout = float(cfg.get("combo3_payout", cfg.get("cb3_payout", 3650.0)))
        
        self.cb4_cost = float(cfg.get("combo4_cost", cfg.get("cb4_cost", 50.0)))
        self.cb4_payout = float(cfg.get("combo4_payout", cfg.get("cb4_payout", 10000.0)))

    def get_breakeven_thresholds(self) -> Dict[str, float]:
        """
        Tính toán xác suất hòa vốn lý thuyết cho cả 6 Targets:
        Breakeven = Cost / Payout
        """
        return {
            TargetType.TOP2: self.top2_cost / (self.top2_payout + 1e-8),
            TargetType.TOP3: self.top3_cost / (self.top3_payout + 1e-8),
            TargetType.MATCH2: self.match2_cost / (self.match2_payout + 1e-8),
            TargetType.MATCH3: self.match3_cost / (self.match3_payout + 1e-8),
            TargetType.CB2: self.cb2_cost / (self.cb2_payout + 1e-8),
            TargetType.CB3: self.cb3_cost / (self.cb3_payout + 1e-8),
            TargetType.CB4: self.cb4_cost / (self.cb4_payout + 1e-8),
        }

    def solve_top2(
        self,
        tensor_result: Dict[str, Any],
        base_budget_vnd: float = 75_000.0,
        bankroll: Optional[float] = None,
        **kwargs
    ) -> TargetAllocationResult:
        """
        Sinh danh mục Top 2 (Giải Đặc Biệt):
        - Cô lập stream_probas (REC-28): Không nhận xác suất từ stream khác.
        - Lọc nghiêm ngặt EV > 0: Sub-breakeven EV bị loại bỏ 100%.
        """
        stream_probas = tensor_result.get("stream_probas")
        if stream_probas is not None:
            top2_arr = stream_probas.get("top2")
            if top2_arr is None:
                return TargetAllocationResult(
                    target_type=TargetType.TOP2,
                    orders=[],
                    total_cost=0.0,
                    expected_pnl=0.0,
                    expected_roi=0.0,
                    metadata={"reason": "NO_CALIBRATED_TOP2_MODEL", "selection_count": 0}
                )
            probas_map = np.asarray(top2_arr, dtype=float)
        else:
            tensor = tensor_result.get("tensor_matrix")
            probas_map = tensor[:, 0] if tensor is not None else np.zeros(100)

        # Sanity Ceiling Guard for Top2 (Chặn xác suất bất thường > 0.15)
        if len(probas_map) > 0 and float(np.max(probas_map)) > self.PROBABILITY_CEILING[TargetType.TOP2]:
            logger.warning(
                f"[SANITY-CEILING] Top2 max proba {float(np.max(probas_map)):.4f} "
                f"> {self.PROBABILITY_CEILING[TargetType.TOP2]:.2f} -> NO_TRADE"
            )
            return TargetAllocationResult(
                target_type=TargetType.TOP2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "PROBABILITY_SANITY_CEILING_EXCEEDED", "selection_count": 0}
            )

        ranks = tensor_result.get("number_ranks", list(range(100)))
        synergy = tensor_result.get("synergy_signals", {})
        super_snipers = synergy.get("super_sniper_top2", [])

        # Chỉ xét các số có xác suất dương
        valid_ranks = [int(n) for n in range(100) if probas_map[n] > 0]
        valid_ranks.sort(key=lambda n: probas_map[n], reverse=True)

        if not valid_ranks:
            return TargetAllocationResult(
                target_type=TargetType.TOP2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "NO_POSITIVE_EV", "selection_count": 0}
            )

        top_candidates = valid_ranks[:3]
        for sn in super_snipers:
            if sn not in top_candidates and len(top_candidates) < 5 and probas_map[sn] > 0:
                top_candidates.append(int(sn))

        raw_orders = []
        for idx, num in enumerate(top_candidates):
            p = float(probas_map[num])
            is_super = num in super_snipers

            if is_super or idx == 0:
                cost_vnd = 40_000.0
                role = "SUPER_SNIPER" if is_super else "BACH_THU"
            elif idx == 1:
                cost_vnd = 20_000.0
                role = "TAM_THU_2"
            else:
                cost_vnd = 15_000.0
                role = "TAM_THU_3"

            unit_cost = cost_vnd
            unit_payout = (cost_vnd / self.top2_cost) * self.top2_payout
            ev = p * unit_payout - unit_cost

            raw_orders.append({
                "number": int(num),
                "selection": f"{num:02d}",
                "cost_vnd": cost_vnd,
                "proba": p,
                "expected_value": ev,
                "role": role
            })

        # Lọc nghiêm ngặt EV > 0
        positive_orders = [o for o in raw_orders if o["expected_value"] > 0.0]
        if not positive_orders:
            return TargetAllocationResult(
                target_type=TargetType.TOP2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "NO_POSITIVE_EV", "selection_count": 0}
            )

        total_cost = sum(o["cost_vnd"] for o in positive_orders)
        expected_pnl = sum(o["expected_value"] for o in positive_orders)
        expected_roi = (expected_pnl / (total_cost + 1e-8)) * 100.0

        return TargetAllocationResult(
            target_type=TargetType.TOP2,
            orders=positive_orders,
            total_cost=total_cost,
            expected_pnl=expected_pnl,
            expected_roi=expected_roi,
            metadata={"selection_count": len(positive_orders), "payout_ratio": f"1:{int(self.top2_payout / self.top2_cost)}"}
        )

    def solve_top3(
        self,
        tensor_result: Dict[str, Any],
        top_tail_count: int = 1,
        stake_per_3d_vnd: float = 1_000.0,
        max_centers_per_tail: int = 2,
        bankroll: Optional[float] = None,
        **kwargs
    ) -> TargetAllocationResult:
        """
        Sinh danh mục Top 3 (3 Chữ Số):
        Chỉ chọn lọc 1-2 Chữ Số Tâm (Center Digit) có xác suất/hiệp đồng cao nhất.
        Cô lập stream_probas (chỉ đọc top3 hoặc top2 hợp chuẩn) và lọc cứng EV > 0.
        """
        ranks = tensor_result.get("number_ranks", list(range(100)))
        tensor = tensor_result.get("tensor_matrix")
        synergy = tensor_result.get("synergy_signals", {})
        predicted_centers = synergy.get("top_center_digits", {})

        stream_probas = tensor_result.get("stream_probas")
        is_direct_top3 = False
        if stream_probas is not None:
            top3_arr = stream_probas.get("top3")
            top2_arr = stream_probas.get("top2")
            if top3_arr is None and top2_arr is None:
                return TargetAllocationResult(
                    target_type=TargetType.TOP3,
                    orders=[],
                    total_cost=0.0,
                    expected_pnl=0.0,
                    expected_roi=0.0,
                    metadata={"reason": "NO_CALIBRATED_TOP3_MODEL", "tail_count": 0, "tickets_count": 0}
                )
            if top3_arr is not None:
                probas_map = np.asarray(top3_arr, dtype=float)
                is_direct_top3 = True
                if len(probas_map) > 0 and float(np.max(probas_map)) > self.PROBABILITY_CEILING[TargetType.TOP3]:
                    logger.warning(
                        f"[SANITY-CEILING] Top3 max proba {float(np.max(probas_map)):.4f} "
                        f"> {self.PROBABILITY_CEILING[TargetType.TOP3]:.2f} -> NO_TRADE"
                    )
                    return TargetAllocationResult(
                        target_type=TargetType.TOP3,
                        orders=[],
                        total_cost=0.0,
                        expected_pnl=0.0,
                        expected_roi=0.0,
                        metadata={"reason": "PROBABILITY_SANITY_CEILING_EXCEEDED", "tail_count": 0, "tickets_count": 0}
                    )
            else:
                probas_map = np.asarray(top2_arr, dtype=float)
                if len(probas_map) > 0 and float(np.max(probas_map)) > self.PROBABILITY_CEILING[TargetType.TOP2]:
                    logger.warning(
                        f"[SANITY-CEILING] Top2 fallback max proba {float(np.max(probas_map)):.4f} "
                        f"> {self.PROBABILITY_CEILING[TargetType.TOP2]:.2f} -> NO_TRADE"
                    )
                    return TargetAllocationResult(
                        target_type=TargetType.TOP3,
                        orders=[],
                        total_cost=0.0,
                        expected_pnl=0.0,
                        expected_roi=0.0,
                        metadata={"reason": "PROBABILITY_SANITY_CEILING_EXCEEDED", "tail_count": 0, "tickets_count": 0}
                    )
        else:
            probas_map = tensor[:, 0] if tensor is not None else np.zeros(100)

        valid_ranks = [int(n) for n in range(100) if probas_map[n] > 0]
        valid_ranks.sort(key=lambda n: probas_map[n], reverse=True)
        selected_tails = valid_ranks[:top_tail_count]
        if not selected_tails:
            return TargetAllocationResult(
                target_type=TargetType.TOP3,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "NO_POSITIVE_EV", "tail_count": 0, "tickets_count": 0, "strategy": "selective_centers"}
            )

        raw_orders = []
        for tail in selected_tails:
            tail_str = f"{tail:02d}"
            base_p = float(probas_map[tail])

            # Lấy danh sách tâm được mô hình dự báo ưu tiên
            candidate_centers = predicted_centers.get(tail, [])
            if not candidate_centers:
                best_c1 = int(synergy.get("best_center_digit", int(tail_str[0])))
                best_c2 = (best_c1 + 5) % 10  # Tâm Shadow đối xứng
                candidate_centers = [(best_c1, 0.25), (best_c2, 0.20)]

            candidate_centers = candidate_centers[:max_centers_per_tail]

            for center_digit, center_p in candidate_centers:
                selection_3d = f"{center_digit}{tail_str}"
                cost_vnd = stake_per_3d_vnd
                p_3d = base_p if is_direct_top3 else (base_p * center_p)
                if p_3d > self.PROBABILITY_CEILING[TargetType.TOP3]:
                    logger.warning(f"[SANITY-CEILING] Top3 p_3d {p_3d:.4f} > {self.PROBABILITY_CEILING[TargetType.TOP3]:.2f} -> skip {selection_3d}")
                    continue
                payout_vnd = (cost_vnd / self.top3_cost) * self.top3_payout
                # Exact EV formula (Kỳ vọng toán học chuẩn)
                ev = p_3d * payout_vnd - cost_vnd

                raw_orders.append({
                    "selection": selection_3d,
                    "tail": int(tail),
                    "center_digit": int(center_digit),
                    "cost_vnd": cost_vnd,
                    "proba": p_3d,
                    "expected_value": ev,
                    "role": "SELECTIVE_CENTER_DIGIT"
                })

        # Lọc cứng chỉ giữ lệnh EV > 0
        orders = [o for o in raw_orders if o["expected_value"] > 0.0]
        total_cost = sum(o["cost_vnd"] for o in orders)
        expected_pnl = sum(o["expected_value"] for o in orders)
        expected_roi = (expected_pnl / total_cost * 100.0) if total_cost > 0 else 0.0
        meta = {"tail_count": len(selected_tails), "tickets_count": len(orders), "strategy": "selective_centers"}
        if not orders:
            meta["reason"] = "NO_POSITIVE_EV"

        return TargetAllocationResult(
            target_type=TargetType.TOP3,
            orders=orders,
            total_cost=total_cost,
            expected_pnl=expected_pnl,
            expected_roi=expected_roi,
            metadata=meta
        )

    def solve_match2(
        self,
        tensor_result: Dict[str, Any],
        base_stake_contracts: int = 5,
        sniper_stake_contracts: int = 15,
        bankroll: Optional[float] = None,
        **kwargs
    ) -> TargetAllocationResult:
        """
        Sinh danh mục Match 2 (Combo 27 giải):
        - Cô lập stream_probas (REC-28): Không nhận xác suất từ stream khác.
        - Lọc nghiêm ngặt EV > 0 (REC-28): Xóa bỏ hoàn toàn nới lỏng breakeven_p * 0.95.
        """
        stream_probas = tensor_result.get("stream_probas")
        if stream_probas is not None:
            match2_arr = stream_probas.get("match2")
            if match2_arr is None:
                return TargetAllocationResult(
                    target_type=TargetType.MATCH2,
                    orders=[],
                    total_cost=0.0,
                    expected_pnl=0.0,
                    expected_roi=0.0,
                    metadata={"reason": "NO_CALIBRATED_MATCH2_MODEL", "total_contracts": 0}
                )
            probas_map = np.asarray(match2_arr, dtype=float)
        else:
            tensor = tensor_result.get("tensor_matrix")
            probas_map = tensor[:, 0] if tensor is not None else np.zeros(100)

        # Sanity Ceiling Guard for Match2 (Chặn xác suất bất thường > 0.65)
        if len(probas_map) > 0 and float(np.max(probas_map)) > self.PROBABILITY_CEILING[TargetType.MATCH2]:
            logger.warning(
                f"[SANITY-CEILING] Match2 max proba {float(np.max(probas_map)):.4f} "
                f"> {self.PROBABILITY_CEILING[TargetType.MATCH2]:.2f} -> NO_TRADE"
            )
            return TargetAllocationResult(
                target_type=TargetType.MATCH2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "PROBABILITY_SANITY_CEILING_EXCEEDED", "total_contracts": 0}
            )

        ranks = tensor_result.get("number_ranks", list(range(100)))
        synergy = tensor_result.get("synergy_signals", {})
        alpha_kings = synergy.get("alpha_king_match2", [])

        valid_ranks = [int(n) for n in range(100) if probas_map[n] > 0]
        valid_ranks.sort(key=lambda n: probas_map[n], reverse=True)

        if not valid_ranks:
            return TargetAllocationResult(
                target_type=TargetType.MATCH2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "NO_POSITIVE_EV", "total_contracts": 0}
            )

        top_numbers = valid_ranks[:7]
        for ak in alpha_kings:
            if ak not in top_numbers and probas_map[ak] > 0:
                top_numbers.append(int(ak))

        cost_per_contract = (self.match2_cost / 5.0) * 1_000.0      # 23k per 1 diem
        payout_per_contract = (self.match2_payout / 5.0) * 1_000.0  # 80k per 1 diem per hit
        # Match2 settles MULTI_HIT_PER_NUMBER across 27 draws: E[hits | hits >= 1] = 0.27 / (1 - 0.99**27) ~= 1.135912
        match2_multi_hit_factor = 0.27 / (1.0 - (0.99 ** 27))
        effective_payout_per_contract = payout_per_contract * match2_multi_hit_factor

        raw_orders = []
        for num in top_numbers:
            p = float(probas_map[num])
            is_alpha_king = num in alpha_kings

            if is_alpha_king:
                contracts = base_stake_contracts + sniper_stake_contracts
                role = "ALPHA_KING_SNIPER"
            elif num == valid_ranks[0]:
                contracts = base_stake_contracts + 10
                role = "TOP1_SNIPER"
            else:
                contracts = base_stake_contracts
                role = "BASE_FLOW_P95"

            cost_vnd = contracts * cost_per_contract
            ev = contracts * (p * effective_payout_per_contract - cost_per_contract)

            raw_orders.append({
                "number": int(num),
                "selection": f"{num:02d}",
                "contracts": contracts,
                "cost_vnd": cost_vnd,
                "proba": p,
                "expected_value": ev,
                "role": role
            })

        # Lọc nghiêm ngặt EV > 0 (REC-28: Sub-breakeven EV must NOT emit orders)
        positive_orders = [o for o in raw_orders if o["expected_value"] > 0.0]
        if not positive_orders:
            return TargetAllocationResult(
                target_type=TargetType.MATCH2,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"reason": "NO_POSITIVE_EV", "total_contracts": 0}
            )

        total_cost = sum(o["cost_vnd"] for o in positive_orders)
        expected_pnl = sum(o["expected_value"] for o in positive_orders)
        expected_roi = (expected_pnl / (total_cost + 1e-8)) * 100.0

        return TargetAllocationResult(
            target_type=TargetType.MATCH2,
            orders=positive_orders,
            total_cost=total_cost,
            expected_pnl=expected_pnl,
            expected_roi=expected_roi,
            metadata={"total_contracts": sum(o.get("contracts", 0) for o in positive_orders)}
        )

    def solve_combo(
        self,
        tensor_result: Dict[str, Any],
        combo_size: int = 2,
        max_candidates: int = 6,
        stake_per_combo_vnd: float = 20_000.0,
        bankroll: Optional[float] = None,
        **kwargs
    ) -> TargetAllocationResult:
        """
        Sinh tổ hợp Combo (CB2, CB3, CB4):
        Cô lập stream_probas, dùng shrinkage <= 0.90, EV = p*payout - cost và lọc cứng EV > 0.
        """
        if combo_size == 2:
            target_type = TargetType.CB2
            unit_cost = self.cb2_cost
            unit_payout = self.cb2_payout
            stake_vnd = 50_000.0
        elif combo_size == 3:
            target_type = TargetType.CB3
            unit_cost = self.cb3_cost
            unit_payout = self.cb3_payout
            stake_vnd = 20_000.0
        elif combo_size == 4:
            target_type = TargetType.CB4
            unit_cost = self.cb4_cost
            unit_payout = self.cb4_payout
            stake_vnd = 10_000.0
        else:
            raise ValueError(f"Không hỗ trợ combo_size = {combo_size}")

        ranks = tensor_result.get("number_ranks", list(range(100)))
        tensor = tensor_result.get("tensor_matrix")
        stream_probas = tensor_result.get("stream_probas")

        if stream_probas is not None:
            stream_key = f"cb{combo_size}"
            p_vec = stream_probas.get(stream_key)
            if p_vec is None:
                p_vec = stream_probas.get("match2")
            if p_vec is None:
                return TargetAllocationResult(
                    target_type=target_type,
                    orders=[],
                    total_cost=0.0,
                    expected_pnl=0.0,
                    expected_roi=0.0,
                    metadata={"reason": "NO_CALIBRATED_COMBO_MODEL", "combos_evaluated": 0, "combos_selected": 0}
                )
            probas_map = np.asarray(p_vec, dtype=float)
            valid_candidates = [int(n) for n in range(100) if probas_map[n] > 0]
            valid_candidates.sort(key=lambda n: probas_map[n], reverse=True)
        else:
            probas_map = tensor[:, 0] if tensor is not None else np.zeros(100)
            valid_candidates = [int(n) for n in ranks if tensor is not None and tensor[n, 0] > 0]

        candidates = valid_candidates[:max_candidates]

        if len(candidates) < combo_size:
            return TargetAllocationResult(
                target_type=target_type,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"combos_evaluated": 0, "combos_selected": 0, "reason": "NO_POSITIVE_EV"}
            )

        orders = []
        total_cost = 0.0
        expected_pnl = 0.0

        # Sinh các tổ hợp C(K, combo_size) - Lọc bằng Vector Cosine Similarity (Sprint 52 Task 52.6)
        if tensor is not None and len(tensor.shape) == 2 and tensor.shape[1] >= 5:
            try:
                from src.strategy.vector_gene_encoder import filter_combos_by_cosine_similarity
                candidate_strs = [f"{n:02d}" for n in candidates]
                filtered_pairs = filter_combos_by_cosine_similarity(
                    candidate_numbers=candidate_strs,
                    tensor_matrix=tensor,
                    combo_size=combo_size,
                    min_similarity=0.60
                )
                raw_combos = [[int(x) for x in p] for p in filtered_pairs]
                if not raw_combos:
                    raw_combos = list(itertools.combinations(candidates, combo_size))
            except Exception:
                raw_combos = list(itertools.combinations(candidates, combo_size))
        else:
            raw_combos = list(itertools.combinations(candidates, combo_size))

        evaluated_combos = []
        ceiling = self.PROBABILITY_CEILING[target_type]

        for combo in raw_combos:
            probas = [float(probas_map[num]) for num in combo]
            # Pair shrinkage <= 0.90 per order (Không phóng đại joint probability bằng 1.10)
            joint_p = float(np.prod(probas)) * (0.90 ** (combo_size - 1))
            if joint_p > ceiling:
                logger.warning(f"[SANITY-CEILING] {target_type.value} joint_p {joint_p:.4f} > {ceiling:.2f} -> skip {combo}")
                continue
            joint_p = min(1.0, max(0.0001, joint_p))

            cost_vnd = stake_vnd
            payout_vnd = (cost_vnd / unit_cost) * unit_payout
            # Exact mathematical Expected Value (Không cộng trùng p * cost)
            ev = joint_p * payout_vnd - cost_vnd

            evaluated_combos.append({
                "combo": list(combo),
                "selection": [f"{num:02d}" for num in combo],
                "proba": joint_p,
                "cost_vnd": cost_vnd,
                "payout_vnd": payout_vnd,
                "expected_value": ev,
                "ev_ratio": ev / (cost_vnd + 1e-8)
            })

        # Hard Capital Defense: ONLY keep strictly positive EV combos (Bỏ hoàn toàn fallback EV âm)
        positive_combos = [c for c in evaluated_combos if c["expected_value"] > 0.0]
        positive_combos.sort(key=lambda x: x["expected_value"], reverse=True)
        positive_combos = positive_combos[:5]

        if not positive_combos:
            return TargetAllocationResult(
                target_type=target_type,
                orders=[],
                total_cost=0.0,
                expected_pnl=0.0,
                expected_roi=0.0,
                metadata={"combos_evaluated": len(raw_combos), "combos_selected": 0, "reason": "NO_POSITIVE_EV"}
            )

        for c in positive_combos:
            orders.append({
                "combo": c["combo"],
                "selection": c["selection"],
                "cost_vnd": c["cost_vnd"],
                "proba": c["proba"],
                "expected_value": c["expected_value"],
                "payout_ratio": f"1:{int(unit_payout / unit_cost)}"
            })
            total_cost += c["cost_vnd"]
            expected_pnl += c["expected_value"]

        expected_roi = (expected_pnl / total_cost * 100.0) if total_cost > 0 else 0.0

        return TargetAllocationResult(
            target_type=target_type,
            orders=orders,
            total_cost=total_cost,
            expected_pnl=expected_pnl,
            expected_roi=expected_roi,
            metadata={"combos_evaluated": len(raw_combos), "combos_selected": len(orders)}
        )

    def solve_all_targets(self, tensor_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Tổng hợp toàn bộ danh mục 6 Targets thành 1 Master Portfolio duy nhất.
        """
        top2_res = self.solve_top2(tensor_result)
        top3_res = self.solve_top3(tensor_result)
        match2_res = self.solve_match2(tensor_result)
        cb2_res = self.solve_combo(tensor_result, combo_size=2)
        cb3_res = self.solve_combo(tensor_result, combo_size=3)
        cb4_res = self.solve_combo(tensor_result, combo_size=4)

        total_cost = (
            top2_res.total_cost +
            top3_res.total_cost +
            match2_res.total_cost +
            cb2_res.total_cost +
            cb3_res.total_cost +
            cb4_res.total_cost
        )

        total_expected_pnl = (
            top2_res.expected_pnl +
            top3_res.expected_pnl +
            match2_res.expected_pnl +
            cb2_res.expected_pnl +
            cb3_res.expected_pnl +
            cb4_res.expected_pnl
        )

        portfolio_roi = (total_expected_pnl / (total_cost + 1e-8)) * 100.0

        return {
            "targets": {
                "top2": top2_res,
                "top3": top3_res,
                "match2": match2_res,
                "cb2": cb2_res,
                "cb3": cb3_res,
                "cb4": cb4_res
            },
            "total_portfolio_cost": total_cost,
            "total_expected_pnl": total_expected_pnl,
            "portfolio_roi": portfolio_roi,
            "summary": {
                "top2_cost": top2_res.total_cost,
                "top3_cost": top3_res.total_cost,
                "match2_cost": match2_res.total_cost,
                "combo_cost": cb2_res.total_cost + cb3_res.total_cost + cb4_res.total_cost
            }
        }


def compute_combo_pnl(
    numbers_bet: List[Any],
    winning_numbers: Any,
    cost_per_leg: float = 1000.0,
    payout_per_leg: float = 10000.0,
    k: int = 2
) -> Dict[str, Any]:
    """
    Combo 2 / Combo 3: Chi phí và PnL tính theo tổ hợp thực tế C(n, k).
    Mỗi tổ hợp con là 1 vé độc lập, cost riêng, chỉ vé trùng khớp mới nhận payout.
    """
    bet_strs = [f"{int(x):02d}" if str(x).isdigit() else str(x) for x in numbers_bet]
    win_set = set(f"{int(x):02d}" if str(x).isdigit() else str(x) for x in winning_numbers)
    
    all_combos = list(itertools.combinations(bet_strs, k))
    n_legs = len(all_combos)
    total_cost = n_legs * cost_per_leg
    n_hits = sum(1 for c in all_combos if set(c).issubset(win_set))
    total_payout = n_hits * payout_per_leg
    net_pnl = total_payout - total_cost

    return {
        "n_legs": n_legs,
        "total_cost": total_cost,
        "n_hits": n_hits,
        "total_payout": total_payout,
        "net_pnl": net_pnl
    }

