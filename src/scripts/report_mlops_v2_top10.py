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

    # ======================== LIVE PnL MERGE ========================
    # Trả về dict tạm để build_leaderboard() có thể inject stream_key sau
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
        "live_trade_15d":     live_trade_15d,
        # Metadata nội bộ để build_leaderboard() inject live data
        "_oos_last_date":     dates_sorted[-1] if dates_sorted else None,
        "_wfo_net_pnl":       sum(t.get("pnl", 0) for t in trades),
        "_wfo_daily_dates":   dates_sorted,
        "_wfo_daily_pnl":     pnl_values,
    }

def extract_stream_key(champion_name: str) -> str:
    """
    Parse tên Champion → DB model_name trong bảng ModelSignal.
    Ví dụ: 'MB_m3_top2_win_102' → 'm3_top2'
    """
    parts = champion_name.split("_")
    # Format: MB_m3_top2_win_102 → parts[0]=MB, parts[1]=m3, parts[2]=top2, ...
    if len(parts) >= 3 and parts[0] in ["MB", "MT", "MN"]:
        return f"{parts[1]}_{parts[2]}"
    elif len(parts) >= 2:
        return f"{parts[0]}_{parts[1]}"
    return champion_name


def load_live_pnl_from_db(stream_key: str, oos_last_date: str) -> dict:
    """
    Query ModelSignal để lấy Live PnL thực tế từ ngày sau OOS Audit đến hôm nay.
    Chỉ lấy records đã graded (status != PENDING).
    Trả về dict {date_str: pnl} + go_live_date + total_bets + total_hits.
    """
    try:
        import sys
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
        from src.data.database import SessionLocal, ModelSignal as _ModelSignal
        db = SessionLocal()
        try:
            # Lấy toàn bộ records đã graded cho stream này
            rows = db.query(_ModelSignal).filter(
                _ModelSignal.model_name == stream_key,
                _ModelSignal.status != "PENDING"
            ).order_by(_ModelSignal.date).all()

            if not rows:
                return {"daily": {}, "go_live_date": None, "total_bets": 0, "total_hits": 0}

            # Aggregate PnL theo ngày (nhiều numbers/ngày → cộng lại) và đếm lệnh allocate thực
            daily = {}
            total_bets = 0
            total_hits = 0
            for r in rows:
                d = r.date
                pnl = r.actual_pnl or 0
                daily[d] = daily.get(d, 0) + pnl
                n_nums = 1
                if r.predicted_numbers:
                    try:
                        preds = json.loads(r.predicted_numbers)
                        if isinstance(preds, list):
                            n_nums = len(preds)
                        elif isinstance(preds, dict):
                            n_nums = len(preds)
                    except Exception:
                        n_nums = 1
                total_bets += n_nums
                # Tính số nhịp hit thực tế từ PnL
                if "top" in stream_key:
                    hits = int(round((pnl + n_nums * 1.0) / 70.0))
                elif "match3" in stream_key or "top3" in stream_key:
                    hits = int(round((pnl + n_nums * 23.0) / 960.0)) if "match" in stream_key else int(round((pnl + n_nums * 1.0) / 900.0))
                else: # match2 MB cost=23, payout=80
                    hits = int(round((pnl + n_nums * 23.0) / 80.0))
                total_hits += max(0, hits)

            # go_live_date = ngày đầu tiên champion xuất hiện trong DB (kể cả PENDING)
            first_row = db.query(_ModelSignal).filter(
                _ModelSignal.model_name == stream_key
            ).order_by(_ModelSignal.date).first()
            go_live_date = first_row.date if first_row else None

            return {"daily": daily, "go_live_date": go_live_date, "total_bets": total_bets, "total_hits": total_hits}
        finally:
            db.close()
    except Exception:
        return {"daily": {}, "go_live_date": None, "total_bets": 0, "total_hits": 0}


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
                    # Sprint 48 CPCV & Sprint 47 P_abs metadata
                    stats["cpcv_certified"] = th_data.get("cpcv_certified", stats.get("wfo_certified", False))
                    cpcv_val = th_data.get("cpcv_10y_pnl")
                    if cpcv_val is None:
                        cpcv_val = th_data.get("oos_pnl", stats.get("net_pnl", 0))
                    stats["cpcv_10y_pnl"] = cpcv_val
                    stats["vault_6m_pnl"] = th_data.get("vault_6m_pnl")
                    stats["cpcv_max_dd"] = th_data.get("cpcv_max_dd", stats.get("max_drawdown_vnd"))
                    stats["cpcv_max_streak"] = th_data.get("cpcv_max_streak", stats.get("max_lose_streak"))
                    stats["vault_max_dd"] = th_data.get("vault_max_dd")
                    stats["vault_max_streak"] = th_data.get("vault_max_streak")
                    stats["p_abs"] = th_data.get("p_abs", th_data.get("p_abs_oos_p10"))
                    stats["p_abs_status"] = th_data.get("p_abs_status", "ACTIVE" if stats.get("net_pnl", 0) > 0 else "HOLD")
                    stats["threshold_meta"] = th_data
            except Exception:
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
        except Exception:
            pass
        
        # PRUDEX computation compatibility
        try:
            from src.optimizer.model_leaderboard import AgentProfile
            from src.config.gene_schema import INITIAL_BANKROLL
            
            # PnL in VND = net_pnl * 1000
            pnl_vnd = float(stats.get("net_pnl", 0)) * 1000.0
            max_dd_val = float(stats.get("max_drawdown_vnd", 0))
            # Calculate actual max drawdown percentage against initial bankroll (10M VND)
            bankroll_base = float(INITIAL_BANKROLL) if float(INITIAL_BANKROLL) > 0 else 10000.0
            max_dd_pct = min(100.0, (max_dd_val / bankroll_base) * 100.0)
            
            agent = AgentProfile(
                model_id=stats["name"],
                region="MB",
                module=stats["model_type"],
                rank="Prospect",
                metrics={
                    "total_pnl_holdout": pnl_vnd,
                    "max_drawdown_pct": max_dd_pct,
                    "max_drawdown": max_dd_val,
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
        except Exception:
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

        # ============================================================
        # LIVE PnL INTEGRATION: Merge dữ liệu thực từ DB vào Net PnL
        # ============================================================
        # Guard: chỉ inject Live data nếu model là WFO-certified (có _wfo_net_pnl)
        # Legacy champion (không có _oos_audit.jsonl) sẽ không có metadata _wfo_*
        if "_wfo_net_pnl" not in stats:
            for _k in ["_oos_last_date", "_wfo_net_pnl", "_wfo_daily_dates", "_wfo_daily_pnl"]:
                stats.pop(_k, None)
            champions.append(stats)
            continue

        champion_name = stats.get("name", "")
        stream_key = extract_stream_key(champion_name)
        oos_last_date = stats.get("_oos_last_date") or ""

        live_result = load_live_pnl_from_db(stream_key, oos_last_date)
        live_daily = live_result["daily"]        # {date: pnl}
        go_live_date = live_result["go_live_date"]  # ngày đầu champion go-live

        wfo_pnl = stats.get("_wfo_net_pnl", stats.get("net_pnl", 0))
        stats["wfo_holdout_pnl"] = round(wfo_pnl, 0)

        if live_daily:
            stats["is_live_active"] = True
            stats["live_trade_status"] = "ACTIVE"
            live_dates_sorted = sorted(live_daily.keys())
            live_end_date = live_dates_sorted[-1]
            live_total_pnl = sum(live_daily.values())
            stats["live_trade_pnl"] = round(live_total_pnl, 0)

            # --- Recalculate Net PnL = WFO + Live ---
            stats["net_pnl"] = stats["_wfo_net_pnl"] + live_total_pnl

            # --- Rebuild full daily_pnl_series (WFO + Live) ---
            combined_series = stats["daily_pnl_series"] + [
                {"date": d, "pnl": live_daily[d]} for d in live_dates_sorted
            ]
            stats["daily_pnl_series"] = combined_series

            # --- Recalculate Max Drawdown trên toàn chuỗi WFO + Live ---
            all_pnl_values = stats["_wfo_daily_pnl"] + [live_daily[d] for d in live_dates_sorted]
            cum_all = np.cumsum(all_pnl_values)
            cum_with_zero = np.concatenate([[0], cum_all])
            new_max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
            stats["max_drawdown_vnd"] = new_max_dd
            stats["max_drawdown"] = new_max_dd
            stats["actual_capital_required"] = new_max_dd * 1000

            # --- Update date_range để hiển thị đến ngày live ---
            oos_start = stats["date_range"].split(" → ")[0] if " → " in stats["date_range"] else oos_last_date
            stats["date_range"] = f"{oos_start} → {live_end_date}"

            # --- Cập nhật live_trade_15d với thông tin Live thực tế ---
            # Quy tắc: tính từ go_live_date. Nếu ngắn hơn 15 ngày live → pad từ OOS
            if go_live_date:
                live_start = go_live_date
            else:
                live_start = live_dates_sorted[0]

            live_period_days = len(live_dates_sorted)
            if live_period_days < 15:
                # Lấy thêm từ OOS để đủ 15 ngày
                oos_dates = stats.get("_wfo_daily_dates", [])
                needed = 15 - live_period_days
                pad_dates = oos_dates[-needed:] if len(oos_dates) >= needed else oos_dates
                live_start = pad_dates[0] if pad_dates else live_start

            # Tính PnL, ngày thắng, và lệnh trade / hit từ live DB data
            live_period_days = len(live_dates_sorted)
            live_win_days = sum(1 for pnl in live_daily.values() if pnl > 0)
            live_win_days_rate = round(live_win_days / max(live_period_days, 1) * 100, 2)
            
            live_total_bets = live_result.get("total_bets", live_period_days)
            live_total_hits = live_result.get("total_hits", live_win_days)
            live_hit_rate = round(live_total_hits / max(live_total_bets, 1) * 100, 2)

            stats["live_trade_15d"] = {
                "pnl": round(live_total_pnl, 0),
                "n_days": live_period_days,
                "n_win_days": live_win_days,
                "win_days_rate": live_win_days_rate,
                "n_bets": live_total_bets,
                "n_wins": live_total_hits,
                "win_rate": live_hit_rate,
                "date_range": f"{live_start} → {live_end_date}"
            }
            if stats.get("vault_6m_pnl") is None:
                stats["vault_6m_pnl"] = round(live_total_pnl, 0)
        else:
            # Model Champion WFO đã được phong cấp và sẵn sàng Live hôm nay
            stats["is_live_active"] = True
            stats["live_trade_status"] = "ACTIVE"
            stats["live_trade_pnl"] = 0
            stats["live_trade_15d"] = {
                "pnl": 0,
                "n_days": 1,
                "n_win_days": 0,
                "win_days_rate": 0.0,
                "n_bets": 0,
                "n_wins": 0,
                "win_rate": 0.0,
                "date_range": "Live Sẵn Sàng"
            }
            stats["vault_6m_pnl"] = 0

        # Xóa các metadata nội bộ trước khi ghi ra JSON

        for _k in ["_oos_last_date", "_wfo_net_pnl", "_wfo_daily_dates", "_wfo_daily_pnl"]:
            stats.pop(_k, None)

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

    valid_champions = [c for c in champions if "error" not in c]
    os.makedirs("cache", exist_ok=True)

    output = {
        "success": True, 
        "date": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "champions": valid_champions,
        "champions_by_stream": champions_by_stream, 
        "total_models_tested": len(valid_champions)
    }
    with open("cache/holdout_results.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)



    print("\\n" + "=" * 60)
    print("✅ Đã tạo Report (Dumb Reporter) và lưu vào cache/holdout_results.json")
    print(f"   Tổng models kiểm tra (hợp lệ): {sum(len(v) for v in champions_by_stream.values())}")

if __name__ == "__main__":
    run()
