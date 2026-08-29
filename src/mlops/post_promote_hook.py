"""
post_promote_hook.py — Resumable Post-Promote Pipeline (v1.0)
=============================================================
Được gọi TỰ ĐỘNG sau khi promote champion vào models_champion/.
Chạy 4 stages: holdout_refresh → audit → quarantine_check → inference
Tính chất: Resumable (tiếp tục từ stage bị crash), Idempotent (no double-run).
"""
import os
import sys
import json
import logging
import subprocess
from pathlib import Path

from filelock import Timeout

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
logger = logging.getLogger(__name__)

from src.mlops.pipeline_state import (
    next_pending_stage, mark_stage, get_lock, STAGES,
    _hash_to_model_name, load_state
)


def _alert_telegram(message: str):
    """Gửi cảnh báo pipeline qua Telegram."""
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(f"🔴 [POST-PROMOTE HOOK]\n{message}")
    except Exception as e:
        logger.warning(f"Không gửi được Telegram: {e}")


def _quarantine_model(model_name: str):
    """Bỏ tick model khỏi config/trade_champions.json + ghi log quarantine."""
    from src.mlops.pipeline_state import _atomic_write
    config_path = str(ROOT / "config" / "trade_champions.json")
    if not os.path.exists(config_path):
        logger.warning(f"[QUARANTINE] Không tìm thấy {config_path}")
        return
    try:
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)
        selected = cfg.get("selected_models", [])
        if model_name in selected:
            selected.remove(model_name)
        cfg["selected_models"] = selected
        cfg.setdefault("quarantined", []).append({
            "model": model_name,
            "quarantined_at": __import__("datetime").datetime.now().isoformat(),
            "reason": "audit_fail_post_promote"
        })
        _atomic_write(config_path, cfg)
        logger.warning(f"[QUARANTINE] {model_name} đã bị bỏ tick khỏi trade_champions.json")
    except Exception as e:
        logger.error(f"[QUARANTINE] Lỗi khi quarantine {model_name}: {e}")


def _stage_holdout_refresh(champion_hash: str):
    """Stage 1: Refresh holdout_results.json sau promote."""
    subprocess.run(
        [sys.executable, "-m", "src.scripts.report_mlops_v2_top10"],
        cwd=str(ROOT), check=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)}
    )


def _stage_audit(champion_hash: str):
    """Stage 2: Chạy audit cho champion trong 2 giờ qua."""
    subprocess.run(
        [sys.executable, "-m", "src.pipeline.daily_champion_auditor",
         "--daily", "--since-hours", "2"],
        cwd=str(ROOT), check=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)}
    )


def _stage_quarantine_check(champion_hash: str):
    """Stage 3: Đọc kết quả audit, quarantine nếu FAIL."""
    try:
        model_name = _hash_to_model_name(champion_hash, root_dir=str(ROOT))
        audit_file = ROOT / "models_champion" / f"{model_name}_audit.json"
        if audit_file.exists():
            data = json.loads(audit_file.read_text(encoding="utf-8"))
            if data.get("status") == "FAIL":
                _quarantine_model(model_name)
                raise RuntimeError(
                    f"Model {model_name} audit FAIL (bugs={data.get('bug_patterns')}) "
                    f"— đã quarantine, dừng pipeline"
                )
    except RuntimeError:
        raise
    except Exception as e:
        logger.warning(f"[QUARANTINE_CHECK] Không đọc được audit result: {e} — bỏ qua")


def _stage_inference(champion_hash: str):
    """Stage 4: Chạy inference sinh số trade với champion mới."""
    subprocess.run(
        [sys.executable, "-m", "src.scripts.ml_inference_runner"],
        cwd=str(ROOT), check=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)}
    )


_STAGE_RUNNERS = {
    "holdout_refresh":  _stage_holdout_refresh,
    "audit":            _stage_audit,
    "quarantine_check": _stage_quarantine_check,
    "inference":        _stage_inference,
}


def run_post_promote_hook(champion_hash: str):
    """
    Resumable post-promote pipeline.
    - Nếu crash ở stage N -> restart tiếp tục từ stage N (không chạy lại từ đầu).
    - Idempotent: gọi 2 lần song song -> lần 2 no-op (file lock).
    - Default-safe: champion không được trade cho đến khi pipeline hoàn tất.
    """
    logger.info(f"[POST-PROMOTE] Bắt đầu pipeline cho champion_hash={champion_hash}")
    try:
        with get_lock(champion_hash):
            while (stage := next_pending_stage(champion_hash)) is not None:
                logger.info(f"[POST-PROMOTE] Đang chạy stage: {stage}")
                try:
                    mark_stage(champion_hash, stage, "running")
                    _STAGE_RUNNERS[stage](champion_hash)
                    mark_stage(champion_hash, stage, "done")
                    logger.info(f"[POST-PROMOTE] ✅ Stage '{stage}' hoàn tất")
                except Exception as e:
                    mark_stage(champion_hash, stage, "failed")
                    msg = f"Pipeline stuck tại stage='{stage}' hash={champion_hash}: {e}"
                    logger.error(f"[POST-PROMOTE] ❌ {msg}")
                    _alert_telegram(msg)
                    break  # Dừng, không bỏ qua stage lỗi
            else:
                logger.info(f"[POST-PROMOTE] ✅ Toàn bộ pipeline hoàn tất cho {champion_hash}")
    except Timeout:
        logger.info(
            f"[POST-PROMOTE] Hook {champion_hash} đang chạy ở process khác "
            f"— idempotency guard kích hoạt, bỏ qua."
        )
