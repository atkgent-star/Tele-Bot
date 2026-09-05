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
import glob
import json
import shutil
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from src.mlops.pipeline_state import set_stage_status
from src.strategy.reality_gap_evaluator import RealityGapEvaluator
from src.scripts.audit_champion_gene import run_pre_promote_audit
from src.mlops.candidate_harvester import CandidateHarvester

logger = logging.getLogger("AutonomousPipeline")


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

    def run_autonomous_cycle(self, mode: str = "auto", champion_hash: Optional[str] = None) -> Dict[str, Any]:
        """
        Kích hoạt chạy trọn gói 8 chặng chu trình khép kín.
        mode: 'auto' (tự động thăng hạng candidate đã PASS) hoặc 'review' (dừng lại ở staging chờ duyệt)
        """
        run_id = champion_hash or datetime.now().strftime("cycle_%Y%m%d_%H%M%S")
        logger.info(f"🚀 [AUTONOMOUS PIPELINE] Bắt đầu chu trình khép kín: {run_id} (Mode: {mode})")

        report = {
            "run_id": run_id,
            "mode": mode,
            "started_at": datetime.now().isoformat(),
            "stages_completed": [],
            "status": "RUNNING",
            "details": {}
        }

        try:
            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 1: THU HOẠCH ỨNG VIÊN TỪ HUẤN LUYỆN (Harvest & Ingestion)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "train", "running")
            # GAP 2 FIX: Không xóa sạch staging (clean_first=False) để bảo vệ candidates từ Cloud job hoặc manual review
            new_harvested = self.harvester.harvest_from_all_dbs(clean_first=False)
            report["details"]["harvested_count"] = len(new_harvested)
            report["stages_completed"].append("1_train")
            set_stage_status(run_id, "train", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 2: KIỂM KÊ ỨNG VIÊN TẠI STAGING (models_staging/)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "staging_ingestion", "running")
            os.makedirs(self.staging_dir, exist_ok=True)
            candidates = [f for f in os.listdir(self.staging_dir) if f.endswith("_threshold.json")]
            logger.info(f"📂 [STAGE 2/8] Staging Inventory: Tìm thấy {len(candidates)} candidates")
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

            for cand in candidates:
                cand_path = os.path.join(self.staging_dir, cand)
                cand_base = cand.replace("_threshold.json", "")
                audit_res = run_pre_promote_audit(cand_path, days=90)
                
                # Lưu file audit tương ứng vào staging
                audit_json_path = os.path.join(self.staging_dir, f"{cand_base}_audit.json")
                try:
                    with open(audit_json_path, "w", encoding="utf-8") as af:
                        json.dump(audit_res, af, indent=2, ensure_ascii=False)
                except Exception as _we:
                    logger.warning(f"Không thể ghi audit report: {_we}")

                is_safe = audit_res.get("production_safe", False)
                audit_summaries.append({
                    "candidate": cand_base,
                    "production_safe": is_safe,
                    "status": audit_res.get("status", "FAIL"),
                    "bug_patterns": audit_res.get("bug_patterns", [])
                })

                if is_safe:
                    allowlist.append(cand_base)
                else:
                    # Ghi nhận vào nghĩa trang
                    os.makedirs("cache", exist_ok=True)
                    entry = {
                        "candidate_id": cand_base,
                        "rejected_at": datetime.now().isoformat(),
                        "reason": audit_res.get("bug_patterns", ["Audit FAIL"])
                    }
                    try:
                        with open(self.cemetery_file, "a", encoding="utf-8") as cf:
                            cf.write(json.dumps(entry, ensure_ascii=False) + "\n")
                    except Exception:
                        pass

            report["details"]["audit_summaries"] = audit_summaries
            report["details"]["allowlist"] = allowlist
            report["stages_completed"].append("4_financial_audit")
            set_stage_status(run_id, "financial_audit", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 5: XUẤT BÁO CÁO HỢP NHẤT JSON / MARKDOWN
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "unified_report", "running")
            os.makedirs("docs/reports", exist_ok=True)
            report_path = f"docs/reports/autonomous_cycle_{run_id}.json"
            with open(report_path, "w", encoding="utf-8") as rf:
                json.dump(report, rf, indent=2, ensure_ascii=False)
            logger.info(f"📊 [STAGE 5/8] Báo cáo chu trình đã lưu: {report_path}")
            report["stages_completed"].append("5_unified_report")
            set_stage_status(run_id, "unified_report", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 6: GỬI CẢNH BÁO TELEGRAM ACTIONABLE
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "telegram_alert", "running")
            try:
                from src.notifications.telegram_notifier import send_telegram_alert
                alert_msg = f"🚀 [Closed-Loop MLOps v3.0] Hoàn tất chu trình {run_id}\n"
                alert_msg += f"• Candidates: {len(candidates)}\n• Allowlist PASS: {len(allowlist)}\n"
                alert_msg += f"• Mode: {mode.upper()}"
                send_telegram_alert(alert_msg)
            except Exception as _tg_err:
                logger.warning(f"Không thể gửi Telegram: {_tg_err}")
            report["stages_completed"].append("6_telegram_alert")
            set_stage_status(run_id, "telegram_alert", "done")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 7: PHÊ DUYỆT THĂNG HẠNG (PROMOTION GATE THEO ALLOWLIST)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "promotion_gate", "running")
            if mode == "auto" and allowlist:
                logger.info(f"🏆 [STAGE 7/8] Chế độ AUTO: Thăng hạng {len(allowlist)} candidates an toàn vào models_champion/...")
                promoted_count = 0
                ghost_blocked = []
                for cand_base in allowlist:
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
                    promoted_count += 1
                    logger.info(f"✅ [PROMOTED] {cand_base} → models_champion/")

                report["details"]["promotion_status"] = "AUTO_PROMOTED"
                report["details"]["promoted_count"] = promoted_count
                report["details"]["ghost_blocked"] = ghost_blocked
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
                logger.info("⏸️ [STAGE 7/8] Giữ các candidates tại Staging chờ kỹ sư phê duyệt.")
                report["details"]["promotion_status"] = "AWAITING_HUMAN_APPROVAL" if not allowlist else "REVIEW_MODE"
                set_stage_status(run_id, "promotion_gate", "pending")
            report["stages_completed"].append("7_promotion_gate")

            # ──────────────────────────────────────────────────────────────────
            # CHẶNG 8: TỰ ĐỘNG SINH TÍN HIỆU LIVE TRADING (Inference)
            # ──────────────────────────────────────────────────────────────────
            set_stage_status(run_id, "live_inference", "running")
            logger.info("⚡ [STAGE 8/8] Kích hoạt Live Inference tái sinh số giao dịch...")
            try:
                from src.scripts.ml_inference_runner import run_inference
                run_inference(send_telegram=True)
            except Exception as inf_err:
                logger.warning(f"Lưu ý khi chạy Live Inference: {inf_err}")
            report["stages_completed"].append("8_live_inference")
            set_stage_status(run_id, "live_inference", "done")

            report["status"] = "COMPLETED"
            report["completed_at"] = datetime.now().isoformat()
            logger.info("✅ [AUTONOMOUS PIPELINE] Chu trình khép kín 8 chặng hoàn tất 100%!")

        except Exception as e:
            logger.error(f"❌ [AUTONOMOUS PIPELINE] Lỗi thực thi chu trình: {e}")
            report["status"] = "FAILED"
            report["error"] = str(e)

        return report


# Global Singleton
autonomous_orchestrator = AutonomousPipelineOrchestrator()
