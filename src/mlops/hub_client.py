import os
import shutil
import sqlite3
import zipfile
import requests
import logging
import time
import json
import threading
import stat
import hashlib
import re
import tempfile
import uuid
from datetime import datetime
from filelock import FileLock, Timeout

from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

# ============================================================
# CONFIG — DS chỉ cần 3 biến này, KHÔNG cần Kaggle credential
# Kaggle là việc của CGH, không phải của DS
# ============================================================
HUB_URL        = os.getenv("CGH_HUB_URL",        "http://127.0.0.1:8090")
API_KEY        = os.getenv("CGH_API_KEY",        "secret_key_123")
if not API_KEY:
    raise RuntimeError("CGH_API_KEY chưa được set — không cho phép chạy với key mặc định.")
WEBHOOK_URL    = os.getenv("CGH_WEBHOOK_URL",     "http://127.0.0.1:8888/api/dinhso/training-callback")
WEBHOOK_SECRET = os.getenv("CGH_WEBHOOK_SECRET",  "my_super_secret")


EXPORT_DIR   = os.path.abspath("export_to_kaggle")
STAGING_DIR  = os.path.abspath("export_to_kaggle_staging")
ARTIFACT_DIR = os.path.abspath("models/cloud_artifacts")

# Bảng dữ liệu rác cần xóa trước khi export DB (giảm 900MB → ~5MB)
_TABLES_TO_CLEAN = [
    'table_user_vltk_signals', 'table_user_vltk_signals_3d',
    'table_vltk_signals', 'table_vltk_signals_3d',
    'regional_astro_cache', 'table_user_astro_cache', 'audit_log'
]

# Cloud Train Payload Guardrail Constants (Sprint 48 Guard)
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50MB hard limit per file
ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}
FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}


# ============================================================
# UTILS: Xóa thư mục an toàn trên Windows
# ============================================================
def _safe_rmtree(path: str):
    """
    Xóa thư mục đệ quy an toàn trên Windows (Xử lý file read-only & file locks từ sync engine/antivirus).
    """
    if not os.path.exists(path):
        return

    def _remove_readonly(func, p, _):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass

    for attempt in range(3):
        try:
            try:
                shutil.rmtree(path, onerror=_remove_readonly)
            except TypeError:
                shutil.rmtree(path, onexc=_remove_readonly)
            if not os.path.exists(path):
                break
        except Exception as e:
            if attempt == 2:
                logger.warning(f"⚠️ [SAFE_RMTREE] Không thể xóa sạch hoàn toàn {path}: {e}")
            time.sleep(0.3)


# ============================================================
# BƯỚC 1: Đóng gói dữ liệu thành ZIP (Trách nhiệm duy nhất của DS)
# ============================================================
MAX_CLOUD_ZIP_BYTES = 500 * 1024 * 1024  # 500 MB CGH hard limit (Giới hạn kích thước gói Cloud)


def _validate_packaged_zip(zip_path: str, required_paths: list) -> None:
    """Validate integrity, required files, and forbidden leak rules of Cloud ZIP.
    (Kiểm tra toàn vẹn CRC, file bắt buộc và chống lọt rác cho gói ZIP gửi Cloud.)
    """
    if not os.path.exists(zip_path):
        raise RuntimeError(f"Gói Cloud ZIP không tồn tại sau khi nén (missing ZIP): {zip_path}")

    zip_size = os.path.getsize(zip_path)
    if zip_size >= MAX_CLOUD_ZIP_BYTES:
        raise RuntimeError(
            f"Gói Cloud ZIP vượt giới hạn CGH 500MB ({zip_size / 1024 / 1024:.1f} MB)."
        )

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad_entry = zf.testzip()
        if bad_entry is not None:
            raise RuntimeError(f"Gói Cloud ZIP bị hỏng CRC tại entry: {bad_entry}")

        names = set(zf.namelist())
        normalized_reqs = [req.replace("\\", "/") for req in required_paths]
        missing = [req for req in normalized_reqs if req not in names]
        if missing:
            raise RuntimeError(
                f"Gói Cloud ZIP bị thiếu file bắt buộc (missing required entries): {missing}"
            )

        leaked = [
            name
            for name in names
            if name.lower().endswith(".bak")
            or "/db_backups/" in f"/{name}"
            or "/rolling_gate_history/" in f"/{name}"
            or (name.startswith("models_champion/") and name.lower().endswith(".jsonl"))
        ]
        if leaked:
            raise RuntimeError(
                f"Gói Cloud ZIP bị lọt file cấm/rác (forbidden files leaked): {leaked[:5]}"
            )


