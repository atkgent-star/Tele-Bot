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
from typing import Dict, List, Tuple, Any, Optional, Callable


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


def pa_x7(get_top_fn: Callable[[str, int], List[str]], component_modes: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    PA X7: Multi-Vote Giao Thoa >= 2
    - Match2: Union M1_CB2 Top-2, M2_CB2 Top-4, M3_CB2 Top-2 -> chỉ giữ số >= 2 phiếu, Allocate vote*3 HĐ (fallback M1 Top-2 x 3 HĐ)
    - Top2: M4_Top2 Top-1 x 5,000đ (stake=0 nếu M4 ở mode SHADOW)
    - Combo2: M1_CB2 Top-1 + M2_CB2 Top-1 x 23,000đ
    """
    m1_nums = set(get_top_fn('m1_combo2', 2))
    m2_nums = set(get_top_fn('m2_combo2', 4))
    m3_nums = set(get_top_fn('m3_combo2', 2))

    m2_orders = {}
    for n in (m1_nums | m2_nums | m3_nums):
        v = sum(1 for s in [m1_nums, m2_nums, m3_nums] if n in s)
        if v >= 2:
            m2_orders[n] = v * 3

    if not m2_orders:
        for n in get_top_fn('m1_combo2', 2):
            m2_orders[n] = 3

    # Top2 Sniper nhánh
    t1_t3 = get_top_fn('m4_top2', 1) or get_top_fn('m1_top3', 1)
    m4_mode = (component_modes or {}).get('m4_top2', 'LIVE')
    is_m4_shadow = m4_mode in ('SHADOW', 'DISABLED', 'PAUSED', 'SUSPENDED')
    t2_stake = 0.0 if is_m4_shadow else 5000.0
    t2_orders = {t1_t3[0]: t2_stake} if t1_t3 else {}

    # Combo2 Song thủ
    t1_cb1 = get_top_fn('m1_combo2', 1)
    t1_cb2 = get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], 23000.0))

    return {
        'Consensus >= 2 [M1+M2+M3] -> Match2': {'match2': m2_orders, 'loai': 'Match 2'},
        'Top-1 M4 -> Top2 Sniper': {'top2': t2_orders, 'loai': 'Top ĐB'},
        'Song Thủ [M1+M2] -> Combo2': {'combo2': cb2_orders, 'loai': 'Combo 2'}
    }


def pa_x2(get_top_fn: Callable[[str, int], List[str]], component_modes: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    PA X2: Triple Brain (M1+M2+M3)
    - Match2: Union Top-2 của M1/M2/M3 CB2, Allocate 3 + (vote - 1)*2 HĐ
    - Top2: M4_Top2 Top-1 x 10,000đ (stake=0 nếu M4 ở mode SHADOW)
    - Combo2: M1_CB2 Top-1 + M2_CB2 Top-1 x 23,000đ
    """
    m1_nums = set(get_top_fn('m1_combo2', 2))
    m2_nums = set(get_top_fn('m2_combo2', 2))
    m3_nums = set(get_top_fn('m3_combo2', 2))

    m2_orders = {}
    for n in (m1_nums | m2_nums | m3_nums):
        v = sum(1 for s in [m1_nums, m2_nums, m3_nums] if n in s)
        m2_orders[n] = 3 + (v - 1) * 2

    t1_t3 = get_top_fn('m4_top2', 1) or get_top_fn('m1_top3', 1)
    m4_mode = (component_modes or {}).get('m4_top2', 'LIVE')
    is_m4_shadow = m4_mode in ('SHADOW', 'DISABLED', 'PAUSED', 'SUSPENDED')
    t2_stake = 0.0 if is_m4_shadow else 10000.0
    t2_orders = {t1_t3[0]: t2_stake} if t1_t3 else {}

    t1_cb1 = get_top_fn('m1_combo2', 1)
    t1_cb2 = get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], 23000.0))

    return {
        'Triple Brain Union [M1+M2+M3] -> Match2': {'match2': m2_orders, 'loai': 'Match 2'},
        'Top-1 M4 -> Top2 Sniper': {'top2': t2_orders, 'loai': 'Top ĐB'},
        'Song Thủ [M1+M2] -> Combo2': {'combo2': cb2_orders, 'loai': 'Combo 2'}
    }


def pa_current(get_top_fn: Callable[[str, int], List[str]], component_modes: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    PA3: Baseline Benchmark (PA Current — BUG-FIX 63-C1 Hardened)
    - Match2: Lấy số thực tế từ M1 (k tối đa theo Gene), chỉ boost nếu M2 thực sự có số giao thoa độc lập.
    - Top2: M4_Top2 (stake=0 khi SHADOW hoặc disabled).
    - Combo2: M1 Top-1 + M2 Top-1 x 50,000đ (chỉ Allocate khi cả 2 module đều active và khác số).
    """
    m2_orders = {}
    cb1_nums = get_top_fn('m1_combo2', 3) or get_top_fn('m1_match2', 3)
    for n in cb1_nums:
        m2_orders[n] = 5

    cb2_nums = get_top_fn('m2_combo2', 3) or get_top_fn('m2_match2', 3)
    if cb1_nums and cb2_nums:
        for n in set(cb1_nums).intersection(set(cb2_nums)):
            m2_orders[n] = m2_orders.get(n, 0) + 5

    # Top2 Sniper nhánh (stake = 0 nếu SHADOW hoặc disabled)
    m4_mode = (component_modes or {}).get('m4_top2', 'LIVE')
    is_m4_shadow = m4_mode in ('SHADOW', 'DISABLED', 'PAUSED', 'SUSPENDED')
    base_t2_stake = 0.0 if is_m4_shadow else 10000.0
    boost_t2_stake = 0.0 if is_m4_shadow else 20000.0

    t3_t3 = [] if is_m4_shadow else (get_top_fn('m4_top2', 3) or get_top_fn('m1_top3', 3))
    t2_orders = {}
    for n in t3_t3:
        t2_orders[n] = base_t2_stake
    if cb2_nums and t3_t3:
        for n in set(cb2_nums).intersection(set(t3_t3)):
            t2_orders[n] = t2_orders.get(n, 0.0) + boost_t2_stake

    # Combo2: Chỉ ghép khi cả 2 module đều active và có số khác nhau
    t1_cb1 = get_top_fn('m1_combo2', 1)
    t1_cb2 = get_top_fn('m2_combo2', 1)
    cb2_orders = []
    if t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
        cb2_orders.append((t1_cb1[0], t1_cb2[0], 50000.0))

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

            # Match2: 23K/HĐ, ăn 80K/nháy
            for num, hd in comp_o.get('match2', {}).items():
                cost = float(hd) * 23000.0
                nhay = dr.get('match2', []).count(num)
                payout = float(hd) * 80000.0 * nhay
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

    for comp_name, comp_o in comp_orders.items():
        # Match2
        for num, hd in comp_o.get('match2', {}).items():
            cost = float(hd) * 23000.0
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

