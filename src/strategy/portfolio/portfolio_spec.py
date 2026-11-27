# -*- coding: utf-8 -*-
"""
portfolio_spec.py — Pure Functional Portfolio Specification Engine (Sprint 59 Task 59.2b)
========================================================================================
Toàn bộ logic kết hợp, sinh lệnh và hạch toán danh mục đa tài sản (Multi-Asset):
1. PA X7: Multi-Vote Giao Thoa >= 2
2. PA X2: Triple Brain Union
3. PA3: Baseline Benchmark (PA Current)
Thuần hàm, 100% Deterministic, không I/O.
"""

import math
import os
from typing import Dict, List, Tuple, Any, Optional, Callable


def _resolve_payout_mode_safe() -> str:
    """Resolve payout mode from evolutionary_gym, env, or evolution_engine.yaml with offline fallback.
    (Phân giải chế độ giá vé an toàn với mặc định offline.)
    """
    try:
        from src.strategy.evolutionary_gym import resolve_payout_mode
        return resolve_payout_mode()
    except Exception:
        env_mode = os.environ.get("DINHSO_PAYOUT_MODE", "").strip().lower()
        if env_mode in ("offline", "online"):
            return env_mode
        try:
            import yaml
            cfg_path = os.path.join("config", "evolution_engine.yaml")
            if os.path.exists(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                mode = str(data.get("payout_mode", "offline")).strip().lower()
                if mode in ("offline", "online"):
                    return mode
        except Exception:
            pass
        return "offline"


def _resolve_match2_unit_payout() -> Tuple[float, float]:
    """Return (unit_cost_vnd, unit_payout_vnd) per 1 Match2 contract from SSoT payout config.
    (Lấy đơn giá và thưởng 1 HĐ Match2 theo bảng giá hiện hành, fallback offline 23k/80k.)
    """
    try:
        from src.strategy.evolutionary_gym import get_payout_config
        mode = _resolve_payout_mode_safe()
        cfg = get_payout_config("MB", mode)
        unit_cost = float(cfg.get("match2_cost", 115.0)) / 5.0 * 1000.0
        unit_payout = float(cfg.get("match2_payout", 400.0)) / 5.0 * 1000.0
        if unit_cost > 0 and unit_payout > 0:
            return unit_cost, unit_payout
    except Exception:
        pass
    return 23000.0, 80000.0


def calc_metrics(daily_cost: List[float], daily_payout: List[float], daily_pnl: List[float]) -> Dict[str, Any]:
    """
    Tính toán 8+ chỉ số tài chính chuẩn hóa cho chuỗi PnL hàng ngày.
    """
    n_days = len(daily_cost)
    if n_days == 0:
        return {
            'avg_cost': 0, 'net_pnl': 0, 'hit_rate': 0.0,
            'max_dd': 0, 'safe_bank': 0, 'true_roi': 0.0,
            'sharpe': 0.0, 'active_days': 0,
            'roll_30d': 0, 'roll_60d': 0, 'roll_90d': 0
        }

    tot_cost = sum(daily_cost)
    tot_payout = sum(daily_payout)
    net_pnl = tot_payout - tot_cost
    active_days = sum(1 for c in daily_cost if c > 0)
    hit_days = sum(1 for p in daily_payout if p > 0)
    hit_rate = (hit_days / active_days * 100.0) if active_days > 0 else 0.0

    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for net in daily_pnl:
        cum += net
        if cum > peak:
            peak = cum
        if peak - cum > max_dd:
            max_dd = peak - cum

    safe_bank = max_dd * 1.2 if max_dd > 0 else (tot_cost / max(n_days, 1)) * 10.0
    true_roi = (net_pnl / safe_bank * 100.0) if safe_bank > 0 else 0.0

    mean_pnl = net_pnl / max(n_days, 1)
    std_pnl = (sum((x - mean_pnl) ** 2 for x in daily_pnl) / max(n_days, 1)) ** 0.5
    sharpe = (mean_pnl / (std_pnl + 1e-9) * math.sqrt(365)) if std_pnl > 0 else 0.0

    return {
        'avg_cost': round(tot_cost / n_days),
        'net_pnl': round(net_pnl),
        'hit_rate': round(hit_rate, 1),
        'max_dd': round(max_dd),
        'safe_bank': round(safe_bank),
        'true_roi': round(true_roi, 1),
        'sharpe': round(sharpe, 2),
        'active_days': active_days,
        'roll_30d': round(sum(daily_pnl[-30:])),
        'roll_60d': round(sum(daily_pnl[-60:])),
        'roll_90d': round(sum(daily_pnl[-90:])),
    }


def _is_inactive_mode(component_modes: Optional[Dict[str, str]], key: str) -> bool:
    """Return True if a component is inactive/shadowed and must not emit LIVE votes or stake (Kiểm tra nhánh bị khóa/shadow)."""
    return (component_modes or {}).get(key, "LIVE") in ("SHADOW", "DEGRADED_SHADOW", "DISABLED", "PAUSED", "SUSPENDED")


def _safe_top(
    get_top_fn: Callable[[str, int], List[str]],
    component_modes: Optional[Dict[str, str]],
    primary_key: str,
    fallback_key: Optional[str],
    k: int,
) -> List[str]:
    """Fetch top-k numbers while respecting SHADOW/DISABLED modes on both primary and fallback keys (Lấy top-k tôn trọng SHADOW)."""
    if not _is_inactive_mode(component_modes, primary_key):
        res = get_top_fn(primary_key, k)
        if res:
            return res
    if fallback_key and not _is_inactive_mode(component_modes, fallback_key):
        return get_top_fn(fallback_key, k) or []
    return []


def pa_x7(
    get_top_fn: Callable[[str, int], List[str]],
    component_modes: Optional[Dict[str, str]] = None,
    stake_table: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    PA X7: Multi-Vote Giao Thoa >= 2
    - Match2: Union M1_CB2 Top-2, M2_CB2 Top-4, M3_CB2 Top-2 -> chỉ giữ số >= 2 phiếu, Allocate vote*3 HĐ (fallback M1 Top-2 x 3 HĐ)
    - Top2: M4_Top2 Top-1 x 5,000đ (stake=0 nếu M4 ở mode SHADOW)
    - Combo2: M1_CB2 Top-1 + M2_CB2 Top-1 x combo2_stake_vnd (mặc định 23,000đ; 0 nếu SHADOW hoặc stake=0)
    """
    m1_nums = set(_safe_top(get_top_fn, component_modes, 'm1_combo2', 'm1_match2', 2))
    m2_nums = set(_safe_top(get_top_fn, component_modes, 'm2_combo2', 'm2_match2', 4))
    m3_nums = set(_safe_top(get_top_fn, component_modes, 'm3_combo2', 'm3_match2', 2))

    m2_orders = {}
    for n in (m1_nums | m2_nums | m3_nums):
        v = sum(1 for s in [m1_nums, m2_nums, m3_nums] if n in s)
        if v >= 2:
            m2_orders[n] = v * 3

    if not m2_orders:
        for n in _safe_top(get_top_fn, component_modes, 'm1_combo2', 'm1_match2', 2):
            m2_orders[n] = 3

    # Top2 Sniper nhánh
    t1_t3 = get_top_fn('m4_top2', 1) or get_top_fn('m1_top3', 1)
    is_m4_shadow = _is_inactive_mode(component_modes, 'm4_top2')
    t2_base = float((stake_table or {}).get('top2_stake_vnd', 5000.0))
    t2_stake = 0.0 if is_m4_shadow else t2_base
    t2_orders = {t1_t3[0]: t2_stake} if t1_t3 else {}

    # Combo2 Song thủ (Tôn trọng SHADOW và stake_table.combo2_stake_vnd)
    cb2_stake = float((stake_table or {}).get('combo2_stake_vnd', 23000.0))
    t1_cb1 = [] if _is_inactive_mode(component_modes, 'm1_combo2') else get_top_fn('m1_combo2', 1)
    t1_cb2 = [] if _is_inactive_mode(component_modes, 'm2_combo2') else get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if cb2_stake > 0 and t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], cb2_stake))

    return {
        'Consensus >= 2 [M1+M2+M3] -> Match2': {'match2': m2_orders, 'loai': 'Match 2'},
        'Top-1 M4 -> Top2 Sniper': {'top2': t2_orders, 'loai': 'Top ĐB'},
        'Song Thủ [M1+M2] -> Combo2': {'combo2': cb2_orders, 'loai': 'Combo 2'}
    }


def pa_x2(
    get_top_fn: Callable[[str, int], List[str]],
    component_modes: Optional[Dict[str, str]] = None,
    stake_table: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    PA X2: Triple Brain (M1+M2+M3)
    - Match2: Union Top-2 của M1/M2/M3 CB2, Allocate 3 + (vote - 1)*2 HĐ
    - Top2: M4_Top2 Top-1 x 10,000đ (stake=0 nếu M4 ở mode SHADOW)
    - Combo2: M1_CB2 Top-1 + M2_CB2 Top-1 x combo2_stake_vnd (mặc định 23,000đ; 0 nếu SHADOW hoặc stake=0)
    """
    m1_nums = set(_safe_top(get_top_fn, component_modes, 'm1_combo2', 'm1_match2', 2))
    m2_nums = set(_safe_top(get_top_fn, component_modes, 'm2_combo2', 'm2_match2', 2))
    m3_nums = set(_safe_top(get_top_fn, component_modes, 'm3_combo2', 'm3_match2', 2))

    m2_orders = {}
    for n in (m1_nums | m2_nums | m3_nums):
        v = sum(1 for s in [m1_nums, m2_nums, m3_nums] if n in s)
        m2_orders[n] = 3 + (v - 1) * 2

    t1_t3 = get_top_fn('m4_top2', 1) or get_top_fn('m1_top3', 1)
    is_m4_shadow = _is_inactive_mode(component_modes, 'm4_top2')
    t2_base = float((stake_table or {}).get('top2_stake_vnd', 10000.0))
    t2_stake = 0.0 if is_m4_shadow else t2_base
    t2_orders = {t1_t3[0]: t2_stake} if t1_t3 else {}

    cb2_stake = float((stake_table or {}).get('combo2_stake_vnd', 23000.0))
    t1_cb1 = [] if _is_inactive_mode(component_modes, 'm1_combo2') else get_top_fn('m1_combo2', 1)
    t1_cb2 = [] if _is_inactive_mode(component_modes, 'm2_combo2') else get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if cb2_stake > 0 and t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], cb2_stake))

    return {
        'Triple Brain Union [M1+M2+M3] -> Match2': {'match2': m2_orders, 'loai': 'Match 2'},
        'Top-1 M4 -> Top2 Sniper': {'top2': t2_orders, 'loai': 'Top ĐB'},
        'Song Thủ [M1+M2] -> Combo2': {'combo2': cb2_orders, 'loai': 'Combo 2'}
    }


