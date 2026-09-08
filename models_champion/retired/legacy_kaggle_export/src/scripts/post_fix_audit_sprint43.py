"""
Chạy lại đúng logic của baseline_audit_sprint42.py NHƯNG trên các champion
MỚI (đã qua Inner CV Bankroll + Outer Gate), để so sánh trực tiếp.
"""
import json
import os
import glob
from pathlib import Path

def generate_post_fix_audit():
    # Bước 1: Tính toán lại metrics từ các audit log mới nhất giống baseline
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        print("Không tìm thấy OOS audit file nào.")
        return {}

    post_fix_results = {}
    for f in audit_files:
        stream = Path(f).name.replace("_oos_audit.jsonl", "").replace("_win_", "")
        
        with open(f, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
        
        if len(lines) < 2:
            continue
            
        trades = []
        for line in lines[1:]: # Bỏ qua header
            try:
                trades.append(json.loads(line))
            except Exception:
                pass
                
        if not trades:
            continue
            
        bankroll = 10_000.0
        peak = bankroll
        max_dd = 0.0
        current_streak = 0
        max_streak = 0
        
        for trade in trades:
            if not trade.get("allocated"):
                continue
                
            gene = trade.get("gene_used", {})
            kelly_fraction = gene.get("kelly_fraction", 0.0)
            
            if kelly_fraction > 0:
                bet_size = bankroll * kelly_fraction
                if trade.get("hit"):
                    bankroll += bet_size * gene.get("payout_ratio", 2.5)
                    current_streak = 0
                else:
                    bankroll -= bet_size
                    current_streak += 1
                    max_streak = max(max_streak, current_streak)
                    
                peak = max(peak, bankroll)
                dd = (peak - bankroll) / peak if peak > 0 else 1.0
                max_dd = max(max_dd, dd)
                
                if bankroll <= 0:
                    break
                    
        post_fix_results[stream] = {
            "max_lose_streak": max_streak,
            "max_drawdown_pct": round(max_dd, 4),
            "final_bankroll": round(bankroll, 2)
        }
        
    os.makedirs("cache", exist_ok=True)
    with open("cache/post_fix_audit_sprint43.json", "w", encoding="utf-8") as f:
        json.dump(post_fix_results, f, indent=2)
        
    return post_fix_results

def generate_comparison_report():
    baseline_path = "cache/baseline_audit_sprint42.json"
    post_fix_path = "cache/post_fix_audit_sprint43.json"
    
    if not os.path.exists(baseline_path):
        print(f"Lỗi: Không tìm thấy {baseline_path}")
        return
        
    if not os.path.exists(post_fix_path):
        print(f"Lỗi: Không tìm thấy {post_fix_path}")
        return
        
    baseline_data = json.loads(open(baseline_path, "r", encoding="utf-8").read())
    post_fix_data = json.loads(open(post_fix_path, "r", encoding="utf-8").read())

    baseline_streams = baseline_data.get("streams", {})
    
    comparison = []
    for stream in baseline_streams:
        b = baseline_streams[stream]
        p = post_fix_data.get(stream, {})
        
        max_streak_b = b.get("max_lose_streak", 0)
        max_streak_a = p.get("max_lose_streak")
        
        max_dd_b = b.get("max_drawdown_pct", 0)
        max_dd_a = p.get("max_drawdown_pct")
        
        improvement = "N/A"
        if max_streak_a is not None:
            if max_streak_b == 0:
                improvement = "0.0"
            else:
                improvement = f"{round((1 - max_streak_a / max_streak_b) * 100, 1)}"
                
        comparison.append({
            "stream":                  stream,
            "max_lose_streak_before":  max_streak_b,
            "max_lose_streak_after":   max_streak_a if max_streak_a is not None else "N/A",
            "max_drawdown_before":     max_dd_b,
            "max_drawdown_after":      max_dd_a if max_dd_a is not None else "N/A",
            "improvement_pct":         improvement,
        })

    os.makedirs("reports", exist_ok=True)
    with open("reports/sprint42_before_after_comparison.json", "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2, ensure_ascii=False)

    print("=== Sprint 42 — Before/After Comparison ===")
    for row in comparison:
        print(f"{row['stream']:15s} | streak: {row['max_lose_streak_before']:>5} → "
              f"{row['max_lose_streak_after']:>5} | "
              f"improvement: {row['improvement_pct']}%")

if __name__ == "__main__":
    print("Tạo dữ liệu Post-Fix Audit...")
    generate_post_fix_audit()
    print("So sánh với Baseline...")
    generate_comparison_report()
