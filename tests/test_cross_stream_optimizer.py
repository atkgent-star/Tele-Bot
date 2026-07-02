import numpy as np
import pandas as pd
import pytest
from src.strategy.cross_stream_optimizer import CrossStreamOptimizer

def test_amplify_factor_independent_streams():
    """Test khuếch đại khi 2 luồng độc lập (correlation = 0)"""
    n_agree = 2
    avg_corr = 0.0
    factor = CrossStreamOptimizer.calculate_amplify_factor(n_agree, avg_corr)
    # 1 + (2-1)*(1-0) = 2.0
    assert factor == 2.0

def test_amplify_factor_highly_correlated_streams():
    """Test khuếch đại khi 2 luồng tương quan cao (correlation = 0.9)"""
    n_agree = 2
    avg_corr = 0.9
    factor = CrossStreamOptimizer.calculate_amplify_factor(n_agree, avg_corr)
    # 1 + (2-1)*(1-0.9) = 1.1 (Không khuếch đại nhiều vì tín hiệu trùng lặp)
    assert np.isclose(factor, 1.1)
    
def test_amplify_factor_single_stream():
    """Test khi chỉ 1 luồng ra tín hiệu"""
    factor = CrossStreamOptimizer.calculate_amplify_factor(1, 0.5)
    assert factor == 1.0

def test_multi_asset_kelly():
    """Test phân bổ Kelly với ma trận Covariance hợp lệ"""
    # 2 luồng không tương quan, variance luồng 1 = 0.04, luồng 2 = 0.01
    cov_matrix = np.array([
        [0.04, 0.00],
        [0.00, 0.01]
    ])
    mean_returns = np.array([0.02, 0.01])
    
    # K1 = 0.02 / 0.04 = 0.5
    # K2 = 0.01 / 0.01 = 1.0
    kelly_fracs = CrossStreamOptimizer.compute_multi_asset_kelly(cov_matrix, mean_returns)
    assert np.isclose(kelly_fracs[0], 0.5)
    assert np.isclose(kelly_fracs[1], 1.0)
    
def test_multi_asset_kelly_singular_matrix():
    """Test fallback khi Covariance matrix không thể nghịch đảo"""
    cov_matrix = np.array([
        [0.01, 0.01],
        [0.01, 0.01]
    ])
    mean_returns = np.array([0.02, 0.02])
    
    # Phải fallback về mảng chia đều
    kelly_fracs = CrossStreamOptimizer.compute_multi_asset_kelly(cov_matrix, mean_returns)
    assert np.isclose(kelly_fracs[0], 0.5)
    assert np.isclose(kelly_fracs[1], 0.5)
