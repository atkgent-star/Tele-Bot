"""
run_post_training.py — Event-Driven Post-Training Manager (v2.0)
================================================================
Thay thế cơ chế sleep cứng 12:46 bằng polling Hub API.
Poll mỗi 60s cho đến khi job COMPLETED/FAILED/REJECTED hoặc timeout (3h).
Sau khi job COMPLETED -> gọi download_and_promote() -> tự trigger post_promote_hook.
"""
import os
import sys
import json
import time
import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)


def _check_hub_job_status() -> str:
    """
    Poll Hub API: GET /api/v1/jobs/{job_id}/status
    Đọc job_id từ cloud_job_state.json.
    """
    import requests
    state_file = ROOT / "cloud_job_state.json"
    if not state_file.exists():
        return "UNKNOWN"
    try:
        job_state = json.loads(state_file.read_text(encoding="utf-8"))
        job_id = job_state.get("master_job_id") or job_state.get("job_id")
        if not job_id:
            return "UNKNOWN"
        hub_url = os.getenv("CGH_HUB_URL", "http://127.0.0.1:8090")
        api_key = os.getenv("CGH_API_KEY", "")
        headers = {"Authorization": f"Bearer {api_key}"}
        resp = requests.get(f"{hub_url}/api/v1/jobs/{job_id}/status", headers=headers, timeout=10)
        resp.raise_for_status()
        return resp.json().get("status", "UNKNOWN")
    except Exception as e:
        logger.warning(f"Không check được Hub status: {e}")
        return "UNKNOWN"


def wait_for_job_completion(max_wait_minutes: int = 180, poll_interval_secs: int = 60) -> bool:
    """
    Poll job status cho đến khi COMPLETED/FAILED/REJECTED hoặc timeout.
    Returns: True nếu COMPLETED, False nếu lỗi/timeout.
    """
    deadline = time.time() + max_wait_minutes * 60
    logger.info(f"⏳ Bắt đầu poll Hub status (tối đa {max_wait_minutes} phút)...")
    while time.time() < deadline:
        status = _check_hub_job_status()
        logger.info(f"  Job status: {status}")
        if status == "COMPLETED":
            logger.info("✅ Cloud Train COMPLETED!")
            return True
        if status in ("FAILED", "REJECTED"):
            logger.error(f"❌ Cloud Train kết thúc với status: {status}")
            return False
        remaining = (deadline - time.time()) / 60
        logger.info(f"  Chờ {poll_interval_secs}s... (còn tối đa {remaining:.0f} phút)")
        time.sleep(poll_interval_secs)

    logger.error(f"⏱️ Timeout sau {max_wait_minutes} phút — Cloud Train chưa xong.")
    return False


def main():
    print("=" * 50)
    print("  POST-TRAINING MANAGER v2.0 (Event-Driven)")
    print("=" * 50)

    if not wait_for_job_completion(max_wait_minutes=180, poll_interval_secs=60):
        logger.error("Không thể download artifact — Cloud Train không hoàn tất.")
        sys.exit(1)

    logger.info("📥 Đang tải artifact và promote champion...")
    try:
        state_file = ROOT / "cloud_job_state.json"
        job_state = json.loads(state_file.read_text(encoding="utf-8"))
        shards = job_state.get("shards", [job_state.get("job_id")])

        from src.mlops.hub_client import download_and_promote
        for job_id in shards:
            if job_id:
                logger.info(f"  Downloading shard: {job_id}")
                download_and_promote(job_id)

        logger.info("✅ Hoàn tất POST-TRAINING! (post_promote_hook đã được kích hoạt ngầm)")
    except Exception as e:
        logger.error(f"❌ Lỗi khi download/promote: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

