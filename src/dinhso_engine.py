# Trivial reload trigger
import os
import sys

# Ép hệ thống dùng UTF-8 cho stdout/stderr để không bị crash khi print Emojis
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import asyncio
import logging
import subprocess

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', handlers=[logging.FileHandler("dinhso_engine.log", encoding="utf-8"), logging.StreamHandler(sys.stdout)])
logger = logging.getLogger("DinhSo-API")
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
import json
from typing import List, Optional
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
from datetime import datetime, timedelta

class ScheduleSettings(BaseModel):
    full_pipeline_time: str
    top_k: int
    silent_train_all_day: bool

from src.strategy.vltk.meta_learner import MetaLearner
from datetime import datetime, timedelta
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
    "m1_combo2": "src/strategy/trainers/trainer_combo2.py",
    "m1_combo3": "src/strategy/trainers/trainer_combo3.py",
    
    # === MODULE 2 — VLTK Cá Nhân Hóa ===
    "m2_match2": "src/strategy/trainers/trainer_match2.py",
    "m2_match3": "src/strategy/trainers/trainer_match3.py",
    "m2_top2":   "src/strategy/trainers/trainer_top2.py",
    "m2_top3":   "src/strategy/trainers/trainer_top3.py",
    "m2_combo2": "src/strategy/trainers/trainer_combo2.py",
    "m2_combo3": "src/strategy/trainers/trainer_combo3.py",
    
    # === MODULE 3 — Autoregressive (dùng m3_ features) ===
    "m3_match2": "src/strategy/trainers/trainer_match2.py",
    "m3_match3": "src/strategy/trainers/trainer_match3.py",
    "m3_top2":   "src/strategy/trainers/trainer_top2.py",
    "m3_top3":   "src/strategy/trainers/trainer_top3.py",
    "m3_combo2": "src/strategy/trainers/trainer_combo2.py",
    "m3_combo3": "src/strategy/trainers/trainer_combo3.py",
    
    # === MODULE 4 & 8 — META & CONSENSUS ===
    "a_allocator": "src/strategy/trainers/trainer_a_allocator.py",
    "m4_meta_evolution": "src/strategy/trainers/trainer_a_allocator.py",
    "m8_consensus": "src/strategy/trainers/trainer_m8_consensus.py",
}

# Thêm biến lưu các tiến trình đang chạy để có thể KILL tận gốc
RUNNING_PROCESSES = []

