# -*- coding: utf-8 -*-
"""
canonical_metrics.py — SSoT Canonical Calculator for 8 Financial Metrics (T1.5 / AC-03)
========================================================================================
1. Net PnL (VND)
2. Win Rate (%)
3. n_trades (int)
4. Max Drawdown (VND)
5. Required Capital (VND)
6. Turnover (VND)
7. Turnover ROI (%)
8. Capital ROE (%)

Đặc tả:
- Không bao giờ default cost=1000 hay pnl=0 khi thiếu trường bắt buộc.
- Hỗ trợ chuyển đổi đơn vị minh bạch (VND vs kVND).
- Tính toán chênh lệch (Deltas) giữa Lab/OOS và Sandbox.
"""

import math
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field, field_validator


class IncompleteLedgerError(ValueError):
    """Ném ra khi ticket hoặc ledger thiếu trường tài chính bắt buộc."""
    pass


class UnitMismatchError(ValueError):
    """Ném ra khi đơn vị tiền tệ không xác định hoặc không được hỗ trợ."""
    pass


class CanonicalFinancialMetrics(BaseModel):
    """Mô hình 8 chỉ số tài chính chuẩn hóa của Viện Kiểm Sát."""
    net_pnl_vnd: float = Field(..., description="Lợi nhuận ròng thực tế bằng VNĐ")
    win_rate_pct: float = Field(..., description="Tỷ lệ thắng nhị phân theo vé %")
    multi_hit_rate_pct: Optional[float] = Field(default=None, description="Tỷ lệ thắng đa hit % (nếu có raw_hit_count)")
    n_trades: int = Field(..., description="Tổng số lệnh/vé giao dịch")
    max_drawdown_vnd: float = Field(..., description="Drawdown tối đa bằng VNĐ")
    required_capital_vnd: float = Field(..., description="Vốn yêu cầu tối thiểu (VNĐ)")
    turnover_vnd: float = Field(..., description="Tổng vốn luân chuyển (VNĐ)")
    turnover_roi_pct: float = Field(..., description="Tỷ suất sinh lời trên vốn luân chuyển (ROI %)")
    capital_roe_pct: float = Field(..., description="Hiệu suất sinh lời trên vốn thực bỏ (ROE %)")

    @field_validator(
        "net_pnl_vnd", "win_rate_pct", "max_drawdown_vnd",
        "required_capital_vnd", "turnover_vnd", "turnover_roi_pct", "capital_roe_pct"
    )
    @classmethod
    def check_finite(cls, v: float, info) -> float:
        if v is None or not math.isfinite(v):
            raise ValueError(f"Chỉ số {info.field_name} phải là số hữu hạn (không được NaN/Inf)")
        return float(v)

    @field_validator("multi_hit_rate_pct")
    @classmethod
    def check_optional_finite(cls, v: Optional[float], info) -> Optional[float]:
        if v is not None and not math.isfinite(v):
            raise ValueError(f"Chỉ số {info.field_name} phải là số hữu hạn (không được NaN/Inf)")
        return float(v) if v is not None else None


