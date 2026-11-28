import argparse
import sys
import os
import logging
import time
from typing import Optional
import pandas as pd

sys.path.append('.')
from src.strategy.feature_builders.market_regime_builder import (
    DEFAULT_PCA_SNAPSHOT_PATH,
    MarketRegimeVectorBuilder,
)
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def build_and_save_regime_cache(
    region_code: str = "MB",
    output_path: str = "cache/regime_stats_12d_MB.parquet",
    pca_cutoff_date: Optional[str] = None,
    pca_snapshot_path: Optional[str] = None,
    force_refit_pca: bool = True,
):
    """
    Trích xuất và lưu cache 16-D Market Regime Vectors (gồm Causal 4-D PCA) cho toàn bộ lịch sử.
    Đảm bảo 100% Zero Data Leakage: PCA khớp thuần trên date < pca_cutoff_date, mỗi ngày T chỉ đọc [T - max_window -> T-1].
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    logger.info(f"⏳ Đang nạp Feature Matrix cơ sở cho vùng '{region_code}'...")

    df_raw = FeatureEngineer.build_dataset(region_code=region_code, use_cache=True)

    logger.info(f"📊 Đã nạp {len(df_raw)} dòng dữ liệu ({df_raw['date'].nunique()} ngày).")
    logger.info("⚙️ Đang khớp/nạp Causal 4-D PCA & trích xuất Regime Vectors (100% Point-in-Time T-1)...")

    t0 = time.time()
    builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
    snap_target = pca_snapshot_path or str(DEFAULT_PCA_SNAPSHOT_PATH)
    saved_snap = builder.ensure_pca_fitted(
        df_raw,
        snapshot_path=snap_target,
        cutoff_date=pca_cutoff_date,
        force_refit=force_refit_pca,
    )
    logger.info(
        f"🧠 [REGIME-PCA] Snapshot={saved_snap} | causal_cutoff={builder.pca_cutoff_date} | "
        f"components={getattr(builder.pca_model, 'n_components_', None)}"
    )
    regime_df = builder.compute_batch(df_raw)
    elapsed = time.time() - t0

    logger.info(f"✅ Hoàn tất tính toán trong {elapsed:.2f} giây.")
    logger.info(f"💾 Đang lưu cache vào '{output_path}'...")

    regime_df.to_parquet(output_path, index=False)
    logger.info(f"🎉 Đã lưu thành công cache Regime Vectors ({len(regime_df)} ngày, {len(regime_df.columns)} cột).")

    # Safe print verification
    try:
        logger.info(f"Last date: {regime_df['date'].iloc[-1]}, dims: {len(regime_df.columns)}")
    except Exception:
        pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Build 16-D Causal Market Regime Vector Cache (with True 4-D PCA)")
    parser.add_argument("--region", default="MB", help="Region code (default: MB)")
    parser.add_argument("--output", default="cache/regime_stats_12d_MB.parquet", help="Output parquet path")
    parser.add_argument("--pca-cutoff", default=None, help="Strict causal PCA fit cutoff YYYY-MM-DD (default: manifest or max-60d)")
    parser.add_argument("--pca-snapshot", default=None, help="PCA snapshot path (default: cache/regime_pca/pca_latest.pkl)")
    parser.add_argument("--no-refit-pca", action="store_true", help="Load existing pca_latest.pkl instead of refitting")
    args = parser.parse_args()
    build_and_save_regime_cache(
        region_code=args.region,
        output_path=args.output,
        pca_cutoff_date=args.pca_cutoff,
        pca_snapshot_path=args.pca_snapshot,
        force_refit_pca=not args.no_refit_pca,
    )
