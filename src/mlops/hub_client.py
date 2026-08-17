import os
import shutil
import sqlite3
import zipfile
import requests
import logging
import time
import json
from datetime import datetime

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
WEBHOOK_URL    = os.getenv("CGH_WEBHOOK_URL",     "http://127.0.0.1:8000/api/dinhso/training-callback")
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
# BƯỚC 1: Đóng gói dữ liệu thành ZIP (Trách nhiệm duy nhất của DS)
# ============================================================
def _package_dataset() -> str:
    """
    Đóng gói dinhso.db + src/ + cache/ thành dinhso_core.zip.
    Trả về đường dẫn thư mục export_to_kaggle/ chứa file ZIP.
    CGH sẽ đọc ZIP này từ local_dataset_path rồi TỰ sync lên Kaggle.
    """
    os.makedirs(EXPORT_DIR, exist_ok=True)
    os.makedirs(STAGING_DIR, exist_ok=True)
    logger.info("📦 Đang đóng gói dữ liệu OFFLINE ra staging...")

    # --- Copy và VACUUM dinhso.db ---
    if os.path.exists("dinhso.db"):
        dest_db = os.path.join(STAGING_DIR, "dinhso.db")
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

    # --- Copy src/ (bỏ qua node_modules, frontend, __pycache__) ---
    src_dest = os.path.join(STAGING_DIR, "src")
    if os.path.exists(src_dest):
        shutil.rmtree(src_dest, ignore_errors=True)
    if os.path.exists("src"):
        shutil.copytree("src", src_dest, ignore=shutil.ignore_patterns(
            'node_modules', 'frontend_app', '__pycache__', '__tests__', '__*__', '*.pyc'
        ))

    # --- Copy cache/ (GAP-1 & SPRINT-50 FIX: Ignore stale parquet and swarm cache) ---
    cache_dest = os.path.join(STAGING_DIR, "cache")
    if os.path.exists(cache_dest):
        shutil.rmtree(cache_dest, ignore_errors=True)
    if os.path.exists("cache"):
        shutil.copytree("cache", cache_dest, ignore=shutil.ignore_patterns(
            '*.parquet', '*.pkl', 'features', 'feature_matrix*', 'swarm_predictions*', 'swarm_subchampions*'
        ))

    # --- Copy docs/data/ (REQUIRED for Parquet files) ---
    docs_data_dest = os.path.join(STAGING_DIR, "docs", "data")
    if os.path.exists(docs_data_dest):
        shutil.rmtree(docs_data_dest, ignore_errors=True)
    if os.path.exists(os.path.join("docs", "data")):
        shutil.copytree(os.path.join("docs", "data"), docs_data_dest)

    # --- Copy models/ (GAP-9 FIX: Bỏ .json và .db Optuna để tránh upload gigabyte data) ---
    models_dest = os.path.join(STAGING_DIR, "models")
    if os.path.exists(models_dest):
        shutil.rmtree(models_dest, ignore_errors=True)
    if os.path.exists("models"):
        shutil.copytree("models", models_dest, ignore=shutil.ignore_patterns('*.db', '*.sqlite', 'cloud_artifacts', 'Model_bk'))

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
    MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50MB hard limit per file

    models_champion_dest = os.path.join(STAGING_DIR, "models_champion")
    if os.path.exists(models_champion_dest):
        shutil.rmtree(models_champion_dest, ignore_errors=True)
    os.makedirs(models_champion_dest, exist_ok=True)

    if os.path.exists("models_champion"):
        # Chỉ lấy các extension hợp lệ — TUYỆT ĐỐI KHÔNG lấy .jsonl và .db
        ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}
        FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}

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
    with open(os.path.join(STAGING_DIR, "build_version.json"), "w") as f:
        json.dump({"built_at": datetime.utcnow().isoformat()}, f, indent=2)

    # --- Nén thành ZIP ---
    logger.info("🗜️ Đang nén thành dinhso_core.zip...")
    # Add a small delay to allow Windows Defender / background indexers to release locks on newly copied files
    time.sleep(1)
    
    zip_base = os.path.join(EXPORT_DIR, "dinhso_core")
    try:
        shutil.make_archive(zip_base, 'zip', STAGING_DIR)
    except Exception as e:
        logger.error(f"❌ Lỗi khi nén ZIP (có thể do kẹt file lock): {e}")
        # Thử lại lần 2
        time.sleep(2)
        shutil.make_archive(zip_base, 'zip', STAGING_DIR)

    # --- Dọn sạch export_dir, chỉ giữ ZIP + metadata ---
    for item in os.listdir(EXPORT_DIR):
        if item not in ["dataset-metadata.json", "dinhso_core.zip"]:
            p = os.path.join(EXPORT_DIR, item)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

    shutil.rmtree(STAGING_DIR, ignore_errors=True)
    logger.info(f"✅ Đóng gói xong: {EXPORT_DIR}/dinhso_core.zip")
    return EXPORT_DIR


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

    # Đường dẫn registry của CGH — đọc từ env nếu CGH ở thư mục khác
    cgh_registry = os.getenv(
        "CGH_PENDING_TEMPLATES_DIR",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..",
                                     "Cloud GPU Hub", "registry", "templates_pending"))
    )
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


