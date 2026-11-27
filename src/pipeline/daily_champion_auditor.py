"""
daily_champion_auditor.py — Automated Daily Champion Auditor Daemon (v2.0)
==========================================================================
Daemon tự động giám sát thư mục models_champion/ và kích hoạt bài kiểm toán độc lập:
1. WATCH MODE (--watch): Theo dõi real-time, phát hiện *_threshold.json mới -> audit ngay.
2. DAILY MODE (--daily): Chạy kiểm tra các Champion mới trong 24h qua (tích hợp Scheduler).
3. FULL MODE (--full): Audit toàn bộ kho vũ khí Champions sau các vòng Cloud Train lớn.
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [AUDITOR] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("champion_auditor")

CHAMPION_DIR    = ROOT / "models_champion"
AUDIT_LOG       = ROOT / "docs" / "reports" / "auto_audit.log"
AUDIT_STATE     = ROOT / ".abi_cache" / "tmp" / "auditor_state.json"
POLL_INTERVAL   = 60   # giây (trong Watch mode)


def safe_print(*args, **kwargs):
    """In ra stdout an toan tren Windows / Linux."""
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        text = " ".join(str(a) for a in args)
        clean_text = text.encode("ascii", "replace").decode("ascii")
        print(clean_text, **kwargs)


# -----------------------------------------------------------------------
# State Management
# -----------------------------------------------------------------------
def load_state() -> dict:
    """Tải danh sách các model đã được kiểm toán trước đó."""
    AUDIT_STATE.parent.mkdir(parents=True, exist_ok=True)
    if AUDIT_STATE.exists():
        try:
            return json.loads(AUDIT_STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"audited_files": [], "last_run": None}


def save_state(state: dict):
    """Lưu trạng thái kiểm toán."""
    AUDIT_STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_shadow_models() -> set:
    """Đọc danh sách model đang ở chế độ SHADOW từ config/trade_champions.json (Read shadow_models SSoT)."""
    cfg_path = ROOT / "config" / "trade_champions.json"
    if not cfg_path.exists():
        return set()
    try:
        cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
        return {
            s["model"] if isinstance(s, dict) else str(s)
            for s in cfg_data.get("shadow_models", [])
            if s
        }
    except Exception:
        return set()


# -----------------------------------------------------------------------
# Core Audit Execution (v2 RealityGapEvaluator — R1-OPS-02)
# -----------------------------------------------------------------------
def run_audit_for_model(model_name: str) -> dict:
    """Chạy kiểm toán v2 qua RealityGapEvaluator thay cho CLI legacy --model --save."""
    thr_path = CHAMPION_DIR / f"{model_name}_threshold.json"
    if not thr_path.exists():
        return {"status": "ERROR", "output": f"Không tìm thấy {thr_path}", "returncode": 1}

    try:
        from src.strategy.reality_gap_evaluator import RealityGapEvaluator

        evaluator = RealityGapEvaluator(staging_dir=str(CHAMPION_DIR))
        audit_res = evaluator.evaluate_candidate(str(thr_path), days=90)
        if not isinstance(audit_res, dict) or not audit_res.get("audit_version"):
            return {
                "status": "ERROR",
                "output": f"RealityGapEvaluator trả về kết quả không hợp lệ cho {model_name}",
                "returncode": 1,
            }
        sim = audit_res.get("sandbox_simulated", {})
        summary_msg = (
            f"v2 status={audit_res.get('status')} sv={audit_res.get('settlement_version')} "
            f"pnl={sim.get('pnl')} trades={sim.get('trades')}"
        )
        return {"status": "OK", "output": summary_msg, "returncode": 0, "audit_result": audit_res}
    except Exception as e:
        return {"status": "ERROR", "output": str(e), "returncode": -1}


def read_audit_result(model_name: str) -> dict:
    """Đọc file _audit.json sau khi audit xong."""
    audit_file = CHAMPION_DIR / f"{model_name}_audit.json"
    if audit_file.exists():
        try:
            return json.loads(audit_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


# -----------------------------------------------------------------------
# Telegram Alert & Notifications
# -----------------------------------------------------------------------
def send_telegram_alert(message: str):
    """Gửi cảnh báo Telegram nếu có Champion vi phạm an toàn tài chính."""
    try:
        from src.pipeline.notifications import send_telegram_message
        send_telegram_message(f"🚨 [CHAMPION AUDITOR ALARM]\n{message}")
    except Exception as e:
        logger.warning(f"Không gửi được Telegram: {e}")


def write_log(model_name: str, status: str, details: str):
    """Ghi log vào file docs/reports/auto_audit.log."""
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{status}] {model_name} — {details}\n"
    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(line)
    logger.info(line.strip())


# -----------------------------------------------------------------------
# Champion Processing Logic
# -----------------------------------------------------------------------
REAUDIT_MAX_AGE_DAYS = int(os.environ.get("CHAMPION_REAUDIT_MAX_AGE_DAYS", "14"))


def _is_audit_stale(model_name: str, max_age_days: int = REAUDIT_MAX_AGE_DAYS) -> bool:
    """Return True if _audit.json is missing, non-v2, or older than max_age_days (Kiểm tra hạn audit)."""
    audit_path = CHAMPION_DIR / f"{model_name}_audit.json"
    if not audit_path.exists():
        return True
    try:
        with open(audit_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("audit_version") != "v2":
            return True
        as_of_str = data.get("as_of") or data.get("audited_at", "")[:10]
        if not as_of_str:
            return True
        as_of_dt = datetime.strptime(str(as_of_str)[:10], "%Y-%m-%d")
        return (datetime.now() - as_of_dt).days >= max_age_days
    except Exception:
        return True


def find_new_champions(since_dt: datetime, audited_set: set) -> list:
    """Tìm tất cả file threshold mới hơn since_dt, chưa kiểm toán, hoặc đã quá hạn re-audit."""
    active_selected = set()
    quarantined_set = set()
    cfg_path = ROOT / "config" / "trade_champions.json"
    if cfg_path.exists():
        try:
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            active_selected = set(cfg_data.get("selected_models", []))
            quarantined_set = {
                q["model"] if isinstance(q, dict) else str(q)
                for q in cfg_data.get("quarantined", [])
            }
        except Exception:
            pass

    new_files = []
    for f in CHAMPION_DIR.glob("*_threshold.json"):
        if "_audit" in f.name:
            continue
        model_name = f.name.replace("_threshold.json", "")
        if model_name in quarantined_set:
            continue

        # Quarantine tiny/corrupt weight artifacts (< 64B) safely (Cách ly file lỗi < 64 bytes)
        model_candidates = [CHAMPION_DIR / f"{model_name}{ext}" for ext in (".joblib", ".json", ".ubj", ".pkl")]
        existing_models = [p for p in model_candidates if p.exists()]
        if not existing_models or all(p.stat().st_size < 64 for p in existing_models):
            logger.error(f"[CORRUPT-ARTIFACT] {model_name} has missing or <64B model weight -> quarantining")
            _quarantine_model(model_name)
            continue

        mtime = datetime.fromtimestamp(f.stat().st_mtime)
        is_active = (model_name in active_selected) or any(s and s in model_name for s in active_selected)
        is_active_stale = is_active and _is_audit_stale(model_name)
        if model_name not in audited_set or mtime > since_dt or is_active_stale:
            new_files.append((model_name, mtime))

    new_files.sort(key=lambda x: x[1], reverse=True)
    return new_files


def _quarantine_model(model_name: str):
    """Bỏ tick model khỏi config/trade_champions.json và lưu lý do cách ly.
    
    Idempotent: Nếu model đã có trong quarantine list hoặc thuộc shadow_models, không cách ly nhầm.
    """
    if model_name in _load_shadow_models():
        logger.info(f"[QUARANTINE-GUARD] Bỏ qua cách ly {model_name} vì đang nằm trong shadow_models.")
        return
    config_path = ROOT / "config" / "trade_champions.json"
    if not config_path.exists():
        return
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        selected = cfg.get("selected_models", [])
        if model_name in selected:
            selected.remove(model_name)
        cfg["selected_models"] = selected
        # --- BUG FIX: Idempotency guard — chỉ append nếu chưa có trong danh sách ---
        existing_quarantined = {q["model"] for q in cfg.get("quarantined", [])}
        if model_name not in existing_quarantined:
            cfg.setdefault("quarantined", []).append({
                "model": model_name,
                "quarantined_at": datetime.now().isoformat(),
                "reason": "daily_audit_fail"
            })
        else:
            logger.warning(f"[QUARANTINE] Model {model_name} đã có trong danh sách cách ly — bỏ qua duplicate")
            # Vẫn ghi file để cập nhật selected_models nếu cần
        # Atomic write
        tmp_file = str(config_path) + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        os.replace(tmp_file, str(config_path))
        logger.warning(f"[QUARANTINE] Model {model_name} đã bị bỏ tick tự động khỏi trade_champions.json")
    except Exception as e:
        logger.error(f"[QUARANTINE] Lỗi khi cách ly model {model_name}: {e}")


def process_champion(model_name: str) -> str:
    """Xử lý kiểm toán v2 cho 1 Champion model với Shadow & Positive-OOS Quarantine Guard."""
    logger.info(f"Đang kiểm toán v2: {model_name}")
    run_result = run_audit_for_model(model_name)

    if run_result["status"] in ("TIMEOUT", "ERROR"):
        write_log(model_name, "ERROR", run_result["output"][:200])
        return "ERROR"

    audit_data = run_result.get("audit_result") or read_audit_result(model_name)
    status = audit_data.get("status", "UNKNOWN")
    max_diff = float(audit_data.get("max_diff_pct") or 0.0)
    issues = list(audit_data.get("issues") or audit_data.get("bug_patterns") or [])
    prod_safe = bool(audit_data.get("production_safe", False))
    sim = audit_data.get("sandbox_simulated") or audit_data.get("audited") or {}
    sim_pnl = sim.get("pnl")
    sim_wr = sim.get("win_rate", 0.0)
    sim_dd = sim.get("max_drawdown_vnd", 0.0)

    detail = f"Status={status} | PnL={sim_pnl} | WR={sim_wr}% | ProductionSafe={prod_safe}"
    if issues:
        detail += f" | Issues: {'; '.join(str(x) for x in issues)}"
    write_log(model_name, status, detail)

    # Shadow & Positive-OOS Guard (R1-OPS-02): không cách ly shadow_models hoặc model đang có OOS dương không lỗi schema
    shadow_set = _load_shadow_models()
    blocking_tokens = ("CORRUPT", "SCHEMA_DRIFT", "QUARANTINED", "MISSING_MODEL")
    has_blocking_integrity_issue = any(
        any(tok in str(it).upper() for tok in blocking_tokens) for it in issues
    )
    has_positive_sandbox = (sim_pnl is not None and float(sim_pnl) > 0.0)

    if status == "FAIL":
        if model_name in shadow_set:
            logger.info(f"[SHADOW-GUARD] {model_name} thuộc shadow_models -> giữ chế độ SHADOW, không cách ly.")
        elif has_positive_sandbox and not has_blocking_integrity_issue:
            logger.warning(
                f"[POSITIVE-OOS-GUARD] {model_name} có Sandbox PnL dương ({sim_pnl:,.0f}đ) và không lỗi schema -> giữ để kiểm tra thay vì cách ly tự động."
            )
        else:
            alert_msg = (
                f"❌ CHAMPION AUDIT FAILED (v2)!\n"
                f"• Model: {model_name}\n"
                f"• Sandbox 90d PnL: {float(sim_pnl or 0):,.0f}đ | WinRate: {float(sim_wr or 0):.2f}%\n"
                f"• Max DD VND: {float(sim_dd or 0):,.0f}đ\n"
                f"• Vấn đề: {', '.join(str(x) for x in issues) if issues else 'Không đạt tiêu chuẩn kiểm toán v2'}\n"
                f"• Trạng thái: ĐÃ CÁCH LY KHỎI PRODUCTION (Gỡ tick trade_champions.json)"
            )
            send_telegram_alert(alert_msg)
            _quarantine_model(model_name)
            logger.warning(f"[FAIL] {model_name} — Đã gửi cảnh báo Telegram & cách ly.")

    elif status == "WARN":
        logger.warning(f"[WARN] {model_name} — Cảnh báo ({max_diff:.1f}%), cần theo dõi thêm")

    return status


# -----------------------------------------------------------------------
# Modes: Watch, Daily, Full
# -----------------------------------------------------------------------
def run_watch_mode(poll_interval: int = POLL_INTERVAL):
    """Giám sát thư mục models_champion liên tục (real-time daemon)."""
    logger.info(f"[WATCH MODE] Bắt đầu theo dõi thư mục: {CHAMPION_DIR}")
    state = load_state()
    audited_set = set(state.get("audited_files", []))
    since_dt = datetime.now() - timedelta(seconds=poll_interval * 2)

    while True:
        try:
            new_champions = find_new_champions(since_dt, audited_set)
            if new_champions:
                logger.info(f"[WATCH] Phát hiện {len(new_champions)} Champion mới cần kiểm toán...")
                for model_name, _ in new_champions:
                    result = process_champion(model_name)
                    if result in {"PASS", "WARN", "FAIL"}:
                        audited_set.add(model_name)
                    state["audited_files"] = list(audited_set)
                    state["last_run"] = datetime.now().isoformat()
                    save_state(state)

            since_dt = datetime.now() - timedelta(seconds=poll_interval + 5)
            time.sleep(poll_interval)
        except KeyboardInterrupt:
            logger.info("[WATCH] Đã dừng daemon.")
            break
        except Exception as e:
            logger.error(f"[WATCH] Lỗi vòng lặp: {e}")
            time.sleep(30)


def run_daily_mode(since_hours: int = 25):
    """Kiểm tra 1 lần các Champion mới trong N giờ qua."""
    logger.info(f"[DAILY MODE] Kiểm toán các Champion trong {since_hours} giờ qua...")
    state = load_state()
    audited_set = set(state.get("audited_files", []))
    since_dt = datetime.now() - timedelta(hours=since_hours)

    new_champions = find_new_champions(since_dt, audited_set)
    if not new_champions:
        logger.info("[DAILY] Không có Champion mới nào cần kiểm toán.")
        write_log("SYSTEM", "INFO", f"Daily audit: Không có Champion mới trong {since_hours}h qua")
        return {}

    summary = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0, "ERROR": 0}
    for model_name, _ in new_champions:
        res = process_champion(model_name)
        summary[res] = summary.get(res, 0) + 1
        if res in {"PASS", "WARN", "FAIL"}:
            audited_set.add(model_name)
        state["audited_files"] = list(audited_set)
        state["last_run"] = datetime.now().isoformat()
        save_state(state)

    summary_str = " | ".join(f"{k}={v}" for k, v in summary.items() if v > 0)
    write_log("SYSTEM", "SUMMARY", f"Daily audit hoàn tất: {summary_str}")
    logger.info(f"[DAILY] Hoàn tất: {summary_str}")
    return summary


def run_full_mode():
    """Kiểm toán toàn bộ kho vũ khí Champions."""
    logger.info("[FULL MODE] Bắt đầu kiểm toán toàn bộ Champions...")
    all_files = list(CHAMPION_DIR.glob("*_threshold.json"))
    summary = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0, "ERROR": 0}
    state = load_state()
    audited_set = set(state.get("audited_files", []))

    for f in all_files:
        model_name = f.name.replace("_threshold.json", "")
        res = process_champion(model_name)
        summary[res] = summary.get(res, 0) + 1
        if res in {"PASS", "WARN", "FAIL"}:
            audited_set.add(model_name)

    state["audited_files"] = list(audited_set)
    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    summary_str = " | ".join(f"{k}={v}" for k, v in summary.items() if v > 0)
    logger.info(f"[FULL] Hoàn tất kiểm toán toàn bộ: {summary_str}")
    return summary


# -----------------------------------------------------------------------
# CLI Entry Point
# -----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Daily Champion Auditor Daemon (v2.0)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--watch", action="store_true", help="Chạy chế độ Daemon giám sát liên tục")
    group.add_argument("--daily", action="store_true", help="Chạy 1 lần theo lịch trình hàng ngày")
    group.add_argument("--full", action="store_true", help="Kiểm toán toàn bộ Champions trong thư mục")
    parser.add_argument("--since-hours", type=int, default=25, help="Thời gian lookback (giờ) cho Daily mode")
    parser.add_argument("--poll", type=int, default=POLL_INTERVAL, help="Chu kỳ poll (giây) cho Watch mode")
    args = parser.parse_args()

    if args.watch:
        run_watch_mode(poll_interval=args.poll)
        return 0
    elif args.full:
        summary = run_full_mode()
    else:
        summary = run_daily_mode(since_hours=args.since_hours)
    return 1 if any(count for status, count in summary.items() if status not in {"PASS", "WARN", "FAIL"}) else 0


if __name__ == "__main__":
    raise SystemExit(main())
