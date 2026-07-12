"""
TASK 10 + TASK 17: Holdout 5-Năm Validator cho 25 MLOps V2 Models (Dumb Reporter).
Output: cache/holdout_results.json (đọc bởi /api/leaderboard).
"""
import sys, os, glob, json
import numpy as np
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

def read_oos_audit(champion_json_path: str) -> dict:
    """
    CHỈ ĐỌC _oos_audit.jsonl.
    TUYỆT ĐỐI KHÔNG gọi model.predict() hoặc load ML model vào RAM.
    """
    audit_path = champion_json_path.replace(".json", "_oos_audit.jsonl")

    if not os.path.exists(audit_path):
        return {
            "error": "Legacy champion — chưa có OOS audit. Retrain theo chuẩn WFO.",
            "wfo_certified": False,
            "net_pnl": 0,
        }

    header = None
    trades = []
    with open(audit_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return {"error": f"CORRUPT: Line {i+1} không parse được.", "wfo_certified": False}

            if record.get("_type") == "AUDIT_HEADER":
                header = record
            else:
                trades.append(record)

    # DL-2: Validate Integrity
    if header:
        n_expected  = header.get("n_rows_expected", 0)
        pnl_expected = header.get("total_pnl_expected", 0)
        n_actual    = len(trades)
        pnl_actual  = sum(t.get("pnl", 0) for t in trades)

        if n_actual != n_expected:
            return {
                "error": f"INTEGRITY FAIL: Expected {n_expected} rows, got {n_actual}. File may be truncated.",
                "wfo_certified": False,
            }
        if abs(pnl_actual - pnl_expected) > 1:   # tolerance 1 đơn vị
            return {
                "error": f"INTEGRITY FAIL: PnL mismatch {pnl_actual} ≠ {pnl_expected}.",
                "wfo_certified": False,
            }

    allocated = [t for t in trades if t.get("allocated")]
    wins      = [t for t in allocated if t.get("hit")]

    # Daily PnL series
    daily = {}
    for t in trades:
        d = t["date"]
        daily[d] = daily.get(d, 0) + t.get("pnl", 0)
    dates_sorted = sorted(daily)
    pnl_values   = [daily[d] for d in dates_sorted]

    # FIX BUG-7: Drawdown tính đúng với cum_with_zero
    cum = np.cumsum(pnl_values)
    cum_with_zero = np.concatenate([[0], cum])
    max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())

    # Sharpe (annualized, giả định 250 trading days/year)
    pnl_arr = np.array(pnl_values)
    sharpe  = (
        float(pnl_arr.mean() / pnl_arr.std() * np.sqrt(250))
        if len(pnl_arr) > 0 and pnl_arr.std() > 0 else 0.0
    )

    # Tính streaks và last win date
    current_win_streak = 0
    current_lose_streak = 0
    max_win_streak = 0
    max_lose_streak = 0
    temp_win = 0
    temp_lose = 0
    last_win_date = "N/A"
    
    for d in dates_sorted:
        pnl = daily[d]
        if pnl > 0:
            temp_win += 1
            if temp_lose > 0:
                max_lose_streak = max(max_lose_streak, temp_lose)
                temp_lose = 0
            last_win_date = d
        else:
            temp_lose += 1
            if temp_win > 0:
                max_win_streak = max(max_win_streak, temp_win)
                temp_win = 0
                
    max_win_streak = max(max_win_streak, temp_win)
    max_lose_streak = max(max_lose_streak, temp_lose)
    
    # Current streaks (đếm ngược từ cuối)
    for d in reversed(dates_sorted):
        if daily[d] > 0:
            if current_lose_streak > 0: break
            current_win_streak += 1
        else:
            if current_win_streak > 0: break
            current_lose_streak += 1

    # Tính toán 15 ngày Live Trade (Trade mù thực tế gần nhất)
    live_dates = dates_sorted[-15:] if len(dates_sorted) >= 15 else dates_sorted
    live_trades = [t for t in allocated if t["date"] in live_dates]
    live_wins = [t for t in live_trades if t.get("hit")]
    live_pnl = sum(t.get("pnl", 0) for t in live_trades)
    live_bets = len(live_trades)
    live_hits = len(live_wins)
    live_win_rate = round(live_hits / max(live_bets, 1) * 100, 2)
    
    live_trade_15d = {
        "pnl": live_pnl,
        "n_bets": live_bets,
        "n_wins": live_hits,
        "win_rate": live_win_rate,
        "date_range": f"{live_dates[0]} → {live_dates[-1]}" if live_dates else "N/A"
    }

    return {
        "net_pnl":            sum(t.get("pnl", 0) for t in trades),
        "n_bets":             len(allocated),
        "n_wins":             len(wins),
        "win_rate":           round(len(wins) / max(len(allocated), 1) * 100, 2),
        "max_drawdown_vnd":   max_dd,
        "max_drawdown":       max_dd, # Fallback compatibility
        "actual_capital_required": max_dd * 1000,
        "avg_bets_per_day":   round(len(allocated) / max(len(dates_sorted), 1), 2),
        "sharpe_ratio":       round(sharpe, 3),
        "n_folds":            len(set(t.get("fold_id", 0) for t in trades)),
        "date_range":         f"{dates_sorted[0]} → {dates_sorted[-1]}" if dates_sorted else "",
        "wfo_certified":      True,
        "daily_pnl_series":   [{"date": d, "pnl": daily[d]} for d in dates_sorted],
        "last_win_date":      last_win_date,
        "current_win_streak": current_win_streak,
        "current_lose_streak": current_lose_streak,
        "max_win_streak":     max_win_streak,
        "max_lose_streak":    max_lose_streak,
        "live_trade_15d":     live_trade_15d
    }

