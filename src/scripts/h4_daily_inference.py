"""
H4 Swarm Consensus Hybrid — Daily Inference & Telegram Signal Generator
Champion ID: H4_SwarmConsensus_v1
Strategy: Multi-Stream Swarm Consensus Matrix (Match 2 + Top 2)
Cơ chế: Multi-Tier Dynamic Sizing + Swarm Cross-Intersection Boost

Chạy hàng ngày lúc 17h30 TRƯỚC KHI thị trường đóng (18h00):
    python src/scripts/h4_daily_inference.py

Output:
    - In ra màn hình danh sách số trade + vốn
    - Gửi Telegram chi tiết
    - Ghi log vào .abi_cache/tmp/h4_live_log.jsonl
"""
import sys
import os
import json
import datetime
import numpy as np
import pandas as pd

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.append(ROOT_DIR)

import xgboost as xgb
from src.scripts.h3_daily_inference import load_model, predict, COST_PER_HD_M2, PAYOUT_PER_HD_M2, PAYOUT_RATIO_T2

LOG_FILE = os.path.join(ROOT_DIR, ".abi_cache", "tmp", "h4_live_log.jsonl")

GENE_H4 = {
    "match_2_base_hd": 5,
    "match_2_sniper_cb1_cb2_hd": 10,
    "match_2_sniper_cb2_t2m2_hd": 15,
    "match_2_sniper_t3_cb2_hd_normal": 10,
    "match_2_sniper_t3_cb2_hd_highconf": 20,
    
    "top_2_base_units_top1_normal": 15,
    "top_2_base_units_top1_highconf": 30,
    "top_2_base_units_others": 10,
    "top_2_super_sniper_extra_units": 40,
    "top_2_sniper_t3_cb2_extra_units": 20,
    "top_2_sniper_cb1_cb2_extra_units": 10,
    
    "confidence_gate_threshold": 0.55
}


