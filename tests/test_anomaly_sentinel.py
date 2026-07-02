import pytest
import pandas as pd
import numpy as np
from src.pipeline.anomaly_sentinel import AnomalySentinel
from unittest.mock import patch

def test_sentinel_normal_data():
    """Test dữ liệu bình thường không báo động"""
    sentinel = AnomalySentinel(baseline_cols_count=10)
    
    df = pd.DataFrame(np.random.randn(100, 10))
    # Không NaN, đủ cột, không Outlier
    assert sentinel.detect_anomalies(df) is False

@patch('src.pipeline.anomaly_sentinel.AnomalySentinel._alert_telegram', return_value=True)
def test_sentinel_dropped_columns(mock_alert):
    """Test AC2: Số lượng cột thay đổi đột ngột"""
    sentinel = AnomalySentinel(baseline_cols_count=70)
    
    # Chỉ có 10 cột (rớt cột)
    df = pd.DataFrame(np.random.randn(100, 10))
    assert sentinel.detect_anomalies(df) is True
    
@patch('src.pipeline.anomaly_sentinel.AnomalySentinel._alert_telegram', return_value=True)
def test_sentinel_high_nan_ratio(mock_alert):
    """Test AC2: NaN > 20%"""
    sentinel = AnomalySentinel(baseline_cols_count=10)
    
    df = pd.DataFrame(np.random.randn(100, 10))
    # Set 30% NaN
    df.iloc[:30, :] = np.nan
    
    assert sentinel.detect_anomalies(df) is True
    
@patch('src.pipeline.anomaly_sentinel.AnomalySentinel._alert_telegram', return_value=True)
def test_sentinel_extreme_outlier(mock_alert):
    """Test AC2: Outlier phi lý (> 1.000.000)"""
    sentinel = AnomalySentinel(baseline_cols_count=10)
    
    df = pd.DataFrame(np.random.randn(100, 10))
    # Inject outlier
    df.iloc[0, 0] = 2000000.0
    
    assert sentinel.detect_anomalies(df) is True
