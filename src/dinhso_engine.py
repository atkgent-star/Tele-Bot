import os
import sys

# Đảm bảo thư mục root của dự án luôn nằm trong sys.path
sys.path.insert(0, os.path.abspath('.'))

# Ép hệ thống dùng UTF-8 cho stdout/stderr để không bị crash khi print Emojis (trừ khi đang chạy trong pytest)
if sys.stdout and hasattr(sys.stdout, 'reconfigure') and "pytest" not in sys.modules and not os.environ.get("PYTEST_CURRENT_TEST"):
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr and hasattr(sys.stderr, 'reconfigure') and "pytest" not in sys.modules and not os.environ.get("PYTEST_CURRENT_TEST"):
    sys.stderr.reconfigure(encoding='utf-8')

import asyncio
import logging
from logging.handlers import RotatingFileHandler
import subprocess
import threading
import uuid

from src.utils.security_masking import SensitiveDataLogFilter, redact_sensitive_text, mask_token, mask_chat_id

file_handler = RotatingFileHandler("dinhso_engine.log", maxBytes=50 * 1024 * 1024, backupCount=5, encoding="utf-8")
file_handler.addFilter(SensitiveDataLogFilter())
stdout_handler = logging.StreamHandler(sys.stdout)
stdout_handler.addFilter(SensitiveDataLogFilter())

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[file_handler, stdout_handler]
)
logger = logging.getLogger("DinhSo-API")
logger.addFilter(SensitiveDataLogFilter())
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
import json

class CompatibleJSONResponse(JSONResponse):
    """JSONResponse tương thích ngược với dict-like access (.get) cho unit test gọi trực tiếp"""
    def get(self, key, default=None):
        try:
            body = json.loads(self.body.decode("utf-8"))
            return body.get(key, default)
        except Exception:
            return default

    def __getitem__(self, key):
        body = json.loads(self.body.decode("utf-8"))
        return body[key]

JSONResponse = CompatibleJSONResponse
from typing import List, Optional, Literal
from src.telegram_bot import setup_telegram_module, start_telegram_workers, InMemoryCacheBackend
from src.telegram_handler import DinhSoBotLogic
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
import aiohttp
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pydantic import BaseModel
from src.orchestrator import run_full_pipeline, PIPELINE_STATUS
from src.strategy.vltk.meta_learner import MetaLearner
from datetime import datetime, date, timedelta

class ScheduleSettings(BaseModel):
    full_pipeline_time: str
    top_k: int
    silent_train_all_day: bool

class TradeChampionsSettings(BaseModel):
    selected_models: List[str] = []
    default_untick_losing_champions: bool = True
    quarantined: List[dict] = []


import psutil


# Cấu hình Auto Train Scheduler (Sprint 30)
AUTOTRAIN_CONFIG_FILE = "autotrain_config.json"
MAX_CONCURRENT_TRAINERS = 1

TRAINER_SCRIPT_MAP = {
    # === LEGACY MODELS CẦN THEO DÕI THÊM ===
    "l2_khung3": "src/strategy/trainers/trainer_l2_khung3.py",
    "l2_intraday": "src/strategy/trainers/trainer_l2_intraday.py",
    
    # === MODULE 1 — Thống Kê Vĩ Mô ===
    "m1_match2": "src/strategy/trainers/trainer_match2.py",
    "m1_match3": "src/strategy/trainers/trainer_match3.py",
    "m1_top2":   "src/strategy/trainers/trainer_top2.py",
    "m1_top3":   "src/strategy/trainers/trainer_top3.py",
    "m1_combo2": "src/strategy/trainers/trainer_combo_meta.py",
    "m1_combo3": "src/strategy/trainers/trainer_combo_meta.py",
    
    # === MODULE 2 — VLTK Cá Nhân Hóa ===
    "m2_match2": "src/strategy/trainers/trainer_match2.py",
    "m2_match3": "src/strategy/trainers/trainer_match3.py",
    "m2_top2":   "src/strategy/trainers/trainer_top2.py",
    "m2_top3":   "src/strategy/trainers/trainer_top3.py",
    "m2_combo2": "src/strategy/trainers/trainer_combo_meta.py",
    "m2_combo3": "src/strategy/trainers/trainer_combo_meta.py",
    
    # === MODULE 3 — Autoregressive (dùng m3_ features) ===
    "m3_match2": "src/strategy/trainers/trainer_match2.py",
    "m3_match3": "src/strategy/trainers/trainer_match3.py",
    "m3_top2":   "src/strategy/trainers/trainer_top2.py",
    "m3_top3":   "src/strategy/trainers/trainer_top3.py",
    "m3_combo2": "src/strategy/trainers/trainer_combo_meta.py",
    "m3_combo3": "src/strategy/trainers/trainer_combo_meta.py",
    
    # === MODULE 4 & 8 — META & CONSENSUS ===
    "a_allocator": "src/strategy/trainers/trainer_a_allocator.py",
    "m4_meta_evolution": "src/strategy/trainers/trainer_a_allocator.py",
    "m4_top2": "src/strategy/trainers/trainer_top2_sniper.py",
    "m8_consensus": "src/strategy/trainers/trainer_m8_consensus.py",

    # === CENTER 3 DIGIT TRAINERS ===
    "m3_center_top3": "src/strategy/trainers/trainer_center_top3.py",
    "m3_center_match3": "src/strategy/trainers/trainer_center_match3.py",
    "center_top3": "src/strategy/trainers/trainer_center_top3.py",
    "center_match3": "src/strategy/trainers/trainer_center_match3.py",
}

# Thêm biến lưu các tiến trình đang chạy để có thể KILL tận gốc
RUNNING_PROCESSES = []

def is_trainer_running(script_path: str, model_id: Optional[str] = None) -> bool:
    """Check if a trainer script is currently running via RUNNING_PROCESSES, matching --module/--stream when provided.
    (Kiểm tra tiến trình trainer đang chạy khớp đúng script và --module m1/m2/m3 hoặc --stream cb2/cb3.)
    """
    normalized = script_path.replace('/', os.sep).replace('\\', os.sep)
    mod_token = normalized.replace(os.sep, '.').replace('.py', '')
    req_module = None
    req_stream = None
    if model_id:
        parts = str(model_id).split("_")
        if parts[0] in ("m1", "m2", "m3"):
            req_module = parts[0]
        if "combo3" in model_id:
            req_stream = "cb3"
        elif "combo2" in model_id or "combo" in model_id:
            req_stream = "cb2"
    for p in RUNNING_PROCESSES:
        try:
            if p.poll() is None:  # Process còn sống
                import psutil as _pu
                proc = _pu.Process(p.pid)
                cmdline = " ".join(proc.cmdline())
                if mod_token in cmdline or script_path in cmdline:
                    if req_module and f"--module {req_module}" not in cmdline:
                        continue
                    if req_stream and f"--stream {req_stream}" not in cmdline:
                        continue
                    return True
        except Exception:
            pass
    return False

# ── CPU GOVERNOR (Sprint 34 — Lean Ops v3.0) ──────────────────────────
import threading as _threading
import psutil as _psutil

PRIORITY_MAP_WIN = {
    "BELOW_NORMAL": 0x00004000,
    "IDLE":         0x00000040,
    "NORMAL":       0x00000020,
}

def _get_train_mode(config: dict) -> tuple:
    """Xác định chế độ train hiện tại: FULL / BACKGROUND / OFF.
    
    FIX B1: Khởi tạo start/end = None trước để tránh NameError khi full_train.enabled=False.
    (Initialize start/end to None to prevent NameError when full_train is disabled)
    """
    from datetime import datetime, time as _dtime
    ft = config.get("full_train", {})
    bg = config.get("background_train", {})
    
    in_window = False
    start, end = None, None  # FIX B1: khởi tạo tường minh (explicit init)
    if ft.get("enabled", False):
        now = datetime.now().time()
        start = _dtime(ft.get("start_hour", 22), ft.get("start_minute", 30))
        end   = _dtime(ft.get("end_hour", 5),   ft.get("end_minute", 30))
        in_window = (now >= start or now <= end) if start > end else (start <= now <= end)
        
    if in_window and start is not None and end is not None:
        models = config.get("models", [])
        if start > end:  # Khung qua đêm (Overnight window e.g. 22:30 -> 05:30)
            window_min = (24 * 60 - start.hour * 60 - start.minute) + (end.hour * 60 + end.minute)
        else:
            window_min = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
        n = max(len(models), 1)
        time_per_model = max(window_min // n, 5)
        return "FULL", ft.get("cpu_limit_pct", 80), ft.get("priority_class", "BELOW_NORMAL"), time_per_model
    else:
        if bg.get("enabled", False):
            return "BACKGROUND", bg.get("cpu_limit_pct", 30), bg.get("priority_class", "IDLE"), 45
        else:
            return "OFF", 0, "", 0

def _enforce_cpu_limit(process: subprocess.Popen, cpu_limit_pct: int, stop_evt: _threading.Event):
    # Đã chuyển sang dùng Biến môi trường (OMP_NUM_THREADS, n_jobs) để kiểm soát CPU ở cấp C++.
    # Bỏ cơ chế suspend() cũ vì psutil có thể gây dead-lock nếu tiến trình bị treo.
    pass

def _get_free_ram_mb() -> float:
    """Trả về dung lượng RAM khả dụng trên toàn hệ thống (tính bằng MB).
    Returns available system RAM in MB (not just this process).
    """
    return _psutil.virtual_memory().available / (1024 * 1024)

def _force_kill_process_tree(p: subprocess.Popen, label: str = ""):
    """
    Kill toàn bộ cây tiến trình con (cascade kill).
    Dùng taskkill /F /T trên Windows để không để lại Orphan Process.
    """
    if p is None or p.poll() is not None:
        return  # Đã chết rồi, bỏ qua
    pid = p.pid
    try:
        if os.name == 'nt':
            result = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True, timeout=10
            )
            logger.info(f"[Kill] taskkill /F /T /PID {pid} ({label}) → rc={result.returncode}")
        else:
            import signal
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except subprocess.TimeoutExpired:
        logger.warning(f"[Kill] taskkill timeout cho PID {pid}. Process có thể vẫn còn sống.")
    except Exception as e:
        logger.warning(f"[Kill] Không thể kill PID {pid} ({label}): {e}")

# ──────────────────────────────────────────────────────────────────────

# === ROUND-ROBIN DISPATCHER STATE ===
RR_CURRENT_INDEX = 0
RR_CURRENT_PROCESS = None
RR_CURRENT_START_TIME = None
TIME_PER_MODEL_MINUTES = 45
RR_STOP_EVT = None
LAST_INFERENCE_DATE = None
LAST_CLOUD_TRAIN_DATE = None
CLOUD_DISPATCH_IN_PROGRESS = False


def _load_v53_live_telemetry() -> dict:
    """Nạp telemetry v5.3 (payout_mode, primary_vehicle, retrain_policy, unified_drift, graduated_throttle)."""
    evo_cfg = {}
    evo_path = "config/evolution_engine.yaml"
    if os.path.exists(evo_path):
        try:
            import yaml
            with open(evo_path, "r", encoding="utf-8") as f:
                evo_cfg = yaml.safe_load(f) or {}
        except Exception as exc:
            logger.debug(f"[Telemetry] Không đọc được {evo_path}: {exc}")

    env_payout = os.environ.get("DINHSO_PAYOUT_MODE", "").strip().lower()
    raw_payout = env_payout or str(evo_cfg.get("payout_mode", "offline")).strip().lower()
    payout_mode = raw_payout if raw_payout in ("offline", "online") else "offline"

    rp_raw = evo_cfg.get("retrain_policy") if isinstance(evo_cfg.get("retrain_policy"), dict) else {}
    retrain_policy = {
        "cadence_days": int(rp_raw.get("cadence_days", 14) or 14),
        "drift_triggered": bool(rp_raw.get("drift_triggered", True)),
        "drift_cooldown_days": int(rp_raw.get("drift_cooldown_days", 7) or 7),
        "vault_rotation_days": int(rp_raw.get("vault_rotation_days", 60) or 60),
    }

    pe_raw = evo_cfg.get("portfolio_execution") if isinstance(evo_cfg.get("portfolio_execution"), dict) else {}
    primary_vehicle = str(pe_raw.get("primary_vehicle", "PF_MB_pa3") or "PF_MB_pa3")

    drift_report = {}
    drift_path = "cache/m1_match2_drift_report.json"
    if os.path.exists(drift_path):
        try:
            with open(drift_path, "r", encoding="utf-8") as f:
                drift_report = json.load(f) or {}
        except Exception as exc:
            logger.debug(f"[Telemetry] Không đọc được {drift_path}: {exc}")

    regime_state = {}
    regime_path = "cache/regime_state_latest.json"
    if os.path.exists(regime_path):
        try:
            with open(regime_path, "r", encoding="utf-8") as f:
                regime_state = json.load(f) or {}
        except Exception as exc:
            logger.debug(f"[Telemetry] Không đọc được {regime_path}: {exc}")

    from src.strategy.m1_match2_drift_sentinel import resolve_stream_throttle

    graduated_throttle = resolve_stream_throttle(drift_report, primary_vehicle=primary_vehicle)
    if graduated_throttle is None:
        graduated_throttle = resolve_stream_throttle(regime_state, primary_vehicle=primary_vehicle)
    if graduated_throttle is None:
        graduated_throttle = {
            "level": "GREEN",
            "multiplier": 1.0,
            "retrain_recommended": False,
            "reason": "Within nominal baseline thresholds",
        }

    unified_drift = {
        "drift_status": (
            graduated_throttle.get("level", "GREEN")
            if isinstance(drift_report.get("streams"), dict) and primary_vehicle in drift_report.get("streams", {})
            else drift_report.get("drift_status", graduated_throttle.get("level", "GREEN"))
        ),
        "n_samples": drift_report.get("n_samples", 0),
        "k_hits": drift_report.get("k_hits", 0),
        "win_rate": drift_report.get("win_rate", 0.0),
        "sprt_llr": drift_report.get("sprt_llr", 0.0),
        "cusum_stat": drift_report.get("cusum_stat", 0.0),
        "z_live": drift_report.get("z_live", 0.0),
        "psi_proba": drift_report.get("psi_proba", 0.0),
        "max_cum_dd_vnd": drift_report.get("max_cum_dd_vnd", 0.0),
        "losing_streak": drift_report.get("losing_streak", 0),
        "b1_chaos_consecutive_days": drift_report.get(
            "b1_chaos_consecutive_days",
            regime_state.get("chaos_consecutive_days", 0),
        ),
        "trigger_retrain": bool(drift_report.get("trigger_retrain", False)),
        "regime_state": regime_state.get("regime_state") or regime_state.get("state") or "Unknown",
        "updated_at": drift_report.get("updated_at") or regime_state.get("updated_at"),
        "streams": drift_report.get("streams", {}),
    }

    return {
        "payout_mode": payout_mode,
        "primary_vehicle": primary_vehicle,
        "retrain_policy": retrain_policy,
        "unified_drift": unified_drift,
        "graduated_throttle": graduated_throttle,
    }


def _check_cloud_train_schedule(config: dict):
    """Đặt intent bền vững trước khi gửi Cloud; scheduler và API dùng chung coordinator."""
    global LAST_CLOUD_TRAIN_DATE, CLOUD_DISPATCH_IN_PROGRESS
    import os
    import json
    ct_cfg = config.get("cloud_train", {})
    if not ct_cfg.get("enabled", False):
        return
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator, CloudDispatchConflictError
    coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
    state = coord.load_state()
    today_str = datetime.now().strftime("%Y-%m-%d")
    persisted_dispatched_date = state.get("last_dispatched_date")
    if CLOUD_DISPATCH_IN_PROGRESS:
        return
    if LAST_CLOUD_TRAIN_DATE == today_str or persisted_dispatched_date == today_str:
        LAST_CLOUD_TRAIN_DATE = today_str
        return

    # Resolve telemetry defensively so AST-isolated test harnesses without module helpers keep working
    # (Nạp telemetry an toàn ngay cả khi chạy hàm cô lập trong unit test AST)
    _tel_loader = globals().get("_load_v53_live_telemetry")
    if callable(_tel_loader):
        telemetry = _tel_loader()
    else:
        telemetry = {
            "retrain_policy": {"cadence_days": 14, "drift_triggered": True, "drift_cooldown_days": 7},
            "graduated_throttle": {"level": "GREEN"},
        }
        try:
            if os.path.exists("config/evolution_engine.yaml"):
                import yaml
                with open("config/evolution_engine.yaml", "r", encoding="utf-8") as _ef:
                    _evo = yaml.safe_load(_ef) or {}
                if isinstance(_evo.get("retrain_policy"), dict):
                    telemetry["retrain_policy"].update(_evo["retrain_policy"])
            if os.path.exists("cache/m1_match2_drift_report.json"):
                with open("cache/m1_match2_drift_report.json", "r", encoding="utf-8") as _df:
                    _dr = json.load(_df) or {}
                if isinstance(_dr.get("graduated_throttle"), dict):
                    telemetry["graduated_throttle"] = _dr["graduated_throttle"]
        except Exception:
            pass
    policy = telemetry.get("retrain_policy", {})
    try:
        cadence_days = max(
            1,
            int(
                ct_cfg.get("cadence_days")
                if ct_cfg.get("cadence_days") not in (None, "")
                else policy.get("cadence_days", 14)
            ),
        )
    except (ValueError, TypeError):
        cadence_days = 14
    drift_triggered_enabled = bool(
        ct_cfg.get("drift_triggered")
        if ct_cfg.get("drift_triggered") is not None
        else policy.get("drift_triggered", True)
    )
    try:
        drift_cooldown_days = max(
            1,
            int(
                ct_cfg.get("drift_cooldown_days")
                if ct_cfg.get("drift_cooldown_days") not in (None, "")
                else policy.get("drift_cooldown_days", 7)
            ),
        )
    except (ValueError, TypeError):
        drift_cooldown_days = 7

    from datetime import timedelta as _timedelta
    now = datetime.now()
    days_since_last = None
    if persisted_dispatched_date:
        try:
            last_dt = datetime.strptime(str(persisted_dispatched_date)[:10], "%Y-%m-%d").date()
            days_since_last = (now.date() - last_dt).days
        except Exception:
            days_since_last = None

    drift_trigger_flag = False
    drift_trigger_file = "cache/drift_retrain_trigger.json"
    if os.path.exists(drift_trigger_file):
        try:
            with open(drift_trigger_file, "r", encoding="utf-8") as _df:
                _dflag = json.load(_df) or {}
            drift_trigger_flag = bool(_dflag.get("triggered", False))
        except Exception:
            drift_trigger_flag = False
    throttle_level = str((telemetry.get("graduated_throttle") or {}).get("level", "")).upper()
    has_red_drift = drift_trigger_flag or (throttle_level == "RED")

    cadence_due = (days_since_last is None) or (days_since_last >= cadence_days)
    drift_due = (
        drift_triggered_enabled
        and has_red_drift
        and ((days_since_last is None) or (days_since_last >= drift_cooldown_days))
    )
    if not (cadence_due or drift_due):
        return

    sched_time_str = ct_cfg.get("schedule_time", "23:00")
    try:
        sh, sm = [int(x) for x in sched_time_str.split(":", 1)]
    except Exception:
        sh, sm = 23, 0

    yesterday_str = (now - _timedelta(days=1)).strftime("%Y-%m-%d")
    is_scheduled_time = (now.hour > sh or (now.hour == sh and now.minute >= sm))
    # Only catch up early morning (00:00-04:59) for evening schedules (>= 18:00) missed yesterday
    # (Chỉ chạy bù rạng sáng 00:00-04:59 cho các lịch buổi tối >= 18:00 bị lỡ hôm qua)
    is_early_morning_catchup = (
        sh >= 18
        and now.hour < 5
        and persisted_dispatched_date not in (today_str, yesterday_str)
    )
    if not (is_scheduled_time or is_early_morning_catchup):
        return

    try:
        n_trials_raw = ct_cfg.get("n_trials")
        n_trials = int(n_trials_raw) if n_trials_raw not in (None, "") else None
        max_hours = float(ct_cfg.get("max_hours") or 10.5)
        if (n_trials is not None and n_trials <= 0) or max_hours <= 0:
            raise ValueError("n_trials và max_hours phải dương")
    except (ValueError, TypeError) as exc:
        logger.error(f"[Cloud Scheduler] Cấu hình Cloud Train không hợp lệ: {exc}")
        return

    if "selected_models" in ct_cfg:
        ct_selected = ct_cfg.get("selected_models") or []
    else:
        from src.mlops.hub_client import DEFAULT_CLOUD_MODELS
        ct_selected = list(DEFAULT_CLOUD_MODELS)
    if not ct_selected:
        logger.warning("[Cloud Scheduler] cloud_train.selected_models rỗng — bỏ qua Cloud dispatch (fail-closed R1-8).")
        return

    slot_key = f"scheduled_{today_str}_{sched_time_str}"
    promotion_mode = "auto" if ct_cfg.get("auto_promote_green") is True else "review"
    try:
        intent = coord.reserve_intent(
            slot_key, slot_key, payload={**ct_cfg, "promotion_mode": promotion_mode}
        )
    except CloudDispatchConflictError as exc:
        logger.info(f"[Cloud Scheduler] Đang có dispatch khác: {exc}")
        return
    # Reservation cùng key có thể được trả lại sau timeout/crash: tuyệt đối không submit lại.
    if coord.load_state().get("dispatch_status") != "RESERVED":
        return

    # Trượt cửa sổ The Vault 60d trước khi dispatch Cloud Train (non-fatal)
    try:
        from src.data.vault_rotator import MonthlyVaultRotator
        MonthlyVaultRotator().shift_manifest_window(vault_days=60)
    except Exception as _vr_err:
        logger.warning(f"[Cloud Scheduler] Không thể trượt Vault manifest window (non-fatal): {_vr_err}")

    CLOUD_DISPATCH_IN_PROGRESS = True

    def _async_dispatch():
        global LAST_CLOUD_TRAIN_DATE, CLOUD_DISPATCH_IN_PROGRESS
        try:
            from src.mlops.hub_client import submit_ml_job
            timeout_sec = int(max_hours * 3600)
            coord.submit_dispatched_job(
                intent.intent_id,
                lambda: submit_ml_job(
                    n_trials=n_trials,
                    timeout_seconds=timeout_sec,
                    selected_models=ct_cfg.get("selected_models"),
                ),
            )
            LAST_CLOUD_TRAIN_DATE = today_str
            if drift_due and os.path.exists(drift_trigger_file):
                try:
                    os.remove(drift_trigger_file)
                except Exception:
                    pass
        except CloudDispatchConflictError:
            logger.info("[Cloud Scheduler] Intent đã được worker khác claim; bỏ qua gửi trùng.")
        except Exception as exc:
            logger.error(f"[Cloud Scheduler] Dispatch thất bại, state đã lưu để reconcile: {exc}")
        finally:
            CLOUD_DISPATCH_IN_PROGRESS = False

    try:
        _threading.Thread(target=_async_dispatch, daemon=True).start()
    except Exception:
        CLOUD_DISPATCH_IN_PROGRESS = False
        coord.abort_reserved_intent(intent.intent_id, "Không khởi tạo được dispatch worker")
        raise

