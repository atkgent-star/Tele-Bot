# src/strategy/m8_combo_generator.py
"""
M8 Dynamic Combo Generator.
Sinh combo từ các số có proba > threshold, giới hạn budget.
Dựa trên Kỳ vọng Toán học (Expected Value - EV).
"""
from __future__ import annotations
import itertools
from typing import List, Dict, Any
from src.config.m8_constants import (
    M8_COMBO_MIN_LEN, M8_COMBO_MAX_LEN,
    M8_COMBO_MAX_PER_DAY, M8_PROBA_THRESHOLD,
)

# Thử import PAYOUT_CONFIG từ module1_allocator, nếu không có thì dùng fallback
try:
    from src.strategy.module1_allocator import PAYOUT_CONFIG
except ImportError:
    PAYOUT_CONFIG = {
        'combo2': 17.0,
        'combo3': 74.0,
        'combo4': 250.0 # Giả định cho combo 4
    }

def generate_dynamic_combos(
    number_probas: Dict[int, float],
) -> List[Dict[str, Any]]:
    """
    Sinh combo từ các số có proba > M8_PROBA_THRESHOLD.
    Giới hạn tối đa M8_COMBO_MAX_PER_DAY combo mỗi ngày.
    Xếp hạng combo dựa trên Expected Value (EV).

    Args:
        number_probas: {số_2_chữ_số: proba}, vd {47: 0.72, 23: 0.61, ...}

    Returns:
        List[dict]: Danh sách combo, mỗi combo gồm:
            - numbers: list số trong combo
            - combo_type: "combo_2", "combo_3", "combo_4"
            - joint_proba: tích xác suất các số (ước tính)
            - ev: Kỳ vọng toán học
            - expected_pnl_rank: thứ hạng EV (1 = cao nhất)
    """
    if not number_probas:
        return []

    # Lọc số vượt threshold
    valid_numbers = {num: p for num, p in number_probas.items()
                     if p > M8_PROBA_THRESHOLD}

    if len(valid_numbers) < M8_COMBO_MIN_LEN:
        print(f"[M8 COMBO] Không đủ số vượt threshold {M8_PROBA_THRESHOLD}. "
              f"Có {len(valid_numbers)}, cần {M8_COMBO_MIN_LEN}.")
        return []

    candidates = []

    for length in range(M8_COMBO_MIN_LEN, M8_COMBO_MAX_LEN + 1):
        for combo_nums in itertools.combinations(valid_numbers.keys(), length):
            joint_proba = 1.0
            for n in combo_nums:
                joint_proba *= valid_numbers[n]

            candidates.append({
                "numbers": list(combo_nums),
                "combo_type": f"combo_{length}",
                "joint_proba": round(joint_proba, 6),
                "expected_pnl_rank": 0,  # Sẽ được rank bên dưới
            })

    for combo in candidates:
        length = len(combo["numbers"])
        # Format key trong PAYOUT_CONFIG thường là 'combo2', 'combo3', 'combo4'
        payout_key = f"combo{length}"
        
        # Mặc định cost = 1.0, win = payout - 1
        # Hardcode fallback cho combo4 vì module1_allocator có thể thiếu
        fallback_payout = 250.0 if length == 4 else (10.0 * length)
        payout_multiplier = PAYOUT_CONFIG.get(payout_key, fallback_payout)
        win = payout_multiplier - 1.0
        cost = 1.0
        
        joint_proba = combo["joint_proba"]
        # Kỳ vọng Toán học (EV)
        combo["ev"] = (joint_proba * win) - ((1 - joint_proba) * cost)

    # Sắp xếp theo Kỳ vọng lợi nhuận (EV) giảm dần
    candidates.sort(key=lambda x: x.get("ev", 0), reverse=True)

    # Gán rank và cắt budget
    for rank, combo in enumerate(candidates, start=1):
        combo["expected_pnl_rank"] = rank

    selected = candidates[:M8_COMBO_MAX_PER_DAY]

    print(f"[M8 COMBO] Generated {len(candidates)} candidates, "
          f"selected top {len(selected)} (budget cap={M8_COMBO_MAX_PER_DAY})")
    for c in selected[:3]:  # Log top 3
        print(f"  {c['combo_type']} {c['numbers']}: proba={c['joint_proba']:.4f}, EV={c['ev']:.4f}")

    return selected
