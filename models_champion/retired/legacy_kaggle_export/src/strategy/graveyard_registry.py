import json
import os
import random
import numpy as np

class NpEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super(NpEncoder, self).default(obj)

class GraveyardRegistry:
    def __init__(self, filepath="graveyard.json"):
        self.filepath = filepath
        self.graveyard = self._load()
        
    def _load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []
        
    def save_zombie(self, params: dict, pnl: float):
        """Lưu cấu hình phá sản vào Nghĩa Trang"""
        self.graveyard.append({"params": params, "pnl": float(pnl)})
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.graveyard, f, indent=4, cls=NpEncoder)
            
    def is_zombie(self, params: dict, similarity_threshold: float = 0.85) -> bool:
        """
        Kiểm tra cấu hình Gen (params) có giống với một Zombie trong nghĩa trang hay không.
        Ngưỡng giống nhau (Fuzzy matching) dựa trên Euclidean distance chuẩn hoá của các hyperparameter số.
        """
        if not self.graveyard:
            return False
            
        for zombie in self.graveyard:
            z_params = zombie.get("params", {})
            similarity = self._calculate_similarity(params, z_params)
            if similarity >= similarity_threshold:
                return True
        return False
        
    def _calculate_similarity(self, p1: dict, p2: dict) -> float:
        # Tính tỷ lệ giống nhau giữa 2 dict parameters.
        score = 0.0
        total_weight = 0.0
        
        numeric_keys = ['n_estimators', 'max_depth', 'learning_rate', 'subsample', 'colsample_bytree', 'threshold']
        
        for k in numeric_keys:
            if k in p1 and k in p2:
                v1, v2 = p1[k], p2[k]
                # Scale diff để tính similarity
                if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
                    max_val = max(abs(v1), abs(v2))
                    if max_val > 0:
                        diff = abs(v1 - v2) / max_val
                        sim = max(0.0, 1.0 - diff)
                        score += sim
                        total_weight += 1.0
        
        if total_weight == 0:
            return 0.0
        return score / total_weight

    def attempt_crossover(self, dying_params: dict, champion_params: dict) -> dict:
        """
        Lai ghép gen giữa Model bị overfit và Model Champion.
        - Lấy 50% cấu hình từ mỗi model
        - Đột biến ngẫu nhiên ±10% cho các tham số số học
        Nếu cấu hình con vẫn nằm trong Nghĩa trang (Zombie), trả về None.
        """
        if not champion_params:
            return None
            
        child_params = {}
        # Crossover 50/50
        all_keys = set(dying_params.keys()) | set(champion_params.keys())
        for key in all_keys:
            if random.random() < 0.5 and key in dying_params:
                child_params[key] = dying_params[key]
            elif key in champion_params:
                child_params[key] = champion_params[key]
            else:
                child_params[key] = dying_params[key]
                
        # Mutation ±10%
        for key in ['n_estimators', 'max_depth']:
            if key in child_params and isinstance(child_params[key], (int, float)):
                new_val = child_params[key] * random.uniform(0.9, 1.1)
                child_params[key] = int(new_val) if isinstance(child_params[key], int) else new_val
                
        for key in ['learning_rate', 'subsample', 'colsample_bytree', 'threshold']:
            if key in child_params and isinstance(child_params[key], (int, float)):
                new_val = child_params[key] * random.uniform(0.9, 1.1)
                if key in ['subsample', 'colsample_bytree', 'threshold']:
                    new_val = min(1.0, max(0.01, new_val))
                child_params[key] = round(new_val, 4)

        # Tránh Zombie
        if self.is_zombie(child_params):
            return None
            
        return child_params
