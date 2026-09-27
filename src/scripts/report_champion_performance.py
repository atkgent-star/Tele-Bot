"""
====================================================================================================
BÁO CÁO PHÂN TÍCH HIỆU QUẢ CHUYÊN SÂU CỦA CHAMPION / GENE (CHAMPION PERFORMANCE AUDITOR)
====================================================================================================
Workflow: /champion-perf (hoặc /champion-performance)
Mục đích:
  Đánh giá đa chiều hiệu quả của Gene/Champion qua 10 năm dữ liệu lịch sử theo các khối:
  - Các năm cũ (2016-2025): Khối 6 tháng (H1: 01/01-30/06, H2: 01/07-31/12)
  - Năm hiện tại (2026): Khối 30 ngày / từng tháng (M01, M02, ..., M08)
  - Báo cáo chi tiết: Số ngày tham gia, Số lệnh/Số lượng số trade, Số lượng Win, Số lượng Hit,
    Vốn thực bỏ (Required Capital), Tổng vốn luân chuyển (Turnover), Net PnL, ROI (Turnover & Capital), ROE.
====================================================================================================
"""

import os
import sys
import glob
import json
import sqlite3
import argparse
import itertools
import numpy as np
import pandas as pd
import xgboost as xgb
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath("."))

from src.strategy.evolutionary_gym import get_payout_config
from src.strategy.feature_engineer import FeatureEngineer

# ====================================================================================================
# 1. TRÍCH XUẤT KẾT QUẢ TỪ DATABASE (27 SỐ KHỚP LỆNH & ĐẶC BIỆT)
# ====================================================================================================
def load_historical_draws(db_path: str = "dinhso.db") -> Dict[str, Dict[str, Any]]:
    """Đọc toàn bộ kết quả quay số lịch sử từ bảng daily_draws vào bộ nhớ RAM (O(1) lookup)"""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Không tìm thấy database {db_path}!")
    
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT date, special_prize, all_prizes FROM daily_draws ORDER BY date ASC")
    rows = cur.fetchall()
    conn.close()

    draw_map = {}
    for dt, sp, all_p in rows:
        prizes = []
        if all_p:
            try:
                p_data = json.loads(all_p) if isinstance(all_p, str) else all_p
                for _, vals in p_data.items():
                    if isinstance(vals, list):
                        for v in vals:
                            v_str = str(v).strip()
                            if len(v_str) >= 2 and v_str.isdigit():
                                prizes.append(v_str[-2:].zfill(2))
            except Exception:
                pass
        
        sp_2d = str(sp).strip()[-2:].zfill(2) if sp else ""
        draw_map[dt] = {
            "prizes": prizes,       # 27 số 2 chữ số
            "special": sp_2d        # 2 số cuối giải ĐB
        }
    return draw_map


# ====================================================================================================
# 2. KHỞI TẠO VÀ CHIA KHỐI THỜI GIAN (6 THÁNG CHO NĂM CŨ, 30 NGÀY CHO 2026)
# ====================================================================================================
def categorize_time_block(dt_str: str) -> str:
    """
    Phân loại block:
    - Năm cũ (< 2026): YYYY-H1 (01/01 - 30/06) hoặc YYYY-H2 (01/07 - 31/12)
    - Năm hiện tại (2026): 2026-M01, 2026-M02, ..., 2026-M08
    """
    dt = datetime.strptime(dt_str, "%Y-%m-%d")
    year = dt.year
    if year < 2026:
        half = "H1" if dt.month <= 6 else "H2"
        return f"{year}-{half}"
    else:
        return f"2026-M{dt.month:02d}"


def calculate_actual_out_of_pocket(costs: List[float], rewards: List[float]) -> float:
    """
    Tính Vốn Thực Bỏ (Actual Peak Out-of-Pocket Capital):
    Số tiền túi tối đa thực tế phải chi ra từ đầu kỳ trước khi lấy lại vốn/lãi từ lợi nhuận đã thắng.
    Ví dụ: Ngày 1 bỏ 300k, Ngày 2 bỏ 350k lỗ, Ngày 3 bỏ 350k ăn 2tr -> Vốn thực bỏ = 1,000,000 đ.
    """
    balance = 0.0
    invested = 0.0
    
    for c, r in zip(costs, rewards):
        if c <= 0:
            continue
        if balance < c:
            additional_needed = c - balance
            invested += additional_needed
            balance = 0.0
        else:
            balance -= c
        balance += r
        
    return float(invested) if invested > 0 else (float(costs[0]) if len(costs) > 0 and costs[0] > 0 else 0.0)