def is_trainer_running(script_path: str) -> bool:
    """Kiểm tra xem script trainer có đang chạy trong danh sách RUNNING_PROCESSES không.
    Check if a trainer script is currently running (via RUNNING_PROCESSES list).
    """
    normalized = script_path.replace('/', os.sep).replace('\\', os.sep)
    for p in RUNNING_PROCESSES:
        try:
            if p.poll() is None:  # Process còn sống
                # Kiểm tra cmdline (check cmdline)
                import psutil as _pu
                proc = _pu.Process(p.pid)
                cmdline = " ".join(proc.cmdline())
                if normalized.replace(os.sep, '.').replace('.py', '') in cmdline or script_path in cmdline:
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

    # --- FIX BUG 2: Dynamic Inference Trigger (cuối window) ---
    global LAST_INFERENCE_DATE
    from datetime import time as _dtime
    today_str = datetime.now().strftime("%Y-%m-%d")
    if LAST_INFERENCE_DATE != today_str:
        ft_cfg = config.get("full_train", {})
        if ft_cfg.get("enabled", False):
            # Lấy giờ kết thúc full_train + 5 phút buffer
            _end_h = ft_cfg.get("end_hour", 17)
            _end_m = ft_cfg.get("end_minute", 30)
            _total_m = _end_h * 60 + _end_m + 5
            pt_time = _dtime(_total_m // 60 % 24, _total_m % 60)
            
            # Nếu thời gian hiện tại >= giờ inference -> Kích hoạt!
            if datetime.now().time() >= pt_time:
                logger.info(f"⏰ [Dynamic Trigger] Kích hoạt Post-Train Inference cho ngày {today_str} lúc {pt_time}")
                LAST_INFERENCE_DATE = today_str # Đánh dấu đã chạy hôm nay
                # Gọi async (không block dispatcher)
                _threading.Thread(target=post_train_inference_job, kwargs={"send_telegram": True}).start()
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
            if elapsed >= TIME_PER_MODEL_MINUTES:
                current_model = active_models[RR_CURRENT_INDEX % len(active_models)]
                logger.info(f"[Round-Robin] [{elapsed:.1f}ph/{TIME_PER_MODEL_MINUTES}ph] Model '{current_model}' hết slot. Luân chuyển sang model tiếp theo...")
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
    max_ram_mb = config.get(_mode.lower() + "_train" if _mode != "FULL" else "full_train", {}).get("max_ram_mb", 2048)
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
    budget_secs = int(TIME_PER_MODEL_MINUTES * 60)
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

# Cấu hình Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("dinhso_engine.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("DinhSo-API")
logging.getLogger('apscheduler').setLevel(logging.WARNING)
print(f"\n\n[DEBUG] LOADING DINHSO_ENGINE FROM: {__file__} !!!\n\n")

# Khởi tạo Scheduler Bất đồng bộ (AsyncIOScheduler) để chạy nền trong FastAPI
scheduler = AsyncIOScheduler(timezone="Asia/Ho_Chi_Minh")

def scheduled_daily_job():
    """Chạy hàng ngày: Cào data & Inference (Không Train AI)"""
    from src.data.database import SessionLocal, DailyDraw
    from datetime import date
    
    logger.info("⏰ BẮT ĐẦU: Lịch trình Daily Job")
    
    # Logic chống chạy trùng (Nếu lịch 20:00 chạy, mà 18:40 đã lấy được kết quả thì Skip)
    db = SessionLocal()
    try:
        today_str = date.today().isoformat()
        has_data = db.query(DailyDraw).filter(DailyDraw.date == today_str).first()
        if has_data:
            logger.info(f"✅ Dữ liệu ngày {today_str} đã có sẵn trong DB. Skip lịch dự phòng.")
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
        from src.pipeline.notifications import send_formatted_telegram_report

        # Bước 1: Nạp các model Champion mới nhất từ models_champion/
        loaded_models = load_m1_m2_models()
        m3_allocation = run_m3_on_the_fly()

        # Bước 2: Xây dựng Features cho ngày hôm nay
        df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
        if df_infer is None or df_infer.empty:
            logger.error("[POST-TRAIN] Không có dữ liệu inference. Abort.")
            return

        # Bước 3: Chạy inference tất cả modules
        proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d)
        proba_dict = run_allocator(proba_dict)

        # Bước 3.5: Kelly Allocation — phải sau khi có proba_dict thật
        kelly_allocations = None
        drawdown_warnings = None
        try:
            from src.pipeline.allocation import run_kelly_allocation
            kelly_allocations, drawdown_warnings = run_kelly_allocation(proba_dict)
        except Exception as alloc_err:
            logger.warning(f"[POST-TRAIN] run_kelly_allocation thất bại (không ảnh hưởng các bước khác): {alloc_err}")

        try:
            combo_results = run_combo_meta_inference(infer_date)
        except Exception as combo_err:
            logger.warning(f"[POST-TRAIN] Combo inference that bai (khong anh huong cac buoc khac): {combo_err}")

        # Bước 4: Lưu xuống DB → Dashboard có dữ liệu mới
        save_all_signals_to_db(proba_dict, m3_allocation, infer_date)
        
        try:
            run_m8_phase(df_infer, day_data_numbers, infer_date)
        except Exception as m8_err:
            logger.warning(f"[POST-TRAIN] M8 phase that bai (khong anh huong cac buoc khac): {m8_err}")

        # Bước 5: Chấm điểm các ngày cũ còn PENDING
        try:
            from src.strategy.grading_engine import evaluate_daily_predictions
            evaluate_daily_predictions()
        except Exception as e:
            logger.warning(f"[POST-TRAIN] Grading thất bại (không ảnh hưởng các bước khác): {e}")

        # Bước 6: Gửi Telegram
        if send_telegram:
            send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations, drawdown_warnings)
            logger.info(f"✅ [POST-TRAIN] Hoàn tất! Inference cho ngày {infer_date} đã lưu DB và gửi Telegram.")
        else:
            logger.info(f"✅ [HOT-SWAP] Hoàn tất! Model mới đã được sync ngầm vào DB (Không gửi Telegram).")
    except Exception as e:
        logger.error(f"❌ [INFERENCE_JOB] Lỗi trong chuỗi Inference: {e}", exc_info=True)