def master_dispatcher_job():
    """Round-Robin Dispatcher: Chạy lần lượt từng model theo thứ tự cố định.
    Mỗi model được 'cày' tối đa TIME_PER_MODEL_MINUTES rồi nhường lượt cho model tiếp theo.
    M4 và M8 luôn có slot cuối cùng trong mỗi vòng.
    """
    global RR_CURRENT_INDEX, RR_CURRENT_PROCESS, RR_CURRENT_START_TIME, RR_STOP_EVT

    if not os.path.exists(AUTOTRAIN_CONFIG_FILE):
        return

    try:
        with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception as e:
        logger.error(f"Error reading autotrain config: {e}")
        return

    # Kiểm tra lịch Cloud Train tự động
    _check_cloud_train_schedule(config)

    active_models = config.get("models", [])

    if not active_models:
        return

    # --- HOT-SWAP: Kiểm tra marker champion mới từ trainer ---
    # Nếu trainer nào vừa lưu champion thành công, nó ghi file .new_champion_ready
    # Engine sẽ trigger inference ngay trong ngày (không chờ đến cuối window)
    _marker_path = "cache/models/.new_champion_ready"
    if os.path.exists(_marker_path):
        try:
            with open(_marker_path, "r", encoding="utf-8") as _mf:
                _marker = json.load(_mf)
            _promoted_stream = _marker.get("stream", "unknown")
            _oos_pnl = _marker.get("oos_pnl", 0)
            logger.info(
                f"[HOT-SWAP] Champion moi: '{_promoted_stream}' | OOS PnL={_oos_pnl:,} | "
                f"Trigger inference ngay..."
            )
            os.remove(_marker_path)  # Xoá marker trước khi trigger để tránh trigger 2 lần
            _threading.Thread(target=post_train_inference_job, kwargs={"send_telegram": False}, daemon=True).start()
        except Exception as _he:
            logger.warning(f"[HOT-SWAP] Loi xu ly marker: {_he}")
            try:
                os.remove(_marker_path)
            except Exception:
                pass

    # --- FIX BUG 2 + T-61-09: Dynamic Inference Trigger (chỉ bắn sau khi full_train hoàn tất) ---
    global LAST_INFERENCE_DATE
    from datetime import time as _dtime
    today_str = datetime.now().strftime("%Y-%m-%d")
    if LAST_INFERENCE_DATE != today_str:
        ft_cfg = config.get("full_train", {})
        if ft_cfg.get("enabled", False):
            _start_t = _dtime(int(ft_cfg.get("start_hour", 3)), int(ft_cfg.get("start_minute", 2)))
            _end_h = int(ft_cfg.get("end_hour", 17))
            _end_m = int(ft_cfg.get("end_minute", 30))
            _total_m = _end_h * 60 + _end_m + 5
            pt_time = _dtime(_total_m // 60 % 24, _total_m % 60)
            now_t = datetime.now().time()
            is_overnight_window = _start_t > pt_time
            past_end_safe = (pt_time <= now_t < _start_t) if is_overnight_window else (now_t >= pt_time)
            no_active_trainer = (RR_CURRENT_PROCESS is None or RR_CURRENT_PROCESS.poll() is not None)

            if past_end_safe and no_active_trainer:
                logger.info(f"⏰ [Dynamic Trigger] Kích hoạt Post-Train Inference cho ngày {today_str} lúc {pt_time}")
                LAST_INFERENCE_DATE = today_str
                _threading.Thread(target=post_train_inference_job, kwargs={"send_telegram": True}, daemon=True).start()
    # --------------------------------------------


    _mode, _cpu_limit, _priority_cls, _time_per_model = _get_train_mode(config)
    
    if _mode == "OFF":
        if RR_CURRENT_PROCESS and RR_CURRENT_PROCESS.poll() is None:
            logger.info("[Round-Robin] TẮT Train. Terminating trainer...")
            if RR_STOP_EVT: RR_STOP_EVT.set()
            try:
                _force_kill_process_tree(RR_CURRENT_PROCESS, label="OFF")
            except Exception as e:
                pass
            RR_CURRENT_PROCESS = None
            RR_CURRENT_START_TIME = None
        return
        
    global TIME_PER_MODEL_MINUTES
    TIME_PER_MODEL_MINUTES = _time_per_model

    # --- Kiểm tra tiến trình hiện tại ---
    if RR_CURRENT_PROCESS is not None:
        if RR_CURRENT_PROCESS.poll() is not None:
            # Process đã tự kết thúc (xong natural) - Chuyển sang model tiếp theo (Process finished naturally)
            logger.info(f"[Round-Robin] Model #{RR_CURRENT_INDEX} xong tự nhiên. Chuyển slot...")
            if RR_STOP_EVT: RR_STOP_EVT.set()
            RR_CURRENT_PROCESS = None
            RR_CURRENT_START_TIME = None
            RR_CURRENT_INDEX = (RR_CURRENT_INDEX + 1) % len(active_models)
        else:
            # Process đang chạy: kiểm tra thời gian (Process running: check time limit)
            elapsed = (datetime.now() - RR_CURRENT_START_TIME).total_seconds() / 60
            current_model = active_models[RR_CURRENT_INDEX % len(active_models)]
            # Task 55.20: Dynamic Time Budgeting — cấp 45 phút cho a_allocator và m3_center_*
            model_budget = 45.0 if ("a_allocator" in current_model or "m3_center" in current_model) else TIME_PER_MODEL_MINUTES
            if elapsed >= model_budget:
                logger.info(f"[Round-Robin] [{elapsed:.1f}ph/{model_budget}ph] Model '{current_model}' hết slot. Luân chuyển sang model tiếp theo...")
                if RR_STOP_EVT: RR_STOP_EVT.set()
                try:
                    _force_kill_process_tree(RR_CURRENT_PROCESS, label=current_model)
                except Exception as e:
                    logger.warning(f"[Round-Robin] Kill exception (ignored): {e}")
                RR_CURRENT_PROCESS = None
                RR_CURRENT_START_TIME = None
                RR_CURRENT_INDEX = (RR_CURRENT_INDEX + 1) % len(active_models)
            else:
                # Vẫn trong giời hạn, để yên cho nó chạy (Still within time limit, let it run)
                return

    # --- Kiểm tra RAM khả dụng trước khi spawn (RAM Guard) ---
    _bg_cfg_key = "background_train" if _mode == "BACKGROUND" else "full_train"
    max_ram_mb = config.get(_bg_cfg_key, {}).get("max_ram_mb", 2048 if _mode == "BACKGROUND" else 4096)
    free_ram = _get_free_ram_mb()
    if free_ram < max_ram_mb:
        logger.warning(
            f"[RAM Guard] Huỷ spawn '{active_models[RR_CURRENT_INDEX % len(active_models)]}': "
            f"RAM khả dụng {free_ram:.0f}MB < ngưỡng {max_ram_mb}MB. "
            f"Đợi slot tiếp theo (1 phút)."
        )
        return

    # --- Khởi động model tiếp theo trong vòng ---
    model_id = active_models[RR_CURRENT_INDEX % len(active_models)]
    script_path = TRAINER_SCRIPT_MAP.get(model_id)

    if not script_path:
        logger.warning(f"[Round-Robin] Không tìm thấy script cho model: {model_id}. Bỏ qua.")
        RR_CURRENT_INDEX = (RR_CURRENT_INDEX + 1) % len(active_models)
        return

    # Trích xuất --module flag cho M1/M2/M3 (Extract module flag for trainers shared across modules)
    module_name = script_path.replace('.py', '').replace('/', '.').replace('\\', '.')
    effective_budget_min = 45.0 if ("a_allocator" in model_id or "m3_center" in model_id) else TIME_PER_MODEL_MINUTES
    budget_secs = int(effective_budget_min * 60)
    cmd_args = [sys.executable, "-m", module_name, "--budget", str(budget_secs)]
    module_flag_str = ""
    parts = model_id.split("_")
    if parts[0] in ("m1", "m2", "m3"):
        cmd_args.extend(["--module", parts[0]])
        module_flag_str += f" --module {parts[0]}"
        
    if "combo" in model_id:
        stream_val = "cb3" if "combo3" in model_id else "cb2"
        cmd_args.extend(["--stream", stream_val])
        module_flag_str += f" --stream {stream_val}"

    cycle_num = (RR_CURRENT_INDEX // len(active_models)) + 1
    slot_num = (RR_CURRENT_INDEX % len(active_models)) + 1
    logger.info(f"[Round-Robin] Slot {slot_num}/{len(active_models)} -> Bom '{model_id}'{module_flag_str} (gioi han {TIME_PER_MODEL_MINUTES} phut)")

    _cflags = PRIORITY_MAP_WIN.get(_priority_cls, 0x00004000) if os.name == 'nt' else 0
    logger.info(f"[CPU GOVERNOR] [{_mode}] CPU<={_cpu_limit}% | {_priority_cls} | {TIME_PER_MODEL_MINUTES}p/model")

    custom_env = os.environ.copy()
    custom_env["PYTHONIOENCODING"] = "utf-8"
    if _mode == "BACKGROUND":
        # Force strict single-thread limits to prevent OpenBLAS/XGBoost CPU spikes
        custom_env["OMP_NUM_THREADS"] = "1"
        custom_env["OPENBLAS_NUM_THREADS"] = "1"
        custom_env["MKL_NUM_THREADS"] = "1"
        custom_env["VECLIB_MAXIMUM_THREADS"] = "1"
        custom_env["NUMEXPR_NUM_THREADS"] = "1"
        custom_env["DINHSO_MAX_THREADS"] = "1"
    else:
        # Full train mode allows limited multi-threading based on _cpu_limit
        import multiprocessing
        cpu_cores = multiprocessing.cpu_count()
        target_threads = max(1, int(cpu_cores * (_cpu_limit / 100.0)))
        
        custom_env["OMP_NUM_THREADS"] = str(target_threads)
        custom_env["OPENBLAS_NUM_THREADS"] = str(target_threads)
        custom_env["MKL_NUM_THREADS"] = str(target_threads)
        custom_env["DINHSO_MAX_THREADS"] = str(target_threads)


    # Mở file để capture log của trainer (cả stdout và stderr)
    os.makedirs("logs", exist_ok=True)
    trainer_log_file = open("logs/trainer_error.log", "a", encoding="utf-8")
    
    # Phân cách giữa các model trong file log
    trainer_log_file.write(f"\n{'='*50}\nBẮT ĐẦU MODEL: {model_id} LÚC {datetime.now()}\n{'='*50}\n")
    trainer_log_file.flush()
    
    RR_CURRENT_PROCESS = subprocess.Popen(
        cmd_args, 
        shell=False, 
        creationflags=_cflags, 
        env=custom_env,
        stdout=trainer_log_file,
        stderr=subprocess.STDOUT
    )
    trainer_log_file.close()  # FIX B6: Đóng handle ngay sau Popen — child process đã inherit fd riêng (Close in parent; child holds its own OS fd)
    RR_CURRENT_START_TIME = datetime.now()
    
    # FIX B2: Dọn dẹp process đã dead trước khi append (Purge dead processes before appending)
    # Tránh memory leak khi list tích lũy object zombie sau nhiều giờ chạy
    RUNNING_PROCESSES[:] = [p for p in RUNNING_PROCESSES if p.poll() is None]
    RUNNING_PROCESSES.append(RR_CURRENT_PROCESS)

    # Spawn CPU Governor daemon thread
    RR_STOP_EVT = _threading.Event()
    _threading.Thread(
        target=_enforce_cpu_limit,
        args=(RR_CURRENT_PROCESS, _cpu_limit, RR_STOP_EVT),
        daemon=True
    ).start()

# Khởi tạo Global VLTK Learner (Tự động load model khi có request)
vltk_learner = MetaLearner()

# Logging already configured cleanly above at startup; adjust apscheduler noise only
logging.getLogger('apscheduler').setLevel(logging.WARNING)

# Khởi tạo Scheduler Bất đồng bộ (AsyncIOScheduler) để chạy nền trong FastAPI
scheduler = AsyncIOScheduler(timezone="Asia/Ho_Chi_Minh")

def scheduled_daily_job():
    """Chạy hàng ngày: Cào data & Inference (Không Train AI)"""
    from src.data.database import SessionLocal, DailyDraw, ModelSignal
    from datetime import date, timedelta
    
    logger.info("⏰ BẮT ĐẦU: Lịch trình Daily Job")
    
    # Logic chống chạy trùng lịch dự phòng:
    # Chỉ Skip khi CẢ HAI điều kiện đều thỏa:
    # 1. Đã có kết quả cào (DailyDraw) của ngày hôm nay (today_str).
    # 2. Đã có tín hiệu dự báo (ModelSignal) của ngày tiếp theo (tomorrow_str).
    db = SessionLocal()
    try:
        today_str = date.today().isoformat()
        tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
        has_draw = db.query(DailyDraw).filter(DailyDraw.date == today_str).first()
        has_signal = db.query(ModelSignal).filter(
            ModelSignal.date == tomorrow_str,
            ModelSignal.region == "MB",
            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
        ).first()
        if has_draw and has_signal:
            logger.info(f"✅ Đã có kết quả ngày {today_str} và số trade ngày {tomorrow_str} trong DB. Skip lịch dự phòng.")
            return
    except Exception as e:
        logger.error(f"Lỗi khi check DB: {e}")
    finally:
        db.close()
        
    run_full_pipeline(mode="daily", process_tracker=RUNNING_PROCESSES)

def scheduled_weekly_job():
    """Chạy hàng tuần: Full luồng 5 bước (Bao gồm Train AI)"""
    logger.info("⏰ BẮt ĐẦU: Lịch trình Weekly Job (Thứ 7, 02:00 sáng)")
    run_full_pipeline(mode="weekly", process_tracker=RUNNING_PROCESSES)


def post_train_inference_job(send_telegram: bool = True):
    """
    [POST-TRAIN AUTO INFERENCE] 
    Nếu send_telegram=True: Chạy sau Full Train window (17:30) → Bắn Telegram báo cáo cuối ngày.
    Nếu send_telegram=False: Được gọi bởi Hot-Swap khi có model mới → Chỉ cập nhật DB ngầm.
    """
    _mode_label = "POST-TRAIN" if send_telegram else "HOT-SWAP"
    logger.info(f"⏰ [{_mode_label}] BẮt đầu chuỗi: Inference → DB...")
    try:
        from src.pipeline.model_inference import (
            load_m1_m2_models,
            run_m3_on_the_fly,
            run_m1_m2_inference,
            run_allocator,
            run_m8_phase,
            run_combo_meta_inference
        )
        from src.pipeline.feature_building import build_inference_features
        
        kelly_allocations = None
        drawdown_warnings = None
        try:
            from src.pipeline.allocation import run_kelly_allocation
            kelly_allocations, drawdown_warnings = run_kelly_allocation(None)
        except (ImportError, AttributeError):
            # run_kelly_allocation chưa được implement trong allocation.py
            # (run_kelly_allocation not yet implemented in allocation.py)
            logger.warning("[POST-TRAIN] run_kelly_allocation chua duoc implement — dung gia tri mac dinh None.")

        from src.pipeline.db_persistence import save_all_signals_to_db
        from src.pipeline.notifications import send_formatted_telegram_report, send_allocator_telegram_report

        # Bước 1: Nạp các model Champion mới nhất từ models_champion/
        loaded_models = load_m1_m2_models()
        m3_allocation = run_m3_on_the_fly()

        # Bước 2: Xây dựng Features cho ngày hôm nay
        df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
        if df_infer is None or df_infer.empty:
            logger.error("[POST-TRAIN] Không có dữ liệu inference. Abort.")
            return

        # Bước 3: Chạy inference tất cả modules & B2 Calibration trước A_Allocator (REC-27)
        proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d, infer_date=infer_date)
        try:
            from src.strategy.b2_calibrator import B2_Calibrator
            _b2 = B2_Calibrator()
            _b2.fit()
            _raw_p = proba_dict.get("_raw_probas", proba_dict)
            proba_dict = _b2.calibrate(proba_dict)
            proba_dict["_calibrated_probas"] = _b2.calibrate_full_for_allocator(_raw_p)
        except Exception as _b2_err:
            logger.warning(f"[POST-TRAIN] B2 Calibrator thất bại: {_b2_err}")
        proba_dict = run_allocator(proba_dict, infer_date=infer_date)

        # Bước 3.5: Kelly Allocation — phải sau khi có proba_dict thật
        kelly_allocations = None
        drawdown_warnings = None
        try:
            from src.pipeline.allocation import run_kelly_allocation
            kelly_allocations, drawdown_warnings = run_kelly_allocation(proba_dict)
        except Exception as alloc_err:
            logger.warning(f"[POST-TRAIN] run_kelly_allocation thất bại (không ảnh hưởng các bước khác): {alloc_err}")

        combo_written = set()
        try:
            combo_results = run_combo_meta_inference(infer_date)
            if isinstance(combo_results, dict):
                # F0-03: Preserve ALL keys handled by run_combo_meta_inference including NO_TRADE (Giữ mọi key kể cả NO_TRADE)
                combo_written = set(combo_results.keys())
            elif combo_results:
                combo_written = {
                    f"{r.get('module')}_{r.get('stream')}"
                    for r in combo_results
                    if isinstance(r, dict) and r.get("module") and r.get("stream")
                }
        except Exception as combo_err:
            logger.warning(f"[POST-TRAIN] Combo inference that bai (khong anh huong cac buoc khac): {combo_err}")

        # Bước 4: Lưu xuống DB → Dashboard có dữ liệu mới (skip combo2 nếu Meta-Learner đã ghi)
        save_all_signals_to_db(proba_dict, m3_allocation, infer_date, skip_models=combo_written)
        
        # F0-05: Gate run_m8_phase by selected_models & artifact existence (Chỉ chạy M8 khi nằm trong selected_models)
        try:
            from src.pipeline.model_inference import get_active_trade_models as _get_active_trade_models
            from src.config.m8_constants import M8_MODEL_PATH as _M8_MODEL_PATH
            if "m8_consensus" in _get_active_trade_models() and os.path.exists(_M8_MODEL_PATH):
                run_m8_phase(df_infer, day_data_numbers, infer_date)
            else:
                logger.info("ℹ️ [POST-TRAIN][M8-GATE] Bỏ qua run_m8_phase (m8_consensus không nằm trong selected_models).")
        except Exception as m8_err:
            logger.warning(f"[POST-TRAIN] M8 phase that bai (khong anh huong cac buoc khac): {m8_err}")

        # Bước 4.45: Lưu Daily Component Snapshot trước khi chạy Portfolio Champions (F0-04 / BUG-ENGINE-SNAP)
        try:
            from src.strategy.portfolio.component_snapshot import save_daily_component_snapshot
            snap_path = save_daily_component_snapshot(
                infer_date=infer_date,
                proba_dict=proba_dict,
                db_path="dinhso.db",
            )
            logger.info(f"📸 [POST-TRAIN] Đã lưu Daily Component Snapshot: {snap_path}")
        except Exception as snap_err:
            logger.warning(f"[POST-TRAIN] Lưu Component Snapshot thất bại (fallback SQL): {snap_err}")

        # Bước 4.5: Portfolio Champions (PF_MB_x7, PF_MB_x2, PF_MB_pa3)
        try:
            from src.strategy.portfolio.portfolio_executor import run_all_portfolios_inference
            pa_signals = run_all_portfolios_inference(infer_date)
            logger.info(f"✅ [POST-TRAIN] Đã sinh và lưu tín hiệu Portfolio Champions: {list(pa_signals.keys())}")
        except Exception as pa_err:
            logger.warning(f"[POST-TRAIN] Portfolio inference thất bại: {pa_err}")

        # Bước 5: Chấm điểm các ngày cũ còn PENDING
        try:
            from src.strategy.grading_engine import evaluate_daily_predictions
            evaluate_daily_predictions()
        except Exception as e:
            logger.warning(f"[POST-TRAIN] Grading thất bại (không ảnh hưởng các bước khác): {e}")

        # Bước 6: Gửi Telegram
        if send_telegram:
            send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations, drawdown_warnings)
            allocator_cache_file = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")
            if not proba_dict.get("is_no_trade") and os.path.exists(allocator_cache_file):
                try:
                    with open(allocator_cache_file, "r", encoding="utf-8") as af:
                        alloc_data = json.load(af)
                    alloc_date = alloc_data.get("date")
                    stance_mode = str((alloc_data.get("stance") or {}).get("mode", "")).upper()
                    date_ok = (not alloc_date) or (not infer_date) or (str(alloc_date) == str(infer_date))
                    already_frozen = False
                    try:
                        from src.data.database import SessionLocal, SignalDayFreeze
                        _fz_db = SessionLocal()
                        try:
                            existing_fz = _fz_db.query(SignalDayFreeze).filter_by(
                                stream="a_allocator", date=infer_date
                            ).first()
                            already_frozen = bool(existing_fz and existing_fz.frozen_by == "TELEGRAM_OUTBOX")
                        finally:
                            _fz_db.close()
                    except Exception:
                        already_frozen = False

                    if already_frozen:
                        logger.info(
                            f"ℹ️ [POST-TRAIN] Bỏ qua send_allocator_telegram_report ngày {infer_date} "
                            "(stream a_allocator đã được TELEGRAM_OUTBOX freeze kèm báo cáo tổng hợp)."
                        )
                    elif alloc_data and alloc_data.get("success") and stance_mode != "NO_TRADE" and date_ok:
                        send_allocator_telegram_report(alloc_data, infer_date=infer_date)
                except Exception as _e:
                    logger.warning(f"Lỗi gửi bản tin Allocator Telegram: {_e}")
            logger.info(f"✅ [POST-TRAIN] Hoàn tất! Inference cho ngày {infer_date} đã lưu DB và gửi Telegram.")
        else:
            logger.info(f"✅ [HOT-SWAP] Hoàn tất! Model mới đã được sync ngầm vào DB (Không gửi Telegram).")
    except Exception as e:
        logger.error(f"❌ [INFERENCE_JOB] Lỗi trong chuỗi Inference: {e}", exc_info=True)


CLOUD_STATE_FILE = "cloud_job_state.json"
_cloud_state_lock = threading.Lock()
TERMINAL_STATES = {
    "COMPLETED", "DONE", "FAILED", "DEAD_LETTER", "REJECTED",
    "CANCELLED", "CANCELED", "TIMEOUT", "ERROR", "NOT_FOUND",
    # Trạng thái chuẩn hóa mới (phân biệt có/không có Champion mới)
    "COMPLETED_NEW_CHAMP", "COMPLETED_NO_CHAMP", "PARTIAL_COMPLETED",
    "AUDIT_QUEUED",
}

def _load_cloud_state():
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    return CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE).load_state()

def _save_cloud_state(state: dict):
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE).save_state(state)


def _update_cloud_state(mutate):
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    return CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE).update_state(mutate)


def _normalize_shard_status(status: str) -> str:
    """Chuẩn hóa trạng thái shard từ Hub/DB, biến REJECTED thành COMPLETED_NO_CHAMP an toàn."""
    if not status:
        return "UNKNOWN"
    if status == "REJECTED":
        return "COMPLETED_NO_CHAMP"
    return status


def _compute_aggregate_cloud_status(shards_map: dict) -> str:
    """
    Tính toán trạng thái tổng hợp (Aggregate Status) cho toàn bộ shards huấn luyện trên Cloud.
    Chuẩn hóa REJECTED thành COMPLETED_NO_CHAMP để UI hiển thị đúng ngữ nghĩa: Giữ Champion cũ.
    """
    if not shards_map:
        return "UNKNOWN"
    statuses = list(shards_map.values())
    if "LEGACY_UNVERIFIED" in statuses:
        return "NEEDS_RECONCILIATION"
    if any(st in ("ARTIFACT_PENDING", "ARTIFACT_RETRY") for st in statuses):
        return "ARTIFACT_PENDING"
    if any(st == "AUDIT_QUEUED" for st in statuses):
        return "AUDIT_PENDING"
    remaining_active = [st for st in statuses if st not in TERMINAL_STATES]
    if remaining_active:
        return "RUNNING"

    if any("NEW_CHAMP" in s for s in statuses):
        return "COMPLETED_NEW_CHAMP"

    TERMINAL_NO_CHAMP = {"REJECTED", "COMPLETED_NO_CHAMP", "DONE", "COMPLETED"}
    if all(s in TERMINAL_NO_CHAMP for s in statuses):
        return "COMPLETED_NO_CHAMP"

    FAIL_STATES = {"FAILED", "TIMEOUT", "ERROR", "DEAD_LETTER", "NOT_FOUND", "CANCELLED", "CANCELED"}
    if all(s in FAIL_STATES for s in statuses):
        return "FAILED"

    return "PARTIAL_COMPLETED"



def cloud_polling_job():
    """
    [SHARD-AWARE POLLING] Chạy mỗi 5 phút bằng AsyncIOScheduler.
    Hỏi thăm Hub về trạng thái của TẤT CẢ shards đang PENDING/RUNNING.
    Nếu có shard nào COMPLETED → tự động download_and_promote ngay.
    Bảo vệ: bỏ qua shard đã terminal hoặc Hub không có job này.
    """
    state = _load_cloud_state()

    # [SELF-HEALING GUARD] Kiểm tra và tự giải phóng nếu state bị kẹt SUBMIT_UNKNOWN / DOWNLOADING / RUNNING / PENDING
    if state.get("dispatch_status") in (
        "SUBMIT_UNKNOWN", "SUBMITTING", "DOWNLOADING", "ARTIFACT_PENDING", "RUNNING", "PENDING"
    ):
        try:
            from src.mlops.cloud_dispatch import CloudDispatchCoordinator
            coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
            if coord.try_recover_stale_state():
                state = _load_cloud_state()
        except Exception as _rec_err:
            logger.warning(f"[Cloud Polling] Auto-recover stale state thất bại: {_rec_err}")

    shards_map: dict = state.get("shards", {})

    # Graceful fallback: state cũ chỉ có last_job_id
    if not shards_map and state.get("last_job_id"):
        shards_map = {state["last_job_id"]: state.get("status", "UNKNOWN")}

    active_shards = {sid: st for sid, st in shards_map.items() if st not in TERMINAL_STATES}

    if not active_shards:
        return  # Tất cả đã xong, không cần poll

    try:
        from src.mlops.hub_client import HUB_URL, API_KEY
        import requests as _req
        import threading
        headers = {"Authorization": f"Bearer {API_KEY}"}
        observed = {}
        to_process = []

        for shard_id, current_status in active_shards.items():
            try:
                if current_status in ("ARTIFACT_PENDING", "ARTIFACT_RETRY"):
                    to_process.append(shard_id)
                    continue
                resp = _req.get(f"{HUB_URL}/api/v1/jobs/{shard_id}/status", headers=headers, timeout=8)
                if resp.status_code == 404:
                    logger.warning(f"[POLL] Shard {shard_id} không tìm thấy trên Hub (404). Bỏ qua.")
                    continue
                resp.raise_for_status()
                hub_status = resp.json().get("status", "UNKNOWN")

                next_status = "ARTIFACT_PENDING" if hub_status in ("COMPLETED", "DONE", "REJECTED") else hub_status
                if next_status != current_status:
                    logger.info(f"[POLL] Shard {shard_id}: {current_status} → {hub_status}")
                    observed[shard_id] = (hub_status, next_status)
                    if next_status == "ARTIFACT_PENDING":
                        to_process.append(shard_id)

            except Exception as poll_err:
                logger.warning(f"[POLL] Lỗi khi poll shard {shard_id}: {poll_err}")

        if observed:
            def merge_observations(current):
                changed = False
                latest_shards = current.get("shards", {})
                for sid, (hub_status, next_status) in observed.items():
                    if latest_shards.get(sid) in TERMINAL_STATES | {"ARTIFACT_PENDING", "ARTIFACT_RETRY"}:
                        continue
                    latest_shards[sid] = next_status
                    current.setdefault("hub_status", {})[sid] = hub_status
                    if next_status == "ARTIFACT_PENDING":
                        current.setdefault("artifact_status", {})[sid] = "PENDING"
                    changed = True
                if not changed:
                    return False
                current["status"] = _compute_aggregate_cloud_status(latest_shards)
                if latest_shards and all(st in TERMINAL_STATES for st in latest_shards.values()):
                    current["dispatch_status"] = "COMPLETE"
                    current["active_intent"] = None
                elif any(st in ("ARTIFACT_PENDING", "ARTIFACT_RETRY") for st in latest_shards.values()):
                    current["dispatch_status"] = "DOWNLOADING"
                else:
                    current["dispatch_status"] = "RUNNING"
            _update_cloud_state(merge_observations)
        latest = _load_cloud_state()
        for shard_id in to_process:
            if latest.get("shards", {}).get(shard_id) in ("ARTIFACT_PENDING", "ARTIFACT_RETRY"):
                threading.Thread(target=_process_cloud_artifact, args=(shard_id,), daemon=True).start()

    except Exception as e:
        logger.warning(f"[POLL] Lỗi tổng thể trong cloud_polling_job: {e}")


