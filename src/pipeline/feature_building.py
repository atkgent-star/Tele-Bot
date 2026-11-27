import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from datetime import datetime
import datetime as dt
import logging
import os
import pandas as pd
from src.strategy.feature_engineer import FeatureEngineer

logger = logging.getLogger(__name__)


def _resolve_target_date(target_date_str: str = None) -> str:
    """
    BUG FIX DRIFT-2026-09-24: Xác định ngày Match mục tiêu theo DATA, không theo đồng hồ.

    Nguyên tắc: target_date = max(draw_result_date in DB) + 1 ngày
    - Bất biến dù gọi lúc 18:49 ngày 23/9 hay 8:00 sáng 24/9
    - Chỉ thay đổi khi DB đã có kết quả của ngày mới (cập nhật draw)
    - Nếu target_date_str được truyền tường minh → ưu tiên tuyệt đối (caller override)
    """
    if target_date_str:
        return target_date_str

    try:
        from src.data.database import SessionLocal, DailyDraw
        db = SessionLocal()
        try:
            # Lấy ngày Match cuối cùng có kết quả thực trong DB
            last_draw = db.query(DailyDraw).order_by(DailyDraw.date.desc()).first()
            if last_draw and last_draw.date:
                last_draw_dt = dt.datetime.strptime(str(last_draw.date), '%Y-%m-%d')
                computed_date = last_draw_dt + dt.timedelta(days=1)
                now = dt.datetime.now()
                today = now.date()

                # DRIFT GUARD: nếu computed < today & giờ >= 18:30 → override dùng today (hôm nay)
                if computed_date.date() < today:
                    if now.hour >= 19 or (now.hour == 18 and now.minute >= 30):
                        logger.warning(
                            f"[DRIFT-GUARD] computed={computed_date.date()} < today={today}, "
                            f"giờ={now.hour}:{now.minute:02d} → override target=today"
                        )
                        return today.strftime('%Y-%m-%d')

                target_date = computed_date.strftime('%Y-%m-%d')
                logger.info(
                    f"[DRIFT-FIX] target_date anchored to DB: last_draw={last_draw.date} "
                    f"→ target={target_date} (deterministic, không phụ thuộc đồng hồ)"
                )
                return target_date
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"[DRIFT-FIX] Không thể query DB để lấy last_draw_date: {e} — fallback datetime.now()")

    # Fallback an toàn nếu DB lỗi
    return datetime.now().strftime('%Y-%m-%d')