# STAGE 1: 20 Base Stream Models độc lập hoàn toàn, chia đều 5 Shards cho 5 Accounts:
# Shard 1 (Acc 1): M2 VLTK & Personal Alpha (mỏ vàng 1)
# Shard 2 (Acc 2): M1 Macro & Pair Alpha
# Shard 3 (Acc 3): M3 Autoregressive Feedback
# Shard 4 (Acc 4): 3-Digit Top & Match Part 1 (Streak 250d)
# Shard 5 (Acc 5): 3-Digit Match & Center Part 2 (Streak 250d)
# Lưu ý: M8_consensus và A_allocator là Stage 2 Meta-Layer (chạy sau khi tải base models về)
STAGE1_BASE_MODELS = [
    # Shard 1 (Acc 1): M2 2-digit & Combo (4 models)
    'm2_combo2', 'm2_combo3', 'm2_match2', 'm2_top2',
    # Shard 2 (Acc 2): M1 2-digit & Combo (4 models)
    'm1_combo2', 'm1_combo3', 'm1_match2', 'm1_top2',
    # Shard 3 (Acc 3): M3 2-digit & Combo (4 models)
    'm3_combo2', 'm3_combo3', 'm3_match2', 'm3_top2',
    # Shard 4 (Acc 4): 3-digit Top & Match (4 models)
    'm1_top3', 'm2_top3', 'm3_top3', 'm1_match3',
    # Shard 5 (Acc 5): 3-digit Match & Center (4 models)
    'm2_match3', 'm3_match3', 'm3_center_top3', 'm3_center_match3'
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
    if not selected_models:
        selected_models = STAGE1_BASE_MODELS.copy()
        logger.info(f"🎯 Tự động chia bài Stage 1 Swarm 20 Base Models cho 5 Accounts: {selected_models}")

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
_PROCESSED_JOBS = set()  # Fix G30: Idempotency

def download_and_promote(job_id: str) -> str:
    """
    Tải artifact ZIP từ Hub về, giải nén, tự động copy
    các file model Champion (.json/.ubj) vào models_champion/.
    """
    if job_id in _PROCESSED_JOBS:
        logger.info(f"Job {job_id} đã xử lý rồi, bỏ qua.")
        return ""
    _PROCESSED_JOBS.add(job_id)

    headers = {"Authorization": f"Bearer {API_KEY}"}
    url = f"{HUB_URL}/api/v1/jobs/{job_id}/download-artifact"

    logger.info(f"📥 Đang tải Artifact cho job {job_id}...")
    try:
        resp = requests.get(url, headers=headers, timeout=120, stream=True)
        resp.raise_for_status()
    except requests.exceptions.RequestException as e:
        detail = e.response.text if hasattr(e, 'response') and e.response else str(e)
        logger.error(f"❌ Lỗi tải Artifact từ Hub: {detail}")
        _PROCESSED_JOBS.remove(job_id) # Cho phép thử lại
        raise

    # Lưu và giải nén ZIP
    artifact_job_dir = os.path.join(ARTIFACT_DIR, job_id)
    os.makedirs(artifact_job_dir, exist_ok=True)
    zip_path = os.path.join(artifact_job_dir, "artifact.zip")
    with open(zip_path, 'wb') as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)

    logger.info("📂 Đang giải nén artifact...")
    with zipfile.ZipFile(zip_path, 'r') as zf:
        zf.extractall(artifact_job_dir)

    # Phục hồi Genetic Memory (Optuna DB và Cemetery)
    models_dir = "models"
    cache_dir = "cache"
    os.makedirs(models_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    
    for root, _, files in os.walk(artifact_job_dir):
        for fname in files:
            src = os.path.join(root, fname)
            
            # 1. Phục hồi DB Optuna
            if fname.startswith("optuna_") and fname.endswith(".db"):
                dst = os.path.join(models_dir, fname)
                shutil.copy2(src, dst)
                logger.info(f"🧬 Đã phục hồi Genetic Memory (Optuna DB): {fname}")
                
            # 2. Phục hồi Cemetery (Gene tử hình)
            elif fname == "evolution_cemetery.jsonl":
                dst = os.path.join(cache_dir, fname)
                # Đọc append nếu có thể, hoặc copy đè
                if os.path.exists(dst):
                    with open(src, "r", encoding="utf-8") as fs, open(dst, "a", encoding="utf-8") as fd:
                        fd.write(fs.read())
                else:
                    shutil.copy2(src, dst)
                logger.info(f"⚰️ Đã phục hồi Nghĩa trang Gene: {fname}")

    # Promote: Copy Champion models vào models_champion/
    from src.quality_gate import evaluate_champion_candidate
    
    champion_dir = "models_champion"
    os.makedirs(champion_dir, exist_ok=True)
    promoted_count = 0
    
    # Gom nhóm theo prefix
    prefixes = {}
    for root, _, files in os.walk(artifact_job_dir):
        for fname in files:
            if "win_" in fname and "artifact" not in fname.lower():
                base = fname
                for suffix in ['_macro_only.json', '_encode_maps.json', '_threshold.json', '_oos_audit.jsonl', '_calibration.json', '_equity_curve.png', '_xai_importance.png', '.pkl', '.json', '.ubj', '.joblib']:
                    if base.endswith(suffix):
                        base = base[:-len(suffix)]
                        break
                if base not in prefixes:
                    prefixes[base] = []
                prefixes[base].append(os.path.join(root, fname))
                
    for base, file_paths in prefixes.items():
        # Tìm file model chính để chạy Quality Gate
        main_model = None
        for p in file_paths:
            if p.endswith('.pkl'):
                main_model = p
                break
        
        if not main_model:
            for p in file_paths:
                if p.endswith(('.json', '.ubj', '.joblib')) and not p.endswith(('_macro_only.json', '_encode_maps.json', '_threshold.json', '_calibration.json')):
                    main_model = p
                    break
                    
        if not main_model:
            logger.warning(f"⚠️ Không tìm thấy file model chính cho {base}")
            continue
            
        verdict = evaluate_champion_candidate(main_model, champion_dir=champion_dir)
        if not verdict.passed:
            logger.warning(f"🚫 Model {base} từ job {job_id} KHÔNG qua Quality Gate: {verdict.reason}")
            continue
            
        # Copy TẤT CẢ file thuộc prefix này
        for src in file_paths:
            dst = os.path.join(champion_dir, os.path.basename(src))
            shutil.copy2(src, dst)
        promoted_count += 1
        logger.info(f"🏆 Promoted (đã qua Quality Gate): {verdict.summary} ({base} + {len(file_paths)} files)")

    if promoted_count > 0:
        logger.info(f"🎉 Đã promote {promoted_count} model(s) từ Cloud vào models_champion/")
    else:
        logger.warning("⚠️ Không tìm thấy model nào qua được Quality Gate trong artifact ZIP.")

    # --- SPRINT 50: Tự động cập nhật kho Swarm Sub-Champions từ các DBs mới kéo về ---
    try:
        from src.strategy.swarm_subchampion_extractor import SwarmSubchampionExtractor
        logger.info("🧬 [SWARM SUB-CHAMPIONS] Đang cập nhật registry 500 Elite Agents...")
        extractor = SwarmSubchampionExtractor()
        swarm_summary = extractor.extract_and_save()
        logger.info(f"✅ [SWARM SUB-CHAMPIONS] Đã trích xuất {swarm_summary.get('total_agents', 0)} Sub-Champions vào registry.")
    except Exception as e:
        logger.warning(f"⚠️ Không thể trích xuất Swarm Sub-Champions tự động: {e}")

    return artifact_job_dir


# Backward compat — giữ tên cũ để không phá code khác
def download_best_model(job_id: str, save_dir: str = "models/") -> str:
    return download_and_promote(job_id)
