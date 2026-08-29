"""
H3 Adaptive Confidence — Daily Inference & Telegram Signal Generator
Champion ID: H3_AdaptiveConf_v1
Strategy: Combo match_2 (Combo 27 giải) + top_2 (Giải Đặc Biệt)
Cơ chế: Tiered Sniper + Confidence Adaptive Sizing

Chạy hàng ngày lúc 17h30 TRƯỚC KHI thị trường đóng (18h00):
    python src/scripts/h3_daily_inference.py

Output:
    - In ra màn hình danh sách số trade + vốn
    - Gửi Telegram chi tiết
    - Ghi log vào .abi_cache/tmp/h3_live_log.jsonl
"""
import sys
import os
import json
import datetime
import numpy as np

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.append(ROOT_DIR)

import xgboost as xgb
import pandas as pd

CHAMPION_DIR = os.path.join(ROOT_DIR, "models_champion")
LOG_FILE = os.path.join(ROOT_DIR, ".abi_cache", "tmp", "h3_live_log.jsonl")

COST_PER_HD_M2 = 23000
PAYOUT_PER_HD_M2 = 80000
PAYOUT_RATIO_T2 = 70

GENE = {
    "match_2_base_hd": 5,
    "match_2_p95_top_k": 5,
    "match_2_sniper_t3_top_k": 5,
    "match_2_sniper_cb2_top_k": 5,
    "match_2_sniper_hd_normal": 15,
    "match_2_sniper_hd_top1_highconf": 25,
    "top_2_base_units_top1_normal": 15,
    "top_2_base_units_top1_highconf": 30,
    "top_2_base_units_others": 10,
    "top_2_super_sniper_t1_k": 7,
    "top_2_super_sniper_t2_k": 7,
    "top_2_super_sniper_t3_k": 5,
    "top_2_super_sniper_extra_units": 40,
    "confidence_gate_threshold": 0.55
}


def load_model(name: str):
    """Load XGBoost booster từ models_champion/."""
    import json as _json
    booster = xgb.Booster()
    booster.load_model(os.path.join(CHAMPION_DIR, f"{name}.json"))

    # Load encode maps nếu có
    map_path = os.path.join(CHAMPION_DIR, f"{name}_encode_maps.json")
    encode_maps = {}
    if os.path.exists(map_path):
        with open(map_path, 'r', encoding='utf-8') as f:
            encode_maps = _json.load(f)
    return booster, encode_maps


def predict(booster, encode_maps, X_base: pd.DataFrame) -> np.ndarray:
    """Chạy inference, xử lý encode maps và dtype."""
    X = X_base.copy()
    if encode_maps:
        for col, mapping in encode_maps.items():
            if col in X.columns:
                X[col] = X[col].astype(str).map(mapping).fillna(-1).astype(int)
    for col in X.select_dtypes(include=['object', 'category']).columns:
        val_map = {v: i for i, v in enumerate(sorted(X[col].astype(str).unique()))}
        X[col] = X[col].astype(str).map(val_map).fillna(-1)
    X = X.astype(float)
    for col in booster.feature_names:
        if col not in X.columns:
            X[col] = 0.0
    return booster.predict(xgb.DMatrix(X[booster.feature_names]))