def build_inference_features(target_date_str: str = None):
    """
    Trích xuất Feature Matrix cho suy luận.
    Sprint 56 Phase 2: Polars Lazy Streaming Fast Path + Pandas Fallback + Empty Guard.
    BUG FIX DRIFT-2026-09-24: start_date_infer được tính từ target_date (anchor DB),
    không từ datetime.now() để đảm bảo tính bất biến của Feature Matrix.
    """
    print("\n⏳ Đang trích xuất Feature Matrix...")
    # BUG FIX DRIFT-2026-09-24: Anchor target_date vào DB thay vì đồng hồ hệ thống
    target_date = _resolve_target_date(target_date_str)
    _target_dt = dt.datetime.strptime(target_date, '%Y-%m-%d')
    start_date_infer    = (_target_dt - dt.timedelta(days=30)).strftime('%Y-%m-%d')
    start_date_infer_3d = (_target_dt - dt.timedelta(days=7)).strftime('%Y-%m-%d')

    df_infer = None
    df_infer_3d = None

    # FAST PATH: Polars Lazy Streaming
    try:
        import polars as pl
        from src.data.feature_cache import CACHE_DIR, FeatureCacheManager

        cache_mgr = FeatureCacheManager()
        cache_key_2d = cache_mgr.generate_cache_key(
            start_date_infer, None, "MB", "inference"
        )
        cache_file_2d = CACHE_DIR / cache_key_2d

        if not cache_file_2d.exists():
            raise FileNotFoundError(f"Cache 2D không tồn tại: {cache_file_2d}")

        _polars_ver = tuple(int(x) for x in pl.__version__.split(".")[:2])
        _streaming_kwargs = (
            {"engine": "streaming"} if _polars_ver >= (0, 20) else {"streaming": True}
        )

        lf = pl.scan_parquet(str(cache_file_2d))
        schema_cols = lf.collect_schema().names()
        if "date" in schema_cols:
            lf = lf.filter(pl.col("date") >= start_date_infer)

        df_infer = lf.collect(**_streaming_kwargs).to_pandas()

        if df_infer is None or df_infer.empty:
            raise ValueError("Polars parquet scan trả về rỗng")
        if "date" not in df_infer.columns or target_date not in df_infer["date"].astype(str).values:
            raise ValueError(f"Cache 2D không chứa ngày mục tiêu {target_date}")

        # Fast Path cho 3D nếu có cache
        cache_key_3d = f"3digit_MB_inference_{target_date}"
        cache_file_3d = CACHE_DIR / cache_key_3d
        if not cache_file_3d.exists():
            cache_file_3d = CACHE_DIR / "3digit_MB_inference"

        if cache_file_3d.exists():
            try:
                lf_3d = pl.scan_parquet(str(cache_file_3d))
                schema_3d_cols = lf_3d.collect_schema().names()
                if "date" in schema_3d_cols:
                    lf_3d = lf_3d.filter(pl.col("date") >= start_date_infer_3d)
                df_infer_3d = lf_3d.collect(**_streaming_kwargs).to_pandas()
                # Kiểm tra nghiêm ngặt target_date
                if df_infer_3d is not None and (df_infer_3d.empty or target_date not in df_infer_3d['date'].values):
                    logger.info(f"⚠️ Cache 3D hiện tại không chứa ngày mục tiêu {target_date}, fallback sang FeatureEngineer.")
                    df_infer_3d = None
            except Exception as e_3d:
                logger.warning(f"⚠️ [Polars 3D Fast Path] Fallback Pandas 3D: {e_3d}")
                df_infer_3d = None

        print(f"✅ [Polars Fast Path v{pl.__version__}] Loaded {len(df_infer)} rows (streaming)")

    except Exception as polars_err:
        logger.info(f"⚠️ [Polars Fast Path] Fallback sang Pandas FeatureEngineer: {polars_err}")
        fe = FeatureEngineer()
        df_infer = fe.build_dataset(
            start_date=start_date_infer, region_code="MB", mode="inference",
            forced_inference_date=target_date  # BUG FIX DRIFT-2026-09-24
        )

    # Fallback cho 3D nếu chưa có từ Polars hoặc cache thiếu target_date
    if df_infer_3d is None or df_infer_3d.empty or (target_date not in df_infer_3d['date'].values):
        try:
            fe = FeatureEngineer()
            df_infer_3d = fe.build_3digit_dataset(
                start_date=start_date_infer_3d, region_code="MB", mode="inference",
                forced_inference_date=target_date  # BUG FIX DRIFT-2026-09-24
            )
        except Exception as e_build_3d:
            logger.warning(f"Lỗi build 3digit inference dataset: {e_build_3d}")
            df_infer_3d = pd.DataFrame()

    # Guard rỗng cuối cùng — bảo vệ an toàn cho cả 2 nhánh (M2 fix)
    if df_infer is None or df_infer.empty:
        print("⚠️ Không có dữ liệu để suy luận.")
        return None, None, None, None, None, None

    # Pre-downcast float64 -> float32 trên dataframe để giải phóng 50% RAM tức thì
    for col in df_infer.select_dtypes(include="float64").columns:
        df_infer[col] = df_infer[col].astype("float32")

    # S50 Guard: Đảm bảo các đặc trưng Regime Shift không bị rỗng/NaN khi inference ngày T
    reg_cols = [c for c in df_infer.columns if c.startswith("regime_dim_")]
    if reg_cols and df_infer[reg_cols].isna().any().any():
        regime_cache_path = "cache/regime_stats_12d_MB.parquet"
        if os.path.exists(regime_cache_path):
            try:
                reg_df = pd.read_parquet(regime_cache_path)
                valid_reg_cols = [c for c in reg_cols if c in reg_df.columns]
                if valid_reg_cols and not reg_df.empty:
                    last_reg_vals = reg_df[valid_reg_cols].dropna().iloc[-1]
                    for rc in valid_reg_cols:
                        df_infer[rc] = df_infer[rc].fillna(float(last_reg_vals[rc]))
            except Exception as _reg_err:
                logger.warning(f"Không thể fillna regime vectors: {_reg_err}")

    if target_date in df_infer['date'].values:
        infer_date = target_date
    else:
        infer_date = df_infer['date'].max()

    print(f"🗓️ Ngày dự báo: {infer_date}")

    targets = ['match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits']
    X_raw = df_infer.drop(columns=targets + ['date', 'number', 'is_winner', 'is_inference'], errors='ignore')

    # KHÔNG dùng get_dummies() ở đây nữa để giữ nguyên categorical (chuẩn bị cho Label Encoding)
    X = X_raw.copy()

    day_data_X = X[df_infer['date'] == infer_date]
    day_data_numbers = df_infer[df_infer['date'] == infer_date]['number'].values

    # Xử lý cho 3D
    if df_infer_3d is not None and not df_infer_3d.empty:
        for col in df_infer_3d.select_dtypes(include="float64").columns:
            df_infer_3d[col] = df_infer_3d[col].astype("float32")
        X_raw_3d = df_infer_3d.drop(columns=targets + ['date', 'number_3d', 'is_winner', 'is_inference'], errors='ignore')
        X_3d = X_raw_3d.copy()
        day_data_X_3d = X_3d[df_infer_3d['date'] == infer_date]
        day_data_numbers_3d = df_infer_3d[df_infer_3d['date'] == infer_date]['number_3d'].values
    else:
        day_data_X_3d = None
        day_data_numbers_3d = None

    return df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d
