import pytest
from datetime import date
from unittest.mock import patch, MagicMock
from src.pipeline.v5_state import InferenceState
from src.pipeline.v5_graph_runner import run_pipeline_for_stream

class MockGraphRunResult:
    def __init__(self, state):
        self.state = state

@pytest.mark.asyncio
async def test_run_pipeline_for_stream_success():
    mock_final_state = InferenceState(target_date=date(2026, 7, 2), stream_name="m1_match2")
    mock_final_state.is_valid = True
    
    with patch("src.pipeline.v5_graph_runner.agentic_graph.run", return_value=MockGraphRunResult(mock_final_state)):
        result_state = await run_pipeline_for_stream(date(2026, 7, 2), "m1_match2")
        assert result_state.is_valid is True
        assert result_state.stream_name == "m1_match2"

@pytest.mark.asyncio
async def test_run_pipeline_for_stream_failure():
    mock_final_state = InferenceState(target_date=date(2026, 7, 2), stream_name="m1_match2")
    mock_final_state.is_valid = False
    mock_final_state.validation_errors = ["Simulated Error"]
    
    with patch("src.pipeline.v5_graph_runner.agentic_graph.run", return_value=MockGraphRunResult(mock_final_state)):
        result_state = await run_pipeline_for_stream(date(2026, 7, 2), "m1_match2")
        assert result_state.is_valid is False
        assert "Simulated Error" in result_state.validation_errors