def cloud_polling_job():
    """
    [SHARD-AWARE POLLING] Chạy mỗi 5 phút bằng AsyncIOScheduler.
    Hỏi thăm Hub về trạng thái của TẤT CẢ shards đang PENDING/RUNNING.
    Nếu có shard nào COMPLETED → tự động download_and_promote ngay.
    Bảo vệ: bỏ qua shard đã terminal hoặc Hub không có job này.
    """
    state = _load_cloud_state()
    shards_map: dict = state.get("shards", {})

    # Graceful fallback: state cũ chỉ có last_job_id
    if not shards_map and state.get("last_job_id"):
        shards_map = {state["last_job_id"]: state.get("status", "UNKNOWN")}

    terminal_states = {"COMPLETED", "FAILED", "DEAD_LETTER", "REJECTED", "CANCELLED"}
    active_shards = {sid: st for sid, st in shards_map.items() if st not in terminal_states}

    if not active_shards:
        return  # Tất cả đã xong, không cần poll

    try:
        from src.mlops.hub_client import HUB_URL, API_KEY, download_and_promote
        import requests as _req
        import threading
        headers = {"Authorization": f"Bearer {API_KEY}"}
        changed = False

        for shard_id, current_status in active_shards.items():
            try:
                resp = _req.get(f"{HUB_URL}/api/v1/jobs/{shard_id}/status", headers=headers, timeout=8)
                if resp.status_code == 404:
                    logger.warning(f"[POLL] Shard {shard_id} không tìm thấy trên Hub (404). Bỏ qua.")
                    continue
                resp.raise_for_status()
                hub_status = resp.json().get("status", "UNKNOWN")

                if hub_status != current_status:
                    logger.info(f"[POLL] Shard {shard_id}: {current_status} → {hub_status}")
                    shards_map[shard_id] = hub_status
                    changed = True

                    if hub_status == "COMPLETED":
                        logger.info(f"[POLL] 🎉 Shard {shard_id} COMPLETED — trigger download_and_promote ngay!")
                        threading.Thread(target=download_and_promote, args=(shard_id,), daemon=True).start()

            except Exception as poll_err:
                logger.warning(f"[POLL] Lỗi khi poll shard {shard_id}: {poll_err}")

        if changed:
            remaining_active = [st for st in shards_map.values() if st not in terminal_states]
            aggregate = "RUNNING" if remaining_active else "COMPLETED"
            state["shards"] = shards_map
            state["status"] = aggregate
            _save_cloud_state(state)

    except Exception as e:
        logger.warning(f"[POLL] Lỗi tổng thể trong cloud_polling_job: {e}")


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
        bot_polling_task = asyncio.create_task(global_dp.start_polling(bot))
        bot_broadcast_task = asyncio.create_task(start_telegram_workers(bot_broadcast_engine))
        logger.info("✅ Telegram Bot đã được khởi động.")
    except Exception as e:
        logger.error(f"Lỗi khởi động Telegram Bot: {e}")

