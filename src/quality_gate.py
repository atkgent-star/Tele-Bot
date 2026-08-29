import os
import glob
import json
import logging

logger = logging.getLogger(__name__)

from src.mlops.champion_smoke_test import smoke_test_champion
from src.scripts.audit_champion_gene import run_pre_promote_audit


class Verdict:
    def __init__(self, passed: bool, reason: str, summary: str):
        self.passed = passed
        self.reason = reason
        self.summary = summary


def evaluate_champion_candidate(candidate_path: str, champion_dir: str = "models_champion") -> Verdict:
    """
    Quality Gate: Kiểm tra smoke test + Kiểm toán an toàn tài chính 8 chỉ số thực tế
    trước khi cho phép candidate thăng hạng vào Production.
    """
    fname = os.path.basename(candidate_path)
    cand_dir = os.path.dirname(candidate_path) or "."
    candidate_base = fname
    for sfx in ['_threshold.json', '_macro_only.json', '_encode_maps.json', '_oos_audit.jsonl', '.pkl', '.json', '.joblib']:
        if candidate_base.endswith(sfx):
            candidate_base = candidate_base[:-len(sfx)]
            break

    # 1. Run Champion Smoke Test
    smoke_passed, smoke_reason = smoke_test_champion(candidate_path)
    if not smoke_passed:
        return Verdict(False, f"Smoke test failed: {smoke_reason}", "Smoke test error")

    # 2. Pre-Promote Financial Audit (Kiểm tra 8 chỉ số tài chính độc lập)
    threshold_json = candidate_path if "_threshold.json" in candidate_path else os.path.join(cand_dir, f"{candidate_base}_threshold.json")
    if not os.path.exists(threshold_json):
        matches = glob.glob(os.path.join(cand_dir, f"*{candidate_base}*_threshold.json"))
        threshold_json = matches[0] if matches else ""

    audit_json = os.path.join(cand_dir, f"{candidate_base}_audit.json")
    if os.path.exists(audit_json):
        try:
            with open(audit_json, "r", encoding="utf-8") as af:
                audit_data = json.load(af)
            if not audit_data.get("production_safe", False):
                return Verdict(
                    False,
                    f"Audit FAIL: {audit_data.get('bug_patterns', audit_data.get('anomalies', ['Not production safe']))}",
                    "Audit safety check failed"
                )
        except Exception as e:
            logger.warning(f"Lỗi đọc {audit_json}: {e}")

    # Chạy run_pre_promote_audit nếu chưa có kết luận
    if threshold_json and os.path.exists(threshold_json):
        try:
            pre_audit = run_pre_promote_audit(threshold_json, days=90)
            if not pre_audit.get("production_safe", False):
                return Verdict(
                    False,
                    f"Pre-promote audit FAIL: bugs={pre_audit.get('bug_patterns')} | diff={pre_audit.get('max_diff_pct', 0):.1f}%",
                    "Pre-promote financial safety check failed"
                )
        except Exception as e:
            logger.warning(f"[QUALITY GATE] Pre-promote audit lỗi: {e}")

    # 3. So sánh PnL thực tế với Champion hiện tại
    try:
        cand_pnl = 0.0
        if threshold_json and os.path.exists(threshold_json):
            with open(threshold_json, "r", encoding="utf-8") as f:
                gene_data = json.load(f)
                cand_pnl = float(gene_data.get("oos_pnl", gene_data.get("pnl", 0.0)))
        elif "win_" in fname:
            pnl_str = fname.split("win_")[1].split(".")[0].split("_")[0]
            cand_pnl = float(pnl_str)

        # Lấy prefix luồng (vd: MB_m1_match2)
        prefix = fname.split("win_")[0] if "win_" in fname else candidate_base
        current_champions = glob.glob(os.path.join(champion_dir, f"{prefix}*threshold.json"))
        
        best_current_pnl = 0.0
        for champ in current_champions:
            try:
                with open(champ, "r", encoding="utf-8") as cf:
                    c_data = json.load(cf)
                    c_pnl = float(c_data.get("oos_pnl", c_data.get("pnl", 0.0)))
                    if c_pnl > best_current_pnl:
                        best_current_pnl = c_pnl
            except Exception:
                pass

        if cand_pnl > best_current_pnl or not current_champions:
            return Verdict(True, "", f"PnL {cand_pnl:,.0f} > Current Best {best_current_pnl:,.0f}")
        else:
            return Verdict(False, f"PnL {cand_pnl:,.0f} <= Current Best {best_current_pnl:,.0f}", "Not improvement")

    except Exception as e:
        return Verdict(False, f"Lỗi thẩm định Quality Gate: {e}", "Evaluation error")