def detect_stream_type(model_filename: str) -> str:
    name = model_filename.lower()
    if "match2" in name: return "match2"
    if "match3" in name: return "match3"
    if "top2" in name: return "top2"
    if "top3" in name: return "top3"
    if "combo2" in name: return "combo2"
    if "combo3" in name: return "combo3"
    return "match2"

def detect_model_type(model_filename: str) -> str:
    name = model_filename.lower()
    if "mt_xgb" in name: return "MT Ensemble"
    if "mb_xgb_vip_ensemble_v2" in name: return "VIP Ensemble V2"
    if "mb_xgb_vip_ensemble" in name: return "VIP Ensemble V1"
    if "m1_" in name: return "M1 Architecture"
    if "m2_" in name: return "M2 Architecture"
    if "m3_" in name: return "M3 Architecture"
    return "Khác"

def build_leaderboard() -> list:
    """Scan toàn bộ models_champion/ và trả về leaderboard."""
    champions = []
    for path in glob.glob("models_champion/MB_*_win_*.json"):
        # Bỏ qua _threshold.json và _oos_audit.jsonl
        if "_threshold" in path or "_oos_audit" in path:
            continue
        stats = read_oos_audit(path)
        stats["champion_path"] = path
        stats["name"] = os.path.basename(path).replace(".json", "")
        stats["stream_type"] = detect_stream_type(stats["name"])
        stats["model_type"] = detect_model_type(stats["name"])
        # Phân tích region từ tên model (ví dụ MB_m1...)
        stats["region"] = stats["name"].split("_")[0] if "_" in stats["name"] else "MB"
        
        # Lấy threshold details (DL-7)
        threshold_path = path.replace(".json", "_threshold.json")
        xai_features = []
        if os.path.exists(threshold_path):
            try:
                with open(threshold_path, "r", encoding="utf-8") as f:
                    th_data = json.load(f)
                    stats["threshold_pct"] = th_data.get("threshold_pct")
                    # Lấy lineage
                    lineage = th_data.get("lineage", {})
                    stats["lineage"] = lineage
            except:
                pass
                
        # Extract Feature Importance (XAI) directly from XGBoost model
        try:
            import xgboost as xgb
            booster = xgb.Booster()
            booster.load_model(path)
            scores = booster.get_score(importance_type='gain')
            if scores:
                total_gain = sum(scores.values())
                # Normalize to percentages
                xai_features = [{"name": k, "weight": int(round((v/total_gain)*100, 0))} for k, v in scores.items()]
                xai_features.sort(key=lambda x: x["weight"], reverse=True)
                xai_features = xai_features[:5]
        except Exception as e:
            pass
        
        # PRUDEX computation compatibility
        try:
            from src.optimizer.model_leaderboard import AgentProfile
            agent = AgentProfile(
                model_id=stats["name"],
                region="MB",
                module=stats["model_type"],
                rank="Prospect",
                metrics={
                    "total_pnl_holdout": stats.get("net_pnl", 0),
                    "max_drawdown_pct": 0, # Cannot compute pct properly without capital required
                    "max_drawdown": stats.get("max_drawdown_vnd", 0),
                    "win_rate_pct": stats.get("win_rate", 0),
                    "diversity_score": 5.0
                }
            )
            agent.calculate_prudex()
            stats["prudex_score"] = round(agent.prudex_score, 2)
            stats["prudex_details"] = {
                "profitability": round(agent.profitability, 2),
                "risk_control": round(agent.risk_control, 2),
                "consistency": round(agent.consistency, 2),
                "recovery": round(agent.recovery, 2),
                "diversity": round(agent.diversity, 2)
            }
        except ImportError:
            stats["prudex_score"] = 0
            stats["prudex_details"] = {}
            
        stats["xai_features"] = xai_features
        golden_path = path.replace(".json", "_golden.json")
        golden_stats = {
            "pnl": 0,
            "n_bets": 0,
            "n_wins": 0,
            "win_rate": 0,
            "date_range": "Đang chạy mô phỏng..."
        }
        if os.path.exists(golden_path):
            try:
                with open(golden_path, "r", encoding="utf-8") as f:
                    golden_stats = json.load(f)
            except:
                pass
                
        # Ghi đè live_trade_15d bằng dữ liệu Golden Holdout thực tế
        stats["live_trade_15d"] = golden_stats
                
        champions.append(stats)

    # Sort: WFO certified trước, sau đó theo net_pnl
    return sorted(
        champions,
        key=lambda x: (x.get("wfo_certified", False), x.get("net_pnl", 0)),
        reverse=True
    )

