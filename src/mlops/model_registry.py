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
                and "cemetery" not in f.replace("\\", "/")
            ]
            
        if champion_files:
            # ---------------------------------------------------------------
            # SANDBOX-FIRST SCORING (Fix Bug: Lab score != Sandbox PnL)
            # Ưu tiên 1: Sandbox PnL thực chiến 90 ngày (từ holdout_results.json)
            # Ưu tiên 2: Sandbox PnL từ file _audit.json
            # Fallback: Lab score cắt từ tên file (giữ lại để không crash)
            # ---------------------------------------------------------------
            holdout_map = self._load_holdout_pnl_map()

            def _sandbox_pnl_score(f: str) -> float:
                """Trả về Sandbox PnL thực chiến để xếp hạng Champion.
                Tìm từ 3 nguồn theo thứ tự ưu tiên: holdout_results > audit.json > filename parse.
                """
                basename = os.path.splitext(os.path.basename(f))[0]
                # Ưu tiên 1: holdout_results.json (Sandbox PnL 10Y kiểm định chuẩn nhất)
                if basename in holdout_map:
                    return float(holdout_map[basename])
                # Ưu tiên 2: file _audit.json (Sandbox 90 ngày XGBoost thực)
                audit_file = f.replace(".json", "_audit.json").replace(".pkl", "_audit.json")
                if os.path.exists(audit_file):
                    try:
                        with open(audit_file, "r", encoding="utf-8") as af:
                            audit_data = json.load(af)
                        # Ưu tiên audited.pnl hoặc sandbox_simulated.pnl (Sandbox thực) hơn recorded.pnl (Lab)
                        sandbox_pnl = audit_data.get("audited", {}).get("pnl", None)
                        if sandbox_pnl is None:
                            sandbox_pnl = audit_data.get("sandbox_simulated", {}).get("pnl", None)
                        if sandbox_pnl is not None:
                            return float(sandbox_pnl)
                    except Exception:
                        pass
                # Fallback: parse Lab score từ tên file (giữ lại để không crash hoàn toàn)
                try:
                    lab_score = int(f.split("_win_")[-1].split(".")[0].split("_")[0])
                    logger.warning(
                        f"[ModelRegistry] FALLBACK to Lab score for {basename}: "
                        f"khong tim thay Sandbox PnL trong holdout/audit. "
                        f"Lab score={lab_score} (co the KHONG phan anh hieu suat thuc)."
                    )
                    return float(lab_score)
                except Exception:
                    return -999999.0

            def _is_audit_safe(f: str) -> bool:
                """Kiểm tra model có đạt tiêu chuẩn an toàn thực chiến từ Viện Kiểm Sát Audit không."""
                audit_file = f.replace(".json", "_audit.json").replace(".pkl", "_audit.json")
                if os.path.exists(audit_file):
                    try:
                        with open(audit_file, "r", encoding="utf-8") as af:
                            audit_data = json.load(af)
                        if audit_data.get("production_safe") is False or audit_data.get("overall_status") == "FAIL":
                            logger.warning(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(f)} bị Viện Kiểm Sát từ chối (production_safe: False / FAIL) -> Loại khỏi danh sách Live.")
                            return False
                    except Exception:
                        pass
                return True

            safe_files = [f for f in champion_files if _is_audit_safe(f)]
            if not safe_files:
                logger.warning(f"[ModelRegistry-GOVERNANCE] CẢNH BÁO: Tất cả candidate của {module}_{stream} đều tạch Audit! Dùng tạm candidate tốt nhất trong số đó.")
                safe_files = champion_files

            sorted_files = sorted(safe_files, key=_sandbox_pnl_score, reverse=True)
            top3_info = ", ".join(
                f"{os.path.basename(f)}={_sandbox_pnl_score(f):,.0f}"
                for f in sorted_files[:3]
            )
            logger.info(f"[ModelRegistry] Xep hang Sandbox PnL cho {module}_{stream}: {top3_info}")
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
                    model.champion_path = best_file
                    model.champion_name = os.path.basename(best_file)
                    return model
                except Exception as e:
                    logger.warning(f"[ModelRegistry] Cannot load champion ({best_file}): {e}")

        # 2. Fallback về ubj mới (HF-1)
        latest_ubj = CACHE_DIR / f"{module}_{stream}_latest.ubj"
        if latest_ubj.exists():
            logger.info(f"[ModelRegistry] Fallback UBJ: {latest_ubj.name}")
            model = _xgb.Booster()
            model.load_model(latest_ubj)
            model.champion_path = str(latest_ubj)
            model.champion_name = latest_ubj.name
            return model
            
        # 3. Fallback về pkl cũ
        latest_pkl = CACHE_DIR / f"{module}_{stream}_latest.pkl"
        if latest_pkl.exists():
            logger.info(f"[ModelRegistry] Fallback PKL: {latest_pkl.name}")
            model = joblib.load(latest_pkl)
            try:
                model.champion_path = str(latest_pkl)
                model.champion_name = latest_pkl.name
            except Exception:
                pass
            return model

        logger.warning(f"❌ [ModelRegistry] Không tìm thấy model nào cho {module}_{stream}")
        return None

    def _load_holdout_pnl_map(self) -> dict:
        """Đọc cache/holdout_results.json và trả về {model_name: sandbox_pnl}.
        Dùng để xếp hạng Champion theo Sandbox PnL thực chiến thay vì Lab score.
        Tự động cập nhật mỗi khi có Champion mới được train và promote vào holdout_results.
        """
        holdout_path = "cache/holdout_results.json"
        result = {}
        if not os.path.exists(holdout_path):
            return result
        try:
            with open(holdout_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for champ in data.get("champions", []):
                name = champ.get("name", "")
                # net_pnl la Sandbox PnL da kiem dinh, uu tien nhat
                pnl = None
                for k in ("net_pnl", "wfo_holdout_pnl", "oos_pnl", "pnl"):
                    val = champ.get(k)
                    if val is not None:
                        try:
                            pnl = float(val)
                            break
                        except (ValueError, TypeError):
                            continue
                if pnl is None:
                    pnl = 0.0
                if name:
                    result[name] = pnl
        except Exception as e:
            logger.warning(f"[ModelRegistry] Khong doc duoc holdout_results.json: {e}")
        return result

if __name__ == "__main__":
    # Test khởi tạo
    registry = ModelRegistry()
    print("✅ Đã khởi tạo Model Registry thành công!")