def build_h3_signal(infer_date: str = None):
    """
    Sinh tín hiệu trade H3 cho ngày infer_date (mặc định = ngày hôm nay).
    Returns dict với danh sách lệnh cụ thể.
    """
    if infer_date is None:
        infer_date = datetime.date.today().strftime('%Y-%m-%d')

    print(f"\n{'='*60}")
    print(f"🏛️ H3 ADAPTIVE CONFIDENCE — SIGNAL BUILDER")
    print(f"📅 Ngày trade: {infer_date}")
    print(f"{'='*60}\n")

    # Load toàn bộ feature matrix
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

    # Load 4 models
    print("🔄 Đang nạp 4 Champion Models...")
    b_t3, e_t3 = load_model("MB_m1_top3_win_0_3cd1899")
    b_cb2, e_cb2 = load_model("MB_m2_combo2_win_16845073_422bdf29")
    b_t2m1, e_t2m1 = load_model("MB_m1_top2_win_-1775_ef0297d")
    b_t2m2, e_t2m2 = load_model("MB_m2_top2_win_-528")
    print("✅ Đã nạp xong 4 Champions.\n")

    df_today['pred_t3']  = predict(b_t3, e_t3, X)
    df_today['pred_cb2'] = predict(b_cb2, e_cb2, X)
    df_today['pred_t2m1'] = predict(b_t2m1, e_t2m1, X)
    df_today['pred_t2m2'] = predict(b_t2m2, e_t2m2, X)

    # — Top-1 của M1_T3 —
    top1_row = df_today.sort_values('pred_t3', ascending=False).iloc[0]
    t1_num = int(top1_row['number'])
    t1_prob = float(top1_row['pred_t3'])
    is_high_conf = (t1_prob >= GENE['confidence_gate_threshold'])

    # — Dàn P95 của M2_CB2 —
    p95_thr = float(np.percentile(df_today['pred_cb2'], 95.0))
    p95_nums = set(df_today[df_today['pred_cb2'] >= p95_thr]['number'].astype(int))

    # — Top-5 giao thoa T3 ∩ CB2 —
    top5_t3 = set(df_today.sort_values('pred_t3', ascending=False).head(5)['number'].astype(int))
    top5_cb2 = set(df_today.sort_values('pred_cb2', ascending=False).head(5)['number'].astype(int))
    sniper_m2_set = p95_nums & (top5_t3 & top5_cb2)

    # — Top-7 giao thoa 3 models cho Super Sniper Top —
    top7_t3 = set(df_today.sort_values('pred_t3', ascending=False).head(GENE['top_2_super_sniper_t1_k'])['number'].astype(int))
    top7_t2m1 = set(df_today.sort_values('pred_t2m1', ascending=False).head(GENE['top_2_super_sniper_t2_k'])['number'].astype(int))
    top5_t2m2 = set(df_today.sort_values('pred_t2m2', ascending=False).head(GENE['top_2_super_sniper_t3_k'])['number'].astype(int))
    super_sniper_t2 = top7_t3 & top7_t2m1 & top5_t2m2

    # Top-3 của M1_T3 cho Top nền
    top3_t3 = list(df_today.sort_values('pred_t3', ascending=False).head(3)['number'].astype(int))

    # =========================================================
    # XÂY DỰNG CÁC LỆNH match_2 (Combo)
    # =========================================================
    match2_orders = {}
    for n in p95_nums:
        match2_orders[n] = match2_orders.get(n, 0) + GENE['match_2_base_hd']

    for n in sniper_m2_set:
        extra = (GENE['match_2_sniper_hd_top1_highconf'] if (n == t1_num and is_high_conf)
                 else GENE['match_2_sniper_hd_normal'])
        match2_orders[n] = match2_orders.get(n, 0) + extra

    # =========================================================
    # XÂY DỰNG CÁC LỆNH top_2 (Top)
    # =========================================================
    top2_orders = {}
    for i, n in enumerate(top3_t3):
        if i == 0:
            units = GENE['top_2_base_units_top1_highconf'] if is_high_conf else GENE['top_2_base_units_top1_normal']
        else:
            units = GENE['top_2_base_units_others']
        top2_orders[n] = top2_orders.get(n, 0) + units

    for n in super_sniper_t2:
        top2_orders[n] = top2_orders.get(n, 0) + GENE['top_2_super_sniper_extra_units']

    # =========================================================
    # TỔNG HỢP CHI PHÍ
    # =========================================================
    total_cost_m2 = sum(hd * COST_PER_HD_M2 for hd in match2_orders.values())
    total_cost_t2 = sum(u * 1000 for u in top2_orders.values())
    total_cost = total_cost_m2 + total_cost_t2

    # =========================================================
    # IN KẾT QUẢ CHI TIẾT
    # =========================================================
    print("📈 LỆNH MATCH 2 (Combo 27 GIẢI):")
    for n in sorted(match2_orders.keys()):
        hd = match2_orders[n]
        cost = hd * COST_PER_HD_M2
        note = "🎯 SNIPER" if n in sniper_m2_set else "  nền"
        conf_tag = " [HIGH-CONF ⚡]" if (n in sniper_m2_set and n == t1_num and is_high_conf) else ""
        print(f"   Số {n:02d}: {hd} HĐ = {cost:,} ₫  {note}{conf_tag}")
    print(f"   💰 Tổng Combo: {total_cost_m2:,} ₫\n")

    print("💎 LỆNH TOP 2 (GIẢI ĐẶC BIỆT):")
    for i, n in enumerate(top3_t3):
        units = top2_orders.get(n, 0)
        cost = units * 1000
        extra_note = " 🟡 Super Sniper" if n in super_sniper_t2 else ""
        conf_label = f"(P={t1_prob:.3f} {'⚡' if is_high_conf else ''})" if i == 0 else ""
        print(f"   Số {n:02d}: {units}k = {cost:,} ₫  {conf_label}{extra_note}")
    for n in super_sniper_t2:
        if n not in top3_t3:
            units = top2_orders.get(n, 0)
            cost = units * 1000
            print(f"   Số {n:02d}: {units}k = {cost:,} ₫  🟡 Super Sniper only")
    print(f"   💰 Tổng Top: {total_cost_t2:,} ₫\n")

    print(f"{'='*60}")
    print(f"💰 TỔNG CHI PHÍ NGÀY {infer_date}: {total_cost:,} ₫")
    print(f"{'='*60}")
    print(f"🤖 Confidence Top-1 M1_T3: {t1_prob:.4f} ({'HIGH ⚡' if is_high_conf else 'NORMAL'})")
    print(f"🎯 Sniper Combo kích hoạt: {'CÓ (' + str(len(sniper_m2_set)) + ' số)' if sniper_m2_set else 'KHÔNG'}")
    print(f"🎯 Super Sniper Top kích hoạt: {'CÓ (' + str(len(super_sniper_t2)) + ' số)' if super_sniper_t2 else 'KHÔNG'}")

    result = {
        "date": infer_date,
        "top1_num": t1_num,
        "top1_prob": round(t1_prob, 4),
        "is_high_conf": is_high_conf,
        "match2_orders": {str(k): v for k, v in match2_orders.items()},
        "top2_orders": {str(k): v for k, v in top2_orders.items()},
        "sniper_m2_activated": list(sniper_m2_set),
        "super_sniper_t2_activated": list(super_sniper_t2),
        "total_cost_match2": total_cost_m2,
        "total_cost_top2": total_cost_t2,
        "total_cost": total_cost,
        "p95_nums": sorted(list(p95_nums))
    }

    # Ghi log
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(result, ensure_ascii=False) + '\n')
    print(f"\n✅ Đã ghi log vào: {LOG_FILE}")

    return result


