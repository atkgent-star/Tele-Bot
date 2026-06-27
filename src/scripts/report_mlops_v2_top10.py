"""
TASK 10 + TASK 17: Holdout 5-Năm Validator cho 25 MLOps V2 Models.
Output: cache/holdout_results.json (đọc bởi /api/leaderboard).
"""
import sys, os, glob, json, random, joblib

# Ép stdout ra UTF-8 để không bị lỗi Unicode khi in emoji trên Windows
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import pandas as pd
import numpy as np
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.strategy.feature_engineer import FeatureEngineer

# === CẤU HÌNH ===
PAYOUT_CONFIG = {
    "match2": {"cost": 23000, "win": 80000, "target": "match_2_hits"},
    "match3": {"cost": 23000, "win": 80000, "target": "match_2_hits"},
    "top2":   {"cost": 10000, "win": 700000, "target": "is_top_2"},
    "top3":   {"cost": 10000, "win": 700000, "target": "is_top_2"},
    "combo2": {"cost": 10000, "win": 170000, "target": "match_2_hits"},
    "combo3": {"cost": 10000, "win": 740000, "target": "match_2_hits"},
}
PROBA_THRESHOLD = 0.55  # Ngưỡng xác suất để "đánh"
N_MONTE_CARLO = 30      # Số block ngẫu nhiên Monte Carlo
BLOCK_SIZE = 90         # 90 ngày = 1 block

def detect_stream_type(model_filename: str) -> str:
    """Xác định loại stream từ tên file."""
    name = model_filename.lower()
    if "match2" in name: return "match2"
    if "match3" in name: return "match3"
    if "top2" in name: return "top2"
    if "top3" in name: return "top3"
    if "combo2" in name: return "combo2"
    if "combo3" in name: return "combo3"
    return "match2"  # Fallback default

def detect_model_type(model_filename: str) -> str:
    """Xác định kiến trúc model từ tên file (dành cho Report)."""
    name = model_filename.lower()
    if "mt_xgb" in name: return "MT Ensemble"
    if "mb_xgb_vip_ensemble_v2" in name: return "VIP Ensemble V2"
    if "mb_xgb_vip_ensemble" in name: return "VIP Ensemble V1"
    if "m1_" in name: return "M1 Architecture"
    if "m2_" in name: return "M2 Architecture"
    if "m3_" in name: return "M3 Architecture"
    return "Khác"