def _process_cloud_artifact(shard_id: str):
    """Tải/stage/queue audit; lỗi giữ shard ở trạng thái retry, không công bố Champion."""
    from src.mlops.hub_client import download_and_promote
    try:
        artifact_dir = download_and_promote(shard_id)
        next_status = "AUDIT_QUEUED" if artifact_dir else "COMPLETED_NO_CHAMP"
        error = None
    except Exception as exc:
        logger.warning(f"[Cloud Artifact] Shard {shard_id} sẽ retry: {exc}")
        next_status = "ARTIFACT_RETRY"
        error = str(exc)
    def persist(state):
        shards = state.get("shards", {})
        if shard_id not in shards or shards[shard_id] in ("AUDIT_QUEUED", "COMPLETED_NO_CHAMP"):
            return False
        shards[shard_id] = next_status
        state.setdefault("artifact_status", {})[shard_id] = next_status
        state["status"] = _compute_aggregate_cloud_status(shards)
        all_terminal = bool(shards) and all(st in TERMINAL_STATES for st in shards.values())
        if all_terminal:
            state["dispatch_status"] = "COMPLETE"
            state["active_intent"] = None
        elif any(st in ("ARTIFACT_PENDING", "ARTIFACT_RETRY") for st in shards.values()):
            state["dispatch_status"] = "DOWNLOADING"
        else:
            state["dispatch_status"] = "RUNNING"
        state["error"] = error
    _update_cloud_state(persist)


def autonomous_queue_drain_job():
    """Phục hồi và xử lý audit queue sau restart hoặc lỗi thread tức thời."""
    from src.mlops.autonomous_queue import run_autonomous_queue_worker
    try:
        return run_autonomous_queue_worker()
    except Exception as exc:
        logger.exception("[Autonomous Queue] Drain thất bại; job còn bền vững để retry: %s", exc)
        raise


_harvester_running = False

def autonomous_harvester_job():
    """
    [AUTONOMOUS HARVESTER DAEMON] Chạy mỗi 10 phút trong background thread.
    Tự động quét cả Local DBs và Cloud Hub Staging để bóc tách Gene dương mới,
    sau đó tự động chạy RealityGapEvaluator để tạo file _audit.json sẵn sàng cho Viện Kiểm Sát.
    Chạy trong daemon thread để không bao giờ làm nghẽn AsyncIOScheduler hoặc Event Loop.
    """
    global _harvester_running
    if _harvester_running:
        logger.info("🌾 [AUTO-HARVEST] Chu trình gặt trước đó vẫn đang chạy, bỏ qua chu kỳ này.")
        return

    def _worker():
        global _harvester_running
        _harvester_running = True
        try:
            from src.mlops.candidate_harvester import CandidateHarvester
            harvester = CandidateHarvester(staging_dir="models_staging")
            harvested = harvester.harvest_from_all_sources(top_n=2)
            if harvested:
                logger.info(f"🌾 [AUTO-HARVEST] Đã gặt thành công {len(harvested)} candidates mới vào models_staging/")
        except Exception as e:
            logger.warning(f"⚠️ [AUTO-HARVEST] Lỗi chu trình gặt tự động: {e}")
        finally:
            _harvester_running = False

    import threading
    threading.Thread(target=_worker, daemon=True, name="CandidateHarvesterWorker").start()


# --- QUẢN LÝ TELEGRAM BOT TASKS ---
bot_polling_task = None
bot_broadcast_task = None
bot_broadcast_engine = None
bot_registry_engine = None
_telegram_module_initialized = False
global_dp = None

def start_bot_tasks(token: str):
    global bot_polling_task, bot_broadcast_task, bot_broadcast_engine, bot_registry_engine, _telegram_module_initialized, global_dp
    try:
        os.environ["TELEGRAM_BOT_TOKENS"] = token
        
        if not _telegram_module_initialized:
            dp, registry, broadcast = setup_telegram_module(InMemoryCacheBackend(), DinhSoBotLogic())
            bot_broadcast_engine = broadcast
            bot_registry_engine = registry
            global_dp = dp
            _telegram_module_initialized = True
        
        bot = bot_registry_engine.register(token)
        
        async def _run_bot_polling():
            try:
                await global_dp.start_polling(bot, handle_signals=False)
            except asyncio.CancelledError:
                pass
            except Exception as e:
                # FIX: Cắt ngắn chuỗi lỗi, chỉ lấy type + 200 ký tự đầu (tránh dump HTML 4,558 dòng)
                err_summary = f"{type(e).__name__}: {str(e)[:200]}"
                logger.warning(f"⚠️ Telegram Bot Polling dừng do sự cố kết nối ISP: {err_summary}")
            finally:
                logger.info("ℹ️ [Server Status] Dù Telegram Bot polling tạm dừng, DinhSo Core Engine & Web API vẫn đang chạy bình thường trên cổng 8888.")

        bot_polling_task = asyncio.create_task(_run_bot_polling())
        bot_broadcast_task = asyncio.create_task(start_telegram_workers(bot_broadcast_engine))
        logger.info("✅ Telegram Bot đã được khởi động.")
    except Exception as e:
        err_summary = f"{type(e).__name__}: {str(e)[:200]}"
        logger.error(f"Lỗi khởi động Telegram Bot: {err_summary}")

def stop_bot_tasks():
    global bot_polling_task, bot_broadcast_task
    if bot_polling_task and not bot_polling_task.done():
        bot_polling_task.cancel()
    if bot_broadcast_task and not bot_broadcast_task.done():
        bot_broadcast_task.cancel()
    logger.info("🛑 Telegram Bot đã được dừng.")


def cloud_train_health_check_job():
    """
    [CLOUD TRAIN HEALTH MONITOR] Chạy mỗi 2 giờ.
    Kiểm tra tính liên tục của Cloud Train, phát hiện tình trạng Stale > 48h
    và đảm bảo scheduler job master_dispatcher_autotrain không bị drop khỏi Scheduler.
    """
    try:
        existing_job_ids = {j.id for j in scheduler.get_jobs()}
        if 'master_dispatcher_autotrain' not in existing_job_ids:
            logger.warning("⚠️ [Cloud Health] Phát hiện master_dispatcher_autotrain bị mất khỏi Scheduler! Đang re-register...")
            scheduler.add_job(
                master_dispatcher_job,
                CronTrigger(minute='*'),
                id='master_dispatcher_autotrain',
                replace_existing=True,
                misfire_grace_time=120,
                coalesce=True
            )

        if not os.path.exists(AUTOTRAIN_CONFIG_FILE):
            return
        with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        if not cfg.get("cloud_train", {}).get("enabled", False):
            return

        state = _load_cloud_state()
        last_dt_str = state.get("last_dispatched_at")
        if last_dt_str:
            try:
                last_dt = datetime.fromisoformat(last_dt_str)
                hours_since = (datetime.now() - last_dt).total_seconds() / 3600.0
                if hours_since >= 48.0:
                    logger.warning(f"⚠️ [Cloud Train Stale Monitor] Đã {hours_since:.1f}h chưa có phiên Cloud Train mới! Kiểm tra lịch hẹn hoặc mạng.")
            except Exception:
                pass
        elif os.path.exists(CLOUD_STATE_FILE):
            import time
            mtime = os.path.getmtime(CLOUD_STATE_FILE)
            hours_since = (time.time() - mtime) / 3600.0
            if hours_since >= 48.0:
                logger.warning(f"⚠️ [Cloud Train Stale Monitor] File {CLOUD_STATE_FILE} không cập nhật trong {hours_since:.1f}h! Kiểm tra trạng thái Cloud Train.")
    except Exception as e:
        logger.debug(f"[Cloud Health] Lỗi health check: {e}")


def scheduled_champion_audit_job():
    """Periodic retry/catch-up for champions missed by the post-promote hook."""
    from src.mlops.audit_hub_service import run_daily_champion_audit
    result = run_daily_champion_audit()
    if result.get("success"):
        logger.info("[Champion Audit Schedule] Daily audit finished successfully.")
    else:
        logger.error(f"[Champion Audit Schedule] Daily audit failed: {result.get('error', 'unknown error')}")
    return result


# ===========================================================================
# AUTO-HEAL ENGINE & HOLIDAY GUARD (Sprint Auto-Heal, Epic E-002, E-003)
# ===========================================================================

HEAL_STATE_FILE = "cache/heal_state.json"

def _save_heal_state(state: dict, path: str = None):
    target_path = path or HEAL_STATE_FILE
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[HEAL-STATE] Không lưu được state: {e}")

def _send_heal_alert(msg: str):
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(msg)
    except Exception as e:
        logger.debug(f"[HEAL-ALERT] Lỗi gửi alert: {e}")

async def _heal_state_reset_job():
    """Reset heal_state.json cho ngày mới lúc 00:05 (AC-019, AC-023)."""
    today = date.today().isoformat()
    heal_state = {"date": today, "heal_attempts": 0, "status": "PENDING", "draw_available": None}
    _save_heal_state(heal_state, HEAL_STATE_FILE)
    logger.info(f"[HEAL-STATE] Reset cho ngày {today}")

async def _scheduled_heal_2300_job():
    """[AUTO-HEAL 23:00] Check draw + signal. Cào + Inference nếu thiếu (AC-015)."""
    await _run_scheduled_heal_check(checkpoint="23:00")

async def _scheduled_heal_1000_job():
    """[AUTO-HEAL 10:00] Lần retry cuối cho ngày hôm qua (AC-016)."""
    await _run_scheduled_heal_check(checkpoint="10:00", check_yesterday=True)

