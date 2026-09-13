# Sprint 56 — Inference Efficiency & Memory Safety Architecture
> **Version**: v1.1 — Council-Reviewed & Approved  
> **Ngày tạo**: 2026-09-11  
> **Trạng thái**: ✅ Full Sprint 56 (Phase 1, Phase 2, Phase 3) Implemented & Verified 100% (US-1 to US-12)  
> **Target version**: v2.14.0-perf  
> **Tác động files**: `ml_inference_runner.py`, `model_inference.py`, `feature_building.py`, `autonomous_pipeline.py`, `subagent.py`, `onnx_exporter.py` [NEW], `inference_server.py` [NEW], `post_promote_hook.py`

---

## Metadata

| Trường | Giá trị |
|--------|---------|
| Sprint | 56 |
| Ưu tiên | P0 — Blocking (BSOD đã xảy ra) |
| Effort ước tính | Phase 1: 2h | Phase 2: 6h | Phase 3: 12h |
| Ref Council Review | Sprint 56 Council Review v1.1 (2026-09-11) |
| Ref Sprint trước | [sprint55-ml-audit-hub-master-plan.md](sprint55-ml-audit-hub-master-plan.md) |

---

## I. Root Cause Analysis

**Sự cố đêm 11/09/2026 — BSOD 0x3B (SYSTEM_SERVICE_EXCEPTION) @ 00:11:52**

| Tầng | Culprit | Peak RAM |
|------|---------|---------|
| Round-Robin Trainer (FULL window 22:30–05:30) | Trainer subprocess + XGBoost C++ heap | ~4–6GB |
| `autonomous_pipeline.run_inference()` — **in-process** (BUG CHÍNH) | Load 15+ models vào RAM cùng tiến trình | ~8–10GB |
| `build_inference_features()` Pandas | Load đầy đủ 30 ngày, không lazy | ~3–4GB |
| `.copy()` thừa trong inference loop | float64 duplication N lần | ~2–3GB |
| **Tổng peak RAM** | | **~17–23GB → vượt 28GB → OOM** |

---

## II. Bảng Phát Hiện Council Review v1.1

| # | Phát hiện | Mức độ | Phase | Trạng thái |
|---|-----------|--------|-------|-----------|
| **C1** | Ngưỡng RAM Guard (4096MB) thấp hơn Peak RAM ước tính Phase 1 (~12GB) — Guard cho cảm giác an toàn giả | 🔴 CRITICAL | 1 | Phải sửa trước khi merge |
| **C2** | ONNX INT8 có thể phá vỡ Isotonic Calibration (Sprint 55) mà không ai biết (ECE drift) | 🔴 CRITICAL | 3 | Phải design trước khi code |
| **C3** | InferenceServer warm cache không reload khi có Champion mới — phá vỡ `post_promote_hook` | 🔴 CRITICAL | 3 | Phải design trước khi code |
| **H1** | FIX-1/FIX-4 dùng chung `INFERENCE_MAX_THREADS` — FIX-4 bị vô hiệu hoá âm thầm | 🟡 HIGH | 1 | Sửa trong Phase 1 |
| **H2** | Audit (FP32) vs Serving (ONNX) có thể lệch nhau — tái diễn lớp lỗi Sprint 55 vừa vá | 🟡 HIGH | 3 | Phải design trước khi code |
| **H3** | `.copy()` mỗi model + `gc.collect()` mỗi lần — tự triệt tiêu một phần mục tiêu RAM | 🟡 HIGH | 1 | Sửa trong Phase 1 |
| **M1** | `mmap_mode='r'` cho Allocator model có thể không mang lợi ích thật (PolicyGene nhỏ) | 🟢 MEDIUM | 2 | Benchmark trước khi áp dụng |
| **M2** | Polars API version + partition pruning thực tế chưa xác nhận; thiếu empty check cuối | 🟢 MEDIUM | 2 | Xác nhận trước khi code |
| **M3** | ONNX export fail bị nuốt âm thầm — cần audit log, KHÔNG block promote | 🟢 MEDIUM | 3 | Sửa trong Phase 3 |

---

## III. Phase 1 — Quick Wins (Hôm nay, ~2h, Zero Risk)

### US-1: Thread Cap OMP/MKL/OpenBLAS

