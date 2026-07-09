import sys
import os
import subprocess

def send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations=None, drawdown_warnings=None):
    """Gửi Telegram Report"""
    print("\n[DEBUG] Đang chuẩn bị gửi Telegram Report...")
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        print("[DEBUG] Đã import xong send_telegram_alert")
        
        m1_match2_nums = []
        if "m1_match2" in proba_dict and proba_dict["m1_match2"]:
            m1_match2_nums = [f"{n:02d}" for n, p in sorted(proba_dict["m1_match2"].items(), key=lambda x: x[1], reverse=True)[:4]]
            
        m1_top2_nums = []
        if "m1_top2" in proba_dict and proba_dict["m1_top2"]:
            m1_top2_nums = [f"{n:02d}" for n, p in sorted(proba_dict["m1_top2"].items(), key=lambda x: x[1], reverse=True)[:4]]
            
        m3_nums = []
        if m3_allocation and isinstance(m3_allocation, dict):
            for alloc in m3_allocation.get("allocations", []):
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
        elif m3_allocation and isinstance(m3_allocation, list):
            for alloc in m3_allocation:
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
                    
        allocator_nums = []
        if "a_allocator" in proba_dict and proba_dict["a_allocator"]:
            allocator_nums = [f"{n:02d}" for n, p in sorted(proba_dict["a_allocator"].items(), key=lambda x: x[1], reverse=True)[:4]]
            
        top_consensus = allocator_nums[0] if allocator_nums else (m1_match2_nums[0] if m1_match2_nums else "N/A")
        top_conf = 0.0
        if "a_allocator" in proba_dict and proba_dict["a_allocator"]:
            top_conf = float(sorted(proba_dict["a_allocator"].items(), key=lambda x: x[1], reverse=True)[0][1] * 100)
        elif "m1_match2" in proba_dict and proba_dict["m1_match2"]:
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
        
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        tmp_dir = os.path.join(project_root, ".abi_cache", "tmp")
        msg_file = os.path.join(tmp_dir, "telegram_msg.txt")
        
        os.makedirs(tmp_dir, exist_ok=True)
        with open(msg_file, "w", encoding="utf-8") as f:
            f.write(report)
            
        import time
        max_retries = 3
        success = False
        last_error_details = ""
        for attempt in range(max_retries):
            try:
                result = subprocess.run([sys.executable, "-c", 
                    f"import sys\nsys.stdout.reconfigure(encoding='utf-8')\nsys.path.append('{project_root.replace(chr(92), '/')}'); "
                    "\nfrom src.notifications.telegram_notifier import send_telegram_alert"
                    f"\nmsg = open(r'{msg_file}', encoding='utf-8').read()"
                    "\nif not send_telegram_alert(msg): sys.exit(1)"
                ], capture_output=True, text=True, encoding='utf-8')
                
                if result.returncode == 0:
                    success = True
                    print("✅ Đã gửi Telegram report!")
                    break
                else:
                    last_error_details = f"STDOUT: {result.stdout}\nSTDERR: {result.stderr}"
                    print(f"⚠️ Gửi Telegram thất bại lần {attempt + 1}/{max_retries}. Chờ 5s thử lại...")
                    print(f"[SUBPROCESS STDOUT]:\n{result.stdout}")
                    print(f"[SUBPROCESS STDERR]:\n{result.stderr}")
                    time.sleep(5)
            except Exception as ex:
                last_error_details = str(ex)
                print(f"⚠️ Lỗi khởi chạy subprocess lần {attempt + 1}: {ex}")
                time.sleep(5)
                
        if not success:
            raise RuntimeError(f"Không thể gửi Telegram report sau 3 lần thử (API timeout/blocked)!\nChi tiết:\n{last_error_details}")
    except Exception as e:
        import traceback
        import logging
        logger = logging.getLogger("Notifications")
        traceback.print_exc()
        err_msg = f"❌ Lỗi gửi Telegram: {e}"
        print(err_msg)
        logger.error(err_msg)
        sys.stdout.flush()
        raise e  # KHÔNG NUỐT LỖI NỮA! (Do not swallow exception)