def run():
    print("=" * 60)
    print("🏆 HOLDOUT VALIDATOR V2 (WFO DUMB REPORTER)")
    print("=" * 60)

    champions = build_leaderboard()
    
    # Read top_k config
    top_k_setting = 10
    if os.path.exists("config/schedule_config.json"):
        try:
            with open("config/schedule_config.json", "r", encoding="utf-8") as f:
                sc = json.load(f)
                top_k_setting = sc.get("top_k", 10)
        except Exception:
            pass

    # Group by stream type
    grouped_results = {}
    for champ in champions:
        if "error" in champ:
            print(f"⚠️ Bỏ qua model {champ.get('name', 'Unknown')}: {champ['error']}")
            continue
        report_group = f"{champ['stream_type'].upper()} - {champ['model_type']}"
        if report_group not in grouped_results:
            grouped_results[report_group] = []
        grouped_results[report_group].append(champ)
        
    champions_by_stream = {}
    for stream, results in grouped_results.items():
        results.sort(key=lambda x: (x.get("prudex_score", 0), x.get("net_pnl", 0)), reverse=True)
        champions_by_stream[stream] = results[:top_k_setting]

    os.makedirs("cache", exist_ok=True)
    output = {
        "success": True, 
        "date": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "champions_by_stream": champions_by_stream, 
        "total_models_tested": len(champions)
    }
    with open("cache/holdout_results.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print("\\n" + "=" * 60)
    print("✅ Đã tạo Report (Dumb Reporter) và lưu vào cache/holdout_results.json")
    print(f"   Tổng models kiểm tra (hợp lệ): {sum(len(v) for v in champions_by_stream.values())}")

if __name__ == "__main__":
    run()
