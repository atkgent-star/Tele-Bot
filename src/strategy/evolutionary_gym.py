import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import logging
import time
from typing import Optional

from src.strategy.random_split_validator import PurgedTimeSeriesSplit
from src.strategy.ml_brain import MLBrain

logger = logging.getLogger(__name__)

# Giữ lại config fee cũ (chuẩn hóa theo hợp đồng tối thiểu: Match 5đ x 23k, Combo 50k, Top 10k)
PAYOUT_CONFIG = {
    "MB": {
        "match2_cost": 115000, "match2_payout": 400000,
        "top2_cost": 10000, "top2_payout": 700000,
        "combo2_cost": 50000, "combo2_payout": 800000,
    }
}


def resolve_payout_mode(
    explicit_mode: Optional[str] = None,
    config_path: str = "config/evolution_engine.yaml",
) -> str:
    """
    Resolve active payout mode using precedence:
    explicit_mode -> DINHSO_PAYOUT_MODE env -> YAML payout_mode -> "offline".
    (Xác định chế độ bảng giá theo thứ tự ưu tiên: tham số -> env -> YAML -> "offline".)
    """
    candidate = ""
    if isinstance(explicit_mode, str) and explicit_mode.strip():
        candidate = explicit_mode.strip().lower()
    else:
        env_mode = os.environ.get("DINHSO_PAYOUT_MODE", "")
        if env_mode and env_mode.strip():
            candidate = env_mode.strip().lower()
        elif config_path and os.path.exists(config_path):
            try:
                import yaml
                with open(config_path, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
                if isinstance(cfg, dict):
                    yaml_mode = cfg.get("payout_mode")
                    if yaml_mode is not None and str(yaml_mode).strip():
                        candidate = str(yaml_mode).strip().lower()
            except Exception as e:
                logger.warning(f"⚠️ Không thể đọc payout_mode từ {config_path}: {e}")

    if candidate in ("offline", "online"):
        return candidate
    return "offline"


def get_payout_config(region: str, bookmaker: str = "offline") -> dict:
    """
    Trả về cấu hình giá vé (cost) và tiền thưởng (payout) cho từng vùng và từng nhà cái (offline/online).
    BẮT BUỘC đọc từ bảng tham số payout_config.json.
    """
    payout_file = "payout_config.json"
    
    if os.path.exists(payout_file):
        try:
            with open(payout_file, "r", encoding="utf-8") as f:
                json_data = json.load(f)
                
            mode_key = "online" if bookmaker == "online" else "offline"
            if mode_key in json_data and region in json_data[mode_key]:
                return json_data[mode_key][region].copy()
            elif region in json_data and isinstance(json_data[region], dict):
                return json_data[region].copy()
            elif "MB" in json_data:
                return json_data["MB"].copy()
        except Exception as e:
            logger.warning(f"⚠️ Không thể đọc {payout_file}: {e}")

    # Nếu không tìm thấy file, trả về cấu hình mặc định tương ứng với chế độ
    is_online = (bookmaker == "online")
    default_cfg = {
        "MB": {
            "region": "MB",
            "top2_cost": 10.0, "top2_payout": 990.0 if is_online else 700.0,
            "top3_cost": 10.0, "top3_payout": 9700.0 if is_online else 4000.0,
            "center_top3_cost": 10.0, "center_top3_payout": 95.0 if is_online else 90.0,
            "match2_cost": 135.0 if is_online else 115.0, "match2_payout": 495.0 if is_online else 400.0,
            "match3_cost": 115.0, "match3_payout": 4850.0 if is_online else 2000.0,
            "center_match3_cost": 10.0, "center_match3_payout": 38.0 if is_online else 35.0,
            "combo2_cost": 50.0, "combo2_payout": 850.0 if is_online else 500.0,
            "combo3_cost": 50.0, "combo3_payout": 3700.0 if is_online else 2000.0,
            "xien2_cost": 50.0, "xien2_payout": 850.0 if is_online else 500.0,
            "xien3_cost": 50.0, "xien3_payout": 3700.0 if is_online else 2000.0,
        },
        "MT": {
            "region": "MT",
            "top2_cost": 10.0, "top2_payout": 990.0 if is_online else 700.0,
            "top3_cost": 10.0, "top3_payout": 9700.0 if is_online else 4000.0,
            "center_top3_cost": 10.0, "center_top3_payout": 95.0 if is_online else 90.0,
            "match2_cost": 90.0, "match2_payout": 495.0 if is_online else 400.0,
            "match3_cost": 90.0, "match3_payout": 4850.0 if is_online else 2000.0,
            "center_match3_cost": 10.0, "center_match3_payout": 38.0 if is_online else 35.0,
            "combo2_cost": 50.0, "combo2_payout": 850.0 if is_online else 500.0,
            "combo3_cost": 50.0, "combo3_payout": 3700.0 if is_online else 2000.0,
            "xien2_cost": 50.0, "xien2_payout": 850.0 if is_online else 500.0,
            "xien3_cost": 50.0, "xien3_payout": 3700.0 if is_online else 2000.0,
        },
        "MN": {
            "region": "MN",
            "top2_cost": 10.0, "top2_payout": 990.0 if is_online else 700.0,
            "top3_cost": 10.0, "top3_payout": 9700.0 if is_online else 4000.0,
            "center_top3_cost": 10.0, "center_top3_payout": 95.0 if is_online else 90.0,
            "match2_cost": 80.0, "match2_payout": 495.0 if is_online else 400.0,
            "match3_cost": 80.0, "match3_payout": 4850.0 if is_online else 2000.0,
            "center_match3_cost": 10.0, "center_match3_payout": 38.0 if is_online else 35.0,
            "combo2_cost": 50.0, "combo2_payout": 850.0 if is_online else 500.0,
            "combo3_cost": 50.0, "combo3_payout": 3700.0 if is_online else 2000.0,
            "xien2_cost": 50.0, "xien2_payout": 850.0 if is_online else 500.0,
            "xien3_cost": 50.0, "xien3_payout": 3700.0 if is_online else 2000.0,
        }
    }
    return default_cfg.get(region, default_cfg["MB"]).copy()

class EvolutionaryGymM3Top:
    """
    Tầng 3: Lò Bát Quái (Evolutionary Gym) chuyên dụng cho M3_Top.
    Sử dụng Optuna để tiến hóa Siêu tham số XGBoost và kích thước Cửa sổ thời gian (Rolling Windows).
    Đánh giá dựa trên Purged Time-Series Split.
    """
    def __init__(self, region="MB"):
        self.region = region
        self.config = PAYOUT_CONFIG.get(region, PAYOUT_CONFIG["MB"])
        self.brain = MLBrain()
        
        # Load Parquet Cache
        data_path = f"docs/data/m3_top_training_matrix_{region}.parquet"
        if not os.path.exists(data_path):
            raise FileNotFoundError(f"Không tìm thấy {data_path}. Vui lòng chạy cache_m3_top_parquet.py trước!")
        
        logger.info(f"Đang nạp dữ liệu từ Parquet Cache: {data_path}")
        self.df = pd.read_parquet(data_path)
        logger.info(f"✅ Nạp thành công: {self.df.shape[0]} dòng, {self.df.shape[1]} cột.")

        # Convert string columns to category for XGBoost
        for col in self.df.select_dtypes(include=['object', 'string']).columns:
            self.df[col] = self.df[col].astype('category')

    def run_evolution(self, n_trials=50):
        print("="*60)
        print(f"🧬 KHỞI ĐỘNG HỆ THỐNG TIẾN HÓA M3_TOP (OPTUNA GYM) - {self.region}")
        print("="*60)

        # Lấy danh sách ngày duy nhất
        unique_dates = np.sort(self.df['date'].unique())
        
        def objective(trial):
            # 1. Tiến hóa Siêu tham số Cửa sổ Thời gian
            train_window = trial.suggest_int('train_window', 30, 180)
            predict_window = trial.suggest_int('predict_window', 1, 14)
            # SỬA LỖI LOGIC: Xác suất Top (Đặc Biệt/Giải Nhất) chỉ dao động quanh 1-2%.
            # Nếu để min_proba = 0.5 thì AI sẽ KHÔNG BAO GIỜ DÁM XUỐNG TIỀN.
            min_proba = trial.suggest_float('min_proba', 0.015, 0.05)
            
            # 2. Tiến hóa Siêu tham số XGBoost
            n_estimators = trial.suggest_int('n_estimators', 50, 200)
            max_depth = trial.suggest_int('max_depth', 3, 7)
            learning_rate = trial.suggest_float('learning_rate', 0.01, 0.1)
            
            # 3. Kích hoạt Purged Time-Series Split
            # Chọn 5 điểm Neo (Anchors) ngẫu nhiên làm Test Block
            splitter = PurgedTimeSeriesSplit(n_splits=5, purge_days=7, min_train_days=180)
            
            total_pnl = 0
            total_bets = 0
            total_wins = 0
            
            try:
                for train_idx, test_idx in splitter.split(self.df):
                    # Xác định thời điểm Neo (Anchor)
                    anchor_date = self.df.iloc[test_idx[0]]['date']
                    
                    # Cắt Train Window: Lấy `train_window` ngày ngay trước khoảng Purge
                    train_block_dates = np.sort(self.df.iloc[train_idx]['date'].unique())
                    recent_train_dates = train_block_dates[-train_window:]
                    df_train = self.df[self.df['date'].isin(recent_train_dates)]
                    
                    # Cắt Predict Window: Lấy `predict_window` ngày bắt đầu từ Anchor
                    test_block_dates = np.sort(self.df.iloc[test_idx]['date'].unique())
                    target_test_dates = test_block_dates[:predict_window]
                    df_test = self.df[self.df['date'].isin(target_test_dates)]
                    
                    if len(df_train) == 0 or len(df_test) == 0:
                        continue
                        
                    # Chuẩn bị dữ liệu cho XGBoost
                    X_train = df_train.drop(columns=['date', 'match_2_hits', 'is_top_2', 'number'])
                    y_train = df_train['is_top_2'] # M3_Top dự đoán Top
                    
                    X_test = df_test.drop(columns=['date', 'match_2_hits', 'is_top_2', 'number'])
                    y_test = df_test['is_top_2']
                    
                    model = xgb.XGBClassifier(
                        n_estimators=n_estimators,
                        max_depth=max_depth,
                        learning_rate=learning_rate,
                        tree_method='hist', # Siêu tốc
                        enable_categorical=True,
                        random_state=42,
                        n_jobs=2
                    )
                    model.fit(X_train, y_train)
                    
                    # Dự đoán
                    probas = model.predict_proba(X_test)[:, 1]
                    
                    # Giả lập Allocate Top
                    for i, p in enumerate(probas):
                        if p >= min_proba:
                            total_bets += 1
                            total_pnl -= self.config.get('top2_cost', self.config.get('top2_cost', 1000))
                            if y_test.iloc[i] > 0:
                                total_wins += 1
                                total_pnl += self.config.get('top2_payout', self.config.get('top2_payout', 70000))
                                
            except Exception as e:
                logger.error(f"Lỗi khi chạy XGBoost Fold: {e}")
                return -9999999
                
            # Hình phạt nếu Allocate quá ít lệnh (Tránh Overfitting ngẫu nhiên 1-2 ngày)
            if total_bets < 10:
                return -9999999
                
            # Trả về PnL tổng của 5 Folds làm Fitness Score cho Optuna
            return total_pnl

        print("🔄 Bắt đầu chạy Optuna Evolution (Dry Run)...")
        os.makedirs("models", exist_ok=True)
        study = optuna.create_study(
            study_name='m3_top_evolutionary_gym', 
            storage='sqlite:///models/m3_top_optuna.db', 
            load_if_exists=True,
            direction='maximize'
        )
        optuna.logging.set_verbosity(optuna.logging.INFO)
        
        # Callback lưu ML Brain ngay lập tức khi tìm thấy bộ Gen tốt hơn (Chống mất dữ liệu nếu user ngắt ngang)
        def save_brain_callback(study_obj, trial):
            if study_obj.best_trial.number == trial.number:
                from datetime import datetime
                self.brain.save_optuna_best_trial("m3_top", {
                    "pnl": study_obj.best_value,
                    "params": study_obj.best_params,
                    "n_trials_run": len(study_obj.trials)
                }, datetime.now().isoformat())
                logger.info("🧠 Đã tự động sao lưu Bộ Gen Tối Ưu mới vào ML Brain.")
                
        # Chạy thử 5 Trials (Cho Dry Run Task 2.3)
        study.optimize(objective, n_trials=n_trials, n_jobs=2, callbacks=[save_brain_callback])
        
        best_pnl = study.best_value
        best_params = study.best_params
        
        print("\n" + "="*60)
        print(f"🌟 TIẾN HÓA HOÀN TẤT. BEST PnL: +{best_pnl:,.0f} VND")
        print("Bộ Gen Tối Ưu (Best Hyperparameters):")
        for k, v in best_params.items():
            print(f"  - {k}: {v}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=200,
                        help="Số vòng tiến hóa Optuna (mặc định 200)")
    parser.add_argument("--region", type=str, default="MB")
    args = parser.parse_args()
    
    gym = EvolutionaryGymM3Top(region=args.region)
    gym.run_evolution(n_trials=args.trials)
