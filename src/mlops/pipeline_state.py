"""
pipeline_state.py — State Machine cho Champion Post-Promote Pipeline (v1.0)
=========================================================================
Quản lý trạng thái 4-stage pipeline: holdout_refresh → audit → quarantine_check → inference
Đảm bảo: Resumable (crash-safe), Idempotent (no double-run), Atomic write (no corrupt JSON).
"""
import os
import json
import logging
import re
from pathlib import Path
from datetime import datetime
from filelock import FileLock, Timeout

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent.parent
STATE_DIR = os.environ.get("PIPELINE_STATE_DIR", str(ROOT / ".abi_cache" / "tmp" / "pipeline_states"))
STAGES = ["holdout_refresh", "audit", "onnx_export", "cio_update", "quarantine_check", "activation_verify"]


def _atomic_write(path: str, data: dict):
    """Ghi file an toàn: ghi ra .tmp rồi os.replace() — atomic trên cùng filesystem (có retry chống WinError 5 trên NTFS)."""
    import threading
    import time

    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    last_err = None
    for attempt in range(6):
        try:
            os.replace(tmp, path)  # Atomic trên Windows + Linux cùng filesystem
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.02 * (attempt + 1))
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
    except OSError:
        pass
    raise last_err


def extract_champion_hash(file_path: str) -> str:
    """
    Trích gene_hash từ tên file Champion.
    Pattern: MB_{module}_{stream}_win_{pnl}_{gene_hash}.{ext}
    Fallback: md5 tên file nếu không khớp pattern.
    """
    import hashlib
    fname = os.path.basename(file_path)
    m = re.search(r"_win_\d+_([a-zA-Z0-9]+)\.(json|pkl|joblib)$", fname)
    if m:
        return m.group(1)
    return hashlib.md5(fname.encode()).hexdigest()[:12]


def _hash_to_model_name(champion_hash: str, root_dir: str = None) -> str:
    """
    Dò ngược: Từ gene_hash -> tên model (stem không có extension).
    Tìm trong models_champion/ file nào chứa gene_hash trong tên.
    """
    base_root = Path(root_dir) if root_dir else ROOT
    champ_dir = base_root / "models_champion"
    if champ_dir.exists():
        for f in champ_dir.glob(f"*{champion_hash}*_threshold.json"):
            return f.name.replace("_threshold.json", "")
        for f in champ_dir.glob(f"*{champion_hash}*"):
            if f.suffix in {".json", ".pkl", ".joblib"}:
                stem = f.stem
                for suffix in ["_threshold", "_encode_maps", "_audit", "_equity_curve",
                               "_xai_importance", "_calibration", "_macro_only"]:
                    stem = stem.replace(suffix, "")
                return stem
    raise ValueError(f"Không tìm thấy model với champion_hash='{champion_hash}' trong models_champion/")


def _state_path(champion_hash: str) -> str:
    os.makedirs(STATE_DIR, exist_ok=True)
    return os.path.join(STATE_DIR, f"{champion_hash}.json")


def load_state(champion_hash: str) -> dict:
    """Tải trạng thái pipeline. Nếu chưa có -> khởi tạo tất cả stages là 'pending'."""
    path = _state_path(champion_hash)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass  # File corrupt -> tạo lại
    return {
        "champion_hash": champion_hash,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "stages": {s: "pending" for s in STAGES},
    }


VALID_STAGE_STATUSES = {
    "pending", "running", "done", "failed",
    "no_eligible", "waiting_approval", "blocked",
    "reconciliation", "skipped_low_ram", "pending_verification", "skipped"
}


def mark_stage(champion_hash: str, stage: str, status: str):
    """
    Cập nhật status cho 1 stage: pending | running | done | failed | waiting_approval | etc.
    Idempotent: gọi nhiều lần với cùng status -> không corrupt.
    """
    assert status in VALID_STAGE_STATUSES, f"Invalid status: {status}"
    state = load_state(champion_hash)
    state["stages"][stage] = status
    state["updated_at"] = datetime.now().isoformat()
    _atomic_write(_state_path(champion_hash), state)


def next_pending_stage(champion_hash: str) -> str | None:
    """Trả về stage đầu tiên chưa done, None nếu tất cả done."""
    state = load_state(champion_hash)
    for s in STAGES:
        if state["stages"].get(s) != "done":
            return s
    return None


def is_champion_trade_ready(champion_hash: str) -> bool:
    """
    True khi TẤT CẢ stages đều done -> model an toàn vào trade.
    False (default-safe) khi pipeline chưa hoàn tất hoặc state không tồn tại.
    """
    path = _state_path(champion_hash)
    if not os.path.exists(path):
        # Nếu chưa từng có pipeline state nào ghi nhận (vd model cũ từ trước), 
        # kiểm tra xem có phải model hợp lệ không. Nhưng đối với candidate mới thì False.
        return False
    state = load_state(champion_hash)
    return all(state["stages"].get(s) == "done" for s in STAGES)


# Aliases
get_pipeline_state = load_state
set_stage_status = mark_stage
atomic_save_state = _atomic_write



def get_lock(champion_hash: str) -> FileLock:
    """
    File lock theo champion_hash — cross-platform, tự cleanup khi process crash.
    timeout=0: non-blocking, ném Timeout ngay nếu đã bị lock bởi process khác.
    """
    os.makedirs(STATE_DIR, exist_ok=True)
    lock_path = os.path.join(STATE_DIR, f"{champion_hash}.lock")
    return FileLock(lock_path, timeout=0)


def resolve_auto_promote_policy(explicit_mode: str | None = None, config_path: str = "autotrain_config.json") -> str:
    """
    SSoT Resolver xác định chế độ vận hành (mode) của Autonomous Pipeline:
    1. Precedence 1: Explicit mode truyền từ UI / API ('auto' hoặc 'review').
    2. Precedence 2: Cấu hình lâu dài trong autotrain_config.json -> cloud_train.auto_promote_green.
    3. Fallback mặc định: 'review' (Fail-Closed, an toàn tuyệt đối khi thiếu/hỏng cấu hình).
    """
    if explicit_mode and explicit_mode.lower() in ("auto", "review"):
        return explicit_mode.lower()

    try:
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                auto_green = cfg.get("cloud_train", {}).get("auto_promote_green", False)
                return "auto" if auto_green is True else "review"
    except Exception as e:
        logger.warning(f"Lỗi đọc {config_path} cho auto_promote_green ({e}), fallback an toàn 'review'")

    return "review"
