import json
import os
from datetime import datetime

class LineageRegistry:
    """
    Gap 5: Agent Lineage Tracking
    Ghi nhận lại quá trình lai ghép gen (Crossover) giữa các Agents để vẽ biểu đồ Cây Phả Hệ (Lineage Tree).
    """
    def __init__(self, log_path="logs/agent_lineage.json"):
        self.log_path = log_path
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        
        # Load existing data if any
        if os.path.exists(self.log_path):
            with open(self.log_path, 'r', encoding='utf-8') as f:
                try:
                    self.lineage_data = json.load(f)
                except json.JSONDecodeError:
                    self.lineage_data = []
        else:
            self.lineage_data = []

    def record_crossover(self, parent_a_id: str, parent_b_id: str, child_id: str, fitness_score: float = None):
        """
        Ghi nhận một sự kiện lai ghép.
        :param parent_a_id: Model ID của Vị Vua (Champion)
        :param parent_b_id: Model ID của Kẻ thất bại (Failed Agent)
        :param child_id: Model ID của thế hệ F1
        :param fitness_score: Điểm PnL/OOS của thế hệ F1 sau khi sinh ra
        """
        event = {
            "timestamp": datetime.now().isoformat(),
            "event_type": "CROSSOVER",
            "parent_a": parent_a_id,
            "parent_b": parent_b_id,
            "child": child_id,
            "fitness": fitness_score
        }
        
        self.lineage_data.append(event)
        self._save()
        
    def get_lineage_tree(self):
        """
        Trả về dữ liệu Phả hệ dùng cho Frontend Tree Chart.
        """
        return self.lineage_data
        
    def _save(self):
        with open(self.log_path, 'w', encoding='utf-8') as f:
            json.dump(self.lineage_data, f, indent=4)
