import os
import sys
import glob
import json
import joblib
import logging
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("DailyTopK-Updater")

DEPRECATED_LEGACY_UPDATER = True


def get_top_k_models(k: int):
    """Quét thư mục models_champion/ để tìm Top K model có PnL cao nhất"""
    champion_files = glob.glob("models_champion/MB_*_win_*.json")
    if not champion_files:
        return []
        
    models = []
    for filepath in champion_files:
        # Example: models_champion\MB_m1_match2_win_150000.0.json
        filename = os.path.basename(filepath)
        # Bỏ đi ".json" và chẻ theo "_"
        parts = filename.replace(".json", "").split("_")
        
        try:
            # Format chuẩn: MB_{module}_{stream}_win_{pnl}.json
            # parts = ['MB', 'm1', 'match2', 'win', '150000.0']
            module = parts[1]
            stream = parts[2]
            pnl = float(parts[4])
            
            models.append({
                "module": module,
                "stream": stream,
                "model_id": f"{module}_{stream}",
                "pnl": pnl,
                "filepath": filepath
            })
        except Exception as e:
            logger.warning(f"Bỏ qua file format không chuẩn: {filename}")
            
    # Sort theo PnL giảm dần
    models = sorted(models, key=lambda x: x["pnl"], reverse=True)
    return models[:k]