def send_h3_telegram(result: dict):
    """Gửi Telegram thông báo chi tiết lệnh trade H3."""
    if result is None:
        return

    date = result['date']
    t1 = result['top1_num']
    prob = result['top1_prob']
    is_hc = result['is_high_conf']
    m2 = result['match2_orders']
    t2 = result['top2_orders']
    sniper = result['sniper_m2_activated']
    super_s = result['super_sniper_t2_activated']
    cost_m2 = result['total_cost_match2']
    cost_t2 = result['total_cost_top2']
    total = result['total_cost']

    m2_lines = []
    for n_str in sorted(m2.keys(), key=lambda x: int(x)):
        n = int(n_str)
        hd = m2[n_str]
        tag = " 🎯 SNIPER" if n in sniper else ""
        hc_tag = " ⚡" if (n in sniper and n == t1 and is_hc) else ""
        m2_lines.append(f"  {n:02d}: {hd}HĐ ({hd * 23000:,}₫){tag}{hc_tag}")

    t2_lines = []
    for n_str in sorted(t2.keys(), key=lambda x: int(x)):
        n = int(n_str)
        u = t2[n_str]
        ss_tag = " 🟡 Super Sniper" if n in super_s else ""
        t2_lines.append(f"  {n:02d}: {u}k ({u * 1000:,}₫){ss_tag}")

    conf_text = f"{'⚡ HIGH-CONF (P≥0.55)' if is_hc else 'NORMAL (P<0.55)'}"

    msg = f"""🏛️ H3 ADAPTIVE CONFIDENCE — LỆNH TRADE
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: {date}
🤖 Top-1 M1_T3: Số {t1:02d} | P={prob:.4f} | {conf_text}
🎯 Sniper Combo: {len(sniper)} số kích hoạt
🟡 Super Sniper Top: {len(super_s)} số kích hoạt

📈 MATCH 2 (Combo 27 GIẢI) — {cost_m2:,}₫:
{chr(10).join(m2_lines)}

💎 TOP 2 (GIẢI ĐẶC BIỆT) — {cost_t2:,}₫:
{chr(10).join(t2_lines)}

━━━━━━━━━━━━━━━━━━━━━━━━
💰 TỔNG CHI PHÍ HÔM NAY: {total:,}₫
━━━━━━━━━━━━━━━━━━━━━━━━
📊 OOS Backtest (735 ngày): +128.44M ₫ | Sharpe 3.37 | ROI +2,019%"""

    print(f"\n[TELEGRAM MESSAGE PREVIEW]:\n{msg}\n")

    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        ok = send_telegram_alert(msg)
        if ok:
            print("✅ Đã gửi Telegram thành công!")
        else:
            print("⚠️ Gửi Telegram thất bại — kiểm tra BOT_TOKEN và CHAT_ID.")
    except Exception as e:
        print(f"⚠️ Lỗi gửi Telegram: {e}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="H3 Adaptive Confidence — Daily Signal Generator")
    parser.add_argument("--date", type=str, default=None, help="Ngày trade (YYYY-MM-DD). Mặc định: hôm nay.")
    parser.add_argument("--no-tele", action="store_true", help="Bỏ qua gửi Telegram.")
    args = parser.parse_args()

    result = build_h3_signal(infer_date=args.date)
    if result and not args.no_tele:
        send_h3_telegram(result)
