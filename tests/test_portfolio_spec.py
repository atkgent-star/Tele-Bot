# -*- coding: utf-8 -*-
"""
Unit tests for portfolio_spec.py (Sprint 59 Task 59.2b)
Assert 100% parity against sprint59-baseline.json.
"""

import json
import sqlite3
import pathlib
import pytest
from collections import defaultdict

from src.strategy.portfolio.portfolio_spec import (
    calc_metrics, pa_x7, pa_x2, pa_current, simulate_pa
)

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_calc_metrics_zero_and_synthetic():
    """Kiểm tra tính toán rỗng và dữ liệu mẫu."""
    res_zero = calc_metrics([], [], [])
    assert res_zero['net_pnl'] == 0
    assert res_zero['active_days'] == 0

    cost = [100.0, 100.0, 100.0]
    payout = [200.0, 0.0, 300.0]
    pnl = [100.0, -100.0, 200.0]
    m = calc_metrics(cost, payout, pnl)
    assert m['net_pnl'] == 200
    assert m['hit_rate'] == 66.7
    assert m['active_days'] == 3


def test_portfolio_spec_100_percent_parity_with_baseline():
    """Kiểm tra trùng khớp 100% kết quả mô phỏng với sprint59-baseline.json."""
    baseline_path = ROOT / '.abi_cache' / 'tasks' / 'sprint59-baseline.json'
    assert baseline_path.exists(), "File baseline snapshot phải tồn tại"

    with open(baseline_path, 'r', encoding='utf-8') as f:
        baseline_data = json.load(f)

    db_uri = f"file:{ROOT.as_posix()}/dinhso.db?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    draws_df = conn.execute("SELECT date, special_prize, all_prizes FROM daily_draws ORDER BY date ASC").fetchall()
    conn.close()

    draws = {}
    for d, sp, ap in draws_df:
        sp_str = str(sp or '')
        top2 = sp_str[-2:].zfill(2) if len(sp_str) >= 2 else None
        all_p = []
        try:
            pdict = json.loads(ap or '{}')
            for k, v in pdict.items():
                if isinstance(v, list):
                    for num in v:
                        if num: all_p.append(str(num)[-2:].zfill(2))
        except Exception:
            pass
        draws[d] = {'top2': top2, 'match2': all_p, 'match2_set': set(all_p)}

    def load_model_preds(p):
        d = defaultdict(list)
        if not p.exists():
            # F2-05 moved quarantined historical artifacts to models_champion/quarantine/ (Tìm fallback tại quarantine/)
            alt = p.parent / "quarantine" / p.name
            if alt.exists():
                p = alt
            else:
                return d
        with open(p, encoding='utf-8') as fh:
            fh.readline()
            for line in fh:
                line = line.strip()
                if not line: continue
                try:
                    row = json.loads(line)
                    d[row['date']].append((str(row['number']).zfill(2), float(row.get('proba', 0.0))))
                except Exception: pass
        for dt in d: d[dt].sort(key=lambda x: x[1], reverse=True)
        return d

    m1_cb2 = load_model_preds(ROOT / 'models_champion' / 'MB_m1_combo2_win_0_0012_m1_combo2_oos_audit.jsonl')
    m2_cb2 = load_model_preds(ROOT / 'models_champion' / 'MB_m2_combo2_win_1410_0318_m2_combo2_oos_audit.jsonl')
    m3_cb2 = load_model_preds(ROOT / 'models_champion' / 'MB_m3_combo2_win_0_0037_m3_combo2_oos_audit.jsonl')
    m1_t3  = load_model_preds(ROOT / 'models_champion_backup_20260921' / 'retired' / 'legacy_zombies' / 'MB_m1_top3_win_0_3cd1899_oos_audit.jsonl')

    model_map = {
        'm1_combo2': m1_cb2,
        'm2_combo2': m2_cb2,
        'm3_combo2': m3_cb2,
        'm4_top2': m1_t3,
        'm1_top3': m1_t3,
    }

    def preds_getter(role, d, k):
        return [x[0] for x in model_map[role].get(d, [])[:k]]

    valid_dates = sorted([d for d in draws if '2024-08-24' <= d <= '2026-09-08' and d in m1_cb2 and d in m2_cb2])
    assert len(valid_dates) == baseline_data['valid_dates_count']

    # 1. Test PA X7
    pa_s_x7, _ = simulate_pa(pa_x7, valid_dates, draws, preds_getter)
    rec_x7 = baseline_data['portfolios']['pa_x7']
    for k in ['net_pnl', 'max_dd', 'hit_rate', 'true_roi', 'sharpe', 'roll_30d']:
        assert pa_s_x7[k] == rec_x7[k], f"PA X7 metric {k} lệch: {pa_s_x7[k]} vs {rec_x7[k]}"

    # 2. Test PA X2
    pa_s_x2, _ = simulate_pa(pa_x2, valid_dates, draws, preds_getter)
    rec_x2 = baseline_data['portfolios']['pa_x2']
    for k in ['net_pnl', 'max_dd', 'hit_rate', 'true_roi', 'sharpe', 'roll_30d']:
        assert pa_s_x2[k] == rec_x2[k], f"PA X2 metric {k} lệch: {pa_s_x2[k]} vs {rec_x2[k]}"

    # 3. Test PA3 Baseline
    pa_s_pa3, _ = simulate_pa(pa_current, valid_dates, draws, preds_getter)
    rec_pa3 = baseline_data['portfolios']['pa3_baseline']
    for k in ['net_pnl', 'max_dd', 'hit_rate', 'true_roi', 'sharpe', 'roll_30d']:
        assert pa_s_pa3[k] == rec_pa3[k], f"PA3 metric {k} lệch: {pa_s_pa3[k]} vs {rec_pa3[k]}"


