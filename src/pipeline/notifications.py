
def send_telegram_message(message: str):
    """Helper gửi cảnh báo Telegram đơn lẻ (cho Auditor và các script giám sát)."""
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        return send_telegram_alert(message)
    except Exception as e:
        logger.warning(f"Không gửi được Telegram alert: {e}")
        return False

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


def format_l1_gate_summary(record: dict) -> str:
    """Format Sprint 60 L1 gate metadata concisely for Telegram & API telemetry (Định dạng tóm tắt cổng L1)."""
    if not isinstance(record, dict) or not record:
        return ""
    reason = str(record.get("l1_gate_reason") or record.get("reason") or "OK")
    fam = str(record.get("model_family") or "xgb_binary")
    sch = str(record.get("schema_profile") or record.get("feature_schema_version") or "v2.7")
    er = str(record.get("element_router_mode") or "off")
    return f"Gate={reason} | Family={fam} | Schema={sch} | Router={er}"


def send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations=None, drawdown_warnings=None, force=False):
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
        m4_top2_nums = []
        m1_top3_nums = []
        m1_match3_nums = []
        m1_cb2_pairs = []
        m2_cb2_pairs = []
        m3_cb2_pairs = []
        allocator_nums = []
        m8_consensus_nums = []
        portfolio_signals = {}  # Lưu trữ signals của PF_MB_x7, PF_MB_x2, PF_MB_pa3
        
        # Đếm số lượng Swarm Champions đang active qua SSoT ModelRegistry (loại trừ quarantined & fail audit)
        # (Count active Swarm Champions via ModelRegistry SSoT, excluding quarantined/failed models)
        import itertools
        ACTIVE_STREAMS = ("m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2", "m4_top2")
        swarm_active = 0
        try:
            from src.mlops.model_registry import ModelRegistry
            _reg_notif = ModelRegistry()
            for st in ACTIVE_STREAMS:
                if _reg_notif.get_best_model_path(st):
                    swarm_active += 1
        except Exception as _sw_err:
            logger.warning(f"Lỗi đếm Swarm Active qua ModelRegistry: {_sw_err}")
        swarm_total = len(ACTIVE_STREAMS)
        
        passed_models = []
        try:
            # Query tất cả signals hôm nay
            signals = db.query(ModelSignal).filter_by(date=infer_date).all()
            for s in signals:
                try:
                    if s.model_name.startswith("PF_") or s.model_name.startswith("pa_"):
                        try:
                            raw_p = json.loads(s.predicted_numbers)
                            portfolio_signals[s.model_name] = {
                                "status": s.status,
                                "conf": s.confidence_score,
                                "reason": raw_p.get("reason", "") if isinstance(raw_p, dict) else "",
                                "targets": raw_p.get("targets", {}) if isinstance(raw_p, dict) else {}
                            }
                        except Exception:
                            portfolio_signals[s.model_name] = {"status": s.status, "reason": "", "targets": {}}
                        continue

                    if s.status == "NO_TRADE":
                        p_str = f"{s.model_name} (Conf: {s.confidence_score*100:.1f}%)"
                        if p_str not in passed_models:
                            passed_models.append(p_str)
                        continue
                        
                    nums = json.loads(s.predicted_numbers)
                    if isinstance(nums, list) and len(nums) > 0 and isinstance(nums[0], dict) and 'numbers' in nums[0]:
                        nums = nums[0]['numbers']
                    elif isinstance(nums, dict):
                        nums = list(nums.keys())
                    
                    if not nums:
                        p_str = f"{s.model_name} (Conf: {s.confidence_score*100:.1f}%)"
                        if p_str not in passed_models:
                            passed_models.append(p_str)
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
                    elif name_clean in ["m4_top2", "m4_top_2"]: m4_top2_nums = nums_str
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
            return None

        def _fmt_portfolio_summary(pid: str, label: str) -> str:
            info = portfolio_signals.get(pid)
            if not info:
                return f"   • {label}: ⏳ Chưa phát tín hiệu"
            if info.get("status") == "NO_TRADE":
                r_txt = info.get("reason") or "LOW_CONVICTION"
                return f"   • {label}: 🛡️ Pass (NO_TRADE: {r_txt})"
            targets = info.get("targets", {})
            parts = []

            # Match2
            m2_orders = targets.get("match2", {}).get("orders", [])
            if m2_orders:
                nums_hd = []
                for o in m2_orders:
                    num = o.get("number") or o.get("selection")
                    hd = o.get("contracts", 1)
                    nums_hd.append(f"{num} ({hd} HĐ)")
                parts.append(f"Match2: {', '.join(nums_hd)}")

            # Top2
            t2_orders = targets.get("top2", {}).get("orders", [])
            if t2_orders:
                t2_items = []
                for o in t2_orders:
                    num = o.get("number") or o.get("selection")
                    cost = int(o.get("cost_vnd", 0))
                    t2_items.append(f"{num} ({cost//1000}k)" if cost >= 1000 else f"{num}")
                if t2_items:
                    parts.append(f"Top2: {', '.join(t2_items)}")

            # Combo2
            cb2_orders = targets.get("cb2", {}).get("orders", [])
            if cb2_orders:
                cb_items = []
                for o in cb2_orders:
                    combo = o.get("combo", [])
                    cost = int(o.get("cost_vnd", 0))
                    cb_items.append(f"[{'-'.join(combo)}] ({cost//1000}k)" if cost >= 1000 else f"[{'-'.join(combo)}]")
                if cb_items:
                    parts.append(f"Combo2: {', '.join(cb_items)}")

            if not parts:
                return f"   • {label}: 🛡️ Pass (0 mục tiêu phân bổ)"
            return f"   • {label}: {' | '.join(parts)}"

        # Đọc graduated_throttle, payout_mode và primary_vehicle cho header báo cáo (T-59-18)
        payout_mode = os.environ.get("DINHSO_PAYOUT_MODE", "").strip().lower() or "offline"
        primary_vehicle = "PF_MB_pa3"
        try:
            import yaml
            evo_cfg_path = "config/evolution_engine.yaml"
            if os.path.exists(evo_cfg_path):
                with open(evo_cfg_path, "r", encoding="utf-8") as _ef:
                    _evo_cfg = yaml.safe_load(_ef) or {}
                if not os.environ.get("DINHSO_PAYOUT_MODE"):
                    _raw_pm = str(_evo_cfg.get("payout_mode", "offline")).strip().lower()
                    if _raw_pm in ("offline", "online"):
                        payout_mode = _raw_pm
                primary_vehicle = str((_evo_cfg.get("portfolio_execution") or {}).get("primary_vehicle", "PF_MB_pa3") or "PF_MB_pa3")
        except Exception:
            pass

        from src.strategy.m1_match2_drift_sentinel import resolve_stream_throttle

        graduated_throttle = {"level": "GREEN", "multiplier": 1.0, "reason": ""}
        for _t_path in ("cache/m1_match2_drift_report.json", "cache/regime_state_latest.json"):
            if os.path.exists(_t_path):
                try:
                    with open(_t_path, "r", encoding="utf-8") as _tf:
                        _tdata = json.load(_tf) or {}
                    _resolved_gt = resolve_stream_throttle(_tdata, primary_vehicle=primary_vehicle)
                    if _resolved_gt:
                        graduated_throttle = _resolved_gt
                        break
                except Exception:
                    pass

        throttle_level = str(graduated_throttle.get("level", "GREEN")).upper()
        if throttle_level == "RED":
            throttle_status_str = "🔴 0x (SHADOW)"
        elif throttle_level == "YELLOW":
            throttle_status_str = "🟡 0.5x"
        else:
            throttle_status_str = "🟢 1.0x"
        payout_label = "OFFLINE 23/80" if payout_mode == "offline" else "ONLINE"

        no_trade_reasons = []
        if throttle_level == "RED":
            no_trade_reasons.append("DRIFT_RED")
        b3_tripped = False
        if os.path.exists("cache/system_state.json"):
            try:
                with open("cache/system_state.json", "r", encoding="utf-8") as _sf:
                    _sys_st = json.load(_sf) or {}
                if (_sys_st.get("b3") or {}).get("status", "ACTIVE") != "ACTIVE":
                    b3_tripped = True
            except Exception:
                pass
        for _p_info in portfolio_signals.values():
            _pr = str(_p_info.get("reason") or "").upper()
            if "KILL_SWITCH" in _pr or "CIRCUIT" in _pr:
                b3_tripped = True
            elif "DRIFT" in _pr and "DRIFT_RED" not in no_trade_reasons:
                no_trade_reasons.append("DRIFT_RED")
        # Only genuine B3 Circuit Breaker triggers CIRCUIT_BREAKER banner, never Kelly drawdown warnings
        # (Chỉ cầu dao tổng B3 TRIPPED mới bật nhãn CIRCUIT_BREAKER, không dùng cảnh báo Kelly)
        if b3_tripped:
            no_trade_reasons.append("CIRCUIT_BREAKER")
        has_active_primary = portfolio_signals.get(primary_vehicle, {}).get("status") == "PENDING"
        has_held_out = bool(passed_models) or any(
            info.get("status") == "NO_TRADE" for info in portfolio_signals.values()
        )
        _l1_summaries = []
        if os.path.exists("cache/today_confidence_status.json"):
            try:
                with open("cache/today_confidence_status.json", "r", encoding="utf-8") as _cf:
                    _tc = json.load(_cf) or {}
                for _mk, _mv in _tc.items():
                    if isinstance(_mv, dict) and _mv.get("status") == "PASS":
                        _l1_summaries.append(f"{_mk}: {format_l1_gate_summary(_mv)}")
                        _mr = str(_mv.get("l1_gate_reason") or _mv.get("reason") or "").strip()
                        if _mr and _mr not in no_trade_reasons:
                            no_trade_reasons.append(_mr)
            except Exception:
                pass
        if has_held_out and not any(r in no_trade_reasons for r in ("LOW_CONVICTION", "LOW_GAP_CONVICTION", "REGIME_ENTROPY_GATE", "REGIME_SHIFT_GATE", "ELEMENT_ROUTER_MISMATCH")):
            no_trade_reasons.append("LOW_CONVICTION")
        l1_detail_line = ("\n   " + "\n   ".join(_l1_summaries[:3])) if _l1_summaries else ""
        suppress_no_trade_banner = has_active_primary and not b3_tripped and throttle_level != "RED"
        no_trade_line = (
            f"\n🛑 NO_TRADE: {' / '.join(no_trade_reasons)}{l1_detail_line}"
            if (not suppress_no_trade_banner) and (has_held_out or throttle_level == "RED") and no_trade_reasons
            else ""
        )

        pa_section = f"""🏛️ PORTFOLIO ALLOCATORS (PA):
{_fmt_portfolio_summary('PF_MB_x7', 'PA X7 Multi-Vote')}
{_fmt_portfolio_summary('PF_MB_x2', 'PA X2 Triple Brain')}
{_fmt_portfolio_summary('PF_MB_pa3', 'PA3 Benchmark')}
"""

        top_pick_display = f"{top_consensus} ({top_conf:.1f}%)" if top_consensus != "N/A" else "N/A"

        match2_items = []
        for label, nums, mod in [("M1", m1_match2_nums, 'm1_match2'), ("M2", m2_match2_nums, 'm2_match2'), ("M3", m3_match2_nums, 'm3_match2')]:
            val = _fmt_stream(nums, mod)
            if val is not None:
                match2_items.append(f"   • {label}: {val}")
        match2_block = "\n" + "\n".join(match2_items) if match2_items else "\n   • Đang cập nhật"

        m4_label = "M4 (Sniper)"
        try:
            from src.mlops.model_registry import ModelRegistry

            _reg = ModelRegistry()
            _m4_path = _reg.get_best_model_path("m4_top2") if hasattr(_reg, "get_best_model_path") else None
            _th_m4_file = None
            if _m4_path and os.path.exists(_m4_path):
                _cand_th = os.path.splitext(_m4_path)[0] + "_threshold.json"
                if os.path.exists(_cand_th):
                    _th_m4_file = _cand_th
            if not _th_m4_file:
                import glob as _glob_m4
                _m4_ths = sorted(_glob_m4.glob("models_champion/*m4_top2*_threshold.json"), key=os.path.getmtime, reverse=True)
                if _m4_ths:
                    _th_m4_file = _m4_ths[0]
            if _th_m4_file and os.path.exists(_th_m4_file):
                with open(_th_m4_file, "r", encoding="utf-8") as f:
                    th_m4 = json.load(f)
                    if th_m4.get("mode") == "SHADOW":
                        m4_label = "M4 (Sniper - Shadow)"
        except Exception:
            pass

        top2_items = []
        for label, nums, mod in [("M1", m1_top2_nums, 'm1_top2'), ("M2", m2_top2_nums, 'm2_top2'), ("M3", m3_top2_nums, 'm3_top2'), (m4_label, m4_top2_nums, 'm4_top2')]:
            val = _fmt_stream(nums, mod)
            if val is not None:
                top2_items.append(f"   • {label}: {val}")
        top2_block = "\n" + "\n".join(top2_items) if top2_items else "\n   • Đang cập nhật"

        top3_items = []
        for label, nums, mod in [("M1", m1_top3_nums, 'm1_top3')]:
            val = _fmt_stream(nums, mod)
            if val is not None:
                top3_items.append(f"   • {label}: {val}")
        top3_block = f"\n\n🎲 TOP 3 (3D POOL):\n" + "\n".join(top3_items) if top3_items else ""

        report = f"""📊 DESTINY-QUANT DAILY REPORT
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: {infer_date}
⚙️ Chế độ giá: {payout_label} | Throttle: {throttle_status_str} | Chính: {primary_vehicle}{no_trade_line}
🎯 Top Pick (A_Allocator): {top_pick_display}
💰 Kelly Sizing: {kelly_text}
⚠️ Drawdown: {drawdown_text}
━━━━━━━━━━━━━━━━━━━━━━━━
🐝 Swarm Active: {swarm_active}/{swarm_total} Champions
{passed_section}
{pa_section}
🔥 COMBO 2 (PAIR TRADING):{cb2_display}

📈 MATCH 2 (2D DENSITY):{match2_block}

💎 TOP 2 (TAIL 2D):{top2_block}{top3_block}
"""




        
        logger.debug("Đã build xong report text. Bắt đầu quy trình Freeze-Before-Send và Outbox...")

        # AC-07: Freeze-Before-Send & Transactional Outbox (P0 Fix: Nguyên tử trong 1 transaction)
        import uuid
        import time
        from src.mlops.live_publication import LivePublicationRepository
        repo = LivePublicationRepository()
        commit_id = f"commit_tg_{infer_date}_{uuid.uuid4().hex[:8]}"

        # 1. Thu thập danh sách luồng có mặt trong ngày để freeze
        active_streams_to_freeze = set()
        for s in signals:
            if s.model_name:
                active_streams_to_freeze.add(s.model_name)
        active_streams_to_freeze.add("all")

        # Nếu có force unfreeze (ví dụ admin cập nhật Champion trong ngày)
        if force:
            try:
                from src.data.database import SignalDayFreeze
                _s_force = repo._get_session()
                try:
                    _s_force.query(SignalDayFreeze).filter_by(date=infer_date).delete()
                    _s_force.commit()
                    logger.info(f"🔓 [FORCE UNFREEZE] Đã mở khóa SignalDayFreeze ngày {infer_date} để cập nhật bản tin.")
                except Exception as _fe_clean:
                    _s_force.rollback()
                    logger.warning(f"Không thể unfreeze ngày {infer_date}: {_fe_clean}")
                finally:
                    _s_force.close()
            except Exception as _fe_imp:
                logger.warning(f"Lỗi import SignalDayFreeze: {_fe_imp}")

        # 2. Thực thi Freeze Day và Enqueue Outbox trong CÙNG MỘT TRANSACTION duy nhất (Fail-Closed)
        try:
            fe_res = repo.freeze_day_and_enqueue(
                streams=list(active_streams_to_freeze),
                date=infer_date,
                commit_id=commit_id,
                payload_snapshot={"report": report, "date": infer_date},
                outbox_payload={"report": report, "date": infer_date},
                region="MB",
                frozen_by="TELEGRAM_OUTBOX",
            )
            outbox_id = fe_res["outbox_id"]
            if repo.mark_outbox_sending(outbox_id) is not True:
                raise RuntimeError(f"Could not persist Telegram outbox SENDING state: {outbox_id}")
        except Exception as fe:
            logger.critical(
                f"🚨 [FAIL-CLOSED] Freeze & Enqueue thất bại cho ngày {infer_date}: {fe}. "
                f"DỪNG GỬI TELEGRAM NGAY LẬP TỨC để bảo vệ tính bất biến!"
            )
            return

        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        tmp_dir = os.path.join(project_root, ".abi_cache", "tmp")
        msg_file = os.path.join(tmp_dir, "telegram_msg.txt")
        
        os.makedirs(tmp_dir, exist_ok=True)
        with open(msg_file, "w", encoding="utf-8") as f:
            f.write(report)
            
        max_retries = 3
        success = False
        last_error_details = ""
        for attempt in range(max_retries):
            try:
                result = subprocess.run([sys.executable, "-c", 
                    f"import sys\nsys.stdout.reconfigure(encoding='utf-8')\nsys.path.append('{project_root.replace(chr(92), '/')}'); "
                    "\nfrom src.notifications.telegram_notifier import send_telegram_alert"
                    f"\nmsg = open(r'{msg_file}', encoding='utf-8').read()"
                    "\nif not send_telegram_alert(msg, purpose='TRADE'): sys.exit(1)"
                ], capture_output=True, text=True, encoding='utf-8')
                
                if result.returncode == 0:
                    success = True
                    logger.info("✅ Đã gửi Telegram report!")
                    repo.mark_outbox_sent(outbox_id)

                    # OPTION-B: Đánh dấu telegram_sent_at = NOW() cho toàn bộ signal ngày infer_date
                    # Đây là LOCK cứng — post_promote_hook sẽ biết "đã chốt" và không gửi lại
                    try:
                        from src.data.database import SessionLocal, ModelSignal
                        from datetime import datetime as _dt_now
                        _db_mark = SessionLocal()
                        try:
                            _now = _dt_now.utcnow()
                            _lock_q = _db_mark.query(ModelSignal).filter(
                                ModelSignal.date == infer_date,
                                ModelSignal.region == "MB",
                            )
                            if not force:
                                _lock_q = _lock_q.filter(ModelSignal.telegram_sent_at == None)  # noqa: E711
                            _updated = _lock_q.all()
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
            repo.mark_outbox_failed(outbox_id, error_message=last_error_details, force_failed=True)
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
        import uuid
        from src.strategy.a_allocator import A_Allocator
        from src.mlops.live_publication import LivePublicationRepository
        repo = LivePublicationRepository()

        target_date = infer_date or allocator_result.get("date") or "UNKNOWN_DATE"
        alloc_commit_id = f"commit_alloc_{target_date}_{uuid.uuid4().hex[:8]}"

        allocator = A_Allocator(region=allocator_result.get("region", "MB"))
        report_text = allocator.format_telegram_report(allocator_result)
        
        # AC-07: Atomic Fail-Closed Freeze & Enqueue trong CÙNG MỘT TRANSACTION
        try:
            out_rec = repo.freeze_day_and_enqueue(
                streams=["a_allocator", "all"],
                date=target_date,
                commit_id=alloc_commit_id,
                payload_snapshot=allocator_result,
                outbox_payload={"report": report_text, "date": target_date},
                frozen_by="ALLOCATOR_TELEGRAM_OUTBOX",
            )
        except Exception as fe:
            logger.critical(f"🚨 [ATOMIC_FREEZE_FAIL][a_allocator] Freeze/Enqueue thất bại: {fe}. Dừng gửi ngay lập tức.")
            return False

        if not isinstance(out_rec, dict) or not out_rec.get("outbox_id"):
            logger.critical("[ATOMIC_FREEZE_INVALID_RESULT][a_allocator] Freeze/enqueue has no outbox_id.")
            return False
        outbox_id = out_rec["outbox_id"]
        if repo.mark_outbox_sending(outbox_id) is not True:
            logger.critical("[OUTBOX_STATE_FAIL][a_allocator] Could not persist SENDING state; refusing transport send.")
            return False

        from src.notifications.telegram_notifier import send_telegram_alert
        import time

        ok = False
        last_error_details = "send_telegram_alert returned False"
        for attempt in range(1, 4):
            try:
                ok = send_telegram_alert(report_text, purpose="TRADE")
                if ok:
                    break
            except Exception as _send_err:
                last_error_details = str(_send_err)
                logger.warning(f"⚠️ [A_ALLOCATOR TELEGRAM RETRY] Lần {attempt} thất bại: {_send_err}")
            time.sleep(0.5)

        if ok:
            repo.mark_outbox_sent(outbox_id)
            # BUG-4 FIX: Lock telegram_sent_at cho signal a_allocator sau khi gửi OK
            if target_date:
                try:
                    from src.data.database import SessionLocal, ModelSignal
                    from datetime import datetime as _dt_now
                    _db_lock = SessionLocal()
                    try:
                        _target = _db_lock.query(ModelSignal).filter(
                            ModelSignal.date == target_date,
                            ModelSignal.region == "MB",
                            ModelSignal.model_name == "a_allocator",
                            ModelSignal.telegram_sent_at == None  # noqa: E711
                        ).first()
                        if _target:
                            _target.telegram_sent_at = _dt_now.utcnow()
                            _db_lock.commit()
                            logger.info(f"🔒 [LOCK] Đã đánh dấu telegram_sent_at cho a_allocator ngày {target_date}.")
                    finally:
                        _db_lock.close()
                except Exception as _lock_err:
                    logger.warning(f"⚠️ [LOCK][a_allocator] Không đánh dấu được: {_lock_err} — bỏ qua.")
        else:
            repo.mark_outbox_failed(outbox_id, error_message=last_error_details, force_failed=True)

        return ok
    except Exception as e:
        import logging
        logging.getLogger("Notifications").error(f"[A_ALLOCATOR TELEGRAM ERROR] {e}")
        return False