**File**: [`src/scripts/ml_inference_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py)  
**Vị trí**: Đầu file, TRƯỚC tất cả `import` khác  
**Lý do kỹ thuật**: Các thư viện C++ (OpenBLAS, MKL) đọc env var lúc `dlopen()` — nếu set sau import là vô nghĩa.

```python
# === RESOURCE GOVERNOR — PHẢI ĐỨNG TRƯỚC MỌI IMPORT ===
import os, multiprocessing as _mp

# FIX-1: Thread cap toàn cục cho OMP/MKL/OpenBLAS (H1 fix: dùng tên biến riêng)
_INFERENCE_MAX_THREADS = int(os.environ.get(
    "INFERENCE_MAX_THREADS",
    str(max(1, _mp.cpu_count() // 2))
))
os.environ.setdefault("OMP_NUM_THREADS",          str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("MKL_NUM_THREADS",          str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("OPENBLAS_NUM_THREADS",     str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("NUMEXPR_NUM_THREADS",      str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("VECLIB_MAXIMUM_THREADS",   str(_INFERENCE_MAX_THREADS))

# FIX-4: Biến RIÊNG cho nthread của từng XGBoost Booster khi predict (H1 fix: tách khỏi INFERENCE_MAX_THREADS)
# Predict không cần nhiều thread như train — 2 là đủ, tránh thread explosion trong vòng lặp model
_BOOSTER_PREDICT_NTHREAD = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))
os.environ.setdefault("INFERENCE_BOOSTER_NTHREAD", str(_BOOSTER_PREDICT_NTHREAD))
# === END RESOURCE GOVERNOR ===
```

**Acceptance Criteria**:
- `os.environ["OMP_NUM_THREADS"]` = `cpu_count // 2` khi chạy inference
- `os.environ["INFERENCE_BOOSTER_NTHREAD"]` = `"2"` (không bị ghi đè bởi `INFERENCE_MAX_THREADS`)

---

### US-2: RAM Preflight Guard (đã sửa ngưỡng theo C1)

**File**: [`src/scripts/ml_inference_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py)  
**Vị trí**: Đầu hàm `main()`, trước mọi I/O

**C1 Fix — Ngưỡng động theo Phase, không dùng hằng số cố định 4096MB**:

```python
def main(send_telegram: bool = True):
    # RAM PREFLIGHT GUARD (C1 fix: ngưỡng ràng buộc với Peak RAM ước tính theo Phase)
    import psutil

    # Bảng Peak RAM ước tính sau mỗi Phase tối ưu (cập nhật khi có benchmark thực tế)
    _EXPECTED_PEAK_RAM_MB = {
        "phase1": 12 * 1024,   # ~12GB (float32 + GC, chưa có Polars)
        "phase2": 8  * 1024,   # ~8GB (có Polars lazy streaming)
        "phase3": 4  * 1024,   # ~4GB (có ONNX + InferenceServer)
    }
    _current_phase = os.environ.get("SPRINT56_PHASE", "phase1")
    # Ngưỡng Guard = Peak ước tính × 1.2 (biên an toàn 20%)
    _RAM_MIN_MB = int(os.environ.get(
        "INFERENCE_RAM_MIN_MB",
        str(int(_EXPECTED_PEAK_RAM_MB.get(_current_phase, 12 * 1024) * 1.2))
    ))

    _free_mb = psutil.virtual_memory().available / (1024 * 1024)
    if _free_mb < _RAM_MIN_MB:
        _msg = (
            f"⚠️ [RAM GUARD] Huỷ Inference: RAM khả dụng {_free_mb:.0f}MB < "
            f"ngưỡng {_RAM_MIN_MB}MB (Phase={_current_phase}, Peak ước tính={_EXPECTED_PEAK_RAM_MB.get(_current_phase, '?')}MB).\n"
            f"Trainer đang chạy? Inference sẽ retry ở scheduling cycle tiếp theo."
        )
        print(_msg)
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(_msg)
        except Exception:
            pass
        return  # Abort ngay, không crash
```

**Acceptance Criteria**:
- Phase=phase1: ngưỡng = 14745MB (12GB × 1.2), không phải 4096MB
- Guard abort + Telegram alert khi free RAM < ngưỡng phase hiện tại

---

### US-3: float32 casting + GC Tối Ưu (H3 fix: bỏ `.copy()` thừa)

**File**: [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py)  
**Hàm**: `run_m1_m2_inference()`

**H3 Fix — Không `.copy()` mỗi vòng lặp, benchmark GC frequency**:

```python
def run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers,
                         day_data_X_3d=None, day_data_numbers_3d=None):
    import gc
    proba_dict = {}

    # Pre-cast sang float32 MỘT LẦN (giảm 50% RAM so với float64)
    _X_2d_f32 = day_data_X.astype("float32")   if day_data_X   is not None else None
    _X_3d_f32 = day_data_X_3d.astype("float32") if day_data_X_3d is not None else None

    _model_count = 0
    for model_key, model in list(loaded_models.items()):
        if model is None:
            continue
        try:
            is_3d = ("top3" in model_key or "match3" in model_key) and _X_3d_f32 is not None
            # H3 fix: KHÔNG .copy() mỗi vòng lặp — XGBoost predict là read-only
            # Encode tại chỗ nếu cần → phải đảm bảo encode không mutate in-place,
            # hoặc copy CHỈ nếu có bước encode thay đổi cột (như Label Encoding vào df)
            current_X = _X_3d_f32 if is_3d else _X_2d_f32
            current_numbers = day_data_numbers_3d if is_3d else day_data_numbers

            # Nếu encoding cần mutate, chỉ copy 1 lần tại điểm đó, không copy toàn bộ ở đầu loop
            # Ví dụ: current_X = current_X.copy() chỉ khi có encode_maps áp dụng

            # ... logic encode, predict, confidence gate hiện tại giữ nguyên ...

            proba_dict[model_key] = { ... }

        except Exception as e:
            print(f"⚠️ Lỗi suy luận {model_key}: {e}")

        finally:
            # Giải phóng XGBoost C++ heap ngay sau mỗi model
            del loaded_models[model_key]
            _model_count += 1
            # gc.collect() mỗi 3-5 model thay vì mỗi model — giảm overhead GC scan
            if _model_count % 4 == 0:
                gc.collect()

    gc.collect()  # Final GC sau khi hết vòng lặp
    return proba_dict
```

> **Ghi chú quan trọng**: Nếu các bước encode (Label Encoding từ `encode_maps`) mutate `current_X` in-place, phải thêm `.copy()` CHỈ TẠI điểm đó (sau khi xác định có encode) — không copy toàn bộ ở đầu mỗi vòng lặp.

---

### US-4: XGBoost Booster nthread tách biệt (H1 fix: dùng `INFERENCE_BOOSTER_NTHREAD`)

**File**: [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py)  
**Hàm**: `load_champion_by_filename()`

```python
def load_champion_by_filename(filename: str):
    path = os.path.join("models_champion", filename)
    if os.path.exists(path):
        try:
            if filename.endswith(".pkl"):
                model = HierarchicalWrapper.load_bundle(path)
            else:
                # H1 fix: đọc INFERENCE_BOOSTER_NTHREAD (biến riêng, không phải INFERENCE_MAX_THREADS)
                _nthread = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))
                model = xgb.Booster({"nthread": _nthread})
                model.load_model(path)
                logger.info(f"[LOAD] Champion loaded: {filename} (nthread={_nthread})")
            return model
        except Exception as e:
            logger.error(f"[ERROR] Cannot load {filename}: {e}")
    return None
```

---

### US-5: subprocess isolation trong `autonomous_pipeline.py` (Bug Fix Chính)

**File**: [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)  
**Vị trí**: Khoảng line 318–326 (Stage 8/8)

```python
# THAY HOÀN TOÀN block gọi run_inference in-process:
# BEFORE (BUG): from src.scripts.ml_inference_runner import run_inference; run_inference()
# AFTER (FIX): subprocess với RAM check + timeout + log file

import subprocess, sys, psutil

_free_mb = psutil.virtual_memory().available / (1024 * 1024)
_EXPECTED_PEAK_MB = {
    "phase1": 12 * 1024, "phase2": 8 * 1024, "phase3": 4 * 1024
}
_phase = os.environ.get("SPRINT56_PHASE", "phase1")
_ram_min = int(_EXPECTED_PEAK_MB.get(_phase, 12 * 1024) * 1.2)

if _free_mb < _ram_min:
    logger.warning(
        f"[RAM GUARD] Bỏ qua Live Inference sau Promote: "
        f"RAM còn {_free_mb:.0f}MB < {_ram_min}MB. "
        f"Inference sẽ chạy trong scheduling cycle tiếp theo."
    )
    report["details"]["live_inference"] = f"SKIPPED_LOW_RAM_{_free_mb:.0f}MB"
else:
    logger.info("⚡ [STAGE 8/8] Spawn subprocess Inference (cách ly RAM hoàn toàn)...")
    import os as _os
    os.makedirs("logs", exist_ok=True)
    log_path = "logs/post_promote_inference.log"
    try:
        with open(log_path, "a", encoding="utf-8") as _lf:
            _lf.write(f"\n{'='*50}\nPOST-PROMOTE INFERENCE @ {datetime.now()}\n{'='*50}\n")
            result_proc = subprocess.run(
                [sys.executable, "-m", "src.scripts.ml_inference_runner"],
                timeout=600,          # 10 phút hard timeout
                stdout=_lf,
                stderr=subprocess.STDOUT,
                check=True,
            )
        report["details"]["live_inference"] = "EXECUTED"
    except subprocess.TimeoutExpired:
        _msg = f"[STAGE 8/8] Inference subprocess timeout sau 600s (Phase={_phase}, RAM lúc bắt đầu: {_free_mb:.0f}MB)"
        logger.error(_msg)
        report["details"]["live_inference"] = "TIMEOUT"
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(f"⚠️ Inference Timeout sau Promote: {_msg}")
        except Exception:
            pass
    except subprocess.CalledProcessError as e:
        logger.warning(f"[STAGE 8/8] Inference subprocess non-zero exit: {e.returncode}")
        report["details"]["live_inference"] = f"ERROR_EXIT_{e.returncode}"
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(f"⚠️ Inference Error Exit {e.returncode} sau Promote. Xem logs/post_promote_inference.log")
        except Exception:
            pass
```

---

## IV. Phase 2 — Polars Streaming Refactor (~6h)

> **Điều kiện tiên quyết trước khi code (M2 fix)**:
> 1. Xác nhận `polars` version trong `requirements.txt` hỗ trợ `collect(streaming=True)` hay cần `LazyFrame.collect(engine="streaming")`
> 2. Xác nhận cấu trúc file trong `cache/features/` — nếu không phải Hive-partitioned theo ngày, `scan_parquet` sẽ không có partition pruning thật (chỉ row-group pruning nếu có statistics)
> 3. Benchmark `mmap_mode='r'` cho Allocator model để xác nhận có lợi ích RAM thật (M1 fix: PolicyGene chủ yếu số vô hướng, khả năng lợi ích nhỏ)

### US-6: Polars Lazy Streaming cho `build_inference_features`

**File**: [`src/pipeline/feature_building.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/feature_building.py)

```python
def build_inference_features(target_date_str: str = None):
    """Trích xuất Feature Matrix cho suy luận — Polars Lazy Fast Path + Pandas fallback."""
    import datetime as dt

    target_date = target_date_str or datetime.now().strftime('%Y-%m-%d')
    df_infer = None

    # FAST PATH: Polars scan_parquet lazy streaming
    try:
        import polars as pl
        from src.data.feature_cache import CACHE_DIR
        import glob as _glob

        parquet_files = _glob.glob(str(CACHE_DIR / "mb_features_*.parquet"))
        if not parquet_files:
            raise FileNotFoundError(f"Không có file parquet nào trong {CACHE_DIR}")

        start_30d = (dt.datetime.now() - dt.timedelta(days=30)).strftime('%Y-%m-%d')

        # Xác nhận API version Polars trước:
        # Polars >= 0.20: collect(engine="streaming")
        # Polars < 0.20:  collect(streaming=True)
        import polars as _pl
        _polars_ver = tuple(int(x) for x in _pl.__version__.split(".")[:2])
        _streaming_kwargs = (
            {"engine": "streaming"} if _polars_ver >= (0, 20) else {"streaming": True}
        )

        lf = pl.scan_parquet(parquet_files)
        df_infer = (
            lf.filter(pl.col("date") >= start_30d)
              .collect(**_streaming_kwargs)
              .to_pandas()
        )

        if df_infer.empty:
            raise ValueError("Polars parquet scan trả về rỗng — có thể cache miss")

        print(f"✅ [Polars Fast Path v{_pl.__version__}] Loaded {len(df_infer)} rows (streaming)")

    except Exception as polars_err:
        print(f"⚠️ [Polars Fast Path] Fallback Pandas: {polars_err}")
        fe = FeatureEngineer()
        start_date_infer = (dt.datetime.now() - dt.timedelta(days=30)).strftime('%Y-%m-%d')
        df_infer = fe.build_dataset(start_date=start_date_infer, region_code="MB", mode="inference")

    # M2 fix: Guard rỗng cuối cùng — bảo vệ cả 2 nhánh
    if df_infer is None or df_infer.empty:
        raise RuntimeError(
            f"Không có dữ liệu feature cho ngày {target_date} ở CẢ 2 nguồn "
            f"(Polars cache + Pandas FeatureEngineer). Kiểm tra DB và cache/features/."
        )

    # ... phần còn lại giữ nguyên ...
```

### US-7: joblib mmap_mode cho XGBoost Booster lớn (M1 fix: áp dụng đúng target)

**File**: [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py)

> **Benchmark trước**: nếu Allocator model chủ yếu là số vô hướng (PolicyGene), `mmap_mode='r'` không có lợi ích. Ưu tiên áp dụng cho các file `.joblib` lớn chứa array numpy (ví dụ: `HierarchicalWrapper` hoặc các ensemble model được serialize bằng joblib).

```python
# Trong load_champion_by_filename():
if filename.endswith(".pkl"):
    # mmap_mode='r' chỉ có ý nghĩa khi joblib bundle chứa numpy array lớn
    # Kiểm tra: nếu model size < 10MB thì mmap overhead có thể không đáng
    import joblib
    model = HierarchicalWrapper.load_bundle(path, mmap_mode='r')
```

### US-8: SubagentContextManager Semaphore (max 2 concurrent)

**File**: [`src/pipeline/subagent.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/subagent.py)

```python
import threading

# Module-level semaphore — threading.Semaphore an toàn hơn multiprocessing.Semaphore
# cho pattern blocking call này (spawn là synchronous từ góc nhìn caller)
_MAX_CONCURRENT_SUBAGENTS = int(os.environ.get("SUBAGENT_MAX_CONCURRENT", "2"))
_SUBAGENT_SEMAPHORE = threading.Semaphore(_MAX_CONCURRENT_SUBAGENTS)

class SubagentContextManager:
    def run_with_isolation(self, config: dict, timeout_sec: int = 300) -> dict:
        with _SUBAGENT_SEMAPHORE:  # Block nếu đã có MAX_CONCURRENT process đang chạy
            ctx = multiprocessing.get_context("spawn")
            # ... existing code giữ nguyên ...
```

---

## V. Phase 3 — ONNX Quantization + Inference Server (Dài hạn, ~12h)

> **BẮT BUỘC**: Thiết kế C2, C3, H2 PHẢI được chốt TRƯỚC khi viết code. Không deploy ONNX vào production nếu chưa có `validate_onnx_calibration_parity()`.

### US-9: `onnx_exporter.py` với Calibration Parity Validation (C2 fix)

**File**: [`src/mlops/onnx_exporter.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/onnx_exporter.py) [NEW]

```python
"""
ONNX Exporter: XGBoost Champion → ONNX INT8.
BẮT BUỘC: Validate calibration parity trước khi cho phép InferenceServer serve bản ONNX.
Chạy từ post_promote_hook.py sau khi promote thành công.
"""
import os, json, logging
logger = logging.getLogger(__name__)

# C2 fix: Threshold ECE delta tối đa chấp nhận được
_MAX_ECE_DELTA = float(os.environ.get("ONNX_MAX_ECE_DELTA", "0.005"))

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

    def _update_status(state: str, detail: str = ""):
        """M3 fix: Ghi audit log riêng, không nuốt lỗi âm thầm."""
        os.makedirs("cache", exist_ok=True)
        try:
            existing = {}
            if os.path.exists(status_path):
                with open(status_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            from datetime import datetime
            existing[_champion_name] = {
                "state": state, "detail": detail,
                "updated_at": datetime.now().isoformat()
            }
            with open(status_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"[ONNX Export] Không ghi được status: {e}")

    try:
        import xgboost as xgb
        import onnxmltools
        from skl2onnx.common.data_types import FloatTensorType

        booster = xgb.Booster()
        booster.load_model(json_path)

        initial_types = [("input", FloatTensorType([None, n_features]))]
        onnx_model = onnxmltools.convert_xgboost(booster, initial_types=initial_types, target_opset=15)

        import onnx
        fp32_path = output_path.replace(".onnx", ".fp32.onnx")
        onnx.save(onnx_model, fp32_path)

        from onnxruntime.quantization import quantize_dynamic, QuantType
        quantize_dynamic(fp32_path, output_path, weight_type=QuantType.QInt8)
        logger.info(f"[ONNX Export] Exported INT8: {output_path}")

        # C2 fix: Bắt buộc validate calibration parity trước khi đánh dấu success
        if validation_X is not None and validation_y is not None:
            parity_ok = validate_onnx_calibration_parity(
                fp32_path, output_path, validation_X, validation_y
            )
            if not parity_ok:
                _update_status("CALIBRATION_DRIFT", f"ECE delta > {_MAX_ECE_DELTA}")
                logger.warning(f"[ONNX Export] {_champion_name}: Calibration parity FAIL — giữ FP32 cho production")
                return False

        _update_status("SUCCESS")
        return True

    except Exception as e:
        logger.warning(f"[ONNX Export] {_champion_name} thất bại: {e}")
        _update_status("EXPORT_FAILED", str(e))
        return False  # M3 fix: KHÔNG raise, không block promote


def validate_onnx_calibration_parity(
    fp32_path: str,
    onnx_path: str,
    validation_X,
    validation_y,
    max_ece_delta: float = _MAX_ECE_DELTA
) -> bool:
    """
    C2 fix: Xác nhận ECE của ONNX INT8 không lệch quá ngưỡng so với FP32 gốc.
    Bắt buộc sau export — bảo vệ Isotonic Calibration đã fit ở Sprint 55.
    """
    import numpy as np

    def _predict_fp32(path, X):
        import xgboost as xgb
        b = xgb.Booster(); b.load_model(path)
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
```

---

### US-10: InferenceServer với hot-reload endpoint (C3 fix)

**File**: [`src/pipeline/inference_server.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/inference_server.py) [NEW]

```python
"""
Inference Server: FastAPI warm model cache.
Models load MỘT LẦN khi startup, phục vụ mọi request sau đó.
C3 fix: endpoint /reload để nạp lại khi có Champion mới promote.
Port: 17820 (env INFERENCE_SERVER_PORT)
"""
from fastapi import FastAPI
import asyncio, logging

logger = logging.getLogger(__name__)
app = FastAPI(title="Dinh So Inference Server")
_MODEL_CACHE = {}
_CACHE_LOCK = asyncio.Lock()  # Thread-safety cho concurrent /reload

@app.on_event("startup")
async def warmup_models():
    global _MODEL_CACHE
    from src.pipeline.model_inference import load_m1_m2_models
    _MODEL_CACHE = load_m1_m2_models()
    logger.info(f"[InferenceServer] Warm cache: {len(_MODEL_CACHE)} models loaded.")

@app.post("/reload")
async def reload_models():
    """
    C3 fix: Hot-reload khi có Champion mới.
    Được gọi từ post_promote_hook.py sau mỗi promote thành công.
    """
    global _MODEL_CACHE
    async with _CACHE_LOCK:
        from src.pipeline.model_inference import load_m1_m2_models
        new_cache = load_m1_m2_models()
        _MODEL_CACHE = new_cache  # Atomic swap — giảm thiểu race condition
    logger.info(f"[InferenceServer] Reload done: {len(_MODEL_CACHE)} models.")
    return {"status": "reloaded", "n_models": len(_MODEL_CACHE)}

@app.get("/health")
async def health():
    return {"status": "ok", "n_models": len(_MODEL_CACHE)}

@app.post("/infer")
async def run_inference(request: dict):
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.pipeline.feature_building import build_inference_features
    _, infer_date, X, nums, X3d, nums3d = build_inference_features(
        target_date_str=request.get("target_date")
    )
    proba_dict = run_m1_m2_inference(_MODEL_CACHE, X, nums, X3d, nums3d)
    return {"proba_dict": proba_dict, "infer_date": infer_date}

if __name__ == "__main__":
    import os, uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("INFERENCE_SERVER_PORT", "17820")))
```

### US-11: `post_promote_hook.py` gọi `/reload` (C3 fix)

**File**: [`src/mlops/post_promote_hook.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/post_promote_hook.py)  
**Vị trí**: Cuối hàm `run_post_promote_hook_locked()`, SAU tất cả stage khác