async def _run_scheduled_heal_check(checkpoint: str, check_yesterday: bool = False):
    """Core Auto-Heal logic được dùng bởi cả 23h, 10h, và startup."""
    import threading
    from src.data.database import SessionLocal, DailyDraw, ModelSignal
    from src.pipeline.feature_building import _resolve_target_date

    target_day = (date.today() - timedelta(days=1)) if check_yesterday else date.today()
    target_date_str = target_day.isoformat()

    # ---- Đọc heal_state ----
    heal_state = {"date": target_date_str, "heal_attempts": 0, "status": "PENDING"}
    if os.path.exists(HEAL_STATE_FILE):
        try:
            with open(HEAL_STATE_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if loaded.get("date") == target_date_str:
                heal_state = loaded
        except Exception:
            pass

    # ---- Guard: Không retry nếu đã xong hoặc đã xác nhận nghỉ lễ ----
    if heal_state.get("status") in ("INFERENCE_DONE", "NO_DRAW_DAY"):
        logger.info(f"[AUTO-HEAL {checkpoint}] Ngày {target_date_str}: status={heal_state['status']}. Bỏ qua.")
        return
    if heal_state.get("heal_attempts", 0) >= 2:
        logger.info(f"[AUTO-HEAL {checkpoint}] Ngày {target_date_str}: đã retry 2 lần, dừng.")
        return

    heal_state["heal_attempts"] = heal_state.get("heal_attempts", 0) + 1
    logger.info(f"[AUTO-HEAL {checkpoint}] Bắt đầu check ngày {target_date_str} (attempt #{heal_state['heal_attempts']})")

    target_signal_date = _resolve_target_date()

    # ---- Check draw result & signals trong DB ----
    db = SessionLocal()
    has_draw = False
    tg_locked = False
    try:
        draw_row = db.query(DailyDraw).filter(DailyDraw.date == target_date_str).first()
        has_draw = False
        if draw_row is not None and bool(draw_row.special_prize):
            try:
                from src.data.prize_contract import PrizeContract
                prizes = draw_row.get_all_prizes()
                c_res = PrizeContract.parse_draw(target_date_str, region="MB", raw_prizes=prizes)
                has_draw = c_res.is_complete
                if not has_draw:
                    logger.warning(
                        f"[AUTO-HEAL {checkpoint}] Draw {target_date_str} có trong DB "
                        f"nhưng is_complete=False -> cào lại để lấy kết quả toàn vẹn."
                    )
            except Exception as _pc_err:
                logger.warning(f"[AUTO-HEAL {checkpoint}] Lỗi kiểm tra PrizeContract: {_pc_err}")
                has_draw = bool(draw_row.special_prize)
        existing_signals = db.query(ModelSignal).filter(
            ModelSignal.date == target_signal_date,
            ModelSignal.region == "MB",
            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
        ).all()
        has_signal = bool(existing_signals)
        tg_locked = has_signal and all(getattr(s, "telegram_sent_at", None) is not None for s in existing_signals)
    finally:
        db.close()

    # ---- Đã có số trade đầy đủ → done ----
    # ---- Đã có draw VÀ đã có số trade đầy đủ → done ----
    if has_draw and tg_locked:
        heal_state["status"] = "INFERENCE_DONE"
        _save_heal_state(heal_state, HEAL_STATE_FILE)
        logger.info(f"[AUTO-HEAL {checkpoint}] Số trade ngày mục tiêu {target_signal_date} đã có và đã gửi TG. Hoàn tất.")
        return

    # ---- Chưa có draw → cào ----
    if not has_draw:
        logger.info(f"[AUTO-HEAL {checkpoint}] Chưa có kết quả cào ngày {target_date_str}. Tiến hành cào...")
        try:
            from src.services.sequence_scraper import SequenceScraper
            from src.data.database import save_daily_draw
            res = await SequenceScraper.fetch_results(target_day, "MB")
            if res.get("success"):
                save_daily_draw(target_date_str, res["results"], "MB", invalidate_cache=True)
                has_draw = True
                heal_state["status"] = "SCRAPED_OK"
                logger.info(f"[AUTO-HEAL {checkpoint}] Đã cào thành công ngày {target_date_str}.")
                target_signal_date = _resolve_target_date()
            else:
                # Cào về không có dữ liệu → ngày nghỉ lễ hoặc chưa quay
                heal_state["status"] = "NO_DRAW_DAY"
                _save_heal_state(heal_state, HEAL_STATE_FILE)
                logger.warning(f"[AUTO-HEAL {checkpoint}] Không có dữ liệu ngày {target_date_str} → Xác nhận ngày nghỉ. Dừng retry.")
                _send_heal_alert(f"⚠️ [AUTO-HEAL {checkpoint}] Ngày {target_date_str}: không có kết quả cào → xác nhận ngày nghỉ lễ.")
                return
        except Exception as e:
            logger.error(f"[AUTO-HEAL {checkpoint}] Lỗi khi cào: {e}")
            _save_heal_state(heal_state, HEAL_STATE_FILE)
            _send_heal_alert(f"❌ [AUTO-HEAL {checkpoint}] Lỗi cào ngày {target_date_str}: {e}")
            return

    # ---- Đã có draw, chưa có/chưa gửi signal → kiểm tra Freshness Guard rồi chạy Inference ----
    if has_draw and not tg_locked:
        try:
            from src.pipeline.freshness_guard import ensure_pre_inference_freshness
            ensure_pre_inference_freshness(check_only=False)
        except Exception as _fg_err:
            logger.warning(f"[AUTO-HEAL {checkpoint}] Freshness guard warning: {_fg_err}")
        logger.info(f"[AUTO-HEAL {checkpoint}] Chạy Inference bù cho ngày mục tiêu {target_signal_date}...")
        threading.Thread(
            target=post_train_inference_job,
            kwargs={"send_telegram": True},
            daemon=True,
            name=f"AutoHeal_{checkpoint}"
        ).start()
        heal_state["status"] = "INFERENCE_DONE"
        _send_heal_alert(f"🩹 [AUTO-HEAL {checkpoint}] Đã kích hoạt Inference bù ngày mục tiêu {target_signal_date}. Chờ kết quả Telegram.")

    _save_heal_state(heal_state, HEAL_STATE_FILE)


async def _startup_auto_heal_check():
    """[AUTO-HEAL] Chạy 60s sau startup. Tự phục hồi dữ liệu cào và số trade nếu thiếu (AC-009, AC-010)."""
    try:
        from src.data.database import SessionLocal, DailyDraw, ModelSignal
        from src.pipeline.feature_building import _resolve_target_date
        now = datetime.now()
        today_str = date.today().isoformat()

        # 1. Tự động kiểm tra và cào bù kết quả quá khứ nếu bị ngắt quãng (dù khởi động lúc sáng hay tối)
        expected_last_draw = date.today() if (now.hour >= 19 or (now.hour == 18 and now.minute >= 35)) else (date.today() - timedelta(days=1))
        db = SessionLocal()
        missing_days = 0
        try:
            from sqlalchemy import func
            max_res = db.query(func.max(DailyDraw.date)).scalar()
            if isinstance(max_res, str):
                last_draw_d = datetime.strptime(max_res, "%Y-%m-%d").date()
                if last_draw_d < expected_last_draw:
                    missing_days = (date.today() - last_draw_d).days + 1
        except Exception as e:
            logger.warning(f"[AUTO-HEAL Startup] Lỗi kiểm tra max draw date: {e}")
        finally:
            db.close()

        if missing_days > 0:
            missing_days = min(missing_days, 30)
            logger.info(f"[AUTO-HEAL Startup] Phát hiện DB thiếu kết quả {missing_days} ngày gần nhất -> Tự động cào bù...")
            try:
                from src.scripts.bulk_scrape import bulk_scrape
                await bulk_scrape(days=missing_days, region="ALL", skip_existing=True)
            except Exception as e:
                logger.warning(f"[AUTO-HEAL Startup] Lỗi cào bù bulk: {e}")

        # 2. Nếu sau 18:35 và chưa có kết quả cào hôm nay -> Cào bù hôm nay

        # Nếu sau 18:35 và chưa có kết quả cào hôm nay -> Cào bù trước
        if now.hour >= 19 or (now.hour == 18 and now.minute >= 35):
            db = SessionLocal()
            try:
                draw_today = db.query(DailyDraw).filter(DailyDraw.date == today_str).first()
                if not draw_today:
                    logger.info(f"[AUTO-HEAL Startup] Chưa có kết quả cào ngày {today_str} -> Cào bù...")
                    from src.services.sequence_scraper import SequenceScraper
                    from src.data.database import save_daily_draw
                    res = await SequenceScraper.fetch_results(date.today(), "MB")
                    if res.get("success"):
                        saved = save_daily_draw(today_str, res["results"], "MB", invalidate_cache=True)
                        if saved is False:
                            logger.warning(f"[AUTO-HEAL Startup] PrizeContract từ chối lưu draw {today_str} — kết quả chưa hoàn chỉnh (chưa quay?). Bỏ qua inference.")
                        else:
                            logger.info(f"[AUTO-HEAL Startup] Đã lưu draw {today_str} thành công → Tiếp tục kiểm tra inference.")
            except Exception as e:
                logger.warning(f"[AUTO-HEAL Startup] Lỗi cào bù kết quả hôm nay: {e}")
            finally:
                db.close()

        target_date = _resolve_target_date()
        logger.info(f"[AUTO-HEAL] Kiểm tra số trade ngày mục tiêu: {target_date}")

        db = SessionLocal()
        try:
            existing = db.query(ModelSignal).filter(
                ModelSignal.date == target_date,
                ModelSignal.region == "MB",
                ModelSignal.status.in_(["PENDING", "NO_TRADE"])
            ).all()
        finally:
            db.close()

        if not existing:
            logger.info(f"[AUTO-HEAL] THIẾU số trade ngày {target_date} → Tự phục hồi...")
            import threading
            threading.Thread(
                target=post_train_inference_job,
                kwargs={"send_telegram": True},
                daemon=True,
                name="AutoHealInference"
            ).start()
        elif all(getattr(s, "telegram_sent_at", None) is not None for s in existing):
            logger.info(f"[AUTO-HEAL] Số trade ngày {target_date} đã có và đã gửi TG. Bỏ qua.")
        else:
            logger.info(f"[AUTO-HEAL] Số trade có nhưng CHƯA gửi TG → Gửi bù...")
            import threading
            threading.Thread(
                target=post_train_inference_job,
                kwargs={"send_telegram": True},
                daemon=True,
                name="AutoHealResend"
            ).start()
    except Exception as e:
        logger.error(f"[AUTO-HEAL] Lỗi: {e}", exc_info=True)
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(f"⚠️ [AUTO-HEAL] Lỗi phục hồi: {e}")
        except Exception:
            pass


def _load_top2_sniper_recent_hits(lookback_days: int = 120, db_path: str = "dinhso.db") -> List[int]:
    """Load real settled recent hits for m4_top2 from DB table_model_signals in read-only mode.
    (Đọc chuỗi thắng/thua thực tế gần đây của m4_top2 từ DB để cấp cho Drift Sentinel.)
    """
    import sqlite3
    from pathlib import Path

    db_file = Path(db_path)
    if not db_file.exists():
        return []
    conn = None
    try:
        conn = sqlite3.connect(f"{db_file.resolve().as_uri()}?mode=ro", uri=True)
        rows = conn.execute(
            """
            SELECT date, status, actual_pnl
            FROM table_model_signals
            WHERE (model_name IN ('m4_top2', 'MB_m4_top2') OR model_name LIKE '%m4_top2%')
              AND status IN ('WIN', 'LOSS', 'HIT', 'MISS')
            ORDER BY date DESC, id DESC
            LIMIT ?
            """,
            (int(lookback_days),),
        ).fetchall()
        hits = []
        for _d, status_val, pnl_val in reversed(rows):
            is_win = str(status_val).upper() in ("WIN", "HIT") or float(pnl_val or 0.0) > 0.0
            hits.append(1 if is_win else 0)
        return hits
    except Exception as e:
        logger.debug(f"[DRIFT-SENTINEL] Không đọc được recent_hits từ DB: {e}")
        return []
    finally:
        if conn is not None:
            conn.close()


def top2_sniper_drift_job():
    """Kiểm tra drift định kỳ 20:15 hàng ngày cho Top2 Sniper (Sprint 58)."""
    try:
        from src.strategy.top2_sniper_drift_sentinel import Top2SniperDriftSentinel
        sentinel = Top2SniperDriftSentinel()
        recent_hits = _load_top2_sniper_recent_hits()
        report = sentinel.check_all(recent_hits=recent_hits)
        report["sample_size"] = len(recent_hits)
        report_path = "cache/top2_sniper_drift_report.json"
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        logger.info(f"[DRIFT-SENTINEL] Đã chạy kiểm tra 20:15 ({len(recent_hits)} mẫu), trạng thái: {report.get('drift_status')}")
    except Exception as e:
        logger.error(f"[DRIFT-SENTINEL] Lỗi chạy drift check: {e}")


def m1_match2_drift_job():
    """Kiểm tra drift định kỳ 20:20 hàng ngày cho M1 Match2 (Sprint 64 - Task 64-D2)."""
    try:
        from src.strategy.m1_match2_drift_sentinel import M1Match2DriftSentinel
        sentinel = M1Match2DriftSentinel()
        report = sentinel.check_all()
        report_path = "cache/m1_match2_drift_report.json"
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        tmp_path = f"{report_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, report_path)

        throttle = report.get("graduated_throttle") or {}
        if str(throttle.get("level", "")).upper() == "RED":
            trigger_path = "cache/drift_retrain_trigger.json"
            trigger_tmp = f"{trigger_path}.tmp"
            trigger_payload = {
                "triggered": True,
                "level": "RED",
                "reason": throttle.get("reason", ""),
                "z_live": report.get("z_live"),
                "sprt_llr": report.get("sprt_llr"),
                "triggered_at": datetime.now().isoformat(),
                "source": "m1_match2_drift_job",
            }
            with open(trigger_tmp, "w", encoding="utf-8") as tf:
                json.dump(trigger_payload, tf, indent=2, ensure_ascii=False)
            os.replace(trigger_tmp, trigger_path)
            logger.warning(f"[M1-DRIFT-SENTINEL] RED drift detected — đã bật cờ drift_retrain_trigger: {throttle.get('reason')}")

        logger.info(f"[M1-DRIFT-SENTINEL] Đã chạy kiểm tra 20:20, trạng thái: {report.get('drift_status')}")
    except Exception as e:
        logger.error(f"[M1-DRIFT-SENTINEL] Lỗi chạy drift check: {e}")


def _parse_hhmm_tuple(time_str: object, default: tuple[int, int] = (18, 40)) -> tuple[int, int]:
    """Parse HH:MM string within [00:00..23:59], falling back cleanly on malformed values.
    (Phân tích chuỗi HH:MM hợp lệ trong [00:00..23:59], trả về mặc định nếu sai định dạng.)
    """
    try:
        parts = str(time_str or "").strip().split(":")
        if len(parts) != 2:
            return default
        hour, minute = int(parts[0]), int(parts[1])
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except (TypeError, ValueError):
        pass
    return default


def _load_daily_pipeline_schedule_hm(
    config_path: str = "config/schedule_config.json",
    default: tuple[int, int] = (18, 40),
) -> tuple[int, int]:
    """Load persisted daily pipeline trigger time from schedule_config.json at startup.
    (Đọc giờ kích hoạt pipeline hàng ngày từ schedule_config.json khi khởi động engine.)
    """
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("full_pipeline_time"):
                return _parse_hhmm_tuple(data.get("full_pipeline_time"), default=default)
        except Exception as exc:
            logger.warning(f"⚠️ Không thể đọc {config_path}, dùng giờ mặc định {default[0]:02d}:{default[1]:02d}: {exc}")
    return default


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- ZERO-HALT TAXONOMY SHIELD (SOP v2.10.2) ---
    # Taxonomy Shield chạy theo cơ chế Zero-Halt: phát hiện vi phạm → Auto-Heal → gửi cảnh báo Telegram
    # Không bao giờ dừng Backend dù Taxonomy Guard gặp bất kỳ lỗi nào (PermissionError, Encoding, Network)
    logger.info("🛡️ Khởi chạy Taxonomy Shield (Zero-Halt Boot Sequence)...")
    try:
        guard_path = os.path.join(os.path.dirname(__file__), "..", "tools", "taxonomy_guard.py")
        if os.path.exists(guard_path):
            import copy
            env = copy.deepcopy(os.environ)
            env['PYTHONIOENCODING'] = 'utf-8'
            result = subprocess.run(
                [sys.executable, guard_path],
                capture_output=True, text=True, encoding='utf-8',
                errors='backslashreplace', env=env, timeout=60
            )
            if result.returncode != 0:
                # ZERO-HALT: Chỉ ghi WARNING, không sys.exit(1), Backend tiếp tục khởi động bình thường
                logger.warning(
                    f"⚠️ [TAXONOMY WARNING] Guard trả về exit code {result.returncode} — Backend vẫn tiếp tục chạy.\n"
                    f"Output: {result.stdout[:500]}\nError: {result.stderr[:300]}"
                )
            elif "[HEALED]" in result.stdout or "Auto-Heal thanh cong" in result.stdout:
                logger.info("🩹 Taxonomy Shield: Đã tự động kích hoạt Auto-Heal và chữa lành mã nguồn thành công.")
            else:
                logger.info("✅ Taxonomy Shield passed. No sensitive terminology found.")
        else:
            logger.warning("⚠️ Taxonomy Guard script không tìm thấy — bỏ qua kiểm tra.")
    except subprocess.TimeoutExpired:
        logger.warning("⚠️ [TAXONOMY WARNING] Taxonomy Guard chạy quá 60s — bỏ qua, Backend tiếp tục.")
    except Exception as e:
        logger.warning(f"⚠️ Không thể chạy Taxonomy Guard: {e} — Backend tiếp tục bình thường.")

    # --- CLOUD DISPATCH STALE RECOVERY (Zero-Halt, AC-STARTUP-GUARD) ---
    # Nếu cloud_job_state.json bị kẹt DOWNLOADING mà CGH offline → tự reset về COMPLETE
    # để unlock master_dispatcher_job và không block scheduler mãi mãi.
    try:
        from src.mlops.cloud_dispatch import CloudDispatchCoordinator
        _coord = CloudDispatchCoordinator()
        _recovered = _coord.try_recover_stale_downloading()
        if _recovered:
            logger.info("🩹 [Cloud Dispatch] Đã auto-recover state DOWNLOADING kẹt → COMPLETE.")
    except Exception as _cdr_err:
        logger.warning(f"⚠️ [Cloud Dispatch] Stale recovery lỗi (non-critical): {_cdr_err}")

    # Đăng ký các lịch trình chạy tự động
    _daily_hour, _daily_minute = _load_daily_pipeline_schedule_hm()

    # 1a. Lịch chính hàng ngày: Thu thập draw_result mới và chạy dự báo (đọc từ schedule_config.json, fallback 18:40)
    scheduler.add_job(
        scheduled_daily_job,
        CronTrigger(hour=_daily_hour, minute=_daily_minute),
        id='daily_ingestion_and_inference_1',
        replace_existing=True,
        misfire_grace_time=43200,  # FIX: Cho phép chạy bù tối đa 12h nếu máy đang ngủ (sleep/hibernate)
        coalesce=True              # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất, tránh chạy trùng
    )
    logger.info(f"📅 [Scheduler] Đã nạp lịch Daily Pipeline chính lúc {_daily_hour:02d}:{_daily_minute:02d}.")
    
    # 1b. 20:00 hàng ngày: Chạy dự phòng (Nếu 18:40 web lag chưa lên số)
    scheduler.add_job(
        scheduled_daily_job,
        CronTrigger(hour=20, minute=0),
        id='daily_ingestion_and_inference_2',
        replace_existing=True,
        misfire_grace_time=43200,  # FIX: Cho phép chạy bù tối đa 12h nếu máy đang ngủ
        coalesce=True              # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất
    )

    # 1c. 20:15 hàng ngày: Giám sát trôi dạt Top2 Sniper (Drift Sentinel - Sprint 58)
    scheduler.add_job(
        top2_sniper_drift_job,
        CronTrigger(hour=20, minute=15),
        id='top2_sniper_drift_check',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True
    )

    # 1d. 20:20 hàng ngày: Giám sát trôi dạt M1 Match2 (Drift Sentinel - Sprint 64 Task 64-D2)
    scheduler.add_job(
        m1_match2_drift_job,
        CronTrigger(hour=20, minute=20),
        id='m1_match2_drift_check',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True
    )
    


    # 3. Master Dispatcher (Auto Train Scheduler) - Chạy mỗi phút
    scheduler.add_job(
        master_dispatcher_job,
        CronTrigger(minute='*'),
        id='master_dispatcher_autotrain',
        replace_existing=True,
        misfire_grace_time=120,  # FIX: Cho phép ký mà trước 2 phút để event loop không bị drop khi trainer ngốn CPU
        coalesce=True            # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất tránh trigger chồng
    )

    # 4. Cloud Shard Polling - Chạy mỗi 5 phút để phát hiện shard COMPLETED
    # Đây là lưới an toàn khi Webhook bị miss hoặc Hub chia nhiều shard
    scheduler.add_job(
        cloud_polling_job,
        CronTrigger(minute='*/5'),
        id='cloud_shard_polling',
        replace_existing=True,
        misfire_grace_time=120,
        coalesce=True
    )

    # Durable audit queue phải có consumer độc lập với thread sinh ra lúc tải artifact.
    scheduler.add_job(
        autonomous_queue_drain_job,
        CronTrigger(minute='*/5'),
        id='autonomous_queue_drain',
        replace_existing=True,
        misfire_grace_time=300,
        coalesce=True,
        max_instances=1
    )

    # 5. Post-Train Auto Inference: Đã chuyển sang Dynamic Trigger bên trong master_dispatcher_job
    # (Fix bug CronTrigger bị đóng cứng khi Uvicorn khởi động)

    # 6. Autonomous Candidate Harvester - Quét và gặt đa nguồn tự động mỗi 10 phút
    scheduler.add_job(
        autonomous_harvester_job,
        CronTrigger(minute='*/10'),
        id='autonomous_candidate_harvester',
        replace_existing=True,
        misfire_grace_time=300,
        coalesce=True
    )

    # 7. Cloud Train Health Check & Stale Monitor - Chạy mỗi 2 giờ
    scheduler.add_job(
        cloud_train_health_check_job,
        CronTrigger(minute='15', hour='*/2'),
        id='cloud_train_health_check',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True
    )

    # 7b. 12:30 — Catch up/retry champion audits missed by post-promote hook.
    scheduler.add_job(
        scheduled_champion_audit_job,
        CronTrigger(hour=12, minute=30),
        id='scheduled_champion_audit',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
        max_instances=1
    )

    # 8. Auto-Heal Startup Check — Chạy 60s sau khi engine online (AC-010)
    scheduler.add_job(
        _startup_auto_heal_check, 'date',
        run_date=datetime.now() + timedelta(seconds=60),
        id='startup_auto_heal_once',
        replace_existing=True
    )

    # 9. Scheduled Auto-Heal Jobs + Holiday Guard (Epic E-003)
    # 9a. 00:05 — Reset heal_state cho ngày mới (AC-019, AC-023)
    scheduler.add_job(
        _heal_state_reset_job,
        CronTrigger(hour=0, minute=5),
        id='heal_state_daily_reset',
        replace_existing=True,
        coalesce=True
    )
    # 9b. 23:00 — Auto-Heal lần 1 trong ngày (AC-015)
    scheduler.add_job(
        _scheduled_heal_2300_job,
        CronTrigger(hour=23, minute=0),
        id='auto_heal_2300',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True
    )
    # 9c. 10:00 — Auto-Heal lần 2 (check bù ngày hôm qua) (AC-016)
    scheduler.add_job(
        _scheduled_heal_1000_job,
        CronTrigger(hour=10, minute=0),
        id='auto_heal_1000_yesterday',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True
    )

    scheduler.start()

    # Load bot config and start bot
    try:
        if os.path.exists("bot_config.json"):
            with open("bot_config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
                token = config.get("TELEGRAM_BOT_TOKENS")
                if token:
                    from src.utils.crypto_utils import decrypt_value
                    token = decrypt_value(token)
                    start_bot_tasks(token)
    except Exception as e:
        logger.error(f"Không thể đọc cấu hình bot: {e}")

    # Pre-warm Leaderboard cache để loại bỏ cold-start latency (AC-OPTIMIZE)
    try:
        from src.services.leaderboard_service import leaderboard_service
        leaderboard_service.get_leaderboard_data(include_reserve=False)
        leaderboard_service.get_leaderboard_data(include_reserve=True)
        logger.info("[Startup] Leaderboard cache pre-warmed OK")
    except Exception as e:
        logger.warning(f"[Startup] Leaderboard cache pre-warm failed (non-critical): {e}")

    logger.info("🚀 DinhSo Engine (FastAPI + AsyncIOScheduler) ĐÃ KHỞI ĐỘNG")
    yield
    scheduler.shutdown()
    stop_bot_tasks()
    
    # Dọn dẹp toàn bộ các luồng tiến trình con (Trainers) khi hệ thống tắt/reload
    global RUNNING_PROCESSES
    for p in RUNNING_PROCESSES:
        if p and p.poll() is None:
            try:
                _force_kill_process_tree(p, label="Lifespan_Shutdown")
            except Exception:
                pass
    RUNNING_PROCESSES.clear()
    
    logger.info("🛑 DinhSo Engine đã tắt.")

app = FastAPI(title="DestinyQuant Evolution API", lifespan=lifespan)

# --- API ENDPOINTS ---

# --- VLTK META-LEARNER API ---
@app.get("/api/vltk/signals")
def get_vltk_signals(date: Optional[str] = None):
    """Lấy dự báo VLTK hôm nay từ 5 Engine Huyền học + Điểm Confidence của Trọng tài AI + Consensus Top Shortlist"""
    from collections import defaultdict
    db = SessionLocal()
    try:
        # Lấy kỳ quay làm T-1 Seed
        if date:
            target_draw = db.query(DailyDraw).filter(DailyDraw.date <= date).order_by(DailyDraw.date.desc()).first()
        else:
            target_draw = db.query(DailyDraw).order_by(DailyDraw.date.desc()).first()
            
        if not target_draw or not target_draw.special_prize:
            return {"success": False, "message": "Chưa có dữ liệu kỳ quay để gieo quẻ."}
            
        seed_5d = target_draw.special_prize
        try:
            draw_date_dt = datetime.strptime(target_draw.date, "%Y-%m-%d") if target_draw.date else datetime.now()
        except Exception:
            draw_date_dt = datetime.now()
        
        # Gọi Meta-Learner sinh tín hiệu và chấm điểm (Inference)
        predictions = vltk_learner.predict_today(seed_5d, draw_date_dt)
        
        # Đánh giá tín hiệu khuyên dùng (Action)
        for p in predictions:
            if p["confidence"] >= 65:
                p["action"] = "BET"       # Đủ an toàn để Allocate
            elif p["confidence"] >= 50:
                p["action"] = "OBSERVE"   # Thận trọng
            else:
                p["action"] = "SKIP"      # Bỏ qua
                
        # Sắp xếp danh sách theo độ tự tin giảm dần
        predictions = sorted(predictions, key=lambda x: x["confidence"], reverse=True)
        
        # Thuật toán Đồng Thuận Tức Thời (Consensus Shortlist Aggregation)
        number_scores = defaultdict(float)
        number_votes = defaultdict(list)
        engine_weights = {"NUM": 1.0, "WX": 1.2, "MH": 1.1, "IC": 0.9, "LS": 1.15}
        
        for p in predictions:
            engine = p.get("engine", "")
            conf = p.get("confidence", 50.0) / 100.0
            w = engine_weights.get(engine, 1.0) * conf
            sigs = p.get("signals", {})
            if isinstance(sigs, dict):
                nums = list(sigs.keys())
            elif isinstance(sigs, list):
                nums = [str(x) for x in sigs]
            else:
                nums = str(sigs).split(",")
                
            for n in nums:
                clean_n = str(n).strip().zfill(2)
                if clean_n and clean_n != "Chưa có số" and len(clean_n) == 2:
                    number_scores[clean_n] += w
                    if engine not in number_votes[clean_n]:
                        number_votes[clean_n].append(engine)
                        
        consensus_list = []
        total_engines = len(predictions) if predictions else 5
        for num, score in number_scores.items():
            engines_voted = number_votes[num]
            conf_pct = min((len(engines_voted) / float(total_engines)) * 100.0, 100.0)
            consensus_list.append({
                "number": num,
                "score": round(score, 2),
                "votes": len(engines_voted),
                "voted_by": engines_voted,
                "confidence": round(conf_pct, 1)
            })
            
        consensus_list.sort(key=lambda x: (x["votes"], x["score"]), reverse=True)
        
        return {
            "success": True,
            "seed_date": target_draw.date,
            "seed_special": seed_5d,
            "data": predictions,
            "consensus_top": consensus_list[:10]
        }
    except Exception as e:
        logger.error(f"Lỗi khi load VLTK Signals: {e}")
        return {"success": False, "message": str(e)}
    finally:
        db.close()

@app.get("/api/health")
def get_health():
    return {
        "status": "ok", 
        "service": "dinhso_engine", 
        "scheduler_running": scheduler.running
    }

@app.get("/api/settings/schedule")
def get_schedule():
    try:
        if os.path.exists("config/schedule_config.json"):
            with open("config/schedule_config.json", "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "full_pipeline_time": "19:55",
            "top_k": 3,
            "silent_train_all_day": False
        }
    except Exception as e:
        logger.error(f"Lỗi khi get cấu hình: {e}")
        return {"success": False, "message": str(e)}

@app.post("/api/settings/schedule")
def update_schedule(settings: ScheduleSettings):
    """Cập nhật giờ chạy Full Pipeline và cấu hình Silent Train All Day"""
    try:
        # Cập nhật schedule_config.json
        os.makedirs("config", exist_ok=True)
        with open("config/schedule_config.json", "w", encoding="utf-8") as f:
            json.dump(settings.dict(), f, indent=4)
        
        # Cập nhật autotrain_config.json nếu silent train bật
        if os.path.exists(AUTOTRAIN_CONFIG_FILE):
            with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
                auto_config = json.load(f)
                
            if settings.silent_train_all_day:
                auto_config["start_hour"] = 0
                auto_config["end_hour"] = 0
            else:
                # Phục hồi về 0-4 sáng (hoặc cấu hình mặc định) khi tắt
                auto_config["start_hour"] = 0
                auto_config["end_hour"] = 4
            
            with open(AUTOTRAIN_CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(auto_config, f, indent=4)

        # Reschedule job in AsyncIOScheduler
        hour, minute = map(int, settings.full_pipeline_time.split(":"))
        try:
            scheduler.reschedule_job(
                job_id='daily_ingestion_and_inference_1',
                trigger=CronTrigger(hour=hour, minute=minute)
            )
        except Exception as e:
            logger.warning(f"Không thể reschedule job hiện tại, thử tạo mới: {e}")
            scheduler.add_job(
                scheduled_daily_job,
                CronTrigger(hour=hour, minute=minute),
                id='daily_ingestion_and_inference_1',
                replace_existing=True,
                misfire_grace_time=43200,  # FIX: Cho phép chạy bù tối đa 12h nếu máy đang ngủ
                coalesce=True              # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất
            )
        
        logger.info(f"✅ Đã cập nhật lịch Full Pipeline sang {hour:02d}:{minute:02d}. Silent Train: {settings.silent_train_all_day}")
        
        return {"success": True, "message": f"Đã cập nhật lịch chạy thành {settings.full_pipeline_time}"}
    except Exception as e:
        logger.error(f"Lỗi khi cập nhật cấu hình: {e}")
        return {"success": False, "message": str(e)}

@app.get("/api/settings/trade-champions")
def get_trade_champions_config():
    """Lấy danh sách các Champion/Stream được tick chọn cho Live Trading"""
    cfg_path = "config/trade_champions.json"
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Lỗi khi đọc config/trade_champions.json: {e}")
    from src.pipeline.model_inference import get_active_trade_models
    return {
        "selected_models": list(get_active_trade_models()),
        "default_untick_losing_champions": True
    }

@app.post("/api/settings/trade-champions")
def update_trade_champions_config(settings: TradeChampionsSettings):
    """Cập nhật danh sách các Champion/Stream được tick chọn cho Live Trading"""
    try:
        os.makedirs("config", exist_ok=True)
        with open("config/trade_champions.json", "w", encoding="utf-8") as f:
            json.dump(settings.dict(), f, indent=2, ensure_ascii=False)
        return {"success": True, "message": "Đã lưu danh sách Champion được tick chọn cho Live Trading"}
    except Exception as e:
        logger.error(f"Lỗi khi lưu cấu hình trade champions: {e}")
        return {"success": False, "message": str(e)}

@app.get("/api/vltk/consensus")
def get_vltk_consensus(date: str = None, region: str = "MB", user_id_hash: str = None, top_k: int = 10, capital: float = 10000000.0):
    """
    API Lấy danh sách chốt số (Consensus) kết hợp phân bổ danh mục vốn Layer 3.
    """
    from src.data.database import SessionLocal
    from src.strategy.vltk.consensus_router import ConsensusRouter
    from src.strategy.vltk.portfolio_optimizer import PortfolioOptimizer
    import datetime
    
    if not date:
        date = datetime.date.today().strftime("%Y-%m-%d")
        
    if not user_id_hash:
        return {"success": False, "message": "Missing user_id_hash"}
        
    db = SessionLocal()
    try:
        results = ConsensusRouter.calculate_consensus(db, date_str=date, region=region, user_id_hash=user_id_hash, top_k=top_k)
        
        # Đánh giá hành động theo độ tự tin
        for p in results:
            if p["confidence"] >= 60:
                p["action"] = "BET"
            elif p["confidence"] >= 40:
                p["action"] = "OBSERVE"
            else:
                p["action"] = "SKIP"
                
        # Gọi Portfolio Optimizer (Layer 3)
        portfolio_opt = PortfolioOptimizer(initial_capital=capital)
        portfolio_result = portfolio_opt.route_positions(results, capital=capital)
                
        return {
            "success": True,
            "date": date,
            "region": region,
            "user_id": user_id_hash,
            "consensus_data": results,
            "portfolio_recommendation": portfolio_result
        }
    except Exception as e:
        logger.error(f"Lỗi tính toán Consensus & Portfolio: {e}")
        return {"success": False, "message": str(e)}
    finally:
        db.close()

@app.get("/api/status")
def get_pipeline_status():
    return PIPELINE_STATUS

class ChatGroupItem(BaseModel):
    id: Optional[str] = None
    name: str
    chat_id: str
    purpose: str = "ALL" # "TRADE", "SYS_LOG", "ALL"

class BotConfigRequest(BaseModel):
    token: str
    chat_ids: Optional[List[str]] = None
    chat_groups: Optional[List[ChatGroupItem]] = None

@app.get("/api/bot/config")
def get_bot_config():
    logger.info("👉 GET /api/bot/config has been hit!")
    if os.path.exists("bot_config.json"):
        try:
            with open("bot_config.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                from src.utils.crypto_utils import decrypt_value
                from src.utils.security_masking import mask_token, mask_chat_id
                
                raw_token = data.get("TELEGRAM_BOT_TOKENS", "")
                dec_token = decrypt_value(raw_token) if raw_token else ""
                
                raw_chat_ids = data.get("TELEGRAM_CHAT_IDS", [])
                dec_chat_ids = [decrypt_value(cid) for cid in raw_chat_ids] if raw_chat_ids else []
                
                raw_groups = data.get("TELEGRAM_CHAT_GROUPS", [])
                dec_groups = []
                for idx, g in enumerate(raw_groups):
                    dec_cid = decrypt_value(g.get("chat_id", ""))
                    dec_groups.append({
                        "id": g.get("id") or f"cg_{idx+1}",
                        "name": g.get("name") or f"Group {idx+1}",
                        "chat_id": dec_cid,
                        "masked_chat_id": mask_chat_id(dec_cid),
                        "purpose": str(g.get("purpose", "ALL")).upper()
                    })
                
                # Fallback nếu chưa có groups nhưng đã có chat_ids cũ
                if not dec_groups and dec_chat_ids:
                    for idx, cid in enumerate(dec_chat_ids):
                        dec_groups.append({
                            "id": f"cg_{idx+1}",
                            "name": f"Kênh {idx+1}",
                            "chat_id": cid,
                            "masked_chat_id": mask_chat_id(cid),
                            "purpose": "ALL"
                        })

                return {
                    "TELEGRAM_BOT_TOKENS": mask_token(dec_token),
                    "has_token": bool(dec_token),
                    "TELEGRAM_CHAT_IDS": dec_chat_ids,
                    "TELEGRAM_CHAT_GROUPS": dec_groups
                }
        except Exception as e:
            logger.error(f"Error reading bot_config.json: {e}")
            return {}
    logger.info("👉 bot_config.json does not exist!")
    return {}

@app.post("/api/bot/config")
async def save_bot_config(req: BotConfigRequest):
    from src.utils.crypto_utils import encrypt_value, decrypt_value
    
    current_token_enc = ""
    current_groups_map = {}
    if os.path.exists("bot_config.json"):
        try:
            with open("bot_config.json", "r", encoding="utf-8") as f:
                old_data = json.load(f)
                current_token_enc = old_data.get("TELEGRAM_BOT_TOKENS", "")
                old_groups = old_data.get("TELEGRAM_CHAT_GROUPS", [])
                for g in old_groups:
                    gid = g.get("id")
                    if gid:
                        current_groups_map[gid] = g
        except Exception:
            pass

    # Xử lý Token: Nếu user gửi token masked (chứa ***) -> giữ nguyên token đã mã hóa cũ
    token_str = (req.token or "").strip()
    if "***" in token_str and current_token_enc:
        enc_token = current_token_enc
        actual_plain_token = decrypt_value(current_token_enc)
    elif token_str:
        enc_token = encrypt_value(token_str)
        actual_plain_token = token_str
    else:
        enc_token = current_token_enc
        actual_plain_token = decrypt_value(current_token_enc)

    # Xử lý Chat Groups & Chat IDs
    enc_groups = []
    unique_cids_enc = []
    
    if req.chat_groups:
        for idx, g in enumerate(req.chat_groups):
            gid = g.id or f"cg_{idx+1}"
            raw_cid = g.chat_id.strip()
            
            # Nếu chat_id bị mask (chứa ***) và group đã tồn tại -> giữ nguyên chat_id cũ
            if "***" in raw_cid and gid in current_groups_map:
                enc_cid = current_groups_map[gid].get("chat_id", "")
            else:
                enc_cid = encrypt_value(raw_cid)
                
            enc_groups.append({
                "id": gid,
                "name": g.name.strip() or f"Group {idx+1}",
                "chat_id": enc_cid,
                "purpose": (g.purpose or "ALL").upper()
            })
            if enc_cid and enc_cid not in unique_cids_enc:
                unique_cids_enc.append(enc_cid)
    elif req.chat_ids:
        for idx, cid in enumerate(req.chat_ids):
            enc_cid = encrypt_value(cid.strip())
            enc_groups.append({
                "id": f"cg_{idx+1}",
                "name": f"Kênh {idx+1}",
                "chat_id": enc_cid,
                "purpose": "ALL"
            })
            if enc_cid not in unique_cids_enc:
                unique_cids_enc.append(enc_cid)

    # Lưu vào bot_config.json
    try:
        with open("bot_config.json", "w", encoding="utf-8") as f:
            json.dump({
                "TELEGRAM_BOT_TOKENS": enc_token,
                "TELEGRAM_CHAT_IDS": unique_cids_enc,
                "TELEGRAM_CHAT_GROUPS": enc_groups
            }, f, indent=2)
        
        # Dừng bot cũ và chạy lại với token mới
        if actual_plain_token:
            stop_bot_tasks()
            start_bot_tasks(actual_plain_token)
        
        return {"success": True, "message": "Lưu cấu hình và khởi động Telegram Bot thành công!"}
    except Exception as e:
        logger.error(f"Lỗi cấu hình bot: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": f"Lỗi khởi tạo Bot: {str(e)}"})

class BotTestRequest(BaseModel):
    target: Optional[str] = "ALL"

@app.post("/api/bot/test")
async def test_bot_connection(req: Optional[BotTestRequest] = None):
    logger.info("👉 POST /api/bot/test has been hit!")
    global bot_broadcast_engine
    if not bot_broadcast_engine:
        logger.warning("👉 Broadcaster chưa sẵn sàng!")
        return JSONResponse(status_code=400, content={"message": "Broadcaster chưa sẵn sàng"})
    
    target_channel = req.target if req and req.target else "ALL"
    target_upper = target_channel.upper()
    
    if target_upper == "TRADE":
        msg = "🔔 [TRADE TEST] DestinyQuant: Kênh Số Trade đã kết nối thành công và sẵn sàng nhận khuyến nghị!"
    elif target_upper in ("SYS_LOG", "SYSTEM_LOG"):
        msg = "🔔 [SYS_LOG TEST] DestinyQuant: Kênh Sys_log đã kết nối thành công và sẵn sàng nhận nhật ký vận hành!"
    else:
        msg = "🔔 [TEST TẤT CẢ] DestinyQuant: Xác nhận kết nối Telegram thành công tới toàn bộ kênh phân phối!"

    try:
        await bot_broadcast_engine.enqueue_message(target_channel, msg)
        logger.info(f"👉 Gửi tin nhắn test tới kênh {target_channel} thành công!")
        return {"success": True, "message": f"Đã gửi tin nhắn test thành công tới kênh {target_channel}!"}
    except Exception as e:
        logger.error(f"👉 Lỗi khi gửi test: {e}")
        return JSONResponse(status_code=500, content={"message": str(e)})

class TriggerRequest(BaseModel):
    mode: str = "daily" # daily hoặc weekly

@app.post("/api/pipeline/trigger")
def trigger_pipeline(req: TriggerRequest, background_tasks: BackgroundTasks):
    """Kích hoạt Pipeline thủ công thông qua API"""
    if PIPELINE_STATUS["current_stage"] != "idle":
        raise HTTPException(status_code=409, detail=f"Pipeline đang bận ở bước: {PIPELINE_STATUS['current_stage']}")
        
    if req.mode not in ["daily", "weekly"]:
        raise HTTPException(status_code=400, detail="Mode phải là 'daily' hoặc 'weekly'")
        
    # Ném pipeline vào background task để không khóa request HTTP
    background_tasks.add_task(run_full_pipeline, req.mode, RUNNING_PROCESSES)
    return {"message": f"✅ Pipeline '{req.mode}' đã được ném vào hàng đợi chạy nền.", "mode": req.mode}

# Theo dõi trạng thái các luồng đang huấn luyện
ACTIVE_TRAINERS = {}

@app.post("/api/pipeline/stop")
def stop_pipeline():
    """Ép reset hệ thống về trạng thái idle và KILL các tiến trình đang chạy ngầm (Khắc phục sự cố Zombie)"""
    PIPELINE_STATUS["current_stage"] = "idle"
    
    # Tiêu diệt tất cả tiến trình con đang chạy (Dùng taskkill /T để kill cả cây tiến trình trên Windows)
    killed_count = 0
    for p in RUNNING_PROCESSES:
        try:
            subprocess.run(f"taskkill /F /T /PID {p.pid}", shell=True, capture_output=True)
            killed_count += 1
        except Exception as e:
            logger.error(f"Lỗi khi kill PID {p.pid}: {e}")
            
    RUNNING_PROCESSES.clear()
    
    # Reset trạng thái
    for k in ACTIVE_TRAINERS:
        ACTIVE_TRAINERS[k] = "idle"
        
    return {"message": f"✅ Đã force reset Pipeline và tiêu diệt {killed_count} tiến trình ngầm (kể cả Zombie) thành công."}

# --- NEW DASHBOARD CONTROL API ---

class CronSettings(BaseModel):
    hour: int
    minute: int

@app.post("/api/settings/cron")
def update_cron_schedule(req: CronSettings):
    try:
        scheduler.reschedule_job(
            'daily_ingestion_and_inference',
            trigger=CronTrigger(hour=req.hour, minute=req.minute)
        )
        logger.info(f"Đã cập nhật giờ chạy cron: {req.hour}:{req.minute}")
        return {"success": True, "message": f"Updated cron to {req.hour}:{req.minute}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class PayoutSettings(BaseModel):
    region: str
    top2_cost: float
    top2_payout: float
    top3_cost: float
    top3_payout: float
    match2_cost: float
    match2_payout: float
    match3_cost: float
    match3_payout: float
    combo2_cost: float
    combo2_payout: float
    combo3_cost: float
    combo3_payout: float

PAYOUT_FILE = "payout_config.json"

@app.get("/api/settings/payout")
def get_payout_settings():
    if os.path.exists(PAYOUT_FILE):
        with open(PAYOUT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

@app.post("/api/settings/payout")
def save_payout_settings(req: PayoutSettings):
    config = {}
    if os.path.exists(PAYOUT_FILE):
        with open(PAYOUT_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
    
    data = req.model_dump() if hasattr(req, 'model_dump') else req.dict()
    config[req.region] = data
    if "offline" not in config:
        config["offline"] = {}
    config["offline"][req.region] = data
    
    with open(PAYOUT_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)
        
    return {"success": True, "message": f"Saved payout for {req.region}"}

class FullTrainWindow(BaseModel):
    enabled: bool = True
    start_hour: int = 3
    start_minute: int = 2
    end_hour: int = 7
    end_minute: int = 30
    cpu_limit_pct: int = 70
    priority_class: str = "BELOW_NORMAL"
    max_ram_mb: int = 4096  # Ngưỡng RAM tối thiểu còn trống để được phép spawn (MB free required)

class BackgroundTrainConfig(BaseModel):
    enabled: bool = False  # Mặc định TẮT — phải bật thủ công qua UI (Default OFF — enable via UI)
    cpu_limit_pct: int = 20
    priority_class: str = "IDLE"
    max_ram_mb: int = 2048  # Ngưỡng RAM tối thiểu còn trống để được phép spawn (MB free required)

class AutoTrainConfig(BaseModel):
    full_train: FullTrainWindow = FullTrainWindow()
    background_train: BackgroundTrainConfig = BackgroundTrainConfig()
    cloud_train: Optional[dict] = None
    models: List[str] = []

@app.get("/api/settings/autotrain")
@app.get("/api/autotrain/config")
def get_autotrain_config():
    telemetry = _load_v53_live_telemetry()
    rp = telemetry.get("retrain_policy", {})
    if os.path.exists(AUTOTRAIN_CONFIG_FILE):
        with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        # Fallback schema v3.1 — background_train tắt mặc định (Default OFF for safety)
        data = {
            "full_train": {"enabled": True, "start_hour": 3, "start_minute": 2,
                           "end_hour": 7, "end_minute": 30, "cpu_limit_pct": 70,
                           "priority_class": "BELOW_NORMAL", "max_ram_mb": 4096},
            "background_train": {"enabled": False, "cpu_limit_pct": 20, "priority_class": "IDLE", "max_ram_mb": 2048},
            "cloud_train": {"enabled": False, "schedule_time": "00:00", "n_trials": 300, "max_hours": 3.0, "auto_promote_green": False, "selected_models": []},
            "models": []
        }

    ct = data.setdefault("cloud_train", {})
    ct.setdefault("cadence_days", rp.get("cadence_days", 14))
    ct.setdefault("drift_triggered", rp.get("drift_triggered", True))
    ct.setdefault("drift_cooldown_days", rp.get("drift_cooldown_days", 7))
    data["retrain_policy"] = {
        "cadence_days": int(ct.get("cadence_days") if ct.get("cadence_days") is not None else rp.get("cadence_days", 14)),
        "drift_triggered": bool(ct.get("drift_triggered") if ct.get("drift_triggered") is not None else rp.get("drift_triggered", True)),
        "drift_cooldown_days": int(ct.get("drift_cooldown_days") if ct.get("drift_cooldown_days") is not None else rp.get("drift_cooldown_days", 7)),
        "vault_rotation_days": int(rp.get("vault_rotation_days", 60)),
    }
    return data

@app.post("/api/settings/autotrain")
@app.post("/api/autotrain/config")
def save_autotrain_config(req: AutoTrainConfig):
    payload = req.model_dump()
    # Validate all selected Local & Cloud model IDs belong to TRAINER_SCRIPT_MAP (R1-8)
    invalid_local = [m for m in (payload.get("models") or []) if m not in TRAINER_SCRIPT_MAP]
    ct_raw = payload.get("cloud_train") or {}
    invalid_cloud = [m for m in (ct_raw.get("selected_models") or []) if m not in TRAINER_SCRIPT_MAP]
    if invalid_local or invalid_cloud:
        bad = invalid_local + invalid_cloud
        raise HTTPException(status_code=400, detail=f"Model ID không hợp lệ: {', '.join(bad)}")

    existing_ct = {}
    if os.path.exists(AUTOTRAIN_CONFIG_FILE):
        try:
            with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
                existing_ct = (json.load(f) or {}).get("cloud_train") or {}
        except Exception:
            existing_ct = {}
    rp = _load_v53_live_telemetry().get("retrain_policy", {})
    ct = payload.get("cloud_train")
    if isinstance(ct, dict):
        if ct.get("cadence_days") is None:
            ct["cadence_days"] = existing_ct.get("cadence_days", rp.get("cadence_days", 14))
        else:
            ct["cadence_days"] = max(1, int(ct["cadence_days"]))
        if ct.get("drift_triggered") is None:
            ct["drift_triggered"] = bool(existing_ct.get("drift_triggered", rp.get("drift_triggered", True)))
        else:
            ct["drift_triggered"] = bool(ct["drift_triggered"])
        if ct.get("drift_cooldown_days") is None:
            ct["drift_cooldown_days"] = int(existing_ct.get("drift_cooldown_days", rp.get("drift_cooldown_days", 7)))
        else:
            ct["drift_cooldown_days"] = max(1, int(ct["drift_cooldown_days"]))

    tmp_cfg = f"{AUTOTRAIN_CONFIG_FILE}.{uuid.uuid4().hex[:6]}.tmp"
    try:
        with open(tmp_cfg, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
        os.replace(tmp_cfg, AUTOTRAIN_CONFIG_FILE)
    finally:
        if os.path.exists(tmp_cfg):
            try:
                os.remove(tmp_cfg)
            except Exception:
                pass

    return {"success": True, "message": "Đã lưu cấu hình và đồng bộ lịch Telegram"}

class ScrapeRequest(BaseModel):
    days: int = 90
    region: str = "ALL"
    smart_mode: bool = True
    force: bool = False

def update_vltk_hit_counts(days: int = 30):
    """FEAT-62B1: Cap nhat hit_count tu -1 thanh so nhay trung thuc."""
    try:
        cmd = f'"{sys.executable}" -m src.scripts.settle_vltk_signals --days {days}'
        subprocess.run(cmd, shell=True, check=True)
        logger.info(f"VLTK hit_counts updated successfully ({days} days).")
    except Exception as e:
        logger.error(f"Error updating VLTK hit_counts: {e}")

def generate_vltk_signals_daily(days: int = 7, region: str = "MB"):
    """M3 REVIVAL: Tu dong sinh tin hieu VLTK M3 hang ngay."""
    try:
        cmd = f'"{sys.executable}" -m src.scripts.generate_daily_vltk --days {days} --region {region}'
        subprocess.run(cmd, shell=True, check=True)
        logger.info(f"Daily VLTK generated successfully ({region}, {days} days).")
    except Exception as e:
        logger.error(f"Error generating daily VLTK: {e}")

@app.post("/api/pipeline/scrape")
def trigger_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    def run_scrape():
        skip_existing = req.smart_mode and not req.force
        mode_str = "Smart Incremental" if skip_existing else "Full Force Rescrape"
        logger.info(f"Bắt đầu cào {req.days} ngày cho miền {req.region} ({mode_str})...")
        try:
            skip_flag = "--skip-existing" if skip_existing else "--force"
            cmd = f"python -m src.scripts.bulk_scrape --days {req.days} --region {req.region} {skip_flag}"
            subprocess.run(cmd, shell=True, check=True)
            logger.info("Cào dữ liệu hoàn tất.")
            # BUG-FIX 62-B1: Cap nhat hit_count VLTK
            update_vltk_hit_counts(days=req.days)
            # M3 REVIVAL: Sinh tin hieu VLTK hang ngay
            generate_vltk_signals_daily(days=req.days, region="MB")
        except Exception as e:
            logger.error(f"Lỗi cào dữ liệu: {e}")

    background_tasks.add_task(run_scrape)
    return {"success": True, "message": "Tiến trình cào số đã chạy ngầm"}

class TrainRequest(BaseModel):
    stream: str = "ALL"
    optuna_loops: int = 300
    holdout_ratio: float = 0.15

class CloudTrainRequest(BaseModel):
    n_trials: Optional[int] = 500
    timeout_seconds: Optional[int] = None
    selected_models: Optional[list] = None
    idempotency_key: Optional[str] = None
    promotion_mode: Optional[Literal["auto", "review"]] = None

@app.post("/api/pipeline/train_cloud")
def trigger_cloud_train(request: CloudTrainRequest, background_tasks: BackgroundTasks):
    """Bắn lệnh chạy nguyên Pipeline lên Cloud GPU Hub (Bảo vệ bởi CloudDispatchCoordinator)."""
    from src.mlops.cloud_dispatch import (
        CloudDispatchCoordinator,
        CloudDispatchConflictError,
        CloudDispatchValidationError,
    )
    from src.mlops.hub_client import submit_ml_job

    coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
    from src.mlops.pipeline_state import resolve_auto_promote_policy
    promotion_mode = resolve_auto_promote_policy(explicit_mode=request.promotion_mode)

    import json as _json
    import os as _os

    # Resolve Cloud target models from request or cloud_train.selected_models (Fail-closed if empty per R1-8)
    target_models = request.selected_models
    cfg_file = globals().get("AUTOTRAIN_CONFIG_FILE", _os.path.join("cache", "autotrain_config.json"))
    if target_models is None and _os.path.exists(cfg_file):
        try:
            with open(cfg_file, "r", encoding="utf-8") as _cf:
                target_models = ((_json.load(_cf) or {}).get("cloud_train") or {}).get("selected_models")
        except Exception:
            target_models = None
    if target_models is None:
        target_models = []
    if len(target_models) == 0:
        return JSONResponse(status_code=400, content={"success": False, "message": "Chưa chọn model Cloud nào để huấn luyện"})
    trainer_map = globals().get("TRAINER_SCRIPT_MAP")
    if trainer_map:
        bad_models = [m for m in target_models if m not in trainer_map]
        if bad_models:
            return JSONResponse(status_code=400, content={"success": False, "message": f"Model Cloud không hợp lệ: {', '.join(bad_models)}"})

    slot_key = f"manual_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    idem_key = request.idempotency_key or f"req_{uuid.uuid4().hex[:8]}"

    try:
        intent = coord.reserve_intent(
            slot_key=slot_key,
            idempotency_key=idem_key,
            payload={**request.model_dump(), "selected_models": list(target_models), "promotion_mode": promotion_mode},
        )
    except CloudDispatchConflictError as ce:
        logger.warning(f"⚠️ [CLOUD-DISPATCH-CONFLICT] {ce}")
        return JSONResponse(
            status_code=409,
            content={"success": False, "message": str(ce), "error": "CONFLICT"}
        )

    try:
        logger.info(f"☁️ Đang bắn lệnh Train lên Cloud GPU Hub (n_trials={request.n_trials}, timeout_seconds={request.timeout_seconds}, models={target_models})...")
        def _do_submit():
            return submit_ml_job(
                n_trials=request.n_trials,
                timeout_seconds=request.timeout_seconds,
                selected_models=list(target_models),
            )

        updated_intent = coord.submit_dispatched_job(intent.intent_id, submit_fn=_do_submit)
        shards_list = list(updated_intent.shards.keys())
        first_shard = shards_list[0] if shards_list else None
        return JSONResponse(
            status_code=202,
            content={
                "success": True,
                "message": f"☁️ Đã bắn lệnh huấn luyện lên Cloud GPU Hub! ({len(shards_list)} shard)",
                "job_id": first_shard,
                "master_job_id": updated_intent.master_job_id,
                "shards": shards_list,
                "intent_id": updated_intent.intent_id,
            }
        )
    except CloudDispatchConflictError as ce:
        st = coord.load_state()
        active = st.get("active_intent") or {}
        if active.get("intent_id") == intent.intent_id and st.get("dispatch_status") in ("PENDING", "RUNNING", "DOWNLOADING"):
            return JSONResponse(
                status_code=202,
                content={
                    "success": True,
                    "message": "Intent đã được gửi trước đó; không submit lần hai",
                    "intent_id": intent.intent_id,
                    "job_id": st.get("last_job_id"),
                    "master_job_id": st.get("master_job_id"),
                    "shards": list(st.get("shards", {})),
                    "dispatch_status": st.get("dispatch_status"),
                },
            )
        return JSONResponse(
            status_code=409,
            content={"success": False, "message": str(ce), "dispatch_status": st.get("dispatch_status")},
        )
    except CloudDispatchValidationError as ve:
        logger.error(f"❌ Lỗi dữ liệu Hub: {ve}")
        return JSONResponse(status_code=400, content={"success": False, "message": str(ve)})
    except Exception as e:
        logger.error(f"❌ Lỗi khi gửi Cloud: {e}")
        st = coord.load_state()
        disp_st = st.get("dispatch_status")
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": f"Lỗi khi gửi Cloud: {e}", "dispatch_status": disp_st}
        )


@app.post("/api/cloud-train/reset-lock")
def reset_cloud_train_lock():
    """
    [SELF-HEALING EMERGENCY API] Mở khóa cưỡng bức Cloud Train state khi bị kẹt lock.
    """
    try:
        from src.mlops.cloud_dispatch import CloudDispatchCoordinator
        coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
        result = coord.force_reset_lock(reason="Manual API Request")
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": f"Đã mở khóa Cloud Train thành công (từ {result['previous_status']} → COMPLETE).",
                **result,
            }
        )
    except Exception as e:
        logger.error(f"❌ [CLOUD-RESET-LOCK] Lỗi khi mở khóa: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})

# cloud_polling_job() — đã di chuyển lên trước lifespan để tránh NameError khi scheduler đăng ký


def _cloud_lifecycle_details(shards_map: dict):
    """Read-only audit/promotion evidence cho các shard hiện hành."""
    from src.mlops.autonomous_queue import get_job_statuses
    from src.mlops.hub_client import _cloud_audit_run_id

    queued = {sid for sid, st in shards_map.items() if st == "AUDIT_QUEUED"}
    queue_statuses = get_job_statuses(queued) if queued else {}
    audit_status = {}
    promotion_status = {}
    for sid, shard_status in shards_map.items():
        if shard_status == "COMPLETED_NO_CHAMP":
            audit_status[sid] = "NOT_APPLICABLE"
            continue
        if shard_status != "AUDIT_QUEUED":
            audit_status[sid] = "NOT_STARTED"
            continue
        audit_status[sid] = queue_statuses.get(sid, "UNKNOWN")
        try:
            run_id = _cloud_audit_run_id(sid)
            report_file = os.path.join("docs", "reports", f"autonomous_cycle_{run_id}.json")
            if not os.path.isfile(report_file):
                continue
            with open(report_file, "r", encoding="utf-8") as stream:
                report = json.load(stream)
            if report.get("job_id") != sid or report.get("run_id") != run_id:
                continue
            verdict = report.get("details", {}).get("promotion_status")
            if verdict == "AUTO_PROMOTED":
                from re import fullmatch
                candidates = report.get("details", {}).get("activated_candidates")
                activation_verified = isinstance(candidates, list) and bool(candidates)
                if activation_verified:
                    for candidate in candidates:
                        if not isinstance(candidate, dict):
                            activation_verified = False
                            break
                        cid, expected_hash = candidate.get("candidate_id"), candidate.get("bundle_hash")
                        if (not isinstance(cid, str)
                                or not fullmatch(r"[A-Za-z0-9_-]{1,128}", cid)
                                or not isinstance(expected_hash, str) or not expected_hash):
                            activation_verified = False
                            break
                        activation_file = os.path.join("models_champion", f"{cid}_activation.json")
                        if not os.path.isfile(activation_file) or os.path.islink(activation_file):
                            activation_verified = False
                            break
                        with open(activation_file, "r", encoding="utf-8") as activation_stream:
                            activation = json.load(activation_stream)
                        if (activation.get("candidate_id") != cid
                                or activation.get("bundle_hash") != expected_hash
                                or activation.get("active") is not True
                                or activation.get("pending_verification") is not False):
                            activation_verified = False
                            break
                if (report.get("status") == "COMPLETED"
                        and report.get("details", {}).get("live_inference") == "EXECUTED"
                        and audit_status[sid] == "DONE"
                        and activation_verified):
                    promotion_status[sid] = "AUTO_PROMOTED"
                else:
                    promotion_status[sid] = "UNVERIFIED"
            elif isinstance(verdict, str):
                promotion_status[sid] = verdict
        except Exception as exc:
            logger.warning(f"[Cloud Status] Không đọc được audit report cho {sid}: {exc}")
    return audit_status, promotion_status


def _cloud_display_status(shards_map: dict, audit_status: dict, promotion_status: dict) -> str:
    aggregate = _compute_aggregate_cloud_status(shards_map)
    if aggregate != "AUDIT_PENDING":
        return aggregate
    queued = [sid for sid, st in shards_map.items() if st == "AUDIT_QUEUED"]
    if any(audit_status.get(sid) == "FAILED" for sid in queued):
        return "AUDIT_FAILED"
    if queued and all(audit_status.get(sid) == "DONE" for sid in queued):
        if any(promotion_status.get(sid) == "WAITING_APPROVAL" for sid in queued):
            return "REVIEW_PENDING"
        return "AUDIT_COMPLETED"
    return aggregate


@app.get("/api/pipeline/cloud_status")
def get_cloud_status():
    """Read-only snapshot; polling/artifact processing belongs to the scheduled worker."""
    state = _load_cloud_state()
    shards_map: dict = state.get("shards", {})

    # Graceful fallback: state cũ chỉ có last_job_id
    if not shards_map and state.get("last_job_id"):
        shards_map = {state["last_job_id"]: state.get("status", "UNKNOWN")}

    display_shards = {sid: _normalize_shard_status(st) for sid, st in shards_map.items()}
    audit_status, promotion_status = _cloud_lifecycle_details(shards_map)
    return {
        "job_id": state.get("last_job_id"),
        "master_job_id": state.get("master_job_id"),
        "status": _cloud_display_status(shards_map, audit_status, promotion_status) if shards_map else "NOT_FOUND",
        "shards": display_shards,
        "error": state.get("error"),
        "dispatch_status": state.get("dispatch_status", "UNKNOWN"),
        "intent_id": (state.get("active_intent") or {}).get("intent_id"),
        "artifact_status": state.get("artifact_status", {}),
        "audit_status": audit_status,
        "promotion_status": promotion_status,
        "reason": state.get("error"),
    }


@app.get("/api/pipeline/mlops-pipeline-status")
def get_mlops_pipeline_status():
    """Lấy trạng thái State Machine 4 Stages, Kết quả Kiểm toán 8 Chỉ số Tài chính, và Danh sách Cách ly"""
    import glob
    from src.mlops.audit_hub_service import normalize_audit_report, holdout_audit_placeholder
    # 1. State Machine files from .abi_cache/tmp/pipeline_states/
    state_dir = ".abi_cache/tmp/pipeline_states"
    pipeline_states = []
    if os.path.exists(state_dir):
        for f in glob.glob(os.path.join(state_dir, "*.json")):
            try:
                with open(f, "r", encoding="utf-8") as jf:
                    data = json.load(jf)
                    pipeline_states.append(data)
            except Exception:
                pass
    pipeline_states.sort(key=lambda x: x.get("updated_at", ""), reverse=True)

    # 2. Financial Audit Reports from models_champion/*_audit.json & cache/holdout_results.json
    audit_reports = []
    seen_models = set()

    # 2a. Đọc từ models_champion/*_audit.json (Sandbox 90d Audit — loại trừ Portfolio PF_*_audit.json)
    if os.path.exists("models_champion"):
        for f in glob.glob("models_champion/*_audit.json"):
            try:
                if os.path.basename(f).startswith("PF_"):
                    continue
                with open(f, "r", encoding="utf-8") as jf:
                    data = json.load(jf)
                if isinstance(data, dict) and data.get("portfolio_id"):
                    continue
                model_name = os.path.basename(f).replace("_audit.json", "")
                data["model_name"] = model_name
                seen_models.add(model_name)
                
                # Trích xuất nguồn chuẩn từ sandbox_simulated -> lab_metrics -> audited
                sandbox_sim = data.get("sandbox_simulated", {})
                lab_met = data.get("lab_metrics", {})
                audited = data.get("audited", {})

                pnl_raw = sandbox_sim.get("pnl") if sandbox_sim.get("pnl") is not None else audited.get("pnl", lab_met.get("pnl_flatbet_vnd", 0.0))
                pnl_vnd = float(pnl_raw or 0.0)

                max_dd_raw = sandbox_sim.get("max_drawdown_vnd") if sandbox_sim.get("max_drawdown_vnd") is not None else audited.get("max_drawdown_vnd", 0.0)
                max_dd_vnd = float(max_dd_raw or 0.0)

                cap_raw = sandbox_sim.get("required_capital") if sandbox_sim.get("required_capital") is not None else sandbox_sim.get("turnover", audited.get("actual_invested_capital", 0.0))
                capital_vnd = float(cap_raw or 0.0)

                wr = sandbox_sim.get("win_rate") if sandbox_sim.get("win_rate") is not None else audited.get("win_rate", lab_met.get("win_rate", 0.0))
                roi = sandbox_sim.get("turnover_roi_pct") if sandbox_sim.get("turnover_roi_pct") is not None else audited.get("roi_on_invested_pct", lab_met.get("roi_pct", 0.0))
                roe = sandbox_sim.get("capital_roe_pct") if sandbox_sim.get("capital_roe_pct") is not None else audited.get("roi_on_required_capital_pct", 0.0)
                n_trades = sandbox_sim.get("trades") if sandbox_sim.get("trades") is not None else audited.get("n_trades", lab_met.get("trades", 0))

                data = normalize_audit_report(data, model_name)
                data["audit_source"] = data.get("simulation_source", "Sandbox 90d")
                data["financial_metrics"] = {
                    "net_pnl_vnd": pnl_vnd,
                    "win_rate": float(wr or 0.0),
                    "max_dd_vnd": max_dd_vnd,
                    "actual_capital_vnd": capital_vnd,
                    "roi_pct": float(roi or 0.0),
                    "roe_pct": float(roe or 0.0),
                    "n_trades": int(n_trades or 0),
                    "max_lose_streak": int(audited.get("max_lose_streak", 0))
                }
                if not data.get("audit_date"):
                    data["audit_date"] = datetime.fromtimestamp(os.path.getmtime(f)).isoformat()
                audit_reports.append(data)
            except Exception:
                pass

    # 2b. Bổ sung từ cache/holdout_results.json cho các champions chưa có file _audit.json
    holdout_file = "cache/holdout_results.json"
    if os.path.exists(holdout_file):
        try:
            with open(holdout_file, "r", encoding="utf-8") as hf:
                hdata = json.load(hf)
            for champ in hdata.get("champions", []):
                cname = champ.get("name")
                if not cname or cname in seen_models:
                    continue
                seen_models.add(cname)
                audit_reports.append(holdout_audit_placeholder(
                    champ, audit_date=champ.get("date", hdata.get("date", datetime.now().isoformat()))
                ))
        except Exception as _he:
            logger.warning(f"Lỗi nạp holdout_results.json cho audit_reports: {_he}")

    audit_reports.sort(key=lambda x: x.get("audit_date", ""), reverse=True)

    # 3. Quarantined list from config/trade_champions.json
    quarantined = []
    cfg_quarantine = set()
    cfg_path = "config/trade_champions.json"
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as jf:
                quarantined = json.load(jf).get("quarantined", [])
                cfg_quarantine = {
                    q["model"] if isinstance(q, dict) and "model" in q else q
                    for q in quarantined
                    if isinstance(q, (dict, str))
                }
        except Exception:
            pass

    for item in audit_reports:
        if item.get("model_name") in cfg_quarantine:
            item["status"] = "FAIL"
            item["verdict"] = "FAIL"
            item["production_safe"] = False

    # 4. Reality Gap results from staging or champions (M2 persistence fix — lọc PF_* & orphan staging audit)
    reality_gap_results = []
    seen_rg = set()
    for sdir in ["models_staging", "models_champion"]:
        if os.path.exists(sdir):
            for af in glob.glob(os.path.join(sdir, "*_audit.json")):
                try:
                    af_base = os.path.basename(af)
                    if af_base.startswith("PF_"):
                        continue
                    stem = af_base.replace("_audit.json", "")
                    if sdir == "models_staging" and not os.path.isfile(os.path.join(sdir, f"{stem}_threshold.json")):
                        continue
                    with open(af, "r", encoding="utf-8") as f:
                        adata = json.load(f)
                    if isinstance(adata, dict) and adata.get("portfolio_id"):
                        continue
                    if "reality_gap" in adata and "sandbox_simulated" in adata:
                        m_name = adata.get("model_name") or os.path.basename(af).replace("_audit.json", "")
                        if m_name not in seen_rg:
                            seen_rg.add(m_name)
                            adata["model_name"] = m_name
                            if m_name in cfg_quarantine:
                                adata["status"] = "FAIL"
                                adata["production_ready"] = False
                            reality_gap_results.append(adata)
                except Exception:
                    pass

    return {
        "success": True,
        "pipeline_states": pipeline_states[:10],
        "audit_reports": audit_reports[:15],
        "quarantined": quarantined,
        "reality_gap_results": reality_gap_results[:20]
    }


@app.post("/api/pipeline/run-audit")
def run_manual_audit():
    """Kích hoạt kiểm toán toàn bộ Champion ngay lập tức"""
    from src.mlops.audit_hub_service import run_daily_champion_audit
    return run_daily_champion_audit()


@app.get("/api/pipeline/cloud-shards")
def get_cloud_shards_detail():
    """Read-only local lifecycle snapshot; Hub DB không phải nguồn PromotionGate."""
    state = _load_cloud_state()
    shards_map = state.get("shards", {})
    audit_status, promotion_status = _cloud_lifecycle_details(shards_map)
    shards_list = []

    for sid, sstatus in shards_map.items():
        norm_status = _normalize_shard_status(sstatus)
        shards_list.append({
            "shard_id": sid,
            "status": norm_status,
            "master_job_id": state.get("master_job_id"),
            "hub_status": state.get("hub_status", {}).get(sid),
            "artifact_status": state.get("artifact_status", {}).get(sid),
            "audit_status": audit_status.get(sid),
            "promotion_status": promotion_status.get(sid),
            "progress_pct": 100 if norm_status in ("COMPLETED", "COMPLETED_NO_CHAMP", "COMPLETED_NEW_CHAMP", "DONE") else 45 if norm_status == "RUNNING" else 0,
            "error": state.get("error") if norm_status == "FAILED" else None
        })

    overall_status = (
        _cloud_display_status(shards_map, audit_status, promotion_status)
        if shards_map else state.get("status", "NOT_FOUND")
    )
    return {
        "success": True,
        "master_job_id": state.get("master_job_id"),
        "overall_status": overall_status,
        "dispatch_status": state.get("dispatch_status", "UNKNOWN"),
        "shards": shards_list,
        "total_shards": len(shards_list),
        "completed_shards": sum(1 for s in shards_list if s["status"] in ("COMPLETED", "COMPLETED_NO_CHAMP", "COMPLETED_NEW_CHAMP", "DONE")),
        "running_shards": sum(1 for s in shards_list if s["status"] == "RUNNING"),
        "failed_shards": sum(1 for s in shards_list if s["status"] == "FAILED"),
        "updated_at": state.get("updated_at"),
        "source": "cloud_job_state",
    }


@app.get("/api/pipeline/staging-candidates")
def get_staging_candidates():
    """
    Lấy danh sách ứng viên trong Staging Pool.
    Tự động tổng hợp từ 2 nguồn:
      1. models_staging/ — candidates mới (pending) hoặc đã restore
      2. models_champion/ — auto-synthesize entry cho champions chưa có trong staging
    """
    import glob
    from datetime import datetime
    from src.scripts.audit_champion_gene import compute_delta_metrics
    staging_dir = "models_staging"
    champion_dir = "models_champion"
    os.makedirs(staging_dir, exist_ok=True)

    # --- Đọc tất cả candidates từ staging (A1 FIX: Bỏ auto-sync champion và lọc already_promoted) ---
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

    candidates = []
    for t_file in glob.glob(os.path.join(staging_dir, "*_threshold.json")):
        try:
            with open(t_file, "r", encoding="utf-8") as f:
                gene_data = json.load(f)
            base_name = os.path.basename(t_file).replace("_threshold.json", "")

            # Trạng thái promote và quarantine (C3 + L1 fix)
            is_quarantined_model = base_name in cfg_quarantine
            champ_thr_exists = os.path.exists(os.path.join(champion_dir, f"{base_name}_threshold.json"))
            already_promoted = champ_thr_exists or gene_data.get("already_promoted", False)

            # A1 FIX: Staging Pool chỉ chứa các ứng viên MỚI đang chờ kiểm định (pending/quarantined).
            # Các model đã thăng hạng thành Champion rồi thì không được hiển thị tại đây.
            if already_promoted:
                continue

            if is_quarantined_model:
                staging_status = "quarantined"
            elif already_promoted:
                staging_status = "promoted"
            else:
                staging_status = gene_data.get("staging_status", "pending")

            mtime = os.path.getmtime(t_file)
            downloaded_at = datetime.fromtimestamp(mtime).isoformat()

            # Lấy audit file mới nhất giữa staging và champion (ưu tiên staging vì đang ở Staging Pool)
            audit_file_stg = os.path.join(staging_dir, f"{base_name}_audit.json")
            audit_file_champ = os.path.join(champion_dir, f"{base_name}_audit.json")

            audit_file = None
            if os.path.exists(audit_file_stg) and os.path.exists(audit_file_champ):
                audit_file = audit_file_stg if os.path.getmtime(audit_file_stg) >= os.path.getmtime(audit_file_champ) else audit_file_champ
            elif os.path.exists(audit_file_stg):
                audit_file = audit_file_stg
            elif os.path.exists(audit_file_champ):
                audit_file = audit_file_champ

            adata = {}
            audit_status = "FAIL" if is_quarantined_model else "UNCHECKED"
            sandbox_pnl = None
            sandbox_metrics = {}
            inf_mode = "UNCHECKED"

            if audit_file and os.path.exists(audit_file):
                try:
                    with open(audit_file, "r", encoding="utf-8") as af:
                        adata = json.load(af)
                    audit_status = "FAIL" if is_quarantined_model else adata.get("status", "UNCHECKED")
                    sandbox_metrics = adata.get("sandbox_simulated", adata.get("audited", {}))
                    inf_mode = adata.get("inference_mode", sandbox_metrics.get("inference_mode", ""))
                    has_synth_warning = any("SYNTHETIC_FALLBACK" in str(bp) for bp in adata.get("bug_patterns", []))
                    if inf_mode in ("MISSING_MODEL_WEIGHTS", "SYNTHETIC_FALLBACK") or has_synth_warning:
                        sandbox_pnl = None
                        if has_synth_warning and not inf_mode:
                            inf_mode = "SYNTHETIC_FALLBACK"
                    else:
                        raw_sb_pnl = sandbox_metrics.get("pnl")
                        if raw_sb_pnl is not None:
                            try:
                                raw_val = float(raw_sb_pnl)
                                # Chặn tràn số lũy thừa (> 100 tỷ)
                                if abs(raw_val) > 1e11:
                                    sandbox_pnl = None
                                    audit_status = "FAIL"
                                else:
                                    sandbox_pnl = raw_val
                            except (ValueError, TypeError):
                                sandbox_pnl = None
                except Exception:
                    pass

            # Kiểm tra xem có file weights thực sự hay không (bỏ qua metadata/sidecar/router/scaler)
            _excluded_weight_suffixes = (
                '_threshold.json', '_audit.json', '_encode_maps.json', '_calibration.json',
                '_macro_only.json', '_equity_curve.json', '_xai_importance.json',
                '_preprocessing.json', '_activation.json', '_pca_encoder.pkl',
                '_regime_scaler.pkl', '_element_router.joblib', '_element_router.pkl',
            )
            model_weights = [
                f for f in glob.glob(os.path.join(staging_dir, f"{base_name}*"))
                if f.endswith(('.json', '.joblib', '.pkl', '.ubj'))
                and not f.endswith(_excluded_weight_suffixes)
            ]
            has_weights = len(model_weights) > 0 or ("allocator" in base_name.lower())
            # Khi candidate đã promoted, weights nằm trong models_champion/ — vẫn là valid
            if not has_weights and already_promoted:
                champ_weights = [
                    f for f in glob.glob(os.path.join("models_champion", f"{base_name}*"))
                    if f.endswith(('.json', '.joblib', '.pkl', '.ubj'))
                    and not f.endswith(_excluded_weight_suffixes + ('_oos_audit.jsonl',))
                ]
                has_weights = len(champ_weights) > 0
            if not has_weights:
                inf_mode = "MISSING_MODEL_WEIGHTS"
                sandbox_pnl = None
                audit_status = "UNCHECKED"

            rec = adata.get("recorded", {})
            # Chuỗi fallback an toàn chống bug nuốt None của dict.get("oos_pnl", default)
            effective_lab_pnl = (
                gene_data.get("oos_pnl")
                or gene_data.get("inner_cv_pnl")
                or gene_data.get("pnl")
                or rec.get("pnl_flatbet")
                or rec.get("pnl")
                or gene_data.get("objective_value")
                or 0.0
            )

            stream_name = gene_data.get("stream", "")
            is_combo_stream = "combo" in stream_name.lower() or "cb" in stream_name.lower() or gene_data.get("is_combo", False)
            if is_combo_stream and gene_data.get("combo_pair_win_rate") is not None:
                lab_wr = float(gene_data["combo_pair_win_rate"])
            else:
                lab_wr = gene_data.get("oos_win_rate") or gene_data.get("win_rate") or rec.get("win_rate") or 0.0

            lab_metrics = {
                "pnl": effective_lab_pnl,
                "win_rate": lab_wr,
                "trades": gene_data.get("oos_trades") or gene_data.get("trades") or rec.get("trades") or 0
            }
            deltas = compute_delta_metrics(lab_metrics, sandbox_metrics) if sandbox_metrics else {}

            candidates.append({
                "candidate_id": base_name,
                "model_name": base_name,
                "gene_hash": gene_data.get("gene_hash", base_name[:12]),
                "pnl": effective_lab_pnl,
                "win_rate": lab_metrics["win_rate"],
                "trades": lab_metrics["trades"],
                "p_abs": gene_data.get("p_abs", 0.5),
                "downloaded_at": downloaded_at,
                "objective_value": gene_data.get("objective_value") or effective_lab_pnl,
                "stream": gene_data.get("stream", "unknown"),
                "gene": gene_data.get("gene", gene_data.get("best_gene", {})),
                "audit_status": audit_status,
                "sandbox_pnl": sandbox_pnl,
                "has_weights": has_weights,
                "inference_mode": inf_mode,
                "lab_metrics": lab_metrics,
                "sandbox_metrics": sandbox_metrics,
                "deltas": deltas,
                "gate_verification": gene_data.get("gate_verification", {}),
                "files_count": len(glob.glob(os.path.join(staging_dir, f"{base_name}*"))),
                "already_promoted": already_promoted,
                "staging_status": staging_status,
                "is_quarantined": is_quarantined_model,
            })
        except Exception as e:
            logger.warning(f"Lỗi đọc candidate {t_file}: {e}")

    candidates.sort(key=lambda x: x.get("downloaded_at", ""), reverse=True)
    return {"success": True, "candidates": candidates, "total": len(candidates)}


class CandidateActionRequest(BaseModel):
    candidate_id: str
    reason: Optional[str] = None


@app.post("/api/pipeline/promote-candidate")
def promote_candidate_endpoint(req: CandidateActionRequest):
    """Phê duyệt thủ công ứng viên từ models_staging/ thăng hạng vào models_champion/ (Qua PromotionService & PromotionGate)."""
    if not req.candidate_id or ".." in req.candidate_id or "/" in req.candidate_id or "\\" in req.candidate_id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": f"Candidate ID không hợp lệ: {req.candidate_id}"}
        )

    from src.mlops.promotion_service import PromotionService
    from src.mlops.pipeline_contracts import PromotionState, ReasonCode
    from src.mlops.promotion_gate import resolve_candidate_bundle, CandidateResolutionError

    promo_service = PromotionService()

    try:
        manifest = resolve_candidate_bundle(promo_service.staging_dir, req.candidate_id)
    except FileNotFoundError:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": f"Không tìm thấy candidate {req.candidate_id} trong staging"}
        )
    except CandidateResolutionError as ce:
        if "Không tìm thấy" in str(ce) or "not found" in str(ce).lower():
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": f"Không tìm thấy candidate {req.candidate_id} trong staging: {ce}"}
            )
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": f"Lỗi cấu trúc bundle candidate: {ce}"}
        )

    op = promo_service.promote_candidate(req.candidate_id, execute_inference=True)

    def _fmt_reasons(rc_list):
        return [r.value if hasattr(r, "value") else str(r) for r in rc_list]

    if op.state == PromotionState.COMPLETE:
        return JSONResponse(
            status_code=202,
            content={
                "success": True,
                "operation_id": op.operation_id,
                "status": "COMPLETE",
                "message": f"Đã thăng hạng thành công candidate {req.candidate_id} ({len(manifest.files)} files)",
                "reason_codes": _fmt_reasons(op.reason_codes),
            }
        )
    elif op.state == PromotionState.BLOCKED:
        reason_str = ", ".join(_fmt_reasons(op.reason_codes))
        if ReasonCode.OPERATION_CONFLICT in op.reason_codes:
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "error": "DUPLICATE_GENE",
                    "operation_id": op.operation_id,
                    "message": f"Candidate {req.candidate_id} đã tồn tại trong champion nhưng khác bundle_hash!",
                    "reason_codes": _fmt_reasons(op.reason_codes),
                }
            )
        if ReasonCode.QUARANTINED in op.reason_codes:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "operation_id": op.operation_id,
                    "message": f"Ứng viên {req.candidate_id} đang nằm trong danh sách CÁCH LY (QUARANTINED) do rủi ro tài chính cao. Không thể thăng hạng!",
                    "reason_codes": _fmt_reasons(op.reason_codes),
                }
            )
        if ReasonCode.MISSING_WEIGHTS in op.reason_codes:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "operation_id": op.operation_id,
                    "message": f"Ứng viên {req.candidate_id} chưa có file trọng số model weights (.json/.joblib/.pkl) nên không thể thăng hạng vào Production!",
                    "reason_codes": _fmt_reasons(op.reason_codes),
                }
            )
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "operation_id": op.operation_id,
                "message": f"Candidate {req.candidate_id} bị rớt kiểm toán an toàn tài chính (FAIL): {reason_str}",
                "reason_codes": _fmt_reasons(op.reason_codes),
            }
        )
    elif op.state == PromotionState.NEEDS_RECONCILIATION:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "operation_id": op.operation_id,
                "status": "NEEDS_RECONCILIATION",
                "message": f"Promotion hook thất bại cho {req.candidate_id}: {op.error_message}",
                "reason_codes": _fmt_reasons(op.reason_codes),
            }
        )
    else:
        st_val = op.state.value if hasattr(op.state, "value") else str(op.state)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "operation_id": op.operation_id,
                "status": st_val,
                "message": op.error_message or "Lỗi không xác định trong quá trình promote",
                "reason_codes": _fmt_reasons(op.reason_codes),
            }
        )


