"""
A_Allocator 2.0: Autonomous Multi-Target Portfolio Allocator (Sprint 51 - Epic 5)
Facade Master kết nối End-to-End toàn bộ 4 tầng:
1. Swarm Genetic Harvester & 100-D Consensus Tensor Matrix
2. Combinatorial Portfolio Engine (Top2, Top3, Match2, CB2, CB3, CB4)
3. Dynamic Leverage Policy & Risk Governor (MAX_EFFECTIVE_EXPOSURE = 0.15)
4. Production Output & Telegram Reporting Engine (Chuẩn Taxonomy 100%)
"""

import os
import json
import logging
import numpy as np
from typing import Dict, List, Any, Optional, Tuple

from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix, SwarmGeneticHarvester
from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine, TargetType
from src.strategy.dynamic_leverage_policy import (
    DynamicLeveragePolicy,
    TradingMode,
    MAX_EFFECTIVE_EXPOSURE,
    compute_stream_divergence
)

logger = logging.getLogger(__name__)

A_VERSION = "v2.0.0"


class AllocationResult(dict):
    """Kết quả phân bổ vốn, hỗ trợ cả unpack tuple (orders, meta) lẫn dict access chuẩn (REC-28)."""
    def __iter__(self):
        orders = self.get("orders", [])
        meta = self.get("metadata", self)
        return iter([orders, meta])