```python
# C3 fix: Notify InferenceServer để reload model mới
try:
    import requests as _req
    _reload_port = int(os.environ.get("INFERENCE_SERVER_PORT", "17820"))
    _resp = _req.post(f"http://127.0.0.1:{_reload_port}/reload", timeout=5)
    if _resp.ok:
        logger.info(f"[PostPromote] InferenceServer reload thành công: {_resp.json()}")
    else:
        logger.warning(f"[PostPromote] InferenceServer reload HTTP {_resp.status_code}")
except Exception as e:
    # Không raise — reload fail KHÔNG được chặn promote
    logger.warning(f"[PostPromote] InferenceServer reload thất bại (server có thể chưa chạy): {e}")
```

### US-12: RealityGapEvaluator audit đúng bản đang serve (H2 fix)

**File**: [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)

```python
# Thêm hàm helper
def _resolve_model_for_audit(champion_hash: str) -> tuple:
    """
    H2 fix: Audit đúng bản model ĐANG ĐƯỢC SERVE thật, không mặc định FP32.
    Nếu InferenceServer đang serve ONNX → audit ONNX, không phải JSON gốc.
    """
    onnx_path = f"models_champion/{champion_hash}.onnx"
    # Kiểm tra ONNX export status
    onnx_status_path = "cache/onnx_export_status.json"
    if os.path.exists(onnx_path) and os.path.exists(onnx_status_path):
        try:
            with open(onnx_status_path, "r", encoding="utf-8") as f:
                status = json.load(f)
            champ_key = f"{champion_hash}.json"
            if status.get(champ_key, {}).get("state") == "SUCCESS":
                return onnx_path, "REAL_XGBOOST_ONNX_INT8"
        except Exception:
            pass
    return f"models_champion/{champion_hash}.json", "REAL_XGBOOST"
```

