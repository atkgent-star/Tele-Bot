import pytest
from datetime import date
from unittest.mock import patch, AsyncMock, MagicMock
from pydantic_graph import End
from src.pipeline.v5_state import InferenceState
from src.pipeline.v5_graph_runner import run_pipeline_for_stream


@pytest.mark.asyncio
async def test_run_pipeline_for_stream_success():
    """Test pipeline chạy thành công — mock toàn bộ node chain trả về End ngay lập tức"""
    with patch(
        "src.pipeline.v5_graph_runner.FetchDataNode.run",
        new_callable=AsyncMock,
        return_value=End(None)
    ):
        # Đặt is_valid = True trước khi pipeline chạy qua mock state
        with patch("src.pipeline.v5_graph_runner.InferenceState") as MockState:
            mock_state = MagicMock()
            mock_state.is_valid = True
            mock_state.stream_name = "m1_match2"
            mock_state.validation_errors = []
            mock_state.regime_label = "BULL"
            MockState.return_value = mock_state

            result_state = await run_pipeline_for_stream(date(2026, 7, 2), "m1_match2")
            assert result_state.is_valid is True
            assert result_state.stream_name == "m1_match2"


@pytest.mark.asyncio
async def test_run_pipeline_for_stream_failure():
    """Test pipeline trả về is_valid=False khi FetchDataNode bị lỗi"""
    with patch(
        "src.pipeline.v5_graph_runner.FetchDataNode.run",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Simulated Error")
    ):
        result_state = await run_pipeline_for_stream(date(2026, 7, 2), "m1_match2")
        assert result_state.is_valid is False
        assert "Simulated Error" in result_state.validation_errors
