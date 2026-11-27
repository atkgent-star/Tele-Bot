"""
post_promote_hook.py — Resumable Post-Promote Pipeline (v1.0)
=============================================================
Được gọi TỰ ĐỘNG sau khi promote champion vào models_champion/.
Chạy 4 stages: holdout_refresh → audit → quarantine_check → inference
Tính chất: Resumable (tiếp tục từ stage bị crash), Idempotent (no double-run).
"""
import os
import sys
import json
import logging
import subprocess
from datetime import datetime
from pathlib import Path

from filelock import Timeout

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
logger = logging.getLogger(__name__)

from src.mlops.pipeline_state import (
    next_pending_stage, mark_stage, get_lock, STAGES,
    _hash_to_model_name, load_state
)


def _alert_telegram(message: str):
    """Gửi cảnh báo pipeline qua Telegram."""
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(f"🔴 [POST-PROMOTE HOOK]\n{message}")
    except Exception as e:
        logger.warning(f"Không gửi được Telegram: {e}")


def _quarantine_model(model_name: str):
    """Bỏ tick model khỏi config/trade_champions.json + ghi log quarantine."""
    from src.mlops.pipeline_state import _atomic_write
    config_path = str(ROOT / "config" / "trade_champions.json")
    if not os.path.exists(config_path):
        logger.warning(f"[QUARANTINE] Không tìm thấy {config_path}")
        return
    try:
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)
        selected = cfg.get("selected_models", [])
        if model_name in selected:
            selected.remove(model_name)
        cfg["selected_models"] = selected
        # --- BUG FIX: Idempotency guard — chỉ append nếu chưa có trong danh sách ---
        existing_quarantined = {q["model"] for q in cfg.get("quarantined", [])}
        if model_name not in existing_quarantined:
            cfg.setdefault("quarantined", []).append({
                "model": model_name,
                "quarantined_at": __import__("datetime").datetime.now().isoformat(),
                "reason": "audit_fail_post_promote"
            })
        else:
            logger.warning(f"[QUARANTINE] {model_name} đã có trong danh sách cách ly — bỏ qua duplicate")
        _atomic_write(config_path, cfg)
        logger.warning(f"[QUARANTINE] {model_name} đã bị bỏ tick khỏi trade_champions.json")
    except Exception as e:
        logger.error(f"[QUARANTINE] Lỗi khi quarantine {model_name}: {e}")


def _stage_holdout_refresh(champion_hash: str):
    """Stage 1: Refresh holdout_results.json sau promote."""
    subprocess.run(
        [sys.executable, "-m", "src.scripts.report_mlops_v2_top10"],
        cwd=str(ROOT), check=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)}
    )


def _stage_audit(champion_hash: str):
    """Stage 2: Chạy audit cho champion trong 2 giờ qua."""
    subprocess.run(
        [sys.executable, "-m", "src.pipeline.daily_champion_auditor",
         "--daily", "--since-hours", "2"],
        cwd=str(ROOT), check=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONPATH": str(ROOT)}
    )


def _stage_quarantine_check(champion_hash: str):
    """Stage 3: Đọc kết quả audit, quarantine nếu FAIL."""
    try:
        model_name = _hash_to_model_name(champion_hash, root_dir=str(ROOT))
        audit_file = ROOT / "models_champion" / f"{model_name}_audit.json"
        if audit_file.exists():
            data = json.loads(audit_file.read_text(encoding="utf-8"))
            if data.get("status") == "FAIL":
                _quarantine_model(model_name)
                raise RuntimeError(
                    f"Model {model_name} audit FAIL (bugs={data.get('bug_patterns')}) "
                    f"— đã quarantine, dừng pipeline"
                )
    except RuntimeError:
        raise
    except Exception as e:
        logger.warning(f"[QUARANTINE_CHECK] Không đọc được audit result: {e} — bỏ qua")