def run_daily_update(allow_legacy_override: bool = False):
    """Permanently disabled 7-day incremental overwrite path (Vô hiệu hóa luồng ghi đè 7 ngày không qua Vault/Audit)."""
    if DEPRECATED_LEGACY_UPDATER and not allow_legacy_override:
        msg = (
            "DEPRECATED_LEGACY_UPDATER: daily_top_k_updater.py is permanently disabled because "
            "7-day blind overwrite bypasses Vault/Audit gates. Keep parent champions intact or use CPCV Cloud Train."
        )
        logger.warning(f"⚠️ {msg}")
        raise RuntimeError(msg)
    logger.info("🚀 BẮT ĐẦU: Luồng Daily Top-K Incremental Learning (The Exploiter)")
    
    # 1. Đọc tham số top_k từ config
    top_k = 3
    try:
        if os.path.exists("config/schedule_config.json"):
            with open("config/schedule_config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
                top_k = config.get("top_k", 3)
    except Exception as e:
        logger.error(f"Lỗi đọc config: {e}")
        
    logger.info(f"📌 Chế độ: Nạp trí nhớ (Warm Start) cho Top {top_k} mô hình xuất sắc nhất.")
    
    # 2. Quét Top K Models
    top_models = get_top_k_models(top_k)
    if not top_models:
        logger.warning("⚠️ Thư mục models_champion/ trống! Chưa có AI nào được cày ra. Bỏ qua bước Update.")
        return
        
    logger.info(f"🏆 Danh sách Top {top_k} Models hôm nay:")
    for i, m in enumerate(top_models):
        logger.info(f"  {i+1}. {m['model_id']} (PnL: {m['pnl']:,.0f} VNĐ)")

    # Chuẩn bị Data
    try:
        fe = FeatureEngineer()
        df_full = fe.build_dataset(region_code="MB", use_cache=False) # Lấy data mới nhất (không cache)
        
        # Chỉ lấy 7 ngày gần nhất để làm tập Incremental (hoặc 1 ngày nếu chỉ muốn đúng hôm nay)
        # Sắp xếp theo ngày để đảm bảo tail(7) là mới nhất
        if "date" in df_full.columns:
            df_full = df_full.sort_values("date")
            
        if len(df_full) < 7:
            logger.warning("Không đủ data để incremental learning.")
            return
            
        df_new = df_full.tail(7).copy()
        
    except Exception as e:
        logger.error(f"Lỗi khi load Data: {e}")
        return

    # 3. Lặp qua từng Model để nạp Trí Nhớ và Train tiếp
    for model_info in top_models:
        model_id = model_info["model_id"]
        logger.info(f"🔄 Đang cập nhật trí nhớ cho: {model_id}")
        
        # Lấy Checkpoint File (chứa XGBClassifier Pipeline)
        checkpoint_path = f"cache/models/{model_id}_latest.pkl"
        if not os.path.exists(checkpoint_path):
            logger.warning(f"⚠️ Không tìm thấy file trí nhớ (Checkpoint) {checkpoint_path}. Bỏ qua {model_id}.")
            continue
            
        try:
            # Tải Mô hình cũ (Nạp Memory)
            existing_model = joblib.load(checkpoint_path)
            
            # Import TRAINER_SCRIPT_MAP inside loop to avoid circular import
            from src.dinhso_engine import TRAINER_SCRIPT_MAP
            
            # Khởi tạo class Trainer tương ứng để tái sử dụng hàm prepare_data
            script_path = TRAINER_SCRIPT_MAP.get(model_id)
            if not script_path:
                logger.warning(f"Không map được script cho {model_id}")
                continue
                
            module_path = script_path.replace('.py', '').replace('/', '.').replace('\\', '.')
            import importlib
            trainer_module = importlib.import_module(module_path)
            
            # Tìm class kế thừa BaseStreamTrainer trong module
            trainer_class = None
            for attr_name in dir(trainer_module):
                attr = getattr(trainer_module, attr_name)
                if isinstance(attr, type) and issubclass(attr, BaseStreamTrainer) and attr.__name__ != "BaseStreamTrainer":
                    trainer_class = attr
                    break
                    
            if not trainer_class:
                logger.warning(f"Không tìm thấy class kế thừa BaseStreamTrainer trong {script_path}")
                continue
                
            # Khởi tạo instance
            module_variant = model_info["module"]
            try:
                trainer = trainer_class(module_name=module_variant)
            except TypeError:
                trainer = trainer_class()
            
            # Xác định cột target
            target_map = {
                "match2": "match_2_hits", "match3": "match_2_hits",
                "top2": "is_top_2",   "top3": "is_top_2",
                "combo2": "combo_2_hits", "combo3": "combo_3_hits"
            }
            target_col = target_map.get(model_info["stream"], "match_2_hits")
            
            # Chuẩn bị X, y cho 7 ngày gần nhất
            try:
                X_incremental, y_incremental = trainer.prepare_data(df_new, target_col=target_col)
            except Exception as e:
                logger.error(f"prepare_data lỗi: {e}")
                continue
            
            # Chia 6 ngày train, 1 ngày val
            X_train = X_incremental.iloc[:-1]
            y_train = y_incremental.iloc[:-1]
            X_val = X_incremental.iloc[-1:]
            y_val = y_incremental.iloc[-1:]
            
            if len(X_train) == 0 or len(X_val) == 0:
                continue
                
            # Train Incremental (xgb_model = existing_model)
            booster = existing_model.get_booster()
            
            # Phải tăng n_estimators để XGBoost có không gian mọc thêm cây mới (Incremental)
            current_trees = existing_model.n_estimators
            existing_model.n_estimators = current_trees + 10
            
            logger.info(f"🧠 Warm Start: Đang nhồi dữ liệu lottery draw mới vào bộ nhớ của {model_id} (Tăng thêm 10 cây, Total: {existing_model.n_estimators})...")
            
            existing_model.fit(
                X_train, y_train,
                eval_set=[(X_val, y_val)],
                xgb_model=booster,
                verbose=False
            )
            
            # Save đè lại
            joblib.dump(existing_model, checkpoint_path)
            
            # Cập nhật cả champion json
            existing_model.get_booster().save_model(model_info["filepath"])
            
            logger.info(f"✅ Đã lưu trí nhớ mới (Updated) cho {model_id}.")
            
        except Exception as e:
            logger.error(f"❌ Lỗi khi cập nhật {model_id}: {e}")

    logger.info("🎉 Hoàn tất quá trình Cập Nhật Hàng Ngày (The Exploiter)!")

if __name__ == "__main__":
    run_daily_update()