def _package_dataset() -> str:
    """
    Đóng gói dinhso.db + src/ + cache/ thành dinhso_core.zip với FileLock & staging cô lập.
    Trả về đường dẫn thư mục export_to_kaggle/ chứa file ZIP.
    CGH sẽ đọc ZIP này từ local_dataset_path rồi TỰ sync lên Kaggle.
    """
    os.makedirs(EXPORT_DIR, exist_ok=True)
    package_lock = FileLock(os.path.join(EXPORT_DIR, ".package.lock"), timeout=300)

    with package_lock:
        staging_parent = os.path.abspath(os.path.join(".abi_cache", "tmp"))
        os.makedirs(staging_parent, exist_ok=True)
        staging_dir = tempfile.mkdtemp(prefix="export_to_kaggle_staging_", dir=staging_parent)
        tmp_zip_base = os.path.join(EXPORT_DIR, f"dinhso_core.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        tmp_zip_path = f"{tmp_zip_base}.zip"
        final_zip_path = os.path.join(EXPORT_DIR, "dinhso_core.zip")
        logger.info("📦 Đang đóng gói dữ liệu OFFLINE ra staging cô lập...")

        try:
            # --- Copy và VACUUM dinhso.db ---
            if os.path.exists("dinhso.db"):
                dest_db = os.path.join(staging_dir, "dinhso.db")
                shutil.copy2("dinhso.db", dest_db)
                try:
                    logger.info("🧹 Đang VACUUM dinhso.db (Export Version)...")
                    conn = sqlite3.connect(dest_db)
                    try:
                        cur = conn.cursor()
                        for tbl in _TABLES_TO_CLEAN:
                            try:
                                cur.execute(f"DELETE FROM {tbl};")
                            except sqlite3.OperationalError:
                                pass
                        conn.commit()
                        conn.isolation_level = None  # Tắt auto-transaction để VACUUM chạy được
                        conn.execute("VACUUM;")
                    finally:
                        conn.close()
                    logger.info("✅ VACUUM hoàn tất!")
                except Exception as e:
                    logger.warning(f"⚠️ Không thể VACUUM dinhso.db: {e}")

            # --- Copy payout_config.json (BẮT BUỘC để Cloud Train chạy đúng bảng Payout Offline) ---
            if os.path.exists("payout_config.json"):
                shutil.copy2("payout_config.json", os.path.join(staging_dir, "payout_config.json"))
                logger.info("✅ [PAYOUT GUARD] Đã copy payout_config.json vào staging.")

            # --- Copy config/ (evolution_engine.yaml & trade_champions.json cho Cloud Train) ---
            config_dest = os.path.join(staging_dir, "config")
            _safe_rmtree(config_dest)
            if os.path.exists("config"):
                shutil.copytree("config", config_dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
                logger.info("✅ [CONFIG GUARD] Đã copy config/ (evolution_engine.yaml) vào staging.")

            # --- Copy src/ (bỏ qua node_modules, frontend, __pycache__) ---
            src_dest = os.path.join(staging_dir, "src")
            _safe_rmtree(src_dest)
            if os.path.exists("src"):
                shutil.copytree("src", src_dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
                    'node_modules', 'frontend_app', '__pycache__', '__tests__', '__*__', '*.pyc', '*.db', '*.sqlite', '*.jsonl'
                ))

            # --- Copy cache/ (loại bỏ db_backups/*.bak, features cache, cemetery log & file tạm) ---
            cache_dest = os.path.join(staging_dir, "cache")
            _safe_rmtree(cache_dest)
            if os.path.exists("cache"):
                shutil.copytree("cache", cache_dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
                    'db_backups', '*.bak', '*.tmp', '*.pkl', '*.jsonl', '*.db', '*.sqlite',
                    'evolution_cemetery*', 'features', 'feature_matrix*', 'swarm_predictions*', 'swarm_subchampions*',
                    'rolling_gate_history'
                ))
                # Enforce <5MB cap for compact calibrated OOS summary parquet (Chặn file summary > 5MB)
                oos_summary_dest = os.path.join(cache_dest, "oos_audit_summary.parquet")
                if os.path.exists(oos_summary_dest):
                    summary_bytes = os.path.getsize(oos_summary_dest)
                    if summary_bytes >= 5 * 1024 * 1024:
                        os.remove(oos_summary_dest)
                        logger.warning(
                            f"⚠️ [PAYLOAD GUARD] Xóa cache/oos_audit_summary.parquet khỏi staging vì vượt ngưỡng 5MB ({summary_bytes / (1024*1024):.2f}MB)"
                        )

            # --- Copy docs/data/ (REQUIRED for Parquet files) ---
            docs_data_dest = os.path.join(staging_dir, "docs", "data")
            _safe_rmtree(docs_data_dest)
            if os.path.exists(os.path.join("docs", "data")):
                shutil.copytree(os.path.join("docs", "data"), docs_data_dest, dirs_exist_ok=True)

            # --- Copy models/ (GAP-9 FIX: Bỏ .jsonl, .db Optuna và folder con lớn để tránh upload gigabyte data) ---
            models_dest = os.path.join(staging_dir, "models")
            _safe_rmtree(models_dest)
            if os.path.exists("models"):
                shutil.copytree("models", models_dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns('*.db', '*.sqlite', '*.jsonl', 'cloud_artifacts', 'Model_bk', 'nhatot_9h'))

            # ============================================================
            # CLOUD TRAIN PAYLOAD GUARDRAIL — ĐỌC TRƯỚC KHI SỬA CODE NÀY
            # ============================================================
            # BUG ĐÃ TÁI PHÁT NHIỀU LẦN: Copy toàn bộ models_champion/ lên Cloud
            # khiến Payload > 2.5GB → Kaggle API từ chối (REJECTED / HTTP 408).
            #
            # NGUYÊN NHÂN: models_champion/ tích lũy file OOS Audit JSONL hàng trăm MB
            # cho mỗi Champion (do Optuna không xóa Champion cũ, chỉ thêm mới).
            #
            # QUY TẮC BẤT DI BẤT DỊCH (Không được vi phạm):
            #  1. TUYỆT ĐỐI KHÔNG copy *.jsonl (OOS Audit) lên Cloud — quá lớn (100–315MB/file)
            #  2. TUYỆT ĐỐI KHÔNG copy *.db vào models_champion_staging
            #  3. Chỉ copy *.json (threshold/gene) và *.joblib (model) cho Champion MỚI NHẤT
            #  4. Giới hạn cứng: Bất kỳ file nào > 50MB → BỎ QUA, log cảnh báo
            # ============================================================

            models_champion_dest = os.path.join(staging_dir, "models_champion")
            _safe_rmtree(models_champion_dest)
            os.makedirs(models_champion_dest, exist_ok=True)

            if os.path.exists("models_champion"):
                # Sử dụng constants cấp module: ALLOWED_EXTENSIONS, FORBIDDEN_EXTENSIONS, MAX_FILE_SIZE_BYTES
                copied_count = 0
                skipped_count = 0
                for fname in os.listdir("models_champion"):
                    src_path = os.path.join("models_champion", fname)
                    if not os.path.isfile(src_path):
                        continue

                    ext = os.path.splitext(fname)[1].lower()

                    # Rule 1: Bỏ qua extension bị cấm
                    if ext in FORBIDDEN_EXTENSIONS:
                        skipped_count += 1
                        continue

                    # Rule 2: Chỉ lấy extension được phép
                    if ext not in ALLOWED_EXTENSIONS:
                        skipped_count += 1
                        continue

                    # Rule 3: Hard cap 50MB — bất kỳ file nào vượt ngưỡng đều bị loại
                    file_size = os.path.getsize(src_path)
                    if file_size > MAX_FILE_SIZE_BYTES:
                        logger.warning(
                            f"⚠️ [PAYLOAD GUARD] Bỏ qua '{fname}' "
                            f"({file_size / 1024 / 1024:.1f}MB > 50MB limit). "
                            "Không được upload file lớn lên Cloud!"
                        )
                        skipped_count += 1
                        continue

                    shutil.copy2(src_path, os.path.join(models_champion_dest, fname))
                    copied_count += 1

                logger.info(
                    f"✅ [PAYLOAD GUARD] models_champion: "
                    f"copy {copied_count} files, bỏ qua {skipped_count} files "
                    f"(*.jsonl / *.db / file > 50MB)."
                )

            # --- Ghi metadata build_version.json với timestamp mới để ép SHA256 khác biệt ---
            with open(os.path.join(staging_dir, "build_version.json"), "w") as f:
                json.dump({"built_at": datetime.utcnow().isoformat()}, f, indent=2)

            # --- Nén thành ZIP tạm rồi kiểm tra toàn vẹn trước khi atomic swap ---
            logger.info("🗜️ Đang nén thành dinhso_core.zip (atomic)...")
            time.sleep(0.5)
            try:
                shutil.make_archive(tmp_zip_base, 'zip', staging_dir)
            except Exception as e:
                logger.error(f"❌ Lỗi khi nén ZIP (có thể do kẹt file lock): {e}")
                time.sleep(1.5)
                shutil.make_archive(tmp_zip_base, 'zip', staging_dir)

            required_paths = [
                req for req in (
                    "dinhso.db",
                    "payout_config.json",
                    "config/evolution_engine.yaml",
                    "src/strategy/trainers/base_stream_trainer.py",
                )
                if os.path.exists(req)
            ]
            _validate_packaged_zip(tmp_zip_path, required_paths)
            os.replace(tmp_zip_path, final_zip_path)

            # --- Dọn sạch export_dir, chỉ giữ ZIP + metadata + lock ---
            for item in os.listdir(EXPORT_DIR):
                if item not in ["dataset-metadata.json", "dinhso_core.zip", ".package.lock"]:
                    p = os.path.join(EXPORT_DIR, item)
                    if os.path.isdir(p):
                        _safe_rmtree(p)
                    else:
                        try:
                            os.chmod(p, stat.S_IWRITE)
                            os.remove(p)
                        except Exception:
                            pass

            logger.info(f"✅ Đóng gói & kiểm tra toàn vẹn xong: {EXPORT_DIR}/dinhso_core.zip")
            return EXPORT_DIR
        finally:
            if os.path.exists(tmp_zip_path):
                try:
                    os.remove(tmp_zip_path)
                except Exception:
                    pass
            _safe_rmtree(staging_dir)


