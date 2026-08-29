import json
import os
import shutil
import logging
from datetime import datetime
from pathlib import Path
import joblib

logger = logging.getLogger(__name__)

CACHE_DIR = Path("cache/models")
REGISTRY_PATH = CACHE_DIR / "model_registry.json"
MIN_AUC_TO_PROMOTE = 0.501

class ModelRegistry:
    """
    Quản lý kho model (Model Registry).
    Chỉ Promote các model XGBoost có chỉ số AUC trên tập Holdout thỏa mãn ngưỡng tối thiểu (vd > 0.52).
    Hỗ trợ dọn dẹp các model quá cũ để tiết kiệm dung lượng đĩa cứng.
    """
    def __init__(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        if not REGISTRY_PATH.exists():
            with open(REGISTRY_PATH, 'w', encoding='utf-8') as f:
                json.dump({"models": {}, "last_updated": datetime.now().isoformat()}, f)

    def _load_registry(self) -> dict:
        try:
            with open(REGISTRY_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            logger.error(f"Lỗi đọc Registry: {e}. Đang khôi phục bản trắng...")
            return {"models": {}, "last_updated": datetime.now().isoformat()}

    def _save_registry(self, data: dict):
        data["last_updated"] = datetime.now().isoformat()
        temp_path = REGISTRY_PATH.with_suffix(".json.tmp")
        try:
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
            os.replace(temp_path, REGISTRY_PATH)
        except Exception as e:
            logger.error(f"Lỗi ghi Registry: {e}")

    def save_and_promote(self, model, module: str, stream: str, auc_score: float, holdout_pnl: float = None, max_drawdown: float = None) -> bool:
        """
        Lưu model vào đĩa cứng với version là thời gian hiện tại.
        Nếu AUC >= MIN_AUC_TO_PROMOTE, sao chép đè lên file 'latest' và ghi danh vào Registry.
        Trả về True nếu được Promote, False nếu chỉ lưu nháp.
        """
        # --- TASK 11: Quality Gate ---
        if holdout_pnl is not None and holdout_pnl <= 0:
            logger.warning(f"[{module}_{stream}] NOT PROMOTED: Holdout PnL = {holdout_pnl:,}₫ (âm)")
            return False
        if max_drawdown is not None and max_drawdown > 0.30:
            logger.warning(f"[{module}_{stream}] NOT PROMOTED: Drawdown = {max_drawdown:.1%} > 30%")
            return False
        # --- Logic promote cũ giữ nguyên từ đây ---
        today_str = datetime.now().strftime('%Y%m%d_%H%M%S')
        model_filename = f"{module}_{stream}_{today_str}_auc{auc_score:.3f}.pkl"
        model_path = CACHE_DIR / model_filename
        
        # Save raw model
        joblib.dump(model, model_path)
        logger.info(f"💾 Đã lưu model: {model_filename}")

        is_promoted = False
        if auc_score >= MIN_AUC_TO_PROMOTE:
            latest_filename = f"{module}_{stream}_latest.pkl"
            latest_path = CACHE_DIR / latest_filename
            
            # Hot-swap to latest
            shutil.copy(model_path, latest_path)
            
            # Update registry
            registry = self._load_registry()
            stream_key = f"{module}_{stream}"
            if stream_key not in registry["models"]:
                registry["models"][stream_key] = []
                
            registry["models"][stream_key].append({
                "filename": model_filename,
                "auc": auc_score,
                "promoted_at": datetime.now().isoformat()
            })
            self._save_registry(registry)
            
            logger.info(f"🚀 [PROMOTED] Model {stream_key} lên bản Production (AUC = {auc_score:.4f})")
            is_promoted = True
        else:
            logger.warning(f"⚠️ [NOT PROMOTED] Model {module}_{stream} có AUC = {auc_score:.4f} < {MIN_AUC_TO_PROMOTE}")

        self._cleanup_old_models(module, stream, keep=7)
        return is_promoted

    def _cleanup_old_models(self, module: str, stream: str, keep: int = 7):
        """Giữ lại `keep` bản model gần nhất cho từng stream để tránh đầy ổ cứng"""
        registry = self._load_registry()
        stream_key = f"{module}_{stream}"
        
        if stream_key in registry["models"]:
            history = registry["models"][stream_key]
            if len(history) > keep:
                # Tìm các file cũ cần xóa
                to_delete = history[:-keep]
                registry["models"][stream_key] = history[-keep:]
                
                for item in to_delete:
                    old_file = CACHE_DIR / item["filename"]
                    if old_file.exists():
                        os.remove(old_file)
                        logger.info(f"🗑️ Đã dọn dẹp model cũ: {item['filename']}")
                        
                self._save_registry(registry)

    def load_latest_model(self, module: str, stream: str):
        """Tải model đang chạy Production.
        Ưu tiên: models_champion/*.json (XGBoost native, mới nhất)
        Fallback: cache/models/*_latest.pkl (joblib, phiên bản cũ)
        """
        import glob as _glob
        import xgboost as _xgb

        # 1. Tìm champion mới nhất theo module + stream (hỗ trợ cả .json native và .pkl Hierarchical)
        patterns = [
            f"models_champion/*_{module}_{stream}_win_*.json",
            f"models_champion/*{module}*{stream}*win*.json",
            f"models_champion/*_{module}_{stream}_win_*.pkl",
            f"models_champion/*{module}*{stream}*win*.pkl",
        ]
        champion_files = []
        for pattern in patterns:
            champion_files.extend(_glob.glob(pattern))

        if champion_files:
            # Loại bỏ metadata files và macro_only fallback
            non_model_suffixes = [
                "_threshold.json",
                "_audit.json",
                "_xai_importance.json",
                "_calibration.json",
                "_encode_maps.json",
                "_equity_curve.json",
                "_golden.json",
                "_strategy.json",
                "_pnl_report.json",
                "_oos_audit.jsonl",
                "_pca_encoder.pkl",
            ]
            champion_files = [
                f for f in champion_files 
                if not any(f.endswith(sfx) or sfx in f for sfx in non_model_suffixes) 
                and "macro_only" not in f
            ]
            
        if champion_files:
            # Chọn file có PnL cao nhất từ tên file, thử lần lượt từng candidate
            def _pnl(f):
                try:
                    return int(f.split("_win_")[-1].split(".")[0].split("_")[0])
                except:
                    return -999999
            sorted_files = sorted(champion_files, key=_pnl, reverse=True)
            for best_file in sorted_files:
                try:
                    if best_file.endswith(".pkl"):
                        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                        model = HierarchicalWrapper.load_bundle(best_file)
                        logger.info(f"[ModelRegistry] Loaded champion PKL bundle: {os.path.basename(best_file)}")
                    else:
                        model = _xgb.Booster()
                        model.load_model(best_file)
                        logger.info(f"[ModelRegistry] Loaded champion JSON: {os.path.basename(best_file)}")
                    return model
                except Exception as e:
                    logger.warning(f"[ModelRegistry] Cannot load champion ({best_file}): {e}")

        # 2. Fallback về ubj mới (HF-1)
        latest_ubj = CACHE_DIR / f"{module}_{stream}_latest.ubj"
        if latest_ubj.exists():
            logger.info(f"♻️ [ModelRegistry] Fallback UBJ: {latest_ubj.name}")
            model = _xgb.Booster()
            model.load_model(latest_ubj)
            return model
            
        # 3. Fallback về pkl cũ
        latest_pkl = CACHE_DIR / f"{module}_{stream}_latest.pkl"
        if latest_pkl.exists():
            logger.info(f"♻️ [ModelRegistry] Fallback PKL: {latest_pkl.name}")
            return joblib.load(latest_pkl)

        logger.warning(f"❌ [ModelRegistry] Không tìm thấy model nào cho {module}_{stream}")
        return None

if __name__ == "__main__":
    # Test khởi tạo
    registry = ModelRegistry()
    print("✅ Đã khởi tạo Model Registry thành công!")
