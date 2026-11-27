"""
Dynamic Leverage Policy & Multi-Tier Capital Risk Governor (Sprint 51 - Epic 3)
Điều khiển mức đòn bẩy động (0.0x -> 3.0x), phân tầng vốn (Base Flow vs Sniper Overdrive),
hỗ trợ cơ chế tự động đứng ngoài (NO_TRADE) và áp trần an toàn cứng MAX_EFFECTIVE_EXPOSURE = 0.15.
"""

import copy
import logging
from typing import Dict, List, Any, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)

# Trần an toàn cứng tuyệt đối kế thừa từ bài học Dilution Math Sprint 47
MAX_EFFECTIVE_EXPOSURE = 0.15  # Tối đa 15% tổng bankroll cho một ngày giao dịch


class TradingMode:
    """Các chế độ giao dịch của A_Allocator."""
    NO_TRADE = "NO_TRADE"                   # Đứng ngoài bảo toàn vốn (0.0x)
    BALANCED = "BALANCED"                   # Dàn Nền bình thường (1.0x)
    SNIPER_OVERDRIVE = "SNIPER_OVERDRIVE"   # Bắn Tỉa Alpha Synergy (2.0x - 3.0x)
    DEFENSIVE = "DEFENSIVE"                 # Phòng thủ giảm vốn (0.5x)


def compute_final_stake_fraction(
    base_kelly_fraction: float,
    leverage_multiplier: float,
    trading_stance: float = 1.0,
    recent_drawdown_pct: float = 0.0
) -> float:
    """
    Tính tỷ lệ vốn hiệu dụng (Effective Exposure Fraction).
    Bị chặn cứng ở MAX_EFFECTIVE_EXPOSURE (15%) kết hợp Circuit Breaker động theo Drawdown thực tế.
    
    Args:
        base_kelly_fraction: Hệ số Kelly cơ sở (vd: 0.05 -> 0.10)
        leverage_multiplier: Hệ số đòn bẩy (0.0x -> 3.0x)
        trading_stance: Trọng số tham gia (0.0 nếu NO_TRADE, 1.0 nếu tham gia)
        recent_drawdown_pct: Mức Drawdown thực tế gần đây (vd: 20 ngày live gần nhất)
        
    Returns:
        final_exposure: float trong khoảng [0.0, MAX_EFFECTIVE_EXPOSURE]
    """
    raw_exposure = base_kelly_fraction * leverage_multiplier * trading_stance
    capped = min(raw_exposure, MAX_EFFECTIVE_EXPOSURE)

    # S53-7: Circuit Breaker Động giảm dần exposure khi Drawdown tăng
    final_exposure = capped
    cb_triggered = False
    cb_reason = ""
    
    if recent_drawdown_pct >= 0.30:
        final_exposure = 0.0
        cb_triggered = True
        cb_reason = f"Drawdown >= 30% ({recent_drawdown_pct:.1%}) -> NO_TRADE (Kích hoạt Circuit Breaker Cấp 3)"
    elif recent_drawdown_pct >= 0.20:
        final_exposure = capped * 0.25
        cb_triggered = True
        cb_reason = f"Drawdown >= 20% ({recent_drawdown_pct:.1%}) -> Giảm 75% Allocate (Circuit Breaker Cấp 2)"
    elif recent_drawdown_pct >= 0.10:
        final_exposure = capped * 0.50
        cb_triggered = True
        cb_reason = f"Drawdown >= 10% ({recent_drawdown_pct:.1%}) -> Giảm 50% Allocate (Circuit Breaker Cấp 1)"

    if cb_triggered:
        logger.warning(f"[CIRCUIT BREAKER] {cb_reason} | Capped Exposure: {capped:.1%} -> Final: {final_exposure:.1%}")
        # S53-8: Ghi Audit Log Circuit Breaker
        try:
            import os, json
            import pandas as pd
            os.makedirs("audit_log", exist_ok=True)
            with open("audit_log/circuit_breaker_events.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "event": "CIRCUIT_BREAKER_TRIGGERED",
                    "recent_drawdown_pct": round(recent_drawdown_pct, 4),
                    "raw_exposure": round(raw_exposure, 4),
                    "capped_exposure": round(capped, 4),
                    "final_exposure": round(final_exposure, 4),
                    "reason": cb_reason,
                    "timestamp": str(pd.Timestamp.now())
                }, ensure_ascii=False) + "\n")
        except Exception as _e:
            logger.debug(f"Không thể ghi audit_log circuit breaker: {_e}")

    elif raw_exposure > MAX_EFFECTIVE_EXPOSURE:
        logger.warning(
            f"[LEVERAGE CLIP] Exposure yêu cầu {raw_exposure:.1%} > trần an toàn "
            f"{MAX_EFFECTIVE_EXPOSURE:.1%}. Đã clip về mức trần {MAX_EFFECTIVE_EXPOSURE:.1%}."
        )

    return float(final_exposure)