# ============================================================
# BƯỚC 2: Submit Job lên CGH — DS chỉ bắn API, CGH tự lo Kaggle
# ============================================================
def _submit_job(project_name: str, n_trials: int, dataset_path: str, timeout_seconds: int = None, selected_models: list = None) -> dict:
    """
    Gửi lệnh huấn luyện lên Cloud GPU Hub API.
    Trả về dict đầy đủ: {job_id, master_job_id, shards, status}
    job_id = shard đầu tiên (backward-compat), shards = toàn bộ đội hình.
    """
    payload = {
        "project_name":       project_name,
        "template_id":        "xgboost_optuna_wfo_v1",
        "parameters": {
            "n_trials":       n_trials,
            "timeout_seconds": timeout_seconds,
            "selected_models": selected_models,
            "feature_mode":   "full"
        },
        "local_dataset_path": dataset_path,  # CGH đọc ZIP từ đường dẫn này (cùng máy)
        "webhook_url":        WEBHOOK_URL,
        "webhook_secret":     WEBHOOK_SECRET
    }
    headers = {"Authorization": f"Bearer {API_KEY}"}
    logger.info(f"🚀 Gửi Job lên Hub (template=xgboost_optuna_wfo_v1, n_trials={n_trials})...")
    try:
        resp = requests.post(
            f"{HUB_URL}/api/v1/jobs/submit",
            json=payload, headers=headers, timeout=30
        )
        resp.raise_for_status()
        resp_data  = resp.json()
        job_id     = resp_data.get("job_id")           # shard đầu tiên (backward-compat)
        shards     = resp_data.get("shards", [job_id]) # toàn bộ đội hình
        master_id  = resp_data.get("master_job_id", job_id)
        logger.info(f"✅ Gửi Hub thành công. Master: {master_id} | {len(shards)} shard(s): {shards}")
        return {"job_id": job_id, "shards": shards, "master_job_id": master_id}
    except requests.exceptions.RequestException as e:
        detail = e.response.text if hasattr(e, 'response') and e.response else str(e)
        logger.error(f"❌ Lỗi khi gửi job lên Hub: {detail}")
        raise


