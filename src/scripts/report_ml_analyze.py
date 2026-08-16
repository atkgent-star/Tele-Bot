import json, sys, glob, os
sys.stdout.reconfigure(encoding='utf-8')

# Try importing PRUDEX calculation if available
try:
    from src.optimizer.model_leaderboard import calculate_prudex
except ImportError:
    calculate_prudex = None

files = glob.glob('models_champion/*_threshold.json')
champions = []
for f in files:
    try:
        with open(f, 'r', encoding='utf-8') as fp:
            d = json.load(fp)
        name = os.path.basename(f).replace('_threshold.json', '')
        gene = d.get('best_gene', {})
        
        # Advanced Metrics Extraction
        max_lose_streak = "N/A"
        req_capital = "N/A"
        top_xai = "N/A"
        
        # 1. Equity Curve Analysis
        eq_file = f.replace('_threshold.json', '_equity_curve.json')
        if os.path.exists(eq_file):
            try:
                with open(eq_file, 'r', encoding='utf-8') as eq_fp:
                    eq_data = json.load(eq_fp)
                if eq_data and isinstance(eq_data, list):
                    lose_streak = 0
                    m_lose = 0
                    m_pnl = 0
                    m_dd = 0
                    for row in eq_data:
                        pnl = row.get('cumulative_pnl', 0)
                        if pnl > m_pnl:
                            m_pnl = pnl
                            lose_streak = 0
                        else:
                            lose_streak += 1
                            if lose_streak > m_lose:
                                m_lose = lose_streak
                        
                        dd = m_pnl - pnl
                        if dd > m_dd:
                            m_dd = dd
                    
                    max_lose_streak = m_lose
                    req_capital = round(m_dd)
            except Exception:
                pass
                
        # 2. XAI Analysis
        xai_file = f.replace('_threshold.json', '_xai_importance.json')
        if os.path.exists(xai_file):
            try:
                with open(xai_file, 'r', encoding='utf-8') as xai_fp:
                    xai_data = json.load(xai_fp)
                if xai_data and isinstance(xai_data, dict):
                    # Sort by importance and get top 2
                    sorted_xai = sorted(xai_data.items(), key=lambda item: item[1], reverse=True)
                    top_xai = ", ".join([k for k, v in sorted_xai[:2]])
            except Exception:
                pass

        champions.append({
            'name': name,
            'oos_pnl': d.get('oos_pnl', 0),
            'n_trades': d.get('n_trades', 0),
            'win_rate': d.get('win_rate', 0),
            'thr_pct': gene.get('thr_pct', 'N/A'),
            'kelly': round(gene.get('kelly_fraction', 0), 4),
            'max_dd_limit': round(gene.get('max_dd_limit', 0), 3),
            'max_lose_streak': max_lose_streak,
            'req_capital': req_capital,
            'top_xai': top_xai,
            'wfo_certified': d.get('wfo_certified', False)
        })
    except Exception as e:
        print(f'[ERROR] {f}: {e}')

champions.sort(key=lambda x: x['oos_pnl'] or 0, reverse=True)

print(f"=== PRUDEX COMPASS ANALYSIS ({len(champions)} models) ===\n")

# Bảng Top 10 Models Tốt Nhất (Lãi > 0)
positive_champs = [c for c in champions if c['oos_pnl'] and c['oos_pnl'] > 0]
if positive_champs:
    header = f"{'Model':<45} {'PnL (VND)':>10} {'Trades':>7} {'WinRate':>8} {'LoseStrk':>9} {'Req.Cap':>10} {'Top XAI':<20}"
    print(header)
    print('-' * 115)
    for c in positive_champs:
        pnl_str = f"+{c['oos_pnl']:,}"
        req_cap_str = f"{c['req_capital']:,}" if isinstance(c['req_capital'], (int, float)) else "N/A"
        row = f"✅ {c['name']:<43} {pnl_str:>10} {c['n_trades']:>7} {c['win_rate']:>7}% {c['max_lose_streak']:>9} {req_cap_str:>10}  {c['top_xai']:<20}"
        print(row)
else:
    print("Không có Model nào có PnL > 0.")

print("\n--- ANOMALY DETECTION (CÁC MODEL ÂM LỖ / GẶP LỖI LỆCH PHA) ---")
negative = [c for c in champions if not c['oos_pnl'] or c['oos_pnl'] <= 0]
if negative:
    print(f"Có {len(negative)} models bị loại hoặc lỗ. Ví dụ 5 model tiêu biểu:")
    for c in negative[:5]:
        pnl_str = f"{c['oos_pnl']:,}" if isinstance(c['oos_pnl'], (int, float)) else str(c['oos_pnl'])
        print(f"❌ {c['name']:<43} PnL={pnl_str:>8} | Kelly={c['kelly']} | Thr={c['thr_pct']}% | Top XAI: {c['top_xai']}")
