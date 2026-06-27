import pytest
import time
from src.scripts.runtime_coordinator import RuntimeCoordinator

def dummy_task_success():
    time.sleep(0.1)

def dummy_task_fail():
    time.sleep(0.1)
    raise ValueError("Oops")

def test_coordinator_success():
    coordinator = RuntimeCoordinator()
    coordinator.submit_task("task_1", dummy_task_success)
    
    # Wait for completion
    time.sleep(0.2)
    assert coordinator.tasks["task_1"].status == "COMPLETED"
    
def test_coordinator_fail():
    coordinator = RuntimeCoordinator()
    coordinator.submit_task("task_fail", dummy_task_fail)
    
    time.sleep(0.2)
    assert coordinator.tasks["task_fail"].status == "FAILED"
    assert "Oops" in coordinator.tasks["task_fail"].error

def test_coordinator_diag():
    coordinator = RuntimeCoordinator()
    coordinator.submit_task("task_1", dummy_task_success)
    
    time.sleep(0.2)
    diag_str = coordinator.get_diagnostics()
    
    assert "DinhSo System Diagnostics" in diag_str
    assert "task_1" in diag_str
    assert "Done" in diag_str
    assert "System RAM Usage" in diag_str