# ============================================================
# PUBLIC API — Hàm chính được gọi từ dinhso_engine.py
# ============================================================
def _sync_template_to_cgh(template_id: str = "xgboost_optuna_wfo_v1"):
    """
    Tự động copy notebook của DS vào thư mục registry/templates_pending của CGH.
    Để admin có thể review trước khi duyệt (Fix G21).
    """
    # Đường dẫn notebook của DS
    notebook_src = os.path.abspath("cloud_train_pipeline.ipynb")

    # Đường dẫn registry của CGH — tìm thư mục templates thực tế trong sibling dir
    cgh_base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "Cloud GPU Hub"))
    default_templates_dir = os.path.join(cgh_base, "registry", "templates")
    pending_templates_dir = os.path.join(cgh_base, "registry", "templates_pending")
    cgh_registry = os.getenv("CGH_PENDING_TEMPLATES_DIR") or (pending_templates_dir if os.path.isdir(pending_templates_dir) else default_templates_dir)
    template_dest = os.path.join(cgh_registry, f"{template_id}.ipynb")

    if not os.path.exists(notebook_src):
        logger.warning(f"⚠️ Không tìm thấy notebook {notebook_src}. Bỏ qua bước sync template.")
        return

    if not os.path.isdir(cgh_registry):
        logger.warning(f"⚠️ Thư mục CGH registry_pending không tìm thấy: {cgh_registry}")
        logger.warning("   → Nếu CGH ở máy khác, hãy set biến môi trường CGH_PENDING_TEMPLATES_DIR.")
        return

    try:
        shutil.copy2(notebook_src, template_dest)
        logger.info(f"📋 Notebook đã vào hàng chờ review tại {template_dest}. Chạy `cgh admin approve-template {template_id}` để kích hoạt.")
    except Exception as e:
        logger.warning(f"⚠️ Không thể sync template sang CGH: {e}")


# STAGE 1: 20 Base Stream Models được phân bổ cân bằng tải (Compute-Balanced Sharding) cho 5 Shards/Accounts:
# Mỗi Shard nhận 1 Đội hình Hỗn Hợp (1 Siêu Nặng/Nặng + 1 Vừa + 2 Nhẹ) để cân bằng thời gian train ~7-8 giờ (25ks - 28ks)
STAGE1_BASE_MODELS = [
    # Shard 1 (Acc 1 - totnha): Tải = 4.0 + 1.8 + 2.5 + 0.6 = 8.9 điểm
    'm2_match3',        # Siêu Nặng: M2 3 Center_Digit Combo 27 giải (4.0)
    'm2_combo2',        # Vừa: M2 Combo 2 (1.8) - Core Champion
    'm2_combo3',        # Nặng: M2 Combo 3 (2.5)
    'm2_top2',          # Siêu Nhẹ: M2 Top giải ĐB (0.6)

    # Shard 2 (Acc 2): Tải = 4.0 + 1.8 + 2.5 + 0.6 = 8.9 điểm
    'm1_match3',        # Siêu Nặng: M1 3 Center_Digit Combo 27 giải (4.0)
    'm1_combo2',        # Vừa: M1 Combo 2 (1.8)
    'm1_combo3',        # Nặng: M1 Combo 3 (2.5)
    'm1_top2',          # Siêu Nhẹ: M1 Top giải ĐB (0.6)

    # Shard 3 (Acc 3): Tải = 4.0 + 1.8 + 2.5 + 0.6 = 8.9 điểm
    'm3_match3',        # Siêu Nặng: M3 3 Center_Digit Combo 27 giải (4.0)
    'm3_combo2',        # Vừa: M3 Combo 2 (1.8)
    'm3_combo3',        # Nặng: M3 Combo 3 (2.5)
    'm3_top2',          # Siêu Nhẹ: M3 Top giải ĐB (0.6)

    # Shard 4 (Acc 4): Tải = 2.5 + 1.2 + 1.2 = 4.9 điểm (m3_center_match3 hoãn sang R3)
    'm1_top3',          # Nặng: M1 3 Center_Digit Top (2.5)
    'm1_match2',        # Nhẹ: M1 Combo 2 số (1.2)
    'm2_match2',        # Nhẹ: M2 Combo 2 số (1.2)

    # Shard 5 (Acc 5): Tải = 2.5 + 2.5 + 1.2 = 6.2 điểm (m3_center_top3 hoãn sang R3)
    'm2_top3',          # Nặng: M2 3 Center_Digit Top (2.5)
    'm3_top3',          # Nặng: M3 3 Center_Digit Top (2.5)
    'm3_match2'         # Nhẹ: M3 Combo 2 số (1.2)
]

# STAGE 2: Meta-Models & Swarm Consensus
STAGE2_META_MODELS = [
    'm8_consensus',
    'a_allocator',
]

DEFAULT_CLOUD_MODELS = [
    "m1_match2",
    "m2_match2",
    "m3_match2",
]


# ============================================================
# PUBLIC API — Hàm chính được gọi từ dinhso_engine.py
# ============================================================
def submit_ml_job(notebook_path: str = None, n_trials: int = 500, project_name: str = "Dinh_SO", timeout_seconds: int = None, selected_models: list = None) -> dict:
    """
    Luồng đầy đủ của DS (3 bước, không liên quan Kaggle):
      1. Sync notebook mới nhất vào CGH registry/templates/ (tự động)
      2. Đóng gói DB + Code + Cache thành dinhso_core.zip
      3. Bắn API sang CGH kèm đường dẫn ZIP → CGH tự lo phần còn lại
    notebook_path không còn dùng (giữ để tương thích chữ ký hàm cũ).
    Trả về dict: {"job_id", "shards": [...], "master_job_id"} để engine lưu toàn bộ đội hình.
    """
    if selected_models is not None and len(selected_models) == 0:
        raise ValueError("Chưa chọn model nào cho Cloud Train")
    if selected_models is None:
        selected_models = DEFAULT_CLOUD_MODELS.copy()
        logger.info(f"🎯 Sử dụng danh sách Cloud Train mặc định: {selected_models}")

    logger.info(f"🚀 Kích hoạt Cloud Train cho dự án {project_name} (n_trials={n_trials}, total_models={len(selected_models)})")

    # Bước 1: Tự động cập nhật notebook mới nhất vào CGH template registry
    _sync_template_to_cgh("xgboost_optuna_wfo_v1")
    # Bước 2: Đóng gói dữ liệu
    export_folder = _package_dataset()
    # Bước 3: Bắn lệnh sang CGH, trả về dict đầy đủ (Shard-aware)
    return _submit_job(project_name, n_trials, export_folder, timeout_seconds, selected_models)