def _stage_onnx_export(champion_hash: str):
    """
    Stage 3 (BUG-SP56-001 fix): Export ONNX INT8 sau audit, trước quarantine_check.
    Không block pipeline nếu ONNX export fail — chỉ ghi log cảnh báo.
    validation_X/y=None vì không có data tại promote time → skip calibration parity.
    n_features được đọc tự động từ model.feature_names (XGBoost native API).
    """
    try:
        from src.mlops.onnx_exporter import export_champion_to_onnx
        import xgboost as xgb

        model_name = _hash_to_model_name(champion_hash, root_dir=str(ROOT))
        if not model_name:
            logger.warning(f"[ONNX-EXPORT] Không tìm thấy model_name cho hash={champion_hash} — bỏ qua")
            return

        onnx_out = str(ROOT / "models_champion" / f"{model_name}.onnx")
        json_path = str(ROOT / "models_champion" / f"{model_name}.json")
        if not os.path.exists(json_path):
            for _alt_ext in (".joblib", ".pkl"):
                _alt_path = str(ROOT / "models_champion" / f"{model_name}{_alt_ext}")
                if os.path.exists(_alt_path):
                    export_champion_to_onnx(
                        json_path=_alt_path,
                        output_path=onnx_out,
                        n_features=0,
                        validation_X=None,
                        validation_y=None,
                    )
                    logger.info(f"[ONNX-EXPORT] SKIPPED_NON_XGBOOST cho {model_name}{_alt_ext}")
                    return
            logger.warning(f"[ONNX-EXPORT] Không tìm thấy {json_path} — bỏ qua ONNX export")
            return

        # Đọc n_features từ model.feature_names (XGBoost native)
        try:
            _b = xgb.Booster()
            _b.load_model(json_path)
            n_features = len(_b.feature_names) if _b.feature_names else None
            del _b
        except Exception as _fe:
            logger.warning(f"[ONNX-EXPORT] Không đọc được feature_names: {_fe} — bỏ qua")
            return

        if n_features is None or n_features == 0:
            logger.warning(f"[ONNX-EXPORT] feature_names rỗng cho {model_name} — bỏ qua")
            return

        # Convention: output ONNX luôn đặt tại models_champion/{model_name}.onnx
        # để _resolve_model_for_audit() tìm được chính xác (BUG-SP56-003 contract)
        ok = export_champion_to_onnx(
            json_path=json_path,
            output_path=onnx_out,
            n_features=n_features,
            validation_X=None,  # Không có data tại promote time → skip ECE check
            validation_y=None,
        )
        if ok:
            logger.info(f"[ONNX-EXPORT] ✅ Export thành công: {onnx_out}")
        else:
            logger.warning(f"[ONNX-EXPORT] Export FAIL hoặc CALIBRATION_DRIFT cho {model_name} — giữ FP32 cho production")
    except ImportError as _ie:
        logger.warning(f"[ONNX-EXPORT] Thiếu dependency (onnxmltools/skl2onnx?): {_ie} — bỏ qua")
    except Exception as e:
        # KHÔNG raise — ONNX export failure tuyệt đối không được block promote pipeline
        logger.warning(f"[ONNX-EXPORT] Lỗi không mong đợi: {e} — pipeline tiếp tục")


def _stage_cio_update(champion_hash: str):
    """
    Stage CIO (BUG-CIO-001 fix): Recalibrate P_abs từ OOS audit sau promote.
    Đảm bảo cache/cio_confidence_thresholds.json luôn được làm mới khi có Champion mới.
    Không block pipeline nếu CIO Advisor gặp ngoại lệ.
    """
    try:
        from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor
        advisor = CIOConfidenceAdvisor()
        results = advisor.run_full_advisory()
        logger.info(f"[CIO-UPDATE] ✅ Đã cập nhật P_abs cho {len(results)} streams từ OOS Audit")
    except Exception as e:
        logger.warning(f"[CIO-UPDATE] Cảnh báo lỗi cập nhật P_abs: {e} — pipeline tiếp tục")


