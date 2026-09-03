# src/config/m8_constants.py
"""
Hệ thống hằng số cấu hình cho module M8 (Top-K Consensus).
"""

# Champion selection
M8_TOP_K_M2: int = 5          # Lấy top 5 champions từ luồng M2 (match2)
M8_TOP_K_T2: int = 5          # Lấy top 5 champions từ luồng T2 (top2)
M8_MIN_CHAMPIONS: int = 1     # Tối thiểu 1 champion cho phép train M8 (chế độ linh hoạt)
M8_WARN_CHAMPIONS: int = 3    # Ngưỡng khuyến nghị (>=3 champions cho kết quả tốt nhất)

# Block split
M8_BLOCK_SIZE_DAYS: int = 90  # Mỗi block = 90 ngày
M8_TRAIN_RATIO: float = 0.50  # 50% blocks cho train, 50% cho val
M8_RANDOM_SEED: int = 42

# Combo generation
M8_COMBO_MIN_LEN: int = 2     # Combo ngắn nhất
M8_COMBO_MAX_LEN: int = 4     # Combo dài nhất
M8_COMBO_MAX_PER_DAY: int = 10  # Tối đa 10 combo mỗi ngày — chống budget explosion
M8_PROBA_THRESHOLD: float = 0.55  # Chỉ combo số có proba > 0.55

# Quality gate
M8_MIN_AUC: float = 0.52      # AUC tối thiểu để promote
M8_MIN_BETS: int = 50         # Số lệnh tối thiểu để backtest hợp lệ
M8_MAX_DRAWDOWN: float = 0.50 # Drawdown tối đa chấp nhận được

# Paths
M8_MODEL_PATH: str = "cache/models/m8_consensus_latest.pkl"
M8_LEADERBOARD_PATH: str = "cache/holdout_results.json"
M8_DB_TABLE: str = "table_model_signals"
M8_SIGNAL_TAG: str = "[M8 - TOP-K CONSENSUS]"