def compute_canonical_metrics(
    tickets: List[Dict[str, Any]],
    unit: str = "VND",
    min_capital_vnd: float = 1_000_000.0,
    capital_multiplier: float = 1.2
) -> CanonicalFinancialMetrics:
    """
    Tính toán 8 chỉ số tài chính chuẩn hóa từ danh sách vé giao dịch (tickets/ledger).
    
    Yêu cầu:
    - Nếu tickets rỗng: trả về 8 chỉ số bằng 0, required_capital = min_capital_vnd.
    - Không được default ngầm các giá trị cost hoặc pnl nếu thiếu trường.
    """
    unit_clean = unit.upper().strip()
    if unit_clean == "VND":
        scale = 1.0
    elif unit_clean in ("KVND", "K_VND", "K"):
        scale = 1_000.0
    else:
        raise UnitMismatchError(f"Đơn vị tiền tệ không được hỗ trợ: '{unit}'. Chỉ chấp nhận 'VND' hoặc 'kVND'.")

    if not tickets:
        return CanonicalFinancialMetrics(
            net_pnl_vnd=0.0,
            win_rate_pct=0.0,
            n_trades=0,
            max_drawdown_vnd=0.0,
            required_capital_vnd=float(min_capital_vnd),
            turnover_vnd=0.0,
            turnover_roi_pct=0.0,
            capital_roe_pct=0.0,
        )

    total_cost_vnd = 0.0
    total_pnl_vnd = 0.0
    wins_count = 0
    total_raw_hits = 0
    cum_pnl = 0.0
    peak_pnl = 0.0
    max_dd_vnd = 0.0
    costs_list: List[float] = []
    daily_pnl_map: Dict[str, float] = {}
    has_any_date = False

    for idx, t in enumerate(tickets):
        # Trích xuất cost
        raw_cost = None
        if unit_clean == "VND":
            if "cost_vnd" in t and t["cost_vnd"] is not None:
                raw_cost = t["cost_vnd"]
            elif "cost" in t and t["cost"] is not None:
                raw_cost = t["cost"]
        else:  # kVND
            if "cost_k" in t and t["cost_k"] is not None:
                raw_cost = t["cost_k"]
            elif "cost" in t and t["cost"] is not None:
                raw_cost = t["cost"]

        if raw_cost is None:
            raise IncompleteLedgerError(
                f"Ticket #{idx} thiếu trường chi phí bắt buộc ('cost_vnd'/'cost' cho VND hoặc 'cost_k' cho kVND)"
            )

        # Trích xuất pnl
        raw_pnl = None
        if unit_clean == "VND":
            if "pnl_vnd" in t and t["pnl_vnd"] is not None:
                raw_pnl = t["pnl_vnd"]
            elif "pnl" in t and t["pnl"] is not None:
                raw_pnl = t["pnl"]
        else:  # kVND
            if "pnl_k" in t and t["pnl_k"] is not None:
                raw_pnl = t["pnl_k"]
            elif "pnl" in t and t["pnl"] is not None:
                raw_pnl = t["pnl"]

        if raw_pnl is None:
            raise IncompleteLedgerError(
                f"Ticket #{idx} thiếu trường lợi nhuận bắt buộc ('pnl_vnd'/'pnl' cho VND hoặc 'pnl_k' cho kVND)"
            )

        try:
            cost_vnd = float(raw_cost) * scale
            pnl_vnd = float(raw_pnl) * scale
        except (ValueError, TypeError) as e:
            raise IncompleteLedgerError(f"Ticket #{idx} có giá trị cost hoặc pnl không hợp lệ: {e}")

        if not (math.isfinite(cost_vnd) and math.isfinite(pnl_vnd)):
            raise IncompleteLedgerError(f"Ticket #{idx} chứa giá trị NaN hoặc Inf (cost={cost_vnd}, pnl={pnl_vnd})")

        total_cost_vnd += cost_vnd
        total_pnl_vnd += pnl_vnd
        costs_list.append(cost_vnd)

        # Xác định hit / win (binary ticket win vs multi-hit count)
        is_hit_ticket = False
        if "hit" in t and t["hit"] is not None:
            is_hit_ticket = bool(t["hit"])
        elif pnl_vnd > 0:
            is_hit_ticket = True
        if is_hit_ticket:
            wins_count += 1

        if "raw_hit_count" in t and t["raw_hit_count"] is not None:
            try:
                total_raw_hits += max(0, int(t["raw_hit_count"]))
            except (ValueError, TypeError):
                total_raw_hits += (1 if is_hit_ticket else 0)
        else:
            total_raw_hits += (1 if is_hit_ticket else 0)

        t_date = str(t.get("date") or "").strip()[:10]
        if t_date:
            has_any_date = True
            daily_pnl_map[t_date] = daily_pnl_map.get(t_date, 0.0) + pnl_vnd

        # Fallback per-ticket cumulative drawdown (used only if tickets have no date)
        cum_pnl += pnl_vnd
        if cum_pnl > peak_pnl:
            peak_pnl = cum_pnl
        dd = peak_pnl - cum_pnl
        if dd > max_dd_vnd:
            max_dd_vnd = dd

    # Date-aggregated chronological drawdown when date field is present (T-61-04 parity with Stage 3)
    if has_any_date and daily_pnl_map:
        d_cum = 0.0
        d_peak = 0.0
        d_max_dd = 0.0
        for d_key in sorted(daily_pnl_map.keys()):
            d_cum += daily_pnl_map[d_key]
            if d_cum > d_peak:
                d_peak = d_cum
            d_dd = d_peak - d_cum
            if d_dd > d_max_dd:
                d_max_dd = d_dd
        max_dd_vnd = d_max_dd

    n_trades = len(tickets)
    win_rate_pct = round((wins_count / n_trades) * 100.0, 2)
    multi_hit_rate_pct = round((total_raw_hits / n_trades) * 100.0, 2)
    max_single_cost = max(costs_list) if costs_list else 0.0

    # Required capital: max(max_dd * multiplier, single_trade_cost * 10, min_capital_vnd)
    required_capital_vnd = round(
        max(float(max_dd_vnd) * capital_multiplier, float(max_single_cost) * 10.0, float(min_capital_vnd)),
        2
    )

    turnover_roi_pct = round((total_pnl_vnd / total_cost_vnd) * 100.0, 2) if total_cost_vnd > 0 else 0.0
    capital_roe_pct = round((total_pnl_vnd / required_capital_vnd) * 100.0, 2) if required_capital_vnd > 0 else 0.0

    return CanonicalFinancialMetrics(
        net_pnl_vnd=round(total_pnl_vnd, 2),
        win_rate_pct=win_rate_pct,
        multi_hit_rate_pct=multi_hit_rate_pct,
        n_trades=n_trades,
        max_drawdown_vnd=round(max_dd_vnd, 2),
        required_capital_vnd=required_capital_vnd,
        turnover_vnd=round(total_cost_vnd, 2),
        turnover_roi_pct=turnover_roi_pct,
        capital_roe_pct=capital_roe_pct,
    )