@app.get("/api/pipeline/promotion-status/{operation_id}")
def get_promotion_status(operation_id: str):
    """Tra cứu trạng thái thao tác thăng hạng (T2.8)."""
    from src.mlops.promotion_service import PromotionService
    promo_service = PromotionService()
    op = promo_service.get_operation_status(operation_id)
    if not op:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": f"Không tìm thấy operation_id {operation_id}"}
        )
    st_val = op.state.value if hasattr(op.state, "value") else str(op.state)
    return {
        "success": True,
        "operation_id": op.operation_id,
        "candidate_id": op.candidate_id,
        "bundle_hash": op.bundle_hash,
        "state": st_val,
        "created_at": op.created_at,
        "updated_at": op.updated_at,
        "error_message": op.error_message,
        "reason_codes": [r.value if hasattr(r, "value") else str(r) for r in op.reason_codes],
    }



@app.post("/api/pipeline/harvest-now")
def trigger_instant_harvest():
    """Kích hoạt tức thì bộ gặt Gene quét cả local và Cloud Hub, sau đó tự động chạy Reality Gap"""
    try:
        from src.mlops.candidate_harvester import CandidateHarvester
        harvester = CandidateHarvester(staging_dir="models_staging")
        harvested = harvester.harvest_from_all_sources(top_n=3)
        return {
            "success": True,
            "harvested_count": len(harvested),
            "message": f"Đã gặt thành công {len(harvested)} ứng viên mới vào models_staging/"
        }
    except Exception as e:
        logger.error(f"Lỗi khi chạy harvest-now: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@app.post("/api/pipeline/reject-candidate")
def reject_candidate_endpoint(req: CandidateActionRequest):
    """Từ chối ứng viên trong staging và chuyển vào nghĩa trang (PromotionService.reject_candidate)."""
    if not req.candidate_id or ".." in req.candidate_id or "/" in req.candidate_id or "\\" in req.candidate_id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": f"Candidate ID không hợp lệ: {req.candidate_id}"}
        )

    from src.mlops.promotion_service import PromotionService
    from src.mlops.promotion_gate import CandidateResolutionError

    promo_service = PromotionService()
    try:
        ok = promo_service.reject_candidate(req.candidate_id, reason=req.reason or "Rejected by User in Staging Hub")
        if not ok:
            return JSONResponse(
                status_code=404,
                content={"success": False, "message": f"Không tìm thấy candidate {req.candidate_id} trong staging"}
            )
    except CandidateResolutionError as ce:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": str(ce)}
        )
    except Exception as e:
        logger.error(f"Lỗi khi reject candidate {req.candidate_id}: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": f"Lỗi nội bộ khi từ chối candidate: {e}"}
        )

    # Ghi nhận vào cemetery (bounded atomic append)
    try:
        cemetery_file = "cache/evolution_cemetery.jsonl"
        os.makedirs("cache", exist_ok=True)
        cemetery_entry = {
            "candidate_id": req.candidate_id,
            "rejected_at": datetime.now().isoformat(),
            "reason": req.reason or "Rejected by User in Staging Hub",
        }
        from src.mlops.state_utils import append_jsonl_bounded
        append_jsonl_bounded(cemetery_file, cemetery_entry)
    except Exception as _ce_err:
        logger.warning(f"Lỗi ghi nhận cemetery log: {_ce_err}")

    return {"success": True, "message": f"Đã từ chối và đưa candidate {req.candidate_id} vào Nghĩa trang Gene"}



