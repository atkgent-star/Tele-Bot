import os
import json
import pytest
import datetime
from unittest.mock import patch, MagicMock
import numpy as np

from src.strategy.b3_circuit_breaker import B3_CircuitBreaker

@pytest.fixture
def temp_cache_dir():
    state_file = "cache/test_system_state.json"
    os.makedirs("cache", exist_ok=True)
    with open(state_file, "w", encoding="utf-8") as f:
        f.write("{}")
    yield state_file
    if os.path.exists(state_file):
        os.remove(state_file)


class TestB3CircuitBreaker:
    
    def test_b3_both_detectors_called(self, temp_cache_dir):
        """Test R3: Cả KL Divergence và Isolation Forest phải được gọi."""
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        
        short_term = ["01", "02"] * 7
        long_term = ["01", "02", "03", "04", "05"] * 73
        
        import src.strategy.b3_circuit_breaker as b3_module
        with patch.object(breaker, '_compute_kl_divergence', return_value=0.2) as mock_kl:
            with patch.object(breaker, '_compute_isolation_forest_anomaly', return_value=0.1) as mock_if:
                with patch.object(b3_module, '_notify'):  # Mock Telegram khi test
                    result = breaker.check_and_update_breaker_state(short_term, long_term)
                    mock_kl.assert_called_once()
                    mock_if.assert_called_once()
                
    def test_shadow_mode_clock_starts_on_first_trip(self, temp_cache_dir):
        """Test REQ-F-005: Shadow mode 7 ngày tính từ lần trip ĐẦU TIÊN."""
        import src.strategy.b3_circuit_breaker as b3_module
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir, shadow_mode_days=7)
        
        assert breaker.state.get('shadow_mode_start_date') is None
        
        with patch.object(breaker, '_evaluate_anomalies', return_value=True):
            with patch.object(b3_module, '_notify'):  # Mock Telegram khi test
                breaker.check_and_update_breaker_state(["01"], ["01"])
            
        today_str = datetime.date.today().isoformat()
        assert breaker.state['shadow_mode_start_date'] == today_str
        assert breaker.state['is_shadow_mode'] is True
        
        with patch.object(breaker, '_evaluate_anomalies', return_value=True):
            with patch.object(b3_module, '_notify'):  # Mock Telegram khi test
                is_tripped = breaker.check_and_update_breaker_state(["01"], ["01"])
                assert is_tripped is False 
                assert breaker.state['status'] == "TRIPPED"

    def test_auto_reset_after_3_normal_days(self, temp_cache_dir):
        """Test REQ-F-004: Auto-reset sau 3 ngày liên tiếp bình thường."""
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        
        # Giả lập đang ở trạng thái TRIPPED (hết shadow mode)
        breaker.state = {
            "status": "TRIPPED",
            "tripped_days": 5,
            "consecutive_normal_days": 0,
            "shadow_mode_start_date": "2020-01-01",
            "is_shadow_mode": False
        }
        
        # Ngày 1 bình thường
        with patch.object(breaker, '_evaluate_anomalies', return_value=False):
            breaker.check_and_update_breaker_state(["01"], ["01"])
            assert breaker.state['consecutive_normal_days'] == 1
            assert breaker.state['status'] == "TRIPPED"
            
        # Ngày 2 bình thường
        with patch.object(breaker, '_evaluate_anomalies', return_value=False):
            breaker.check_and_update_breaker_state(["01"], ["01"])
            assert breaker.state['consecutive_normal_days'] == 2
            
        # Ngày 3 bình thường -> Phải RESET
        with patch.object(breaker, '_evaluate_anomalies', return_value=False):
            breaker.check_and_update_breaker_state(["01"], ["01"])
            assert breaker.state['consecutive_normal_days'] == 0
            assert breaker.state['status'] == "ACTIVE"
            assert breaker.state['tripped_days'] == 0
            
    def test_manual_reset_logs_audit(self, temp_cache_dir):
        """Test REQ-F-006: Manual reset có audit trail."""
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        breaker.state['status'] = "TRIPPED"
        
        result = breaker.manual_reset(reason="Market stabilized", auditor="Admin_Tuan")
        
        assert result['status'] == "reset_successful"
        assert breaker.state['status'] == "ACTIVE"
        
        # Check that audit log is saved in the state
        assert len(breaker.state.get('audit_logs', [])) == 1
        audit_entry = breaker.state['audit_logs'][0]
        assert audit_entry['reason'] == "Market stabilized"
        assert audit_entry['auditor'] == "Admin_Tuan"
        
    def test_race_condition_safe_state_save(self, temp_cache_dir):
        """Test R2: B3 chỉ update key 'b3', không overwrite key 'regime' của B1."""
        # Setup mock system state with B1 data
        with open(temp_cache_dir, "w", encoding="utf-8") as f:
            json.dump({
                "regime": {"current": {"state": "trending"}},
                "other_key": "123"
            }, f)
            
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        breaker._save_state()
        
        # Read back
        with open(temp_cache_dir, "r", encoding="utf-8") as f:
            saved_state = json.load(f)
            
        # Ensure B1 data is intact
        assert saved_state["regime"]["current"]["state"] == "trending"
        assert saved_state["other_key"] == "123"
        # Ensure B3 data exists
        assert "b3" in saved_state


    def test_auto_reset_clears_shadow_mode_date(self, temp_cache_dir):
        """Regression test GAP-1: Auto-reset phải xóa shadow_mode_start_date để lần trip tiếp theo được Shadow Mode mới."""
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        
        # Giả lập TRIPPED với shadow_mode_start_date cũ, đã hết shadow mode
        breaker.state = {
            "status": "TRIPPED",
            "tripped_days": 5,
            "consecutive_normal_days": 0,
            "shadow_mode_start_date": "2020-01-01",  # cũ, đã hết shadow mode
            "is_shadow_mode": False,
            "audit_logs": []
        }
        
        # 3 ngày bình thường → auto reset
        for _ in range(3):
            with patch.object(breaker, '_evaluate_anomalies', return_value=False):
                breaker.check_and_update_breaker_state(["01"], ["01"])
        
        assert breaker.state['status'] == "ACTIVE"
        # CRITICAL: shadow_mode_start_date phải được xóa sau reset
        assert breaker.state['shadow_mode_start_date'] is None
        assert breaker.state['is_shadow_mode'] is False


    def test_manual_reset_clears_shadow_mode_date(self, temp_cache_dir):
        """Regression test GAP-2: manual_reset phải xóa shadow_mode_start_date để lần trip tiếp theo có Shadow Mode mới."""
        breaker = B3_CircuitBreaker(state_file_path=temp_cache_dir)
        breaker.state['status'] = "TRIPPED"
        breaker.state['shadow_mode_start_date'] = "2020-01-01"
        
        breaker.manual_reset(reason="Admin override", auditor="Tester")
        
        assert breaker.state['status'] == "ACTIVE"
        # CRITICAL: shadow_mode_start_date phải được xóa
        assert breaker.state['shadow_mode_start_date'] is None
        assert breaker.state['is_shadow_mode'] is False