# ============================================================
# [GAP 4] Download + Auto-Promote Artifact từ Hub
# ============================================================
CLOUD_STATE_FILE = "cloud_job_state.json"
_PROCESSED_JOBS = set()  # Fix G30: Idempotency in-memory
_state_file_lock = threading.Lock()


def _cloud_audit_run_id(job_id: str) -> str:
    """Run ID per-shard: dễ đọc nhưng hash toàn bộ Hub job_id để tránh collision."""
    if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", job_id):
        raise ValueError("Cloud job_id không hợp lệ")
    return f"cloud_{job_id[:20]}_{hashlib.sha256(job_id.encode('utf-8')).hexdigest()[:16]}"


def _resolve_cloud_job_mode(job_id: str) -> str:
    """Mode của đúng shard đã snapshot lúc dispatch; legacy/không rõ -> Review."""
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    state = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE).load_state()
    intent = state.get("active_intent") or {}
    shards = intent.get("shards") or {}
    mode = (intent.get("payload") or {}).get("promotion_mode")
    return mode if job_id in shards and mode in ("auto", "review") else "review"

def _atomic_write_cloud_state(filepath: str, data: dict):
    """Ghi atomic file json thông qua temporary file và os.replace để chống corrupt dữ liệu."""
    tmp_path = f"{filepath}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, filepath)

def _is_job_already_processed(job_id: str) -> bool:
    """Kiểm tra job đã được xử lý chưa từ RAM hoặc cloud_job_state.json"""
    if job_id in _PROCESSED_JOBS:
        return True
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    data = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE).load_state()
    return job_id in set(data.get("processed_jobs", []))

def _record_processed_job(job_id: str, outcome: str = "AUDIT_QUEUED"):
    """Marker chỉ có hiệu lực sau khi đã persist cùng outcome dưới dispatch lock."""
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
    with coord.lock:
        data = coord.load_state()
        data["processed_jobs"] = sorted(set(data.get("processed_jobs", [])) | {job_id})
        data.setdefault("processed_outcomes", {})[job_id] = outcome
        coord.save_state(data)
    _PROCESSED_JOBS.add(job_id)

def _unrecord_processed_job(job_id: str):
    """Xóa job khỏi danh sách processed khi download thất bại để cho phép thử lại"""
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    coord = CloudDispatchCoordinator(state_file=CLOUD_STATE_FILE)
    with coord.lock:
        if os.path.exists(CLOUD_STATE_FILE):
            data = coord.load_state()
            if job_id in data.get("processed_jobs", []):
                data["processed_jobs"] = sorted(set(data["processed_jobs"]) - {job_id})
                data.setdefault("processed_outcomes", {}).pop(job_id, None)
                # Explicit removal bypasses save_state's preservation/union policy.
                _atomic_write_cloud_state(CLOUD_STATE_FILE, data)
    _PROCESSED_JOBS.discard(job_id)

