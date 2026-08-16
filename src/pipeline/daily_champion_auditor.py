"""
daily_champion_auditor.py
=========================
Daemon tu dong kiem tra Champion moi va chay Audit hang ngay.

Che do hoat dong:
1. WATCH MODE (--watch): Theo doi thu muc models_champion/ real-time.
   Khi co *_threshold.json moi -> tu dong audit luon.
2. DAILY MODE (--daily): Chay mot lan, audit tat ca Champions moi tu ngay hom qua.
   Dung de lich trinh voi Task Scheduler Windows hoac cron job.

Usage:
    # Chay daemon theo doi (real-time)
    python -m src.pipeline.daily_champion_auditor --watch

    # Chay kiem tra mot lan (dung voi scheduler)
    python -m src.pipeline.daily_champion_auditor --daily

    # Kiem tra bao nhieu champion moi tu N gio truoc
    python -m src.pipeline.daily_champion_auditor --daily --since-hours 24
"""

import sys
import os
import time
import json
import logging
import argparse
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

# Bootstrap
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [AUDITOR] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("champion_auditor")

CHAMPION_DIR    = ROOT / "models_champion"
AUDIT_LOG       = ROOT / "docs" / "reports" / "auto_audit.log"
AUDIT_STATE     = ROOT / ".abi_cache" / "tmp" / "auditor_state.json"
POLL_INTERVAL   = 60   # giay: check thu muc moi bao nhieu giay (Watch mode)

# -----------------------------------------------------------------------
# State Management: Track cac file da audit roi
# -----------------------------------------------------------------------
def load_state() -> dict:
    """Load danh sach cac file da duoc audit truoc do."""
    AUDIT_STATE.parent.mkdir(parents=True, exist_ok=True)
    if AUDIT_STATE.exists():
        try:
            return json.loads(AUDIT_STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"audited_files": [], "last_run": None}


def save_state(state: dict):
    """Luu state."""
    AUDIT_STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


# -----------------------------------------------------------------------
# Core: Chay audit cho 1 model qua subprocess
# -----------------------------------------------------------------------
def run_audit_for_model(model_name: str) -> dict:
    """
    Goi script audit_champion_gene.py cho model_name.
    Returns: {"status": "OK/FAIL/ERROR", "output": "..."}
    """
    cmd = [
        sys.executable, "-m", "src.scripts.audit_champion_gene",
        "--model", model_name, "--save"
    ]
    try:
        result = subprocess.run(
            cmd, cwd=str(ROOT),
            capture_output=True, text=True, timeout=120,
            encoding="utf-8"
        )
        output = result.stdout + result.stderr
        status = "OK" if result.returncode == 0 else "ERROR"
        return {"status": status, "output": output, "returncode": result.returncode}
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "output": "Audit bi timeout sau 120 giay", "returncode": -1}
    except Exception as e:
        return {"status": "ERROR", "output": str(e), "returncode": -1}


# -----------------------------------------------------------------------
# Core: Doc ket qua audit tu file JSON (do audit script tao ra)
# -----------------------------------------------------------------------
def read_audit_result(model_name: str) -> dict:
    """Doc file _audit.json cua model sau khi audit xong."""
    audit_file = CHAMPION_DIR / f"{model_name}_audit.json"
    if audit_file.exists():
        try:
            return json.loads(audit_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


# -----------------------------------------------------------------------
# Telegram Alert
# -----------------------------------------------------------------------
def send_telegram_alert(message: str):
    """Gui canh bao qua Telegram neu co ket qua FAIL."""
    try:
        from src.pipeline.notifications import send_telegram_message
        send_telegram_message(f"[CHAMPION AUDITOR]\n{message}")
    except Exception as e:
        logger.warning(f"Khong gui duoc Telegram: {e}")


# -----------------------------------------------------------------------
# Log Writer
# -----------------------------------------------------------------------
def write_log(model_name: str, status: str, details: str):
    """Them 1 dong vao file auto_audit.log."""
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{status}] {model_name} — {details}\n"
    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(line)
    logger.info(line.strip())


# -----------------------------------------------------------------------
# Main Logic: Process new champions
# -----------------------------------------------------------------------
def find_new_champions(since_dt: datetime, audited_set: set) -> list:
    """Tim tat ca file *_threshold.json moi hon since_dt va chua duoc audit."""
    new_files = []
    for f in CHAMPION_DIR.glob("*_threshold.json"):
        # Khong phai audit file
        if "_audit" in f.name:
            continue
        model_name = f.name.replace("_threshold.json", "")
        # Check: chua audit hoac file moi hon since_dt
        mtime = datetime.fromtimestamp(f.stat().st_mtime)
        if model_name not in audited_set or mtime > since_dt:
            new_files.append((model_name, mtime))

    # Sort theo thoi gian tao (moi nhat truoc)
    new_files.sort(key=lambda x: x[1], reverse=True)
    return new_files


