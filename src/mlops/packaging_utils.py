"""
packaging_utils.py — Shared Champion Dir Filter (v1.0)
====================================================
Dùng chung cho auto_mlops.py và hub_client.py.
Giải quyết GAP-5: Bug copytree không lọc extension trong auto_mlops.py.
"""
import os
import shutil
import logging

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS  = {".json", ".joblib", ".pkl"}
FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50MB hard cap


def copy_champion_dir_filtered(src_dir: str, dst_dir: str) -> int:
    """
    Copy models_champion/ với bộ lọc chuẩn — tương tự logic hub_client._package_dataset().
    
    Rules:
      1. Extension phải nằm trong ALLOWED_EXTENSIONS
      2. Extension không được nằm trong FORBIDDEN_EXTENSIONS
      3. Kích thước file <= MAX_FILE_SIZE_BYTES (50MB)
    
    Returns: số file được copy.
    """
    if not os.path.exists(src_dir):
        return 0
        
    os.makedirs(dst_dir, exist_ok=True)
    copied, skipped = 0, 0

    for fname in os.listdir(src_dir):
        src_path = os.path.join(src_dir, fname)
        if not os.path.isfile(src_path):
            continue

        ext = os.path.splitext(fname)[1].lower()

        if ext in FORBIDDEN_EXTENSIONS:
            skipped += 1
            continue
        if ext not in ALLOWED_EXTENSIONS:
            skipped += 1
            continue
        size = os.path.getsize(src_path)
        if size > MAX_FILE_SIZE_BYTES:
            logger.warning(f"[PAYLOAD GUARD] Bỏ qua '{fname}' ({size/1024/1024:.1f}MB > 50MB)")
            skipped += 1
            continue

        shutil.copy2(src_path, os.path.join(dst_dir, fname))
        copied += 1

    logger.info(f"[PACKAGING] models_champion: copy {copied}, skip {skipped} files")
    return copied