**Cập nhật `PRODUCTION_ELIGIBLE_MODES`** (Sprint 55) — thêm entry:
```python
PRODUCTION_ELIGIBLE_MODES = {
    "REAL_XGBOOST",
    "REAL_XGBOOST_ONNX_INT8",  # H2 fix: thêm mode mới cho ONNX quantized
}
```

---

## VI. Verification Plan

### Phase 1 Tests

```powershell
# Test C1: RAM Guard ngưỡng phải khớp EXPECTED_PEAK_RAM_MB phase đang chạy
$env:PYTHONPATH="."; python -c "
import os; os.environ['SPRINT56_PHASE'] = 'phase1'
exec(open('src/scripts/ml_inference_runner.py').read().split('def main')[0])  # chạy phần đầu file
# Hoặc import và kiểm tra constant
print('Ngưỡng Phase 1 phải >= 12288MB (12GB * 1.0)')
"

# Test H1: 2 biến môi trường không xung đột
$env:INFERENCE_MAX_THREADS = "8"
$env:INFERENCE_BOOSTER_NTHREAD = "2"
$env:PYTHONPATH = "."
python -c "
import os
os.environ['INFERENCE_MAX_THREADS'] = '8'
os.environ['INFERENCE_BOOSTER_NTHREAD'] = '2'
# Import phải không override INFERENCE_BOOSTER_NTHREAD
import src.scripts.ml_inference_runner
assert os.environ.get('OMP_NUM_THREADS') == '8', f'OMP={os.environ.get(\"OMP_NUM_THREADS\")}'
assert os.environ.get('INFERENCE_BOOSTER_NTHREAD') == '2', 'H1: BOOSTER_NTHREAD bị override sai'
print('H1 PASS')
"

# Test US-5: autonomous_pipeline không import run_inference trực tiếp
python -c "
import ast, sys
with open('src/mlops/autonomous_pipeline.py', 'r', encoding='utf-8') as f:
    src = f.read()
assert 'from src.scripts.ml_inference_runner import run_inference' not in src, \
    'BUG C CÒNNNN: autonomous_pipeline vẫn gọi run_inference in-process!'
print('US-5 PASS: subprocess isolation OK')
"
```

