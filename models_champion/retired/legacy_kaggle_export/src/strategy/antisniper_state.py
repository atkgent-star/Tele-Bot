import json
import os
import logging

logger = logging.getLogger(__name__)

class DynamicAntiSniper:
    """
    COMP-C: Dynamic Anti-Sniper Repricing.
    Trừng phạt (phạt trọng số) các mô hình dự đoán sai liên tiếp.
    """
    
    def __init__(self, cache_dir: str = "cache", decay_factor: float = 0.8):
        self.state_file = os.path.join(cache_dir, "antisniper_state.json")
        self.decay_factor = decay_factor # Mỗi lần thua liên tiếp, weight giảm 20%
        
        self._ensure_state_file()
        
    def _ensure_state_file(self):
        if not os.path.exists(os.path.dirname(self.state_file)):
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        if not os.path.exists(self.state_file):
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump({}, f)
                
    def load_state(self):
        with open(self.state_file, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {}

    def save_state(self, state: dict):
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)
            
    def update_model_result(self, model_name: str, result: str):
        """
        Cập nhật kết quả ngày hôm nay của mô hình (WIN/LOSE).
        """
        state = self.load_state()
        if model_name not in state:
            state[model_name] = {"consecutive_losses": 0, "history": []}
            
        m_state = state[model_name]
        m_state["history"].append(result)
        # Giữ lịch sử 10 ngày gần nhất
        if len(m_state["history"]) > 10:
            m_state["history"].pop(0)
            
        if result == "LOSE":
            m_state["consecutive_losses"] += 1
        elif result == "WIN":
            # Nếu thắng 2 lần liên tiếp thì reset chuỗi thua (về bờ)
            if len(m_state["history"]) >= 2 and m_state["history"][-2:] == ["WIN", "WIN"]:
                m_state["consecutive_losses"] = 0
                
        self.save_state(state)
        
    def get_repricing_multiplier(self, model_name: str) -> float:
        """
        Tính hệ số nhân trọng số dựa trên chuỗi thua liên tiếp.
        Chuỗi thua = 0 -> Multiplier = 1.0 (Giữ nguyên).
        Chuỗi thua = N -> Multiplier = decay_factor ^ N.
        """
        state = self.load_state()
        if model_name not in state:
            return 1.0
            
        losses = state[model_name].get("consecutive_losses", 0)
        multiplier = self.decay_factor ** losses
        return multiplier
