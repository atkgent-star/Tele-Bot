import pytest
import time
import multiprocessing
import queue
from unittest.mock import patch, MagicMock
from src.pipeline.subagent import SubagentContextManager

class MockProcessCrash:
    def __init__(self, *args, **kwargs):
        self.pid = 9999
        self.exitcode = 1
        self._alive = True
    def start(self): pass
    def is_alive(self): 
        self._alive = False
        return self._alive
    def join(self, timeout=None): pass
    def terminate(self): pass
    def kill(self): pass

def test_fail_fast_polling_crash():
    """
    Test EP6-003: SubagentContextManager phát hiện child process crash
    (is_alive() == False) và quăng RuntimeError.
    """
    manager = SubagentContextManager()
    
    with patch("multiprocessing.context.SpawnContext.Process", return_value=MockProcessCrash()):
        with pytest.raises(RuntimeError, match="Subagent crashed"):
            manager.run_with_isolation({"stream_name": "m1_match2"}, timeout_sec=5)

class MockProcessHang:
    def __init__(self, *args, **kwargs):
        self.pid = 8888
        self.exitcode = None
    def start(self): pass
    def is_alive(self): return True
    def join(self, timeout=None): pass
    def terminate(self): pass
    def kill(self): pass

def test_timeout_kill():
    """
    Test timeout vẫn hoạt động bình thường
    """
    manager = SubagentContextManager()
    
    start = time.time()
    with patch("multiprocessing.context.SpawnContext.Process", return_value=MockProcessHang()):
        with pytest.raises(TimeoutError, match="Subagent hang/OOM"):
            manager.run_with_isolation({"stream_name": "m1_match2"}, timeout_sec=1)
            
    duration = time.time() - start
    assert 1.0 <= duration < 2.0
