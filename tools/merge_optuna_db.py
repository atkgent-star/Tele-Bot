import os
import glob
import sqlite3
import argparse
import logging
from typing import Set

import optuna  # B3: import ở top-level để lỗi nổi rõ ngay khi khởi động
optuna.logging.set_verbosity(optuna.logging.WARNING)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("DBMerger")

def get_db_trials(db_path: str) -> Set[str]:
    """Lấy danh sách các trials (dựa trên hyperparams) để tránh duplicate."""
    if not os.path.exists(db_path):
        return set()
        
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        
        cursor = conn.execute("SELECT trial_id, param_name, param_value FROM trial_params ORDER BY trial_id, param_name")
        
        trial_params_map = {}
        for row in cursor.fetchall():
            tid = row['trial_id']
            if tid not in trial_params_map:
                trial_params_map[tid] = []
            trial_params_map[tid].append(f"{row['param_name']}={row['param_value']}")
            
        existing = {",".join(params) for params in trial_params_map.values()}
        conn.close()
        return existing
    except Exception as e:
        logger.error(f"Error reading {db_path}: {e}")
        return set()

def merge_databases(source_db: str, target_db: str):
    """Gộp dữ liệu từ Source (Kaggle) sang Target (Local) an toàn bằng Optuna API."""
    logger.info(f"Đang phân tích {source_db} -> {target_db}")
    
    existing_hashes = get_db_trials(target_db)
    logger.info(f"Target DB đang có {len(existing_hashes)} trials.")
    
    try:
        conn = sqlite3.connect(source_db)
        cursor = conn.execute("SELECT study_name FROM studies")
        studies = [r[0] for r in cursor.fetchall()]
        conn.close()
    except Exception as e:
        logger.error(f"Không thể đọc Source DB: {e}")
        return

    added_count = 0
    skipped_count = 0
    
    for study_name in studies:
        try:
            src_study = optuna.load_study(study_name=study_name, storage=f"sqlite:///{source_db}?timeout=30")
            # Preserve exact optimization direction(s) from source study (Giữ nguyên hướng MAXIMIZE/MINIMIZE từ study gốc)
            src_dirs = list(src_study.directions)
            if len(src_dirs) == 1:
                tgt_study = optuna.create_study(
                    study_name=study_name,
                    storage=f"sqlite:///{target_db}?timeout=30",
                    direction=src_dirs[0],
                    load_if_exists=True,
                )
            else:
                tgt_study = optuna.create_study(
                    study_name=study_name,
                    storage=f"sqlite:///{target_db}?timeout=30",
                    directions=src_dirs,
                    load_if_exists=True,
                )
            
            study_added = 0
            for trial in src_study.get_trials(deepcopy=False):
                if not trial.state.is_finished():
                    continue
                    
                param_hash = ",".join(f"{k}={v}" for k, v in sorted(trial.params.items()))
                
                if param_hash in existing_hashes:
                    skipped_count += 1
                    continue
                    
                if trial.values is not None and len(trial.values) > 0:
                    val_kwargs = {"values": trial.values}
                else:
                    val_kwargs = {"value": trial.value}

                new_trial = optuna.trial.create_trial(
                    params=trial.params,
                    distributions=trial.distributions,
                    user_attrs=trial.user_attrs,
                    system_attrs=trial.system_attrs,
                    state=trial.state,
                    **val_kwargs
                )
                tgt_study.add_trial(new_trial)
                existing_hashes.add(param_hash)
                added_count += 1
        except Exception as e:
            logger.error(f"Lỗi khi merge study {study_name}: {e}")
            
    logger.info(f"✅ Đã gộp xong! Thêm mới: {added_count} trials. Bỏ qua (đã trùng): {skipped_count} trials.\n")

def main():
    parser = argparse.ArgumentParser(description="An toàn gộp Optuna DB từ Kaggle về Local.")
    parser.add_argument("--source", type=str, required=True, help="Thư mục chứa các file .db tải về từ Kaggle (ví dụ: totnha_output/models)")
    parser.add_argument("--target", type=str, default="models/", help="Thư mục Local chứa DB hiện tại (mặc định: models/)")
    args = parser.parse_args()
    
    if not os.path.exists(args.source):
        logger.error(f"Thư mục source không tồn tại: {args.source}")
        return
        
    for src_file in glob.glob(os.path.join(args.source, "*.db")):
        db_name = os.path.basename(src_file)
        tgt_file = os.path.join(args.target, db_name)
        
        merge_databases(src_file, tgt_file)

if __name__ == "__main__":
    main()
