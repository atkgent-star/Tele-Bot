# -*- coding: utf-8 -*-
"""
Sprint 56: Resource Governor & Dynamic RAM Preflight Guard Configuration
Tập trung toàn bộ hằng số và ngưỡng RAM theo từng Phase để tránh trùng lặp mã.
"""

import os

# Bảng Peak RAM ước tính sau mỗi Phase tối ưu (cập nhật khi có benchmark thực tế)
EXPECTED_PEAK_RAM_MB = {
    "phase1": 12 * 1024,   # ~12GB (float32 + GC, chưa có Polars)
    "phase2": 8  * 1024,   # ~8GB (có Polars lazy streaming)
    "phase3": 512,         # ~512MB (XGBoost predict 1 ngày thực tế chỉ cần ~250-400MB)
}

DEFAULT_SPRINT56_PHASE = "phase3"


def get_expected_peak_ram_mb(phase: str = None) -> int:
    """Trả về Peak RAM dự kiến (MB) theo phase hiện tại."""
    current_phase = phase or os.environ.get("SPRINT56_PHASE", DEFAULT_SPRINT56_PHASE)
    return EXPECTED_PEAK_RAM_MB.get(current_phase, 8 * 1024)


def get_ram_min_mb(phase: str = None, safety_margin: float = 1.2) -> int:
    """
    Tính toán ngưỡng RAM tối thiểu cần thiết trước khi khởi chạy Inference.
    Cho phép override toàn cục qua biến môi trường INFERENCE_RAM_MIN_MB.
    """
    env_override = os.environ.get("INFERENCE_RAM_MIN_MB")
    if env_override:
        return int(env_override)
    peak = get_expected_peak_ram_mb(phase)
    return int(peak * safety_margin)
