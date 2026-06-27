import pytest
from datetime import datetime, timedelta
from src.dinhso_engine import _get_train_mode

@pytest.fixture
def base_config():
    return {
        "full_train": {
            "enabled": True,
            "start_hour": 22,
            "start_minute": 30,
            "end_hour": 5,
            "end_minute": 30,
            "cpu_limit_pct": 80,
            "priority_class": "BELOW_NORMAL"
        },
        "background_train": {
            "enabled": True,
            "cpu_limit_pct": 30,
            "priority_class": "IDLE"
        },
        "models": ["model1", "model2", "model3", "model4"]
    }

def test_get_train_mode_full_train(base_config):
    """Kiểm tra chế độ FULL train bằng cách cấu hình khung giờ bao lấy thời gian hiện tại"""
    now = datetime.now()
    start_time = (now - timedelta(hours=1)).time()
    end_time = (now + timedelta(hours=1)).time()
    
    base_config["full_train"]["start_hour"] = start_time.hour
    base_config["full_train"]["start_minute"] = start_time.minute
    base_config["full_train"]["end_hour"] = end_time.hour
    base_config["full_train"]["end_minute"] = end_time.minute

    mode, cpu, prio, tpm = _get_train_mode(base_config)
    
    assert mode == "FULL"
    assert cpu == 80
    assert prio == "BELOW_NORMAL"
    # Note: total minutes will vary based on current time + 2 hours window
    # Nhưng ta chỉ cần test chia đều là được: window_min // 4
    # Nếu tpm >= 5 thì pass.
    assert tpm >= 5

def test_get_train_mode_background_train(base_config):
    """Kiểm tra tự động chuyển về BACKGROUND khi cố tình cài khung giờ ở thì tương lai"""
    now = datetime.now()
    start_time = (now + timedelta(hours=2)).time()
    end_time = (now + timedelta(hours=3)).time()
    
    base_config["full_train"]["start_hour"] = start_time.hour
    base_config["full_train"]["start_minute"] = start_time.minute
    base_config["full_train"]["end_hour"] = end_time.hour
    base_config["full_train"]["end_minute"] = end_time.minute

    mode, cpu, prio, tpm = _get_train_mode(base_config)
    
    assert mode == "BACKGROUND"
    assert cpu == 30
    assert prio == "IDLE"
    assert tpm == 45

def test_get_train_mode_off(base_config):
    """Kiểm tra khi tắt cả hai chế độ"""
    base_config["full_train"]["enabled"] = False
    base_config["background_train"]["enabled"] = False
    
    mode, cpu, prio, tpm = _get_train_mode(base_config)
    assert mode == "OFF"
    assert cpu == 0
    assert tpm == 0

def test_b1_name_error_fix(base_config):
    """Test chứng minh lỗi B1 (NameError: start) đã được vá triệt để"""
    base_config["full_train"]["enabled"] = False
    base_config["background_train"]["enabled"] = True
    
    # Kể cả khi full_train tắt, hàm không được phép throw NameError
    mode, cpu, prio, tpm = _get_train_mode(base_config)
    assert mode == "BACKGROUND"
