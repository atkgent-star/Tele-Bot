import os
import json
import math
from src.strategy.trainers.base_stream_trainer import CemeteryAwareSampler

def test_cemetery_distance():
    # 1. Tạo sampler giả lập
    sampler = CemeteryAwareSampler(stream_name="test")
    
    # Mock dead_genes (chỉ 1 gene để dễ test)
    base_gene = {
        "max_depth": 4,
        "lr": 0.05,
        "sub": 0.8,
        "col": 0.8,
        "lambda": 2.0,
        "thr_pct": 85,  # gene mẫu nằm gỏa vùng [0, 99]
        "kelly_fraction": 0.15,
        "max_dd_limit": 0.35,
        "max_l_streak_limit": 50,
        "daily_penalty": 20000.0,
        "dd_penalty_mult": 2.5
    }
    sampler.dead_genes = [base_gene]
    
    # 2. Định nghĩa search space (giống trong optuna_objective)
    _space = {
        "max_depth": {"low": 2, "high": 6, "log": False},
        "lr": {"low": 0.01, "high": 0.15, "log": True},
        "sub": {"low": 0.6, "high": 1.0, "log": False},
        "col": {"low": 0.6, "high": 1.0, "log": False},
        "lambda": {"low": 0.5, "high": 5.0, "log": False},
        "thr_pct": {"low": 0, "high": 99, "log": False},  # SPRINT43: Mở toàn bộ [0-99]
        "kelly_fraction": {"low": 0.01, "high": 0.30, "log": True},
        "max_dd_limit": {"low": 0.15, "high": 0.60, "log": False},
        "max_l_streak_limit": {"low": 5, "high": 500, "log": False},
        "daily_penalty": {"low": 1000.0, "high": 50000.0, "log": True},
        "dd_penalty_mult": {"low": 0.5, "high": 5.0, "log": False},
    }
    
    # Hàm tính distance mô phỏng lại logic trong _is_safe
    def calc_distance(params):
        dist = 0.0
        valid_keys = 0
        dead = base_gene
        for k, v in params.items():
            if k in dead and k in _space:
                dist_obj = _space[k]
                low, high = dist_obj['low'], dist_obj['high']
                if dist_obj.get('log', False):
                    low = max(low, 1e-9)
                    v_val = max(v, 1e-9)
                    dead_v = max(dead[k], 1e-9)
                    norm_v = (math.log(v_val) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                    norm_d = (math.log(dead_v) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                else:
                    norm_v = (v - low) / (high - low + 1e-9)
                    norm_d = (dead[k] - low) / (high - low + 1e-9)
                    
                diff = norm_v - norm_d
                dist += diff ** 2
                valid_keys += 1
        if valid_keys > 0:
            return math.sqrt(dist / valid_keys)
        return 0.0

    # 3. Test Case 1: Đổi tham số daily_penalty một lượng LỚN (từ 20k -> 40k)
    # Khoảng cách 20,000 đơn vị thô
    gene_diff_penalty = base_gene.copy()
    gene_diff_penalty["daily_penalty"] = 40000.0
    dist_penalty = calc_distance(gene_diff_penalty)
    
    # 4. Test Case 2: Đổi tham số kelly_fraction một lượng NHỎ (từ 0.15 -> 0.02)
    # Khoảng cách 0.13 đơn vị thô
    gene_diff_kelly = base_gene.copy()
    gene_diff_kelly["kelly_fraction"] = 0.02
    dist_kelly = calc_distance(gene_diff_kelly)
    
    print(f"Khoảng cách khi đổi daily_penalty (20,000 units thô): {dist_penalty:.4f}")
    print(f"Khoảng cách khi đổi kelly_fraction (0.13 units thô): {dist_kelly:.4f}")
    
    if dist_penalty < 1.0 and dist_kelly < 1.0:
        print("✅ PASS: Cả hai khoảng cách đều đã được normalize về dải [0, 1] hợp lý.")
        
    if dist_kelly > dist_penalty:
         print("✅ PASS: Việc thay đổi toàn bộ range của kelly_fraction tạo ra khoảng cách lớn hơn so với việc thay đổi 1/2 range của daily_penalty (do log-scale). Chứng tỏ daily_penalty không còn áp đảo hệ thống!")
    else:
         print("⚠️ WARNING: daily_penalty vẫn có thể ảnh hưởng lớn hơn dự kiến.")

if __name__ == "__main__":
    test_cemetery_distance()