def stop_bot_tasks():
    global bot_polling_task, bot_broadcast_task
    if bot_polling_task and not bot_polling_task.done():
        bot_polling_task.cancel()
    if bot_broadcast_task and not bot_broadcast_task.done():
        bot_broadcast_task.cancel()
    logger.info("🛑 Telegram Bot đã được dừng.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- TASK 2: FAIL-FAST TAXONOMY SHIELD ---
    logger.info("🛡️ Khởi chạy Taxonomy Shield (Boot Sequence)...")
    try:
        guard_path = os.path.join(os.path.dirname(__file__), "..", "tools", "taxonomy_guard.py")
        if os.path.exists(guard_path):
            import copy
            env = copy.deepcopy(os.environ)
            env['PYTHONIOENCODING'] = 'utf-8'
            result = subprocess.run([sys.executable, guard_path], capture_output=True, text=True, encoding='utf-8', env=env)
            if result.returncode != 0:
                logger.error(f"❌ TAXONOMY GUARD FAILED! Hệ thống Halt do phát hiện từ vựng nhạy cảm hoặc lỗi hệ thống.\n{result.stdout}\n{result.stderr}")
                sys.exit(1) # Bắt buộc Fail-Fast
            logger.info("✅ Taxonomy Shield passed. No sensitive terminology found.")
    except Exception as e:
        logger.warning(f"⚠️ Không thể chạy Taxonomy Guard: {e}")

    # Đăng ký các lịch trình chạy tự động
    
    # 1a. 18:40 hàng ngày: Thu thập draw_result mới và chạy dự báo
    scheduler.add_job(
        scheduled_daily_job,
        CronTrigger(hour=18, minute=40),
        id='daily_ingestion_and_inference_1',
        replace_existing=True,
        misfire_grace_time=43200,  # FIX: Cho phép chạy bù tối đa 12h nếu máy đang ngủ (sleep/hibernate)
        coalesce=True              # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất, tránh chạy trùng
    )
    
    # 1b. 20:00 hàng ngày: Chạy dự phòng (Nếu 18:40 web lag chưa lên số)
    scheduler.add_job(
        scheduled_daily_job,
        CronTrigger(hour=20, minute=0),
        id='daily_ingestion_and_inference_2',
        replace_existing=True,
        misfire_grace_time=43200,  # FIX: Cho phép chạy bù tối đa 12h nếu máy đang ngủ
        coalesce=True              # FIX: Gộp nhiều lần lỡ lịch thành 1 lần chạy duy nhất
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

    # 5. Post-Train Auto Inference: Đã chuyển sang Dynamic Trigger bên trong master_dispatcher_job
    # (Fix bug CronTrigger bị đóng cứng khi Uvicorn khởi động)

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

class BotConfigRequest(BaseModel):
    token: str
    chat_ids: List[str] = []

@app.get("/api/bot/config")
def get_bot_config():
    logger.info("👉 GET /api/bot/config has been hit!")
    if os.path.exists("bot_config.json"):
        try:
            with open("bot_config.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                logger.info("👉 Returning encrypted bot config data.")
                from src.utils.crypto_utils import decrypt_value
                token = data.get("TELEGRAM_BOT_TOKENS", "")
                chat_ids = data.get("TELEGRAM_CHAT_IDS", [])
                return {
                    "TELEGRAM_BOT_TOKENS": decrypt_value(token),
                    "TELEGRAM_CHAT_IDS": [decrypt_value(cid) for cid in chat_ids]
                }
        except Exception as e:
            logger.error(f"Error reading bot_config.json: {e}")
            return {}
    logger.info("👉 bot_config.json does not exist!")
    return {}

@app.post("/api/bot/config")
async def save_bot_config(req: BotConfigRequest):
    token = req.token
    from src.utils.crypto_utils import encrypt_value
    enc_token = encrypt_value(token)
    enc_chat_ids = [encrypt_value(cid) for cid in req.chat_ids]
    
    # Lưu token vào config json
    try:
        with open("bot_config.json", "w", encoding="utf-8") as f:
            json.dump({
                "TELEGRAM_BOT_TOKENS": enc_token,
                "TELEGRAM_CHAT_IDS": enc_chat_ids
            }, f)
        
        # Dừng bot cũ và chạy lại với token mới
        stop_bot_tasks()
        start_bot_tasks(token)
        
        return {"success": True, "message": "Lưu cấu hình và khởi động Telegram Bot thành công!"}
    except Exception as e:
        logger.error(f"Lỗi cấu hình bot: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": f"Lỗi khởi tạo Bot: {str(e)}"})

@app.post("/api/bot/test")
async def test_bot_connection():
    logger.info("👉 POST /api/bot/test has been hit!")
    global bot_broadcast_engine
    if not bot_broadcast_engine:
        logger.warning("👉 Broadcaster chưa sẵn sàng!")
        return JSONResponse(status_code=400, content={"message": "Broadcaster chưa sẵn sàng"})
    try:
        await bot_broadcast_engine.enqueue_message("Tất cả", "🔔 Hệ thống DestinyQuant xác nhận kết nối Telegram thành công!")
        logger.info("👉 Gửi tin nhắn test thành công!")
        return {"success": True, "message": "Đã gửi tin nhắn test"}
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
    
    config[req.region] = req.model_dump() if hasattr(req, 'model_dump') else req.dict()
    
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
    models: List[str] = []

@app.get("/api/settings/autotrain")
def get_autotrain_config():
    if os.path.exists(AUTOTRAIN_CONFIG_FILE):
        with open(AUTOTRAIN_CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    # Fallback schema v3.1 — background_train tắt mặc định (Default OFF for safety)
    return {
        "full_train": {"enabled": True, "start_hour": 3, "start_minute": 2,
                       "end_hour": 7, "end_minute": 30, "cpu_limit_pct": 70,
                       "priority_class": "BELOW_NORMAL", "max_ram_mb": 4096},
        "background_train": {"enabled": False, "cpu_limit_pct": 20, "priority_class": "IDLE", "max_ram_mb": 2048},
        "models": []
    }

@app.post("/api/settings/autotrain")
def save_autotrain_config(req: AutoTrainConfig):
    with open(AUTOTRAIN_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(req.model_dump(), f, indent=4)
        
    # Đã chuyển sang cơ chế Dynamic Trigger ở master_dispatcher_job nên không cần dùng APScheduler nữa.
            
    return {"success": True, "message": "Đã lưu cấu hình và đồng bộ lịch Telegram"}

class ScrapeRequest(BaseModel):
    days: int = 30
    region: str = "ALL"

@app.post("/api/pipeline/scrape")
def trigger_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    def run_scrape():
        logger.info(f"Bắt đầu cào {req.days} ngày cho miền {req.region}...")
        try:
            subprocess.run(f"python -m src.scripts.bulk_scrape --days {req.days} --region {req.region}", shell=True, check=True)
            logger.info("Cào dữ liệu hoàn tất.")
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

import json
import os
CLOUD_STATE_FILE = "cloud_job_state.json"

def _load_cloud_state():
    if os.path.exists(CLOUD_STATE_FILE):
        try:
            with open(CLOUD_STATE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"last_job_id": None, "status": None, "error": None}

def _save_cloud_state(state: dict):
    with open(CLOUD_STATE_FILE, "w") as f:
        json.dump(state, f)

@app.post("/api/pipeline/train_cloud")
def trigger_cloud_train(request: CloudTrainRequest, background_tasks: BackgroundTasks):
    """Bắn lệnh chạy nguyên Pipeline lên Cloud GPU Hub (bao gồm sync Kaggle Dataset)"""
    state = _load_cloud_state()
    terminal_states = {"COMPLETED", "FAILED", "DEAD_LETTER", "REJECTED", "CANCELLED"}

    # Guard: Chặn nếu job trước chưa xong (trạng thái != terminal)
    # Kiểm tra shards_map (shard-aware) hoặc fallback sang last_job_id
    shards_map = state.get("shards", {})
    has_active = any(st not in terminal_states for st in shards_map.values()) if shards_map else (
        state.get("status") not in terminal_states and state.get("last_job_id") is not None
    )
    if has_active:
        return {"success": False, "message": "Có Job đang chạy trên Cloud, không thể gửi thêm!"}

    from src.mlops.hub_client import submit_ml_job
    try:
        logger.info(f"☁️ Đang bắn lệnh Train lên Cloud GPU Hub (n_trials={request.n_trials}, timeout_seconds={request.timeout_seconds})...")
        result      = submit_ml_job(n_trials=request.n_trials, timeout_seconds=request.timeout_seconds, selected_models=request.selected_models)
        shards      = result.get("shards", [result.get("job_id")])
        master_id   = result.get("master_job_id", result.get("job_id"))
        first_shard = result.get("job_id")
        logger.info(f"✅ Gửi Cloud thành công! Master: {master_id} | {len(shards)} shard(s)")

        # Shard-aware state: lưu toàn bộ đội hình để không bỏ sót shard nào
        _save_cloud_state({
            "last_job_id":  first_shard,           # backward-compat với UI cũ
            "master_job_id": master_id,
            "shards": {sid: "PENDING" for sid in shards},
            "status": "PENDING",
            "error": None
        })

        return {"success": True, "message": f"☁️ Đã bắn lệnh huấn luyện lên Cloud GPU Hub! ({len(shards)} shard)", "job_id": first_shard, "shards": shards}
    except Exception as e:
        logger.error(f"❌ Lỗi khi gửi Cloud: {e}")
        return {"success": False, "message": f"Lỗi khi gửi Cloud: {e}"}

# cloud_polling_job() — đã di chuyển lên trước lifespan để tránh NameError khi scheduler đăng ký

_cloud_status_cache = {"last_fetch": 0, "data": None}



@app.get("/api/pipeline/cloud_status")
def get_cloud_status():
    import time
    state = _load_cloud_state()
    shards_map: dict = state.get("shards", {})

    # Graceful fallback: state cũ chỉ có last_job_id
    if not shards_map and state.get("last_job_id"):
        shards_map = {state["last_job_id"]: state.get("status", "UNKNOWN")}

    if not shards_map:
        return {"job_id": None, "status": "NOT_FOUND", "error": None, "shards": {}}

    terminal_states = {"COMPLETED", "FAILED", "DEAD_LETTER", "REJECTED", "CANCELLED"}

    # Tổng hợp aggregate status
    statuses = list(shards_map.values())
    if all(s in terminal_states for s in statuses):
        # Tất cả terminal: trả về luôn khỏi gọi Hub
        agg = "COMPLETED" if any(s == "COMPLETED" for s in statuses) else statuses[0]
        return {
            "job_id": state.get("last_job_id"),
            "master_job_id": state.get("master_job_id"),
            "status": agg,
            "shards": shards_map,
            "error": state.get("error")
        }

    # NFR-P02: Cache 5 giây chống spam khi mở nhiều tab
    now = time.time()
    cache_key = state.get("master_job_id", state.get("last_job_id"))
    if _cloud_status_cache["data"] and (now - _cloud_status_cache["last_fetch"] < 5):
        if _cloud_status_cache["data"].get("master_job_id") == cache_key:
            return _cloud_status_cache["data"]

    # Real-time poll: chỉ poll các shard active (không gọi Hub cho các shard đã xong)
    try:
        from src.mlops.hub_client import HUB_URL, API_KEY, download_and_promote
        import requests as _req
        import threading
        headers = {"Authorization": f"Bearer {API_KEY}"}
        changed = False

        for shard_id, current_status in list(shards_map.items()):
            if current_status in terminal_states:
                continue
            try:
                resp = _req.get(f"{HUB_URL}/api/v1/jobs/{shard_id}/status", headers=headers, timeout=5)
                if resp.status_code != 200:
                    continue
                hub_status = resp.json().get("status", current_status)
                if hub_status != current_status:
                    shards_map[shard_id] = hub_status
                    changed = True
                    if hub_status == "COMPLETED":
                        threading.Thread(target=download_and_promote, args=(shard_id,), daemon=True).start()
            except Exception:
                pass

        if changed:
            remaining_active = [st for st in shards_map.values() if st not in terminal_states]
            agg_status = "RUNNING" if remaining_active else "COMPLETED"
            state["shards"] = shards_map
            state["status"] = agg_status
            _save_cloud_state(state)

    except Exception as e:
        logger.warning(f"⚠️ Lỗi polling Hub (cloud_status): {e}")

    remaining_active = [st for st in shards_map.values() if st not in terminal_states]
    agg_final = "RUNNING" if remaining_active else "COMPLETED"
    result = {
        "job_id": state.get("last_job_id"),
        "master_job_id": state.get("master_job_id"),
        "status": agg_final,
        "shards": shards_map,
        "error": state.get("error")
    }
    _cloud_status_cache["last_fetch"] = now
    _cloud_status_cache["data"] = result
    return result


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
        
        logger.info(f"🔔 Nhận Webhook từ Hub cho Shard {job_id}: {status}")

        state = _load_cloud_state()
        shards_map: dict = state.get("shards", {})

        # Shard-aware: cập nhật đúng shard tương ứng (không cần match last_job_id)
        if job_id in shards_map:
            shards_map[job_id] = status
            state["shards"] = shards_map
            # Aggregate: nếu còn shard active → RUNNING; tất cả terminal → COMPLETED
            terminal_states = {"COMPLETED", "FAILED", "DEAD_LETTER", "REJECTED", "CANCELLED"}
            remaining = [st for st in shards_map.values() if st not in terminal_states]
            state["status"] = "RUNNING" if remaining else "COMPLETED"
        elif state.get("last_job_id") == job_id:
            # Fallback cho state cũ (trước khi có shards_map)
            state["status"] = status
        else:
            logger.warning(f"[WEBHOOK] Nhận webhook cho shard không biết: {job_id}. Bỏ qua.")
            return {"status": "ok"}

        _save_cloud_state(state)

        # Tự động tải artifact nếu shard này hoàn tất hoặc bị REJECTED (có thể có partial)
        if status in ("COMPLETED", "REJECTED"):
            from src.mlops.hub_client import download_and_promote
            import threading

            def _background_download():
                try:
                    artifact_dir = download_and_promote(job_id)
                    logger.info(f"🚀 [Cloud] Đã process artifact từ {artifact_dir}")
                    if status == "COMPLETED":
                        try:
                            from src.notifications.telegram_notifier import send_telegram_message
                            send_telegram_message(
                                f"✅ *Cloud Train Hoàn Tất!*\n"
                                f"Job ID: `{job_id}`\n"
                                f"Model mới đã được promote vào `models_champion/`"
                            )
                        except Exception:
                            pass
                except Exception as e:
                    logger.error(f"❌ [Cloud] Lỗi khi tải/promote artifact từ Hub: {e}")
                    try:
                        from src.notifications.telegram_notifier import send_telegram_message
                        send_telegram_message(
                            f"❌ *Lỗi đồng bộ Artifact!*\n"
                            f"Job: `{job_id}`\n"
                            f"Lỗi: {str(e)[:200]}"
                        )
                    except Exception:
                        pass

            threading.Thread(target=_background_download, daemon=True).start()

        elif status in ("FAILED", "DEAD_LETTER"):
            logger.error(f"❌ Hub báo Job {job_id} thất bại với status={status}")
            try:
                from src.notifications.telegram_notifier import send_telegram_message
                send_telegram_message(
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
    # Cập nhật trạng thái Real-time dựa trên psutil (Gap 2 fixed)
    for model_id, script_path in TRAINER_SCRIPT_MAP.items():
        if is_trainer_running(script_path):
            ACTIVE_TRAINERS[model_id] = "running"
        else:
            ACTIVE_TRAINERS[model_id] = "idle"
            
    return {"active_trainers": ACTIVE_TRAINERS}

@app.post("/api/pipeline/train")
def trigger_train(req: TrainRequest, background_tasks: BackgroundTasks):
    def run_train():
        try:
            PIPELINE_STATUS["current_stage"] = "training"
            model_id = req.stream
            if model_id == "ALL":
                logger.info("Bắt đầu huấn luyện thủ công cho ALL streams...")
                ACTIVE_TRAINERS["ALL"] = "running"
                cmd = f'"{sys.executable}" -m src.scripts.train_all_streams'
                proc = subprocess.Popen(cmd, shell=True)
                RUNNING_PROCESSES.append(proc)
                proc.wait() # Chờ tiến trình kết thúc
            else:
                script_path = TRAINER_SCRIPT_MAP.get(model_id)
                if script_path:
                    logger.info(f"Bắt đầu huấn luyện thủ công cho {model_id} (--loops {req.optuna_loops})...")
                    ACTIVE_TRAINERS[model_id] = "running"
                    module_name = script_path.replace('.py', '').replace('/', '.')
                    cmd = f'"{sys.executable}" -m {module_name} --loops {req.optuna_loops}'
                    proc = subprocess.Popen(cmd, shell=True)
                    RUNNING_PROCESSES.append(proc)
                    proc.wait() # Chờ tiến trình kết thúc
                else:
                    logger.error(f"❌ Không tìm thấy script cho model: {model_id}")
            logger.info("🎉 Huấn luyện hoàn tất.")
        except Exception as e:
            logger.error(f"❌ Lỗi trong quá trình huấn luyện: {e}")
        finally:
            # Đảm bảo reset trạng thái về idle dù có lỗi
            if req.stream in ACTIVE_TRAINERS:
                ACTIVE_TRAINERS[req.stream] = "idle"
            if PIPELINE_STATUS.get("current_stage") == "training":
                PIPELINE_STATUS["current_stage"] = "idle"

    background_tasks.add_task(run_train)
    return {"success": True, "message": f"Tiến trình huấn luyện {req.stream} đã chạy ngầm"}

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
                    await websocket.send_text(line.strip())
        
        # Mở file để đọc liên tục (tail -f logic)
        with open(log_file, "r", encoding="utf-8") as f:
            f.seek(0, 2) # Nhảy đến cuối file
            while True:
                line = f.readline()
                if not line:
                    await asyncio.sleep(0.3)
                    continue
                await websocket.send_text(line.strip())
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
        
        result = []
        for s in signals:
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
def get_leaderboard():
    """TASK 13+17: Đọc kết quả Holdout 5 năm từ cache/holdout_results.json"""
    import json as _json
    cache_file = "cache/holdout_results.json"
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = _json.load(f)
            
            # Bridge the gap: Frontend expects a flat 'champions' list with 'rank'
            champions_flat = []
            if "champions" in data and isinstance(data["champions"], list) and len(data["champions"]) > 0:
                champions_flat.extend(data["champions"])
            elif "champions_by_stream" in data:
                for stream, champs in data["champions_by_stream"].items():
                    champions_flat.extend(champs)
            
            # Sort all champions globally by prudex_score and net_pnl
            champions_flat.sort(key=lambda x: (x.get("prudex_score", 0), x.get("net_pnl", 0)), reverse=True)
            
            # Khởi tạo DB Session để lấy số đang dự đoán (PENDING)
            from src.data.database import SessionLocal, ModelSignal
            db = SessionLocal()
            try:
                # Add rank and fetch real pending numbers from DB
                for i, champ in enumerate(champions_flat):
                    champ["rank"] = i + 1
                    model_name_full = champ.get("name", "")
                    parts = model_name_full.split("_")
                    if "vip_ensemble" in model_name_full.lower():
                        candidates_db = ["m1_match2", "xgb_vip_ensemble", "vip_ensemble"]
                    elif "m2_combo2" in model_name_full.lower():
                        candidates_db = ["m2_combo2", "cb2_m2", "combo2_m2"]
                    elif "m1_combo2" in model_name_full.lower():
                        candidates_db = ["m1_combo2", "cb2_meta", "combo2"]
                    elif "m2_combo3" in model_name_full.lower():
                        candidates_db = ["m2_combo3", "cb3_m2", "combo3_m2"]
                    elif "m1_combo3" in model_name_full.lower():
                        candidates_db = ["m1_combo3", "cb3_meta", "combo3"]
                    elif "combo2" in model_name_full.lower() or "cb2" in model_name_full.lower():
                        candidates_db = ["m2_combo2", "m1_combo2", "cb2_meta", "combo2"]
                    elif "combo3" in model_name_full.lower() or "cb3" in model_name_full.lower():
                        candidates_db = ["m2_combo3", "m1_combo3", "cb3_meta", "combo3"]
                    elif len(parts) >= 3 and parts[0] in ["MB", "MT", "MN"]:
                        candidates_db = [f"{parts[1]}_{parts[2]}", f"{parts[0]}_{parts[1]}_{parts[2]}", model_name_full]
                    elif len(parts) >= 2:
                        candidates_db = [f"{parts[0]}_{parts[1]}", model_name_full]
                    else:
                        candidates_db = [model_name_full]

                        
                    # Tìm tín hiệu PENDING mới nhất của model này
                    pending_signal = db.query(ModelSignal).filter(
                        ModelSignal.model_name.in_(candidates_db),
                        ModelSignal.status == "PENDING"
                    ).order_by(ModelSignal.date.desc()).first()
                    
                    if pending_signal and pending_signal.predicted_numbers:
                        try:
                            # Lấy các số dự đoán (parse JSON)
                            preds = _json.loads(pending_signal.predicted_numbers)
                            if preds and isinstance(preds, list) and isinstance(preds[0], dict) and 'numbers' in preds[0]: preds = preds[0]['numbers']
                            if isinstance(preds, list) and len(preds) > 0:
                                if isinstance(preds[0], dict) and "numbers" in preds[0]:
                                    champ["numbers"] = [str(n).zfill(2) for n in preds[0]["numbers"]]
                                else:
                                    champ["numbers"] = [str(n).zfill(2) for n in preds]
                            elif isinstance(preds, dict):
                                champ["numbers"] = [str(n).zfill(2) for n in preds.keys()]
                            else:
                                champ["numbers"] = []
                        except Exception:
                            champ["numbers"] = []
                    else:
                        champ["numbers"] = [] # Không có signal pending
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
            }
        }
    except Exception as e:
        logger.error(f"[get_system_defenses] Error: {e}")
        return {"b1": {"state": "Unknown"}, "b2": {"lookback_days": 90, "progress_pct": 50}, "b3": {"anomaly_score": 0, "threshold": 0.15, "is_safe": True}}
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
    db = SessionLocal()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        # Tìm A_Allocator signal (hoặc M4 legacy)
        m4_signal = db.query(ModelSignal).filter(
            ModelSignal.date == today,
            ModelSignal.model_name.in_(["a_allocator", "m4_meta_evolution"])
        ).first()
        
        # Fallback: lấy ngày gần nhất có Allocator/M4
        if not m4_signal:
            m4_signal = db.query(ModelSignal).filter(
                ModelSignal.model_name.in_(["a_allocator", "m4_meta_evolution"])
            ).order_by(ModelSignal.date.desc()).first()
        
        if not m4_signal:
            return {"success": False, "message": "Chưa có dữ liệu Allocator. Hãy chạy ml_inference_runner."}
        
        nums = json.loads(m4_signal.predicted_numbers) if m4_signal.predicted_numbers else []
        
        # Lấy breakdown từ các model con (M1, M2, M3) cùng ngày
        sub_signals = db.query(ModelSignal).filter(
            ModelSignal.date == m4_signal.date,
            ModelSignal.status == "PENDING"
        ).order_by(ModelSignal.confidence_score.desc()).limit(10).all()
        
        allocations = [{"model": s.model_name, "region": s.region, 
                        "pct": round(s.confidence_score * 100, 1)} for s in sub_signals]
        
        return {
            "success": True,
            "date": m4_signal.date,
            "final_decision": {
                "number": nums[0] if nums else "N/A",
                "confidence": round(m4_signal.confidence_score * 100, 1),
                "action": "BET" if m4_signal.confidence_score >= 0.25 else "OBSERVE",
                "region": m4_signal.region or "MB"
            },
            "allocations": allocations,
            "drawdown_pct": 0  # TODO: Sprint 33 - tính từ lịch sử PnL
        }
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()

@app.get("/api/agents/lifecycle")
def get_agents_lifecycle():
    """Trả về danh sách Agent đang Active/Dead/Hibernated"""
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
        for m in bad_models:
            pnl = int(m.total_pnl)
            status = "Dead" if pnl < -500000 else "Probation"
            reason = "Bankroll Depletion" if pnl < -500000 else f"PnL = {pnl:,}đ (7 ngày)"
            agents.append({"id": m.model_name, "status": status, "pnl": pnl, "reason": reason})

        # Không dùng mock data — trả về mảng rỗng nếu chưa có agent nào bị loại (No mock fallback)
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
            
    return {
        "status": "success",
        "today_gate_status": today_status,
        "cio_advisor_thresholds": cio_advisor,
        "active_models_count": sum(1 for v in today_status.values() if v.get("status") == "ACTIVE"),
        "pass_models_count": sum(1 for v in today_status.values() if v.get("status") == "PASS"),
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

# Mount Frontend (Static Files)
app.mount("/bot-setup", StaticFiles(directory="src/frontend_app/dist", html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8888)

# dummy