def pa_current(
    get_top_fn: Callable[[str, int], List[str]],
    component_modes: Optional[Dict[str, str]] = None,
    stake_table: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    PA3: Baseline Benchmark (PA Current — BUG-FIX 63-C1 Hardened)
    - Match2: Lấy số thực tế từ M1 (k tối đa theo Gene), chỉ boost nếu M2 thực sự active và có số giao thoa độc lập.
    - Top2: M4_Top2 (stake=0 khi SHADOW hoặc disabled).
    - Combo2: M1 Top-1 + M2 Top-1 x combo2_stake_vnd (mặc định 50,000đ; 0 nếu SHADOW hoặc stake=0).
    """
    m2_orders = {}
    cb1_nums = _safe_top(get_top_fn, component_modes, 'm1_combo2', 'm1_match2', 3)
    for n in cb1_nums:
        m2_orders[n] = 5

    cb2_nums = _safe_top(get_top_fn, component_modes, 'm2_combo2', 'm2_match2', 3)
    if cb1_nums and cb2_nums:
        for n in set(cb1_nums).intersection(set(cb2_nums)):
            m2_orders[n] = m2_orders.get(n, 0) + 5

    if component_modes is not None:
        cb3_nums = _safe_top(get_top_fn, component_modes, 'm3_combo2', 'm3_match2', 3)
    else:
        # Preserve legacy baseline replay when component_modes is omitted and only m3_combo2 exists
        try:
            cb3_nums = get_top_fn('m3_match2', 3) or []
        except KeyError:
            cb3_nums = []
    if cb1_nums and cb3_nums:
        for n in set(cb1_nums).intersection(set(cb3_nums)):
            m2_orders[n] = m2_orders.get(n, 0) + 5

    # Top2 Sniper nhánh (stake = 0 nếu SHADOW hoặc disabled)
    is_m4_shadow = _is_inactive_mode(component_modes, 'm4_top2')
    t2_base = float((stake_table or {}).get('top2_stake_vnd', 10000.0))
    base_t2_stake = 0.0 if is_m4_shadow else t2_base
    boost_t2_stake = 0.0 if is_m4_shadow else (t2_base * 2.0)

    t3_t3 = [] if is_m4_shadow else (get_top_fn('m4_top2', 3) or get_top_fn('m1_top3', 3))
    t2_orders = {}
    for n in t3_t3:
        t2_orders[n] = base_t2_stake
    if cb2_nums and t3_t3:
        for n in set(cb2_nums).intersection(set(t3_t3)):
            t2_orders[n] = t2_orders.get(n, 0.0) + boost_t2_stake

    # Combo2: Chỉ ghép khi cả 2 module đều active, stake > 0 và có số khác nhau
    cb2_stake = float((stake_table or {}).get('combo2_stake_vnd', 50000.0))
    t1_cb1 = [] if _is_inactive_mode(component_modes, 'm1_combo2') else get_top_fn('m1_combo2', 1)
    t1_cb2 = [] if _is_inactive_mode(component_modes, 'm2_combo2') else get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if cb2_stake > 0 and t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], cb2_stake))

    return {
        'M1 Components + Giao Thoa M2 -> Match2': {'match2': m2_orders, 'loai': 'Match 2'},
        'Top-3 M4 -> Top2': {'top2': t2_orders, 'loai': 'Top ĐB'},
        'Song Thủ [M1+M2] 50K -> Combo2': {'combo2': cb2_orders, 'loai': 'Combo 2'}
    }


def simulate_pa(
    orders_fn: Callable[[Callable[[str, int], List[str]], Optional[Dict[str, str]]], Dict[str, Any]],
    dates: List[str],
    draws_dict: Dict[str, Dict[str, Any]],
    preds_getter: Callable[[str, str, int], List[str]],
    component_modes: Optional[Dict[str, str]] = None
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    """
    Mô phỏng hạch toán PnL danh mục trên chuỗi ngày xác định.
    Trả về (pa_stats, components_stats).
    """
    pa_cost: List[float] = []
    pa_payout: List[float] = []
    pa_pnl: List[float] = []
    comp_data: Dict[str, Dict[str, List[float]]] = {}

    unit_cost, unit_payout = _resolve_match2_unit_payout()

    for d in dates:
        dr = draws_dict.get(d)
        if not dr:
            continue

        def get_top_for_day(role: str, k: int) -> List[str]:
            return preds_getter(role, d, k)

        comp_orders = orders_fn(get_top_for_day, component_modes)
        c_tot = 0.0
        p_tot = 0.0

        for comp_name, comp_o in comp_orders.items():
            if comp_name not in comp_data:
                comp_data[comp_name] = {'cost': [], 'payout': [], 'pnl': []}

            c_comp = 0.0
            p_comp = 0.0

            # Match2: dynamic unit cost/payout per contract from SSoT
            for num, hd in comp_o.get('match2', {}).items():
                cost = float(hd) * unit_cost
                nhay = dr.get('match2', []).count(num)
                payout = float(hd) * unit_payout * nhay
                c_comp += cost
                p_comp += payout

            # Top2 (Top ĐB): 1 ăn 70
            for num, amt in comp_o.get('top2', {}).items():
                cost = float(amt)
                top2_num = dr.get('top2')
                payout = cost * 70.0 if (top2_num and num == top2_num) else 0.0
                c_comp += cost
                p_comp += payout

            # Combo2: 1 ăn 10
            match2_set = dr.get('match2_set', set(dr.get('match2', [])))
            for item in comp_o.get('combo2', []):
                n1, n2, amt = item[0], item[1], float(item[2])
                cost = amt
                payout = amt * 10.0 if (n1 in match2_set and n2 in match2_set) else 0.0
                c_comp += cost
                p_comp += payout

            net_comp = p_comp - c_comp
            comp_data[comp_name]['cost'].append(c_comp)
            comp_data[comp_name]['payout'].append(p_comp)
            comp_data[comp_name]['pnl'].append(net_comp)

            c_tot += c_comp
            p_tot += p_comp

        net_tot = p_tot - c_tot
        pa_cost.append(c_tot)
        pa_payout.append(p_tot)
        pa_pnl.append(net_tot)

    pa_stats = calc_metrics(pa_cost, pa_payout, pa_pnl)
    comps_stats = {
        k: calc_metrics(v['cost'], v['payout'], v['pnl'])
        for k, v in comp_data.items()
    }
    return pa_stats, comps_stats


def format_orders_to_grading_targets(comp_orders: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chuyển đổi lệnh từ các nhánh portfolio sang định dạng targets chuẩn mà
    grading_engine.py đọc hiểu:
    targets = {
        "match2": {"orders": [{"number": "45", "cost_vnd": 69000.0, "contracts": 3}]},
        "top2": {"orders": [{"number": "89", "cost_vnd": 5000.0}]},
        "cb2": {"orders": [{"combo": ["45", "75"], "cost_vnd": 23000.0}]}
    }
    """
    m2_orders_list = []
    t2_orders_list = []
    cb2_orders_list = []

    unit_cost, _ = _resolve_match2_unit_payout()

    for comp_name, comp_o in comp_orders.items():
        # Match2
        for num, hd in comp_o.get('match2', {}).items():
            cost = float(hd) * unit_cost
            m2_orders_list.append({
                "number": str(num).zfill(2),
                "selection": str(num).zfill(2),
                "contracts": int(hd),
                "cost_vnd": cost
            })
        # Top2
        for num, amt in comp_o.get('top2', {}).items():
            cost = float(amt)
            if cost > 0:
                t2_orders_list.append({
                    "number": str(num).zfill(2),
                    "selection": str(num).zfill(2),
                    "cost_vnd": cost
                })
        # Combo2
        for item in comp_o.get('combo2', []):
            n1, n2, amt = str(item[0]).zfill(2), str(item[1]).zfill(2), float(item[2])
            if amt > 0:
                cb2_orders_list.append({
                    "combo": [n1, n2],
                    "cost_vnd": amt
                })

    return {
        "targets": {
            "match2": {"orders": m2_orders_list},
            "top2": {"orders": t2_orders_list},
            "cb2": {"orders": cb2_orders_list}
        }
    }

