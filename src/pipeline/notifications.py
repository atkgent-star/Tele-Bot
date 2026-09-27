import sys
import io
import os
import subprocess
import logging

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

logger = logging.getLogger("Notifications")

def send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations=None, drawdown_warnings=None):
    """Gửi Telegram Report"""
    logger.debug("Đang chuẩn bị gửi Telegram Report...")
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        logger.debug("Đã import xong send_telegram_alert")
        
        # BUG FIX: Truy vấn trực tiếp từ Database để lấy chính xác mảng số đã được lọc qua `threshold_pct` (thay vì hardcode [:4])
        from src.data.database import SessionLocal, ModelSignal
        import json
        db = SessionLocal()
        
        m1_match2_nums = []
        m2_match2_nums = []
        m3_match2_nums = []
        m1_top2_nums = []
        m2_top2_nums = []
        m3_top2_nums = []
        m1_top3_nums = []
        m1_match3_nums = []
        m1_cb2_pairs = []
        m2_cb2_pairs = []
        m3_cb2_pairs = []
        allocator_nums = []
        m8_consensus_nums = []
        
        # Đếm số lượng Swarm Champions đang active (có PnL dương)
        import glob as _glob
        import itertools
        swarm_files = _glob.glob(os.path.join("models_champion", "*_threshold.json"))
        # BUG B10 FIX: Đếm số stream đang active (1 per stream), không tất cả champions
        ACTIVE_STREAMS = {"m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2"}
        swarm_stream_seen = set()
        swarm_active = 0
        for sf in swarm_files:
            try:
                basename = os.path.basename(sf).lower()
                for st in ACTIVE_STREAMS:
                    if st in basename and st not in swarm_stream_seen:
                        with open(sf, "r", encoding="utf-8") as f:
                            d = json.load(f)
                        # NC-2 FIX: Ưu tiên OOS/Audited/Sandbox PnL trước Inner CV PnL (tránh đếm nhầm model overfit)
                        pnl_val = None
                        for _k in ("oos_pnl", "sandbox_pnl", "audited_pnl", "holdout_pnl", "pnl"):
                            if d.get(_k) is not None:
                                pnl_val = d.get(_k)
                                break
                        if pnl_val is None:
                            pnl_val = 0
                        if float(pnl_val) > 0:
                            swarm_stream_seen.add(st)
                            swarm_active += 1
                        break
            except: pass
        swarm_total = len(ACTIVE_STREAMS)
        
        passed_models = []
        try:
            # Query tất cả signals hôm nay
            signals = db.query(ModelSignal).filter_by(date=infer_date).all()
            for s in signals:
                try:
                    if s.status == "NO_TRADE":
                        passed_models.append(f"{s.model_name} (Conf: {s.confidence_score*100:.1f}%)")
                        continue
                        
                    nums = json.loads(s.predicted_numbers)
                    if isinstance(nums, list) and len(nums) > 0 and isinstance(nums[0], dict) and 'numbers' in nums[0]:
                        nums = nums[0]['numbers']
                    elif isinstance(nums, dict):
                        nums = list(nums.keys())
                    
                    if not nums:
                        passed_models.append(f"{s.model_name} (Conf: {s.confidence_score*100:.1f}%)")
                        continue
                        
                    is_3d = ("top3" in s.model_name or "match3" in s.model_name)
                    nums_str = [str(n).zfill(3 if is_3d else 2) for n in nums]
                    
                    name_clean = s.model_name.lower().replace("_top_", "_top").replace("_match_", "_match").replace("-", "_")
                    
                    if name_clean in ["m1_match2", "m1_match_2"]: m1_match2_nums = nums_str
                    elif name_clean in ["m2_match2", "m2_match_2"]: m2_match2_nums = nums_str
                    elif name_clean in ["m3_match2", "m3_match_2"]: m3_match2_nums = nums_str
                    elif name_clean in ["m1_top2", "m1_top_2"]: m1_top2_nums = nums_str
                    elif name_clean in ["m2_top2", "m2_top_2"]: m2_top2_nums = nums_str
                    elif name_clean in ["m3_top2", "m3_top_2"]: m3_top2_nums = nums_str
                    elif name_clean in ["m1_top3", "m1_top_3"]: m1_top3_nums = nums_str[:6]
                    elif name_clean in ["m1_match3", "m1_match_3", "m3_center_match3"]: m1_match3_nums = nums_str[:6]
                    elif "allocator" in name_clean: allocator_nums = nums_str
                    elif "consensus" in name_clean or "m8" in name_clean: m8_consensus_nums = nums_str
                    elif s.model_name == "m3_combo2" or "m3_combo2" in s.model_name:
                        if len(nums_str) >= 2:
                            for p in [f"[{pair[0]}-{pair[1]}]" for pair in itertools.combinations(nums_str, 2)]:
                                if p not in m3_cb2_pairs:
                                    m3_cb2_pairs.append(p)
                    elif s.model_name == "m2_combo2" or "m2_combo2" in s.model_name:
                        if len(nums_str) >= 2:
                            for p in [f"[{pair[0]}-{pair[1]}]" for pair in itertools.combinations(nums_str, 2)]:
                                if p not in m2_cb2_pairs:
                                    m2_cb2_pairs.append(p)
                    elif s.model_name == "m1_combo2" or "m1_combo2" in s.model_name:
                        if len(nums_str) >= 2:
                            for p in [f"[{pair[0]}-{pair[1]}]" for pair in itertools.combinations(nums_str, 2)]:
                                if p not in m1_cb2_pairs:
                                    m1_cb2_pairs.append(p)
                except Exception as ex:
                    print(f"Lỗi parse signal {s.model_name}: {ex}")
        finally:
            db.close()
            
        m3_nums = []
        if m3_allocation and isinstance(m3_allocation, dict):
            for alloc in m3_allocation.get("allocations", []):
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
        elif m3_allocation and isinstance(m3_allocation, list):
            for alloc in m3_allocation:
                if "numbers" in alloc:
                    m3_nums.extend([str(n) for n in alloc["numbers"]])
                    
        top_consensus = "N/A"
        top_conf = 0.0
        if "a_allocator" in proba_dict and proba_dict["a_allocator"]:
            # Đồng bộ chuẩn xác cặp số và xác suất cao nhất của chính nó từ A_Allocator
            sorted_alloc = sorted(proba_dict["a_allocator"].items(), key=lambda x: x[1], reverse=True)
            top_consensus = str(sorted_alloc[0][0])
            top_conf = float(sorted_alloc[0][1] * 100)
        elif allocator_nums:
            top_consensus = allocator_nums[0]
            top_conf = 0.0
        elif m1_match2_nums:
            top_consensus = m1_match2_nums[0]
            if "m1_match2" in proba_dict and proba_dict["m1_match2"]:
                top_conf = float(proba_dict["m1_match2"].get(top_consensus, max(proba_dict["m1_match2"].values(), default=0.0)) * 100)

        INITIAL_BALANCE = 10_000_000
        all_match2_pass = (not m1_match2_nums) and (not m2_match2_nums) and (not m3_match2_nums)
        if all_match2_pass:
            kelly_text = "0.0% (PASS - Bảo toàn 100% vốn)"
        else:
            kelly_text = "Theo Gene ML"
        drawdown_text = "Không xác định"
        
        if kelly_allocations and isinstance(kelly_allocations, dict) and not all_match2_pass:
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
            
        cb2_display = " 🛑 NO TRADE (Đứng ngoài bảo toàn vốn theo Gene)"
        cb2_lines = []
        def _fmt_cb_line(mod_name: str, pairs: list) -> str:
            n = len(pairs)
            label = f"{n} Cặp Sniper" if n == 1 else f"{n} Cặp"
            return f"• {mod_name} ({label}): {', '.join(pairs)}"

        if m3_cb2_pairs:
            cb2_lines.append(_fmt_cb_line("M3", m3_cb2_pairs))
        if m2_cb2_pairs:
            cb2_lines.append(_fmt_cb_line("M2", m2_cb2_pairs))
        if m1_cb2_pairs:
            cb2_lines.append(_fmt_cb_line("M1", m1_cb2_pairs))
        
        if cb2_lines:
            cb2_display = "\n   " + "\n   ".join(cb2_lines)

        passed_section = ""
        if passed_models:
            passed_section = f"\n🛡️ BẢO TOÀN VỐN (NO TRADE / PASS):\n   • " + "\n   • ".join(passed_models) + "\n"

        def _fmt_stream(nums, mod_name):
            if nums:
                return ', '.join(nums)
            for p in passed_models:
                if mod_name in p.lower():
                    return "🛡️ Pass (Bảo toàn vốn)"
            return "N/A"

        report = f"""📊 DESTINY-QUANT DAILY REPORT
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: {infer_date}
🎯 Top Pick (A_Allocator): {top_consensus} ({top_conf:.1f}%)
💰 Kelly Sizing: {kelly_text}
⚠️ Drawdown: {drawdown_text}
━━━━━━━━━━━━━━━━━━━━━━━━
🐝 Swarm Active: {swarm_active}/{swarm_total} Champions
{passed_section}
🔥 COMBO 2 (PAIR TRADING):{cb2_display}

📈 MATCH 2 (2D DENSITY):
   • M1: {_fmt_stream(m1_match2_nums, 'm1_match2')}
   • M2: {_fmt_stream(m2_match2_nums, 'm2_match2')}
   • M3: {_fmt_stream(m3_match2_nums, 'm3_match2')}

💎 TOP 2 (TAIL 2D):
   • M1: {_fmt_stream(m1_top2_nums, 'm1_top2')}
   • M2: {_fmt_stream(m2_top2_nums, 'm2_top2')}
   • M3: {_fmt_stream(m3_top2_nums, 'm3_top2')}

🎲 TOP 3 (3D POOL):
   • M1: {_fmt_stream(m1_top3_nums, 'm1_top3')}
"""




        
        logger.debug("Đã build xong report text. Bắt đầu gọi send_telegram_alert() qua Subprocess...")
        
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
                    logger.info("✅ Đã gửi Telegram report!")
                    # OPTION-B: Đánh dấu telegram_sent_at = NOW() cho toàn bộ signal ngày infer_date
                    # Đây là LOCK cứng — post_promote_hook sẽ biết "đã chốt" và không gửi lại
                    try:
                        from src.data.database import SessionLocal, ModelSignal
                        from datetime import datetime as _dt_now
                        _db_mark = SessionLocal()
                        try:
                            _now = _dt_now.utcnow()
                            _updated = _db_mark.query(ModelSignal).filter(
                                ModelSignal.date == infer_date,
                                ModelSignal.region == "MB",
                                ModelSignal.telegram_sent_at == None  # noqa: E711
                            ).all()
                            for _sig in _updated:
                                _sig.telegram_sent_at = _now
                            _db_mark.commit()
                            logger.info(f"🔒 [LOCK] Đã đánh dấu telegram_sent_at cho {len(_updated)} signal ngày {infer_date}.")
                        finally:
                            _db_mark.close()
                    except Exception as _lock_err:
                        logger.warning(f"⚠️ [LOCK] Không thể đánh dấu telegram_sent_at: {_lock_err} — bỏ qua.")
                    break
                else:
                    last_error_details = f"STDOUT: {result.stdout}\nSTDERR: {result.stderr}"
                    logger.warning(f"Gửi Telegram thất bại lần {attempt + 1}/{max_retries}. Chờ 5s thử lại... STDOUT: {result.stdout.strip()} | STDERR: {result.stderr.strip()}")
                    time.sleep(5)
            except Exception as ex:
                last_error_details = str(ex)
                logger.warning(f"Lỗi khởi chạy subprocess lần {attempt + 1}: {ex}")
                time.sleep(5)
                
        if not success:
            raise RuntimeError(f"Không thể gửi Telegram report sau 3 lần thử (API timeout/blocked)!\nChi tiết:\n{last_error_details}")
    except Exception as e:
        err_msg = f"❌ Lỗi gửi Telegram: {e}"
        logger.error(err_msg, exc_info=True)
        raise e  # KHÔNG NUỐT LỖI NỮA! (Do not swallow exception)