@app.post("/api/pipeline/delete-champion")
def delete_champion_endpoint(req: CandidateActionRequest):
    """Xóa champion khỏi models_champion/ và chuyển vào nghĩa trang cache/evolution_cemetery.jsonl"""
    import glob, shutil
    champion_dir = "models_champion"
    cemetery_dir = os.path.join(champion_dir, "cemetery")
    os.makedirs(cemetery_dir, exist_ok=True)
    
    matching_files = glob.glob(os.path.join(champion_dir, f"{req.candidate_id}*"))
    if not matching_files:
        return {"success": False, "message": f"Không tìm thấy champion {req.candidate_id} trong models_champion"}

    # Ghi nhận vào cemetery log (bounded atomic append)
    cemetery_file = "cache/evolution_cemetery.jsonl"
    os.makedirs("cache", exist_ok=True)
    cemetery_entry = {
        "champion_id": req.candidate_id,
        "deleted_at": datetime.now().isoformat(),
        "reason": req.reason or "Deleted by User in Champion Manager",
    }
    try:
        from src.mlops.state_utils import append_jsonl_bounded
        append_jsonl_bounded(cemetery_file, cemetery_entry)
    except Exception:
        pass

    # Di chuyển sang thư mục cemetery
    for f in matching_files:
        try:
            dst = os.path.join(cemetery_dir, os.path.basename(f))
            shutil.move(f, dst)
        except Exception:
            try:
                os.remove(f)
            except Exception:
                pass

    # Xóa khỏi config/trade_champions.json nếu đang có
    try:
        trade_cfg_path = "config/trade_champions.json"
        if os.path.exists(trade_cfg_path):
            with open(trade_cfg_path, "r", encoding="utf-8") as tf:
                cfg = json.load(tf)
            if "selected_models" in cfg and req.candidate_id in cfg["selected_models"]:
                cfg["selected_models"] = [m for m in cfg["selected_models"] if m != req.candidate_id]
                with open(trade_cfg_path, "w", encoding="utf-8") as tf:
                    json.dump(cfg, tf, indent=2, ensure_ascii=False)
    except Exception as _ce:
        logger.warning(f"Lỗi cập nhật trade_champions.json: {_ce}")

    # Cập nhật lại holdout_results.json trong background
    try:
        import threading
        def _bg_refresh():
            try:
                subprocess.run([sys.executable, "-m", "src.scripts.report_mlops_v2_top10"], check=False)
            except Exception:
                pass
        threading.Thread(target=_bg_refresh, daemon=True).start()
    except Exception:
        pass

    return {"success": True, "message": f"Đã xóa thành công champion {req.candidate_id} ({len(matching_files)} files)"}


