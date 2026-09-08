import os
import glob
import json
import argparse
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sys

# Đảm bảo import PYTHONPATH đúng
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.config.gene_schema import INITIAL_BANKROLL

def generate_dashboard(output_file="reports/survival.html"):
    """
    Tạo Dashboard tĩnh (HTML) báo cáo trạng thái sinh tồn của các models
    trong thư mục models_champion/
    """
    dirname = os.path.dirname(output_file)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        print("⚠️ Không tìm thấy file *_oos_audit.jsonl nào.")
        return
        
    print(f"📊 Đang tổng hợp dữ liệu từ {len(audit_files)} streams...")
    
    # Gom dữ liệu để vẽ
    fig = make_subplots(
        rows=2, cols=1, 
        shared_xaxes=True, 
        vertical_spacing=0.05,
        row_heights=[0.7, 0.3],
        subplot_titles=("💰 Equity Curve (Bankroll Tích Lũy)", "📉 Drawdown (Khấu trừ Vốn đỉnh)")
    )
    
    # Bảng màu cho 18+ streams
    colors = [
        '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', 
        '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
        '#393b79', '#5254a3', '#6b6ecf', '#9c9ede', '#637939',
        '#8ca252', '#b5cf6b', '#cedb9c', '#8c6d31', '#bd9e39'
    ]
    
    summary_data = []

    for idx, fpath in enumerate(sorted(audit_files)):
        stream_name = os.path.basename(fpath).replace("MB_", "").split("_win_")[0]
        if stream_name.startswith("m8") or stream_name.startswith("a_alloc"):
            stream_name = stream_name.upper() # Đánh dấu Meta Streams
            
        dates = []
        bankrolls = []
        drawdowns = []
        
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                lines = f.readlines()
                
            if len(lines) <= 1:
                continue
                
            # Đọc dòng đầu để bỏ qua header, duyệt từ dòng 1
            for line in lines[1:]:
                if not line.strip():
                    continue
                trade = json.loads(line)
                dates.append(trade.get("date"))
                bankrolls.append(trade.get("bankroll_after", INITIAL_BANKROLL))
                # Drawdown pct lưu dạng 0.xx, trên chart hiển thị %
                drawdowns.append(-trade.get("drawdown_pct", 0) * 100)
                
            if not dates:
                continue
                
            df = pd.DataFrame({
                "date": pd.to_datetime(dates),
                "bankroll": bankrolls,
                "drawdown": drawdowns
            })
            
            # Resample theo tuần nếu data quá dài để tránh lag HTML (> 2000 points)
            if len(df) > 1000:
                df.set_index("date", inplace=True)
                df = df.resample("W").agg({
                    "bankroll": "last",
                    "drawdown": "min" # Drawdown sâu nhất trong tuần (lưu ý số âm)
                }).dropna().reset_index()
                
            color = colors[idx % len(colors)]
            
            # Trace 1: Bankroll
            fig.add_trace(
                go.Scatter(
                    x=df["date"], 
                    y=df["bankroll"], 
                    mode="lines", 
                    name=stream_name,
                    line=dict(color=color, width=2 if stream_name.isupper() else 1),
                    opacity=0.9 if stream_name.isupper() else 0.6
                ),
                row=1, col=1
            )
            
            # Trace 2: Drawdown
            fig.add_trace(
                go.Bar(
                    x=df["date"],
                    y=df["drawdown"],
                    name=f"{stream_name} DD",
                    marker_color=color,
                    opacity=0.5,
                    showlegend=False
                ),
                row=2, col=1
            )
            
            # Summary cho bảng
            summary_data.append({
                "Stream": stream_name,
                "Trades/Days": len(lines) - 1,
                "Final Bankroll": f"{df['bankroll'].iloc[-1]:,.0f}",
                "Max Drawdown": f"{min(drawdowns):.2f}%",
                "Profit": f"{(df['bankroll'].iloc[-1] - INITIAL_BANKROLL):,.0f}"
            })
            
        except Exception as e:
            print(f"Lỗi khi parse file {fpath}: {e}")

    # Layout styling
    fig.update_layout(
        title=f"📈 AI Trading Survival Dashboard (Base Bankroll: {INITIAL_BANKROLL:,.0f})",
        height=900,
        template="plotly_dark",
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )
    
    # Trục Y cho Bankroll
    fig.update_yaxes(title_text="Vốn Tích Lũy (VNĐ)", row=1, col=1)
    
    # Trục Y cho Drawdown
    fig.update_yaxes(title_text="Drawdown (%)", row=2, col=1)

    # Xuất ra HTML tĩnh (tích hợp luôn JS của Plotly)
    try:
        fig.write_html(output_file, include_plotlyjs="cdn", full_html=True)
        print(f"✅ Dashboard sinh tồn đã được lưu tại: {output_file}")
        
        # In tóm tắt ra Terminal
        print("\n=== SUMMARY ===")
        df_summary = pd.DataFrame(summary_data)
        print(df_summary.to_string(index=False))
        
    except Exception as e:
        print(f"❌ Lỗi khi xuất HTML: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=str, default="reports/survival.html", help="Path to save HTML dashboard")
    args = parser.parse_args()
    
    generate_dashboard(output_file=args.output)
