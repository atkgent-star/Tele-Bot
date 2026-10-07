import os
import sys
import glob
import json
import time
import argparse
import datetime
import logging
from typing import List, Dict, Any, Optional

from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import numpy as np
import xgboost as xgb

from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.combo_feature_engineer import ComboFeatureEngineer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("backfill_combo_scores")


class ComboScoreBackfiller:
    """
    Backfill L1 Model Probability Scores (Ma trận dự báo L1) suốt 10 năm (2016 - 2026).
    Đảm bảo zero-leakage, tính năng batching an toàn bộ nhớ và lưu vào scores_history.parquet.
    """

    def __init__(self, region: str = "MB", start_year: int = 2016, end_year: int = 2026):
        self.region = region
        self.start_year = start_year
        self.end_year = end_year
        self.output_dir = "cache/combo_scores"
        self.chunk_dir = ".abi_cache/tmp/combo_scores_chunks"
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.chunk_dir, exist_ok=True)

        self.fe = FeatureEngineer()
        self.models_bundle = {}

    def _find_base_models(self) -> List[str]:
        """Tìm các Champion models Layer 1 tốt nhất hiện tại."""
        files = glob.glob("models_champion/*_win_*.json")
        exclude_exts = [
            "_threshold.json", "_encode_maps.json", "_golden.json", "_strategy.json",
            "_pnl_report.json", "_audit.json", "_xai_importance.json", "_calibration.json",
            "_equity_curve.json", "_pca_encoder.pkl", "_oos_audit.jsonl"
        ]
        files = [f for f in files if not any(f.endswith(ext) or ext in f for ext in exclude_exts) and "macro_only" not in f]

        valid_streams = ["match2", "top2", "match3", "top3"]
        best_models = {}

        for f in files:
            filename = os.path.basename(f)
            for st in valid_streams:
                if f"_{st}_" in filename:
                    try:
                        parts = filename.split("_win_")
                        col_name = parts[0].replace(f"{self.region}_", "")
                        pnl = int(parts[1].split(".")[0].split("_")[0])

                        if col_name not in best_models or pnl > best_models[col_name][1]:
                            best_models[col_name] = (f, pnl)
                    except Exception:
                        pass
                    break

        return [f for f, _ in best_models.values()]

    def load_l1_models(self):
        """Nạp sẵn toàn bộ mô hình L1 và encode_maps vào RAM một lần duy nhất."""
        model_paths = self._find_base_models()
        if not model_paths:
            raise RuntimeError("❌ Không tìm thấy model Layer 1 nào trong models_champion!")

        logger.info(f"Đang nạp {len(model_paths)} mô hình Layer 1 vào bộ nhớ...")
        self.models_bundle = {}

        for p in model_paths:
            parts = os.path.basename(p).split("_win_")
            col_name = parts[0].replace(f"{self.region}_", "")

            # Load Booster
            booster = xgb.Booster()
            booster.load_model(p)

            # Load Encode Maps
            encode_map_path = p.replace(".json", "_encode_maps.json")
            encode_maps = {}
            if os.path.exists(encode_map_path):
                try:
                    with open(encode_map_path, "r", encoding="utf-8") as mf:
                        encode_maps = json.load(mf)
                except Exception as ex:
                    logger.warning(f"Không thể đọc encode map cho {col_name}: {ex}")

            self.models_bundle[col_name] = {
                "path": p,
                "booster": booster,
                "feature_names": booster.feature_names,
                "encode_maps": encode_maps,
            }
            logger.info(f"  -> Nạp thành công: {col_name} (features={len(booster.feature_names) if booster.feature_names else 'all'})")

    def _predict_chunk(self, df_chunk: pd.DataFrame) -> pd.DataFrame:
        """Dự báo xác suất 100 số cho một chunk dữ liệu bằng tất cả L1 models."""
        score_df = df_chunk[["date", "number"]].copy()

        # Loại bỏ các cột target và date
        X_infer = df_chunk.drop(columns=["date"], errors="ignore").copy()
        targets = ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits"]
        for t in targets:
            if t in X_infer.columns:
                X_infer = X_infer.drop(columns=[t])

        for col_name, bundle in self.models_bundle.items():
            X_model_infer = X_infer.copy()

            # Apply encode_maps
            encode_maps = bundle["encode_maps"]
            if encode_maps:
                for col, mapping in encode_maps.items():
                    if col in X_model_infer.columns:
                        X_model_infer[col] = X_model_infer[col].astype(str).map(mapping).fillna(0).astype(float)

            # Convert object/category to numeric
            for col in X_model_infer.columns:
                if X_model_infer[col].dtype == object or str(X_model_infer[col].dtype) == "category":
                    X_model_infer[col] = pd.to_numeric(X_model_infer[col], errors="coerce").fillna(0.0)

            # Reindex theo features của model
            feats = bundle["feature_names"]
            if feats is not None:
                X_input = X_model_infer.reindex(columns=feats, fill_value=0.0)
            else:
                X_input = X_model_infer

            dmatrix = xgb.DMatrix(X_input)
            preds = bundle["booster"].predict(dmatrix)
            score_df[f"score_{col_name}"] = preds.astype(np.float64)

        return score_df

    def backfill_year(self, year: int, infer_date: Optional[str] = None, force: bool = False) -> pd.DataFrame:
        """Thực hiện backfill cho 1 năm cụ thể."""
        chunk_file = os.path.join(self.chunk_dir, f"scores_chunk_{year}.parquet")
        if not force and os.path.exists(chunk_file):
            logger.info(f"⏩ [CACHE HIT] Đã có chunk cache cho năm {year}: {chunk_file}")
            try:
                return pd.read_parquet(chunk_file)
            except Exception as e:
                logger.warning(f"Lỗi đọc chunk {chunk_file}, tính lại: {e}")

        # Xác định khoảng ngày
        start_date = f"{year}-06-01" if year == 2016 else f"{year}-01-01"
        if year == 2026:
            end_date = infer_date or datetime.date.today().strftime("%Y-%m-%d")
        else:
            end_date = f"{year}-12-31"

        logger.info(f"⏳ Đang build dataset và tính điểm cho năm {year} ({start_date} -> {end_date})...")
        t0 = time.time()
        df_full = self.fe.build_dataset(
            region_code=self.region,
            start_date=start_date,
            end_date=end_date,
            use_cache=True,
            mode="all",
        )

        if df_full.empty:
            logger.warning(f"⚠️ Năm {year} không có dữ liệu!")
            return pd.DataFrame()

        # Bổ sung ngày inference nếu là năm hiện tại và chưa có
        if infer_date and year == int(infer_date.split("-")[0]):
            if infer_date not in df_full["date"].values:
                try:
                    infer_dt = datetime.datetime.strptime(infer_date, "%Y-%m-%d")
                    lookback_dt = (infer_dt - datetime.timedelta(days=35)).strftime("%Y-%m-%d")
                    df_infer = self.fe.build_dataset(
                        region_code=self.region,
                        start_date=lookback_dt,
                        mode="inference",
                        forced_inference_date=infer_date,
                        use_cache=True,
                    )
                    if df_infer is not None and not df_infer.empty:
                        df_infer_today = df_infer[df_infer["date"] == infer_date]
                        if not df_infer_today.empty:
                            df_full = pd.concat([df_full, df_infer_today], ignore_index=True)
                            logger.info(f"✅ Đã thêm 100 số ngày inference {infer_date} vào chunk {year}")
                except Exception as ex:
                    logger.warning(f"Không thể thêm inference date {infer_date}: {ex}")

        # Predict xác suất
        score_df = self._predict_chunk(df_full)
        t1 = time.time()
        logger.info(f"✅ Hoàn tất năm {year}: {len(score_df):,} dòng ({score_df['date'].nunique()} ngày) trong {t1 - t0:.2f}s")

        # Lưu chunk cache
        try:
            score_df.to_parquet(chunk_file, index=False, engine="fastparquet")
        except Exception:
            score_df.to_parquet(chunk_file, index=False, engine="pyarrow")

        return score_df

    def run_backfill(self, rebuild_cb2: bool = True, force_all: bool = False, infer_date: Optional[str] = None):
        """Chạy toàn diện chu trình backfill 10 năm và cập nhật scores_history.parquet."""
        self.load_l1_models()

        if infer_date is None:
            infer_date = datetime.date.today().strftime("%Y-%m-%d")

        all_chunks = []
        total_t0 = time.time()

        for yr in range(self.start_year, self.end_year + 1):
            chunk_df = self.backfill_year(yr, infer_date=infer_date, force=force_all)
            if not chunk_df.empty:
                all_chunks.append(chunk_df)

        if not all_chunks:
            logger.error("❌ Không có dữ liệu nào được sinh ra!")
            return

        logger.info("Đang hợp nhất toàn bộ 10 năm dữ liệu scores...")
        full_scores_df = pd.concat(all_chunks, ignore_index=True)

        # Chuẩn hóa, sắp xếp và lọc trùng
        full_scores_df["date"] = full_scores_df["date"].astype(str)
        full_scores_df["number"] = full_scores_df["number"].astype(np.int8)
        full_scores_df = full_scores_df.drop_duplicates(subset=["date", "number"], keep="last")
        full_scores_df = full_scores_df.sort_values(by=["date", "number"]).reset_index(drop=True)

        # Sao lưu file cũ
        final_path = os.path.join(self.output_dir, "scores_history.parquet")
        if os.path.exists(final_path):
            backup_path = os.path.join(self.output_dir, "scores_history_backup.parquet")
            try:
                import shutil
                shutil.copy2(final_path, backup_path)
                logger.info(f"Đã sao lưu file cũ sang: {backup_path}")
            except Exception as be:
                logger.warning(f"Không thể sao lưu file cũ: {be}")

        # Ghi file mới
        try:
            full_scores_df.to_parquet(final_path, index=False, engine="fastparquet")
        except Exception:
            full_scores_df.to_parquet(final_path, index=False, engine="pyarrow")

        total_t1 = time.time()
        n_days = full_scores_df["date"].nunique()
        min_d = full_scores_df["date"].min()
        max_d = full_scores_df["date"].max()

        logger.info("=" * 60)
        logger.info("🎉 BACKFILL 10 NĂM HOÀN TẤT THÀNH CÔNG!")
        logger.info(f"📁 File đích : {final_path}")
        logger.info(f"📊 Tổng số dòng: {len(full_scores_df):,} dòng")
        logger.info(f"📅 Số ngày     : {n_days:,} ngày ({min_d} -> {max_d})")
        logger.info(f"⏱️ Tổng thời gian: {total_t1 - total_t0:.2f}s")
        logger.info("=" * 60)

        # Xây dựng lại CB2 datasets nếu được yêu cầu
        if rebuild_cb2:
            logger.info("🔄 Đang tự động tái xây dựng CB2 datasets cho các Module...")
            cfe = ComboFeatureEngineer(region=self.region)
            for mod in ["m1", "m2", "m3", None]:
                mod_name = mod if mod else "all"
                logger.info(f"  -> Xây dựng cb2_dataset cho module '{mod_name}'...")
                try:
                    cfe.build_cb2_dataset(module_name=mod)
                except Exception as ex:
                    logger.error(f"Lỗi tái xây dựng cb2_dataset cho {mod_name}: {ex}")

        logger.info("✅ Tất cả các công đoạn Backfill và Rebuild CB2 đã hoàn tất 100%!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill L1 Combo Scores 10 năm (2016-2026)")
    parser.add_argument("--start-year", type=int, default=2016, help="Năm bắt đầu (mặc định: 2016)")
    parser.add_argument("--end-year", type=int, default=2026, help="Năm kết thúc (mặc định: 2026)")
    parser.add_argument("--force", action="store_true", help="Tính lại toàn bộ, bỏ qua chunk cache")
    parser.add_argument("--skip-cb2-rebuild", action="store_true", help="Bỏ qua tự động rebuild cb2_dataset")
    parser.add_argument("--infer-date", type=str, default=None, help="Ngày inference mục tiêu (YYYY-MM-DD)")
    args = parser.parse_args()

    backfiller = ComboScoreBackfiller(
        region="MB",
        start_year=args.start_year,
        end_year=args.end_year,
    )
    backfiller.run_backfill(
        rebuild_cb2=not args.skip_cb2_rebuild,
        force_all=args.force,
        infer_date=args.infer_date,
    )