### Phase 2 Tests

```powershell
# Test M2: Polars version compatibility
python -c "
import polars as pl
ver = tuple(int(x) for x in pl.__version__.split('.')[:2])
print(f'Polars version: {pl.__version__}')
if ver >= (0, 20):
    print('API: collect(engine=\"streaming\")')
else:
    print('API: collect(streaming=True)')
"

# Benchmark mmap_mode='r' cho Allocator model (M1)
python -c "
import joblib, tracemalloc, os
path = 'cache/models/a_allocator_wfo.joblib'
if os.path.exists(path):
    tracemalloc.start()
    m1 = joblib.load(path)
    s1, p1 = tracemalloc.get_traced_memory(); tracemalloc.clear_traces()
    m2 = joblib.load(path, mmap_mode='r')
    s2, p2 = tracemalloc.get_traced_memory(); tracemalloc.stop()
    print(f'Normal load: peak={p1/1024:.1f}KB')
    print(f'mmap load:   peak={p2/1024:.1f}KB')
    print(f'Lợi ích mmap: {(p1-p2)/1024:.1f}KB')
else:
    print('Allocator model không tồn tại, bỏ qua benchmark')
"
```

### Phase 3 Tests

```powershell
# Test C2: ONNX export phải có calibration parity check
python -c "
import inspect
from src.mlops.onnx_exporter import export_champion_to_onnx, validate_onnx_calibration_parity
src = inspect.getsource(export_champion_to_onnx)
assert 'validate_onnx_calibration_parity' in src, 'C2 FAIL: thiếu calibration parity check'
print('C2 PASS')
"

# Test C3: post_promote_hook gọi /reload
python -c "
import inspect
from src.mlops.post_promote_hook import run_post_promote_hook_locked
src = inspect.getsource(run_post_promote_hook_locked)
assert '/reload' in src, 'C3 FAIL: post_promote_hook không gọi reload InferenceServer'
print('C3 PASS')
"

# Test H2: RealityGapEvaluator có _resolve_model_for_audit
python -c "
import inspect
from src.strategy.reality_gap_evaluator import RealityGapEvaluator, _resolve_model_for_audit
print('H2 PASS: _resolve_model_for_audit tồn tại')
"

# Test M3: ONNX export fail không raise, chỉ return False + ghi status
python -c "
from src.mlops.onnx_exporter import export_champion_to_onnx
result = export_champion_to_onnx('nonexistent.json', '/tmp/test.onnx', n_features=10)
assert result == False, 'M3 FAIL: export thất bại không trả về False'
import json, os
if os.path.exists('cache/onnx_export_status.json'):
    status = json.load(open('cache/onnx_export_status.json'))
    print('M3 PASS: ONNX export fail ghi status đúng:', list(status.keys()))
"
```

