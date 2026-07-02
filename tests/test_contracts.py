import pytest
import os
import json
from src.data.contracts import DataContractValidator, Epic0ValidationReportSchema

def test_data_contract_valid_schema(tmp_path):
    """Test AC4: Data hợp lệ sẽ ghi vào file."""
    file_path = tmp_path / "valid_report.json"
    data = {
        "schema_version": "v2.1_strict",
        "target_stream": "match2",
        "verdict": "SIGNAL_DETECTED",
        "metrics": {"pnl": 1200}
    }
    
    # Do we need to mock telegram? The valid path won't trigger telegram.
    result = DataContractValidator.validate_and_write_json(str(file_path), data, Epic0ValidationReportSchema)
    
    assert result is True
    assert os.path.exists(file_path)
    with open(file_path, 'r') as f:
        saved = json.load(f)
        assert saved["verdict"] == "SIGNAL_DETECTED"

def test_data_contract_invalid_schema(tmp_path, mocker):
    """Test AC4: Data thiếu trường bắt buộc sẽ Drop."""
    # Mock TelegramNotifier để không gửi tin nhắn thực tế
    mocker.patch('src.telegram_bot.notifier.TelegramNotifier.send_message', return_value=True)
    
    file_path = tmp_path / "invalid_report.json"
    data = {
        # Thiếu "verdict" và "target_stream"
        "schema_version": "v2.1_strict",
        "metrics": {"pnl": 1200}
    }
    
    result = DataContractValidator.validate_and_write_json(str(file_path), data, Epic0ValidationReportSchema)
    
    # Record bị drop
    assert result is False
    assert not os.path.exists(file_path)
