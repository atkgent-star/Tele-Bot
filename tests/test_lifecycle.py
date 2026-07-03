import pytest
import os
import json
import time
from src.pipeline.lifecycle_manager import LifecycleManager

def test_check_anti_sniper_and_flag(tmp_path):
    """Test AC1: Cắt vốn > 7 ngày -> Kích hoạt cờ retrain"""
    state_file = tmp_path / "state.json"
    manager = LifecycleManager(str(state_file))
    
    # Chưa cắt vốn
    manager.check_anti_sniper_and_flag("match2", 5)
    state = manager.load_state()
    assert state["match2"]["retrain_needed"] is False
    
    # Bị cắt vốn 8 ngày
    manager.check_anti_sniper_and_flag("match2", 8)
    state = manager.load_state()
    assert state["match2"]["retrain_needed"] is True
    
def test_trigger_retrain_and_shadow_mode(tmp_path):
    """Test AC2 & AC3: Trigger retrain và vào Shadow Mode 3 ngày"""
    state_file = tmp_path / "state.json"
    manager = LifecycleManager(str(state_file))
    
    # Set cờ cần retrain
    manager.check_anti_sniper_and_flag("match2", 8)
    
    # Kích hoạt
    triggered = manager.trigger_retrain_if_needed("match2")
    assert triggered is True
    
    state = manager.load_state()
    assert state["match2"]["retrain_needed"] is False
    assert state["match2"]["shadow_mode_until"] is not None
    assert state["match2"]["shadow_mode_until"] > time.time()
    
def test_audit_log_written(tmp_path):
    """Test AC4: Audit log được ghi đầy đủ"""
    state_file = tmp_path / "state.json"
    manager = LifecycleManager(str(state_file))
    
    # Ghi log
    manager._log_audit_event("TEST_EVENT", "match2", "Testing 123")
    
    audit_file = "models_champion/MB_m1_match2_oos_audit.jsonl"
    assert os.path.exists(audit_file)
    
    with open(audit_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
        last_log = json.loads(lines[-1])
        assert last_log["_type"] == "LIFECYCLE_EVENT"
        assert last_log["event"] == "TEST_EVENT"
        
    # Cleanup
    os.remove(audit_file)