# ====================================================================================================
# 3. MÔ PHỎNG CHIẾN LƯỢC CHO 1 CHAMPION MODEL
# ====================================================================================================
def evaluate_champion_performance(model_path: str, draw_map: Dict[str, Dict[str, Any]], 
                                  df_features: pd.DataFrame, bookmaker: str = "offline") -> Dict[str, Any]:
    """
    Chạy mô phỏng toàn diện 10 năm cho Champion Model và phân tích chỉ số đa chiều.
    """
    base_name = model_path.replace(".json", "").replace("_threshold", "")
    thresh_path = base_name + "_threshold.json"
    if not os.path.exists(thresh_path):
        thresh_path = model_path.replace(".json", "_threshold.json")
    
    if not os.path.exists(thresh_path):
        raise FileNotFoundError(f"Không tìm thấy file threshold tương ứng: {thresh_path}")
        
    with open(thresh_path, "r", encoding="utf-8") as f:
        thr_data = json.load(f)

    # Xác định Region & Stream
    model_name = os.path.basename(base_name)
    parts = model_name.split("_")
    region = parts[0] if len(parts) > 0 else "MB"
    stream = "match2"
    for s in ["combo3", "combo2", "match3", "match2", "top3", "top2"]:
        if s in model_name.lower():
            stream = s
            break

    # Đọc siêu tham số Gene & Giải mã thr_pct
    from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
    from src.pipeline.model_inference import resolve_p_abs
    gene = thr_data.get("best_gene", {})
    raw_thr = gene.get("thr_pct", thr_data.get("threshold_pct", 95))
    thr_pct = float(resolve_effective_thr_pct(raw_thr, stream))

    # Xác định module_stream đầy đủ (m1_match2, m2_match2, m3_match2...)
    full_stream = stream
    for mod_prefix in ["m1_", "m2_", "m3_"]:
        if mod_prefix in model_name.lower():
            full_stream = f"{mod_prefix}{stream}"
            break
    resolved_p_abs, _ = resolve_p_abs(full_stream, best_champion_file=model_name)
    p_abs_min = float(resolved_p_abs) if resolved_p_abs > 0 else float(thr_data.get("p_abs_oos_p10", thr_data.get("p_abs_min", 0.0)))

    # Lấy bảng tham số Payout Offline
    payout_cfg = get_payout_config(region, bookmaker)
    if stream in ("combo2", "xien2"):
        cost_per_order = float(payout_cfg.get("combo2_cost", 1.0)) * 23000.0  # 1 lot phân bổ 23k
        payout_win = float(payout_cfg.get("combo2_payout", 10.0)) * 23000.0   # 1 lot ăn 230k (1:10)
    elif stream in ("combo3", "xien3"):
        cost_per_order = float(payout_cfg.get("combo3_cost", 1.0)) * 23000.0  # 1 lot phân bổ 23k
        payout_win = float(payout_cfg.get("combo3_payout", 40.0)) * 23000.0   # 1 lot ăn 920k (1:40)
    elif stream == "match3":
        cost_per_order = float(payout_cfg.get("match3_cost", 23.0)) * 1000.0 if float(payout_cfg.get("match3_cost", 23.0)) < 1000 else float(payout_cfg.get("match3_cost", 23.0))
        payout_win = float(payout_cfg.get("match3_payout", 400.0)) * 1000.0 if float(payout_cfg.get("match3_payout", 400.0)) < 1000 else float(payout_cfg.get("match3_payout", 400.0))
    elif stream == "match2":
        cost_per_order = float(payout_cfg.get("match2_cost", 23.0)) * 1000.0 if float(payout_cfg.get("match2_cost", 23.0)) < 1000 else float(payout_cfg.get("match2_cost", 23.0))
        payout_win = float(payout_cfg.get("match2_payout", 80.0)) * 1000.0 if float(payout_cfg.get("match2_payout", 80.0)) < 1000 else float(payout_cfg.get("match2_payout", 80.0))
    elif stream == "top3":
        cost_per_order = float(payout_cfg.get("top3_cost", 1.0)) * 1000.0 if float(payout_cfg.get("top3_cost", 1.0)) < 1000 else float(payout_cfg.get("top3_cost", 1.0))
        payout_win = float(payout_cfg.get("top3_payout", 400.0)) * 1000.0 if float(payout_cfg.get("top3_payout", 400.0)) < 1000 else float(payout_cfg.get("top3_payout", 400.0))
    else:  # top2
        cost_per_order = float(payout_cfg.get("top2_cost", 1.0)) * 1000.0 if float(payout_cfg.get("top2_cost", 1.0)) < 1000 else float(payout_cfg.get("top2_cost", 1.0))
        payout_win = float(payout_cfg.get("top2_payout", 70.0)) * 1000.0 if float(payout_cfg.get("top2_payout", 70.0)) < 1000 else float(payout_cfg.get("top2_payout", 70.0))

    # Nạp Model XGBoost & Encode Maps
    booster = xgb.Booster()
    booster.load_model(model_path if model_path.endswith(".json") and "_threshold" not in model_path else base_name + ".json")

    encode_maps = None
    map_file = f"{base_name}_encode_maps.json"
    if os.path.exists(map_file):
        try:
            with open(map_file, "r", encoding="utf-8") as mf:
                encode_maps = json.load(mf)
        except Exception:
            pass

    # Chuẩn bị ma trận đặc trưng (tối ưu bộ nhớ trực tiếp từ feature_names của Booster)
    model_features = list(booster.feature_names) if booster.feature_names else []
    if model_features:
        cols_to_use = [col for col in model_features if col in df_features.columns]
        X_df = df_features[cols_to_use].copy()
        for col in model_features:
            if col not in X_df.columns:
                X_df[col] = 0.0
        X_df = X_df[model_features]
    else:
        meta_cols = ['date', 'number', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'is_winner', 'is_inference', 'number_3d', 'center', 'last2', 'is_top3', 'match3_hits', 'combo_2_hits', 'combo_3_hits']
        X_df = df_features.drop(columns=[c for c in meta_cols if c in df_features.columns], errors='ignore').copy()

    if encode_maps:
        for col, mapping in encode_maps.items():
            if col in X_df.columns:
                X_df[col] = X_df[col].astype(str).map(mapping).fillna(-1).astype(np.float32)

    unmapped = X_df.select_dtypes(include=['object', 'category']).columns.tolist()
    for col in unmapped:
        val_map = {v: i for i, v in enumerate(sorted(X_df[col].astype(str).unique()))}
        X_df[col] = X_df[col].astype(str).map(val_map).fillna(-1).astype(np.float32)

    X_df = X_df.astype(np.float32)
    
    # Dự báo xác suất
    dmatrix = xgb.DMatrix(X_df)
    probas = booster.predict(dmatrix)
    
    df_eval = pd.DataFrame({
        'date': df_features['date'].values,
        'number': df_features['number'].values if 'number' in df_features.columns else list(range(len(df_features))),
        'pred_proba': probas
    })

    # Mô phỏng từng ngày (Tối ưu hóa tốc độ bằng groupby)
    daily_stats = []
    df_sorted = df_eval.sort_values(by=['date', 'pred_proba'], ascending=[True, False])
    grouped = df_sorted.groupby('date', sort=False)

    for dt, day_df in grouped:
        if dt not in draw_map:
            continue
            
        day_probas = day_df['pred_proba'].values
        
        # Ngưỡng percentile trong ngày
        p_cutoff = np.percentile(day_probas, thr_pct) if len(day_probas) > 0 else 0.5
        effective_cutoff = max(p_cutoff, p_abs_min)

        # Lọc các số thỏa mãn Gene Gate
        selected_rows = day_df[day_df['pred_proba'] >= effective_cutoff]
        
        n_selected = len(selected_rows)
        winning_nums = draw_map[dt]["prizes"]
        special_num = draw_map[dt]["special"]

        is_traded = False
        orders_count = 0
        traded_numbers = []
        cost_today = 0.0
        reward_today = 0.0
        hits_today = 0
        is_win_today = False

        if stream == "combo2":
            # Yêu cầu tối thiểu 2 số thỏa mãn Gene Gate để ghép 1 cặp Combo 2
            if n_selected >= 2:
                is_traded = True
                traded_numbers = [str(selected_rows.iloc[0]['number']).zfill(2), str(selected_rows.iloc[1]['number']).zfill(2)]
                orders_count = 1
                cost_today = cost_per_order  # 1 cặp Combo 2 = 23k (kèm bảo hiểm Match 2: 200k mỗi số)
                
                num1, num2 = traded_numbers[0], traded_numbers[1]
                hit1 = winning_nums.count(num1)
                hit2 = winning_nums.count(num2)
                
                # Thưởng Match 2 bảo hiểm (200k/số = 8.69 điểm = 695.6k nếu hit 1 nháy)
                match2_reward = (hit1 + hit2) * (80000.0 * (200000.0 / 23000.0))
                # Thưởng Combo 2 (Combo 2: 23k x 10 = 230k nếu cả 2 cùng nổ)
                combo2_reward = payout_win if (hit1 > 0 and hit2 > 0) else 0.0
                
                # Tổng chi phí phiên (23k combo + 400k match2 bảo hiểm = 423k)
                cost_today = 23000.0 + 400000.0
                reward_today = match2_reward + combo2_reward
                hits_today = 1 if (hit1 > 0 and hit2 > 0) else 0
                is_win_today = (hit1 > 0 and hit2 > 0)
        
        elif stream == "match2":
            if n_selected >= 1:
                is_traded = True
                traded_numbers = [str(r['number']).zfill(2) for _, r in selected_rows.head(2).iterrows()]
                orders_count = len(traded_numbers)
                cost_today = orders_count * cost_per_order
                
                total_hits = sum(winning_nums.count(n) for n in traded_numbers)
                reward_today = total_hits * payout_win
                hits_today = total_hits
                is_win_today = total_hits > 0

        elif stream == "top2":
            if n_selected >= 1:
                is_traded = True
                traded_numbers = [str(r['number']).zfill(2) for _, r in selected_rows.head(1).iterrows()]
                orders_count = len(traded_numbers)
                cost_today = orders_count * cost_per_order
                
                hit = 1 if traded_numbers[0] == special_num else 0
                reward_today = hit * payout_win
                hits_today = hit
                is_win_today = hit > 0

        net_pnl_today = reward_today - cost_today if is_traded else 0.0

        daily_stats.append({
            "date": dt,
            "block": categorize_time_block(dt),
            "is_traded": is_traded,
            "orders": orders_count,
            "numbers_count": len(traded_numbers),
            "numbers_list": traded_numbers,
            "cost": cost_today,
            "reward": reward_today,
            "net_pnl": net_pnl_today,
            "hits": hits_today,
            "is_win": is_win_today
        })

    df_res = pd.DataFrame(daily_stats)
    
    # Tổng hợp theo Khối Thời Gian (Time Blocks)
    blocks_summary = []
    unique_blocks = sorted(df_res['block'].unique())

    cumulative_pnl = 0.0
    peak_equity = 0.0
    max_dd_lifetime = 0.0

    for blk in unique_blocks:
        b_df = df_res[df_res['block'] == blk]
        total_days = len(b_df)
        traded_days = int(b_df['is_traded'].sum())
        total_orders = int(b_df['orders'].sum())
        total_numbers = int(b_df['numbers_count'].sum())
        win_days = int(b_df['is_win'].sum())
        total_hits = int(b_df['hits'].sum())
        
        turnover_cost = float(b_df['cost'].sum())
        total_reward = float(b_df['reward'].sum())
        net_pnl = float(b_df['net_pnl'].sum())

        # 1. Vốn thực bỏ (Actual Out-of-Pocket)
        out_of_pocket_cap = calculate_actual_out_of_pocket(b_df['cost'].values, b_df['reward'].values)

        # 2. Max Drawdown (Sụt giảm lớn nhất từ đỉnh trong kỳ)
        cum_pnl_b = b_df['net_pnl'].cumsum()
        peak_b = np.maximum.accumulate(cum_pnl_b)
        dd_b = peak_b - cum_pnl_b
        max_dd_in_block = float(np.max(dd_b)) if len(dd_b) > 0 else 0.0

        # ROI & ROE
        turnover_roi = (net_pnl / turnover_cost * 100.0) if turnover_cost > 0 else 0.0
        capital_roi = (net_pnl / out_of_pocket_cap * 100.0) if out_of_pocket_cap > 0 else 0.0
        win_rate = (win_days / traded_days * 100.0) if traded_days > 0 else 0.0

        blocks_summary.append({
            "block": blk,
            "start_date": b_df['date'].min(),
            "end_date": b_df['date'].max(),
            "total_days": total_days,
            "traded_days": traded_days,
            "orders": total_orders,
            "numbers_count": total_numbers,
            "win_days": win_days,
            "win_rate": win_rate,
            "hits": total_hits,
            "out_of_pocket_capital": out_of_pocket_cap,
            "turnover_cost": turnover_cost,
            "total_reward": total_reward,
            "net_pnl": net_pnl,
            "turnover_roi": turnover_roi,
            "capital_roi": capital_roi,
            "max_drawdown": max_dd_in_block
        })

    # Tổng kết toàn bộ chu kỳ (Lifetime Summary)
    total_turnover = float(df_res['cost'].sum())
    total_reward = float(df_res['reward'].sum())
    total_pnl = float(df_res['net_pnl'].sum())
    
    cum_all = df_res['net_pnl'].cumsum()
    peak_all = np.maximum.accumulate(cum_all)
    dd_all = peak_all - cum_all
    max_dd_all = float(np.max(dd_all)) if len(dd_all) > 0 else 0.0
    lifetime_out_of_pocket = calculate_actual_out_of_pocket(df_res['cost'].values, df_res['reward'].values)

    total_traded_days = int(df_res['is_traded'].sum())
    total_wins = int(df_res['is_win'].sum())
    
    return {
        "model_name": model_name,
        "region": region,
        "stream": stream,
        "gene": {
            "thr_pct": thr_pct,
            "p_abs_min": p_abs_min,
            "kelly": gene.get("kelly_fraction", 0.0)
        },
        "payout_table": {
            "cost_per_order": cost_per_order,
            "payout_win": payout_win,
            "mode": bookmaker
        },
        "lifetime": {
            "total_days": len(df_res),
            "traded_days": total_traded_days,
            "participation_rate": (total_traded_days / len(df_res) * 100.0) if len(df_res) > 0 else 0.0,
            "total_orders": int(df_res['orders'].sum()),
            "total_numbers": int(df_res['numbers_count'].sum()),
            "total_wins": total_wins,
            "win_rate": (total_wins / total_traded_days * 100.0) if total_traded_days > 0 else 0.0,
            "total_hits": int(df_res['hits'].sum()),
            "out_of_pocket_capital": lifetime_out_of_pocket,
            "total_turnover": total_turnover,
            "total_pnl": total_pnl,
            "turnover_roi": (total_pnl / total_turnover * 100.0) if total_turnover > 0 else 0.0,
            "capital_roi": (total_pnl / lifetime_out_of_pocket * 100.0) if lifetime_out_of_pocket > 0 else 0.0,
            "max_drawdown": max_dd_all
        },
        "blocks": blocks_summary
    }

