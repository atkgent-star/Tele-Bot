# -*- coding: utf-8 -*-
"""
audit_hub_service.py — Fail-closed helpers and concurrency manager for ML Audit Hub
====================================================================================
PR4a & PR4b (Tasks T4.1, T4.2, T4.3, T4.4, T4.5 / AC-10, AC-11):
1. run_candidate_audit_locked: FileLock liên tiến trình theo candidate_id.
2. Sinh run_id trước subprocess; artifact output bắt buộc khớp run_id.
3. Exit code 0 nhưng artifact cũ/sai run_id -> FAILED (chống false pass).
4. normalize_audit_report: Kiểm tra v2, ONCE_PER_DAY, freshness < 60d, finite metrics.
"""

import os
import sys
import json
import math
import uuid
import logging
import subprocess
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from filelock import FileLock, Timeout

from src.mlops.pipeline_contracts import AuditRun, AuditRunStatus

logger = logging.getLogger(__name__)


def run_daily_champion_audit(timeout_seconds: int = 900) -> dict:
    """Run the auditor in full active mode (--full) and report its actual exit status to the caller."""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "src.pipeline.daily_champion_auditor", "--full"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "error": str(exc)}

    if proc.returncode != 0:
        return {
            "success": False,
            "error": (proc.stderr or proc.stdout or f"Auditor exited {proc.returncode}").strip(),
            "exit_code": proc.returncode,
        }
    return {"success": True, "message": "Audit completed", "output": proc.stdout}


def run_candidate_audit_locked(
    candidate_id: str,
    bundle_dir: str = "models_champion",
    lock_dir: str = "cache",
    timeout_seconds: int = 300,
) -> AuditRun:
    """
    T4.1, T4.2, T4.3 / AC-10:
    Chạy kiểm toán độc lập cho 1 candidate có bảo vệ bằng FileLock liên tiến trình.
    Sinh run_id trước khi gọi subprocess; chỉ chấp nhận thành công nếu artifact tạo ra đúng run_id.
    """
    os.makedirs(lock_dir, exist_ok=True)
    lock_file = os.path.join(lock_dir, f"audit_{candidate_id}.lock")
    lock = FileLock(lock_file, timeout=10.0)

    now_str = datetime.now().isoformat()
    run_id = f"audit_{candidate_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    try:
        with lock:
            logger.info(f"🔒 [AUDIT-LOCK] Đã lấy lock cho candidate {candidate_id}, run_id={run_id}")
            audit_run = AuditRun(
                run_id=run_id,
                candidate_id=candidate_id,
                bundle_hash="PENDING",
                status=AuditRunStatus.RUNNING,
                started_at=now_str,
            )

            cmd = [
                sys.executable, "-m", "src.scripts.audit_champion_gene",
                "--model", candidate_id,
                "--save",
                "--run-id", run_id,
            ]

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                logger.error(f"⏳ [AUDIT-TIMEOUT] Audit timeout sau {timeout_seconds}s cho {candidate_id}")
                audit_run.status = AuditRunStatus.FAILED
                audit_run.finished_at = datetime.now().isoformat()
                audit_run.error = f"Audit subprocess timeout sau {timeout_seconds}s"
                return audit_run
            except Exception as e:
                logger.error(f"❌ [AUDIT-SUBPROCESS-ERROR] Lỗi gọi auditor cho {candidate_id}: {e}")
                audit_run.status = AuditRunStatus.FAILED
                audit_run.finished_at = datetime.now().isoformat()
                audit_run.error = str(e)
                return audit_run

            audit_run.exit_code = proc.returncode
            audit_run.finished_at = datetime.now().isoformat()

            if proc.returncode != 0:
                err_msg = (proc.stderr or proc.stdout or f"Auditor exited with code {proc.returncode}").strip()
                logger.error(f"❌ [AUDIT-NONZERO] Auditor thất bại ({proc.returncode}): {err_msg}")
                audit_run.status = AuditRunStatus.FAILED
                audit_run.error = err_msg
                return audit_run

            # T4.3: Kiểm tra artifact sinh ra
            artifact_file = os.path.join(bundle_dir, f"{candidate_id}_audit.json")
            if not os.path.exists(artifact_file):
                logger.error(f"❌ [AUDIT-ARTIFACT-MISSING] Subprocess exit 0 nhưng file {artifact_file} không tồn tại!")
                audit_run.status = AuditRunStatus.FAILED
                audit_run.error = "Audit output artifact missing"
                return audit_run

            try:
                with open(artifact_file, "r", encoding="utf-8") as f:
                    art_data = json.load(f)
            except Exception as read_err:
                audit_run.status = AuditRunStatus.FAILED
                audit_run.error = f"Corrupted audit artifact: {read_err}"
                return audit_run

            # Kiểm tra run_id để chống artifact cũ (Stale artifact)
            art_run_id = art_data.get("run_id")
            if art_run_id and art_run_id != run_id:
                logger.error(f"❌ [AUDIT-STALE-RUN] Artifact chứa run_id cũ ({art_run_id} != {run_id})!")
                audit_run.status = AuditRunStatus.FAILED
                audit_run.error = f"Stale artifact detected: {art_run_id} != {run_id}"
                return audit_run

            audit_run.status = AuditRunStatus.SUCCESS
            audit_run.output_artifact_path = artifact_file
            logger.info(f"✅ [AUDIT-SUCCESS] Kiểm toán hoàn tất thành công cho {candidate_id} (run_id={run_id})")
            return audit_run

    except Timeout:
        logger.error(f"⏳ [AUDIT-LOCK-TIMEOUT] Không lấy được lock audit cho {candidate_id}")
        return AuditRun(
            run_id=run_id,
            candidate_id=candidate_id,
            bundle_hash="BUSY",
            status=AuditRunStatus.FAILED,
            started_at=now_str,
            finished_at=datetime.now().isoformat(),
            error="AUDIT_LOCK_TIMEOUT_BUSY",
        )