---

## VII. Expected Impact (Sau Khi Triển Khai Đủ 3 Phase)

| Metric | Hiện tại | Sau Phase 1 | Sau Phase 2 | Sau Phase 3 |
|--------|----------|-------------|-------------|-------------|
| Peak RAM inference | ~17–23GB | **~10–12GB** | **~6–8GB** | **~3–4GB** |
| RAM Guard ngưỡng | 4096MB (sai) | **~14.7GB (đúng)** | ~9.6GB | ~4.8GB |
| CPU peak khi inference | 100% all cores | **~50%** | **~50%** | **~30%** |
| BSOD risk | Cao | **Thấp** | **Rất thấp** | **Gần zero** |
| Thời gian inference | ~45–90s | ~40–80s | **~20–30s** | **~5–10s** |
| Calibration parity | N/A | N/A | N/A | **ECE delta < 0.005** |

---

## VIII. Files Thay Đổi

| File | Loại | Phase | Stories |
|------|------|-------|---------|
| [`src/scripts/ml_inference_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py) | MODIFY | 1 | US-1, US-2 |
| [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) | MODIFY | 1, 2 | US-3, US-4, US-7 |
| [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py) | MODIFY | 1 | US-5 |
| [`src/pipeline/subagent.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/subagent.py) | MODIFY | 2 | US-8 |
| [`src/pipeline/feature_building.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/feature_building.py) | MODIFY | 2 | US-6 |
| [`src/mlops/onnx_exporter.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/onnx_exporter.py) | NEW | 3 | US-9 |
| [`src/pipeline/inference_server.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/inference_server.py) | NEW | 3 | US-10 |
| [`src/mlops/post_promote_hook.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/post_promote_hook.py) | MODIFY | 3 | US-11 |
| [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) | MODIFY | 3 | US-12 |

