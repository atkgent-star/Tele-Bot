import json
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

class MLBrain:
    """
    Quản lý bộ nhớ (Memory) độc lập cho các tiến trình Machine Learning (ML Brain).
    Giúp tránh làm phình to file .brain gốc của dự án, đồng thời ghi nhớ:
    1. Tiến độ của Optuna (Evolutionary Gym).
    2. Các bộ tham số tốt nhất (Best Hyperparameters) cho từng luồng (M3_Top, M2, v.v.).
    3. Cờ hiệu trạng thái (Tránh chạy lại những thứ đã tối ưu).
    """
    def __init__(self, brain_path: str = None):
        if brain_path is None:
            # Lưu vào thư mục .abi_cache ở root dự án
            root_dir = Path(__file__).resolve().parent.parent.parent
            cache_dir = root_dir / ".abi_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            self.brain_path = cache_dir / "ml_brain.json"
        else:
            self.brain_path = Path(brain_path)
            
        self._init_brain()

    def _init_brain(self):
        if not self.brain_path.exists():
            initial_state = {
                "version": "1.0",
                "m3_top": {
                    "is_parquet_cached": False,
                    "optuna_best_trials": {},
                    "last_evolution_date": None
                },
                "models": {}
            }
            with open(self.brain_path, 'w', encoding='utf-8') as f:
                json.dump(initial_state, f, indent=4)

    def load_brain(self) -> dict:
        try:
            with open(self.brain_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Lỗi khi đọc ML Brain: {e}")
            return {}

    def save_brain(self, data: dict):
        try:
            with open(self.brain_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logger.error(f"Lỗi khi lưu ML Brain: {e}")

    def update_m3_top_cache_status(self, status: bool):
        """Đánh dấu trạng thái Cache của M3_Top Parquet"""
        brain = self.load_brain()
        if "m3_top" not in brain:
            brain["m3_top"] = {}
        brain["m3_top"]["is_parquet_cached"] = status
        self.save_brain(brain)
        logger.info(f"🧠 [ML Brain] Cập nhật m3_top.is_parquet_cached = {status}")

    def save_optuna_best_trial(self, module: str, trial_data: dict, timestamp: str):
        """
        Ghi nhớ kết quả tốt nhất của Optuna cho một module (VD: m3_top)
        trial_data: dict chứa parameters, pnl, win_rate, max_drawdown...
        """
        brain = self.load_brain()
        if module not in brain:
            brain[module] = {}
        if "optuna_best_trials" not in brain[module]:
            brain[module]["optuna_best_trials"] = {}
            
        brain[module]["optuna_best_trials"][timestamp] = trial_data
        brain[module]["last_evolution_date"] = timestamp
        self.save_brain(brain)
        logger.info(f"🧠 [ML Brain] Đã lưu Best Trial cho module '{module}' vào thời điểm {timestamp}")

    def check_evolution_needed(self, module: str) -> bool:
        """Kiểm tra xem module này có cần chạy lại Tiến hóa không"""
        brain = self.load_brain()
        mod_data = brain.get(module, {})
        # Logic đơn giản: Nếu chưa có last_evolution_date thì cần chạy
        if not mod_data.get("last_evolution_date"):
            return True
        return False

if __name__ == "__main__":
    ml_brain = MLBrain()
    ml_brain.update_m3_top_cache_status(True)
    print(f"ML Brain Data: {json.dumps(ml_brain.load_brain(), indent=2)}")