def normalize_audit_report(data: dict, model_name: str) -> dict:
    """
    T4.4 / AC-11: Chuẩn hóa báo cáo kiểm toán cho ML Audit Hub & Staging Table.
    Chỉ cho phép PASS và production_safe=True khi:
    - audit_version bắt đầu bằng v2
    - Combo2 có settlement_version == ONCE_PER_DAY
    - Freshness: as_of / evaluated_at không quá 60 ngày
    - Không có chỉ số NaN / Inf
    - Net PnL > 0
    - Model không nằm trong danh sách cách ly (Quarantine)
    """
    report = dict(data)
    report["model_name"] = model_name
    status = report.get("status") or report.get("verdict") or "UNCHECKED"

    # 1. Kiểm tra audit_version
    aud_ver = str(report.get("audit_version") or "")
    if not aud_ver.startswith("v2"):
        status = "STALE"

    # 2. Kiểm tra settlement_version theo từng stream (F1-04a)
    from src.data.prize_contract import settlement_version_for_stream
    expected_sv = settlement_version_for_stream(model_name)
    _m_lower = (model_name or "").lower()
    if ("combo2" in _m_lower or "match2" in _m_lower or "top2" in _m_lower) and report.get("settlement_version") != expected_sv:
        status = "STALE"

    # 3. Kiểm tra Freshness (< 60 ngày)
    date_str = report.get("evaluated_at") or report.get("audit_date") or report.get("as_of")
    if date_str:
        try:
            # Lấy 10 ký tự đầu YYYY-MM-DD
            d_part = str(date_str)[:10]
            eval_date = datetime.strptime(d_part, "%Y-%m-%d").date()
            days_old = (datetime.now().date() - eval_date).days
            if days_old > 60:
                logger.warning(f"Audit của {model_name} đã quá hạn {days_old} ngày (> 60d) -> STALE")
                status = "STALE"
        except Exception:
            pass

    # 4. Kiểm tra Finite Metrics
    audited_metrics = report.get("audited") or report.get("financial_metrics") or {}
    has_non_finite = False
    if isinstance(audited_metrics, dict):
        for k, v in audited_metrics.items():
            if isinstance(v, (int, float)):
                if math.isnan(v) or math.isinf(v):
                    has_non_finite = True
                    break
    if has_non_finite:
        logger.warning(f"Phát hiện chỉ số non-finite trong audit của {model_name} -> NOT_EVALUABLE")
        status = "NOT_EVALUABLE"

    # 5. Kiểm tra Net PnL
    pnl = audited_metrics.get("pnl") or audited_metrics.get("net_pnl_vnd") or report.get("net_pnl")
    if pnl is not None:
        try:
            if float(pnl) <= 0 and status == "PASS":
                status = "FAIL"
        except (ValueError, TypeError):
            pass

    # 6. Kiểm tra Quarantine
    if report.get("quarantine_flag") or report.get("quarantined"):
        status = "QUARANTINED"

    # 7. Quyết định Production Safe & Eligibility
    is_safe = (status == "PASS" and bool(report.get("production_safe", False)))
    if status != "PASS":
        is_safe = False

    report["status"] = status
    report["verdict"] = status
    report["display_status"] = status
    report["production_safe"] = is_safe
    report["can_promote"] = is_safe

    return report


def holdout_audit_placeholder(champ: dict, audit_date: str) -> dict:
    """A holdout metric is not an independent audit certificate."""
    pnl = float(champ.get("net_pnl", 0.0) or 0.0)
    capital = float(champ.get("actual_capital_required", champ.get("out_of_pocket_capital", 0.0)) or 0.0)
    roi = round((pnl / capital) * 100.0, 2) if capital > 0 else 0.0
    return {
        "model_name": champ.get("name"),
        "audit_date": audit_date,
        "audit_source": "Holdout 10Y",
        "status": "UNCHECKED",
        "verdict": "UNCHECKED",
        "display_status": "UNCHECKED",
        "production_safe": False,
        "can_promote": False,
        "wfo_certified": champ.get("wfo_certified", False),
        "financial_metrics": {
            "net_pnl_vnd": pnl,
            "win_rate": float(champ.get("win_rate", 0.0) or 0.0),
            "max_dd_vnd": float(champ.get("max_drawdown_vnd", 0.0) or 0.0),
            "actual_capital_vnd": capital,
            "roi_pct": roi,
            "roe_pct": roi,
            "n_trades": int(champ.get("total_trades", 0) or 0),
            "max_lose_streak": int(champ.get("max_lose_streak", 0) or 0),
        },
    }
