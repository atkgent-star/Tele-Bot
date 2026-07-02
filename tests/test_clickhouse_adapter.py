"""
Tests for ClickHouseAdapter và FetchDataNode (cập nhật theo kiến trúc pydantic_graph mới).
"""
import pytest
import pandas as pd
from datetime import date
from unittest.mock import patch, MagicMock, AsyncMock

from src.data.clickhouse_adapter import ClickHouseAdapter


# ---------------------------------------------------------------------------
# ClickHouseAdapter Tests
# ---------------------------------------------------------------------------

@patch('src.data.clickhouse_adapter.Client')
@patch.object(ClickHouseAdapter, '_is_port_open', return_value=True)
def test_clickhouse_adapter_success_with_stream_filter(mock_is_port_open, mock_client_class):
    """Kiểm tra adapter truy vấn đúng stream/date khi có WHERE clause."""
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    dummy_df = pd.DataFrame({'feature_1': [1, 2], 'feature_2': [3, 4]})
    mock_client.query_dataframe.return_value = dummy_df

    adapter = ClickHouseAdapter(
        stream_name="match2",
        target_date=date(2026, 7, 3),
    )
    df = adapter.get_cache("any_md5_key")

    assert df is not None
    assert not df.empty
    assert len(df) == 2
    # Xác minh WHERE clause được sử dụng (query có chứa WHERE)
    call_args = mock_client.query_dataframe.call_args
    query_str = call_args[0][0]
    assert "WHERE" in query_str
    assert "stream" in query_str
    assert "date" in query_str


@patch('src.data.clickhouse_adapter.Client')
@patch.object(ClickHouseAdapter, '_is_port_open', return_value=True)
def test_clickhouse_adapter_timeout_returns_none(mock_is_port_open, mock_client_class):
    """Adapter phải trả về None khi ClickHouse không phản hồi."""
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    mock_client.query_dataframe.side_effect = Exception("Timeout")

    adapter = ClickHouseAdapter(stream_name="match2", target_date=date(2026, 7, 3))
    df = adapter.get_cache("any_key")

    assert df is None


@patch('src.data.clickhouse_adapter.Client')
@patch.object(ClickHouseAdapter, '_is_port_open', return_value=True)
def test_clickhouse_adapter_empty_result_returns_none(mock_is_port_open, mock_client_class):
    """Adapter phải trả về None khi query thành công nhưng DataFrame rỗng."""
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    mock_client.query_dataframe.return_value = pd.DataFrame()

    adapter = ClickHouseAdapter(stream_name="match2", target_date=date(2026, 7, 3))
    df = adapter.get_cache("any_key")

    assert df is None


@patch('src.data.clickhouse_adapter.Client')
@patch.object(ClickHouseAdapter, '_is_port_open', return_value=True)
def test_clickhouse_adapter_fallback_unsafe_query_when_no_stream(mock_is_port_open, mock_client_class):
    """Adapter không có stream/date phải dùng fallback query (UNSAFE warning)."""
    mock_client = MagicMock()
    mock_client_class.return_value = mock_client
    dummy_df = pd.DataFrame({'col': [1]})
    mock_client.query_dataframe.return_value = dummy_df

    adapter = ClickHouseAdapter()  # Không có stream_name/target_date
    df = adapter.get_cache("any_key")

    assert df is not None
    # Khi không có filter, phải query không có WHERE
    call_args = mock_client.query_dataframe.call_args
    query_str = call_args[0][0]
    assert "WHERE" not in query_str
