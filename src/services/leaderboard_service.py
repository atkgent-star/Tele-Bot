import os
import json
import logging
import re
import time
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Set, Tuple

from src.utils.stream_parser import extract_stream_key, split_module_and_stream, is_combo_stream, is_3d_stream
from src.mlops.model_registry import ModelRegistry, is_model_audit_safe, resolve_sandbox_pnl

logger = logging.getLogger(__name__)

INITIAL_BANKROLL_VND = 10_000_000.0  # 10M VNĐ chuẩn từ gene_schema
VN_TZ = timezone(timedelta(hours=7))


class LeaderboardService:
    def __init__(self,
                 holdout_path: str = "cache/holdout_results.json",
                 trade_champions_path: str = "config/trade_champions.json",
                 payout_config_path: str = "payout_config.json",
                 cache_ttl_sec: float = 60.0):
        self.holdout_path = holdout_path
        self.trade_champions_path = trade_champions_path
        self.payout_config_path = payout_config_path
        self.registry = ModelRegistry()
        self._cache: Dict[bool, Tuple[float, Dict[str, Any]]] = {}
        self._cache_ttl_sec = cache_ttl_sec

    def _load_json_file(self, path: str) -> Optional[Dict[str, Any]]:
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"[LeaderboardService] Lỗi đọc file {path}: {e}")
            return None

    def _get_quarantined_and_selected(self) -> Tuple[Set[str], Set[str]]:
        cfg = self._load_json_file(self.trade_champions_path) or {}
        quarantined = set()
        for q in cfg.get("quarantined", []):
            if isinstance(q, dict):
                m = q.get("model", "")
                if m:
                    quarantined.add(m)
            elif isinstance(q, str):
                quarantined.add(q)

        selected = set(cfg.get("selected_models", []))
        return quarantined, selected

    def _resolve_payout_multiplier(self, stream_key: str, region: str = "MB", mode: str = "offline") -> Tuple[float, str]:
        """Tính toán tỷ lệ payout multiplier và trả kèm mode (OFFLINE vs ONLINE).
        Ném ValueError có kiểm soát nếu thiếu cấu hình hoặc cost <= 0.
        """
        mode_clean = (mode or "offline").lower()
        if mode_clean not in ("offline", "online"):
            raise ValueError(f"Chế độ payout không hợp lệ: '{mode}'. Chỉ hỗ trợ 'offline' hoặc 'online'.")
        
        p_cfg = self._load_json_file(self.payout_config_path)
        if not p_cfg or mode_clean not in p_cfg:
            raise ValueError(f"Thiếu cấu hình payout cho mode '{mode_clean}' trong {self.payout_config_path}")
        
        mode_data = p_cfg.get(mode_clean, {}).get(region, {})
        if not mode_data:
            raise ValueError(f"Thiếu cấu hình payout cho region '{region}' trong mode '{mode_clean}'")
        
        _, stream_type = split_module_and_stream(stream_key)
        st = stream_type.lower()
        
        if "top2" in st:
            cost = float(mode_data.get("top2_cost", 10.0))
            payout = float(mode_data.get("top2_payout", 700.0 if mode_clean == "offline" else 990.0))
        elif "top3" in st:
            cost = float(mode_data.get("top3_cost", 10.0))
            payout = float(mode_data.get("top3_payout", 4000.0 if mode_clean == "offline" else 9700.0))
        elif "match2" in st:
            cost = float(mode_data.get("match2_cost", 115.0 if mode_clean == "offline" else 135.0))
            payout = float(mode_data.get("match2_payout", 400.0 if mode_clean == "offline" else 495.0))
        elif "match3" in st:
            cost = float(mode_data.get("match3_cost", 115.0))
            payout = float(mode_data.get("match3_payout", 2000.0 if mode_clean == "offline" else 4850.0))
        elif "combo3" in st or "cb3" in st:
            cost = float(mode_data.get("combo3_cost", 50.0))
            payout = float(mode_data.get("combo3_payout", 2000.0 if mode_clean == "offline" else 3700.0))
        elif "combo2" in st or "cb2" in st:
            cost = float(mode_data.get("combo2_cost", 50.0))
            payout = float(mode_data.get("combo2_payout", 500.0 if mode_clean == "offline" else 850.0))
        else:
            cost = 1.0
            payout = 1.0
        
        if cost <= 0:
            raise ValueError(f"Chi phí (cost) cho stream '{stream_key}' phải lớn hơn 0, nhận được: {cost}")
        
        return round(payout / cost, 2), mode_clean.upper()

    def _resolve_pnl(self, champ: Dict[str, Any]) -> Tuple[float, Optional[float], float, str]:
        """
        Giải quyết PnL phân tách rõ ràng:
        - Giữ nguyên net_pnl Holdout từ report.
        - Trích xuất sandbox_pnl ở field riêng.
        - pnl_vnd và pnl_basis phản ánh đúng cơ sở dữ liệu hiển thị (SANDBOX_90D vs HOLDOUT_10Y).
        Returns:
            (holdout_net_pnl, sandbox_pnl, pnl_vnd, pnl_basis)
        """
        c_name = champ.get("name", "")
        
        # 1. Holdout Net PnL (từ report holdout, bảo toàn nguyên vẹn)
        raw_holdout = champ.get("net_pnl")
        if raw_holdout is None:
            raw_holdout = champ.get("wfo_holdout_pnl")
        try:
            holdout_net_pnl = float(raw_holdout) if raw_holdout is not None else 0.0
        except (ValueError, TypeError):
            holdout_net_pnl = 0.0

        # 2. Audit Sandbox PnL
        s_pnl = resolve_sandbox_pnl(c_name)
        if s_pnl is None and isinstance(champ.get("audit"), dict):
            s_pnl = champ["audit"].get("audited_pnl")
        try:
            sandbox_pnl = float(s_pnl) if s_pnl is not None else None
        except (ValueError, TypeError):
            sandbox_pnl = None

        # 3. Phân định pnl_vnd và pnl_basis
        if sandbox_pnl is not None:
            pnl_vnd = sandbox_pnl
            pnl_basis = "SANDBOX_90D"
        elif raw_holdout is not None:
            pnl_vnd = holdout_net_pnl
            pnl_basis = "HOLDOUT_10Y"
        elif champ.get("vault_6m_pnl") is not None:
            try:
                pnl_vnd = float(champ["vault_6m_pnl"])
                pnl_basis = "VAULT_6M"
            except (ValueError, TypeError):
                pnl_vnd = 0.0
                pnl_basis = "DEFAULT"
        else:
            pnl_vnd = 0.0
            pnl_basis = "DEFAULT"

        return holdout_net_pnl, sandbox_pnl, pnl_vnd, pnl_basis

    def _clean_model_basename(self, filename_or_name: str) -> str:
        base = os.path.basename(filename_or_name)
        for ext in [".json", ".pkl", "_threshold.json", "_audit.json"]:
            if base.endswith(ext):
                base = base[:-len(ext)]
        return base

    def get_leaderboard_data(self, include_reserve: bool = False, force_refresh: bool = False, payout_mode: str = "offline") -> Dict[str, Any]:
        """Lấy toàn bộ dữ liệu Leaderboard theo hợp đồng đã làm cứng (Hardened Contract)."""
        now_ts = time.time()
        today_str = datetime.now(VN_TZ).strftime("%Y-%m-%d")
        try:
            from src.pipeline.feature_building import _resolve_target_date
            target_date = _resolve_target_date()
        except Exception:
            target_date = today_str
        cache_key = (include_reserve, today_str, target_date, (payout_mode or "offline").lower())

        if not force_refresh and cache_key in self._cache:
            cache_ts, cache_data = self._cache[cache_key]
            # Vô hiệu hóa cache nếu đã bước sang ngày mới, quá TTL hoặc đổi target_date
            if (now_ts - cache_ts < self._cache_ttl_sec) and (cache_data.get("today_date") == today_str) and (cache_data.get("target_date") == target_date):
                return cache_data

        holdout_raw = self._load_json_file(self.holdout_path)
        if not holdout_raw:
            return {
                "success": False,
                "message": "Chưa có dữ liệu Holdout. Hãy chạy: python src/scripts/report_mlops_v2_top10.py",
                "champions": []
            }

        # 1. Thu thập danh sách phẳng từ holdout
        raw_champs = []
        if isinstance(holdout_raw.get("champions"), list) and holdout_raw["champions"]:
            raw_champs.extend(holdout_raw["champions"])
        elif isinstance(holdout_raw.get("champions_by_stream"), dict):
            for stream_list in holdout_raw["champions_by_stream"].values():
                raw_champs.extend(stream_list)

        quarantined_names, selected_models = self._get_quarantined_and_selected()

        # 2. Xác định Active Champion chính quy theo ModelRegistry (SSoT) cho từng stream
        # Duyệt qua các stream chuẩn cần thi đấu
        all_candidate_streams = set(selected_models) if selected_models else {
            "m1_match2", "m2_match2", "m3_match2",
            "m1_combo2", "m2_combo2", "m3_combo2",
            "m1_combo3", "m2_combo3", "m3_combo3",
            "m4_top2", "m1_top2", "m2_top2", "m3_top2",
            "m1_top3", "m2_top3", "m3_top3",
            "a_allocator", "m8_consensus"
        }

        registry_active_paths = {}  # stream_key -> selected_file_path
        registry_active_names = {}  # stream_key -> clean_model_name

        for s_key in all_candidate_streams:
            if s_key == "a_allocator":
                # Allocator selection
                alloc_cands = [c for c in raw_champs if "allocator" in c.get("name", "").lower()]
                if alloc_cands:
                    # Ưu tiên theo oos_win_rate hoặc sandbox pnl
                    alloc_cands.sort(
                        key=lambda c: ((c.get("threshold_meta") or {}).get("oos_win_rate") or c.get("win_rate") or 0.0),
                        reverse=True
                    )
                    best_alloc = alloc_cands[0]
                    registry_active_names[s_key] = self._clean_model_basename(best_alloc.get("name", ""))
            elif s_key == "m8_consensus":
                # Consensus selection
                cons_cands = [c for c in raw_champs if "consensus" in c.get("name", "").lower()]
                if cons_cands:
                    registry_active_names[s_key] = self._clean_model_basename(cons_cands[0].get("name", ""))
            else:
                mod, st = split_module_and_stream(s_key)
                selected_path = self.registry.select_champion_path(mod, st, allow_shadow=False, quarantined_models=quarantined_names)
                if selected_path:
                    registry_active_paths[s_key] = selected_path
                    registry_active_names[s_key] = self._clean_model_basename(selected_path)

        # 3. Chuẩn hóa từng model
        processed_list = []
        seen_names = set()

        for c in raw_champs:
            name = c.get("name", "")
            if not name or name in seen_names:
                continue
            seen_names.add(name)

            clean_name = self._clean_model_basename(name)
            s_key = extract_stream_key(name, c.get("threshold_meta"))
            is_quarantined = (name in quarantined_names or clean_name in quarantined_names)

            # Xác định cờ Active Champion:
            # - Phải không bị quarantine
            # - Stream phải nằm trong selected_models (nếu có cấu hình)
            # - Tên phải khớp chính xác với Champion mà ModelRegistry chọn
            active_target_name = registry_active_names.get(s_key)
            is_active_for_stream = False
            if not is_quarantined and active_target_name:
                if clean_name == active_target_name or name == active_target_name:
                    is_active_for_stream = True

            # Gắn metadata
            c["stream_key"] = s_key
            c["is_active_stream_champion"] = is_active_for_stream
            c["lifecycle_state"] = "QUARANTINED" if is_quarantined else ("ACTIVE" if is_active_for_stream else "RESERVE")

            # Chuẩn hóa PnL: bảo toàn net_pnl Holdout, tách sandbox_pnl, pnl_vnd theo pnl_basis
            holdout_net_pnl, sandbox_pnl, pnl_val, pnl_basis = self._resolve_pnl(c)
            c["net_pnl"] = holdout_net_pnl
            c["wfo_holdout_pnl"] = holdout_net_pnl
            c["sandbox_pnl"] = sandbox_pnl
            c["pnl_vnd"] = pnl_val
            c["pnl_basis"] = pnl_basis

            # Chuẩn hóa Win Rate
            wr = c.get("win_rate") or (c.get("threshold_meta") or {}).get("oos_win_rate") or 0.0
            c["win_rate"] = float(wr)
            c["win_rate_ratio"] = round(float(wr) / 100.0, 4)

            # Chuẩn hóa Drawdown & Vốn 10M
            dd_vnd = float(c.get("max_drawdown_vnd") or c.get("max_drawdown") or 0.0)
            c["max_drawdown_vnd"] = dd_vnd
            c["max_dd_vnd"] = dd_vnd
            c["bankroll_base_vnd"] = INITIAL_BANKROLL_VND
            c["max_drawdown_pct"] = round((dd_vnd / INITIAL_BANKROLL_VND) * 100.0, 2)

            # Chuẩn hóa Payout Multiplier và Mode
            mult, p_mode = self._resolve_payout_multiplier(s_key, region=c.get("region", "MB"), mode=payout_mode)
            c["payout_multiplier"] = mult
            c["payout_mode"] = p_mode

            # Legacy bridges
            if not c.get("model_name"):
                c["model_name"] = name
            if not c.get("stream") or c.get("stream") == "N/A":
                c["stream"] = s_key
            if not c.get("stream_type"):
                c["stream_type"] = s_key

            processed_list.append(c)

        # 4. Gắn Tín Hiệu Dự Báo (Chỉ dành cho Active Champions và ngày hôm nay)
        active_candidates_map = {}
        for c in processed_list:
            if c["is_active_stream_champion"]:
                s_key = c["stream_key"]
                active_candidates_map[s_key] = c

        matched_db_signals = {}
        try:
            from src.data.database import SessionLocal, ModelSignal
            db = SessionLocal()
            try:
                # Batch query tín hiệu phiên mới nhất (hôm nay hoặc phiên target tiếp theo) cho các active stream
                stream_names_to_query = list(active_candidates_map.keys())
                if stream_names_to_query:
                    query_dates = list(set([today_str, target_date]))
                    rows = db.query(ModelSignal).filter(
                        ModelSignal.model_name.in_(stream_names_to_query),
                        ModelSignal.date.in_(query_dates),
                        ModelSignal.status.in_(["PENDING", "NO_TRADE"])
                    ).order_by(ModelSignal.date.desc(), ModelSignal.id.desc()).all()
                    for r in rows:
                        if r.model_name not in matched_db_signals:
                            matched_db_signals[r.model_name] = []
                        matched_db_signals[r.model_name].append(r)
            finally:
                db.close()
        except Exception as db_err:
            logger.warning(f"[LeaderboardService] Không thể query DB tín hiệu: {db_err}")

        for c in processed_list:
            if not c["is_active_stream_champion"]:
                # RESERVE HOẶC QUARANTINED: KHÓA CHẶT 100% TÍN HIỆU
                c["numbers"] = []
                if c["lifecycle_state"] == "QUARANTINED":
                    c["today_status"] = "RESERVE"
                    c["today_reason"] = "Mô hình bị cách ly (Quarantined)"
                else:
                    c["today_status"] = "RESERVE"
                    c["today_reason"] = "Mô hình dự bị (Chỉ Active Champion được phân bổ vốn hôm nay)"
                c["signal_fresh"] = False
                continue

            # ACTIVE CHAMPION: XỬ LÝ TÍN HIỆU NGÀY HÔM NAY / TARGET PHIÊN TIẾP THEO
            s_key = c["stream_key"]
            all_sigs = matched_db_signals.get(s_key, [])
            if all_sigs:
                # Ưu tiên lấy tín hiệu của ngày mới nhất (ví dụ target_date nếu đã có)
                latest_sig_date = all_sigs[0].date
                signals = [s for s in all_sigs if s.date == latest_sig_date]
            else:
                signals = []
            latest_sig = signals[0] if signals else None

            if not latest_sig:
                c["numbers"] = []
                c["today_status"] = "WAITING"
                c["today_reason"] = "Đang chờ tín hiệu phiên hôm nay"
                c["signal_fresh"] = False
            elif latest_sig.status == "NO_TRADE":
                c["numbers"] = []
                c["today_status"] = "NO_TRADE"
                c["today_reason"] = getattr(latest_sig, "reason", None) or "P_max < P_abs — Độ tin cậy chưa đủ ngưỡng khai hỏa"
                c["signal_fresh"] = True
            elif latest_sig.status == "PENDING" and latest_sig.predicted_numbers:
                c["signal_fresh"] = True
                try:
                    preds = json.loads(latest_sig.predicted_numbers)
                    is_combo = is_combo_stream(s_key)
                    is_3d = is_3d_stream(s_key)

                    if is_combo:
                        # Combo 2 hoặc Combo 3
                        combo_tickets = []
                        for sig in signals:
                            if sig.status == "PENDING" and sig.predicted_numbers:
                                try:
                                    p_data = json.loads(sig.predicted_numbers)
                                    if isinstance(p_data, list):
                                        for item in p_data:
                                            if isinstance(item, dict) and 'numbers' in item:
                                                nums_arr = [str(n).zfill(2) for n in item['numbers']]
                                                t_str = "-".join(nums_arr)
                                                if t_str not in combo_tickets:
                                                    combo_tickets.append(t_str)
                                            elif isinstance(item, (int, str)):
                                                sn = str(item).zfill(2)
                                                if sn not in combo_tickets:
                                                    combo_tickets.append(sn)
                                except Exception:
                                    pass
                        c["numbers"] = combo_tickets
                        c["today_status"] = "TRADE" if combo_tickets else "WAITING"
                        c["today_reason"] = "Đã chốt vé combo" if combo_tickets else "Đang xử lý tín hiệu"
                    else:
                        # Single numbers (top2, match2, top3, allocator)
                        pad_len = 3 if is_3d else 2
                        parsed_nums = []
                        if isinstance(preds, list) and preds:
                            if isinstance(preds[0], dict) and 'numbers' in preds[0]:
                                parsed_nums = preds[0]['numbers']
                            else:
                                parsed_nums = preds
                        elif isinstance(preds, dict):
                            parsed_nums = list(preds.keys())

                        if "allocator" in s_key:
                            c["numbers"] = [str(n) for n in parsed_nums]
                        else:
                            c["numbers"] = [str(n).zfill(pad_len) for n in parsed_nums]

                        c["today_status"] = "TRADE" if c["numbers"] else "WAITING"
                        c["today_reason"] = "Đã chốt số dự báo" if c["numbers"] else "Đang xử lý tín hiệu"
                except Exception as parse_err:
                    logger.error(f"[LeaderboardService] Lỗi parse predicted_numbers: {parse_err}")
                    c["numbers"] = []
                    c["today_status"] = "WAITING"
                    c["today_reason"] = "Lỗi định dạng tín hiệu"
                    c["signal_fresh"] = False
            else:
                c["numbers"] = []
                c["today_status"] = "WAITING"
                c["today_reason"] = "Đang chờ tín hiệu"
                c["signal_fresh"] = False

        # 5. Sắp xếp hiển thị (Canonical Rank theo PRUDEX giảm dần)
        def _sort_key(champ):
            ps = champ.get("prudex_score") or 0.0
            pnl = champ.get("net_pnl") or 0.0
            name = champ.get("name") or ""
            return (-ps, -pnl, name)

        processed_list.sort(key=_sort_key)
        for i, champ in enumerate(processed_list):
            champ["rank"] = i + 1
            champ["ranking_basis"] = "PRUDEX_DESC"

        # 6. Tính Summary
        total_models = len(processed_list)
        active_count = sum(1 for c in processed_list if c["is_active_stream_champion"])
        reserve_count = total_models - active_count
        certified_count = sum(1 for c in processed_list if (c.get("audit") or {}).get("status") == "PASS")
        quarantined_count = sum(1 for c in processed_list if c.get("lifecycle_state") == "QUARANTINED")

        # Stream summary
        streams_summary = []
        for s_key in sorted(all_candidate_streams):
            act_name = registry_active_names.get(s_key)
            reason = None
            if not act_name:
                reason = "NO_SAFE_MODEL"
            streams_summary.append({
                "stream_key": s_key,
                "active_name": act_name,
                "no_active_reason": reason
            })

        summary = {
            "total_models": total_models,
            "active_count": active_count,
            "reserve_count": reserve_count,
            "certified_count": certified_count,
            "quarantined_count": quarantined_count,
            "bankroll_base_vnd": INITIAL_BANKROLL_VND,
            "payout_mode": (payout_mode or "offline").upper(),
            "streams": streams_summary
        }

        # 7. Lọc theo include_reserve
        if not include_reserve:
            filtered_champions = [c for c in processed_list if c["is_active_stream_champion"]]
        else:
            filtered_champions = processed_list

        res_data = {
            "success": True,
            "date": holdout_raw.get("date", today_str),
            "today_date": today_str,
            "target_date": target_date,
            "timezone": "Asia/Ho_Chi_Minh",
            "payout_mode": (payout_mode or "offline").upper(),
            "summary": summary,
            "champions": filtered_champions
        }
        self._cache[cache_key] = (now_ts, res_data)
        return res_data


# Singleton instance
leaderboard_service = LeaderboardService()
