import os
import sys
from pathlib import Path
import logging

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.partition_loader import PartitionGuardedLoader, MANIFEST_PATH
from src.data.feature_cache import FeatureCacheManager

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

STREAM_CONFIGS = ['match2', 'match3', 'top2', 'top3'] # Bỏ qua combo2, combo3 vì đang ở trạng thái legacy

def pipeline_health_check():
    """
    Rào chắn an toàn (Guardrail) chạy trước mỗi Training Session / Nightly Loop.
    Kiểm tra tính toàn vẹn của Dữ liệu, Cache và Models.
    """
    logger.info("🏥 Bắt đầu kiểm tra sức khỏe hệ thống (Pipeline Health Check)...")
    checks = {}

    # 1. Partition integrity
    try:
        loader = PartitionGuardedLoader()
        # Kiểm tra xem manifest có bị mở khóa trái phép không
        is_locked = loader.manifest.get("metadata", {}).get("locked", False)
        checks['partition_guard'] = is_locked
    except Exception as e:
        logger.error(f"Partition Guard Error: {e}")
        checks['partition_guard'] = False

    # 2. Feature cache freshness
    try:
        cache_mgr = FeatureCacheManager()
        # Nếu thư mục rỗng, coi như an toàn (sẽ được build lại)
        # Nếu có file, kiểm tra độ tươi
        is_fresh = True
        cache_dir = "e:/GrowMindset/Dinh so/.abi_cache/features"
        if os.path.exists(cache_dir):
            for file in os.listdir(cache_dir):
                if file.endswith(".parquet"):
                    file_path = os.path.join(cache_dir, file)
                    age_hours = (os.path.getmtime(file_path) - os.path.getctime(file_path)) / 3600
                    if age_hours > 25:
                        is_fresh = False
                        break
        checks['feature_cache'] = is_fresh
    except Exception as e:
        logger.error(f"Feature Cache Error: {e}")
        checks['feature_cache'] = False

    # 3. Graveyard file exists
    graveyard_path = Path('e:/GrowMindset/Dinh so/graveyard.json')
    checks['graveyard'] = graveyard_path.exists()

    # 4. Models exist for all 18 streams
    models_dir = Path('e:/GrowMindset/Dinh so/models_champion')
    if not models_dir.exists():
        checks['models_dir'] = False
    else:
        for module in ['m1', 'm2', 'm3']:
            for stream in STREAM_CONFIGS:
                # Kiểm tra xem có file pkl nào tồn tại cho nhánh này không
                # Kiểm tra xem có file model nào tồn tại cho nhánh này không (MB_m1_match2...json)
                found = any(f.startswith(f"MB_{module}_{stream}") and (f.endswith(".pkl") or f.endswith(".json")) for f in os.listdir(models_dir))
                if not found:
                    checks[f'{module}_{stream}'] = False

    # Đánh giá tổng quan
    failed = [k for k, v in checks.items() if not v]
    
    if failed:
        logger.error(f"❌ Pipeline health check FAILED: {failed}")
        return False
    
    logger.info("✅ TẤT CẢ GUARDRAILS ĐỀU VƯỢT QUA. Hệ thống an toàn để chạy!")
    return True

if __name__ == "__main__":
    success = pipeline_health_check()
    if not success:
        sys.exit(1)
    sys.exit(0)