def compute_metric_deltas(
    lab_metrics: Dict[str, Any],
    sandbox_metrics: CanonicalFinancialMetrics,
    is_combo: bool = False
) -> Dict[str, float]:
    """
    Tính toán chênh lệch (Deltas) giữa Lab/OOS và Sandbox (Reality Gap).
    """
    lab_wr = float(lab_metrics.get("win_rate") or 0.0)
    lab_roi = float(lab_metrics.get("roi_pct") or 0.0)
    lab_trades = int(lab_metrics.get("trades") or 0)

    # WinRate Drift: Combo luôn là 0.0 theo contract
    if is_combo:
        delta_win_rate_pct = 0.0
    else:
        delta_win_rate_pct = round(abs(lab_wr - sandbox_metrics.win_rate_pct), 2)

    # ROI Drift
    turnover_roi = sandbox_metrics.turnover_roi_pct
    if is_combo:
        delta_roi_pct = 0.0 if turnover_roi > 0 else round(abs(turnover_roi), 2)
    elif lab_roi > 0 and turnover_roi < lab_roi:
        delta_roi_pct = round(lab_roi - turnover_roi, 2)
    elif lab_roi <= 0 and turnover_roi < lab_roi:
        delta_roi_pct = round(abs(lab_roi - turnover_roi), 2)
    else:
        delta_roi_pct = 0.0

    delta_pnl_pct = delta_roi_pct

    # Participation Drift
    if lab_trades != 0:
        participation_drift_pct = round(
            abs(lab_trades - sandbox_metrics.n_trades) / (abs(lab_trades) + 1e-6) * 100.0, 2
        )
    else:
        participation_drift_pct = 0.0

    return {
        "delta_win_rate_pct": delta_win_rate_pct,
        "delta_roi_pct": delta_roi_pct,
        "delta_pnl_pct": delta_pnl_pct,
        "participation_drift_pct": participation_drift_pct,
    }
