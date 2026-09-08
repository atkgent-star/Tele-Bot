import sqlite3
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

def generate_mlops_v2_report():
    db_path = "dinhso.db"
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    c.execute("""
        SELECT model_name, predicted_numbers, actual_pnl, status, region
        FROM table_model_signals
        WHERE model_name NOT LIKE 'champion_%' AND model_name NOT LIKE 'xgb_%'
    """)
    rows = c.fetchall()
    
    stats = {}
    
    for row in rows:
        model_name, pred_str, pnl, status, region = row
        if not pnl: pnl = 0
        if model_name not in stats:
            stats[model_name] = {'total_signals': 0, 'wins': 0, 'pnl': 0, 'capital': 0}
            
        stats[model_name]['total_signals'] += 1
        if status == 'WIN':
            stats[model_name]['wins'] += 1
        stats[model_name]['pnl'] += pnl
        
        # Calculate capital
        try:
            raw = json.loads(pred_str)
            if isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict):
                preds = []
                for alloc in raw:
                    nums = alloc.get("numbers", [])
                    preds.extend([str(n) for n in nums])
            else:
                preds = [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
        except:
            preds = [str(pred_str)]
            
        is_lo = any(k in model_name.lower() for k in ["match_2", "match2", "ensemble", "lo2", "khung3", "intraday"])
        is_3cang = any(k in model_name.lower() for k in ["top_3", "top3", "3cang", "3_cang", "l3_cang"])
        is_xien = any(k in model_name.lower() for k in ["combo_2", "combo_3", "combo2", "combo3", "xien"])
        
        # Approximate cost based on grading_engine.py defaults (Unit: k VNĐ)
        if is_lo: cost_per_num = 27.0
        elif is_3cang: cost_per_num = 1.0
        elif is_xien: cost_per_num = 1.0
        else: cost_per_num = 1.0
        
        capital = len(preds) * cost_per_num
        stats[model_name]['capital'] += capital
        
    print("## 📊 THỐNG KÊ CHI TIẾT CÁC MODEL MỚI (MLOps V2 - Sprint 32)")
    print("| Model Name | Số lần báo số | Vốn Thực Tế | PnL Thực Chiến | Tỷ Suất (ROI) |")
    print("|---|:---:|---:|---:|:---:|")
    
    sorted_stats = sorted(stats.items(), key=lambda x: x[1]['pnl'], reverse=True)
    for model_name, s in sorted_stats:
        total = s['total_signals']
        cap = s['capital']
        pnl = s['pnl']
        roi = (pnl / cap * 100) if cap > 0 else 0
        pnl_formatted = f"+{pnl:,.1f}k đ" if pnl > 0 else f"{pnl:,.1f}k đ"
        cap_formatted = f"{cap:,.1f}k đ"
        print(f"| `{model_name}` | {total} | {cap_formatted} | **{pnl_formatted}** | {roi:.1f}% |")

if __name__ == '__main__':
    generate_mlops_v2_report()