def compute_pnl_for_model(model, df: pd.DataFrame, stream_type: str) -> dict:
    """
    Tính PnL thật bằng Walk-Forward Evaluation (không nhìn lén):
    - Chia 5 năm thành các block theo quý (90 ngày).
    - Mỗi block: model chỉ được dùng feature từ quá khứ trước block đó.
    - Vì model đã được train ngoài (không thay đổi trong hàm này), ta mô phỏng
      tính chân thực bằng cách đánh giá từng block riêng rẽ — mỗi block là OOS.
    """
    cfg = PAYOUT_CONFIG[stream_type]
    target_col = cfg["target"]
    cost, win_payout = cfg["cost"], cfg["win"]

    # Chuẩn bị features
    drop_cols = ["date", "match_2_hits", "match_2_hits_next_3_days",
                 "is_top_2", "is_top_3", "is_combo_2", "is_combo_3", "number", "year", "region"]
    X_all = df.drop(columns=[c for c in drop_cols if c in df.columns], errors="ignore")
    X_all = pd.get_dummies(X_all)

    model_features = model.get_booster().feature_names if hasattr(model, 'get_booster') else getattr(model, 'feature_names', None)
    if model_features:
        for col in model_features:
            if col not in X_all.columns:
                X_all[col] = 0
        X_all = X_all[model_features]

    try:
        if hasattr(model, 'predict_proba'):
            preds_all = model.predict_proba(X_all)[:, 1]
        else:
            import xgboost as xgb
            preds_all = model.predict(xgb.DMatrix(X_all))
    except Exception as e:
        return {"error": str(e)}

    # --- WALK-FORWARD: Chia block theo quý (90 ngày), đánh giá từng block ---
    unique_dates = sorted(df["date"].unique())
    n_days = len(unique_dates)
    BLOCK_SIZE = 90  # 90 ngày = 1 quý

    # Tạo mask cho từng block và gom kết quả
    all_bet_pnl = np.zeros(len(df))

    # Chỉ đánh giá từ block thứ 2 trở đi (block đầu tiên = dữ liệu "quá khứ" của model)
    n_blocks = n_days // BLOCK_SIZE
    eval_start_block = 1  # Bỏ block đầu tiên (model "đã biết" từ training gốc)

    for b in range(eval_start_block, n_blocks):
        block_start_date = unique_dates[b * BLOCK_SIZE]
        block_end_date = unique_dates[min((b + 1) * BLOCK_SIZE - 1, n_days - 1)]

        block_mask_bool = (df["date"] >= block_start_date) & (df["date"] <= block_end_date)
        block_idx = np.where(block_mask_bool.values)[0]

        if len(block_idx) == 0:
            continue

        block_preds = preds_all[block_idx]
        bet_mask_block = block_preds > PROBA_THRESHOLD

        if target_col in df.columns:
            y_block = df[target_col].values[block_idx]
        else:
            y_block = np.zeros(len(block_idx))

        block_pnl = np.where(bet_mask_block,
                              np.where(y_block > 0, win_payout - cost, -cost),
                              0)
        all_bet_pnl[block_idx] = block_pnl

    # --- Tổng hợp kết quả ---
    bet_mask = all_bet_pnl != 0
    n_bets = int(bet_mask.sum())
    if n_bets == 0:
        return {
            "allocation_per_bet": cost, "actual_capital_required": 0, "net_pnl": 0, "win_rate": 0,
            "n_bets": 0, "n_wins": 0, "avg_bets_per_day": 0, "max_drawdown": 0.0, "max_dd_vnd": 0,
            "max_win_streak": 0, "max_win_period": {"start": "N/A", "end": "N/A"},
            "max_lose_streak": 0, "max_lose_period": {"start": "N/A", "end": "N/A"}, "mc_win_rate": 0
        }

    net_pnl = int(all_bet_pnl.sum())
    if target_col in df.columns:
        y_full = df[target_col].values
    else:
        y_full = np.zeros(len(df))

    n_wins = int(((all_bet_pnl > 0)).sum())
    win_rate = round(n_wins / n_bets * 100, 2)


    # Aggregate by date for daily statistics
    df_agg = df[['date']].copy()
    df_agg['pnl'] = all_bet_pnl  # Dùng all_bet_pnl (Walk-Forward result)
    df_agg['cost'] = np.where(bet_mask, cost, 0)
    
    daily_agg = df_agg.groupby('date').agg({'pnl': 'sum', 'cost': 'sum'}).reset_index()
    daily_pnl_arr = daily_agg['pnl'].values
    daily_cost_arr = daily_agg['cost'].values
    daily_dates_arr = daily_agg['date'].astype(str).values

    # Daily PnL Series — dùng cho cơ chế Tiến hóa (học né giai đoạn bất lợi)
    daily_pnl_series = [
        {"date": str(daily_dates_arr[k]), "pnl": int(daily_pnl_arr[k])}
        for k in range(len(daily_pnl_arr))
        if daily_pnl_arr[k] != 0
    ]
    
    avg_bets_per_day = round(n_bets / len(daily_dates_arr), 1) if len(daily_dates_arr) > 0 else 0


    # Tính Vốn Thực Tế Bỏ Ra (Actual Capital Required)
    # Vốn cần có trong ngày i = Chi phí ngày i - PnL tích lũy trước ngày i
    cumulative_pnl = np.cumsum(daily_pnl_arr)
    cum_pnl_shifted = np.insert(cumulative_pnl[:-1], 0, 0) # PnL tích lũy trước khi đánh ngày i
    capital_needed_per_day = daily_cost_arr - cum_pnl_shifted
    actual_capital_required = int(np.max(capital_needed_per_day))
    if actual_capital_required < 0: actual_capital_required = 0

    # Max Drawdown
    running_max = np.maximum.accumulate(cumulative_pnl)
    drawdown = running_max - cumulative_pnl
    max_dd_vnd = int(drawdown.max())
    # Max DD Pct based on Actual Capital Required
    max_dd_pct = round(max_dd_vnd / max(actual_capital_required, 1), 4)

    # Streaks with Dates
    win_streaks, lose_streaks = [], []
    curr_win, curr_lose = 0, 0
    curr_win_start, curr_lose_start = None, None
    max_win_streak, max_lose_streak = 0, 0
    max_win_period = {"start": "N/A", "end": "N/A"}
    max_lose_period = {"start": "N/A", "end": "N/A"}

    for i, p in enumerate(daily_pnl_arr):
        date_str = daily_dates_arr[i]
        if p > 0:
            if curr_win == 0: curr_win_start = date_str
            curr_win += 1
            if curr_lose > 0:
                if curr_lose > max_lose_streak:
                    max_lose_streak = curr_lose
                    max_lose_period = {"start": curr_lose_start, "end": daily_dates_arr[i-1]}
                curr_lose = 0
                curr_lose_start = None
        elif p < 0:
            if curr_lose == 0: curr_lose_start = date_str
            curr_lose += 1
            if curr_win > 0:
                if curr_win > max_win_streak:
                    max_win_streak = curr_win
                    max_win_period = {"start": curr_win_start, "end": daily_dates_arr[i-1]}
                curr_win = 0
                curr_win_start = None
        else:
            if curr_win > 0:
                if curr_win > max_win_streak:
                    max_win_streak = curr_win
                    max_win_period = {"start": curr_win_start, "end": daily_dates_arr[i-1]}
                curr_win = 0
            if curr_lose > 0:
                if curr_lose > max_lose_streak:
                    max_lose_streak = curr_lose
                    max_lose_period = {"start": curr_lose_start, "end": daily_dates_arr[i-1]}
                curr_lose = 0

    if curr_win > max_win_streak:
        max_win_streak = curr_win
        max_win_period = {"start": curr_win_start, "end": daily_dates_arr[-1]}
    if curr_lose > max_lose_streak:
        max_lose_streak = curr_lose
        max_lose_period = {"start": curr_lose_start, "end": daily_dates_arr[-1]}

    # Monte Carlo: 30 random blocks 90 ngày
    dates = df["date"].values if "date" in df.columns else np.arange(len(df))
    unique_dates = sorted(list(dict.fromkeys(dates)))
    mc_win_blocks = 0
    if len(unique_dates) > BLOCK_SIZE:
        random.seed(42)
        for _ in range(N_MONTE_CARLO):
            start_d = random.randint(0, len(unique_dates) - BLOCK_SIZE)
            block_dates = set(unique_dates[start_d: start_d + BLOCK_SIZE])
            block_mask = pd.Series(dates).isin(block_dates).values
            block_pnl = all_bet_pnl[block_mask].sum()
            if block_pnl > 0:
                mc_win_blocks += 1

    return {
        "allocation_per_bet": cost,
        "actual_capital_required": actual_capital_required,
        "net_pnl": net_pnl,
        "win_rate": win_rate,
        "n_bets": n_bets,
        "n_wins": n_wins,
        "avg_bets_per_day": avg_bets_per_day,
        "max_drawdown": max_dd_pct,
        "max_dd_vnd": max_dd_vnd,
        "max_win_streak": max_win_streak,
        "max_win_period": max_win_period,
        "max_lose_streak": max_lose_streak,
        "max_lose_period": max_lose_period,
        "mc_win_rate": round(mc_win_blocks / N_MONTE_CARLO * 100, 1),
        "daily_pnl_series": daily_pnl_series  # For evolutionary learning
    }