def test_component_mode_shadow_enforcement():
    """Kiểm tra khi m4_top2 ở mode SHADOW thì lệnh Top2 được đặt stake = 0."""
    def dummy_getter(role, k):
        return ['12', '34']

    # Khi không có SHADOW
    orders_live = pa_x7(dummy_getter, component_modes={'m4_top2': 'LIVE'})
    assert orders_live['Top-1 M4 -> Top2 Sniper']['top2']['12'] == 5000.0

    # Khi có SHADOW
    orders_shadow = pa_x7(dummy_getter, component_modes={'m4_top2': 'SHADOW'})
    assert orders_shadow['Top-1 M4 -> Top2 Sniper']['top2']['12'] == 0.0


def test_portfolio_bundle_manifest_validation():
    """Kiểm tra schema PortfolioBundleManifest và chống path traversal."""
    from src.mlops.pipeline_contracts import PortfolioBundleManifest, PortfolioComponentRole, ReasonCode

    # Kiểm tra ReasonCodes mới
    assert ReasonCode.COMPONENT_NOT_PRODUCTION_SAFE == "COMPONENT_NOT_PRODUCTION_SAFE"
    assert ReasonCode.COMPONENT_HASH_DRIFT == "COMPONENT_HASH_DRIFT"
    assert ReasonCode.COMPONENT_SHADOW_ONLY == "COMPONENT_SHADOW_ONLY"
    assert ReasonCode.BENCHMARK_UNDERPERFORM == "BENCHMARK_UNDERPERFORM"
    assert ReasonCode.PARAM_SENSITIVITY_FAIL == "PARAM_SENSITIVITY_FAIL"

    manifest = PortfolioBundleManifest(
        portfolio_id="PF_MB_x7",
        portfolio_name="Portfolio X7 Multi-Vote",
        bundle_hash="abc123hash",
        components={
            "m1_combo2": PortfolioComponentRole(
                role="m1_combo2", candidate_id="cand_1", bundle_hash="hash1", required_mode="LIVE"
            )
        },
        staged_at="2026-10-07T00:00:00"
    )
    assert manifest.portfolio_id == "PF_MB_x7"

    # Test chống path traversal
    with pytest.raises(ValueError):
        PortfolioBundleManifest(
            portfolio_id="../PF_MB_x7",
            portfolio_name="Portfolio X7",
            bundle_hash="hash",
            components={},
            staged_at="2026-10-07T00:00:00"
        )


def test_grading_engine_portfolio_settlement_parity():
    """Kiểm tra format_orders_to_grading_targets khớp 100% tỷ lệ tính thưởng của simulate_pa."""
    from src.strategy.portfolio.portfolio_spec import format_orders_to_grading_targets

    comp_orders = {
        'Consensus >= 2 [M1+M2+M3] -> Match2': {'match2': {'45': 3, '75': 6}},
        'Top-1 M4 -> Top2 Sniper': {'top2': {'89': 5000.0}},
        'Song Thủ [M1+M2] -> Combo2': {'combo2': [('45', '75', 23000.0)]}
    }

    targets_data = format_orders_to_grading_targets(comp_orders)
    targets = targets_data['targets']

    actual_top2 = ['89']
    actual_lo = ['45', '45', '75', '12', '34']

    # 1. Expected từ simulate_pa:
    expected_cost = (3 + 6) * 23000.0 + 5000.0 + 23000.0
    expected_payout = (3 * 80000.0 * 2) + (6 * 80000.0 * 1) + (5000.0 * 70.0) + (23000.0 * 10.0)
    expected_net = expected_payout - expected_cost

    # 2. Tính theo grading_engine logic
    total_cost = 0.0
    total_reward = 0.0
    payouts = {
        "top2_cost": 10.0, "top2_payout": 700.0,
        "match2_cost": 115.0, "match2_payout": 400.0,
        "combo2_cost": 50.0, "combo2_payout": 500.0
    }

    # Top2
    for o in targets.get("top2", {}).get("orders", []):
        c = float(o.get("cost_vnd", 0.0))
        total_cost += c
        sel = str(o.get("number")).zfill(2)
        if actual_top2 and sel in actual_top2:
            total_reward += (c / float(payouts["top2_cost"])) * float(payouts["top2_payout"])

    # Match2
    for o in targets.get("match2", {}).get("orders", []):
        c = float(o.get("cost_vnd", 0.0))
        total_cost += c
        sel = str(o.get("number")).zfill(2)
        times = actual_lo.count(sel)
        if times > 0:
            cost_hd = (float(payouts["match2_cost"]) / 5.0) * 1000.0
            payout_hd = (float(payouts["match2_payout"]) / 5.0) * 1000.0
            contracts = int(c / cost_hd) if cost_hd > 0 else 0
            total_reward += contracts * times * payout_hd

    # Combos
    for o in targets.get("cb2", {}).get("orders", []):
        c = float(o.get("cost_vnd", 0.0))
        total_cost += c
        combo_nums = [str(x).zfill(2) for x in (o.get("combo") or [])]
        if combo_nums and all(cn in actual_lo for cn in combo_nums):
            total_reward += (c / float(payouts["combo2_cost"])) * float(payouts["combo2_payout"])

    engine_net = total_reward - total_cost
    assert total_cost == expected_cost
    assert total_reward == expected_payout
    assert engine_net == expected_net