def _extract_verified_artifact(archive: zipfile.ZipFile, destination) -> None:
    """Validate the whole ZIP before writing any member into an isolated directory."""
    root = os.path.abspath(os.fspath(destination))
    seen = set()
    total_size = 0
    members = archive.infolist()
    if len(members) > 10000:
        raise ValueError("Artifact ZIP has too many members")
    for info in members:
        name = info.filename.replace("\\", "/")
        parts = name.rstrip("/").split("/")
        if (not name or name.startswith("/") or ":" in name
                or any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts)
                or stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK):
            raise ValueError(f"Unsafe artifact ZIP member: {info.filename!r}")
        target = os.path.abspath(os.path.join(root, *parts))
        if os.path.commonpath((root, target)) != root:
            raise ValueError(f"Artifact ZIP member escapes destination: {info.filename!r}")
        key = name.rstrip("/").casefold()
        if key in seen:
            raise ValueError(f"Duplicate artifact ZIP member: {info.filename!r}")
        seen.add(key)
        total_size += info.file_size
        if total_size > 4 * 1024 * 1024 * 1024:
            raise ValueError("Artifact ZIP uncompressed size exceeds 4 GiB")
    corrupt = archive.testzip()
    if corrupt is not None:
        raise ValueError(f"Corrupt artifact ZIP member: {corrupt}")
    os.makedirs(root, exist_ok=False)
    for info in members:
        name = info.filename.replace("\\", "/")
        target = os.path.join(root, *name.rstrip("/").split("/"))
        if info.is_dir():
            os.makedirs(target, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as src, open(target, "xb") as dst:
                shutil.copyfileobj(src, dst)


def _copy_candidate_staging_file(source, target, lock_file) -> None:
    """Never overwrite a different candidate bundle from another Cloud shard."""
    source, target = os.fspath(source), os.fspath(target)
    with FileLock(os.fspath(lock_file), timeout=10):
        if os.path.lexists(target):
            if os.path.islink(target) or not os.path.isfile(target):
                raise ValueError(f"Unsafe staging target collision: {target}")
            def digest(path):
                sha = hashlib.sha256()
                with open(path, "rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        sha.update(chunk)
                return sha.digest()
            if digest(source) != digest(target):
                raise ValueError(f"Candidate staging collision: {target}")
            return
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        temp_target = f"{target}.{uuid.uuid4().hex}.tmp"
        try:
            shutil.copy2(source, temp_target)
            os.replace(temp_target, target)
        finally:
            if os.path.exists(temp_target):
                os.remove(temp_target)


BUNDLE_SIDECAR_SUFFIXES = (
    "_macro_only.json",
    "_encode_maps.json",
    "_threshold.json",
    "_preprocessing.json",
    "_activation.json",
    "_audit.json",
    "_oos_audit.jsonl",
    "_calibration.json",
    "_equity_curve.json",
    "_xai_importance.json",
    "_equity_curve.png",
    "_xai_importance.png",
    "_pca_encoder.pkl",
    "_regime_scaler.pkl",
    "_element_router.joblib",
    "_element_router.pkl",
    "_regime_codebook.joblib",
)
MODEL_WEIGHT_EXTS = (".joblib", ".ubj", ".json", ".pkl")


def collect_candidate_prefixes(directory: str) -> dict:
    prefixes = {}
    NON_CANDIDATE_NAMES = {
        "swarm_correlation_matrix.json", "antisniper_state.json", "cache_registry.json",
        "cio_confidence_thresholds.json", "dataset-metadata.json", "holdout_results.json",
        "kaggle.json", "kernel-metadata.json", "model_registry.json", "odds.json",
        "onnx_export_status.json", "package-lock.json", "partition_manifest.json",
        "system_state.json", "today_confidence_status.json", "access_token",
        "build_version.json", "dinhso.json", "dinhso_core.json", "dinhso_runtime.json",
        "latest_champion_marker.json", "a_allocator_latest.json",
        "payout_config.json", "trade_champions.json", "autotrain_config.json",
        "cloud_job_state.json", "heal_state.json", "telegram_config.json",
        "b1_regime_state.json", "b3_circuit_breaker_state.json", "top2_sniper_drift_report.json",
    }
    NON_MODEL_DIRS = {
        ".kaggle", "dataset_meta_wrapper", "src", "config", "cache", "docs", "__pycache__"
    }
    for root, dirs, files in os.walk(directory):
        # Bỏ qua thư mục mã nguồn/cấu hình/cache không chứa model candidates (Skip non-model dirs)
        dirs[:] = [d for d in dirs if d not in NON_MODEL_DIRS]
        for fname in files:
            if (
                "artifact" in fname.lower()
                or fname.endswith(('.db', '.sqlite', '.log', '.txt'))
                or fname in ("kernel-metadata.json", "dataset-metadata.json")
                or fname.endswith("-metadata.json")
                or fname in NON_CANDIDATE_NAMES
                or fname.startswith(("benchmark_", "baseline_audit_", "post_fix_audit_", "a_allocator_1", "a_allocator_20"))
            ):
                continue
            if fname.endswith(('.json', '.ubj', '.pkl', '.joblib', '.jsonl', '.png')):
                base = fname
                matched_sidecar = False
                for suffix in BUNDLE_SIDECAR_SUFFIXES:
                    if base.endswith(suffix):
                        base = base[:-len(suffix)]
                        matched_sidecar = True
                        break
                if not matched_sidecar:
                    for ext in MODEL_WEIGHT_EXTS:
                        if base.endswith(ext):
                            base = base[:-len(ext)]
                            break
                prefixes.setdefault(base, []).append(os.path.join(root, fname))
    return prefixes


def select_primary_weight_file(base: str, file_paths: list) -> str:
    # BUG-P1 FIX: Prefer primary weight files (.joblib -> .ubj -> .json -> non-sidecar .pkl)
    for ext in (".joblib", ".ubj", ".json", ".pkl"):
        for p in file_paths:
            if os.path.basename(p) == f"{base}{ext}":
                return p
    return None


class CloudGpuHubClient:
    """Client for Cloud GPU Hub operations."""
    @staticmethod
    def _collect_candidate_prefixes(directory: str) -> dict:
        return collect_candidate_prefixes(directory)

    @staticmethod
    def _select_primary_weight_file(base: str, file_paths: list) -> str:
        return select_primary_weight_file(base, file_paths)


def download_and_promote(job_id: str) -> str:
    """
    Tải artifact ZIP từ Hub về, giải nén, phục hồi genetic memory,
    bóc tách candidate vào models_staging/ an toàn (AC-13).
    Bảo vệ bằng FileLock liên tiến trình và chỉ ghi processed_jobs sau khi thành công.
    """
    champ_hash = _cloud_audit_run_id(job_id)
    claim_lock_file = os.path.join("cache", f"claim_job_{job_id}.lock")
    os.makedirs("cache", exist_ok=True)
    claim_lock = FileLock(claim_lock_file, timeout=5.0)

    with claim_lock:
        if _is_job_already_processed(job_id):
            logger.info(f"Job {job_id} đã xử lý rồi, bỏ qua.")
            with open(CLOUD_STATE_FILE, "r", encoding="utf-8") as f:
                outcome = json.load(f).get("processed_outcomes", {}).get(job_id, "AUDIT_QUEUED")
            return os.path.join(ARTIFACT_DIR, job_id) if outcome == "AUDIT_QUEUED" else ""

        headers = {"Authorization": f"Bearer {API_KEY}"}
        url = f"{HUB_URL}/api/v1/jobs/{job_id}/download-artifact"

        logger.info(f"📥 Đang tải Artifact cho job {job_id}...")
        artifact_job_dir = os.path.join(ARTIFACT_DIR, job_id)
        os.makedirs(artifact_job_dir, exist_ok=True)
        zip_path = os.path.join(artifact_job_dir, f"artifact_{uuid.uuid4().hex}.zip")
        artifact_extract_dir = os.path.join(
            artifact_job_dir, f"unpacked_{uuid.uuid4().hex}"
        )

        try:
            resp = requests.get(url, headers=headers, timeout=120, stream=True)
            resp.raise_for_status()

            # Lưu stream vào ZIP
            with open(zip_path, 'wb') as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)

            logger.info("📂 Đang giải nén artifact...")
            with zipfile.ZipFile(zip_path, 'r') as zf:
                _extract_verified_artifact(zf, artifact_extract_dir)
        except Exception as dl_err:
            detail = dl_err.response.text if hasattr(dl_err, 'response') and dl_err.response else str(dl_err)
            logger.error(f"❌ Lỗi tải/giải nén Artifact cho job {job_id}: {detail}")
            _unrecord_processed_job(job_id)
            shutil.rmtree(artifact_job_dir, ignore_errors=True)
            raise

        try:
            # Phục hồi Genetic Memory (Optuna DB và Cemetery)
            models_dir = os.path.join("models", "cloud_jobs", job_id)
            cache_dir = os.path.join("cache", "cloud_jobs", job_id)
            os.makedirs(models_dir, exist_ok=True)
            os.makedirs(cache_dir, exist_ok=True)
            
            job_optuna_dbs = []
            for root, _, files in os.walk(artifact_extract_dir):
                for fname in files:
                    src = os.path.join(root, fname)

                    # 1. Phục hồi DB Optuna
                    if fname.startswith("optuna_") and fname.endswith(".db"):
                        dst = os.path.join(models_dir, fname)
                        _copy_candidate_staging_file(
                            src, dst, os.path.join("cache", "cloud_candidate_staging.lock")
                        )
                        job_optuna_dbs.append(fname)
                        logger.info(f"🧬 Đã phục hồi Genetic Memory (Optuna DB): {fname}")

                    # 2. Phục hồi Cemetery (Gene tử hình)
                    elif fname == "evolution_cemetery.jsonl":
                        dst = os.path.join(cache_dir, fname)
                        # Preserve job-scoped memory; never append twice on retry.
                        _copy_candidate_staging_file(
                            src, dst, os.path.join("cache", "cloud_candidate_staging.lock")
                        )
                        logger.info(f"⚰️ Đã phục hồi Nghĩa trang Gene: {fname}")

            # Tự động gọi CandidateHarvester để bóc tách Top trials từ Optuna DBs sang models_staging/
            try:
                from src.mlops.candidate_harvester import CandidateHarvester
                job_staging_dir = os.path.join(
                    artifact_job_dir, f"harvest_{uuid.uuid4().hex}"
                )
                harvester = CandidateHarvester(
                    staging_dir=job_staging_dir,
                    weight_source_dir=artifact_extract_dir,
                )
                if job_optuna_dbs:
                    harvested = harvester.harvest_from_job_dbs(job_optuna_dbs, models_dir=models_dir, top_n=3)
                else:
                    harvested = []
                    logger.info("Artifact has no job Optuna DB; skip global DB harvest")
                logger.info(f"🌾 [CandidateHarvester] Đã bóc tách tự động {len(harvested)} candidates vào models_staging/ (job scope)")
            except Exception as e:
                logger.exception("CandidateHarvester failed for job %s; keep job retryable", job_id)
                raise

            # Promote / Staging: Copy Candidate models vào models_staging/ và models_champion/
            from src.quality_gate import evaluate_champion_candidate

            staging_dir = "models_staging"
            champion_dir = "models_champion"
            os.makedirs(staging_dir, exist_ok=True)
            os.makedirs(champion_dir, exist_ok=True)
            promoted_count = 0
            staged_count = 0

            # Policy đã snapshot từ Frontend/Scheduler cho đúng job trước khi submit Hub.
            pipe_mode = _resolve_cloud_job_mode(job_id)
            auto_promote = (pipe_mode == "auto")

            # R1-OPS-01 FIX: Đọc latest_champion_marker.json để chỉ ingest đúng candidate mới sinh,
            # không kéo ngược champion cũ trong artifact_extract_dir/models_champion/ gây collision.
            marker_data = None
            marker_path = os.path.join(artifact_extract_dir, "latest_champion_marker.json")
            if not os.path.exists(marker_path):
                for _mr, _, _mfs in os.walk(artifact_extract_dir):
                    if "latest_champion_marker.json" in _mfs:
                        marker_path = os.path.join(_mr, "latest_champion_marker.json")
                        break
            if os.path.exists(marker_path):
                try:
                    with open(marker_path, "r", encoding="utf-8") as _mf:
                        marker_data = json.load(_mf)
                except Exception as _me:
                    logger.warning(f"⚠️ Không đọc được latest_champion_marker.json: {_me}")

            harvested_prefixes = collect_candidate_prefixes(job_staging_dir) if os.path.exists(job_staging_dir) else {}
            allowed_extract_bases = None
            if isinstance(marker_data, dict):
                marker_status = str(marker_data.get("status", "")).strip().upper()
                if marker_status == "NO_CANDIDATE" and not harvested_prefixes:
                    logger.info(f"ℹ️ [CLOUD-NO-CHAMP] Job {job_id} hoàn tất với status=NO_CANDIDATE — bỏ qua staging legacy.")
                    _record_processed_job(job_id, "NO_CANDIDATE")
                    return ""
                allowed_extract_bases = set()
                for _cf in marker_data.get("champion_files", []) or []:
                    _cf_base = os.path.basename(str(_cf).replace("\\", "/"))
                    if _cf_base.endswith("_threshold.json"):
                        allowed_extract_bases.add(_cf_base[:-len("_threshold.json")])
                    elif _cf_base:
                        allowed_extract_bases.add(os.path.splitext(_cf_base)[0])

            # Gom nhóm theo prefix — chỉ thu nhận candidate mới sinh & deduplicate theo basename
            prefixes = {}
            seen_names_per_base = {}
            extract_prefixes = collect_candidate_prefixes(artifact_extract_dir) if os.path.exists(artifact_extract_dir) else {}
            for _src_idx, d_prefixes in enumerate((harvested_prefixes, extract_prefixes)):
                for base_k, paths in d_prefixes.items():
                    if _src_idx == 1 and allowed_extract_bases is not None and base_k not in allowed_extract_bases:
                        continue
                    bucket = prefixes.setdefault(base_k, [])
                    seen_fnames = seen_names_per_base.setdefault(base_k, set())
                    ordered_paths = sorted(
                        paths,
                        key=lambda p: (0 if os.path.dirname(p) == artifact_extract_dir else 1, len(p)),
                    )
                    for p in ordered_paths:
                        bn = os.path.basename(p)
                        if bn not in seen_fnames:
                            seen_fnames.add(bn)
                            bucket.append(p)

            staged_candidate_bases = []
            for base, file_paths in prefixes.items():
                # Tìm file model chính để chạy Quality Gate
                main_model = select_primary_weight_file(base, file_paths)
                if not main_model:
                    logger.warning(f"⚠️ Không tìm thấy file model chính cho {base}")
                    continue

                # 1. Luôn lưu toàn bộ bundle vào models_staging/ để lưu trữ & thẩm định
                for src in file_paths:
                    s_dst = os.path.join(staging_dir, os.path.basename(src))
                    _copy_candidate_staging_file(
                        src, s_dst, os.path.join("cache", "cloud_candidate_staging.lock")
                    )
                staged_count += 1
                staged_candidate_bases.append(base)
                logger.info(f"📥 [STAGING] Đã lưu candidate {base} vào models_staging/ ({len(file_paths)} files)")

                # 2. Đánh giá Quality Gate ban đầu cho việc đưa vào Staging
                verdict = evaluate_champion_candidate(main_model, champion_dir=champion_dir)
                if not verdict.passed:
                    logger.warning(f"🚫 Model {base} từ job {job_id} KHÔNG qua Quality Gate: {verdict.reason}")
                    continue

                # T2.3 / F9 / AC-05 FIX: KHÔNG copy vào models_champion/ và KHÔNG chạy hook tại đây.
                # Toàn bộ candidate phải trải qua Stage 3 (Reality Gap 90d) & Stage 4 (Kiểm toán 8 chỉ số)
                # trước khi được PromotionService xem xét thăng hạng.
                logger.info(
                    f"📥 [STAGING-READY] Candidate {base} đã nạp vào Staging an toàn. "
                    f"Chờ kiểm định Reality Gap 90d & Financial Audit (auto_promote={auto_promote})."
                )

            if staged_count > 0:
                logger.info(f"🎉 Đã tiếp nhận {staged_count} model(s) từ Cloud vào models_staging/ an toàn.")
            else:
                logger.warning("⚠️ Không tìm thấy model nào trong artifact ZIP.")

            # --- SPRINT 50: Tự động cập nhật kho Swarm Sub-Champions từ các DBs mới kéo về ---
            try:
                from src.strategy.swarm_subchampion_extractor import SwarmSubchampionExtractor
                logger.info("🧬 [SWARM SUB-CHAMPIONS] Đang cập nhật registry 500 Elite Agents...")
                extractor = SwarmSubchampionExtractor()
                swarm_summary = extractor.extract_and_save()
                logger.info(f"✅ [SWARM SUB-CHAMPIONS] Đã trích xuất {swarm_summary.get('total_agents', 0)} Sub-Champions vào registry.")
            except Exception as e:
                logger.warning(f"⚠️ Không thể trích xuất Swarm Sub-Champions tự động: {e}")

            # --- CLOSED-LOOP MLOPS (GAP 1 / T2.3 FIX): Kích hoạt Autonomous Pipeline thẩm định chính quy (Stage 3-8) ---
            # mode='auto' nếu auto_promote=True (thăng hạng sau khi PASS 8 chặng),
            # mode='review' nếu auto_promote=False (chỉ thẩm định & chờ duyệt trên UI)
            if staged_count > 0:
                try:
                    import threading
                    from src.mlops.autonomous_pipeline import autonomous_orchestrator
                    from src.mlops.autonomous_queue import enqueue_autonomous_job
                    clean_job_tag = re.sub(r'[^a-zA-Z0-9_]', '_', job_id)[:16]

                    # Enqueue vào Persistent FIFO Queue (AC-13 / Gap 1) chống mất lượt giữa 5 shards (kèm candidate_ids)
                    enqueue_autonomous_job(
                        job_id=job_id,
                        mode=pipe_mode,
                        champion_hash=champ_hash,
                        candidate_ids=staged_candidate_bases
                    )
                except Exception:
                    logger.exception("Không thể persist audit queue cho Cloud job %s", job_id)
                    raise
                try:
                    threading.Thread(
                        target=autonomous_orchestrator.run_autonomous_cycle,
                        kwargs={
                            "mode": pipe_mode,
                            "champion_hash": champ_hash,
                            "job_id": job_id,
                            "candidate_ids": staged_candidate_bases
                        },
                        daemon=True,
                        name=f"auto-pipe-{clean_job_tag}"
                    ).start()
                    logger.info(f"🚀 [CLOSED-LOOP] Đã đưa vào hàng đợi và kích hoạt Autonomous Pipeline ({pipe_mode}) cho job {job_id} (candidates={staged_candidate_bases})")
                except Exception as th_err:
                    logger.warning(f"Audit job đã ở queue; worker định kỳ sẽ xử lý: {th_err}")

            # CHỈ ĐÁNH DẤU PROCESSED KHI TẤT CẢ GIAI ĐOẠN TẢI, GIẢI NÉN VÀ STAGING ĐÃ THÀNH CÔNG (AC-13)
            _record_processed_job(job_id, "AUDIT_QUEUED" if staged_count else "NO_CANDIDATE")
            return artifact_job_dir if staged_count else ""

        except Exception as stage_err:
            logger.error(f"❌ Lỗi xử lý/staging Artifact cho job {job_id}: {stage_err}")
            _unrecord_processed_job(job_id)
            raise


# Backward compat & Architecture contract
download_artifact = download_and_promote

def download_best_model(job_id: str, save_dir: str = "models/") -> str:
    return download_and_promote(job_id)