def compute_stream_divergence(model_predictions: Dict[str, Any]) -> float:
    """
    Tính toán độ phân kỳ bầy đàn (Swarm Divergence) chuẩn hóa theo từng luồng Allocate.
    Tuyệt đối không tính std xuyên luồng giữa Match2 (xác suất ~0.27) và Top2 (xác suất ~0.01),
    tránh làm ô nhiễm chỉ số phân kỳ và kích hoạt NO_TRADE giả. (Fix Root Cause Bug #1).
    Chuẩn hóa tỷ lệ biến thiên (CV) của Top2 theo căn bậc hai của tỷ lệ xác suất để đảm bảo
    Top2 và Match2 cùng nằm trên thang đo rủi ro thống kê đồng nhất.
    
    Args:
        model_predictions: Dict[str, np.ndarray(shape=(100,))]
        
    Returns:
        float: Giá trị divergence chuẩn hóa trong khoảng [0.05, 0.60]
    """
    if not model_predictions or len(model_predictions) < 2:
        return 0.20

    # 1. Nhóm theo tên luồng Allocate (Match2/Combo vs Top2/Top)
    match2_keys = [k for k in model_predictions if any(s in k.lower() for s in ["match2", "cb2", "lo"])]
    top2_keys = [k for k in model_predictions if any(s in k.lower() for s in ["top2", "top3", "de"])]

    # 2. Nếu tên không chứa tiền tố luồng, tự động phân cụm theo thang đo xác suất trung bình
    if not match2_keys and not top2_keys:
        for k, v in model_predictions.items():
            arr = np.asarray(v, dtype=np.float32)
            if len(arr) > 0:
                m_prob = float(np.mean(arr))
                if m_prob > 0.08:
                    match2_keys.append(k)
                else:
                    top2_keys.append(k)

    def _calc_group_stats(keys: List[str]) -> Tuple[Optional[float], Optional[float]]:
        valid_keys = [k for k in keys if len(np.asarray(model_predictions[k])) == 100]
        if len(valid_keys) < 2:
            return None, None
        mat = np.array([model_predictions[k] for k in valid_keys], dtype=np.float32)
        mean_std = float(np.mean(np.std(mat, axis=0)))
        mean_prob = float(np.mean(np.mean(mat, axis=0)))
        div = float(mean_std / (mean_prob + 1e-6))
        return div, mean_prob

    div_m2, prob_m2 = _calc_group_stats(match2_keys)
    div_t2, prob_t2 = _calc_group_stats(top2_keys)

    # Chuẩn hóa Top2 về thang đo Match2 khi cả 2 luồng cùng hiện diện (Poisson/Binomial CV Scaling)
    scaled_t2 = div_t2
    if div_t2 is not None and prob_t2 is not None and prob_t2 > 0:
        if prob_m2 is not None and prob_m2 > 0:
            scale_factor = float(np.sqrt(prob_t2 / prob_m2))
            scaled_t2 = div_t2 * scale_factor

    valid_divs = []
    if div_m2 is not None:
        valid_divs.append(div_m2)
    if scaled_t2 is not None:
        valid_divs.append(scaled_t2)

    if valid_divs:
        final_div = max(valid_divs)
    else:
        final_div = 0.20

    if np.isnan(final_div) or np.isinf(final_div):
        final_div = 0.20

    return float(np.clip(final_div, 0.05, 0.60))