def send_allocator_telegram_report(allocator_result: dict, infer_date: str = None) -> bool:
    """
    Gửi bản tin chuyên dụng độc lập cho A_Allocator 2.0 (Sprint 51 - Task 51.11).
    BUG-4 FIX: Đánh dấu telegram_sent_at cho signal a_allocator sau khi gửi thành công.
    """
    try:
        from src.strategy.a_allocator import A_Allocator
        allocator = A_Allocator(region=allocator_result.get("region", "MB"))
        report_text = allocator.format_telegram_report(allocator_result)
        
        from src.notifications.telegram_notifier import send_telegram_alert
        ok = send_telegram_alert(report_text)

        # BUG-4 FIX: Lock telegram_sent_at cho signal a_allocator sau khi gửi OK
        if ok and infer_date:
            try:
                from src.data.database import SessionLocal, ModelSignal
                from datetime import datetime as _dt_now
                _db_lock = SessionLocal()
                try:
                    _target = _db_lock.query(ModelSignal).filter(
                        ModelSignal.date == infer_date,
                        ModelSignal.region == "MB",
                        ModelSignal.model_name == "a_allocator",
                        ModelSignal.telegram_sent_at == None  # noqa: E711
                    ).first()
                    if _target:
                        _target.telegram_sent_at = _dt_now.utcnow()
                        _db_lock.commit()
                        logger.info(f"🔒 [LOCK] Đã đánh dấu telegram_sent_at cho a_allocator ngày {infer_date}.")
                finally:
                    _db_lock.close()
            except Exception as _lock_err:
                logger.warning(f"⚠️ [LOCK][a_allocator] Không đánh dấu được: {_lock_err} — bỏ qua.")
        return ok
    except Exception as e:
        import logging
        logging.getLogger("Notifications").error(f"[A_ALLOCATOR TELEGRAM ERROR] {e}")
        return False