class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder an toàn cho mọi numpy scalar và array (bắt cả np.bool_)."""
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if hasattr(obj, "item"):  # np.int64, np.float32, np.bool_, np.complex128...
            return obj.item()
        return super().default(obj)


# Constants tập trung ở module level — Nguồn chân lý duy nhất (GENE-2 / M2)
_DEFAULT_ALLOCATOR_POLICY = {
    "base_kelly_fraction": 0.08,
    "divergence_gate": 0.35,
    "regime_gate": 0.40,
    "anti_sniper_gate": 0.50,
    "threshold_pct": 77,
    "synergy_boost_weight": 0.20,
}


class A_Allocator:
    """
    Module A: Autonomous Portfolio Commander (A_Allocator 2.0).
    Tự động hóa hoàn toàn việc học máy, khai phá Alpha Synergy và phân bổ vốn
    cho toàn bộ 6 Targets (Top2, Top3, Match2, CB2, CB3, CB4).
    """

    def _load_champion_gene(self) -> Dict[str, Any]:
        """
        Nạp PolicyGene từ Champion metadata (chỉ nạp khi đã vượt qua Two-Tier Soft-Gate).
        Fallback an toàn về cấu hình mặc định nếu chưa có Champion Certified.
        """
        champ_path = "models_champion/MB_a_allocator_v2_threshold.json"
        if not os.path.exists(champ_path):
            logger.warning(
                f"⚠️ [A_ALLOCATOR] Chưa có Champion Gene ({champ_path}). "
                f"Đang dùng Policy MẶC ĐỊNH: {_DEFAULT_ALLOCATOR_POLICY}. "
                "Chạy: python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2"
            )
            return {}
        try:
            with open(champ_path, "r", encoding="utf-8") as jf:
                data = json.load(jf)
            if not data.get("two_tier_passed", False):
                logger.warning(
                    f"⚠️ [A_ALLOCATOR] Gene chưa pass Two-Tier Soft-Gate. "
                    f"Đang dùng Policy MẶC ĐỊNH: {_DEFAULT_ALLOCATOR_POLICY}."
                )
                return {}
            gene = data.get("best_gene", {})
            logger.info(
                f"🧬 [A_ALLOCATOR] Đã nạp thành công Champion PolicyGene: "
                f"Kelly={gene.get('base_kelly_fraction')}, DivergenceGate={gene.get('divergence_gate')}, "
                f"ThresholdPct={gene.get('threshold_pct')}%"
            )
            return gene
        except Exception as e:
            logger.warning(f"⚠️ [A_ALLOCATOR] Không thể đọc {champ_path}: {e}")
            return {}

    def __init__(
        self,
        region: str = "MB",
        mode: str = "offline",
        bankroll_vnd: float = 10_000_000.0,
        harvester: Optional[SwarmGeneticHarvester] = None
    ):
        self.region = region.upper()
        self.mode = mode
        self.bankroll_vnd = float(bankroll_vnd)
        self.harvester = harvester or SwarmGeneticHarvester()
        self.matrix_engine = SwarmConsensusMatrix(harvester=self.harvester)
        self.combinatorial_engine = CombinatorialPortfolioEngine(region=self.region, mode=mode)
        
        # S53 GAP2 FIX: Nạp PolicyGene động từ Champion
        self.champion_gene = self._load_champion_gene()
        self.using_default_policy = not bool(self.champion_gene)
        base_kelly = float(self.champion_gene.get("base_kelly_fraction", _DEFAULT_ALLOCATOR_POLICY["base_kelly_fraction"]))
        self._divergence_gate = float(self.champion_gene.get("divergence_gate", _DEFAULT_ALLOCATOR_POLICY["divergence_gate"]))
        self._regime_gate = float(self.champion_gene.get("regime_gate", _DEFAULT_ALLOCATOR_POLICY["regime_gate"]))
        self._anti_sniper_gate = float(self.champion_gene.get("anti_sniper_gate", _DEFAULT_ALLOCATOR_POLICY["anti_sniper_gate"]))
        self._threshold_pct = int(self.champion_gene.get("threshold_pct", _DEFAULT_ALLOCATOR_POLICY["threshold_pct"]))
        self._synergy_boost_weight = float(self.champion_gene.get("synergy_boost_weight", _DEFAULT_ALLOCATOR_POLICY["synergy_boost_weight"]))

        self.leverage_policy = DynamicLeveragePolicy(
            max_exposure_cap=MAX_EFFECTIVE_EXPOSURE,
            base_kelly_fraction=base_kelly
        )
        logger.info(f"🧠 [A_ALLOCATOR 2.0] Khởi tạo thành công cho {self.region} ({self.mode}), Kelly: {base_kelly:.2%}, Bankroll: {self.bankroll_vnd:,.0f} ₫")

    def allocate(
        self,
        model_predictions: Any = None,
        date: Optional[str] = None,
        bankroll_vnd: Optional[float] = None,
        divergence_score: float = 0.15,
        anti_sniper_penalty: float = 1.0,
        regime_score: float = 0.75,
        regime_vector: Optional[np.ndarray] = None,
        bankroll: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Phán quyết phân bổ vốn toàn diện cho cả 6 Targets.
        
        Args:
            model_predictions: Dict[model_name -> proba array (100,)]
            date: Ngày giao dịch (YYYY-MM-DD)
            bankroll_vnd: Tổng quy mô vốn hiện tại
            divergence_score: Điểm phân kỳ giữa các chuyên gia
            anti_sniper_penalty: Điểm phạt chuỗi thua
            regime_score: Điểm chế độ thị trường
            regime_vector: Vector 16 chiều Market Regime
            
        Returns:
            Dict chứa master portfolio, target orders, stance và summary.
        """
        if bankroll is not None and bankroll_vnd is None:
            bankroll_vnd = bankroll
        bankroll = float(bankroll_vnd or self.bankroll_vnd)

        if model_predictions is None:
            model_predictions = kwargs.get("signals", {})

        # REC-28 Guard: Khi dùng default policy và < 2 active audited streams -> Fail-closed NO_TRADE
        if self.using_default_policy:
            active_streams = [k for k in (model_predictions.keys() if isinstance(model_predictions, dict) else []) if not k.startswith("_")]
            if len(active_streams) < 2:
                logger.warning(f"🛑 [A_ALLOCATOR] Default Policy + Active streams < 2 ({len(active_streams)}) -> Fail-closed NO_TRADE.")
                meta = {"reason": "MISSING_ALLOCATOR_V2_POLICY", "is_no_trade": True}
                return AllocationResult({
                    "orders": [],
                    "targets": {},
                    "metadata": meta,
                    "stance": {"mode": "NO_TRADE", "reason": "MISSING_ALLOCATOR_V2_POLICY"},
                    "is_no_trade": True,
                    "reason": "MISSING_ALLOCATOR_V2_POLICY"
                })
            # Conservative budget cap when running without audited v2 policy artifact (Giới hạn vốn bảo thủ khi thiếu policy v2)
            conservative_cap = min(bankroll * 0.02, 100_000.0)
            bankroll = min(bankroll, conservative_cap)
            logger.warning(f"⚠️ [A_ALLOCATOR] Thiếu policy v2 -> áp dụng conservative budget cap: {bankroll:,.0f} VND")

        # 1. Tính toán ma trận đồng thuận bầy đàn 100 số
        tensor_res = self.matrix_engine.compute_number_tensor(
            model_predictions=model_predictions,
            date=date,
            regime_vector=regime_vector
        )

        # FIX BUG #1: Tự động tính toán độ phân kỳ bầy đàn phân tách theo từng luồng (Match2 vs Top2)
        # Loại bỏ hiện tượng std xuyên luồng làm divergence chạm trần 0.80 dẫn tới NO_TRADE giả
        if (divergence_score is None or divergence_score == 0.15) and len(model_predictions) > 1:
            effective_divergence = compute_stream_divergence(model_predictions)
        else:
            effective_divergence = float(divergence_score)

        # 2. Đánh giá trạng thái giao dịch & rủi ro thị trường với Gene đã học
        p_thr = float(self._threshold_pct) / 100.0
        stance = self.leverage_policy.evaluate_trading_stance(
            tensor_result=tensor_res,
            divergence_score=effective_divergence,
            anti_sniper_penalty=anti_sniper_penalty,
            regime_score=regime_score,
            p_abs_threshold=p_thr
        )

        # Áp dụng chốt chặn an toàn PolicyGene Divergence Gate
        if effective_divergence > self._divergence_gate:
            stance["mode"] = TradingMode.NO_TRADE
            stance["leverage_multiplier"] = 0.0
            stance["effective_exposure_fraction"] = 0.0
            stance["risk_gate_passed"] = False
            stance["reason"] = f"Phân kỳ bầy đàn {effective_divergence:.2f} vượt ngưỡng Gene ({self._divergence_gate:.2f}) -> NO_TRADE"

        # 3. Sinh danh mục tối ưu 6 Targets
        raw_portfolio = self.combinatorial_engine.solve_all_targets(tensor_res)

        # 4. Áp dụng đòn bẩy động và trần an toàn vốn
        scaled_portfolio = self.leverage_policy.apply_leverage_to_portfolio(
            master_portfolio=raw_portfolio,
            stance_result=stance,
            bankroll_vnd=bankroll
        )

        # 5. Bổ sung metadata vận hành và Living Regime Context (Sprint 52)
        regime_label = "NORMAL_REGIME"
        entropy_val = None
        drift_flag = False

        if date:
            clean_d = date.replace("-", "")
            r_path = f"cache/regime_state_{clean_d}.json"
            if not os.path.exists(r_path):
                r_path = "cache/regime_state_latest.json"
            if os.path.exists(r_path):
                try:
                    with open(r_path, "r", encoding="utf-8") as rf:
                        r_data = json.load(rf)
                        regime_label = r_data.get("regime_label", "NORMAL_REGIME")
                        entropy_val = r_data.get("entropy_score")
                        drift_flag = r_data.get("drift_detected", False)
                except Exception:
                    pass

        # S53 H4 FIX: Tính Shannon Entropy thực tế từ phân phối xác suất 100 số nếu thiếu file regime
        if entropy_val is None:
            if tensor_res.get("tensor_matrix") is not None and len(tensor_res["tensor_matrix"]) > 0:
                p_dist = tensor_res["tensor_matrix"][:, 0]
                p_sum = float(np.sum(p_dist))
                if p_sum > 0:
                    p_norm = p_dist / p_sum
                    p_pos = p_norm[p_norm > 0]
                    entropy_val = float(-np.sum(p_pos * np.log2(p_pos)))
                else:
                    entropy_val = 6.64
            else:
                entropy_val = 6.64

        scaled_portfolio["date"] = date
        scaled_portfolio["region"] = self.region
        scaled_portfolio["version"] = A_VERSION
        scaled_portfolio["bankroll_vnd"] = bankroll
        scaled_portfolio["tensor_synergy"] = tensor_res.get("synergy_signals", {})
        scaled_portfolio["regime_label"] = regime_label
        scaled_portfolio["entropy_score"] = entropy_val
        scaled_portfolio["drift_detected"] = drift_flag

        # 6. Lưu snapshot cache/a_allocator_latest.json để phục vụ FastAPI Endpoint & Dashboard
        try:
            os.makedirs("cache", exist_ok=True)
            export_payload = {
                "success": True,
                "date": date,
                "region": self.region,
                "version": A_VERSION,
                "bankroll_vnd": bankroll,
                "total_portfolio_cost": scaled_portfolio.get("total_portfolio_cost", 0.0),
                "budget_ceiling_vnd": scaled_portfolio.get("budget_ceiling_vnd", bankroll * MAX_EFFECTIVE_EXPOSURE),
                "total_expected_pnl": scaled_portfolio.get("total_expected_pnl", 0.0),
                "portfolio_roi": scaled_portfolio.get("portfolio_roi", 0.0),
                "stance": scaled_portfolio.get("stance", {}),
                "targets": {},
                "regime_label": regime_label,
                "entropy_score": entropy_val,
                "drift_detected": drift_flag
            }
            
            for t_type, t_alloc in scaled_portfolio.get("targets", {}).items():
                export_payload["targets"][t_type] = {
                    "target_type": getattr(t_alloc, "target_type", t_type),
                    "total_cost": getattr(t_alloc, "total_cost", 0.0),
                    "expected_pnl": getattr(t_alloc, "expected_pnl", 0.0),
                    "expected_roi": getattr(t_alloc, "expected_roi", 0.0),
                    "orders": getattr(t_alloc, "orders", []),
                    "metadata": getattr(t_alloc, "metadata", {})
                }
                
            with open("cache/a_allocator_latest.json", "w", encoding="utf-8") as f:
                json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
                
            if date:
                clean_d = date.replace("-", "")
                with open(f"cache/a_allocator_{clean_d}.json", "w", encoding="utf-8") as f:
                    json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
        except Exception as save_err:
            logger.error(f"[A_ALLOCATOR] KHÔNG THỂ ghi cache: {save_err}", exc_info=True)
            try:
                from src.notifications.telegram_notifier import send_telegram_alert
                send_telegram_alert(f"🔴 [A_ALLOCATOR] Cache write FAILED: {save_err} — đang chạy fallback!")
            except Exception:
                pass
            raise

        return AllocationResult(scaled_portfolio)

    def format_telegram_report(self, allocation_result: Dict[str, Any]) -> str:
        """
        Định dạng bản tin Telegram chuyên dụng cho A_Allocator 2.0.
        Tuân thủ 100% Taxonomy: MB, Match2, Top2, Top3, CB2, CB3, CB4.
        """
        region = allocation_result.get("region", self.region)
        date_str = allocation_result.get("date", "N/A")
        stance = allocation_result.get("stance", {})
        mode = stance.get("mode", TradingMode.BALANCED)
        leverage = stance.get("leverage_multiplier", 1.0)
        total_cost = allocation_result.get("total_portfolio_cost", 0.0)
        ceiling = allocation_result.get("budget_ceiling_vnd", 0.0)
        exp_pnl = allocation_result.get("total_expected_pnl", 0.0)
        roi = allocation_result.get("portfolio_roi", 0.0)
        regime_label = allocation_result.get("regime_label", "NORMAL_REGIME")
        entropy_val = allocation_result.get("entropy_score", 6.10)
        drift_flag = "Shifted" if allocation_result.get("drift_detected", False) else "Stable"

        # Icon mode
        mode_icon = "🛡️" if mode == TradingMode.NO_TRADE else ("⚡" if mode == TradingMode.SNIPER_OVERDRIVE else "💵")

        lines = [
            f"🤖 [A_ALLOCATOR 2.0] BẢN TIN PHÂN BỔ VỐN ĐA MỤC TIÊU",
            f"📍 Khu vực: {region} | Ngày: {date_str}",
            f"🌡️ Thị trường: [{regime_label} | H={entropy_val:.2f} | {drift_flag}]",
            f"⚙️ Chế độ: {mode_icon} {mode} (Đòn bẩy: {leverage:.1f}x)",
            f"💰 Tổng vốn phân bổ: {total_cost:,.0f} ₫ / Trần: {ceiling:,.0f} ₫ (15% Max)",
            f"📈 Lợi nhuận kỳ vọng: {exp_pnl:+,.0f} ₫ (ROI: {roi:+.1f}%)",
            "─────────────────────────────"
        ]

        if mode == TradingMode.NO_TRADE or total_cost == 0.0:
            lines.append("🛑 TRẠNG THÁI: ĐỨNG NGOÀI BẢO TOÀN VỐN (NO_TRADE)")
            lines.append(f"ℹ️ Lý do: {stance.get('reason', 'Thị trường rủi ro cao.')}")
            lines.append("─────────────────────────────")
            lines.append("🏛️ DinhSo Quant System — A_Allocator 2.0")
            return "\n".join(lines)

        targets = allocation_result.get("targets", {})

        # 1. Top2
        if "top2" in targets:
            t2 = targets["top2"]
            orders = t2.orders if hasattr(t2, "orders") else t2.get("orders", [])
            t2_cost = t2.total_cost if hasattr(t2, "total_cost") else t2.get("total_cost", 0.0)
            lines.append(f"🎯 Top2 (Tổng: {t2_cost:,.0f} ₫ | Payout 1:70):")
            for o in orders:
                lines.append(f"  • {o['selection']} | {o['cost_vnd']:,.0f} ₫ [{o['role']}]")

        # 2. Top3
        if "top3" in targets:
            t3 = targets["top3"]
            orders = t3.orders if hasattr(t3, "orders") else t3.get("orders", [])
            t3_cost = t3.total_cost if hasattr(t3, "total_cost") else t3.get("total_cost", 0.0)
            lines.append(f"🎯 Top3 (Tổng: {t3_cost:,.0f} ₫ | Payout 1:400):")
            sample_t3 = ", ".join([o['selection'] for o in orders[:5]])
            if len(orders) > 5:
                sample_t3 += f"... (+{len(orders)-5} vé)"
            lines.append(f"  • Vé: {sample_t3}")

        # 3. Match2
        if "match2" in targets:
            m2 = targets["match2"]
            orders = m2.orders if hasattr(m2, "orders") else m2.get("orders", [])
            m2_cost = m2.total_cost if hasattr(m2, "total_cost") else m2.get("total_cost", 0.0)
            lines.append(f"🎯 Match2 (Tổng: {m2_cost:,.0f} ₫ | Payout 23:80):")
            for o in orders:
                contracts = o.get("contracts", int(o.get("cost_vnd", 0) / 23000))
                lines.append(f"  • {o['selection']} ({contracts} HĐ | {o['cost_vnd']:,.0f} ₫) [{o['role']}]")

        # 4. Combos (CB2, CB3, CB4)
        for cb_key, cb_title, cb_rate in [
            ("cb2", "CB2", "1:10"),
            ("cb3", "CB3", "1:40"),
            ("cb4", "CB4", "1:100")
        ]:
            if cb_key in targets:
                cb = targets[cb_key]
                orders = cb.orders if hasattr(cb, "orders") else cb.get("orders", [])
                cb_cost = cb.total_cost if hasattr(cb, "total_cost") else cb.get("total_cost", 0.0)
                if orders:
                    lines.append(f"🎯 {cb_title} (Tổng: {cb_cost:,.0f} ₫ | Payout {cb_rate}):")
                    for o in orders[:3]:
                        combo_str = "-".join(o['selection'])
                        lines.append(f"  • [{combo_str}] | {o['cost_vnd']:,.0f} ₫")

        lines.append("─────────────────────────────")
        lines.append("🏛️ DinhSo Quant System — A_Allocator 2.0")
        return "\n".join(lines)

    def get_effective_threshold(self, stream: str) -> float:
        """
        Lấy ngưỡng xác suất hiệu dụng per-stream từ Champion metadata.
        Không bao giờ dùng chung một ngưỡng cứng cho mọi phân hệ.
        """
        import glob
        stream_clean = stream.lower()
        # 1. Đọc từ Champion threshold file
        for champ_dir in ["models_champion", "models_staging", "models"]:
            for f in glob.glob(os.path.join(champ_dir, f"*{stream_clean}*_threshold.json")):
                try:
                    with open(f, "r", encoding="utf-8") as jf:
                        meta = json.load(jf)
                        thr = meta.get("p_abs", meta.get("threshold_pct", meta.get("thr_pct")))
                        if thr is not None and float(thr) > 0.0:
                            return float(thr)
                except Exception:
                    pass
        # 2. Fallback theo base rate từng stream
        if "top2" in stream_clean:
            return 0.025
        elif "top3" in stream_clean or "center_top3" in stream_clean:
            return 0.003
        elif "combo2" in stream_clean:
            return 0.20
        elif "match2" in stream_clean:
            return 0.25
        return 0.50


if __name__ == "__main__":
    allocator = A_Allocator()
    print(f"✅ Đã khởi tạo A_Allocator {A_VERSION}")

AAllocator = A_Allocator