class DynamicLeveragePolicy:
    """
    Bộ Điều Khiển Đòn Bẩy Động & Quản Trị Vốn Đa Tầng (Dynamic Leverage Policy).
    Đánh giá trạng thái thị trường, độ phân kỳ giữa các mô hình và các tín hiệu
    Alpha Synergy để quyết định mức vốn tối ưu, triệt tiêu chuỗi thua và phóng đại lợi nhuận.
    """

    def __init__(
        self,
        max_exposure_cap: float = MAX_EFFECTIVE_EXPOSURE,
        base_kelly_fraction: float = 0.08
    ):
        self.max_exposure_cap = min(max_exposure_cap, MAX_EFFECTIVE_EXPOSURE)
        self.base_kelly_fraction = base_kelly_fraction

    def evaluate_trading_stance(
        self,
        tensor_result: Dict[str, Any],
        divergence_score: float = 0.20,
        anti_sniper_penalty: float = 1.0,
        regime_score: float = 0.70,
        p_abs_threshold: float = 0.50,
        recent_drawdown_pct: float = 0.0,
        divergence_gate: float = 0.35,
        regime_gate: float = 0.40,
        anti_sniper_gate: float = 0.50,
        leverage_cap: float = 2.5,
        synergy_boost_weight: float = 0.20,
    ) -> Dict[str, Any]:
        """
        Đánh giá trạng thái giao dịch (Trading Stance) cho ngày hiện tại.
        
        Args:
            tensor_result: Kết quả ma trận từ SwarmConsensusMatrix
            divergence_score: Điểm bất đồng giữa các mô hình (0.0 -> 1.0)
            anti_sniper_penalty: Hệ số phạt chuỗi thua từ DynamicAntiSniper (0.0 -> 1.0)
            regime_score: Điểm thuận lợi của chế độ thị trường (0.0 -> 1.0)
            p_abs_threshold: Ngưỡng xác suất tin cậy tối thiểu
            recent_drawdown_pct: Mức Drawdown thực tế gần đây (để kích hoạt Circuit Breaker)
            divergence_gate: Ngưỡng phân kỳ tối đa từ PolicyGene
            regime_gate: Ngưỡng regime tối thiểu từ PolicyGene
            anti_sniper_gate: Ngưỡng anti-sniper tối thiểu từ PolicyGene
            leverage_cap: Trần đòn bẩy tối đa từ PolicyGene
            synergy_boost_weight: Hệ số phóng đại đòn bẩy khi có Alpha Synergy
            
        Returns:
            Dict chứa mode, leverage_multiplier, effective_exposure_fraction, reason, risk_gate_passed
        """
        synergy = tensor_result.get("synergy_signals", {}) if tensor_result else {}
        alpha_kings = synergy.get("alpha_king_match2", [])
        super_snipers = synergy.get("super_sniper_top2", [])
        has_strong_synergy = len(alpha_kings) > 0 or len(super_snipers) > 0

        # Kiểm tra phân phối tensor suy biến phẳng hoàn toàn (Flat-distribution guard tied to p_abs_threshold)
        is_flat_signal = False
        t_mat = tensor_result.get("tensor_matrix") if isinstance(tensor_result, dict) else None
        if t_mat is not None and len(t_mat) > 0:
            p_col = np.asarray(t_mat[:, 0], dtype=np.float64)
            if len(p_col) > 1 and float(np.std(p_col)) < 1e-4:
                q_pct = min(99.0, max(0.0, float(p_abs_threshold) * 100.0))
                if float(np.max(p_col)) <= float(np.percentile(p_col, q_pct)) + 1e-9:
                    is_flat_signal = True

        # 1. Điều kiện Nguy Hiểm hoặc Circuit Breaker DD >= 30% -> Kích hoạt NO_TRADE (Stand Aside / Cash Defense)
        if (
            divergence_score > divergence_gate
            or regime_score < regime_gate
            or anti_sniper_penalty < anti_sniper_gate
            or recent_drawdown_pct >= 0.30
            or is_flat_signal
        ):
            mode = TradingMode.NO_TRADE
            leverage = 0.0
            effective_exp = 0.0
            passed = False
            reason = (
                f"Thị trường xấu hoặc Drawdown cao: Divergence={divergence_score:.2f} (gate={divergence_gate:.2f}), "
                f"RegimeScore={regime_score:.2f} (gate={regime_gate:.2f}), AntiSniper={anti_sniper_penalty:.2f} "
                f"(gate={anti_sniper_gate:.2f}), RecentDD={recent_drawdown_pct:.1%}, Flat={is_flat_signal} -> ĐỨNG NGOÀI (NO_TRADE)"
            )

        # 2. Điều kiện Hội Tụ Alpha Cực Đại -> Kích hoạt SNIPER_OVERDRIVE (capped by leverage_cap)
        elif has_strong_synergy and divergence_score <= min(0.15, divergence_gate) and regime_score >= max(0.70, regime_gate) and anti_sniper_penalty >= max(0.85, anti_sniper_gate):
            mode = TradingMode.SNIPER_OVERDRIVE
            base_sniper = 2.5 if len(alpha_kings) >= 2 else 2.0
            boosted_sniper = base_sniper * (1.0 + max(0.0, float(synergy_boost_weight)))
            leverage = min(float(leverage_cap), boosted_sniper)
            effective_exp = compute_final_stake_fraction(
                base_kelly_fraction=self.base_kelly_fraction,
                leverage_multiplier=leverage,
                trading_stance=1.0,
                recent_drawdown_pct=recent_drawdown_pct
            )
            passed = effective_exp > 0.0
            reason = (
                f"Hội tụ Alpha Synergy: {len(alpha_kings)} Alpha Kings, {len(super_snipers)} Super Snipers, "
                f"Divergence={divergence_score:.2f}, SynergyBoost={synergy_boost_weight:.2f} -> SNIPER OVERDRIVE {leverage:.2f}x"
            )

        # 3. Điều kiện Rủi Ro Trung Bình -> Kích hoạt DEFENSIVE (0.5x)
        elif divergence_score > 0.25 or regime_score < 0.55 or anti_sniper_penalty < 0.80 or recent_drawdown_pct >= 0.10:
            mode = TradingMode.DEFENSIVE
            leverage = min(float(leverage_cap), 0.5)
            effective_exp = compute_final_stake_fraction(
                base_kelly_fraction=self.base_kelly_fraction,
                leverage_multiplier=leverage,
                trading_stance=1.0,
                recent_drawdown_pct=recent_drawdown_pct
            )
            passed = effective_exp > 0.0
            reason = (
                f"Thị trường rung lắc hoặc Drawdown tăng: Divergence={divergence_score:.2f}, "
                f"RegimeScore={regime_score:.2f}, RecentDD={recent_drawdown_pct:.1%} -> GIẢM VỐN PHÒNG THỦ {leverage:.2f}x"
            )

        # 4. Điều kiện Tiêu Chuẩn -> Kích hoạt BALANCED (1.0x + optional synergy boost)
        else:
            mode = TradingMode.BALANCED
            base_bal = 1.0 + (0.5 * max(0.0, float(synergy_boost_weight)) if has_strong_synergy else 0.0)
            leverage = min(float(leverage_cap), base_bal)
            effective_exp = compute_final_stake_fraction(
                base_kelly_fraction=self.base_kelly_fraction,
                leverage_multiplier=leverage,
                trading_stance=1.0,
                recent_drawdown_pct=recent_drawdown_pct
            )
            passed = effective_exp > 0.0
            reason = f"Điều kiện thị trường chuẩn, vận hành Dàn Nền {leverage:.2f}x"

        return {
            "mode": mode,
            "leverage_multiplier": float(leverage),
            "effective_exposure_fraction": float(effective_exp),
            "risk_gate_passed": passed,
            "reason": reason,
            "divergence_score": float(divergence_score),
            "regime_score": float(regime_score),
            "anti_sniper_penalty": float(anti_sniper_penalty),
            "recent_drawdown_pct": float(recent_drawdown_pct),
            "leverage_cap": float(leverage_cap),
            "synergy_boost_weight": float(synergy_boost_weight),
        }

    def apply_leverage_to_portfolio(
        self,
        master_portfolio: Dict[str, Any],
        stance_result: Dict[str, Any],
        bankroll_vnd: float = 10_000_000.0
    ) -> Dict[str, Any]:
        """
        Áp dụng đòn bẩy và điều chỉnh ngân sách cho toàn bộ danh mục 6 Targets.
        Bảo đảm tổng vốn không vượt quá bankroll * effective_exposure_fraction.
        """
        portfolio = copy.deepcopy(master_portfolio)
        mode = stance_result.get("mode", TradingMode.BALANCED)
        leverage = stance_result.get("leverage_multiplier", 1.0)
        exposure_fraction = stance_result.get("effective_exposure_fraction", self.base_kelly_fraction)

        # 1. Trường hợp NO_TRADE -> Triệt tiêu 100% chi phí và lệnh
        if mode == TradingMode.NO_TRADE or leverage == 0.0 or exposure_fraction == 0.0:
            portfolio["total_portfolio_cost"] = 0.0
            portfolio["total_expected_pnl"] = 0.0
            portfolio["portfolio_roi"] = 0.0
            portfolio["summary"] = {
                "top2_cost": 0.0,
                "top3_cost": 0.0,
                "match2_cost": 0.0,
                "combo_cost": 0.0
            }
            if "targets" in portfolio:
                for target_key, res in portfolio["targets"].items():
                    if hasattr(res, "total_cost"):
                        res.total_cost = 0.0
                        res.expected_pnl = 0.0
                        res.orders = []
                    elif isinstance(res, dict):
                        res["total_cost"] = 0.0
                        res["expected_pnl"] = 0.0
                        res["orders"] = []

            portfolio["stance"] = stance_result
            portfolio["budget_ceiling_vnd"] = 0.0
            return portfolio

        # 2. Tính trần ngân sách cho ngày hôm nay
        budget_ceiling_vnd = float(bankroll_vnd * exposure_fraction)
        raw_total_cost = float(portfolio.get("total_portfolio_cost", 0.0))

        # 3. Tính hệ số tỷ lệ co dãn (Scale Factor)
        # scale_factor = (budget_ceiling / raw_total_cost) nếu vượt trần, hoặc leverage multiplier
        desired_cost = raw_total_cost * leverage
        if desired_cost > budget_ceiling_vnd:
            scale_factor = budget_ceiling_vnd / (raw_total_cost + 1e-8)
            logger.debug(
                f"[DYNAMIC LEVERAGE] Vốn mong muốn {desired_cost:,.0f} ₫ > trần {budget_ceiling_vnd:,.0f} ₫. "
                f"Tự động co dãn theo scale_factor = {scale_factor:.4f}"
            )
        else:
            scale_factor = leverage

        # 4. Điều chỉnh chi phí từng Target
        scaled_total_cost = 0.0
        scaled_expected_pnl = 0.0

        if "targets" in portfolio:
            for target_key, res in portfolio["targets"].items():
                if hasattr(res, "total_cost"):
                    res.total_cost = float(res.total_cost * scale_factor)
                    res.expected_pnl = float(res.expected_pnl * scale_factor)
                    for order in res.orders:
                        if "cost_vnd" in order:
                            order["cost_vnd"] = float(order["cost_vnd"] * scale_factor)
                        if "expected_value" in order:
                            order["expected_value"] = float(order["expected_value"] * scale_factor)
                    scaled_total_cost += res.total_cost
                    scaled_expected_pnl += res.expected_pnl
                elif isinstance(res, dict):
                    res["total_cost"] = float(res.get("total_cost", 0.0) * scale_factor)
                    res["expected_pnl"] = float(res.get("expected_pnl", 0.0) * scale_factor)
                    for order in res.get("orders", []):
                        if "cost_vnd" in order:
                            order["cost_vnd"] = float(order["cost_vnd"] * scale_factor)
                        if "expected_value" in order:
                            order["expected_value"] = float(order["expected_value"] * scale_factor)
                    scaled_total_cost += res["total_cost"]
                    scaled_expected_pnl += res["expected_pnl"]

        portfolio["total_portfolio_cost"] = scaled_total_cost
        portfolio["total_expected_pnl"] = scaled_expected_pnl
        portfolio["portfolio_roi"] = (scaled_expected_pnl / (scaled_total_cost + 1e-8)) * 100.0
        
        # Cập nhật summary
        summary = portfolio.get("summary", {})
        for k in summary:
            summary[k] = float(summary[k] * scale_factor)

        portfolio["stance"] = stance_result
        portfolio["budget_ceiling_vnd"] = budget_ceiling_vnd
        portfolio["applied_scale_factor"] = scale_factor

        return portfolio
