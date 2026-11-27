import json
import math
import os
import shutil
import logging
import joblib
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Set

from src.mlops.pnl_resolver import resolve_sandbox_pnl
from src.data.prize_contract import settlement_version_for_stream

logger = logging.getLogger(__name__)

CACHE_DIR = Path("cache/models")
REGISTRY_PATH = CACHE_DIR / "model_registry.json"
CHAMPION_DIR = "models_champion"
# Preserve the legacy registry threshold removed during the MLOps merge.
MIN_AUC_TO_PROMOTE = 0.501


def is_model_governance_valid(model_path: str, **kwargs) -> bool:
    """Kiểm tra tính hợp lệ governance của model (alias cho is_model_audit_safe)."""
    return is_model_audit_safe(model_path, **kwargs)


def is_model_audit_safe(
    model_path: str,
    stream: str = "",
    allow_shadow: bool = False,
    quarantined_models: Optional[set] = None
) -> bool:
    """Kiểm tra model có đạt tiêu chuẩn an toàn thực chiến từ Viện Kiểm Sát Audit không.
    Dùng chung (SSoT) cho ModelRegistry và Inference Pipeline (Combo Meta serving).

    Quy tắc Live Gate nghiêm ngặt (allow_shadow=False):
    1. Không thuộc vùng cách ly (quarantine/cemetery) hoặc danh sách quarantined_models.
    2. File _audit.json phải tồn tại và đọc hợp lệ.
    3. production_safe == True và overall_status != 'FAIL', status != 'FAIL'.
    4. audit_version PHẢI CHÍNH XÁC LÀ 'v2'. (Chặn hoàn toàn None, v1, v3...).
    5. Với stream combo: settlement_version PHẢI LÀ 'ONCE_PER_DAY'.
    6. Ngày kiểm toán as_of phải tồn tại, parse được và tuổi đời <= 60 ngày.
    7. PnL kiểm toán thực tế > 0 (không cấp phép model hòa hoặc lỗ).
    """
    norm_path = model_path.replace("\\", "/")
    if "quarantine" in norm_path or "cemetery" in norm_path:
        logger.warning(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thuộc vùng cách ly (quarantine/cemetery) -> Loại khỏi danh sách Live.")
        return False

    if not allow_shadow:
        from src.mlops.preprocessing_bundle import validate_live_preprocessing
        bundle_ok, bundle_reason = validate_live_preprocessing(model_path)
        if not bundle_ok:
            logger.warning("[ModelRegistry-GOVERNANCE] %s: %s", model_path, bundle_reason)
            return False

    basename = os.path.splitext(os.path.basename(model_path))[0]
    candidate_id = os.path.splitext(os.path.basename(model_path))[0]
    is_new_bundle = os.path.exists(os.path.splitext(model_path)[0] + "_preprocessing.json")
    activation_hash = None
    if not allow_shadow:
        activation_file = os.path.join(
            os.path.dirname(model_path), f"{candidate_id}_activation.json"
        )
        if os.path.lexists(activation_file):
            try:
                if os.path.islink(activation_file):
                    return False
                with open(activation_file, "r", encoding="utf-8") as activation_stream:
                    activation = json.load(activation_stream)
                if (activation.get("candidate_id") != candidate_id
                        or activation.get("active") is not True
                        or activation.get("pending_verification") is not False
                        or not isinstance(activation.get("bundle_hash"), str)
                        or not activation["bundle_hash"].strip()):
                    logger.warning(
                        "[ModelRegistry-GOVERNANCE] %s activation chưa được xác minh; chặn Live",
                        candidate_id,
                    )
                    return False
                activation_hash = activation["bundle_hash"]
            except (OSError, ValueError, TypeError) as exc:
                logger.warning("Không đọc được activation của %s: %s", candidate_id, exc)
                return False
        elif is_new_bundle:
            logger.warning("[ModelRegistry-GOVERNANCE] %s missing activation; live denied", candidate_id)
            return False
        if is_new_bundle:
            try:
                from src.mlops.promotion_gate import resolve_candidate_bundle
                resolved = resolve_candidate_bundle(os.path.dirname(model_path), candidate_id)
                if resolved.bundle_hash != activation_hash:
                    logger.warning("[ModelRegistry-GOVERNANCE] %s current bundle hash mismatch", candidate_id)
                    return False
            except Exception as exc:
                logger.warning("[ModelRegistry-GOVERNANCE] %s cannot resolve bundle: %s", candidate_id, exc)
                return False
    if quarantined_models:
        for qm in quarantined_models:
            if qm and (basename.startswith(qm) or qm.startswith(basename)):
                logger.warning(f"[ModelRegistry-GOVERNANCE] Model {basename} thuộc danh sách quarantine cấu hình -> Loại khỏi danh sách Live.")
                return False

    audit_file = os.path.splitext(model_path)[0] + "_audit.json"
    if not os.path.exists(audit_file):
        logger.warning(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thiếu file audit -> Bị chặn (Fail-closed).")
        return False

    try:
        with open(audit_file, "r", encoding="utf-8") as af:
            audit_data = json.load(af)
        if activation_hash is not None:
            if is_new_bundle and (audit_data.get("candidate_id") != candidate_id or audit_data.get("bundle_hash") != activation_hash):
                logger.warning("[ModelRegistry-GOVERNANCE] %s missing or mismatched audit provenance", candidate_id)
                return False
            has_explicit_provenance = bool(audit_data.get("candidate_id") or "bundle_hash" in audit_data)
            if has_explicit_provenance:
                if (
                    (audit_data.get("candidate_id") and audit_data.get("candidate_id") != candidate_id)
                    or audit_data.get("bundle_hash") != activation_hash
                ):
                    logger.warning(
                        "[ModelRegistry-GOVERNANCE] %s audit/activation provenance mismatch",
                        candidate_id,
                    )
                    return False

        if audit_data.get("production_safe") is not True or audit_data.get("overall_status") == "FAIL" or audit_data.get("status") == "FAIL":
            logger.warning(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} bị Viện Kiểm Sát từ chối (production_safe: False / FAIL) -> Loại khỏi danh sách Live.")
            return False

        # F1-04a: Stream-specific settlement_version gate (MULTI_HIT_PER_NUMBER for match2, ONCE_PER_DAY for combo2/top2)
        _sv = audit_data.get("settlement_version") or audit_data.get("ledger", {}).get("settlement_version")
        _expected_sv = settlement_version_for_stream(stream or basename)
        is_combo = "combo" in stream.lower() or "cb" in stream.lower()
        if is_combo:
            if _sv != _expected_sv:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Combo model {os.path.basename(model_path)} yêu cầu settlement_version='{_expected_sv}' "
                    f"(hiện là '{_sv}') -> Loại khỏi danh sách Live."
                )
                return False
        else:
            if _sv is not None and _sv != _expected_sv:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} có settlement_version='{_sv}' "
                    f"(cần '{_expected_sv}') -> Loại khỏi danh sách Live."
                )
                return False

        # P0.1-EXT: audit_version check — CHÍNH XÁC 'v2' / 'v2.0' CHO LIVE GATE
        _av = str(audit_data.get("audit_version", "")).strip()
        if _av not in ("v2", "v2.0"):
            if not allow_shadow:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} có audit_version='{_av}' "
                    f"(yêu cầu chính xác 'v2' cho Live) -> Fail-closed: Loại khỏi danh sách Live."
                )
                return False
            logger.info(
                f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} dùng audit_version='{_av}' (chấp nhận cho shadow)."
            )

        # P0.1-EXT: Staleness check — as_of thiếu hoặc không parse được -> Fail-closed cho Live
        _as_of_str = audit_data.get("as_of") or (audit_data.get("metadata") or {}).get("as_of")
        if not _as_of_str:
            if not allow_shadow:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thiếu ngày kiểm toán as_of "
                    f"-> Fail-closed: Loại khỏi danh sách Live (chỉ cho phép khi allow_shadow=True)."
                )
                return False
            logger.info(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thiếu as_of nhưng allow_shadow=True.")
        else:
            try:
                from datetime import date as _dt_date, datetime as _dt_datetime
                _as_of = _dt_datetime.strptime(str(_as_of_str)[:10], "%Y-%m-%d").date()
                _age_days = (_dt_date.today() - _as_of).days
                if _age_days > 60:
                    logger.warning(
                        f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} audit cũ {_age_days} ngày "
                        f"(as_of={_as_of_str}) -> STALE, loại khỏi danh sách Live."
                    )
                    return False
            except Exception as _se:
                logger.warning(f"[ModelRegistry-GOVERNANCE] Không parse được as_of ({_as_of_str}): {_se} -> Fail-closed cho Live.")
                if not allow_shadow:
                    return False

        # P0.1 Check: Sandbox/Ledger PnL phải tồn tại và > 0 (không cấp phép model hòa, lỗ hoặc thiếu PnL)
        s_pnl = None
        if isinstance(audit_data.get("ledger"), dict):
            s_pnl = audit_data["ledger"].get("total_pnl")
        if s_pnl is None and isinstance(audit_data.get("sandbox_simulated"), dict):
            s_pnl = audit_data["sandbox_simulated"].get("pnl")
        if s_pnl is None and isinstance(audit_data.get("audited"), dict):
            s_pnl = audit_data["audited"].get("pnl")
        if s_pnl is None and audit_data.get("pnl") is not None:
            s_pnl = audit_data.get("pnl")

        if s_pnl is None:
            if not allow_shadow:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thiếu PnL kiểm toán hợp lệ "
                    f"-> Fail-closed: Loại khỏi danh sách Live."
                )
                return False
            logger.info(f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} thiếu PnL (chấp nhận trong shadow).")
        else:
            try:
                s_pnl_val = float(s_pnl)
                if not math.isfinite(s_pnl_val) or s_pnl_val <= 0:
                    logger.warning(
                        f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} có PnL <= 0 ({s_pnl_val}) "
                        f"-> Loại khỏi danh sách Live."
                    )
                    return False
            except (ValueError, TypeError) as _pe:
                logger.warning(
                    f"[ModelRegistry-GOVERNANCE] Model {os.path.basename(model_path)} có PnL không hợp lệ ({s_pnl}): {_pe} "
                    f"-> Loại khỏi danh sách Live."
                )
                return False
    except Exception as e:
        logger.warning(f"[ModelRegistry-GOVERNANCE] Lỗi đọc audit file {audit_file}: {e} -> Bị chặn (Fail-closed).")
        return False

    return True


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

    def save_and_promote(
        self,
        model,
        module: str,
        stream: str,
        auc_score: float,
        holdout_pnl: float = None,
        max_drawdown: float = None,
        pr_auc_lift: Optional[float] = None,
    ) -> bool:
        """
        Lưu model vào đĩa cứng với version là thời gian hiện tại.
        Nếu AUC >= MIN_AUC_TO_PROMOTE (hoặc sparse stream đạt PR-AUC lift >= 1.05),
        sao chép đè lên file 'latest' và ghi danh vào Registry.
        Trả về True nếu được Promote, False nếu chỉ lưu nháp.
        """
        # Reject malformed or non-finite gate inputs before writing model files.
        try:
            if auc_score is None or not all(
                math.isfinite(float(v)) for v in (auc_score, holdout_pnl, max_drawdown, pr_auc_lift) if v is not None
            ):
                logger.warning("[%s_%s] NOT PROMOTED: non-finite quality metric", module, stream)
                return False
        except (ValueError, TypeError):
            logger.warning("[%s_%s] NOT PROMOTED: invalid quality metric", module, stream)
            return False
        # --- TASK 11: Quality Gate ---
        if holdout_pnl is not None and holdout_pnl <= 0:
            logger.warning(f"[{module}_{stream}] NOT PROMOTED: Holdout PnL = {holdout_pnl:,}₫ (âm)")
            return False
        if max_drawdown is not None and max_drawdown > 0.30:
            logger.warning(f"[{module}_{stream}] NOT PROMOTED: Drawdown = {max_drawdown:.1%} > 30%")
            return False
        # --- Logic promote ---
        today_str = datetime.now().strftime('%Y%m%d_%H%M%S')
        model_filename = f"{module}_{stream}_{today_str}_auc{auc_score:.3f}.pkl"
        model_path = CACHE_DIR / model_filename
        
        # Save raw model
        joblib.dump(model, model_path)
        logger.info(f"💾 Đã lưu model: {model_filename}")

        # Sparse streams evaluate calibration/ranking via PR-AUC lift alongside ROC-AUC
        # (Các stream thưa đánh giá ranking theo PR-AUC lift song song với ROC-AUC)
        stream_tag = f"{module}_{stream}".lower()
        is_sparse_stream = any(tok in stream_tag for tok in ("combo", "cb2", "cb3", "top2", "top3", "match3", "sniper"))
        lift_promoted = bool(is_sparse_stream and pr_auc_lift is not None and float(pr_auc_lift) >= 1.05)

        is_promoted = False
        if auc_score >= MIN_AUC_TO_PROMOTE or lift_promoted:
            latest_filename = f"{module}_{stream}_latest.pkl"
            latest_path = CACHE_DIR / latest_filename
            
            # Hot-swap to latest
            shutil.copy(model_path, latest_path)
            
            # Update registry
            registry = self._load_registry()
            stream_key = f"{module}_{stream}"
            if stream_key not in registry["models"]:
                registry["models"][stream_key] = []

            entry = {
                "filename": model_filename,
                "auc": auc_score,
                "promoted_at": datetime.now().isoformat(),
            }
            if pr_auc_lift is not None:
                entry["pr_auc_lift"] = float(pr_auc_lift)
            registry["models"][stream_key].append(entry)
            self._save_registry(registry)
            
            logger.info(
                f"🚀 [PROMOTED] Model {stream_key} lên bản Production "
                f"(AUC = {auc_score:.4f}, PR-AUC Lift = {pr_auc_lift if pr_auc_lift is not None else 'N/A'})"
            )
            is_promoted = True
        else:
            logger.warning(
                f"⚠️ [NOT PROMOTED] Model {module}_{stream} có AUC = {auc_score:.4f} < {MIN_AUC_TO_PROMOTE} "
                f"(PR-AUC Lift = {pr_auc_lift})"
            )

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

    def load_latest_model(self, module: str, stream: str, allow_shadow: bool = False):
        """Tải model đang chạy Production.
        Ưu tiên: models_champion/*.json (XGBoost native, mới nhất)
        Fallback: cache/models/*_latest.pkl (joblib, phiên bản cũ)
        allow_shadow: False = Live Gate nghiêm ngặt (Fail-closed: bắt buộc audit_version v2, as_of hợp lệ).
                      True = Cho phép legacy models chạy shadow/sandbox evaluation.
        """
        return self._load_champion_model_safe(module, stream, allow_shadow=allow_shadow)

    get_model = load_latest_model

    def select_champion_path(self, module: str, stream: str, allow_shadow: bool = False, quarantined_models: Optional[Set[str]] = None) -> Optional[str]:
        """
        Tìm và trả về đường dẫn file champion an toàn nhất (SSoT) cho module + stream.
        Dùng chung cho cả Inference Engine và LeaderboardService để đảm bảo chân lý duy nhất.
        Không thực hiện load XGBoost Booster vào RAM (thuần metadata/resolution).
        """
        import glob as _glob

        _disabled_models = set()
        _shadow_models = set()
        try:
            tc_path = "config/trade_champions.json"
            if os.path.exists(tc_path):
                with open(tc_path, "r", encoding="utf-8") as tcf:
                    tc_data = json.load(tcf)
                if quarantined_models is None:
                    quarantined_models = set()
                    for q in tc_data.get("quarantined", []):
                        if isinstance(q, dict):
                            quarantined_models.add(q.get("model", ""))
                        elif isinstance(q, str):
                            quarantined_models.add(q)
                raw_disabled = tc_data.get("_disabled_models", {})
                if isinstance(raw_disabled, dict):
                    _disabled_models = {str(k).strip().lower() for k in raw_disabled.keys() if k}
                elif isinstance(raw_disabled, list):
                    _disabled_models = {str(k).strip().lower() for k in raw_disabled if k}
                raw_shadow = tc_data.get("shadow_models", [])
                if isinstance(raw_shadow, dict):
                    for k, v in raw_shadow.items():
                        if k:
                            _shadow_models.add(str(k).strip())
                        if isinstance(v, str) and v:
                            _shadow_models.add(v.strip())
                elif isinstance(raw_shadow, list):
                    for sm in raw_shadow:
                        if isinstance(sm, dict):
                            if sm.get("model"):
                                _shadow_models.add(str(sm["model"]).strip())
                        elif isinstance(sm, str) and sm:
                            _shadow_models.add(sm.strip())
        except Exception as e:
            logger.warning(f"[ModelRegistry] Không đọc được trade_champions.json: {e}")

        if quarantined_models is None:
            quarantined_models = set()

        stream_key_lower = f"{module}_{stream}".lower()
        if stream_key_lower in _disabled_models and not allow_shadow:
            logger.info(f"[ModelRegistry-GOVERNANCE] Stream {stream_key_lower} nằm trong _disabled_models -> Bỏ qua Live.")
            return None

        # Exclude shadow_models from LIVE selection; permit them when allow_shadow=True (Loại shadow_models khỏi Live)
        effective_excluded = set(quarantined_models)
        if not allow_shadow and _shadow_models:
            effective_excluded.update(_shadow_models)

        # 1. Tìm champion mới nhất theo module + stream (hỗ trợ .joblib, .json, .ubj và .pkl Hierarchical)
        patterns = [
            f"{CHAMPION_DIR}/*_{module}_{stream}_win_*.joblib",
            f"{CHAMPION_DIR}/*{module}*{stream}*win*.joblib",
            f"{CHAMPION_DIR}/*_{module}_{stream}_win_*.json",
            f"{CHAMPION_DIR}/*{module}*{stream}*win*.json",
            f"{CHAMPION_DIR}/*_{module}_{stream}_win_*.ubj",
            f"{CHAMPION_DIR}/*_{module}_{stream}_win_*.pkl",
            f"{CHAMPION_DIR}/*{module}*{stream}*win*.pkl",
        ]
        champion_files = []
        for pattern in patterns:
            champion_files.extend(_glob.glob(pattern))
        champion_files = list(dict.fromkeys(champion_files))

        if not champion_files:
            return None

        # Loại bỏ metadata files, macro_only, cemetery và quarantine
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
            "_regime_scaler.pkl",
            "_element_router.joblib",
            "_element_router.pkl",
            "_preprocessing.json",
            "_activation.json",
        ]
        champion_files = [
            f for f in champion_files
            if not any(f.endswith(sfx) or sfx in f for sfx in non_model_suffixes)
            and "macro_only" not in f
            and "cemetery" not in f.replace("\\", "/")
            and "quarantine" not in f.replace("\\", "/")
        ]

        if not champion_files:
            return None

        # ---------------------------------------------------------------
        # SANDBOX-FIRST SCORING (Audit-First Resolution over holdout_map)
        # ---------------------------------------------------------------
        holdout_map = self._load_holdout_pnl_map()
        score_func = lambda f: self._sandbox_pnl_score(f, holdout_map=holdout_map)

        safe_files = [
            f for f in champion_files
            if is_model_audit_safe(f, stream=stream, allow_shadow=allow_shadow, quarantined_models=effective_excluded)
        ]
        if not safe_files:
            logger.warning(f"[ModelRegistry-GOVERNANCE] CẢNH BÁO: Tất cả candidate của {module}_{stream} đều tạch Audit hoặc bị Quarantine! (NO_SAFE_MODEL) -> Dừng, không load trọng số live.")
            return None

        sorted_files = sorted(safe_files, key=score_func, reverse=True)
        top3_info = ", ".join(
            f"{os.path.basename(f)}={score_func(f):,.0f}"
            for f in sorted_files[:3]
        )
        logger.info(f"[ModelRegistry] Xep hang Sandbox PnL cho {module}_{stream}: {top3_info}")
        return sorted_files[0] if sorted_files else None

    def get_active_champion(self, stream_key: str, allow_shadow: bool = False) -> str | None:
        """SSoT query: tra ve duong dan Champion an toan nhat duoc chon cho mot stream."""
        sk = stream_key.lower().strip()
        parts = sk.split("_", 1)
        if len(parts) == 2 and parts[0] in ("m1", "m2", "m3", "m4", "m8", "a"):
            mod, st = parts[0], parts[1]
        elif "allocator" in sk:
            mod, st = "a", "allocator"
        elif "consensus" in sk:
            mod, st = "m8", "consensus"
        else:
            mod, st = "m1", sk
        return self.select_champion_path(mod, st, allow_shadow=allow_shadow)

    def get_best_model_path(
        self,
        module_or_stream_key: str,
        stream: Optional[str] = None,
        allow_shadow: bool = False,
        quarantined_models: Optional[Set[str]] = None,
    ) -> Optional[str]:
        """SSoT resolver supporting both (module, stream) and single stream_key (e.g. 'MB_m1_combo2', 'm1_match2').
        (Bộ tìm đường dẫn champion SSoT hỗ trợ cả 2 tham số module/stream lẫn 1 khóa stream_key)
        """
        if stream is not None:
            return self.select_champion_path(
                module=module_or_stream_key,
                stream=stream,
                allow_shadow=allow_shadow,
                quarantined_models=quarantined_models,
            )
        sk = str(module_or_stream_key or "").strip()
        for region_prefix in ("MB_", "MT_", "MN_", "mb_", "mt_", "mn_"):
            if sk.startswith(region_prefix):
                sk = sk[len(region_prefix):]
                break
        sk_lower = sk.lower()
        parts = sk_lower.split("_", 1)
        if len(parts) == 2 and parts[0] in ("m1", "m2", "m3", "m4", "m8", "a"):
            mod, st = parts[0], parts[1]
        elif "allocator" in sk_lower:
            mod, st = "a", "allocator"
        elif "consensus" in sk_lower:
            mod, st = "m8", "consensus"
        else:
            mod, st = "m1", sk_lower
        return self.select_champion_path(
            module=mod,
            stream=st,
            allow_shadow=allow_shadow,
            quarantined_models=quarantined_models,
        )

    def _load_champion_model_safe(self, module: str, stream: str, allow_shadow: bool = False):
        import xgboost as _xgb

        best_file = self.select_champion_path(module, stream, allow_shadow=allow_shadow)
        if not best_file:
            logger.warning(f"❌ [ModelRegistry] Không tìm thấy model an toàn (NO_SAFE_MODEL) cho {module}_{stream}")
            return None

        try:
            if best_file.endswith(".pkl"):
                from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                model = HierarchicalWrapper.load_bundle(best_file)
                logger.info(f"[ModelRegistry] Loaded champion PKL bundle: {os.path.basename(best_file)}")
            elif best_file.endswith(".joblib"):
                import joblib as _joblib
                model = _joblib.load(best_file)
                logger.info(f"[ModelRegistry] Loaded champion JOBLIB: {os.path.basename(best_file)}")
            else:
                model = _xgb.Booster()
                model.load_model(best_file)
                logger.info(f"[ModelRegistry] Loaded champion JSON: {os.path.basename(best_file)}")
            model.champion_path = best_file
            model.champion_name = os.path.basename(best_file)
            return model
        except Exception as e:
            logger.warning(f"[ModelRegistry] Cannot load champion ({best_file}): {e}")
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

    def _sandbox_pnl_score(self, f: str, holdout_map: Optional[dict] = None) -> float:
        """Trả về Sandbox PnL thực chiến để xếp hạng Champion.
        Ưu tiên 1: Delegate về SSoT pnl_resolver (Sandbox 90 ngày / OOS thực tế từ _audit.json hoặc _threshold.json).
        Ưu tiên 2: holdout_map từ cache/holdout_results.json (10Y Holdout).
        Fallback: parse Lab score từ tên file (để không crash).
        """
        if holdout_map is None:
            holdout_map = self._load_holdout_pnl_map()
        basename = os.path.splitext(os.path.basename(f))[0]
        champ_dir = os.path.dirname(f) or "models_champion"

        # Ưu tiên 1: Delegate về SSoT pnl_resolver (Audit-first)
        pnl = resolve_sandbox_pnl(basename, champion_dir=champ_dir)
        if pnl is not None:
            return float(pnl)

        # Ưu tiên 2: holdout_results.json (10Y Holdout)
        if basename in holdout_map:
            return float(holdout_map[basename])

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


if __name__ == "__main__":
    # Test khởi tạo
    registry = ModelRegistry()
    print("✅ Đã khởi tạo Model Registry thành công!")