def verify_candidate_inference(
    candidate_id: str,
    bundle_hash: str = "",
    run_id: str = None,
    champion_dir: str = "models_champion",
    timeout: int = 600
) -> dict:
    """
    Cổng kiểm định Live Inference dùng chung cho cả Auto và Manual Promotion (AC-07 Contract).
    - Chạy ml_inference_runner trong verification_mode cô lập
    - KHÔNG bỏ qua khi ngày khóa: candidate vẫn phải chạy predict và sinh xác suất,
      nhưng đầu ra lưu artifact tạm, DB sản xuất được bảo toàn 100%.
    - Đọc và thẩm định receipt thực tế từ đĩa:
      + Bắt buộc có receipt file
      + Khớp candidate_id, bundle_hash (nếu có), run_id
      + target_predicted == True
      + status thuộc ("VERIFIED", "VERIFIED_LOCKED_DAY", "SIGNALS_COMMITTED", "SUCCESS_GENERATED")
      + TUYỆT ĐỐI không coi None hoặc exit code 0 là bằng chứng thành công.
    """
    if not candidate_id:
        raise ValueError("candidate_id là bắt buộc để xác minh inference")

    # Resolve bundle hash nếu chưa truyền vào
    if not bundle_hash:
        try:
            from src.mlops.promotion_gate import resolve_candidate_bundle
            manifest = resolve_candidate_bundle(champion_dir, candidate_id)
            bundle_hash = manifest.bundle_hash
        except Exception as _b_err:
            logger.warning(f"[VERIFY-GATE] Không thể resolve bundle manifest cho {candidate_id}: {_b_err}")

    c_run_id = run_id or f"verif_{candidate_id}_{int(datetime.now().timestamp())}"
    receipt_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
    os.makedirs(receipt_dir, exist_ok=True)
    receipt_path = os.path.join(receipt_dir, f"receipt_{c_run_id}.json")
    latest_rec_path = os.path.join(receipt_dir, "latest_receipt.json")

    for _p in (receipt_path, latest_rec_path):
        if os.path.exists(_p):
            try:
                os.remove(_p)
            except Exception:
                pass

    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT),
        "INFERENCE_TARGET_CANDIDATE": candidate_id,
        "INFERENCE_TARGET_HASH": bundle_hash or "",
        "INFERENCE_RUN_ID": c_run_id,
        "INFERENCE_FORCE": "0",
        "INFERENCE_RECEIPT_DIR": receipt_dir,
    }

    try:
        subprocess.run(
            [sys.executable, "-m", "src.scripts.ml_inference_runner"],
            cwd=str(ROOT),
            check=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            env=env
        )
    except subprocess.CalledProcessError as _cpe:
        logger.error(f"[VERIFY-GATE] Subprocess runner lỗi exit {_cpe.returncode} cho candidate {candidate_id}")
        raise RuntimeError(f"Subprocess runner exit non-zero: {_cpe.returncode}") from _cpe
    except Exception as _e:
        logger.error(f"[VERIFY-GATE] Ngoại lệ khi chạy subprocess cho {candidate_id}: {_e}")
        raise

    # Đọc receipt file thực tế từ đĩa (KHÔNG coi exit 0 là bằng chứng)
    chosen_receipt = receipt_path if os.path.exists(receipt_path) else (latest_rec_path if os.path.exists(latest_rec_path) else None)
    if not chosen_receipt or not os.path.exists(chosen_receipt):
        raise RuntimeError(f"Subprocess hoàn tất nhưng KHÔNG tìm thấy inference receipt cho candidate {candidate_id}")

    try:
        with open(chosen_receipt, "r", encoding="utf-8") as rf:
            rec_data = json.load(rf)
    except Exception as _jf:
        raise RuntimeError(f"File receipt cho {candidate_id} bị hỏng hoặc không phải JSON hợp lệ: {_jf}") from _jf

    rec_status = rec_data.get("status")
    rec_cand = rec_data.get("candidate_id")
    rec_hash = rec_data.get("bundle_hash")
    rec_run = rec_data.get("run_id")
    target_pred = rec_data.get("target_predicted", False)

    # Thẩm định provenance
    if not rec_run or rec_run != c_run_id:
        raise RuntimeError(f"Receipt provenance sai lệch run_id: '{rec_run}' != '{c_run_id}'")
    if rec_cand != candidate_id:
        raise RuntimeError(f"Receipt provenance sai lệch candidate: '{rec_cand}' != '{candidate_id}'")
    if bundle_hash and rec_hash != bundle_hash:
        raise RuntimeError(f"Receipt provenance sai lệch bundle_hash: '{rec_hash}' != '{bundle_hash}'")
    if not target_pred:
        raise RuntimeError(f"Candidate {candidate_id} dự báo thất bại (target_predicted=False): status={rec_status}, reason={rec_data.get('reason')}")
    if rec_status not in ("VERIFIED", "VERIFIED_LOCKED_DAY", "SIGNALS_COMMITTED", "SUCCESS_GENERATED"):
        raise RuntimeError(f"Trạng thái receipt không hợp lệ cho {candidate_id}: {rec_status} ({rec_data.get('reason')})")

    logger.info(f"[VERIFY-GATE] ✅ Candidate {candidate_id} xác minh inference thành công (status={rec_status}, signals={rec_data.get('signals_count', 0)})")
    return rec_data


