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
import sqlite3
import logging
from pathlib import Path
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
    "leverage_cap": 2.5,
    "divergence_gate": 0.35,
    "regime_gate": 0.40,
    "anti_sniper_gate": 0.50,
    "threshold_pct": 77,
    "synergy_boost_weight": 0.20,
}


def compute_causal_regime_score(
    regime_vector: Any,
    train_dist: Optional[Any] = None,
) -> float:
    """Compute causal regime health score in [0, 1] from regime_dim_0 (entropy).
    Formula (R4-1): regime_score = 1 - percentile_rank(regime_dim_0 | train_dist), clipped to [0, 1].
    Falls back monotonically to 1 - d0/6.643856 when train_dist is absent.
    """
    if regime_vector is None:
        return 0.75
    arr = np.asarray(regime_vector, dtype=np.float64).ravel()
    if len(arr) == 0 or not np.isfinite(arr[0]):
        return 0.75
    d0 = float(arr[0])

    if train_dist is not None:
        dist = np.asarray(train_dist, dtype=np.float64).ravel()
        dist = dist[np.isfinite(dist)]
        if len(dist) > 0:
            pct_rank = float(np.mean(dist <= d0))
            return float(np.clip(1.0 - pct_rank, 0.0, 1.0))

    if 0.0 <= d0 <= 1.0:
        return float(np.clip(1.0 - d0, 0.0, 1.0))
    max_ent = 6.643856189774724  # log2(100)
    return float(np.clip(1.0 - (d0 / max_ent), 0.0, 1.0))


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
        self._leverage_cap = float(self.champion_gene.get("leverage_cap", _DEFAULT_ALLOCATOR_POLICY["leverage_cap"]))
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

    def _resolve_graduated_throttle(self, date: Optional[str] = None) -> Dict[str, Any]:
        """Resolve GREEN/YELLOW/RED graduated drift throttle from drift report & regime state.
        (Đọc trạng thái drift & regime thống nhất để tính hệ số điều tiết vốn GREEN/YELLOW/RED.)
        """
        cfg = {
            "min_live_trades": 30,
            "yellow_z_live": -1.0,
            "red_z_live": -2.0,
            "yellow_multiplier": 0.5,
            "red_multiplier": 0.0,
            "b1_chaos_consecutive_days": 3,
        }
        try:
            import yaml
            evo_path = Path("config/evolution_engine.yaml")
            if evo_path.exists():
                evo_data = yaml.safe_load(evo_path.read_text(encoding="utf-8")) or {}
                dt_cfg = evo_data.get("drift_throttle") or {}
                for k in list(cfg.keys()):
                    if k in dt_cfg and dt_cfg[k] is not None:
                        cfg[k] = dt_cfg[k]
        except Exception:
            pass

        drift_data: Dict[str, Any] = {}
        drift_path = Path(os.environ.get("DINHSO_DRIFT_REPORT_PATH", "cache/m1_match2_drift_report.json"))
        if drift_path.exists():
            try:
                drift_data = json.loads(drift_path.read_text(encoding="utf-8")) or {}
            except Exception:
                drift_data = {}

        regime_data: Dict[str, Any] = {}
        regime_candidates: List[Path] = []
        if date:
            regime_candidates.append(Path(f"cache/regime_state_{date.replace('-', '')}.json"))
        regime_candidates.extend([Path("cache/regime_state_latest.json"), Path("cache/system_state.json")])
        for r_path in regime_candidates:
            if r_path.exists():
                try:
                    regime_data = json.loads(r_path.read_text(encoding="utf-8")) or {}
                    break
                except Exception:
                    regime_data = {}

        d_level = str(
            drift_data.get("throttle_level")
            or drift_data.get("level")
            or drift_data.get("drift_status")
            or drift_data.get("status")
            or ""
        ).upper()
        r_level = str(
            regime_data.get("throttle_level")
            or regime_data.get("level")
            or ""
        ).upper()

        z_live_raw = drift_data.get("z_live")
        sample_raw = drift_data.get("sample_size", drift_data.get("n_samples"))
        min_trades = int(cfg["min_live_trades"])
        z_live_valid = (
            z_live_raw is not None
            and (sample_raw is None or int(sample_raw) >= min_trades)
        )

        chaos_days = int(
            regime_data.get("b1_chaos_consecutive_days")
            or regime_data.get("chaos_consecutive_days")
            or regime_data.get("consecutive_chaos_days")
            or (regime_data.get("b3", {}).get("tripped_days", 0) if isinstance(regime_data.get("b3"), dict) else 0)
            or 0
        )
        b3_shadow = bool(regime_data.get("b3", {}).get("is_shadow_mode", False)) if isinstance(regime_data.get("b3"), dict) else False

        if (
            d_level in ("RED", "CRITICAL", "DRIFT_DETECTED", "SUSPENDED")
            or r_level == "RED"
            or (z_live_valid and float(z_live_raw) <= float(cfg["red_z_live"]))
        ):
            return {
                "level": "RED",
                "multiplier": float(cfg["red_multiplier"]),
                "reason": "DRIFT_THROTTLE_RED",
                "z_live": float(z_live_raw) if z_live_raw is not None else None,
            }

        if (
            d_level in ("YELLOW", "WARNING", "MODERATE", "MODERATE_DRIFT")
            or r_level == "YELLOW"
            or (z_live_valid and float(z_live_raw) < float(cfg["yellow_z_live"]))
            or chaos_days >= int(cfg["b1_chaos_consecutive_days"])
            or bool(regime_data.get("drift_detected", False))
            or b3_shadow
        ):
            return {
                "level": "YELLOW",
                "multiplier": float(cfg["yellow_multiplier"]),
                "reason": "DRIFT_THROTTLE_YELLOW",
                "z_live": float(z_live_raw) if z_live_raw is not None else None,
                "chaos_consecutive_days": chaos_days,
            }

        return {
            "level": "GREEN",
            "multiplier": 1.0,
            "reason": "NORMAL",
            "z_live": float(z_live_raw) if z_live_raw is not None else None,
        }

    def _compute_recent_drawdown_pct(self, lookback_days: int = 20, db_path: str = "dinhso.db") -> float:
        """Compute live causal drawdown from settled a_allocator signals in DB (read-only).
        (Tính tỷ lệ drawdown thực tế từ lịch sử tín hiệu đã kết toán của a_allocator.)
        """
        db_file = Path(db_path)
        if not db_file.exists():
            return 0.0
        conn = None
        try:
            conn = sqlite3.connect(f"{db_file.resolve().as_uri()}?mode=ro", uri=True)
            rows = conn.execute(
                """
                SELECT date, actual_pnl
                FROM table_model_signals
                WHERE model_name = 'a_allocator'
                  AND status IN ('WIN', 'LOSE', 'LOSS', 'HIT', 'MISS')
                  AND actual_pnl IS NOT NULL
                ORDER BY date DESC, id DESC
                LIMIT ?
                """,
                (int(lookback_days),),
            ).fetchall()
            if not rows:
                return 0.0
            equity = float(self.bankroll_vnd if self.bankroll_vnd > 0 else 10_000_000.0)
            peak = equity
            max_dd = 0.0
            for _d, pnl_val in reversed(rows):
                equity += float(pnl_val or 0.0)
                if equity > peak:
                    peak = equity
                elif peak > 0:
                    max_dd = max(max_dd, (peak - equity) / peak)
            return float(max(0.0, min(1.0, max_dd)))
        except Exception as e:
            logger.debug(f"[A_ALLOCATOR] Không đọc được recent drawdown từ DB: {e}")
            return 0.0
        finally:
            if conn is not None:
                conn.close()

    @staticmethod
    def _entropy_from_vector(vec: Any) -> float:
        """Compute base-2 Shannon entropy from an unnormalized probability vector.
        (Tính Shannon Entropy cơ số 2 từ vector phân phối xác suất 100 số.)
        """
        arr = np.asarray(vec, dtype=float).ravel()
        if arr.size == 0:
            return 6.64
        p_sum = float(np.sum(arr))
        if p_sum <= 0.0:
            return 6.64
        p_norm = arr / p_sum
        p_pos = p_norm[p_norm > 0.0]
        if p_pos.size == 0:
            return 6.64
        return float(-np.sum(p_pos * np.log2(p_pos)))

    def _compute_shannon_entropy(self, model_predictions: Any) -> float:
        """Compute mean stream Shannon entropy safely for early-return paths.
        (Tính entropy phân phối từ model_predictions cho nhánh fail-closed.)
        """
        if not isinstance(model_predictions, dict):
            return 6.64
        vectors = []
        for k, v in model_predictions.items():
            if str(k).startswith("_"):
                continue
            arr = np.asarray(v, dtype=float).ravel()
            if arr.size > 0:
                vectors.append(arr)
        if not vectors:
            return 6.64
        if len(vectors) == 1:
            return self._entropy_from_vector(vectors[0])
        min_len = min(len(v) for v in vectors)
        stacked = np.mean([v[:min_len] for v in vectors], axis=0)
        return self._entropy_from_vector(stacked)

    def allocate(
        self,
        model_predictions: Any = None,
        date: Optional[str] = None,
        bankroll_vnd: Optional[float] = None,
        divergence_score: float = 0.15,
        anti_sniper_penalty: float = 1.0,
        regime_score: Optional[float] = None,
        regime_vector: Optional[np.ndarray] = None,
        regime_train_dist: Optional[np.ndarray] = None,
        bankroll: Optional[float] = None,
        recent_drawdown_pct: Optional[float] = None,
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

        graduated_throttle = self._resolve_graduated_throttle(date=date)
        if graduated_throttle["level"] == "RED":
            logger.warning("🛑 [A_ALLOCATOR] Graduated Drift Throttle RED -> Fail-closed NO_TRADE (DRIFT_THROTTLE_RED).")
            meta = {
                "reason": "DRIFT_THROTTLE_RED",
                "is_no_trade": True,
                "graduated_throttle": graduated_throttle,
            }
            return AllocationResult({
                "orders": [],
                "targets": {},
                "metadata": meta,
                "stance": {"mode": TradingMode.NO_TRADE, "reason": "DRIFT_THROTTLE_RED"},
                "is_no_trade": True,
                "reason": "DRIFT_THROTTLE_RED",
                "graduated_throttle": graduated_throttle,
                "total_portfolio_cost": 0.0,
                "date": date,
                "region": self.region,
            })
        if graduated_throttle["level"] == "YELLOW":
            bankroll = bankroll * float(graduated_throttle.get("multiplier", 0.5))
            logger.warning(f"⚠️ [A_ALLOCATOR] Graduated Drift Throttle YELLOW -> scaled bankroll to {bankroll:,.0f} VND")

        if model_predictions is None:
            model_predictions = kwargs.get("signals", {})

        # REC-28 Guard: Khi dùng default policy và < 2 active audited streams -> Fail-closed NO_TRADE
        if self.using_default_policy:
            active_streams = [k for k in (model_predictions.keys() if isinstance(model_predictions, dict) else []) if not k.startswith("_")]
            if len(active_streams) < 2:
                logger.warning(f"🛑 [A_ALLOCATOR] Default Policy + Active streams < 2 ({len(active_streams)}) -> Fail-closed NO_TRADE.")
                early_entropy = self._compute_shannon_entropy(model_predictions)
                meta = {"reason": "MISSING_ALLOCATOR_V2_POLICY", "is_no_trade": True}
                return AllocationResult({
                    "orders": [],
                    "targets": {},
                    "metadata": meta,
                    "stance": {"mode": "NO_TRADE", "reason": "MISSING_ALLOCATOR_V2_POLICY"},
                    "is_no_trade": True,
                    "reason": "MISSING_ALLOCATOR_V2_POLICY",
                    "entropy_score": early_entropy,
                })
            # Conservative budget cap when running without audited v2 policy artifact (Giới hạn vốn bảo thủ nhưng đủ tối thiểu 1 lệnh Match2 23k)
            conservative_cap = min(bankroll, max(min(bankroll * 0.05, 350_000.0), min(bankroll, 300_000.0)))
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

        # 2. Đánh giá trạng thái giao dịch & rủi ro thị trường với Gene đã học + Drawdown Circuit Breaker + Causal Regime Score (R4-1)
        p_thr = float(self._threshold_pct) / 100.0
        effective_dd = (
            float(recent_drawdown_pct)
            if recent_drawdown_pct is not None
            else self._compute_recent_drawdown_pct()
        )
        effective_regime_score = (
            float(regime_score)
            if regime_score is not None
            else (
                compute_causal_regime_score(regime_vector, train_dist=regime_train_dist)
                if regime_vector is not None
                else 0.75
            )
        )
        stance = self.leverage_policy.evaluate_trading_stance(
            tensor_result=tensor_res,
            divergence_score=effective_divergence,
            anti_sniper_penalty=anti_sniper_penalty,
            regime_score=effective_regime_score,
            p_abs_threshold=p_thr,
            recent_drawdown_pct=effective_dd,
            divergence_gate=self._divergence_gate,
            regime_gate=self._regime_gate,
            anti_sniper_gate=self._anti_sniper_gate,
            leverage_cap=self._leverage_cap,
            synergy_boost_weight=self._synergy_boost_weight,
        )

        # R4-1 Guard: Enforce explicit A_Allocator._regime_gate when causal regime_score < _regime_gate
        if effective_regime_score < self._regime_gate:
            stance["mode"] = TradingMode.NO_TRADE
            stance["leverage_multiplier"] = 0.0
            stance["effective_exposure_fraction"] = 0.0
            stance["risk_gate_passed"] = False
            stance["reason"] = (
                f"REGIME_GATE_BLOCKED (regime_score={effective_regime_score:.3f} < _regime_gate={self._regime_gate:.2f})"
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
                entropy_val = self._entropy_from_vector(tensor_res["tensor_matrix"][:, 0])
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
        scaled_portfolio["graduated_throttle"] = graduated_throttle
        if not isinstance(scaled_portfolio.get("metadata"), dict):
            scaled_portfolio["metadata"] = {}
        scaled_portfolio["metadata"]["graduated_throttle"] = graduated_throttle

        # 6. Lưu snapshot cache/a_allocator_latest.json để phục vụ FastAPI Endpoint & Dashboard
        try:
            latest_cache_path = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")
            cache_dir = os.path.dirname(latest_cache_path) or "cache"
            os.makedirs(cache_dir, exist_ok=True)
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
                "drift_detected": drift_flag,
                "graduated_throttle": graduated_throttle,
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
                
            with open(latest_cache_path, "w", encoding="utf-8") as f:
                json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
                
            if date:
                clean_d = date.replace("-", "")
                dated_cache_path = os.path.join(cache_dir, f"a_allocator_{clean_d}.json")
                with open(dated_cache_path, "w", encoding="utf-8") as f:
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
