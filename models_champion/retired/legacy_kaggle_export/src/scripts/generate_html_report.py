import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
try:
    from src.notifications.telegram_notifier import send_telegram_alert
except ImportError:
    send_telegram_alert = None

results_path = "cache/holdout_results.json"
output_path = "cache/ml_leaderboard.html"

if not os.path.exists(results_path):
    print("Holdout results not found. Please run report_mlops_v2_top10.py first.")
    exit(1)

with open(results_path, "r", encoding="utf-8") as f:
    data = json.load(f)

champions_by_stream = data.get("champions_by_stream", {})

html = """
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MLOps V2 PnL Report</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #0f172a; color: #f8fafc; padding: 20px; }
        h1 { text-align: center; color: #38bdf8; }
        .section { background-color: #1e293b; padding: 20px; margin-top: 30px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3); }
        .section h2 { color: #a78bfa; margin-top: 0; text-transform: uppercase; border-bottom: 2px solid #334155; padding-bottom: 10px;}
        table { width: 100%; border-collapse: collapse; margin-top: 15px; }
        th, td { padding: 12px 15px; text-align: right; border-bottom: 1px solid #334155; }
        th { background-color: #334155; color: #94a3b8; font-weight: 600; text-transform: uppercase; font-size: 0.85em; }
        td:first-child, th:first-child { text-align: center; }
        td:nth-child(2), th:nth-child(2) { text-align: left; }
        .positive { color: #4ade80; }
        .negative { color: #f87171; font-weight: bold;}
        .rank { font-weight: bold; color: #fbbf24; }
        .streak-date { display: block; font-size: 0.8em; color: #94a3b8; margin-top: 4px; font-weight: normal;}
    </style>
</head>
<body>
    <h1>🚀 MLOps V2 Holdout 5-Năm Report</h1>
    <div style="text-align: center; color: #94a3b8;">
        Cập nhật lần cuối: """ + data.get("date", "") + """ <br>
        Tổng Models đánh giá: """ + str(data.get("total_models_tested", 0)) + """
    </div>
"""

for stream_type, models in champions_by_stream.items():
    # Keep top 10 models (bỏ qua deduplication theo yêu cầu user)
    top_10 = models[:10]

    html += f"""
    <div class="section">
        <h2>NHÓM: {stream_type.upper()} (Top {len(top_10)} Chuyên Gia)</h2>
        <table>
            <thead>
                <tr>
                    <th>Hạng</th>
                    <th>Chuyên gia (Model)</th>
                    <th>Phân bổ/Lệnh</th>
                    <th>Vốn thực tế bỏ ra</th>
                    <th>Lệnh TB/Ngày</th>
                    <th>Số lệnh Allocate</th>
                    <th>Số lần Hit</th>
                    <th>Tỷ suất Hit</th>
                    <th>Tổng PnL (VNĐ)</th>
                    <th>Max Drawdown (VNĐ)</th>
                    <th>Chuỗi thua Max</th>
                    <th>Chuỗi thắng Max</th>
                </tr>
            </thead>
            <tbody>
"""
    for i, model in enumerate(top_10, 1):
        alloc = f"{model.get('allocation_per_bet', 0):,}"
        invested = f"{model.get('actual_capital_required', 0):,}"
        avg_bets = f"{model.get('avg_bets_per_day', 0)}"
        n_bets = f"{model.get('n_bets', 0):,}"
        n_wins = f"{model.get('n_wins', 0):,}"
        win_rate = f"{model.get('win_rate', 0)}%"
        max_dd_vnd = f"{model.get('max_dd_vnd', 0):,}"
        
        lose_period = model.get("max_lose_period", {})
        win_period = model.get("max_win_period", {})
        
        lose_text = f"{model.get('max_lose_streak', 0)} ngày"
        if lose_period.get("start") != "N/A":
            lose_text += f"<span class='streak-date'>({lose_period.get('start')} ➔ {lose_period.get('end')})</span>"
            
        win_text = f"{model.get('max_win_streak', 0)} ngày"
        if win_period.get("start") != "N/A":
            win_text += f"<span class='streak-date'>({win_period.get('start')} ➔ {win_period.get('end')})</span>"

        net_pnl = model.get("net_pnl", 0)
        pnl_class = "positive" if net_pnl > 0 else "negative"
        pnl_formatted = f"+{net_pnl:,}" if net_pnl > 0 else f"{net_pnl:,}"
        
        name_short = model.get('name', '').replace('m1_', '').replace('m2_', '').replace('m3_', '')
        if len(name_short) > 20: name_short = name_short[:20] + "..."

        html += f"""
                <tr>
                    <td class="rank">#{i}</td>
                    <td title="{model.get('name', '')}">{name_short}</td>
                    <td>{alloc}</td>
                    <td class="negative font-bold">{invested}</td>
                    <td>{avg_bets}</td>
                    <td>{n_bets}</td>
                    <td>{n_wins}</td>
                    <td>{win_rate}</td>
                    <td class="{pnl_class} font-bold" style="font-size: 1.1em;">{pnl_formatted}</td>
                    <td class="negative">-{max_dd_vnd}</td>
                    <td class="negative">{lose_text}</td>
                    <td class="positive">{win_text}</td>
                </tr>
"""

    html += """
            </tbody>
        </table>
    </div>
"""

html += """
</body>
</html>
"""

with open(output_path, "w", encoding="utf-8") as f:
    f.write(html)

print(f"✅ Đã tạo file HTML tại {output_path}")

# --- Gửi Telegram Alert ---
if send_telegram_alert is not None:
    try:
        msg = "🏆 <b>BẢNG XẾP HẠNG MLOPS V2 (TOP CHAMPIONS)</b> 🏆\n\n"
        for stream, models in data.get("champions_by_stream", {}).items():
            if not models: continue
            top1 = models[0]
            name_short = top1.get('name', '').replace('m1_', '').replace('m2_', '').replace('m3_', '')
            if len(name_short) > 20: name_short = name_short[:20] + "..."
            
            pnl = top1.get('net_pnl', 0)
            pnl_str = f"+{pnl:,}" if pnl > 0 else f"{pnl:,}"
            
            msg += f"🔥 <b>{stream.upper()}</b>\n"
            msg += f"🥇 {name_short}\n"
            msg += f"   💰 PnL: {pnl_str} VND\n"
            msg += f"   🎯 WinRate: {top1.get('win_rate', 0)}%\n\n"
            
        msg += "👉 Xem chi tiết tại Dashboard MLOps."
        send_telegram_alert(msg)
        print("✅ Đã gửi Telegram báo cáo Leaderboard.")
    except Exception as e:
        print(f"❌ Lỗi gửi Telegram: {e}")