# ====================================================================================================
# 4. XUẤT BÁO CÁO MARKDOWN VÀ IN RA BẢNG CONSOLE
# ====================================================================================================
def format_currency(val: float) -> str:
    if abs(val) >= 1_000_000_000:
        return f"{val / 1_000_000_000:+,.2f} Tỷ"
    elif abs(val) >= 1_000_000:
        return f"{val / 1_000_000:+,.2f} Tr"
    elif abs(val) >= 1_000:
        return f"{val / 1_000:+,.1f} K"
    else:
        return f"{val:+,.0f} đ"

def generate_markdown_report(eval_res: Dict[str, Any], output_path: str = None) -> str:
    """Tạo báo cáo Markdown tối ưu thị giác với 2 cột riêng biệt: Vốn Thực Bỏ và Max Drawdown."""
    m = eval_res
    lt = m["lifetime"]
    
    md = []
    md.append(f"# 📊 BÁO CÁO HIỆU SUẤT ĐA CHIỀU CHAMPION / GENE")
    md.append(f"> **Mô hình:** `{m['model_name']}` | **Vùng:** `{m['region']}` | **Luồng:** `{m['stream'].upper()}` | **Chế độ:** `{m['payout_table']['mode'].upper()}`")
    md.append(f"> **Cấu hình Gene:** `Percentile >= {m['gene']['thr_pct']}%` | `P_abs >= {m['gene']['p_abs_min']*100:.2f}%`\n")
    
    # 1. BẢNG TỔNG QUAN KPI CỐT LÕI (EXECUTIVE SUMMARY)
    md.append("## 🏆 1. TỔNG KẾT TOÀN BỘ CHU KỲ (10-YEAR LIFETIME)")
    md.append("| Chỉ Số Cốt Lõi | Giá Trị Đạt Được | Ý Nghĩa / Chuẩn Đo Lường |")
    md.append("|:---|:---:|:---|")
    md.append(f"| **Tổng Lợi Nhuận (Net PnL)** | **`{format_currency(lt['total_pnl'])}`** | Lợi nhuận ròng sau khi trừ toàn bộ vốn giải ngân |")
    md.append(f"| **Tỷ Suất Hoàn Vốn (ROE)** | **`{lt['capital_roi']:+.1f}%`** | Tỷ suất sinh lời trên Vốn thực bỏ ra khỏi túi |")
    md.append(f"| **Biên Lợi Nhuận (Turnover ROI)** | **`{lt['turnover_roi']:+.2f}%`** | Hiệu suất sinh lời trên mỗi đồng vốn luân chuyển |")
    md.append(f"| **Vốn Thực Bỏ (Out-of-Pocket)** | **`{format_currency(lt['out_of_pocket_capital'])}`** | Tiền túi tối đa phải móc ra trước khi lấy lại vốn |")
    md.append(f"| **Sụt Giảm Tối Đa (Max DD)** | `{format_currency(lt['max_drawdown'])}` | Chuỗi sụt giảm vốn lớn nhất từ đỉnh từng ghi nhận |")
    md.append(f"| **Tổng Vốn Luân Chuyển** | `{format_currency(lt['total_turnover'])}` | Tổng tiền giải ngân quay vòng qua 10 năm |")
    md.append(f"| **Tỷ Lệ Thắng (Win Rate)** | **`{lt['win_rate']:.2f}%`** | `{lt['total_wins']:,}` phiên thắng / `{lt['traded_days']:,}` phiên tham gia |")
    md.append(f"| **Tần Suất Tham Gia** | `{lt['participation_rate']:.1f}%` | `{lt['traded_days']:,}` / `{lt['total_days']:,}` ngày (Lọc Gene Sniper) |\n")

    # Tách dữ liệu thành 2 nhóm: Lịch sử (< 2026) và Thực chiến 2026
    hist_blocks = [b for b in m["blocks"] if not b["block"].startswith("2026")]
    cur_blocks = [b for b in m["blocks"] if b["block"].startswith("2026")]

    # 2. BẢNG LỊCH SỬ DÀI HẠN (2016 - 2025)
    md.append("## 🏛️ 2. LỊCH SỬ DÀI HẠN (2016 – 2025) — KHỐI 6 THÁNG (KÈM TỔNG KẾT TỪNG NĂM)")
    md.append("| Năm / Kỳ | Giai Đoạn | Số Ngày Trade | Số Lệnh | Thắng (Win %) | Hit | Vốn Thực Bỏ | Max Drawdown | Vốn Luân Chuyển | Lợi Nhuận PnL | ROE Vốn Bỏ | Trạng Thái |")
    md.append("|:---|:---:|:---:|:---:|:---:|:---:|---:|---:|---:|---:|---:|:---:|")

    # Group by Year for historical blocks
    years = sorted(list(set(b["block"].split("-")[0] for b in hist_blocks)))
    for yr in years:
        yr_blks = [b for b in hist_blocks if b["block"].startswith(yr)]
        yr_traded_days = sum(b["traded_days"] for b in yr_blks)
        yr_total_days = sum(b["total_days"] for b in yr_blks)
        yr_orders = sum(b["orders"] for b in yr_blks)
        yr_wins = sum(b["win_days"] for b in yr_blks)
        yr_hits = sum(b["hits"] for b in yr_blks)
        yr_turnover = sum(b["turnover_cost"] for b in yr_blks)
        yr_pnl = sum(b["net_pnl"] for b in yr_blks)
        yr_out_of_pocket = sum(b["out_of_pocket_capital"] for b in yr_blks)
        yr_max_dd = max(b["max_drawdown"] for b in yr_blks) if yr_blks else 0.0
        yr_roe = (yr_pnl / yr_out_of_pocket * 100.0) if yr_out_of_pocket > 0 else 0.0
        yr_win_rate = (yr_wins / yr_traded_days * 100.0) if yr_traded_days > 0 else 0.0

        for b in yr_blks:
            pnl_txt = format_currency(b['net_pnl'])
            status_badge = "🟢 LÃI" if b['net_pnl'] > 0 else ("🔴 LỖ" if b['net_pnl'] < 0 else "⚪ HÒA")
            md.append(
                f"| `{b['block']}` | {b['start_date'][5:]} → {b['end_date'][5:]} | "
                f"{b['traded_days']}/{b['total_days']} | "
                f"{b['orders']} | "
                f"{b['win_days']} ({b['win_rate']:.1f}%) | "
                f"{b['hits']} | "
                f"**{format_currency(b['out_of_pocket_capital'])}** | "
                f"{format_currency(b['max_drawdown'])} | "
                f"{format_currency(b['turnover_cost'])} | "
                f"**{pnl_txt}** | "
                f"**{b['capital_roi']:+.1f}%** | "
                f"{status_badge} |"
            )
        
        # Dòng tổng kết năm
        yr_pnl_txt = format_currency(yr_pnl)
        yr_status = "🟢 LÃI LỚN" if yr_pnl >= 50_000_000 else ("🟢 LÃI" if yr_pnl > 0 else "🔴 LỖ")
        md.append(
            f"| **⭐ TỔNG {yr}** | **Toàn năm** | "
            f"**{yr_traded_days}/{yr_total_days}** | "
            f"**{yr_orders}** | "
            f"**{yr_wins} ({yr_win_rate:.1f}%)** | "
            f"**{yr_hits}** | "
            f"**`{format_currency(yr_out_of_pocket)}`** | "
            f"**{format_currency(yr_max_dd)}** | "
            f"**{format_currency(yr_turnover)}** | "
            f"**`{yr_pnl_txt}`** | "
            f"**`{yr_roe:+.1f}%`** | "
            f"**{yr_status}** |"
        )
        md.append("| " + "--- | " * 11 + "---|")

    # 3. BẢNG THỰC CHIẾN NĂM HIỆN TẠI (2026 — CHI TIẾT TỪNG THÁNG)
    md.append("\n## ⚡ 3. THỰC CHIẾN NĂM HIỆN TẠI (2026 — CHI TIẾT TỪNG THÁNG)")
    md.append("| Tháng (2026) | Giai Đoạn | Số Ngày Trade | Số Lệnh | Thắng (Win %) | Hit | Vốn Thực Bỏ | Max Drawdown | Vốn Luân Chuyển | Lợi Nhuận PnL | ROE Vốn Bỏ | Trạng Thái |")
    md.append("|:---|:---:|:---:|:---:|:---:|:---:|---:|---:|---:|---:|---:|:---:|")

    c26_traded_days = sum(b["traded_days"] for b in cur_blocks)
    c26_total_days = sum(b["total_days"] for b in cur_blocks)
    c26_orders = sum(b["orders"] for b in cur_blocks)
    c26_wins = sum(b["win_days"] for b in cur_blocks)
    c26_hits = sum(b["hits"] for b in cur_blocks)
    c26_turnover = sum(b["turnover_cost"] for b in cur_blocks)
    c26_pnl = sum(b["net_pnl"] for b in cur_blocks)
    c26_out_of_pocket = sum(b["out_of_pocket_capital"] for b in cur_blocks)
    c26_max_dd = max(b["max_drawdown"] for b in cur_blocks) if cur_blocks else 0.0
    c26_roe = (c26_pnl / c26_out_of_pocket * 100.0) if c26_out_of_pocket > 0 else 0.0
    c26_win_rate = (c26_wins / c26_traded_days * 100.0) if c26_traded_days > 0 else 0.0

    for b in cur_blocks:
        month_name = f"Tháng {b['block'].split('-M')[1]}"
        pnl_txt = format_currency(b['net_pnl'])
        status_badge = "🟢 LÃI" if b['net_pnl'] > 0 else ("🔴 LỖ" if b['net_pnl'] < 0 else "⚪ HÒA")
        md.append(
            f"| `{b['block']}` ({month_name}) | {b['start_date'][5:]} → {b['end_date'][5:]} | "
            f"{b['traded_days']}/{b['total_days']} | "
            f"{b['orders']} | "
            f"{b['win_days']} ({b['win_rate']:.1f}%) | "
            f"{b['hits']} | "
            f"**{format_currency(b['out_of_pocket_capital'])}** | "
            f"{format_currency(b['max_drawdown'])} | "
            f"{format_currency(b['turnover_cost'])} | "
            f"**{pnl_txt}** | "
            f"**{b['capital_roi']:+.1f}%** | "
            f"{status_badge} |"
        )

    # Dòng tổng kết năm 2026
    c26_pnl_txt = format_currency(c26_pnl)
    c26_status = "🟢 LÃI LỚN" if c26_pnl >= 20_000_000 else ("🟢 LÃI" if c26_pnl > 0 else "🔴 LỖ")
    md.append(
        f"| **⭐ TỔNG 2026 (YTD)** | **8 Tháng** | "
        f"**{c26_traded_days}/{c26_total_days}** | "
        f"**{c26_orders}** | "
        f"**{c26_wins} ({c26_win_rate:.1f}%)** | "
        f"**{c26_hits}** | "
        f"**`{format_currency(c26_out_of_pocket)}`** | "
        f"**{format_currency(c26_max_dd)}** | "
        f"**{format_currency(c26_turnover)}** | "
        f"**`{c26_pnl_txt}`** | "
        f"**`{c26_roe:+.1f}%`** | "
        f"**{c26_status}** |"
    )

    md_content = "\n".join(md)
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_content)
            
    return md_content


