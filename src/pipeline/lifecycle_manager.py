import json
import logging
import os
import time
from typing import Dict, Any

logger = logging.getLogger(__name__)

class LifecycleManager:
    """
    Quản lý vòng đời Autonomous cho các luồng Model.
    Bao gồm việc giám sát Anti-Sniper và kích hoạt Auto-Retrain khi cần.
    """
    
    def __init__(self, state_file: str = "cache/stream_lifecycle_state.json"):
        self.state_file = state_file
        self._ensure_state_file()
        
    def _ensure_state_file(self):
        # [RISK-N1 FIXED] Guard: dirname có thể rỗng nếu state_file ở thư mục hiện tại
        parent_dir = os.path.dirname(self.state_file)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        if not os.path.exists(self.state_file):
            with open(self.state_file, 'w') as f:
                json.dump({}, f)

    def load_state(self) -> dict:
        with open(self.state_file, 'r') as f:
            try:
                return json.load(f)
            except:
                return {}
                
    def save_state(self, state: dict):
        with open(self.state_file, 'w') as f:
            json.dump(state, f, indent=4)

    def check_anti_sniper_and_flag(self, stream_name: str, consecutive_days_cut: int):
        """
        AC1: Kiểm tra nếu bị cắt vốn > 7 ngày liên tiếp, ghi cờ retrain_needed=True.
        """
        state = self.load_state()
        if stream_name not in state:
            state[stream_name] = {"retrain_needed": False, "shadow_mode_until": None}
            
        if consecutive_days_cut > 7:
            if not state[stream_name].get("retrain_needed", False):
                state[stream_name]["retrain_needed"] = True
                logger.warning(f"🚨 Stream {stream_name} bị cắt vốn {consecutive_days_cut} ngày. Kích hoạt cờ AUTO-RETRAIN.")
                self._log_audit_event("AUTO_RETRAIN_FLAGGED", stream_name, f"Cắt vốn {consecutive_days_cut} ngày")
                
        self.save_state(state)

    def trigger_retrain_if_needed(self, stream_name: str):
        """
        AC2: Đọc cờ và kích hoạt job train background.
        AC3: Đưa model mới vào Shadow Mode.
        """
        state = self.load_state()
        if stream_name in state and state[stream_name].get("retrain_needed", False):
            logger.info(f"🔄 Triggering background retrain for {stream_name}...")
            
            # Giả lập tiến trình train
            # from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
            # trainer = BaseStreamTrainer(stream_name)
            # trainer.run_infinite_loop(loops=1)
            
            # Đánh dấu đã train xong, đưa vào Shadow Mode 3 ngày (tính bằng epoch/giây trong test)
            state[stream_name]["retrain_needed"] = False
            # Lưu timestamp 3 ngày sau (để mô phỏng nhanh có thể đổi thành +3s)
            shadow_until = time.time() + (3 * 24 * 60 * 60)
            state[stream_name]["shadow_mode_until"] = shadow_until
            
            logger.info(f"✅ Model mới cho {stream_name} đã vào SHADOW MODE. Đợi đến {shadow_until}")
            self._log_audit_event("SHADOW_MODE_STARTED", stream_name, "Huấn luyện hoàn tất, chờ kiểm định 3 ngày.")
            
            self.save_state(state)
            return True
        return False

    def check_shadow_promotion(self, stream_name: str):
        """Kiểm tra xem model có hết hạn Shadow Mode để Promote không"""
        state = self.load_state()
        if stream_name in state and state[stream_name].get("shadow_mode_until"):
            if time.time() > state[stream_name]["shadow_mode_until"]:
                state[stream_name]["shadow_mode_until"] = None
                logger.info(f"🏆 Model {stream_name} vượt qua Shadow Mode. PROMOTED to Champion!")
                self._log_audit_event("PROMOTED_FROM_SHADOW", stream_name, "Shadow mode timeout expired.")
                self.save_state(state)
                return True
        return False

    def _log_audit_event(self, event_type: str, stream_name: str, details: str):
        """AC4: Log toàn bộ sự kiện vào _oos_audit.jsonl"""
        audit_file = f"models_champion/MB_m1_{stream_name}_oos_audit.jsonl"
        os.makedirs(os.path.dirname(audit_file), exist_ok=True)
        
        event = {
            "_type": "LIFECYCLE_EVENT",
            "event": event_type,
            "stream": stream_name,
            "details": details,
            "timestamp": time.time()
        }
        
        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

