import pytest
from datetime import date
from src.pipeline.v5_state import InferenceState, FetchResult

def test_inference_state_initialization():
    state = InferenceState(target_date=date(2026, 7, 2), stream_name="match2")
    assert state.target_date == date(2026, 7, 2)
    assert state.stream_name == "match2"
    assert state.region == "MB"
    assert state.is_valid is False
    assert state.fetch_result is None

def test_fetch_result_initialization():
    fetch = FetchResult(infer_date="2026-07-02")
    assert fetch.infer_date == "2026-07-02"
    assert fetch.row_count == 0