def _stage_inference(champion_hash: str):
    """
    Stage 5: Chạy inference sinh số trade với champion mới.
    Nếu có champion_hash: Sử dụng verify_candidate_inference để kiểm định candidate tường minh.
    Nếu không có champion_hash: chạy generic theo telegram_sent_at guard.
    """
    if champion_hash:
        return verify_candidate_inference(candidate_id=champion_hash)

    import datetime as _dt
    from src.data.database import SessionLocal, ModelSignal

    # Xác định ngày inference mục tiêu
    try:
        from src.data.database import DailyDraw
        db_check = SessionLocal()
        try:
            last_draw = db_check.query(DailyDraw).order_by(DailyDraw.date.desc()).first()
            if last_draw and last_draw.date:
                target_date = (
                    _dt.datetime.strptime(str(last_draw.date), '%Y-%m-%d')
                    + _dt.timedelta(days=1)
                ).strftime('%Y-%m-%d')
            else:
                target_date = _dt.date.today().isoformat()
        finally:
            db_check.close()
    except Exception as e:
        logger.warning(f"[INFERENCE-GUARD] Không query được last_draw: {e} — dùng today()")
        target_date = _dt.date.today().isoformat()

    # Kiểm tra trạng thái signal theo telegram_sent_at
    db_guard = SessionLocal()
    try:
        existing = db_guard.query(ModelSignal).filter(
            ModelSignal.date == target_date,
            ModelSignal.region == "MB",
            ModelSignal.status.in_(["PENDING", "NO_TRADE"])
        ).all()
        telegram_locked = existing and all(s.telegram_sent_at is not None for s in existing)
    finally:
        db_guard.close()

    if not existing:
        logger.info(f"[POST-PROMOTE] Chưa có signal cho {target_date} → chạy inference.")
    elif telegram_locked:
        logger.info(
            f"[POST-PROMOTE] ✅ Signal ngày {target_date} đã gửi Telegram "
            f"(telegram_sent_at đã khóa). Bỏ qua để tránh nhầm lẫn cho user."
        )
        return
    else:
        logger.info(
            f"[POST-PROMOTE] ⚡ Champion mới! Kích hoạt inference cập nhật cho ngày {target_date} "
            f"({len(existing)} records hiện hữu)..."
        )

    # Chạy subprocess inference
    try:
        subprocess.run(
            [sys.executable, "-m", "src.scripts.ml_inference_runner"],
            cwd=str(ROOT), check=True,
            encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONPATH": str(ROOT)}
        )
        logger.info(f"[POST-PROMOTE] ✅ Inference thành công cho ngày {target_date}.")
    except Exception as _inf_err:
        logger.error(
            f"[POST-PROMOTE] ❌ Inference thất bại cho ngày {target_date}: {_inf_err}. "
            f"Toàn bộ signal cũ vẫn được bảo toàn nguyên vẹn trong DB."
        )
        raise


def _stage_activation_verify(champion_hash: str):
    """
    Stage 6 (REC-21 / BUG-P2): Xác thực activation & provenance, ghi _activation.json cho live trading.
    """
    model_name = _hash_to_model_name(champion_hash)
    if not model_name:
        logger.warning(f"[ACTIVATION-VERIFY] Không tìm thấy tên model cho hash {champion_hash}")
        return

    from src.mlops.promotion_gate import resolve_candidate_bundle
    from src.mlops.promotion_service import set_candidate_activation_state

    resolved = resolve_candidate_bundle("models_champion", model_name)
    b_hash = resolved.bundle_hash

    # Kiểm tra audit file nếu có
    audit_file = ROOT / "models_champion" / f"{model_name}_audit.json"
    if audit_file.exists():
        try:
            with open(audit_file, "r", encoding="utf-8") as af:
                audit_data = json.load(af)
            if not audit_data.get("candidate_id") or not audit_data.get("bundle_hash"):
                audit_data["candidate_id"] = model_name
                audit_data["bundle_hash"] = b_hash
                with open(audit_file, "w", encoding="utf-8") as af:
                    json.dump(audit_data, af, indent=2)
        except Exception as e_aud:
            logger.warning(f"[ACTIVATION-VERIFY] Không cập nhật được provenance cho {model_name}_audit.json: {e_aud}")

    skip_infer = os.environ.get("SKIP_POST_PROMOTE_INFERENCE_TEST", "0") == "1"
    if not skip_infer:
        try:
            run_post_promote_inference(model_name, bundle_hash=b_hash, champion_dir="models_champion")
            infer_ok = True
        except Exception as exc:
            logger.warning(f"[ACTIVATION-VERIFY] Inference verification failed: {exc}")
            infer_ok = False
    else:
        infer_ok = True

    if infer_ok:
        set_candidate_activation_state("models_champion", model_name, active=True, pending_verification=False, bundle_hash=b_hash)
        logger.info(f"✅ [ACTIVATION-VERIFY] Đã kích hoạt {model_name} thành công với bundle_hash={b_hash}")
    else:
        set_candidate_activation_state("models_champion", model_name, active=False, pending_verification=True, bundle_hash=b_hash)
        raise RuntimeError(f"Activation verification failed for candidate {model_name}")