---

## IX. Sprint Sequencing (Council Approved)

```
Phase 1 — Deploy ngay hôm nay (2026-09-11):
  ✅ US-1: Thread cap OMP/MKL/OpenBLAS (H1 fix: tách INFERENCE_MAX_THREADS vs INFERENCE_BOOSTER_NTHREAD)
  ✅ US-2: RAM Guard ngưỡng động theo Phase (C1 fix: không dùng hằng số 4096MB)
  ✅ US-3: float32 + bỏ .copy() thừa + gc.collect() mỗi 4 model (H3 fix)
  ✅ US-4: XGBoost nthread=INFERENCE_BOOSTER_NTHREAD (H1 fix)
  ✅ US-5: subprocess isolation trong autonomous_pipeline + Telegram alert cho TIMEOUT/ERROR

Phase 2 — Đã triển khai và kiểm thử 100% (2026-09-11):
  ✅ Xác nhận Polars version (1.43.2) + cấu trúc parquet cache thật (M2)
  ✅ Benchmark mmap_mode='r' & thêm hỗ trợ cho HierarchicalWrapper (M1)
  ✅ US-6: Polars lazy streaming cho build_inference_features + Fallback + Empty Guard
  ✅ US-7: joblib mmap_mode='r' cho load_champion_by_filename
  ✅ US-8: SubagentContextManager Semaphore (_SUBAGENT_SEMAPHORE, SUBAGENT_MAX_CONCURRENT=2)
  ✅ Fix Council: Centralize EXPECTED_PEAK_RAM_MB into src/config/inference_config.py

Phase 3 — Đã triển khai và kiểm thử 100% (2026-09-11):
  ✅ Design validate_onnx_calibration_parity() trước khi code ONNX (C2)
  ✅ Design /reload endpoint + post_promote_hook integration (C3)
  ✅ Update PRODUCTION_ELIGIBLE_MODES + _resolve_model_for_audit (H2)
  ✅ US-9: onnx_exporter.py với ECE validation & non-blocking audit logging (M3)
  ✅ US-10: InferenceServer với warm cache & hot-reload (/reload, /health, /infer)
  ✅ US-11: post_promote_hook notify_inference_server_reload call với 5s timeout fail-safe
  ✅ US-12: RealityGapEvaluator audit đúng bản serving binary (_resolve_model_for_audit)
```

---

*Tài liệu này tích hợp đầy đủ Sprint 56 Master Plan v1.0 + Council Review v1.1 (2026-09-11)*  
*Ref: [sprint55-ml-audit-hub-master-plan.md](sprint55-ml-audit-hub-master-plan.md)*