# ====================================================================================================
# 5. CLI ENTRYPOINT
# ====================================================================================================
def main():
    parser = argparse.ArgumentParser(description="Champion & Gene Performance Multi-Dimensional Auditor")
    parser.add_argument("--model", type=str, default=None, help="Tên model Champion cần audit (hoặc prefix)")
    parser.add_argument("--all", action="store_true", help="Audit toàn bộ Champions trong models_champion/")
    parser.add_argument("--stream", type=str, default=None, help="Lọc stream (combo2, match2, top2, etc.)")
    parser.add_argument("--payout", type=str, default="offline", choices=["offline", "online"], help="Chế độ Payout")
    parser.add_argument("--output", type=str, default=None, help="Đường dẫn lưu file Markdown báo cáo")
    args = parser.parse_args()

    print("🚀 Bắt đầu khởi tạo hệ thống phân tích hiệu năng Champion...")
    draw_map = load_historical_draws()

    # Nạp feature matrix
    fe = FeatureEngineer()
    print("📦 Đang nạp Feature Matrix...")
    df_features = fe.build_dataset(region_code="MB", use_cache=True)
    print(f"✅ Feature Matrix đã sẵn sàng: {len(df_features):,} dòng.")

    # Tìm danh sách models
    champ_dir = "models_champion"
    if args.model:
        candidates = glob.glob(f"{champ_dir}/*{args.model}*.json")
        candidates = [c for c in candidates if not c.endswith("_threshold.json") and not c.endswith("_strategy.json") and not c.endswith("_features.json") and not c.endswith("_encode_maps.json")]
    elif args.stream:
        candidates = glob.glob(f"{champ_dir}/*{args.stream}*.json")
        candidates = [c for c in candidates if not c.endswith("_threshold.json") and not c.endswith("_strategy.json") and not c.endswith("_features.json") and not c.endswith("_encode_maps.json")]
    else:
        candidates = glob.glob(f"{champ_dir}/MB_m2_combo2_win_*.json")
        if not candidates:
            candidates = glob.glob(f"{champ_dir}/*.json")
            candidates = [c for c in candidates if not c.endswith("_threshold.json") and not c.endswith("_strategy.json") and not c.endswith("_features.json") and not c.endswith("_encode_maps.json")]

    if not candidates:
        print("❌ Không tìm thấy model Champion nào phù hợp!")
        return

    # Lấy model mới nhất hoặc đầu tiên
    target_model = candidates[0]
    print(f"\n🔬 Đang phân tích Champion: {os.path.basename(target_model)}")

    res = evaluate_champion_performance(target_model, draw_map, df_features, bookmaker=args.payout)
    
    out_file = args.output or f"docs/reports/champion_performance_{res['model_name']}_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    report_md = generate_markdown_report(res, output_path=out_file)
    
    print("\n" + "=" * 100)
    print(report_md)
    print("=" * 100)
    print(f"\n✅ Đã xuất báo cáo thành công ra: {out_file}")

if __name__ == "__main__":
    main()