_STAGE_RUNNERS = {
    "holdout_refresh":  _stage_holdout_refresh,
    "audit":            _stage_audit,
    "onnx_export":      _stage_onnx_export,      # BUG-SP56-001 fix: nối dây ONNX exporter
    "cio_update":       _stage_cio_update,       # BUG-CIO-001 fix: recalibrate P_abs tự động
    "quarantine_check": _stage_quarantine_check,
    "activation_verify": _stage_activation_verify,
}


def run_post_promote_inference(champion_hash: str, bundle_hash: str = "", champion_dir: str = "models_champion") -> dict:
    """
    T2.7: Cổng kiểm định Live Inference dùng chung cho cả Auto và Manual Promotion.
    Bắt buộc kiểm tra receipt thực tế, cấm coi None hoặc subprocess exit 0 là thành công.
    """
    return verify_candidate_inference(
        candidate_id=champion_hash,
        bundle_hash=bundle_hash,
        champion_dir=champion_dir
    )


def run_post_promote_hook(champion_hash: str):
    """
    Resumable post-promote pipeline.
    - Nếu crash ở stage N -> restart tiếp tục từ stage N (không chạy lại từ đầu).
    - Idempotent: gọi 2 lần song song -> lần 2 no-op (file lock).
    - Default-safe: champion không được trade cho đến khi pipeline hoàn tất.
    """
    logger.info(f"[POST-PROMOTE] Bắt đầu pipeline cho champion_hash={champion_hash}")
    failed_stage = None
    last_err = None
    try:
        with get_lock(champion_hash):
            while (stage := next_pending_stage(champion_hash)) is not None:
                logger.info(f"[POST-PROMOTE] Đang chạy stage: {stage}")
                try:
                    mark_stage(champion_hash, stage, "running")
                    _STAGE_RUNNERS[stage](champion_hash)
                    mark_stage(champion_hash, stage, "done")
                    logger.info(f"[POST-PROMOTE] ✅ Stage '{stage}' hoàn tất")
                except Exception as e:
                    failed_stage = stage
                    last_err = str(e)
                    mark_stage(champion_hash, stage, "failed")
                    msg = f"Pipeline stuck tại stage='{stage}' hash={champion_hash}: {e}"
                    logger.error(f"[POST-PROMOTE] ❌ {msg}")
                    _alert_telegram(msg)
                    break  # Dừng, không bỏ qua stage lỗi
            else:
                logger.info(f"[POST-PROMOTE] ✅ Toàn bộ pipeline hoàn tất cho {champion_hash}")
                return {"status": "DONE", "failed_stage": None, "error": None}
    except Timeout:
        logger.info(
            f"[POST-PROMOTE] Hook {champion_hash} đang chạy ở process khác "
            f"— idempotency guard kích hoạt, bỏ qua."
        )
        return {"status": "BUSY", "failed_stage": None, "error": "LOCK_TIMEOUT"}

    return {"status": "FAILED", "failed_stage": failed_stage, "error": last_err}


def notify_inference_server_reload(port: int = None) -> bool:
    """
    C3 fix: Gửi tín hiệu POST /reload tới InferenceServer sau khi promote thành công.
    Timeout 5s. Lỗi reload KHÔNG được chặn promote pipeline.
    """
    import requests as _req
    _reload_port = port or int(os.environ.get("INFERENCE_SERVER_PORT", "17820"))
    url = f"http://127.0.0.1:{_reload_port}/reload"
    try:
        resp = _req.post(url, timeout=5)
        if resp.ok:
            logger.info(f"[PostPromote] InferenceServer reload thành công: {resp.json()}")
            return True
        else:
            logger.warning(f"[PostPromote] InferenceServer reload HTTP {resp.status_code}")
            return False
    except Exception as e:
        logger.warning(f"[PostPromote] InferenceServer reload thất bại (server có thể chưa chạy): {e}")
        return False


def run_post_promote_hook_locked(champion_hash: str, trigger_reload: bool = False) -> dict:
    """
    Task 55.10 (C2): Unified locked wrapper cho post_promote_hook (Governance Hook).
    Đảm bảo tất cả các luồng promote (Local, Autonomous, API) đều qua hook này.
    Tách biệt governance hook khỏi server reload: chỉ reload nếu trigger_reload=True.
    (Mặc định False: server reload được kích hoạt SAU KHI candidate publish active=True).
    """
    res = run_post_promote_hook(champion_hash)
    if trigger_reload and isinstance(res, dict) and res.get("status") == "DONE":
        notify_inference_server_reload()
    return res
