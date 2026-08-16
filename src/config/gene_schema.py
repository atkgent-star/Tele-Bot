"""
Schema cấu hình Gene và tham số hệ thống cho Evolutionary Quant V5 (Sprint 49 Gene Schema v3.0).
"""

from typing import Dict, Any

# SPRINT 42 & 49: Khởi tạo Bankroll
# ĐƠN VỊ: nghìn VND (nhất quán với cost/payout trong hệ thống, ví dụ cost = 23.0).
# 10_000.0 đơn vị = 10,000,000 VND = 10 triệu VND.
# TUYỆT ĐỐI không đổi đơn vị này mà không cập nhật đồng bộ cost/payout.
INITIAL_BANKROLL = 10_000.0

# SPRINT 49: Dynamic Sizing Constants & Defaults
DEFAULT_ALPHA_W1 = 0.5
DEFAULT_BETA_ENTROPY = 0.5
DEFAULT_W1_MU = 0.05
DEFAULT_W1_SIGMA = 0.02
DEFAULT_ENTROPY_MU = 0.85
DEFAULT_ENTROPY_SIGMA = 0.08

GENE_SEARCH_SPACE_V3 = {
    "max_depth": (2, 8),
    "lr": (0.01, 0.15),
    "sub": (0.6, 1.0),
    "col": (0.6, 1.0),
    "lambda": (0.5, 5.0),
    "thr_pct": (0, 95),
    "kelly_fraction": (0.01, 0.15),
    "max_dd_limit": (0.25, 0.65),
    "max_l_streak_limit": (15, 45),
    "dd_penalty_mult": (0.5, 5.0),
    # Sprint 49 additions
    "top_k_pairs": (1, 5),
    "alpha_w1": (0.1, 1.2),
    "beta_entropy": (0.1, 1.2),
    "selective_gate_threshold": (0.20, 0.40),
}
