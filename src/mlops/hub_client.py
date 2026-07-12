import os
import requests
import base64
import logging

logger = logging.getLogger(__name__)

HUB_URL = os.getenv("CGH_HUB_URL", "http://127.0.0.1:8090")
API_KEY = os.getenv("CGH_API_KEY", "hub_secure_token_xxx") # Thay bằng env variable hoặc config
WEBHOOK_URL = os.getenv("CGH_WEBHOOK_URL", "http://127.0.0.1:8000/api/dinhso/training-callback")
WEBHOOK_SECRET = os.getenv("CGH_WEBHOOK_SECRET", "my_super_secret")

def submit_ml_job(notebook_path: str, n_trials: int = 500, project_name: str = "Dinh_SO") -> str:
    """Gửi yêu cầu huấn luyện lên Cloud GPU Hub."""
    if not os.path.exists(notebook_path):
        raise FileNotFoundError(f"Không tìm thấy notebook: {notebook_path}")
        
    with open(notebook_path, "rb") as f:
        b64_code = base64.b64encode(f.read()).decode('utf-8')
        
    payload = {
        "project_name": project_name,
        "notebook_content_b64": b64_code,
        "n_trials": n_trials,
        "webhook_url": WEBHOOK_URL,
        "webhook_secret": WEBHOOK_SECRET
    }
    
    headers = {"Authorization": f"Bearer {API_KEY}"}
    
    try:
        response = requests.post(f"{HUB_URL}/api/v1/jobs/submit", json=payload, headers=headers)
        response.raise_for_status()
        
        job_id = response.json().get("job_id")
        logger.info(f"✅ Gửi Hub thành công. Mã theo dõi: {job_id}")
        return job_id
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Lỗi khi gửi job lên Hub: {e}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Chi tiết: {e.response.text}")
        raise

def download_best_model(job_id: str, save_dir: str = "models/") -> str:
    """Tải model tốt nhất từ Hub sau khi training xong."""
    headers = {"Authorization": f"Bearer {API_KEY}"}
    url = f"{HUB_URL}/api/v1/jobs/{job_id}/download-artifact"
    
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, f"{job_id}_best_params.json")
        
        with open(save_path, "wb") as f:
            f.write(response.content)
            
        logger.info(f"✅ Đã tải thành công Model siêu khủng về: {save_path}")
        return save_path
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Lỗi tải Model từ Hub: {e}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Chi tiết: {e.response.text}")
        raise