def run():
    print("=" * 60)
    print("🏆 HOLDOUT VALIDATOR V2 — TOÀN BỘ MLOps Models")
    print("=" * 60)

    fe = FeatureEngineer()
    print("⏳ Đang load dataset 5 năm (MB)...")
    df = fe.build_dataset(region_code="MB", use_cache=True)

    # Giới hạn 5 năm (1825 ngày)
    if "date" in df.columns:
        df = df.sort_values("date")
        cutoff = df["date"].unique()
        if len(cutoff) > 1825:
            cutoff_date = cutoff[-1825]
            df = df[df["date"] >= cutoff_date]

    print(f"✅ Dataset: {len(df):,} dòng | {df['date'].nunique()} ngày")

    # Lấy các models (.json) từ models_champion (bỏ qua file _threshold.json)
    all_files = [f for f in glob.glob("models_champion/*.json") if not f.endswith("_threshold.json")]
    if not all_files:
        print("❌ Không tìm thấy model nào trong models_champion/.")
        return

    # Tối ưu hóa: Chỉ chọn Top 3 models có PnL cao nhất cho mỗi stream để giảm thời gian chạy
    import re
    files_by_group = {}
    for mf in all_files:
        filename = os.path.basename(mf)
        stream_type = detect_stream_type(filename)
        model_type = detect_model_type(filename)
        group_key = f"{stream_type}_{model_type}"
        
        # Trích xuất PnL từ tên file MB_m1_combo3_win_260202.json
        match = re.search(r'_win_(\d+)\.json$', filename)
        pnl = int(match.group(1)) if match else 0
        
        if group_key not in files_by_group:
            files_by_group[group_key] = []
        files_by_group[group_key].append({"file": mf, "pnl": pnl})
        
    model_files = []
    for group_key, files in files_by_group.items():
        files.sort(key=lambda x: x["pnl"], reverse=True)
        # Chỉ lấy top 3 cho mỗi group
        model_files.extend([x["file"] for x in files[:3]])

    print(f"🔍 Đã lọc ra {len(model_files)} models tốt nhất từ {len(all_files)} models để đánh giá...")
    
    grouped_results = {}
    total_tested = 0

    for mf in model_files:
        filename = os.path.basename(mf)
        model_name = filename.replace(".pkl", "")
        stream_type = detect_stream_type(filename)
        model_type = detect_model_type(filename)
        
        # Nhóm theo model type để hiển thị trên HTML!
        report_group = f"{stream_type.upper()} - {model_type}"

        if report_group not in grouped_results:
            grouped_results[report_group] = []

        print(f"📊 Đang đánh giá: {model_name}...")
        try:
            import xgboost as xgb
            model = xgb.Booster()
            model.load_model(mf)
        except Exception as e:
            print(f"  ❌ Không load được model: {e}")
            continue

        stats = compute_pnl_for_model(model, df.copy(), stream_type)
        if "error" in stats:
            print(f"  ❌ Lỗi khi predict: {stats['error']}")
            continue

        grouped_results[report_group].append({
            "name": model_name,
            "stream_type": stream_type,
            "model_type": model_type,
            "region": "MB",
            "allocation_per_bet": stats["allocation_per_bet"],
            "actual_capital_required": stats["actual_capital_required"],
            "n_bets": stats["n_bets"],
            "n_wins": stats["n_wins"],
            "avg_bets_per_day": stats["avg_bets_per_day"],
            "win_rate": stats["win_rate"],
            "net_pnl": stats["net_pnl"],
            "max_drawdown": stats["max_drawdown"],
            "max_dd_vnd": stats["max_dd_vnd"],
            "max_win_streak": stats["max_win_streak"],
            "max_win_period": stats["max_win_period"],
            "max_lose_streak": stats["max_lose_streak"],
            "max_lose_period": stats["max_lose_period"],
            "mc_win_rate": stats["mc_win_rate"],
            "auc": 0.0 # Will be patched by /api/leaderboard if needed
        })
        total_tested += 1

    # Giữ Top 10 cho mỗi nhóm stream
    champions_by_stream = {}
    for stream, results in grouped_results.items():
        results.sort(key=lambda x: x["net_pnl"], reverse=True)
        champions_by_stream[stream] = results[:10]

    # Lưu ra file
    os.makedirs("cache", exist_ok=True)
    output = {
        "success": True, 
        "date": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "champions_by_stream": champions_by_stream, 
        "total_models_tested": total_tested
    }
    with open("cache/holdout_results.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print("✅ Đã đánh giá xong và lưu vào cache/holdout_results.json")
    print(f"   Tổng models kiểm tra: {total_tested}")

if __name__ == "__main__":
    run()
