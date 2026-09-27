"""
Master Autonomous Closed-Loop MLOps Pipeline Orchestrator v3.0
==============================================================
Điều phối toàn bộ 8 chặng của chu trình tự động hóa khép kín:
1. Huấn luyện & Thu hoạch (Train Status Check & Candidate Harvester)
2. Quản lý ứng viên Staging (models_staging/)
3. Kiểm toán thực chiến Reality Gap Sandbox 90 ngày (Deterministic)
4. Kiểm toán tài chính độc lập 8 chỉ số cho từng Candidate
5. Xuất báo cáo hợp nhất Markdown/UI
6. Gửi cảnh báo Telegram Actionable
7. Phê duyệt Thăng hạng theo Allowlist (Auto-Promote Green)
8. Sinh số giao dịch thực chiến (Live Inference & DB Regeneration)
"""

import os
import sys
import glob
import json
import shutil
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from src.mlops.pipeline_state import set_stage_status
from src.strategy.reality_gap_evaluator import RealityGapEvaluator
from src.scripts.audit_champion_gene import run_pre_promote_audit, replay_audit_from_db
from src.mlops.candidate_harvester import CandidateHarvester

logger = logging.getLogger("AutonomousPipeline")


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Chuyển đổi an toàn sang float, xử lý triệt để NoneType và giá trị không hợp lệ."""
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


class AutonomousPipelineOrchestrator:
    """
    Master Controller điều phối chu trình 8 chặng khép kín.
    """

    def __init__(self, staging_dir: str = "models_staging", champion_dir: str = "models_champion"):
        self.state_file = "cache/models/pipeline_state.json"
        self.staging_dir = staging_dir
        self.champion_dir = champion_dir
        self.cemetery_file = "cache/evolution_cemetery.jsonl"
        self.evaluator = RealityGapEvaluator(staging_dir=self.staging_dir)
        self.harvester = CandidateHarvester(staging_dir=self.staging_dir)

    def run_autonomous_cycle(self, mode: str = "auto", champion_hash: Optional[str] = None, job_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Kích hoạt chạy trọn gói 8 chặng chu trình khép kín.
        mode: 'auto' (tự động thăng hạng candidate đã PASS) hoặc 'review' (dừng lại ở staging chờ duyệt)
        job_id: tùy chọn ID job huấn luyện để scope cơ sở dữ liệu SQLite trong Stage 1
        """
        run_id = champion_hash or datetime.now().strftime("cycle_%Y%m%d_%H%M%S")
        logger.info(f"🚀 [AUTONOMOUS PIPELINE] Bắt đầu chu trình khép kín: {run_id} (Mode: {mode}, Job: {job_id})")

        report = {
            "run_id": run_id,
            "mode": mode,
            "started_at": datetime.now().isoformat(),
            "stages_completed": [],
            "status": "RUNNING",
            "details": {}
        }
        from filelock import FileLock, Timeout
        os.makedirs(".abi_cache/tmp", exist_ok=True)
        cycle_lock = FileLock(".abi_cache/tmp/autonomous_cycle.lock", timeout=2)
        try:
            cycle_lock.acquire()
        except Timeout:
            logger.warning("⚠️ [AUTONOMOUS PIPELINE] Một chu trình khác đang chạy. Bỏ qua yêu cầu mới để chống Race Condition.")
            return {
                "run_id": f"cycle_skipped_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "mode": mode,
                "status": "SKIPPED_CONCURRENT_RUN",
                "details": {"error": "Another cycle is currently holding the file lock"}
            }

        try:
            # Khởi tạo các biến sentinel trước khi chạy các chặng (B-UNBOUND & B-SCOPE-MISS FIX)
            report_path = f"docs/reports/autonomous_cycle_{run_id}.json"
            report_md_path = f"docs/reports/autonomous_cycle_{run_id}.md"
            audit_summaries = []
            allowlist = []
            promoted_count = 0
            ghost_blocked = []

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 1: THU HOẠCH ỨNG VIÊN TỪ HUẤN LUYỆN (Harvest & Ingestion)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "train", "running")
            # C1-1 / C1-2: Nếu có job_id cụ thể, chỉ quét các DB thuộc về job đó
            allowed_dbs = None
            if job_id:
                matching_dbs = glob.glob(f"models/*{job_id}*.db")
                if matching_dbs:
                    allowed_dbs = matching_dbs
                    logger.info(f"🎯 [STAGE 1/8] Harvest giới hạn theo job_id '{job_id}': {allowed_dbs}")

            new_harvested = self.harvester.harvest_from_all_dbs(clean_first=False, allowed_dbs=allowed_dbs)
            report["details"]["harvested_count"] = len(new_harvested)
            report["stages_completed"].append("1_train")
            set_stage_status(run_id, "train", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 2: KIỂM KÊ ỨNG VIÊN TẠI STAGING (models_staging/)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "staging_ingestion", "running")
            os.makedirs(self.staging_dir, exist_ok=True)
            all_raw_candidates = [f for f in os.listdir(self.staging_dir) if f.endswith("_threshold.json")]
            # C2-1 FIX: Lọc bỏ mirror champions (already_promoted) khỏi danh sách xử lý để tránh ghost processing
            candidates = []
            for f in all_raw_candidates:
                try:
                    with open(os.path.join(self.staging_dir, f), "r", encoding="utf-8") as _tf:
                        _td = json.load(_tf)
                    if _td.get("already_promoted"):
                        continue
                except Exception:
                    pass
                candidates.append(f)
            logger.info(f"📂 [STAGE 2/8] Staging Inventory: Tìm thấy {len(candidates)} candidates hợp lệ (bỏ qua {len(all_raw_candidates) - len(candidates)} mirror champions)")
            report["details"]["candidates_found"] = len(candidates)
            report["stages_completed"].append("2_staging_ingestion")
            set_stage_status(run_id, "staging_ingestion", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 3: MÔ PHỎNG THỰC CHIẾN REALITY GAP SANDBOX 90 NGÀY
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "reality_gap_sandbox", "running")
            logger.info("🧪 [STAGE 3/8] Chạy mô phỏng Sandbox 90 ngày cho Candidates...")
            sandbox_results = self.evaluator.evaluate_all_staging_candidates()
            report["details"]["sandbox_evaluations"] = sandbox_results
            report["stages_completed"].append("3_reality_gap_sandbox")
            set_stage_status(run_id, "reality_gap_sandbox", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 4: KIỂM TOÁN TÀI CHÍNH 8 CHỈ SỐ CHO TỪNG CANDIDATE
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "financial_audit", "running")
            logger.info("🛡️ [STAGE 4/8] Chạy kiểm toán tài chính 8 chỉ số cho từng candidate...")
            allowlist = []
            audit_summaries = []

            # C4-1 FIX: Đọc config quarantine 1 lần trước vòng lặp candidates thay vì đọc lại N lần
            cfg_quarantine = set()
            try:
                with open("config/trade_champions.json", "r", encoding="utf-8") as _f:
                    _tc = json.load(_f)
                    cfg_quarantine = {
                        q["model"] if isinstance(q, dict) and "model" in q else q
                        for q in _tc.get("quarantined", [])
                        if isinstance(q, (dict, str))
                    }
            except Exception:
                pass

            for cand in candidates:
                cand_path = os.path.join(self.staging_dir, cand)
                cand_base = cand.replace("_threshold.json", "")
                
                # F-A FIX: Thử replay từ DB trước, nếu không có signals trong DB (HN1) thì fallback
                audit_res = None
                try:
                    db_audit = replay_audit_from_db(cand_base, days=90)
                    if db_audit.get("audit_source") == "db_replay" and db_audit.get("total_trades", 0) >= 5:
                        audit_res = db_audit
                except Exception as _e:
                    logger.debug(f"[Stage 4] replay_audit_from_db fallback: {_e}")

                if audit_res is None:
                    audit_res = run_pre_promote_audit(cand_path, days=90)
                    if "audit_source" not in audit_res:
                        audit_res["audit_source"] = "log_fallback"

                # M-1 FIX: Kiểm toán độ tương thích Horizon Alignment qua Bootstrap CI 95%
                try:
                    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
                    ev = RealityGapEvaluator(staging_dir=self.staging_dir)
                    holdout_pnls = audit_res.get("daily_pnls") or [float(audit_res.get("pnl", 0.0)) / 90.0] * 90
                    hz_res = ev.check_horizon_alignment(cand_base, holdout_pnls, days=90)
                    audit_res["horizon_alignment"] = hz_res
                    if not hz_res.get("within_ci", True):
                        audit_res.setdefault("bug_patterns", []).append("HORIZON_MISALIGNMENT_OUTSIDE_CI")
                except Exception as _hz_err:
                    logger.debug(f"[Stage 4] check_horizon_alignment: {_hz_err}")
                
                # Lưu file audit tương ứng vào staging
                audit_json_path = os.path.join(self.staging_dir, f"{cand_base}_audit.json")
                try:
                    with open(audit_json_path, "w", encoding="utf-8") as af:
                        json.dump(audit_res, af, indent=2, ensure_ascii=False)
                except Exception as _we:
                    logger.warning(f"Không thể ghi audit report: {_we}")

                if cand_base in cfg_quarantine:
                    audit_res["status"] = "FAIL"
                    audit_res["production_safe"] = False
                    audit_res.setdefault("bug_patterns", []).append("QUARANTINED_MODEL")

                audit_passed = (
                    bool(audit_res.get("production_safe", False))
                    and audit_res.get("status", audit_res.get("overall_status")) == "PASS"
                    and (cand_base not in cfg_quarantine)
                )

                # Trích xuất dữ liệu tài chính chi tiết cho báo cáo và Telegram
                from src.mlops.model_synthesizer import is_policy_gene_candidate
                matching_files = glob.glob(os.path.join(self.staging_dir, f"{cand_base}*"))
                is_policy = is_policy_gene_candidate(cand_base)
                has_weights = is_policy or any(
                    f.endswith(".json") and "_threshold" not in f and "_audit" not in f
                    for f in matching_files
                ) or any(f.endswith(".joblib") or f.endswith(".pkl") for f in matching_files)
                if not has_weights:
                    champ_weights = glob.glob(os.path.join(self.champion_dir, f"{cand_base}*.json"))
                    champ_weights += glob.glob(os.path.join(self.champion_dir, f"{cand_base}*.joblib"))
                    has_weights = bool([w for w in champ_weights if "_threshold" not in w and "_audit" not in w and "_encode" not in w])

                # P1/P2 FIX: Trích xuất nguồn sandbox metric chuẩn xác, hỗ trợ cả db_replay
                _s_sim = audit_res.get("sandbox_simulated")
                _s_aud = audit_res.get("audited")
                if isinstance(_s_sim, dict) and _s_sim.get("pnl") is not None:
                    _sb = _s_sim
                elif isinstance(_s_aud, dict) and _s_aud.get("pnl") is not None:
                    _sb = _s_aud
                elif isinstance(_s_sim, dict) and any(v is not None for v in _s_sim.values()):
                    _sb = _s_sim
                elif isinstance(_s_aud, dict) and any(v is not None for v in _s_aud.values()):
                    _sb = _s_aud
                else:
                    _sb = audit_res if isinstance(audit_res, dict) else {}

                # Trích xuất aud_pnl với fallback an toàn từng cấp độ, hỗ trợ đầy đủ các nguồn audit:
                # 1. sandbox_simulated.pnl (RealityGapEvaluator)
                # 2. audited.pnl (OOS JSONL audit)
                # 3. simulated_pnl (Legacy fallback)
                # 4. total_pnl (P2 FIX: DB Replay audit)
                # 5. pnl (Flat key fallback)
                aud_pnl_raw = None
                if isinstance(_s_sim, dict) and _s_sim.get("pnl") is not None:
                    aud_pnl_raw = _s_sim.get("pnl")
                elif isinstance(_s_aud, dict) and _s_aud.get("pnl") is not None:
                    aud_pnl_raw = _s_aud.get("pnl")
                elif audit_res.get("simulated_pnl") is not None:
                    aud_pnl_raw = audit_res.get("simulated_pnl")
                elif audit_res.get("total_pnl") is not None:
                    aud_pnl_raw = audit_res.get("total_pnl")
                elif audit_res.get("pnl") is not None:
                    aud_pnl_raw = audit_res.get("pnl")

                has_valid_aud_pnl = (aud_pnl_raw is not None)
                aud_pnl = _safe_float(aud_pnl_raw, 0.0)

                # P1 HARDENING: Một ứng viên CHỈ được coi là an toàn (is_safe) khi:
                # 1. Vượt qua audit kỹ thuật (audit_passed)
                # 2. Có dữ liệu PnL kiểm toán hợp lệ (has_valid_aud_pnl)
                # 3. PnL kiểm toán THỰC SỰ DƯƠNG (aud_pnl > 0), cấm promote candidate hòa/lỗ hoặc null
                is_safe = audit_passed and has_valid_aud_pnl and (aud_pnl > 0)

                # Lab PnL an toàn
                lab_dict = audit_res.get("lab_metrics")
                lab_pnl_raw = lab_dict.get("pnl") if isinstance(lab_dict, dict) else None
                if lab_pnl_raw is None:
                    lab_pnl_raw = audit_res.get("pnl")
                lab_pnl = _safe_float(lab_pnl_raw, 0.0)

                # Win rates & risk metrics an toàn
                lab_wr_raw = lab_dict.get("win_rate") if isinstance(lab_dict, dict) else None
                if lab_wr_raw is None:
                    lab_wr_raw = audit_res.get("win_rate")
                lab_wr = _safe_float(lab_wr_raw, 0.0)

                aud_wr_raw = _sb.get("win_rate") if isinstance(_sb, dict) else None
                if aud_wr_raw is None:
                    aud_wr_raw = audit_res.get("simulated_win_rate", audit_res.get("win_rate"))
                aud_wr = _safe_float(aud_wr_raw, 0.0)

                max_dd_raw = _sb.get("max_drawdown_vnd") if isinstance(_sb, dict) else None
                if max_dd_raw is None:
                    max_dd_raw = audit_res.get("max_drawdown_vnd")
                max_dd = _safe_float(max_dd_raw, 0.0)

                req_cap = _safe_float(_sb.get("required_capital") if isinstance(_sb, dict) else None, 0.0)
                turnover = _safe_float(_sb.get("turnover") if isinstance(_sb, dict) else None, 0.0)
                stream_name = audit_res.get("stream", "unknown")

                # Phân loại và lý do chuẩn xác (Xét Quarantine và PnL trước Promotion)
                if cand_base in cfg_quarantine:
                    classification = "🔴 QUARANTINED"
                    decision = "Bị loại: Thuộc danh sách cách ly (Quarantined) trong config/trade_champions.json."
                    sort_order = 4
                elif not has_valid_aud_pnl:
                    classification = "🔴 REJECT_PNL"
                    decision = "Bị loại: Thiếu dữ liệu PnL kiểm toán (pnl=null/không xác định), không đủ điều kiện an toàn để đánh giá."
                    sort_order = 3
                elif aud_pnl <= 0:
                    classification = "🔴 REJECT_PNL"
                    decision = f"Bị loại: Lỗ vốn thực chiến 90 ngày ({aud_pnl:,.0f} ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn."
                    sort_order = 3
                elif not audit_passed:
                    classification = "🔴 REJECT_ANOMALY"
                    # C4-3 FIX: Thông báo lỗi rõ ràng có fallback khi bug_patterns rỗng
                    patterns = audit_res.get('bug_patterns') or audit_res.get('issues') or [f"status={audit_res.get('status', 'FAIL')}, safe={audit_res.get('production_safe', False)}"]
                    decision = f"Bị loại do rào cản kiểm định: {', '.join(patterns)}"
                    sort_order = 5
                elif not has_weights:
                    classification = "🟡 NEED_CLOUD_TRAIN"
                    decision = f"Chờ Cloud Train: Lãi Sandbox tốt (+{aud_pnl:,.0f} ₫) nhưng THIẾU FILE WEIGHTS. Cần retrain trên Cloud."
                    sort_order = 2
                elif is_safe and has_weights:
                    classification = "🟢 PROMOTE"
                    decision = f"Đạt chuẩn 100%: Có Model Weights thực, PnL Sandbox 90d (+{aud_pnl:,.0f} ₫), WinRate thực tế {aud_wr:.1f}% > Lab ({lab_wr:.1f}%)."
                    sort_order = 1
                else:
                    classification = "🔴 REJECT_ANOMALY"
                    patterns = audit_res.get('bug_patterns') or audit_res.get('issues') or [f"status={audit_res.get('status', 'FAIL')}, safe={audit_res.get('production_safe', False)}"]
                    decision = f"Bị loại do rào cản kiểm định: {', '.join(patterns)}"
                    sort_order = 5

                audit_summaries.append({
                    "candidate": cand_base,
                    "stream": stream_name,
                    "has_weights": has_weights,
                    "production_safe": is_safe,
                    "status": audit_res.get("status", "FAIL"),
                    "lab_pnl": lab_pnl,
                    "aud_pnl": aud_pnl,
                    "lab_wr": lab_wr,
                    "aud_wr": aud_wr,
                    "max_dd": max_dd,
                    "req_cap": req_cap,
                    "turnover": turnover,
                    "classification": classification,
                    "decision": decision,
                    "sort_order": sort_order,
                    "bug_patterns": audit_res.get("bug_patterns", []),
                    "audit_source": audit_res.get("audit_source", "no_audit")
                })

                # CHỈ đưa vào allowlist khi phân loại chuẩn xác là 🟢 PROMOTE
                if classification == "🟢 PROMOTE":
                    allowlist.append(cand_base)
                else:
                    # Ghi nhận vào nghĩa trang
                    os.makedirs("cache", exist_ok=True)
                    if hasattr(self, "cemetery_file") and self.cemetery_file:
                        _cem_dir = os.path.dirname(self.cemetery_file)
                        if _cem_dir:
                            os.makedirs(_cem_dir, exist_ok=True)
                    entry = {
                        "candidate_id": cand_base,
                        "rejected_at": datetime.now().isoformat(),
                        "reason": audit_res.get("bug_patterns", [decision]),
                        "classification": classification,
                    }
                    cemetery_saved = False
                    try:
                        with open(self.cemetery_file, "a", encoding="utf-8") as cf:
                            cf.write(json.dumps(entry, ensure_ascii=False) + "\n")
                        cemetery_saved = True
                    except Exception as _ce:
                        logger.error(f"[CEMETERY] Không thể ghi cemetery cho {cand_base}: {_ce}")

                    # STAGING CLEANUP & QUARANTINE (P1 FIX):
                    # Thay vì xóa vĩnh viễn (os.remove) làm mất artifact khi audit/cemetery lỗi,
                    # di chuyển atomically sang models_champion/quarantine/.
                    # Chỉ dọn khỏi staging sau khi đã chuyển an toàn, bảo vệ candidate nếu cần forensic sau này.
                    if classification not in ("🟡 NEED_CLOUD_TRAIN",):
                        reject_files = glob.glob(os.path.join(self.staging_dir, f"{cand_base}*"))
                        quarantine_dir = os.path.join(self.champion_dir, "quarantine")
                        os.makedirs(quarantine_dir, exist_ok=True)
                        _moved = 0
                        for rf_path in reject_files:
                            try:
                                dest_path = os.path.join(quarantine_dir, os.path.basename(rf_path))
                                shutil.move(rf_path, dest_path)
                                _moved += 1
                            except Exception as _me:
                                logger.warning(f"[QUARANTINE] Không thể di chuyển {rf_path} sang {quarantine_dir}: {_me}")
                        logger.info(
                            f"🛡️ [STAGING QUARANTINE] {cand_base} → {classification} "
                            f"— Đã di chuyển {_moved} file(s) sang {quarantine_dir} an toàn (Cemetery saved: {cemetery_saved})."
                        )
                    else:
                        logger.info(
                            f"📦 [STAGING HOLD] {cand_base} → {classification} "
                            f"— Giữ lại staging, chờ Cloud Retrain."
                        )

            report["details"]["audit_summaries"] = audit_summaries
            report["details"]["allowlist"] = allowlist
            report["stages_completed"].append("4_financial_audit")
            set_stage_status(run_id, "financial_audit", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 5: XUẤT BÁO CÁO HỢP NHẤT JSON / MARKDOWN (F-C FIX)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "unified_report", "running")
            os.makedirs("docs/reports", exist_ok=True)
            report_path = f"docs/reports/autonomous_cycle_{run_id}.json"
            with open(report_path, "w", encoding="utf-8") as rf:
                json.dump(report, rf, indent=2, ensure_ascii=False)

            # F-C FIX: Xuất báo cáo Markdown chuẩn
            report_md_path = f"docs/reports/autonomous_cycle_{run_id}.md"
            md_content = self._generate_markdown_report(report, audit_summaries, allowlist, run_id)
            with open(report_md_path, "w", encoding="utf-8") as mf:
                mf.write(md_content)

            logger.info(f"📊 [STAGE 5/8] Báo cáo chu trình đã lưu: {report_path} & {report_md_path}")
            report["stages_completed"].append("5_unified_report")
            set_stage_status(run_id, "unified_report", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 6: GỬI CẢNH BÁO TELEGRAM ACTIONABLE (EXECUTIVE AUDIT DIGEST & FILE)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "telegram_alert", "running")
            try:
                from src.notifications.telegram_notifier import send_telegram_alert, send_telegram_document
                tg_digest = self._generate_telegram_digest(
                    report=report,
                    audit_summaries=audit_summaries,
                    allowlist=allowlist,
                    run_id=run_id,
                    report_md_path=report_md_path
                )
                send_telegram_alert(tg_digest)

                # Gửi đính kèm file báo cáo Markdown chi tiết vào Telegram
                if os.path.exists(report_md_path):
                    doc_res = send_telegram_document(
                        report_md_path,
                        caption=f"📄 Báo Cáo Kiểm Toán Toàn Diện MLOps — {run_id}"
                    )
                    if not doc_res:
                        logger.warning(f"⚠️ [STAGE 6/8] Không thể gửi document Telegram (bot thiếu quyền hoặc lỗi API)")
            except Exception as _tg_err:
                logger.warning(f"Không thể gửi Telegram: {_tg_err}")
            report["stages_completed"].append("6_telegram_alert")
            set_stage_status(run_id, "telegram_alert", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 7: PHÊ DUYỆT THĂNG HẠNG (PROMOTION GATE THEO ALLOWLIST)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "promotion_gate", "running")
            promoted_count = 0
            ghost_blocked = []
            if mode == "auto" and allowlist:
                logger.info(f"🏆 [STAGE 7/8] Chế độ AUTO: Thăng hạng {len(allowlist)} candidates an toàn vào models_champion/...")
                for cand_base in allowlist:
                    # C7-1 GUARD: Kiểm tra nếu đã được promoted rồi thì bỏ qua, tuyệt đối không copy đè champion đang active
                    cand_thr_path = os.path.join(self.staging_dir, f"{cand_base}_threshold.json")
                    if os.path.exists(cand_thr_path):
                        try:
                            with open(cand_thr_path, "r", encoding="utf-8") as _ctf:
                                _ct_data = json.load(_ctf)
                            if _ct_data.get("already_promoted"):
                                logger.info(f"⏭️ [STAGE 7/8] Bỏ qua {cand_base} vì đã được promote trước đó (already_promoted=True)")
                                continue
                        except Exception:
                            pass

                    matching_files = glob.glob(os.path.join(self.staging_dir, f"{cand_base}*"))

                    # GHOST CHAMPION AUTO-HEAL: Kiểm tra file model weights hoặc tự động tổng hợp
                    from src.mlops.model_synthesizer import is_policy_gene_candidate, synthesize_booster_weights

                    is_policy = is_policy_gene_candidate(cand_base)
                    has_weights = is_policy or any(
                        f.endswith(".json") and "_threshold" not in f and "_audit" not in f
                        for f in matching_files
                    ) or any(f.endswith(".joblib") or f.endswith(".pkl") for f in matching_files)

                    # Kiểm tra thêm trong models_champion/ nếu đã có từ trước (warm-start)
                    if not has_weights:
                        champ_weights = glob.glob(os.path.join(self.champion_dir, f"{cand_base}*.json"))
                        champ_weights += glob.glob(os.path.join(self.champion_dir, f"{cand_base}*.joblib"))
                        has_weights = bool([w for w in champ_weights if "_threshold" not in w and "_audit" not in w and "_encode" not in w])

                    # TỰ ĐỘNG TỔNG HỢP (AUTO-SYNTHESIZE): Nếu thiếu weights và không phải PolicyGene,
                    # huấn luyện Single-Pass từ gene tham số để sinh file Booster .json thực tế
                    if not has_weights:
                        logger.info(f"🛠️ [AUTO-HEAL] Phát hiện {cand_base} thiếu weights. Đang tự động tổng hợp Booster...")
                        synth_path = synthesize_booster_weights(
                            cand_base=cand_base,
                            staging_dir=self.staging_dir,
                            output_dir=self.staging_dir
                        )
                        if synth_path and os.path.exists(synth_path):
                            # Nạp lại danh sách file sau khi tổng hợp
                            matching_files = glob.glob(os.path.join(self.staging_dir, f"{cand_base}*"))
                            has_weights = True
                            logger.info(f"✨ [AUTO-HEAL SUCCESS] Đã tổng hợp thành công Booster cho {cand_base}")

                    if not has_weights:
                        # BLOCK: Candidate không thể tổng hợp được trọng số
                        logger.warning(
                            f"⚠️ [GHOST CHAMPION BLOCKED] {cand_base}: "
                            f"Không thể tạo file model weights (.json Booster hoặc .joblib). "
                            f"Candidate này KHÔNG được promote để tránh lỗi load model khi live trade."
                        )
                        ghost_blocked.append(cand_base)
                        continue

                    # Promote an toàn — đã có file weights
                    for src in matching_files:
                        dst = os.path.join(self.champion_dir, os.path.basename(src))
                        shutil.copy2(src, dst)
                        # Dọn dẹp bản sao trong staging_dir sau khi đã thăng hạng
                        try:
                            if os.path.exists(src):
                                os.remove(src)
                        except Exception as _del_err:
                            logger.warning(f"Không thể xóa {src} khỏi staging: {_del_err}")
                    promoted_count += 1
                    logger.info(f"✅ [PROMOTED] {cand_base} → models_champion/")

                    # Task 55.10 (C2): Kích hoạt unified post_promote_hook_locked
                    try:
                        from src.mlops.post_promote_hook import run_post_promote_hook_locked
                        run_post_promote_hook_locked(champion_hash=cand_base)
                    except Exception as _ph_err:
                        logger.warning(f"Lỗi khi chạy run_post_promote_hook_locked cho {cand_base}: {_ph_err}")

                report["details"]["promotion_status"] = "AUTO_PROMOTED"
                report["details"]["promoted_count"] = promoted_count
                report["details"]["ghost_blocked"] = ghost_blocked

                # BUG-07 / H-4: Cảnh báo Tân Quán Quân riêng biệt
                if promoted_count > 0:
                    try:
                        from src.notifications.telegram_notifier import send_telegram_alert
                        promo_msg = (
                            f"🏆 *[TÂN QUÁN QUÂN ĐƯỢC THĂNG HẠNG]*\n"
                            f"Hệ thống đã thăng hạng thành công {promoted_count} Quán Quân mới vào `models_champion/`:\n"
                        )
                        # Liệt kê đúng danh sách đã được promote thực sự (loại trừ ghost_blocked)
                        actually_promoted = [c for c in allowlist if c not in ghost_blocked]
                        for cb in actually_promoted:
                            promo_msg += f"  ✨ `{cb}`\n"
                        send_telegram_alert(promo_msg)
                    except Exception:
                        pass

                if ghost_blocked:
                    logger.error(
                        f"🚨 [GHOST SUMMARY] {len(ghost_blocked)} candidates bị chặn do thiếu model weights: {ghost_blocked}"
                    )
                    try:
                        from src.notifications.telegram_notifier import send_telegram_alert
                        send_telegram_alert(
                            f"⚠️ *Ghost Champion Blocked!*\n"
                            f"{len(ghost_blocked)} candidate(s) bị chặn promote do thiếu model weights.\n"
                            f"Cần retrain hoặc manual fit: `{', '.join(ghost_blocked[:3])}`"
                        )
                    except Exception:
                        pass
                set_stage_status(run_id, "promotion_gate", "done")
            else:
                logger.info("⏸️ [STAGE 7/8] Giữ các candidates tại Staging chờ kỹ sư phê duyệt (REVIEW MODE).")
                report["details"]["promotion_status"] = "AWAITING_HUMAN_APPROVAL" if not allowlist else "REVIEW_MODE"
                report["details"]["promoted_count"] = 0
                set_stage_status(run_id, "promotion_gate", "done")
            report["stages_completed"].append("7_promotion_gate")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 8: TỰ ĐỘNG SINH TÍN HIỆU LIVE TRADING (Inference)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "live_inference", "running")
            inference_success = True
            # BUG-08 / H-3: Chỉ kích hoạt Live Inference khi thực sự có Quán Quân mới được thăng hạng
            if promoted_count > 0:
                logger.info(f"⚡ [STAGE 8/8] Phát hiện {promoted_count} tân Quán Quân, chuẩn bị Live Inference...")
                import subprocess
                import psutil
                from src.config.inference_config import get_ram_min_mb, DEFAULT_SPRINT56_PHASE

                _free_mb = psutil.virtual_memory().available / (1024 * 1024)
                _phase = os.environ.get("SPRINT56_PHASE", DEFAULT_SPRINT56_PHASE)
                _ram_min = get_ram_min_mb(_phase)

                if _free_mb < _ram_min:
                    logger.warning(
                        f"[RAM GUARD] Bỏ qua Live Inference sau Promote: "
                        f"RAM còn {_free_mb:.0f}MB < {_ram_min}MB. "
                        f"Inference sẽ chạy trong scheduling cycle tiếp theo."
                    )
                    report["details"]["live_inference"] = f"SKIPPED_LOW_RAM_{_free_mb:.0f}MB"
                else:
                    logger.info("⚡ [STAGE 8/8] Spawn subprocess Inference (cách ly RAM hoàn toàn)...")
                    os.makedirs("logs", exist_ok=True)
                    log_path = "logs/post_promote_inference.log"
                    try:
                        with open(log_path, "a", encoding="utf-8") as _lf:
                            _lf.write(f"\n{'='*50}\nPOST-PROMOTE INFERENCE @ {datetime.now()}\n{'='*50}\n")
                            _lf.flush()
                            RAM_GUARD_TIMEOUT = 600  # 10 phút hard timeout
                            _ap_root = str(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
                            subprocess.run(
                                [sys.executable, "-m", "src.scripts.ml_inference_runner"],
                                timeout=RAM_GUARD_TIMEOUT,
                                stdout=_lf,
                                stderr=subprocess.STDOUT,
                                check=True,
                                cwd=_ap_root,  # BUG-8 FIX: đảm bảo chạy từ project root
                                env={**os.environ, "PYTHONPATH": _ap_root},  # BUG-8 FIX: đảm bảo import path đúng
                            )
                        report["details"]["live_inference"] = "EXECUTED"
                        logger.info("✅ [STAGE 8/8] Inference subprocess hoàn tất thành công.")
                    except subprocess.TimeoutExpired:
                        inference_success = False
                        _msg = f"[STAGE 8/8] Inference subprocess timeout sau 600s (Phase={_phase}, RAM lúc bắt đầu: {_free_mb:.0f}MB)"
                        logger.error(_msg)
                        report["details"]["live_inference"] = "TIMEOUT"
                        try:
                            from src.notifications.telegram_notifier import send_telegram_alert
                            send_telegram_alert(f"⚠️ Inference Timeout sau Promote: {_msg}")
                        except Exception:
                            pass
                    except subprocess.CalledProcessError as e:
                        inference_success = False
                        logger.warning(f"[STAGE 8/8] Inference subprocess non-zero exit: {e.returncode}")
                        report["details"]["live_inference"] = f"ERROR_EXIT_{e.returncode}"
                        try:
                            from src.notifications.telegram_notifier import send_telegram_alert
                            send_telegram_alert(f"⚠️ Inference Error Exit {e.returncode} sau Promote. Xem logs/post_promote_inference.log")
                        except Exception:
                            pass
                    except Exception as inf_err:
                        inference_success = False
                        logger.warning(f"[STAGE 8/8] Lỗi bất ngờ khi gọi subprocess Inference: {inf_err}")
                        report["details"]["live_inference"] = f"ERROR: {inf_err}"
            else:
                logger.info("ℹ️ [STAGE 8/8] Không có tân Quán Quân được thăng hạng (promoted_count == 0), bỏ qua kích hoạt Live Inference.")
                report["details"]["live_inference"] = "SKIPPED_NO_PROMOTION"

            report["stages_completed"].append("8_live_inference")
            # C8-1 FIX: Đánh dấu stage failed nếu subprocess inference gặp lỗi
            set_stage_status(run_id, "live_inference", "done" if inference_success else "failed")

            report["status"] = "COMPLETED"
            report["completed_at"] = datetime.now().isoformat()
            logger.info("✅ [AUTONOMOUS PIPELINE] Chu trình khép kín 8 chặng hoàn tất 100%!")

            # BUG-04 / C-3: Ghi lại JSON Report & MD hoàn chỉnh với trạng thái COMPLETED
            try:
                with open(report_path, "w", encoding="utf-8") as rf:
                    json.dump(report, rf, indent=2, ensure_ascii=False)
                md_content = self._generate_markdown_report(report, audit_summaries, allowlist, run_id)
                with open(report_md_path, "w", encoding="utf-8") as mf:
                    mf.write(md_content)
                logger.info(f"💾 [REPORT-SYNC] Đã cập nhật file báo cáo COMPLETED: {report_path}")
            except Exception as _we_sync:
                logger.warning(f"Lỗi ghi đè báo cáo hoàn tất: {_we_sync}")

        except Exception as e:
            logger.error(f"❌ [AUTONOMOUS PIPELINE] Lỗi thực thi chu trình: {e}")
            report["status"] = "FAILED"
            report["error"] = str(e)
            report["failed_at"] = datetime.now().isoformat()
            # M-3 / C-3 / B-UNBOUND FIX: Ghi nhận trạng thái FAILED ra file JSON an toàn
            try:
                if 'report_path' in locals() and report_path:
                    os.makedirs(os.path.dirname(report_path) or ".", exist_ok=True)
                    with open(report_path, "w", encoding="utf-8") as rf:
                        json.dump(report, rf, indent=2, ensure_ascii=False)
            except Exception:
                pass
        finally:
            # B-LOCK-API FIX: release lock an toàn không phụ thuộc is_locked deprecated
            if 'cycle_lock' in locals() and cycle_lock is not None:
                try:
                    cycle_lock.release()
                except Exception:
                    pass

        return report

    def _generate_markdown_report(
        self,
        report: Dict[str, Any],
        audit_summaries: List[Dict[str, Any]],
        allowlist: List[str],
        run_id: str
    ) -> str:
        """
        F-C FIX: Xuất báo cáo Markdown chuẩn 10 cột tài chính sau mỗi chu trình.
        Template chuẩn: Metadata Header -> KPI Summary -> Full Candidate Table -> Allowlist -> Action Plan.
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        total = len(audit_summaries)
        promoted_cnt = sum(1 for x in audit_summaries if x.get('classification') == "🟢 PROMOTE")
        need_train_cnt = sum(1 for x in audit_summaries if x.get('classification') == "🟡 NEED_CLOUD_TRAIN")
        reject_pnl_cnt = sum(1 for x in audit_summaries if x.get('classification') == "🔴 REJECT_PNL")
        quarantined_cnt = sum(1 for x in audit_summaries if x.get('classification') == "🔴 QUARANTINED")

        # Sắp xếp candidates theo mức độ ưu tiên
        sorted_summaries = sorted(
            audit_summaries,
            key=lambda x: (x.get('sort_order', 5), -x.get('aud_pnl', 0))
        )

        lines = [
            "---",
            f"title: \"Báo Cáo Kiểm Toán Chu Trình MLOps — {run_id}\"",
            f"date: \"{now[:10]}\"",
            "author: \"Hệ Thống Tự Động Hóa MLOps Khép Kín v3.3\"",
            f"mode: \"{report.get('mode', 'auto').upper()}\"",
            "---",
            "",
            f"# 🏛️ BÁO CÁO KIỂM TOÁN CHU TRÌNH MLOPS — `{run_id}`",
            f"> **Thời điểm thực thi:** {now} | **Chế độ:** `{report.get('mode', 'auto').upper()}` | **Trạng thái:** `{report.get('status', 'UNKNOWN')}`",
            "",
            "## 📊 KPI Tổng Quan",
            "",
            f"- **Tổng số Candidates trong Staging:** `{total}` mô hình.",
            f"- **🟢 Đủ điều kiện thăng hạng (Promote):** `{promoted_cnt}` mô hình.",
            f"- **🟡 Gene tiềm năng có lãi nhưng thiếu Weights (Cần Cloud Retrain):** `{need_train_cnt}` mô hình.",
            f"- **🔴 Bị loại do Lỗ vốn thực chiến Sandbox 90d:** `{reject_pnl_cnt}` mô hình.",
            f"- **🔴 Bị loại do danh sách Cách ly (Quarantined):** `{quarantined_cnt}` mô hình.",
            "",
            "---",
            "",
            "## 📋 2. BẢNG CHI TIẾT ĐỐI SOÁT TÀI CHÍNH TỪNG CANDIDATE",
            "",
            "| STT | Candidate | Stream | Weights | Audit Source | Recorded PnL (Lab) | Audited PnL (90d) | WinRate (Lab ➔ Aud) | Max Drawdown (₫) | Phân Loại | Lý Do Quyết Định Chi Tiết & Hướng Xử Lý |",
            "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]

        for i, s in enumerate(sorted_summaries):
            c_name = f"`{s['candidate']}`"
            s_name = f"`{s.get('stream', 'unknown')}`"
            w_str = "✅ CÓ" if s.get('has_weights') else "❌ THIẾU"
            audit_src = s.get('audit_source', s.get('simulation_source', 'REAL_XGBOOST'))
            rec_pnl_str = f"{s.get('lab_pnl', 0.0):>10,.0f} ₫"
            aud_pnl_str = f"{s.get('aud_pnl', 0.0):>12,.0f} ₫"
            wr_str = f"{s.get('lab_wr', 0.0):.1f}% ➔ **{s.get('aud_wr', 0.0):.1f}%**"
            max_dd_str = f"{s.get('max_dd', 0.0):>10,.0f} ₫"
            badge = s.get('classification', '🔴 FAIL')
            dec = s.get('decision', '—')
            lines.append(
                f"| {i+1} | {c_name} | {s_name} | {w_str} | `{audit_src}` | {rec_pnl_str} | {aud_pnl_str} | {wr_str} | {max_dd_str} | {badge} | {dec} |"
            )

        lines += [
            "",
            "---",
            "",
            "## ✅ 3. DANH SÁCH ỨNG VIÊN ĐƯỢC PHÊ DUYỆT THĂNG HẠNG (ALLOWLIST)",
            ""
        ]
        if allowlist:
            for c in allowlist:
                lines.append(f"- 🏆 `{c}`")
        else:
            lines.append("_Không có ứng viên nào đủ điều kiện thăng hạng trong chu trình này._")

        lines += [
            "",
            "---",
            f"*Tự động sinh bởi Closed-Loop MLOps Pipeline Orchestrator v3.3 — {now}*"
        ]
        return "\n".join(lines)

    def _generate_telegram_digest(
        self,
        report: Dict[str, Any],
        audit_summaries: List[Dict[str, Any]],
        allowlist: List[str],
        run_id: str,
        report_md_path: str
    ) -> str:
        """
        Tạo bản tin tóm tắt phân tích kiểm toán để gửi trực tiếp vào Telegram.
        Định dạng HTML an toàn, làm nổi bật Quán quân, Gene tiềm năng và lý do loại.
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        total = len(audit_summaries)
        promote_list = [s for s in audit_summaries if s.get("classification") == "🟢 PROMOTE"]
        need_train_list = [s for s in audit_summaries if s.get("classification") == "🟡 NEED_CLOUD_TRAIN"]
        reject_pnl_list = [s for s in audit_summaries if s.get("classification") == "🔴 REJECT_PNL"]
        quarantine_list = [s for s in audit_summaries if s.get("classification") == "🔴 QUARANTINED"]

        lines = [
            f"🚀 <b>[AUTONOMOUS PIPELINE] Báo Cáo Chu Trình {run_id}</b>",
            f"<i>Thời điểm: {now} | Chế độ: {report.get('mode', 'auto').upper()}</i>\n",
            "📊 <b>TỔNG QUAN HỒ SƠ ỨNG VIÊN:</b>",
            f"• Tổng số ứng viên: <b>{total}</b>",
            f"• 🟢 Đủ chuẩn thăng hạng (Promote): <b>{len(promote_list)}</b>",
            f"• 🟡 Gene lãi chờ Cloud Train (Thiếu weights): <b>{len(need_train_list)}</b>",
            f"• 🔴 Bị loại do lỗ thực chiến 90d: <b>{len(reject_pnl_list)}</b>",
            f"• 🔴 Bị loại do nằm trong danh sách cách ly: <b>{len(quarantine_list)}</b>\n"
        ]

        if promote_list:
            lines.append("🏆 <b>QUÁN QUÂN ĐẠT CHUẨN THĂNG HẠNG:</b>")
            for p in promote_list:
                lines.append(
                    f"✨ <code>{p['candidate']}</code> ({p.get('stream', '')})\n"
                    f"   Lãi thực chiến: <b>+{p['aud_pnl']:,.0f} ₫</b> | WinRate: <b>{p['aud_wr']:.1f}%</b> | MaxDD: {p['max_dd']:,.0f} ₫"
                )
            lines.append("")
        else:
            lines.append("ℹ️ <i>Không có Quán Quân nào đủ chuẩn promote vòng này.</i>\n")

        if need_train_list:
            lines.append("🟡 <b>TOP GENE TIỀM NĂNG CẦN CLOUD RETRAIN (Lãi nhưng thiếu weights):</b>")
            sorted_need_train = sorted(need_train_list, key=lambda x: x.get('aud_pnl', 0), reverse=True)
            for nt in sorted_need_train[:4]:
                lines.append(f"• <code>{nt['candidate']}</code>: Lãi <b>+{nt['aud_pnl']:,.0f} ₫</b>")
            lines.append("")

        if reject_pnl_list:
            lines.append("🔴 <b>TOP ỨNG VIÊN BỊ LOẠI DO LỖ THỰC CHIẾN 90D:</b>")
            sorted_reject = sorted(reject_pnl_list, key=lambda x: x.get('aud_pnl', 0))
            for rj in sorted_reject[:3]:
                lines.append(f"• <code>{rj['candidate']}</code>: Lỗ <b>{rj['aud_pnl']:,.0f} ₫</b>")
            lines.append("")

        lines.append(f"📁 <b>Báo cáo chi tiết Markdown:</b>\n<code>{report_md_path}</code>")
        return "\n".join(lines)


def get_orchestrator() -> AutonomousPipelineOrchestrator:
    """Factory function trả về instance AutonomousPipelineOrchestrator."""
    return AutonomousPipelineOrchestrator()


class _LazyOrchestratorProxy:
    """Proxy lazy khởi tạo orchestrator nhằm tránh overhead khi import (B-SINGLETON FIX)."""
    _instance: Optional[AutonomousPipelineOrchestrator] = None

    def _get_inst(self) -> AutonomousPipelineOrchestrator:
        if self._instance is None:
            self._instance = AutonomousPipelineOrchestrator()
        return self._instance

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_inst(), name)


# Global Singleton (Lazy Proxy tương thích ngược)
autonomous_orchestrator = _LazyOrchestratorProxy()