def process_champion(model_name: str) -> str:
    """
    Xu ly 1 Champion: chay audit -> doc ket qua -> alert neu FAIL.
    Returns: "PASS" / "WARN" / "FAIL" / "SKIP" / "ERROR"
    """
    logger.info(f"Auditing: {model_name}")
    run_result = run_audit_for_model(model_name)

    if run_result["status"] in ("TIMEOUT", "ERROR"):
        write_log(model_name, "ERROR", run_result["output"][:200])
        return "ERROR"

    # Doc ket qua tu file JSON
    audit_data = read_audit_result(model_name)
    status = audit_data.get("status", "UNKNOWN")
    max_diff = audit_data.get("max_diff_pct", 0)
    bugs = audit_data.get("bug_patterns", [])
    prod_safe = audit_data.get("production_safe", True)

    # Log
    detail = f"Diff={max_diff:.1f}% | ProductionSafe={prod_safe}"
    if bugs:
        detail += f" | Bugs: {'; '.join(bugs)}"
    write_log(model_name, status, detail)

    # Alert neu FAIL
    if status == "FAIL":
        alert_msg = (
            f"CHAMPION AUDIT FAIL!\n"
            f"Model: {model_name}\n"
            f"Max Diff: {max_diff:.1f}%\n"
            f"Bug patterns: {', '.join(bugs) if bugs else 'Unknown'}\n"
            f"ProductionSafe: FALSE\n"
            f"Action: /debug {model_name}"
        )
        send_telegram_alert(alert_msg)
        logger.warning(f"[FAIL] {model_name} — ALERT SENT")

    elif status == "WARN":
        logger.warning(f"[WARN] {model_name} — Diff cao ({max_diff:.1f}%), can xem xet")

    return status


# -----------------------------------------------------------------------
# Watch Mode: Polling loop
# -----------------------------------------------------------------------
def run_watch_mode(poll_interval: int = POLL_INTERVAL):
    """
    Theo doi thu muc models_champion/ lien tuc.
    Cu poll_interval giay kiem tra 1 lan.
    """
    logger.info(f"[WATCH MODE] Bat dau theo doi: {CHAMPION_DIR}")
    logger.info(f"[WATCH MODE] Poll interval: {poll_interval}s | Log: {AUDIT_LOG}")

    state = load_state()
    audited_set = set(state.get("audited_files", []))
    since_dt = datetime.now() - timedelta(seconds=poll_interval * 2)

    while True:
        try:
            new_champions = find_new_champions(since_dt, audited_set)

            if new_champions:
                logger.info(f"[WATCH] Tim thay {len(new_champions)} Champion moi/chua audit")
                for model_name, mtime in new_champions:
                    result_status = process_champion(model_name)
                    audited_set.add(model_name)
                    state["audited_files"] = list(audited_set)
                    state["last_run"] = datetime.now().isoformat()
                    save_state(state)

            # Truot cua so thoi gian
            since_dt = datetime.now() - timedelta(seconds=poll_interval + 5)
            time.sleep(poll_interval)

        except KeyboardInterrupt:
            logger.info("[WATCH] Nhan Ctrl+C, dang thoat...")
            break
        except Exception as e:
            logger.error(f"[WATCH] Loi vong lap: {e}")
            time.sleep(30)


# -----------------------------------------------------------------------
# Daily Mode: Chay mot lan tat ca models moi
# -----------------------------------------------------------------------
def run_daily_mode(since_hours: int = 25):
    """
    Chay mot lan, audit tat ca Champions moi tu since_hours gio truoc.
    Dung de chay voi Windows Task Scheduler hoac cron.
    """
    logger.info(f"[DAILY MODE] Audit Champions moi trong {since_hours}h qua...")
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)

    state     = load_state()
    audited_set = set(state.get("audited_files", []))
    since_dt  = datetime.now() - timedelta(hours=since_hours)

    new_champions = find_new_champions(since_dt, audited_set)

    if not new_champions:
        logger.info("[DAILY] Khong co Champion moi nao can audit.")
        write_log("SYSTEM", "INFO", f"Daily audit: Khong co champion moi trong {since_hours}h qua")
        return

    logger.info(f"[DAILY] Se audit {len(new_champions)} models...")
    summary = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0, "ERROR": 0}

    for model_name, mtime in new_champions:
        result_status = process_champion(model_name)
        summary[result_status] = summary.get(result_status, 0) + 1
        audited_set.add(model_name)

    # Luu state
    state["audited_files"] = list(audited_set)
    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    # Tong ket
    summary_str = " | ".join(f"{k}={v}" for k, v in summary.items() if v > 0)
    write_log("SYSTEM", "SUMMARY", f"Daily audit xong: {summary_str}")
    logger.info(f"[DAILY] Hoan thanh: {summary_str}")

    if summary.get("FAIL", 0) > 0:
        send_telegram_alert(
            f"Daily Champion Audit: {summary.get('FAIL', 0)} model FAIL!\n"
            f"Tong ket: {summary_str}\n"
            f"Xem chi tiet: {AUDIT_LOG}"
        )


# -----------------------------------------------------------------------
# Entry Point
# -----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Daily Champion Auditor Daemon — DinhSo")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--watch", action="store_true",
                       help="Che do theo doi real-time (daemon, chay lien tuc)")
    group.add_argument("--daily", action="store_true",
                       help="Chay kiem tra 1 lan (dung voi scheduler)")
    parser.add_argument("--since-hours", type=int, default=25,
                        help="Thoi gian look-back tinh gio (mac dinh: 25h)")
    parser.add_argument("--poll", type=int, default=POLL_INTERVAL,
                        help=f"Khoang cach poll (giay) trong Watch Mode (mac dinh: {POLL_INTERVAL}s)")
    args = parser.parse_args()

    if args.watch:
        run_watch_mode(poll_interval=args.poll)
    elif args.daily:
        run_daily_mode(since_hours=args.since_hours)
    else:
        # Mac dinh: Daily mode
        logger.info("Khong chi ro mode, dung Daily mode mac dinh...")
        run_daily_mode(since_hours=args.since_hours)


if __name__ == "__main__":
    main()
