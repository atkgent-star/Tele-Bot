import pytest
import pandas as pd
import numpy as np
from datetime import date
from unittest.mock import patch, MagicMock
from pydantic_graph import GraphRunContext, End

from src.pipeline.v5_state import InferenceState, FetchResult
from src.pipeline.v5_nodes import (
    ValidateDataNode,
    InferenceNode,
    AlertNode,
    Deps
)

@pytest.mark.asyncio
async def test_validate_node_missing_data():
    """Test Validation Node blocks when data is missing"""
    state = InferenceState(target_date=date(2026, 7, 2), stream_name="m1_match2")
    deps = Deps()
    
    # Missing fetch_result
    ctx = MagicMock(spec=GraphRunContext)
    ctx.state = state
    ctx.deps = deps
    
    node = ValidateDataNode()
    result = await node.run(ctx)
    
    assert isinstance(result, AlertNode)
    assert "Thiếu dữ liệu" in state.validation_errors[0]

@pytest.mark.asyncio
async def test_validate_node_anomaly():
    """Test Validation Node blocks on anomaly"""
    state = InferenceState(target_date=date(2026, 7, 2), stream_name="m1_match2")
    state.fetch_result = FetchResult(infer_date="2026-07-02", row_count=10, feature_columns=[])
    
    # Force anomaly with extremely high baseline (deps.baseline_cols=249)
    # But pass a dataframe with only 5 columns
    deps = Deps(baseline_cols=249)
    deps.current_df = pd.DataFrame(np.random.randn(10, 5))
    
    ctx = MagicMock(spec=GraphRunContext)
    ctx.state = state
    ctx.deps = deps
    
    node = ValidateDataNode()
    with patch('src.pipeline.anomaly_sentinel.AnomalySentinel._alert_telegram', return_value=True):
        result = await node.run(ctx)
    
    assert isinstance(result, AlertNode)
    assert "Anomaly" in state.validation_errors[0]

@pytest.mark.asyncio
async def test_validate_node_success():
    """Test Validation Node passes when data is valid"""
    state = InferenceState(target_date=date(2026, 7, 2), stream_name="m1_match2")
    state.fetch_result = FetchResult(infer_date="2026-07-02", row_count=10, feature_columns=[])
    
    deps = Deps(baseline_cols=5) # Match column count precisely or closely
    deps.current_df = pd.DataFrame(np.random.randn(10, 5))
    
    ctx = MagicMock(spec=GraphRunContext)
    ctx.state = state
    ctx.deps = deps
    
    node = ValidateDataNode()
    # Mock InteractionFeatureGenerator to just return df
    with patch('src.features.interaction_features.InteractionFeatureGenerator.generate_interactions', return_value=deps.current_df):
        result = await node.run(ctx)
        
    assert isinstance(result, InferenceNode)
    assert state.is_valid is True