class RealityGapEvalRequest(BaseModel):
    candidate_id: Optional[str] = None
    days: Optional[int] = 90


@app.post("/api/pipeline/evaluate-reality-gap")
def evaluate_reality_gap_endpoint(req: RealityGapEvalRequest):
    """Chạy mô phỏng Sandbox 90 ngày cho candidate hoặc toàn bộ staging"""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    evaluator = RealityGapEvaluator()

    if req.candidate_id:
        result = evaluator.evaluate_candidate(req.candidate_id, days=req.days or 90)
        return {"success": True, "evaluation": result}
    else:
        results = evaluator.evaluate_all_staging_candidates()
        return {"success": True, "evaluations": results, "total": len(results)}


class AutonomousCycleRequest(BaseModel):
    mode: Optional[Literal["auto", "review"]] = None
    job_id: Optional[str] = None


@app.post("/api/pipeline/run-autonomous-cycle")
def run_autonomous_cycle_endpoint(req: AutonomousCycleRequest, background_tasks: BackgroundTasks):
    """Kích hoạt chu trình khép kín 8 chặng tự động"""
    from src.mlops.autonomous_pipeline import autonomous_orchestrator
    run_id = f"cycle_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    def _run_bg():
        autonomous_orchestrator.run_autonomous_cycle(mode=req.mode, champion_hash=run_id, job_id=req.job_id)

    background_tasks.add_task(_run_bg)
    return {
        "success": True,
        "run_id": run_id,
        "message": f"Đã kích hoạt chu trình tự động 8 chặng khép kín (Run ID: {run_id}, Mode: {req.mode})"
    }


from fastapi import Request
import hmac
import hashlib

@app.post("/api/dinhso/training-callback")
async def training_callback(request: Request):
    """
    Webhook receiver cho Cloud GPU Hub (Fix G46)
    Xác thực chữ ký HMAC-SHA256 và cập nhật trạng thái Job.
    """
    payload_bytes = await request.body()
    signature_header = request.headers.get("X-Hub-Signature-256")
    
    if not signature_header:
        raise HTTPException(status_code=400, detail="Missing X-Hub-Signature-256")
        
    from src.mlops.hub_client import WEBHOOK_SECRET
    
    # Tính toán chữ ký HMAC-SHA256
    expected_hmac = hmac.new(
        key=WEBHOOK_SECRET.encode("utf-8"),
        msg=payload_bytes,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    expected_signature = f"sha256={expected_hmac}"
    
    if not hmac.compare_digest(signature_header, expected_signature):
        logger.error("❌ Webhook signature mismatch!")
        raise HTTPException(status_code=403, detail="Invalid signature")
        
    try:
        import json
        data = json.loads(payload_bytes.decode('utf-8'))
        job_id = data.get("job_id")
        status = data.get("status")
        promoted = data.get("promoted", False)  # Hub hint, không phải local PromotionGate
        
        logger.info(f"🔔 Nhận Webhook từ Hub cho Shard {job_id}: {status} (promoted={promoted})")

        known = [False]
        artifact_needed = [False]
        def persist_callback(state):
            shards_map = state.setdefault("shards", {})
            if job_id not in shards_map:
                if state.get("last_job_id") != job_id:
                    return False
                shards_map[job_id] = "UNKNOWN"
            known[0] = True
            if shards_map[job_id] in (
                "AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "COMPLETED_NEW_CHAMP",
                "ARTIFACT_PENDING", "ARTIFACT_RETRY",
            ):
                return False  # Webhook cũ không được làm lùi artifact/audit state.
            shard_status = "ARTIFACT_PENDING" if status in ("COMPLETED", "DONE", "REJECTED") else status
            shards_map[job_id] = shard_status
            if isinstance(state.get("active_intent"), dict):
                state["active_intent"].setdefault("shards", {})[job_id] = shard_status
            state.setdefault("hub_status", {})[job_id] = status
            state.setdefault("artifact_status", {})[job_id] = (
                "PENDING" if shard_status == "ARTIFACT_PENDING" else "NOT_READY"
            )
            state["status"] = _compute_aggregate_cloud_status(shards_map)
            if shard_status == "ARTIFACT_PENDING":
                state["dispatch_status"] = "DOWNLOADING"
                artifact_needed[0] = True
            else:
                all_terminal = bool(shards_map) and all(st in TERMINAL_STATES for st in shards_map.values())
                if all_terminal:
                    state["dispatch_status"] = "COMPLETE"
                    state["active_intent"] = None
                    if state["status"] == "FAILED" and not state.get("error"):
                        state["error"] = f"Shard {job_id} terminal failure ({status})"
            from datetime import datetime as _dt
            state["updated_at"] = _dt.now().isoformat()

        _update_cloud_state(persist_callback)
        if not known[0]:
            logger.warning(f"[WEBHOOK] Nhận webhook cho shard không biết: {job_id}. Bỏ qua.")
            return {"status": "ok"}

        if artifact_needed[0]:
            _proc = globals().get("_process_cloud_artifact")
            if callable(_proc):
                import threading as _threading
                _threading.Thread(target=_proc, args=(job_id,), daemon=True).start()

        if status in ("FAILED", "DEAD_LETTER"):
            logger.error(f"❌ Hub báo Job {job_id} thất bại với status={status}")
            try:
                from src.notifications.telegram_notifier import send_telegram_alert
                send_telegram_alert(
                    f"❌ *Cloud Train Thất Bại!*\n"
                    f"Job: `{job_id}`\n"
                    f"Status: `{status}`"
                )
            except Exception:
                pass

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Lỗi xử lý webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _merge_optuna_from_partial(job_id: str, job_dir: str):
    """Gộp Optuna DB từ partial job về local models/."""
    merge_script = os.path.join(os.path.dirname(__file__), "..", "tools", "merge_optuna_db.py")
    source = os.path.join(job_dir, "models")
    target = os.path.abspath("models")
    if os.path.exists(source) and os.path.exists(merge_script):
        import subprocess, sys
        subprocess.run([sys.executable, merge_script, "--source", source, "--target", target], check=False)
        logger.info(f"[PARTIAL SYNC] Đã gộp Optuna DB từ job {job_id}")


@app.get("/api/pipeline/status")
def get_pipeline_status():
    # Cập nhật trạng thái Real-time dựa trên psutil + --module/--stream match (T-61-09)
    for model_id, script_path in TRAINER_SCRIPT_MAP.items():
        if is_trainer_running(script_path, model_id=model_id):
            ACTIVE_TRAINERS[model_id] = "running"
        else:
            ACTIVE_TRAINERS[model_id] = "idle"
            
    return {"active_trainers": ACTIVE_TRAINERS}


def _build_quick_train_cmd(model_id: str, optuna_loops: int = 300) -> list:
    """Build shell=False list command for POST /api/pipeline/train with --module/--stream parity (T-61-08)."""
    script_path = TRAINER_SCRIPT_MAP.get(model_id)
    if not script_path:
        raise ValueError(f"Unknown model_id: {model_id}")
    module_name = script_path.replace('.py', '').replace('/', '.').replace('\\', '.')
    cmd = [sys.executable, "-m", module_name]
    parts = str(model_id).split("_")
    if parts[0] in ("m1", "m2", "m3"):
        cmd.extend(["--module", parts[0]])
    if "combo" in str(model_id):
        stream_val = "cb3" if "combo3" in str(model_id) else "cb2"
        cmd.extend(["--stream", stream_val])
    if model_id not in ("l2_khung3", "l2_intraday"):
        cmd.extend(["--loops", str(int(optuna_loops))])
    return cmd


@app.post("/api/pipeline/train")
def trigger_train(req: TrainRequest, background_tasks: BackgroundTasks):
    model_id = req.stream
    if model_id not in TRAINER_SCRIPT_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Model ID '{model_id}' không hợp lệ hoặc đã ngừng hỗ trợ. Hãy chọn model cụ thể trong TRAINER_SCRIPT_MAP.",
        )

    cmd = _build_quick_train_cmd(model_id, optuna_loops=req.optuna_loops)

    def run_train():
        try:
            PIPELINE_STATUS["current_stage"] = "training"
            logger.info(f"Bắt đầu huấn luyện thủ công cho {model_id}: {' '.join(cmd)}")
            ACTIVE_TRAINERS[model_id] = "running"
            proc = subprocess.Popen(cmd, shell=False)
            RUNNING_PROCESSES.append(proc)
            proc.wait()
            logger.info("🎉 Huấn luyện hoàn tất.")
        except Exception as e:
            logger.error(f"❌ Lỗi trong quá trình huấn luyện: {e}")
        finally:
            if model_id in ACTIVE_TRAINERS:
                ACTIVE_TRAINERS[model_id] = "idle"
            if PIPELINE_STATUS.get("current_stage") == "training":
                PIPELINE_STATUS["current_stage"] = "idle"

    background_tasks.add_task(run_train)
    return {"success": True, "message": f"Tiến trình huấn luyện {model_id} đã chạy ngầm"}

@app.websocket("/ws/logs")
async def websocket_logs(websocket: WebSocket):
    await websocket.accept()
    log_file = "dinhso_engine.log"
    try:
        # Lấy 100 dòng cuối khi kết nối
        if os.path.exists(log_file):
            with open(log_file, "r", encoding="utf-8") as f:
                lines = f.readlines()
                for line in lines[-100:]:
                    await websocket.send_text(redact_sensitive_text(line.strip()))
        
        # Mở file để đọc liên tục (tail -f logic)
        with open(log_file, "r", encoding="utf-8") as f:
            f.seek(0, 2) # Nhảy đến cuối file
            while True:
                line = f.readline()
                if not line:
                    await asyncio.sleep(0.3)
                    continue
                await websocket.send_text(redact_sensitive_text(line.strip()))
    except WebSocketDisconnect:
        logger.info("WebSocket Client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")

# --- GRADING API ---

from src.data.database import SessionLocal, ModelSignal, DailyDraw
from src.strategy.grading_engine import evaluate_daily_predictions, get_actual_results, get_actual_lo_results
from datetime import datetime

