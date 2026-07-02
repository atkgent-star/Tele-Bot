import numpy as np
import pandas as pd
import logging
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

class CrossStreamOptimizer:
    """
    Trình tối ưu hóa danh mục đa luồng (Epic 9).
    Quản lý rủi ro khi các luồng đồng thuận hoặc mâu thuẫn.
    """
    
    @staticmethod
    def compute_correlation_matrix(stream_pnl_histories: pd.DataFrame) -> pd.DataFrame:
        """
        Tính ma trận tương quan Pearson giữa các luồng dựa trên lịch sử PnL OOS.
        :param stream_pnl_histories: DataFrame với các cột là tên stream, giá trị là PnL hoặc lợi suất hàng ngày.
        """
        if stream_pnl_histories.empty or len(stream_pnl_histories.columns) < 2:
            logger.warning("Không đủ dữ liệu stream để tính correlation matrix.")
            return pd.DataFrame()
            
        return stream_pnl_histories.corr(method='pearson')

    @staticmethod
    def calculate_amplify_factor(n_agree: int, avg_correlation: float) -> float:
        """
        Tính hệ số khuếch đại (Signal Amplifier) khi nhiều luồng cùng chốt 1 số.
        Công thức: amplify_factor = 1 + (n_agree - 1) * (1 - avg_correlation)
        Nếu correlation > 0.5, hiệu ứng khuếch đại sẽ giảm dần (tránh over-exposure vào tín hiệu trùng lặp).
        """
        if n_agree <= 1:
            return 1.0
            
        # Ràng buộc correlation từ 0 đến 1 (âm thì coi như 0 - không tương quan)
        clamped_corr = max(0.0, min(1.0, avg_correlation))
        
        factor = 1.0 + (n_agree - 1) * (1.0 - clamped_corr)
        return factor

    @staticmethod
    def compute_multi_asset_kelly(covariance_matrix: np.ndarray, mean_returns: np.ndarray) -> np.ndarray:
        """
        Tính phân bổ vốn tối ưu theo Multi-Asset Kelly Criterion.
        F* = Cov^(-1) * Mean
        :param covariance_matrix: Ma trận hiệp phương sai của các luồng (N x N)
        :param mean_returns: Vector lợi suất kỳ vọng của các luồng (N x 1)
        :return: Vector tỷ trọng Kelly (N x 1)
        """
        try:
            # Nghịch đảo ma trận Covariance
            cov_inv = np.linalg.inv(covariance_matrix)
            kelly_fractions = np.dot(cov_inv, mean_returns)
            
            # Giới hạn Kelly không âm (không short-sell trong context dự báo số)
            kelly_fractions = np.clip(kelly_fractions, 0.0, 1.0)
            return kelly_fractions
            
        except np.linalg.LinAlgError:
            logger.error("Singular matrix: Không thể nghịch đảo ma trận Covariance. Fallback về phân bổ đều.")
            n = len(mean_returns)
            return np.ones(n) / n
        except Exception as e:
            logger.error(f"Lỗi tính Multi-Asset Kelly: {e}")
            n = len(mean_returns)
            return np.ones(n) / n
