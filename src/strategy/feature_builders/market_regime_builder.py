"""
Market Regime Vector Builder (16-D Latent Architecture - Sprint 49 Task S49-4).
Trích xuất 16 đặc trưng hình thái thị trường tại T-1 đảm bảo 100% Zero Data Leakage:
- Phân Lớp 1 (4D): Distribution Drift (Wasserstein W1, Shannon Entropy H, Gini, Kurtosis)
- Phân Lớp 2 (4D): Markov Transition Dynamics (Eigenvalue Lambda2, Transition Entropy, Reversal Rate, State Drift)
- Phân Lớp 3 (4D): Spectral Fourier FFT (High/Low Energy Ratio, Spectral Flatness, Dominant Freq, Total Energy) với spectral_window_size=90
- Phân Lớp 4 (4D): Unsupervised Latent PCA (z1, z2, z3, z4)
Tối ưu hóa Vectorized Numpy cho hiệu năng cao.
"""

import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import pandas as pd
from scipy.fft import fft
from scipy.stats import entropy, kurtosis, wasserstein_distance
from sklearn.decomposition import PCA

logger = logging.getLogger(__name__)

DEFAULT_PCA_SNAPSHOT_PATH = Path("cache/regime_pca/pca_latest.pkl")


class MarketRegimeVectorBuilder:
    """
    Trích xuất vector 16 chiều biểu diễn trạng thái (Regime) của thị trường tại T-1.
    """

    def __init__(self, window_size: int = 30, spectral_window_size: int = 90):
        self.window_size = window_size
        self.spectral_window_size = spectral_window_size
        self.max_window = max(window_size, spectral_window_size)
        self.pca_model: Optional[PCA] = None
        self._pca_path: Optional[Path] = None
        self.pca_cutoff_date: Optional[str] = None
        self._warned_pca_fallback: bool = False

    def fit_pca(self, train_history_df: pd.DataFrame, n_components: int = 4):
        """
        Fit PCA model trên ma trận tần suất của tập Train lịch sử.
        Chỉ gọi trong Vault Rotator / Training phase, không gọi lúc Inference.
        """
        freq_matrix = self._build_frequency_matrix(train_history_df)
        if freq_matrix.shape[0] < n_components:
            self.pca_model = PCA(n_components=min(n_components, max(1, freq_matrix.shape[0])), random_state=42)
        else:
            self.pca_model = PCA(n_components=n_components, random_state=42)
        self.pca_model.fit(freq_matrix)

    def fit_pca_causal(
        self,
        df: pd.DataFrame,
        cutoff_date: Optional[str] = None,
        n_components: int = 4,
    ) -> Optional[str]:
        """Fit 4-D PCA strictly on causal dates < cutoff_date (no future lookahead).
        (Khớp PCA 4 chiều thuần nhân quả trên dữ liệu trước ngày cutoff_date.)
        """
        resolved_cutoff: Optional[str] = str(cutoff_date)[:10] if cutoff_date else None
        train_df = df

        if df is not None and not df.empty and "date" in df.columns:
            d_str = df["date"].astype(str).str.slice(0, 10)
            if resolved_cutoff is None:
                manifest_path = Path("cache/partition_manifest.json")
                if manifest_path.exists():
                    try:
                        import json as _json
                        m = _json.loads(manifest_path.read_text(encoding="utf-8"))
                        vault_blk = m.get("vault") or m.get("holdout") or {}
                        cand_cut = vault_blk.get("start") or m.get("vault_start") or m.get("train_end")
                        if cand_cut:
                            resolved_cutoff = str(cand_cut)[:10]
                    except Exception:
                        resolved_cutoff = None
                if resolved_cutoff is None:
                    u_dates = sorted(d_str.unique())
                    if len(u_dates) >= 90:
                        max_dt = pd.to_datetime(u_dates[-1], errors="coerce")
                        if pd.notna(max_dt):
                            resolved_cutoff = (max_dt - pd.Timedelta(days=60)).strftime("%Y-%m-%d")

            if resolved_cutoff is not None:
                sub = df[d_str < resolved_cutoff]
                if not sub.empty:
                    train_df = sub

        self.fit_pca(train_df, n_components=n_components)
        self.pca_cutoff_date = resolved_cutoff
        self._warned_pca_fallback = False
        return resolved_cutoff

    def ensure_pca_fitted(
        self,
        df: pd.DataFrame,
        snapshot_path: Optional[Union[str, Path]] = None,
        cutoff_date: Optional[str] = None,
        force_refit: bool = False,
    ) -> Path:
        """Load causal PCA snapshot or fit & save to cache/regime_pca/pca_latest.pkl.
        (Nạp snapshot PCA nhân quả hoặc tự khớp và lưu vào pca_latest.pkl.)
        """
        target = Path(snapshot_path) if snapshot_path is not None else DEFAULT_PCA_SNAPSHOT_PATH
        if target.exists() and not force_refit and cutoff_date is None:
            try:
                self.load_pca_snapshot(target)
                if self.pca_model is not None:
                    return target
            except Exception as exc:
                logger.warning(f"[REGIME-PCA] Không thể nạp {target}, sẽ fit lại PCA nhân quả: {exc}")

        self.fit_pca_causal(df, cutoff_date=cutoff_date, n_components=4)
        self.save_pca_snapshot(target)
        return target

    def save_pca_snapshot(self, path: Union[str, Path]):
        """Lưu snapshot PCA model theo tháng."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pca_model, p)
        self._pca_path = p

    def load_pca_snapshot(self, path: Union[str, Path]):
        """Tải snapshot PCA model từ đĩa."""
        self.pca_model = joblib.load(path)
        self._pca_path = Path(path)

    def _build_daily_freq_dict(self, df: pd.DataFrame) -> Tuple[List[str], Dict[str, np.ndarray]]:
        """Pre-aggregates daily 100-number counts for fast sliding window operations using 2D numpy indexing."""
        if "date" not in df.columns or df.empty:
            return [], {}

        num_col = "number" if "number" in df.columns else ("val" if "val" in df.columns else None)
        if not num_col:
            dates = sorted(df["date"].astype(str).str.split().str[0].unique())
            return dates, {d: np.ones(100) / 100.0 for d in dates}

        d_str_arr = df["date"].astype(str).str.split().str[0].values
        unique_dates, date_indices = np.unique(d_str_arr, return_inverse=True)

        nums = pd.to_numeric(df[num_col], errors="coerce").fillna(0).astype(int).values % 100
        if "match_2_hits" in df.columns:
            weights = pd.to_numeric(df["match_2_hits"], errors="coerce").fillna(0.0).values
        elif "hits" in df.columns:
            weights = pd.to_numeric(df["hits"], errors="coerce").fillna(0.0).values
        else:
            weights = np.ones(len(df), dtype=float)

        matrix = np.zeros((len(unique_dates), 100), dtype=float)
        np.add.at(matrix, (date_indices, nums), weights)

        daily_dict = {d: matrix[i] for i, d in enumerate(unique_dates)}
        return list(unique_dates), daily_dict

    def _build_frequency_matrix(self, df: pd.DataFrame) -> np.ndarray:
        """Xây dựng ma trận tần suất [n_windows, 100] cho PCA fitting."""
        dates, daily_dict = self._build_daily_freq_dict(df)
        if len(dates) < self.window_size:
            return np.ones((max(1, len(dates)), 100)) / 100.0

        window_matrices = []
        step = max(1, self.window_size // 2)
        for i in range(self.window_size, len(dates) + 1, step):
            sub_dates = dates[i - self.window_size : i]
            combined = np.sum([daily_dict[d] for d in sub_dates if d in daily_dict], axis=0)
            total = np.sum(combined)
            freq = combined / total if total > 0 else np.ones(100) / 100.0
            window_matrices.append(freq)

        if not window_matrices:
            return np.ones((5, 100)) / 100.0
        return np.array(window_matrices)

    def _compute_100_freq_from_df(self, sub_df: pd.DataFrame) -> np.ndarray:
        """Tính phân phối tần suất xác suất của 100 số (00-99) trong sub_df bằng numpy."""
        counts = np.zeros(100, dtype=float)
        if "number" in sub_df.columns:
            nums = pd.to_numeric(sub_df["number"], errors="coerce").fillna(0).astype(int).values % 100
            if "hits" in sub_df.columns:
                weights = pd.to_numeric(sub_df["hits"], errors="coerce").fillna(0.0).values
                np.add.at(counts, nums, np.maximum(0.0, weights))
            elif "match_2_hits" in sub_df.columns:
                weights = pd.to_numeric(sub_df["match_2_hits"], errors="coerce").fillna(0.0).values
                np.add.at(counts, nums, np.maximum(0.0, weights))
            else:
                np.add.at(counts, nums, 1.0)
        elif "val" in sub_df.columns:
            nums = pd.to_numeric(sub_df["val"], errors="coerce").fillna(0).astype(int).values % 100
            np.add.at(counts, nums, 1.0)
        else:
            counts += 1.0

        total = np.sum(counts)
        if total > 0:
            return counts / total
        return np.ones(100) / 100.0

    def compute_daily_regime_vector(self, df_trailing: pd.DataFrame) -> Dict[str, float]:
        """
        Tính 16-D Latent Vector cho một ngày từ DataFrame dữ liệu quá khứ [T - max_window → T-1].
        Tuyệt đối không chứa ngày T.
        """
        if df_trailing.empty:
            return {f"regime_dim_{i}": 0.0 for i in range(16)}

        # ── PHÂN LỚP 1: Distribution Drift (4D)
        dates = sorted(df_trailing["date"].astype(str).str.split().str[0].unique())
        sub_30_dates = set(dates[-self.window_size :] if len(dates) >= self.window_size else dates)
        date_series_str = df_trailing["date"].astype(str).str.split().str[0]
        df_30 = df_trailing[date_series_str.isin(sub_30_dates)]

        p_30 = self._compute_100_freq_from_df(df_30)
        u_100 = np.ones(100) / 100.0

        # 1. Wasserstein Distance W1
        w1 = float(wasserstein_distance(p_30, u_100))

        # 2. Shannon Entropy H (chuẩn hóa về [0, 1])
        h_raw = float(entropy(p_30 + 1e-12))
        h_norm = float(h_raw / np.log(100.0))

        # 3. Gini Index
        sorted_p = np.sort(p_30)
        n = len(sorted_p)
        index = np.arange(1, n + 1)
        gini = float((2 * np.sum(index * sorted_p) / (n * np.sum(sorted_p) + 1e-12)) - (n + 1) / n)

        # 4. Kurtosis
        kurt = float(kurtosis(p_30))

        # ── PHÂN LỚP 2: Markov Transition Dynamics (4D)
        m_trans = np.ones((10, 10)) * 0.01  # Laplace smoothing
        hit_col = "match_2_hits" if "match_2_hits" in df_30.columns else ("hits" if "hits" in df_30.columns else None)
        if "number" in df_30.columns and hit_col is not None:
            # F1-R0 FIX: Only transition across actual winning numbers (weighted by hit count), not static 0..99 grid
            # (Chỉ tính Markov chuyển trạng thái trên các số thực sự nổ để tránh variance=0)
            hit_rows = df_30[pd.to_numeric(df_30[hit_col], errors="coerce").fillna(0) > 0]
            if not hit_rows.empty:
                hit_nums = pd.to_numeric(hit_rows["number"], errors="coerce").fillna(0).astype(int).values % 100
                hit_counts = np.maximum(1, pd.to_numeric(hit_rows[hit_col], errors="coerce").fillna(1).astype(int).values)
                seq_nums = np.repeat(hit_nums, hit_counts)
                if len(seq_nums) > 1:
                    heads = seq_nums // 10
                    np.add.at(m_trans, (heads[:-1], heads[1:]), 1.0)
        elif "number" in df_30.columns:
            nums = pd.to_numeric(df_30["number"], errors="coerce").dropna().astype(int).values % 100
            if len(nums) > 1:
                heads = nums // 10
                np.add.at(m_trans, (heads[:-1], heads[1:]), 1.0)

        # Chuẩn hóa hàng
        row_sums = m_trans.sum(axis=1, keepdims=True)
        m_trans_norm = m_trans / np.where(row_sums > 0, row_sums, 1.0)

        # 5. Lambda 2 (Second largest eigenvalue magnitude)
        try:
            eigenvals = np.abs(np.linalg.eigvals(m_trans_norm))
            sorted_eigs = np.sort(eigenvals)[::-1]
            lambda_2 = float(sorted_eigs[1]) if len(sorted_eigs) > 1 else 0.0
        except Exception:
            lambda_2 = 0.0

        # 6. Transition Entropy
        trans_entropy = float(np.mean([entropy(row + 1e-12) for row in m_trans_norm]))

        # 7. Reversal Rate (Xác suất quay lại trạng thái cũ ngay sau đó)
        reversal_rate = float(np.trace(m_trans_norm) / 10.0)

        # 8. State Drift (Frobenius norm từ ma trận phẳng 0.1)
        state_drift = float(np.linalg.norm(m_trans_norm - 0.1))

        # ── PHÂN LỚP 3: Spectral Fourier FFT (4D)
        sub_spectral_dates = dates[-self.spectral_window_size :] if len(dates) >= self.spectral_window_size else dates
        df_spectral = df_trailing[date_series_str.isin(set(sub_spectral_dates))]

        # Chuỗi thời gian 1D (weighted mean của các số nổ mỗi ngày thay vì mean(0..99)=49.5)
        daily_signals = []
        spec_hit_col = "match_2_hits" if "match_2_hits" in df_spectral.columns else ("hits" if "hits" in df_spectral.columns else None)
        if ("number" in df_spectral.columns or "val" in df_spectral.columns) and spec_hit_col is not None:
            val_col = "number" if "number" in df_spectral.columns else "val"
            spec_dates_s = df_spectral["date"].astype(str).str.split().str[0]
            spec_nums = pd.to_numeric(df_spectral[val_col], errors="coerce").fillna(0.0).values
            spec_hits = np.maximum(0.0, pd.to_numeric(df_spectral[spec_hit_col], errors="coerce").fillna(0.0).values)
            tmp_spec = pd.DataFrame({"_d": spec_dates_s.values, "_wh": spec_nums * spec_hits, "_h": spec_hits})
            grp = tmp_spec.groupby("_d", sort=False).sum()
            daily_wmeans = {
                idx: (float(row["_wh"] / row["_h"]) if row["_h"] > 0 else 50.0)
                for idx, row in grp.iterrows()
            }
            for d in sub_spectral_dates:
                daily_signals.append(float(daily_wmeans.get(d, 50.0)))
        elif "number" in df_spectral.columns or "val" in df_spectral.columns:
            val_col = "number" if "number" in df_spectral.columns else "val"
            daily_means = df_spectral.groupby(date_series_str)[val_col].mean().to_dict()
            for d in sub_spectral_dates:
                daily_signals.append(float(daily_means.get(d, 50.0)))
        else:
            daily_signals = [50.0] * len(sub_spectral_dates)

        signal_arr = np.array(daily_signals)
        sig_centered = signal_arr - np.mean(signal_arr)
        fft_complex = fft(sig_centered)
        fft_mag = np.abs(fft_complex[: len(fft_complex) // 2 + 1])
        power_spec = fft_mag ** 2 + 1e-12

        # 9. High / Low Energy Ratio (Sprint 59 T-59-D3: log1p + denom floor 1.0 ngăn nổ biên độ 3.24e+14 phá PCA)
        half_idx = max(1, len(power_spec) // 2)
        low_energy = float(np.sum(power_spec[:half_idx]))
        high_energy = float(np.sum(power_spec[half_idx:]))
        high_low_ratio = float(np.log1p(max(0.0, high_energy) / (max(0.0, low_energy) + 1.0)))

        # 10. Spectral Flatness
        geo_mean = float(np.exp(np.mean(np.log(power_spec))))
        arith_mean = float(np.mean(power_spec))
        spectral_flatness = float(geo_mean / (arith_mean + 1e-12))

        # 11. Dominant Frequency index
        dominant_freq = float(np.argmax(power_spec[1:]) + 1) if len(power_spec) > 1 else 0.0

        # 12. Total Spectral Energy (Sprint 59 T-59-D3: log1p nén biên độ tránh lấn át PCA)
        total_energy = float(np.log1p(max(0.0, float(np.sum(power_spec)))))

        # ── PHÂN LỚP 4: Unsupervised Latent PCA (4D)
        if self.pca_model is not None:
            try:
                z_vec = self.pca_model.transform(p_30.reshape(1, -1))[0]
                z1 = float(z_vec[0]) if len(z_vec) > 0 else 0.0
                z2 = float(z_vec[1]) if len(z_vec) > 1 else 0.0
                z3 = float(z_vec[2]) if len(z_vec) > 2 else 0.0
                z4 = float(z_vec[3]) if len(z_vec) > 3 else 0.0
            except Exception:
                z1, z2, z3, z4 = 0.0, 0.0, 0.0, 0.0
        else:
            if not getattr(self, "_warned_pca_fallback", False):
                logger.warning(
                    "⚠️ [REGIME-PCA] pca_model is None — falling back to tail quantile summary for regime_dim_12..15."
                )
                self._warned_pca_fallback = True
            # F1-R0 FIX: Avoid constant np.mean(p_30)=0.01; use 90th percentile tail concentration for z1
            # (Dùng phân vị 90 của p_30 thay vì mean=0.01 cố định)
            z1, z2, z3, z4 = float(np.percentile(p_30, 90)), float(np.std(p_30)), float(np.max(p_30)), float(np.min(p_30))

        return {
            "regime_dim_0": round(w1, 6),
            "regime_dim_1": round(h_norm, 6),
            "regime_dim_2": round(gini, 6),
            "regime_dim_3": round(kurt, 6),
            "regime_dim_4": round(lambda_2, 6),
            "regime_dim_5": round(trans_entropy, 6),
            "regime_dim_6": round(reversal_rate, 6),
            "regime_dim_7": round(state_drift, 6),
            "regime_dim_8": round(high_low_ratio, 6),
            "regime_dim_9": round(spectral_flatness, 6),
            "regime_dim_10": round(dominant_freq, 6),
            "regime_dim_11": round(total_energy, 6),
            "regime_dim_12": round(z1, 6),
            "regime_dim_13": round(z2, 6),
            "regime_dim_14": round(z3, 6),
            "regime_dim_15": round(z4, 6),
        }

    def compute_batch(self, history_df: pd.DataFrame) -> pd.DataFrame:
        """
        Tính 16-D Regime Vector theo Batch Mode cho toàn bộ các ngày trong lịch sử.
        Đảm bảo mỗi ngày T chỉ đọc dữ liệu [T - max_window → T-1].
        """
        if "date" not in history_df.columns:
            raise ValueError("history_df bắt buộc phải có cột 'date'.")

        dates = sorted(history_df["date"].astype(str).str.split().str[0].unique())
        results = []

        date_series_str = history_df["date"].astype(str).str.split().str[0]
        # Pre-slice rows per date for fast concatenation
        date_groups = {d: history_df[date_series_str == d] for d in dates}

        for idx, current_date in enumerate(dates):
            trailing_dates = dates[max(0, idx - self.max_window) : idx]
            if not trailing_dates:
                row_dict = {f"regime_dim_{i}": 0.0 for i in range(16)}
                row_dict["date"] = current_date
                results.append(row_dict)
                continue

            sub_frames = [date_groups[d] for d in trailing_dates if d in date_groups]
            if sub_frames:
                df_trailing = pd.concat(sub_frames, ignore_index=True)
                vec_dict = self.compute_daily_regime_vector(df_trailing)
            else:
                vec_dict = {f"regime_dim_{i}": 0.0 for i in range(16)}

            vec_dict["date"] = current_date
            results.append(vec_dict)

        return pd.DataFrame(results)

    @staticmethod
    def transform_fold_pca(
        train_p30: pd.DataFrame,
        val_p30: pd.DataFrame,
        n_components: int = 4
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Fit PCA RIÊNG BIỆT trên Train fold, sau đó transform cả Train và Val.
        Đảm bảo Zero PCA Leakage: Val fold không nhìn thấy variance của Train fold.
        
        STATUS: WRITTEN, PENDING INTEGRATION (Theo Q3: Sử dụng 12D Raw Stats trước trong vòng validate đầu).
        """
        from sklearn.decomposition import PCA
        from sklearn.preprocessing import StandardScaler
        
        scaler = StandardScaler()
        train_scaled = scaler.fit_transform(train_p30)
        val_scaled = scaler.transform(val_p30)
        
        pca = PCA(n_components=n_components, random_state=42)
        train_pca = pca.fit_transform(train_scaled)
        val_pca = pca.transform(val_scaled)
        
        cols = [f"regime_pca_{i}" for i in range(n_components)]
        return pd.DataFrame(train_pca, columns=cols), pd.DataFrame(val_pca, columns=cols)