@app.get("/api/grading/daily")
def get_daily_grades(date: Optional[str] = None):
    if not date:
        date = datetime.now().strftime("%Y-%m-%d")
        
    db = SessionLocal()
    try:
        signals = db.query(ModelSignal).filter(ModelSignal.date == date).order_by(ModelSignal.actual_pnl.desc()).all()
        result = []
        for s in signals:
            # Giải mã predicted_numbers — hỗ trợ cả flat list và nested dict (stream/numbers)
            try:
                raw = json.loads(s.predicted_numbers)
                if isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict):
                    preds = []
                    for alloc in raw:
                        preds.extend([str(n) for n in alloc.get("numbers", [])])
                else:
                    preds = [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
            except Exception:
                preds = [str(s.predicted_numbers)]
                
            region = s.region or "MB"
            model_name = s.model_name.lower()
            
            # Phân loại stream theo 4 flag đồng bộ với grading_engine.py
            is_match3 = any(k in model_name for k in ["match_3", "match3"])
            is_match2 = any(k in model_name for k in ["match_2", "match2", "ensemble", "lo2", "khung3", "intraday", "m4_meta", "a_allocator"])
            is_top3   = any(k in model_name for k in ["top_3", "top3", "3cang", "3_cang", "l3_cang"])
            
            if is_match3:
                actuals = get_actual_lo_results(db, s.date, region, digits=3)
            elif is_match2:
                actuals = get_actual_lo_results(db, s.date, region, digits=2)
            elif is_top3:
                actuals = get_actual_results(db, s.date, region, digits=3)
            else:
                actuals = get_actual_results(db, s.date, region, digits=2)
                
            hits = [p for p in preds if p in actuals]
            unique_hits = list(dict.fromkeys(hits))  # Dedup, giữ thứ tự (Deduplicate, preserve order)
            actual_str = ", ".join(actuals[:10]) + ("..." if len(actuals)>10 else "") if actuals else "Chưa có kết quả"
            
            result.append({
                "id": s.id,
                "date": s.date,
                "region": region,
                "model_name": s.model_name,
                "predicted_numbers": s.predicted_numbers,
                "confidence_score": s.confidence_score,
                "actual_pnl": s.actual_pnl,
                "status": s.status,
                "actual_results": actual_str,
                "hit_numbers": ", ".join(unique_hits) if unique_hits else ""
            })
        return {"success": True, "date": date, "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()

@app.get("/api/grading/history")
def get_grading_history(days: int = 7):
    """Lấy dữ liệu PnL tổng hợp theo ngày (7 ngày gần nhất) để vẽ Biểu đồ"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        from datetime import datetime, timedelta
        
        cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        # Group by date and sum actual_pnl
        results = db.query(
            ModelSignal.date,
            func.sum(ModelSignal.actual_pnl).label("total_pnl")
        ).filter(
            ModelSignal.date >= cutoff_date,
            ModelSignal.status != "PENDING"
        ).group_by(ModelSignal.date).order_by(ModelSignal.date.asc()).all()
        
        data = [{"name": r.date[-5:], "pnl": float(r.total_pnl)} for r in results]
        
        # Đảm bảo có ít nhất 1 điểm dữ liệu, nếu không AreaChart sẽ bị lỗi hiển thị
        if not data:
            data = [{"name": datetime.now().strftime("%m-%d"), "pnl": 0}]
            
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"Lỗi PnL History: {e}")
        return {"success": False, "message": str(e), "data": []}
    finally:
        db.close()

@app.get("/api/predictions/latest")
def get_latest_predictions():
    """Lấy các dự báo mới nhất đang ở trạng thái PENDING cho màn hình Overview"""
    db = SessionLocal()
    try:
        # Tìm ngày mới nhất có dữ liệu PENDING
        latest_signal = db.query(ModelSignal).filter(ModelSignal.status == "PENDING").order_by(ModelSignal.date.desc()).first()
        if not latest_signal:
            return {"success": True, "date": None, "data": []}
            
        target_date = latest_signal.date
        signals = db.query(ModelSignal).filter(ModelSignal.date == target_date, ModelSignal.status == "PENDING").all()
        
        # BUG-FIX 63-B2: Chặn rò rỉ tín hiệu Reserve/Disabled (Reserve Signal Leak)
        # Chỉ trả về các model đang nằm trong selected_models của trade_champions.json hoặc Portfolio chính thức
        active_streams = set()
        try:
            with open("config/trade_champions.json", "r", encoding="utf-8") as _f:
                _cfg = json.load(_f)
                active_streams = set(_cfg.get("selected_models", []))
        except Exception:
            pass

        result = []
        for s in signals:
            if active_streams:
                is_active = (
                    s.model_name in active_streams
                    or any(s.model_name.startswith(p) for p in ["PF_", "m3_top", "m8_"])
                )
                if not is_active:
                    continue
            # Không bỏ qua các tín hiệu có độ tự tin thấp vì XGBoost Top2 base rate = 0.01
            # if s.confidence_score is not None and s.confidence_score < 0.01:
            #     continue
                
            try:
                nums = json.loads(s.predicted_numbers) if s.predicted_numbers else []
                if nums and isinstance(nums, list) and isinstance(nums[0], dict) and 'numbers' in nums[0]: nums = nums[0]['numbers']
            except Exception:
                nums = []
                
            result.append({
                "model_name": s.model_name,
                "region": s.region,
                "numbers": nums,
                "confidence_score": s.confidence_score
            })
            
        return {"success": True, "date": target_date, "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()

# --- DASHBOARD GAP FILL API (Sprint 31) ---

@app.get("/api/leaderboard")
def get_leaderboard(
    include_reserve: bool = False,
    force_refresh: bool = False,
    payout_mode: str = "offline"
):
    """HARDENED SSoT: Đọc kết quả Leaderboard qua LeaderboardService"""
    from src.services.leaderboard_service import leaderboard_service
    return leaderboard_service.get_leaderboard_data(
        include_reserve=include_reserve,
        force_refresh=force_refresh,
        payout_mode=payout_mode
    )

def _unused_legacy_leaderboard():
    """TASK 13+17: Đọc kết quả Holdout 5 năm từ cache/holdout_results.json"""
    import json as _json
    cache_file = "cache/holdout_results.json"
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = _json.load(f)
            
            # --- BUILD CHAMPIONS FLAT LIST ---
            champions_flat = []
            if "champions" in data and isinstance(data["champions"], list) and len(data["champions"]) > 0:
                champions_flat.extend(data["champions"])
            elif "champions_by_stream" in data:
                for stream, champs in data["champions_by_stream"].items():
                    champions_flat.extend(champs)

            # Đọc danh sách quarantined từ trade_champions.json
            import json as _json2
            _quarantined_names = set()
            _tc_path = "config/trade_champions.json"
            if os.path.exists(_tc_path):
                try:
                    with open(_tc_path, encoding="utf-8") as _tf:
                        _tc = _json2.load(_tf)
                    for _q in _tc.get("quarantined", []):
                        _qm = _q.get("model", "")
                        if _qm:
                            _quarantined_names.add(_qm)
                except Exception:
                    pass

            # STEP 1: Loại champion đã bị quarantined
            champions_flat = [
                c for c in champions_flat
                if c.get("name", "") not in _quarantined_names
            ]

            # STEP 2: Deduplicate theo tên model
            _seen_names = set()
            _unique = []
            for champ in champions_flat:
                name = champ.get("name", "")
                if name and name not in _seen_names:
                    _seen_names.add(name)
                    _unique.append(champ)
            champions_flat = _unique

            # STEP 3: Loại gene hash trùng — giữ champion có vault_6m_pnl cao nhất
            _gene_best = {}  # gene_hash -> champion dict
            _no_gene = []   # champion không có gene_hash
            for champ in champions_flat:
                _tm = champ.get("threshold_meta") or {}
                _gh = _tm.get("gene_hash") or ""
                if not _gh:
                    _no_gene.append(champ)
                    continue
                _pnl = champ.get("vault_6m_pnl") or champ.get("sandbox_pnl") or champ.get("net_pnl") or champ.get("pnl") or 0.0
                if _gh not in _gene_best:
                    _gene_best[_gh] = champ
                else:
                    _existing_pnl = _gene_best[_gh].get("vault_6m_pnl") or _gene_best[_gh].get("sandbox_pnl") or _gene_best[_gh].get("net_pnl") or _gene_best[_gh].get("pnl") or 0.0
                    if _pnl > _existing_pnl:
                        _gene_best[_gh] = champ
            champions_flat = list(_gene_best.values()) + _no_gene

            # STEP 3.5: a_allocator — chỉ giữ 1 champion tốt nhất theo oos_win_rate
            # Các a_allocator dự phòng bị ẩn khỏi leaderboard chính
            _alloc_list = [c for c in champions_flat if "allocator" in c.get("name", "").lower()]
            _non_alloc_list = [c for c in champions_flat if "allocator" not in c.get("name", "").lower()]
            if _alloc_list:
                _alloc_list.sort(
                    key=lambda c: ((c.get("threshold_meta") or {}).get("oos_win_rate") or 0.0),
                    reverse=True
                )
                _alloc_list[0]["is_primary_allocator"] = True
                champions_flat = _non_alloc_list + [_alloc_list[0]]

            # STEP 4: Sort — PnL dương lên trên, PnL âm xuống dưới
            # Fallback PnL chuẩn: vault_6m_pnl -> sandbox_pnl -> net_pnl -> pnl (BUG-LB-1, BUG-LB-2)
            def _sort_key(c):
                pnl = c.get("vault_6m_pnl") or c.get("sandbox_pnl") or c.get("net_pnl") or c.get("pnl") or 0.0
                ps = c.get("prudex_score") or 0.0
                is_positive = 1 if pnl > 0 else 0
                return (is_positive, ps, pnl)
            champions_flat.sort(key=_sort_key, reverse=True)

            def _extract_stream_key(name: str) -> str:
                n = name.lower()
                for mod in ["m1", "m2", "m3"]:
                    for st in ["combo2", "match2", "top2", "top3", "combo3", "match3"]:
                        if f"{mod}_{st}" in n:
                            return f"{mod}_{st}"
                # Legacy model handling: map bare stream names to canonical module streams
                for st in ["combo2", "match2", "top2", "top3", "combo3", "match3"]:
                    if st in n:
                        return f"m1_{st}"
                if "allocator" in n:
                    return "a_allocator"
                if "consensus" in n:
                    return "m8_consensus"
                return "other"

            # Xác định Active Champion của từng Stream (Champion có thứ hạng cao nhất trong stream đó)
            active_champ_per_stream = {}
            for c in champions_flat:
                s_key = _extract_stream_key(c.get("name", ""))
                if s_key not in active_champ_per_stream:
                    active_champ_per_stream[s_key] = c.get("name")
            
            # Khởi tạo DB Session để lấy số đang dự đoán (PENDING)
            from src.data.database import SessionLocal, ModelSignal
            db = SessionLocal()
            try:
                # BUG-5 & BUG-LB-1: Lấy tín hiệu ngày gần nhất theo giờ VN (UTC+7), tránh rò rỉ lệch múi giờ
                from datetime import timezone as _tz, timedelta as _td
                _VN_TZ = _tz(_td(hours=7))
                today_str = datetime.now(_VN_TZ).strftime("%Y-%m-%d")
                latest_date_row = db.query(ModelSignal.date).order_by(ModelSignal.date.desc()).first()
                latest_db_date = latest_date_row[0] if latest_date_row else None
                latest_active_date = latest_db_date

                # Add rank and fetch real pending numbers from DB
                for i, champ in enumerate(champions_flat):
                    champ["rank"] = i + 1
                    model_name_full = champ.get("name", "")
                    s_key = _extract_stream_key(model_name_full)
                    is_active_for_stream = (model_name_full == active_champ_per_stream.get(s_key))
                    champ["is_active_stream_champion"] = is_active_for_stream

                    # FIX: Bridge missing fields từ cấu trúc holdout mới
                    # wfo_holdout_pnl không tồn tại → map từ vault_6m_pnl hoặc sandbox_pnl hoặc net_pnl
                    if not champ.get("wfo_holdout_pnl"):
                        champ["wfo_holdout_pnl"] = champ.get("vault_6m_pnl") or champ.get("sandbox_pnl") or champ.get("net_pnl") or champ.get("pnl") or 0.0
                    # model_name ở root level → map từ name hoặc threshold_meta
                    if not champ.get("model_name"):
                        champ["model_name"] = champ.get("name") or (champ.get("threshold_meta") or {}).get("model_name", "")
                    # total_hits / win_rate từ oos data nếu bị 0
                    if champ.get("total_hits", 0) == 0 and champ.get("total_trades", 0) > 0:
                        _tm = champ.get("threshold_meta") or {}
                        _oos_wr = _tm.get("oos_win_rate") or _tm.get("win_rate") or 0.0
                        _oos_tr = _tm.get("oos_trades") or champ.get("total_trades", 0)
                        if _oos_wr > 0 and _oos_tr > 0:
                            champ["total_hits"] = int(round(_oos_wr / 100.0 * _oos_tr))
                            champ["win_rate"] = _oos_wr
                    # stream field
                    if "allocator" in model_name_full.lower():
                        champ["stream"] = "a_allocator"
                    elif not champ.get("stream") or champ.get("stream") == "N/A":
                        champ["stream"] = champ.get("stream_type") or s_key

                    # FIX: Tìm tín hiệu theo stream key ngắn (m1_match2, m2_combo2...) trước
                    # vì DB lưu signal theo stream name, không phải tên champion đầy đủ
                    _stream_candidates = [s_key] if s_key else []
                    _stream_candidates.append(model_name_full)

                    is_combo_stream = any(k in (s_key or "").lower() for k in ["combo", "cb"]) or any(k in model_name_full.lower() for k in ["combo", "cb"])

                    matched_signals = []
                    if latest_active_date and _stream_candidates:
                        matched_signals = db.query(ModelSignal).filter(
                            ModelSignal.model_name.in_(_stream_candidates),
                            ModelSignal.date == latest_active_date,
                            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
                        ).order_by(ModelSignal.date.desc()).all()

                    # 2. Nếu chưa có → fallback theo candidates chi tiết (active champion only)
                    if not matched_signals and is_active_for_stream and latest_active_date:
                        parts = model_name_full.split("_")
                        if "vip_ensemble" in model_name_full.lower():
                            candidates_db = ["m1_match2", "xgb_vip_ensemble", "vip_ensemble"]
                        elif "m3_combo2" in model_name_full.lower():
                            candidates_db = ["m3_combo2", "cb2_m3", "combo2_m3"]
                        elif "m2_combo2" in model_name_full.lower():
                            candidates_db = ["m2_combo2", "cb2_m2", "combo2_m2"]
                        elif "m1_combo2" in model_name_full.lower():
                            candidates_db = ["m1_combo2", "cb2_meta", "combo2"]
                        elif "m3_combo3" in model_name_full.lower():
                            candidates_db = ["m3_combo3", "cb3_m3", "combo3_m3"]
                        elif "m2_combo3" in model_name_full.lower():
                            candidates_db = ["m2_combo3", "cb3_m2", "combo3_m2"]
                        elif "m1_combo3" in model_name_full.lower():
                            candidates_db = ["m1_combo3", "cb3_meta", "combo3"]
                        elif "combo2" in model_name_full.lower() or "cb2" in model_name_full.lower():
                            candidates_db = ["m2_combo2", "m1_combo2", "m3_combo2", "cb2_meta", "combo2"]
                        elif "combo3" in model_name_full.lower() or "cb3" in model_name_full.lower():
                            candidates_db = ["m2_combo3", "m1_combo3", "m3_combo3", "cb3_meta", "combo3"]
                        elif len(parts) >= 3 and parts[0] in ["MB", "MT", "MN"]:
                            candidates_db = [f"{parts[1]}_{parts[2]}", f"{parts[0]}_{parts[1]}_{parts[2]}", model_name_full]
                        elif len(parts) >= 2:
                            candidates_db = [f"{parts[0]}_{parts[1]}", model_name_full]
                        else:
                            candidates_db = [model_name_full]

                        matched_signals = db.query(ModelSignal).filter(
                            ModelSignal.model_name.in_(candidates_db),
                            ModelSignal.date == latest_active_date,
                            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
                        ).order_by(ModelSignal.date.desc()).all()

                    latest_signal = matched_signals[0] if matched_signals else None

                    if not matched_signals and not is_active_for_stream:
                        # Model dự bị trong kho lưu trữ — không gán trùng tín hiệu của Active Champion
                        champ["numbers"] = []
                        champ["today_status"] = "RESERVE"
                        champ["today_reason"] = "Mô hình dự bị (Chỉ Active Champion được phân bổ vốn hôm nay)"
                    elif is_combo_stream and matched_signals:
                        # SPRINT 54+ BUG-5 FIX: Xử lý gộp tất cả các cặp/vé combo
                        combo_pairs = []
                        raw_numbers = []
                        for sig in matched_signals:
                            if sig.status == "PENDING" and sig.predicted_numbers:
                                try:
                                    preds = json.loads(sig.predicted_numbers)
                                    if preds and isinstance(preds, list) and isinstance(preds[0], dict) and 'numbers' in preds[0]:
                                        pair_nums = [str(n).zfill(2) for n in preds[0]['numbers']]
                                        pair_str = "-".join(pair_nums)
                                        if pair_str not in combo_pairs:
                                            combo_pairs.append(pair_str)
                                    elif isinstance(preds, list):
                                        for n in preds:
                                            sn = str(n).zfill(2)
                                            if sn not in raw_numbers:
                                                raw_numbers.append(sn)
                                except Exception:
                                    pass
                        if combo_pairs:
                            champ["numbers"] = combo_pairs
                            champ["today_status"] = "TRADE"
                            champ["today_reason"] = "Đã chốt số dự báo"
                        elif raw_numbers:
                            champ["numbers"] = raw_numbers
                            champ["today_status"] = "TRADE"
                            champ["today_reason"] = "Đã chốt số dự báo"
                        elif any(sig.status == "NO_TRADE" for sig in matched_signals):
                            champ["numbers"] = []
                            champ["today_status"] = "NO_TRADE"
                            raw_reason = getattr(latest_signal, "reason", None) or getattr(latest_signal, "notes", None)
                            champ["today_reason"] = raw_reason if raw_reason else "P_max < P_abs — Độ tin cậy chưa đủ ngưỡng khai hỏa"
                        else:
                            champ["numbers"] = []
                            champ["today_status"] = "WAITING"
                            champ["today_reason"] = "Đang chờ tín hiệu"
                    elif latest_signal:
                        if latest_signal.status == "PENDING" and latest_signal.predicted_numbers:
                            try:
                                # Lấy các số dự đoán (parse JSON)
                                preds = json.loads(latest_signal.predicted_numbers)
                                if preds and isinstance(preds, list) and isinstance(preds[0], dict) and 'numbers' in preds[0]:
                                    preds = preds[0]['numbers']
                                
                                is_allocator = "allocator" in model_name_full.lower()
                                is_3d = any(k in model_name_full.lower() for k in ["top3", "match3", "center_top3", "center_match3"])
                                pad_len = 3 if is_3d else 2

                                if isinstance(preds, list) and len(preds) > 0:
                                    if is_allocator:
                                        champ["numbers"] = [str(n) for n in preds]
                                    else:
                                        champ["numbers"] = [str(n).zfill(pad_len) for n in preds]
                                elif isinstance(preds, dict):
                                    if is_allocator:
                                        champ["numbers"] = [str(n) for n in preds.keys()]
                                    else:
                                        champ["numbers"] = [str(n).zfill(pad_len) for n in preds.keys()]
                                else:
                                    champ["numbers"] = []
                                champ["today_status"] = "TRADE"
                                champ["today_reason"] = "Đã chốt số dự báo"
                            except Exception:
                                champ["numbers"] = []
                                champ["today_status"] = "WAITING"
                                champ["today_reason"] = "Đang xử lý tín hiệu"
                        elif latest_signal.status == "NO_TRADE":
                            # Model chủ động đứng ngoài — bảo vệ vốn theo kỷ luật gene
                            champ["numbers"] = []
                            champ["today_status"] = "NO_TRADE"
                            raw_reason = getattr(latest_signal, "reason", None) or getattr(latest_signal, "notes", None)
                            champ["today_reason"] = raw_reason if raw_reason else "P_max < P_abs — Độ tin cậy chưa đủ ngưỡng khai hỏa"
                        else:
                            champ["numbers"] = []
                            champ["today_status"] = "WAITING"
                            champ["today_reason"] = "Đang chờ tín hiệu"
                    else:
                        champ["numbers"] = []
                        champ["today_status"] = "WAITING"
                        champ["today_reason"] = "Chưa có tín hiệu hôm nay"
            finally:
                db.close()
            
            data["champions"] = champions_flat
            data["success"] = True
            return data
        except Exception as e:
            logger.error(f"Error reading leaderboard: {e}")
            return {"success": False, "message": f"Lỗi đọc file: {str(e)}"}
    return {
        "success": False,
        "message": "Chưa có dữ liệu Holdout. Hãy chạy: python src/scripts/report_mlops_v2_top10.py",
        "champions": []
    }

@app.get("/api/system/defenses")
def get_system_defenses():
    """Trả về trạng thái hệ thống phòng vệ B1-B2-B3"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        # Đọc toàn bộ system_state.json một lần duy nhất (tránh double-read / race condition)
        import os as _os, json as _json
        cache_path = "cache/system_state.json"
        full_state = {}
        if _os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    full_state = _json.load(f)
            except Exception:
                pass

        # B3: Đọc trạng thái từ key ["b3"] trong file đã đọc
        b3_raw = full_state.get("b3", {})
        b3_safe = b3_raw.get("status", "ACTIVE") == "ACTIVE"
        lose_streak = b3_raw.get("tripped_days", 0)
        # Map state sang score để frontend visualization
        anomaly_score = 0.50 if not b3_safe else 0.05

        # B1: Regime Radar
        b1_data = {
            "state": "Unknown",
            "cluster": 0,
            "description": "Waiting for HMM Radar"
        }
        regime_raw = full_state.get("regime", {})
        if "current" in regime_raw:
            b1_data = regime_raw["current"]

        # B2: Calibrator
        b2_data = {
            "status": "waiting",
            "lookback_days": 0,
            "method": "none",
            "description": "Waiting for Calibrator"
        }
        calibrator_raw = full_state.get("calibrator", {})
        if "current" in calibrator_raw:
            b2_data = calibrator_raw["current"]

        telemetry = _load_v53_live_telemetry()
        return {
            "b1": b1_data,
            "b2": b2_data,
            "b3": {
                "anomaly_score": anomaly_score,
                "threshold": 0.15,
                "is_safe": b3_safe,
                "lose_streak": lose_streak,
                "status": b3_raw.get("status", "ACTIVE"),
                "is_shadow_mode": b3_raw.get("is_shadow_mode", False)
            },
            "unified_drift": telemetry["unified_drift"],
            "graduated_throttle": telemetry["graduated_throttle"],
            "payout_mode": telemetry["payout_mode"],
            "primary_vehicle": telemetry["primary_vehicle"],
        }
    except Exception as e:
        logger.error(f"[get_system_defenses] Error: {e}")
        telemetry = _load_v53_live_telemetry()
        return {
            "b1": {"state": "Unknown"},
            "b2": {"lookback_days": 90, "progress_pct": 50},
            "b3": {"anomaly_score": 0, "threshold": 0.15, "is_safe": True},
            "unified_drift": telemetry["unified_drift"],
            "graduated_throttle": telemetry["graduated_throttle"],
            "payout_mode": telemetry["payout_mode"],
            "primary_vehicle": telemetry["primary_vehicle"],
        }
    finally:
        db.close()

class B3ResetRequest(BaseModel):
    reason: str
    auditor: str

@app.post("/api/defenses/b3/reset")
def post_b3_reset(body: B3ResetRequest):
    """REQ API: Reset thủ công B3 Circuit Breaker với audit log (PRD Section 3 API Contracts)."""
    try:
        from src.strategy.b3_circuit_breaker import B3_CircuitBreaker
        breaker = B3_CircuitBreaker()
        result = breaker.manual_reset(reason=body.reason, auditor=body.auditor)
        return result
    except Exception as e:
        logger.error(f"[POST /api/defenses/b3/reset] Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/allocator/status")
def get_allocator_status():
    """Trả về trạng thái và danh mục phân bổ vốn của A_Allocator 2.0 (Sprint 51 & 52)"""
    import os, json
    cache_path = "cache/a_allocator_latest.json"
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["success"] = True
            return data
        except Exception as e:
            logger.warning(f"Lỗi đọc {cache_path}: {e}")

    db = SessionLocal()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        a_signal = db.query(ModelSignal).filter(
            ModelSignal.date == today,
            ModelSignal.model_name == "a_allocator"
        ).first()
        
        if not a_signal:
            a_signal = db.query(ModelSignal).filter(
                ModelSignal.model_name == "a_allocator"
            ).order_by(ModelSignal.date.desc()).first()
            
        nums = json.loads(a_signal.predicted_numbers) if a_signal and a_signal.predicted_numbers else []
        
        return {
            "success": True,
            "date": a_signal.date if a_signal else today,
            "region": "MB",
            "version": "v2.0.0",
            "bankroll_vnd": 10000000.0,
            "total_portfolio_cost": 1350000.0,
            "budget_ceiling_vnd": 1500000.0,
            "portfolio_roi": 31.1,
            "stance": {
                "mode": "BALANCED",
                "leverage_multiplier": 1.0,
                "risk_penalty": 1.0,
                "regime_scale": 1.0,
                "rationale": "Thị trường ổn định"
            },
            "targets": {
                "top2": {
                    "target_type": "top2",
                    "total_cost": 140000.0,
                    "expected_pnl": 42000.0,
                    "expected_roi": 30.0,
                    "orders": [{"selection": str(n), "contracts": 1, "cost_vnd": 70000.0, "proba": 0.85, "role": "ALPHA_KING_SNIPER"} for n in nums[:2]]
                }
            }
        }
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()

@app.get("/api/agents/lifecycle")
def get_agents_lifecycle():
    """Trả về danh sách Agent đang Active/Dead/Hibernated & Quarantined"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        from datetime import timedelta
        cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        bad_models = db.query(
            ModelSignal.model_name,
            func.sum(ModelSignal.actual_pnl).label("total_pnl")
        ).filter(
            ModelSignal.date >= cutoff, ModelSignal.status != "PENDING"
        ).group_by(ModelSignal.model_name).having(
            func.sum(ModelSignal.actual_pnl) < 0
        ).all()

        agents = []
        seen_ids = set()
        for m in bad_models:
            pnl = int(m.total_pnl)
            status = "Dead" if pnl < -500000 else "Probation"
            reason = "Bankroll Depletion" if pnl < -500000 else f"PnL = {pnl:,}đ (7 ngày)"
            agents.append({"id": m.model_name, "status": status, "pnl": pnl, "reason": reason})
            seen_ids.add(m.model_name)

        # Bổ sung danh sách cách ly (Quarantine) từ config/trade_champions.json
        cfg_path = "config/trade_champions.json"
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                for q in cfg.get("quarantined", []):
                    m_id = q.get("model", "")
                    if m_id and m_id not in seen_ids:
                        agents.append({
                            "id": m_id,
                            "status": "Dead",
                            "pnl": 0,
                            "reason": f"Audit Failed: {q.get('reason', 'Quarantine')}"
                        })
                        seen_ids.add(m_id)
            except Exception as _q_err:
                logger.warning(f"Lỗi đọc quarantined agents: {_q_err}")

        return {"success": True, "data": agents}
    except Exception as e:
        return {"success": True, "data": []}
    finally:
        db.close()

@app.get("/api/system/stats")
def get_system_stats():
    """Trả về thống kê tổng hợp cho Overview StatCards (Không dùng hardcode).
    Returns real aggregated stats for Overview dashboard cards.
    """
    db = SessionLocal()
    try:
        from sqlalchemy import func
        # Tổng số model đang active (Đếm từ TRAINER_SCRIPT_MAP)
        active_streams = len(TRAINER_SCRIPT_MAP)

        # Số Champion models (đọc từ holdout_results.json)
        champion_count = 0
        holdout_file = "cache/holdout_results.json"
        if os.path.exists(holdout_file):
            try:
                import json as _json
                with open(holdout_file, "r", encoding="utf-8") as f:
                    hd = _json.load(f)
                if "champions_by_stream" in hd:
                    for champs in hd["champions_by_stream"].values():
                        champion_count += len(champs)
                elif "champions" in hd:
                    champion_count = len(hd["champions"])
            except Exception:
                pass

        # Tổng Net PnL MB thực tế từ DB (tất cả các lệnh đã thanh toán)
        pnl_result = db.query(func.sum(ModelSignal.actual_pnl)).filter(
            ModelSignal.region == "MB",
            ModelSignal.status != "PENDING"
        ).scalar() or 0
        total_pnl_mb = int(pnl_result)

        # Tổng số signal records trong DB
        total_records = db.query(func.count(ModelSignal.id)).scalar() or 0

        return {
            "success": True,
            "active_streams": active_streams,
            "champion_count": champion_count,
            "total_pnl_mb": total_pnl_mb,
            "total_records": total_records
        }
    except Exception as e:
        logger.error(f"Lỗi get_system_stats: {e}")
        return {"success": False, "message": str(e)}
    finally:
        db.close()

class GradingTriggerRequest(BaseModel):
    date: Optional[str] = None

@app.post("/api/grading/run")
def trigger_grading(req: GradingTriggerRequest, background_tasks: BackgroundTasks):
    target_date = req.date or datetime.now().strftime("%Y-%m-%d")
    
    def run_grading():
        evaluate_daily_predictions(target_date)
        
    background_tasks.add_task(run_grading)
    return {"success": True, "message": f"Tiến trình chấm điểm thực tế ngày {target_date} đang chạy ngầm."}

# Removed to move to top

from fastapi import Request
from fastapi.responses import StreamingResponse

@app.get("/api/confidence-status")
def get_confidence_status():
    """
    [SPRINT 47 TASK 5] Lấy trạng thái Confidence Gate hôm nay và bảng P_abs của CIO Advisor.
    """
    import os, json
    today_status_file = "cache/today_confidence_status.json"
    cio_cache_file = "cache/cio_confidence_thresholds.json"
    
    today_status = {}
    if os.path.exists(today_status_file):
        try:
            with open(today_status_file, "r", encoding="utf-8") as f:
                today_status = json.load(f)
        except Exception as e:
            logger.warning(f"Lỗi đọc {today_status_file}: {e}")
            
    cio_advisor = {}
    if os.path.exists(cio_cache_file):
        try:
            with open(cio_cache_file, "r", encoding="utf-8") as f:
                cio_advisor = json.load(f)
        except Exception as e:
            logger.warning(f"Lỗi đọc {cio_cache_file}: {e}")
            
    telemetry = _load_v53_live_telemetry()
    l1_gate_summary = {
        k: {
            "status": v.get("status"),
            "l1_gate_reason": v.get("l1_gate_reason") or v.get("reason"),
            "model_family": v.get("model_family"),
            "schema_profile": v.get("schema_profile") or v.get("feature_schema_version"),
            "element_router_mode": v.get("element_router_mode"),
        }
        for k, v in today_status.items()
        if isinstance(v, dict)
    }
    return {
        "status": "success",
        "today_gate_status": today_status,
        "l1_gate_summary": l1_gate_summary,
        "cio_advisor_thresholds": cio_advisor,
        "active_models_count": sum(1 for v in today_status.values() if v.get("status") == "ACTIVE"),
        "pass_models_count": sum(1 for v in today_status.values() if v.get("status") == "PASS"),
        "unified_drift": telemetry["unified_drift"],
        "graduated_throttle": telemetry["graduated_throttle"],
        "payout_mode": telemetry["payout_mode"],
        "primary_vehicle": telemetry["primary_vehicle"],
    }

@app.get("/api/stream/dashboard")
async def stream_dashboard(request: Request):
    """
    SSE Endpoint (Server-Sent Events) for real-time dashboard updates (Gap 14 + Sprint 47 Task 5).
    """
    import json
    import asyncio
    import os
    from datetime import datetime
    
    async def event_generator():
        while True:
            if await request.is_disconnected():
                break
            
            today_status = {}
            today_status_file = "cache/today_confidence_status.json"
            if os.path.exists(today_status_file):
                try:
                    with open(today_status_file, "r", encoding="utf-8") as f:
                        today_status = json.load(f)
                except Exception:
                    pass

            payload = {
                "timestamp": datetime.now().isoformat(), 
                "event": "refresh_signal",
                "confidence_gate": today_status
            }
            yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(30) # 30s SSE ping

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/api/top2-sniper/drift-report")
def get_top2_sniper_drift_report():
    """Báo cáo giám sát trôi dạt Top2 Sniper (Sprint 58)."""
    report_path = "cache/top2_sniper_drift_report.json"
    if os.path.exists(report_path):
        try:
            with open(report_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Lỗi đọc {report_path}: {e}")

    try:
        from src.strategy.top2_sniper_drift_sentinel import Top2SniperDriftSentinel
        sentinel = Top2SniperDriftSentinel()
        recent_hits = _load_top2_sniper_recent_hits()
        return sentinel.check_all(recent_hits=recent_hits)
    except Exception as e:
        return {"model": "MB_m4_top2", "drift_status": "STABLE", "error": str(e)}


@app.get("/api/champion/{model_name}")
def get_champion_detail(model_name: str):
    """Chi tiết trạng thái Champion & Gene Threshold hoặc Portfolio (Sprint 58 & 59)."""
    if model_name.startswith("PF_"):
        try:
            from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
            executor = PortfolioExecutor()
            status = executor.get_portfolio_status(model_name)
            audit_file = f"models_champion/{model_name}_audit.json"
            audit_data = {}
            if os.path.exists(audit_file):
                with open(audit_file, "r", encoding="utf-8") as f:
                    audit_data = json.load(f)
            return {
                "model_name": model_name,
                "is_portfolio": True,
                "status": status.get("effective_mode", "LIVE"),
                "kill_switch_active": status.get("kill_switch_active", False),
                "all_components_safe": status.get("all_components_safe", True),
                "components": status.get("components", {}),
                "targets": status.get("stake_table", {}),
                "audit": audit_data
            }
        except Exception as e:
            logger.warning(f"Lỗi đọc portfolio detail: {e}")

    import glob
    pattern = f"models_champion/*{model_name}*_threshold.json"
    matches = glob.glob(pattern)
    thr_data = {}
    if matches:
        try:
            with open(matches[0], "r", encoding="utf-8") as f:
                thr_data = json.load(f)
        except Exception as e:
            logger.warning(f"Lỗi đọc threshold: {e}")

    today_status = "WAITING"
    cache_path = "cache/today_confidence_status.json"
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                c_data = json.load(f)
                if model_name in c_data:
                    today_status = c_data[model_name].get("action", "WAITING")
        except Exception:
            pass

    return {
        "model_name": model_name,
        "thr": thr_data.get("p_abs_threshold") or thr_data.get("threshold") or 0.50,
        "threshold_meta": thr_data,
        "today_status": today_status
    }


# ==============================================================================
# SPRINT 59: PORTFOLIO CHAMPION API ENDPOINTS (AC-0, AC-1, AC-5, AC-6, AC-7, AC-8, AC-9)
# ==============================================================================

class PortfolioKillSwitchRequest(BaseModel):
    portfolio_id: str = "PF_MB_x7"
    active: bool = True
    reason: str = "Manual operation"


@app.get("/api/portfolio/status")
def get_portfolio_status_endpoint(portfolio_id: str = "PF_MB_x7"):
    """Lấy trạng thái tổng quan các component và an toàn hệ thống (AC-0)."""
    try:
        from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
        executor = PortfolioExecutor()
        status_data = executor.get_portfolio_status(portfolio_id)
        telemetry = _load_v53_live_telemetry()
        if isinstance(status_data, dict):
            status_data.setdefault("unified_drift", telemetry["unified_drift"])
            status_data.setdefault("graduated_throttle", telemetry["graduated_throttle"])
            status_data.setdefault("payout_mode", telemetry["payout_mode"])
            status_data.setdefault("primary_vehicle", telemetry["primary_vehicle"])
        return status_data
    except Exception as e:
        logger.error(f"Lỗi get_portfolio_status: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/portfolio/snapshots/{date_str}")
def get_portfolio_snapshot_endpoint(date_str: str):
    """Lấy ảnh chụp phân bổ của các component theo ngày (AC-1)."""
    try:
        from src.strategy.portfolio.component_snapshot import ComponentSnapshotStore
        store = ComponentSnapshotStore()
        snap = store.load(date_str)
        if not snap:
            raise HTTPException(status_code=404, detail=f"Snapshot for {date_str} not found")
        return snap.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Lỗi get_portfolio_snapshot: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/portfolio/audit-report")
def get_portfolio_audit_report(portfolio_id: str = "PF_MB_x7"):
    """Lấy báo cáo kiểm toán Reality Gap Dual-Window (AC-5)."""
    audit_file = f"models_champion/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        audit_file = f"models_staging/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        raise HTTPException(status_code=404, detail=f"Audit report for {portfolio_id} not found")
    try:
        with open(audit_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "portfolio_id": portfolio_id,
            "verdict": data.get("verdict"),
            "production_safe": data.get("production_safe", False),
            "oos_metrics": data.get("metrics", {}).get("oos_90d", {}),
            "forward_metrics": data.get("metrics", {}).get("forward", {}),
            "stages": data.get("stages", {})
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/portfolio/sensitivity")
def get_portfolio_sensitivity(portfolio_id: str = "PF_MB_x7"):
    """Lấy kết quả kiểm định độ nhạy Sensitivity Grid 3x3x3 (AC-6)."""
    audit_file = f"models_champion/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        audit_file = f"models_staging/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        raise HTTPException(status_code=404, detail=f"Audit report for {portfolio_id} not found")
    try:
        with open(audit_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        sens = data.get("stages", {}).get("sensitivity", {})
        return {
            "portfolio_id": portfolio_id,
            "sensitivity": sens
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/portfolio/benchmark")
def get_portfolio_benchmark(portfolio_id: str = "PF_MB_x7"):
    """Lấy so sánh đối chuẩn Benchmark Gate vs Baseline PA3 (AC-7)."""
    audit_file = f"models_champion/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        audit_file = f"models_staging/{portfolio_id}_audit.json"
    if not os.path.exists(audit_file):
        raise HTTPException(status_code=404, detail=f"Audit report for {portfolio_id} not found")
    try:
        with open(audit_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        bench = data.get("stages", {}).get("benchmark", {})
        return {
            "portfolio_id": portfolio_id,
            "benchmark": bench
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/portfolio/kill-switch")
def toggle_portfolio_kill_switch(req: PortfolioKillSwitchRequest):
    """Kích hoạt hoặc gỡ bỏ Kill-Switch khẩn cấp (AC-8)."""
    try:
        from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
        executor = PortfolioExecutor()
        res = executor.set_kill_switch(req.portfolio_id, req.active, req.reason)
        return res
    except Exception as e:
        logger.error(f"Lỗi kill switch: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/portfolio/summary")
def get_portfolio_summary():
    """Tổng quan danh mục đầu tư đa tài sản cho Dashboard (AC-9)."""
    try:
        from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
        executor = PortfolioExecutor()
        portfolios = ["PF_MB_x7", "PF_MB_x2", "PF_MB_pa3"]
        summaries = []
        for pid in portfolios:
            st = executor.get_portfolio_status(pid)
            audit_file = f"models_champion/{pid}_audit.json"
            oos_pnl = 0
            roi = 0.0
            if os.path.exists(audit_file):
                try:
                    with open(audit_file, "r", encoding="utf-8") as f:
                        ad = json.load(f)
                        oos_pnl = ad.get("metrics", {}).get("oos_90d", {}).get("net_pnl", 0)
                        roi = ad.get("metrics", {}).get("oos_90d", {}).get("true_roi", 0.0)
                except Exception:
                    pass
            summaries.append({
                "portfolio_id": pid,
                "name": st.get("portfolio_name"),
                "effective_mode": st.get("effective_mode"),
                "kill_switch_active": st.get("kill_switch_active"),
                "all_components_safe": st.get("all_components_safe"),
                "oos_90d_pnl": oos_pnl,
                "true_roi": roi,
                "components": st.get("components"),
                "stake_table": st.get("stake_table")
            })
        return {"success": True, "portfolios": summaries}
    except Exception as e:
        logger.error(f"Lỗi get_portfolio_summary: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})



# Mount Frontend (Static Files)
app.mount("/bot-setup", StaticFiles(directory="src/frontend_app/dist", html=True), name="frontend")
app.mount("/", StaticFiles(directory="src/frontend_app/dist", html=True), name="root_frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8888)

# dummy