def build_h4_signal(infer_date: str = None):
    """
    Sinh tín hiệu trade H4 Swarm Consensus cho ngày infer_date.
    """
    if infer_date is None:
        infer_date = datetime.date.today().strftime('%Y-%m-%d')

    print(f"\n{'='*65}")
    print(f"🏛️ H4 SWARM CONSENSUS HYBRID — SIGNAL BUILDER")
    print(f"📅 Ngày trade: {infer_date}")
    print(f"{'='*65}\n")

    from src.strategy.feature_engineer import FeatureEngineer
    fe = FeatureEngineer()
    df_full = fe.build_dataset(region_code="MB", use_cache=True)
    df_today = df_full[df_full['date'] == infer_date].copy()

    if df_today.empty:
        print(f"ℹ️ Ngày {infer_date} chưa có trong cache lịch sử. Chuyển sang trích xuất Live Inference Features...")
        from src.pipeline.feature_building import build_inference_features
        df_infer, infer_date_res, day_data_X, day_data_numbers, _, _ = build_inference_features(infer_date)
        if df_infer is None or day_data_X is None or len(day_data_numbers) == 0:
            print(f"⚠️ Không thể trích xuất features cho ngày {infer_date}.")
            return None
        df_today = pd.DataFrame({'number': day_data_numbers, 'date': infer_date_res})
        X = day_data_X
        infer_date = infer_date_res
    else:
        META_COLS = ['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2',
                     'number', 'is_winner', 'is_inference', 'number_3d', 'center',
                     'last2', 'is_top3', 'match3_hits']
        X = df_today.drop(columns=[c for c in META_COLS if c in df_today.columns], errors='ignore')

    # Load 5 models
    print("🔄 Đang nạp 5 Champion Models...")
    b_t3, e_t3     = load_model("MB_m1_top3_win_0_3cd1899")
    b_cb2, e_cb2   = load_model("MB_m2_combo2_win_16845073_422bdf29")
    b_cb1, e_cb1   = load_model("MB_m1_combo2_win_14637_38601d8b")
    b_t2m1, e_t2m1 = load_model("MB_m1_top2_win_-1775_ef0297d")
    b_t2m2, e_t2m2 = load_model("MB_m2_top2_win_-528")
    print("✅ Đã nạp xong 5 Champions.\n")

    df_today['p_t3']   = predict(b_t3, e_t3, X)
    df_today['p_cb2']  = predict(b_cb2, e_cb2, X)
    df_today['p_cb1']  = predict(b_cb1, e_cb1, X)
    df_today['p_t2m1'] = predict(b_t2m1, e_t2m1, X)
    df_today['p_t2m2'] = predict(b_t2m2, e_t2m2, X)

    # Top-1 T3
    top1_t3_row = df_today.sort_values('p_t3', ascending=False).iloc[0]
    t1_num = int(top1_t3_row['number'])
    t1_prob = float(top1_t3_row['p_t3'])
    is_high_conf = (t1_prob >= GENE_H4['confidence_gate_threshold'])

    # Dàn P95 của M2_CB2
    p95_thr = float(np.percentile(df_today['p_cb2'], 95.0))
    p95_nums = set(df_today[df_today['p_cb2'] >= p95_thr]['number'].astype(int))

    # Top-K các mô hình
    top3_cb2 = set(df_today.sort_values('p_cb2', ascending=False).head(3)['number'].astype(int))
    top5_cb2 = set(df_today.sort_values('p_cb2', ascending=False).head(5)['number'].astype(int))

    top3_cb1 = set(df_today.sort_values('p_cb1', ascending=False).head(3)['number'].astype(int))
    top3_t2m2 = set(df_today.sort_values('p_t2m2', ascending=False).head(3)['number'].astype(int))

    top3_t3 = list(df_today.sort_values('p_t3', ascending=False).head(3)['number'].astype(int))
    top5_t3 = set(df_today.sort_values('p_t3', ascending=False).head(5)['number'].astype(int))

    top7_t3 = set(df_today.sort_values('p_t3', ascending=False).head(7)['number'].astype(int))
    top7_t2m1 = set(df_today.sort_values('p_t2m1', ascending=False).head(7)['number'].astype(int))
    top5_t2m2 = set(df_today.sort_values('p_t2m2', ascending=False).head(5)['number'].astype(int))
    super_sniper_t2 = top7_t3 & top7_t2m1 & top5_t2m2

    # Các điểm giao thoa
    cross_cb1_cb2 = top3_cb1 & top3_cb2
    cross_cb2_t2m2 = top3_cb2 & top3_t2m2
    cross_t3_cb2 = top5_t3 & top5_cb2

    # =========================================================
    # LỆNH MATCH 2
    # =========================================================
    match2_orders = {n: GENE_H4['match_2_base_hd'] for n in p95_nums}
    for n in cross_cb1_cb2:
        match2_orders[n] = match2_orders.get(n, 0) + GENE_H4['match_2_sniper_cb1_cb2_hd']
    for n in cross_cb2_t2m2:
        match2_orders[n] = match2_orders.get(n, 0) + GENE_H4['match_2_sniper_cb2_t2m2_hd']
    for n in cross_t3_cb2:
        extra = GENE_H4['match_2_sniper_t3_cb2_hd_highconf'] if (n == t1_num and is_high_conf) else GENE_H4['match_2_sniper_t3_cb2_hd_normal']
        match2_orders[n] = match2_orders.get(n, 0) + extra

    # =========================================================
    # LỆNH TOP 2
    # =========================================================
    top2_orders = {}
    for i, n in enumerate(top3_t3):
        units = GENE_H4['top_2_base_units_top1_highconf'] if (i == 0 and is_high_conf) else (GENE_H4['top_2_base_units_top1_normal'] if i == 0 else GENE_H4['top_2_base_units_others'])
        top2_orders[n] = top2_orders.get(n, 0) + units
    for n in super_sniper_t2:
        top2_orders[n] = top2_orders.get(n, 0) + GENE_H4['top_2_super_sniper_extra_units']
    for n in cross_t3_cb2:
        top2_orders[n] = top2_orders.get(n, 0) + GENE_H4['top_2_sniper_t3_cb2_extra_units']
    for n in cross_cb1_cb2:
        top2_orders[n] = top2_orders.get(n, 0) + GENE_H4['top_2_sniper_cb1_cb2_extra_units']

    total_cost_m2 = sum(hd * COST_PER_HD_M2 for hd in match2_orders.values())
    total_cost_t2 = sum(u * 1000 for u in top2_orders.values())
    total_cost = total_cost_m2 + total_cost_t2

    print("📈 LỆNH MATCH 2 (COMBO 27 GIẢI):")
    for n in sorted(match2_orders.keys()):
        hd = match2_orders[n]
        cost = hd * COST_PER_HD_M2
        tags = []
        if n in cross_cb2_t2m2: tags.append("👑 VUA ALPHA (37.8%)")
        if n in cross_cb1_cb2: tags.append("🎯 COMBO SYNERGY")
        if n in cross_t3_cb2: tags.append("⚡ H3 SNIPER")
        tag_str = f" [{' + '.join(tags)}]" if tags else "  nền"
        print(f"   Số {n:02d}: {hd:>2d} HĐ = {cost:>8,d} ₫  {tag_str}")
    print(f"   💰 Tổng Combo: {total_cost_m2:,} ₫\n")

    print("💎 LỆNH TOP 2 (GIẢI ĐẶC BIỆT):")
    for n in sorted(top2_orders.keys()):
        units = top2_orders[n]
        cost = units * 1000
        tags = []
        if n == t1_num: tags.append(f"Top 1 (P={t1_prob:.3f})")
        if n in super_sniper_t2: tags.append("🟡 Super Sniper")
        if n in cross_t3_cb2: tags.append("💎 T3∩CB2 (+20k)")
        if n in cross_cb1_cb2: tags.append("🎯 CB1∩CB2 (+10k)")
        tag_str = f" [{' + '.join(tags)}]" if tags else ""
        print(f"   Số {n:02d}: {units:>2d}k = {cost:>7,d} ₫  {tag_str}")
    print(f"   💰 Tổng Top: {total_cost_t2:,} ₫\n")

    print(f"{'='*65}")
    print(f"💰 TỔNG CHI PHÍ H4 NGÀY {infer_date}: {total_cost:,} ₫")
    print(f"{'='*65}")

    result = {
        "date": infer_date,
        "strategy": "H4_SwarmConsensus_v1",
        "top1_num": t1_num,
        "top1_prob": round(t1_prob, 4),
        "is_high_conf": is_high_conf,
        "match2_orders": {str(k): v for k, v in match2_orders.items()},
        "top2_orders": {str(k): v for k, v in top2_orders.items()},
        "cross_cb2_t2m2": list(cross_cb2_t2m2),
        "cross_cb1_cb2": list(cross_cb1_cb2),
        "cross_t3_cb2": list(cross_t3_cb2),
        "total_cost_match2": total_cost_m2,
        "total_cost_top2": total_cost_t2,
        "total_cost": total_cost
    }

    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(result, ensure_ascii=False) + '\n')
    print(f"\n✅ Đã ghi log H4 vào: {LOG_FILE}")
    return result

if __name__ == '__main__':
    build_h4_signal()
