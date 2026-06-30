import sys
import os
import subprocess

def send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations=None, drawdown_warnings=None):
    """Gửi Telegram Report"""
    print("\n[DEBUG] Đang chuẩn bị gửi Telegram Report...")
    sys.stdout.flush()
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        print("[DEBUG] Đã import xong send_telegram_alert")
        sys.stdout.flush()
        
        m1_match2_nums = []
        if "m1_match2" in proba_dict and proba_dict["m1_match2"]:
            m1_match2_nums = [f"{n:02d}" for n, p in sorted(proba_dict["m1_match2"].items(), key=lambda x: x[1], reverse=True)[:3]]
            
        m1_top2_nums = []
        if "m1_top2" in proba_dict and proba_dict["m1_top2"]:
            m1_top2_nums = [f"{n:02d}" for n, p in sorted(proba_dict["m1_top2"].items(), key=lambda x: x[1], reverse=True)[:3]]
            
        m3_nums = []
        if m3_allocation and isinstance(m3_allocation, dict):
            for alloc in m3_allocation.get("allocations", []):
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
        elif m3_allocation and isinstance(m3_allocation, list):
            for alloc in m3_allocation:
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
                    
        top_consensus = m1_match2_nums[0] if m1_match2_nums else "N/A"
        top_conf = 0.0
        if "m1_match2" in proba_dict and proba_dict["m1_match2"]:
            top_conf = float(sorted(proba_dict["m1_match2"].items(), key=lambda x: x[1], reverse=True)[0][1] * 100)
            
        INITIAL_BALANCE = 10_000_000
        kelly_text = "15.0% vốn (Mặc định)"
        drawdown_text = "Không xác định"
        
        if kelly_allocations and isinstance(kelly_allocations, dict):
            main_alloc = kelly_allocations.get("match2") or (list(kelly_allocations.values())[0] if kelly_allocations else None)
            if main_alloc is not None:
                kelly_pct = main_alloc * 100
                if kelly_pct <= 0:
                    kelly_text = "0.0% (VETO - Không position)"
                else:
                    kelly_vnd = int(main_alloc * INITIAL_BALANCE)
                    kelly_text = f"{kelly_pct:.2f}% vốn (~{kelly_vnd:,}₫)"
                    
        if drawdown_warnings:
            drawdown_text = "\n".join([f"- {model}: {warn}" for model, warn in drawdown_warnings.items()])
        else:
            drawdown_text = "An toàn (0.0%)"
            
        report = f"""📊 DESTINY-QUANT DAILY REPORT
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: {infer_date}
🎯 Top Pick (M4 Consensus): {top_consensus} ({top_conf:.1f}%)
💰 Kelly Sizing: {kelly_text}
⚠️ Drawdown: {drawdown_text}
━━━━━━━━━━━━━━━━━━━━━━━━
📈 M1 Match2: {', '.join(m1_match2_nums) if m1_match2_nums else 'N/A'}
📈 M1 Top2:   {', '.join(m1_top2_nums) if m1_top2_nums else 'N/A'}
📈 M3 OnFly:  {', '.join(m3_nums) if m3_nums else 'N/A'}"""
        
        print("[DEBUG] Đã build xong report text. Bắt đầu gọi send_telegram_alert() qua Subprocess...")
        sys.stdout.flush()
        
        os.makedirs(".abi_cache/tmp", exist_ok=True)
        with open(".abi_cache/tmp/telegram_msg.txt", "w", encoding="utf-8") as f:
            f.write(report)
            
        subprocess.run([sys.executable, "-c", 
            "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.path.append('.'); "
            "from src.notifications.telegram_notifier import send_telegram_alert; "
            "msg = open('.abi_cache/tmp/telegram_msg.txt', encoding='utf-8').read(); "
            "send_telegram_alert(msg)"
        ], check=True)
        
        print("✅ Đã gửi Telegram report!")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"❌ Lỗi gửi Telegram: {e}")
        sys.stdout.flush()
