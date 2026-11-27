# -*- coding: utf-8 -*-
"""
ONNX Exporter: XGBoost Champion → ONNX INT8.
BẮT BUỘC: Validate calibration parity trước khi cho phép InferenceServer serve bản ONNX.
Chạy từ post_promote_hook.py sau khi promote thành công.
"""
import os
import json
import logging
import numpy as np

logger = logging.getLogger(__name__)

# C2 fix: Threshold ECE delta tối đa chấp nhận được
_MAX_ECE_DELTA = float(os.environ.get("ONNX_MAX_ECE_DELTA", "0.005"))


def _predict_fp32(path, X):
    import xgboost as xgb
    b = xgb.Booster()
    b.load_model(path)
    return b.predict(xgb.DMatrix(X.astype("float32")))


def _predict_onnx(path, X):
    import onnxruntime as rt
    sess = rt.InferenceSession(path, providers=["CPUExecutionProvider"])
    input_name = sess.get_inputs()[0].name
    probs = sess.run(None, {input_name: X.astype("float32")})[1]
    return probs[:, 1]


def _compute_ece(probs, labels, n_bins=10):
    bins = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (probs >= lo) & (probs < hi)
        if mask.sum() == 0:
            continue
        acc = labels[mask].mean()
        conf = probs[mask].mean()
        ece += mask.mean() * abs(acc - conf)
    return ece


def validate_onnx_calibration_parity(
    fp32_path: str,
    onnx_path: str,
    validation_X,
    validation_y,
    max_ece_delta: float = _MAX_ECE_DELTA,
) -> bool:
    """
    C2 fix: Xác nhận ECE của ONNX INT8 không lệch quá ngưỡng so với FP32 gốc.
    Bắt buộc sau export — bảo vệ Isotonic Calibration đã fit ở Sprint 55.
    """
    try:
        fp32_probs = _predict_fp32(fp32_path, validation_X)
        onnx_probs = _predict_onnx(onnx_path, validation_X)
        ece_fp32 = _compute_ece(fp32_probs, validation_y)
        ece_onnx = _compute_ece(onnx_probs, validation_y)
        delta = abs(ece_onnx - ece_fp32)
        logger.info(
            f"[Calibration Parity] ECE FP32={ece_fp32:.4f}, ONNX={ece_onnx:.4f}, "
            f"delta={delta:.4f} (max allowed={max_ece_delta})"
        )
        return delta <= max_ece_delta
    except Exception as e:
        logger.warning(f"[Calibration Parity] Không thể validate: {e}")
        return False  # Fail-safe: coi như không hợp lệ


def export_champion_to_onnx(
    json_path: str,
    output_path: str,
    n_features: int,
    validation_X=None,
    validation_y=None,
) -> bool:
    """
    Xuất XGBoost JSON → ONNX INT8.
    Trả về True nếu thành công VÀ calibration parity OK.
    KHÔNG block promote nếu fail — chỉ ghi trạng thái vào cache/onnx_export_status.json.
    """
    status_path = "cache/onnx_export_status.json"
    _champion_name = os.path.basename(json_path)

    def _update_status(state: str, detail: str = "", onnx_path: str = ""):
        """M3 fix + BUG-SP56-003 fix: Ghi audit log, lưu onnx_path khi SUCCESS."""
        os.makedirs("cache", exist_ok=True)
        try:
            existing = {}
            if os.path.exists(status_path):
                with open(status_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            from datetime import datetime
            record = {
                "state": state,
                "detail": detail,
                "updated_at": datetime.now().isoformat(),
            }
            if onnx_path:
                record["onnx_path"] = onnx_path  # BUG-SP56-003: lưu đường dẫn thực tế
            existing[_champion_name] = record
            with open(status_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"[ONNX Export] Không ghi được status: {e}")

    try:
        if str(json_path).lower().endswith((".joblib", ".pkl")):
            _update_status("SKIPPED_NON_XGBOOST", f"Non-XGBoost artifact skipped: {os.path.basename(json_path)}")
            logger.info(f"[ONNX Export] SKIPPED_NON_XGBOOST: {os.path.basename(json_path)}")
            return False
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"Model JSON không tồn tại: {json_path}")

        import xgboost as xgb
        import onnxmltools
        from skl2onnx.common.data_types import FloatTensorType
        import onnx
        from onnxruntime.quantization import quantize_dynamic, QuantType

        booster = xgb.Booster()
        booster.load_model(json_path)

        initial_types = [("input", FloatTensorType([None, n_features]))]
        onnx_model = onnxmltools.convert_xgboost(
            booster, initial_types=initial_types, target_opset=15
        )

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        fp32_path = output_path.replace(".onnx", ".fp32.onnx")
        onnx.save(onnx_model, fp32_path)

        quantize_dynamic(fp32_path, output_path, weight_type=QuantType.QInt8)
        logger.info(f"[ONNX Export] Exported INT8: {output_path}")

        # C2 fix: Bắt buộc validate calibration parity trước khi đánh dấu success
        if validation_X is not None and validation_y is not None:
            parity_ok = validate_onnx_calibration_parity(
                fp32_path, output_path, validation_X, validation_y
            )
            if not parity_ok:
                _update_status("CALIBRATION_DRIFT", f"ECE delta > {_MAX_ECE_DELTA}")
                logger.warning(
                    f"[ONNX Export] {_champion_name}: Calibration parity FAIL — giữ FP32 cho production"
                )
                return False

        # BUG-SP56-003 fix: Lưu onnx_path vào status để _resolve_model_for_audit đọc được
        # Path convention: luôn dùng output_path được truyền vào, không hardcode
        _update_status("SUCCESS", onnx_path=output_path)
        return True

    except Exception as e:
        logger.warning(f"[ONNX Export] {_champion_name} thất bại: {e}")
        _update_status("EXPORT_FAILED", str(e))
        return False  # M3 fix: KHÔNG raise, không block promote
