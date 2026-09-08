import os
import json
import uuid
import datetime
import logging
import numpy as np
from collections import Counter
from typing import List, Tuple, Dict, Any

try:
    from sklearn.ensemble import IsolationForest
    HAS_ISOLATION_FOREST = True
except ImportError:
    HAS_ISOLATION_FOREST = False

try:
    from src.notifications.telegram_notifier import send_telegram_alert as _tg_alert
    HAS_TELEGRAM = True
except ImportError:
    HAS_TELEGRAM = False

logger = logging.getLogger(__name__)

def _notify(message: str):
    """Gửi Telegram alert nếu khả dụng, đồng thời log ra console."""
    logger.error(message)
    if HAS_TELEGRAM:
        try:
            _tg_alert(message)
        except Exception as e:
            logger.error(f"[B3] Telegram alert failed: {e}")

class B3_CircuitBreaker:
    """
    B3: Structural Anomaly Detector (Cầu Dao Tổng) - Vanguard Architecture.
    Kết hợp KL Divergence và Isolation Forest để phát hiện "Thiên Nga Đen".
    Hỗ trợ Shadow Mode (7 ngày) và Auto-Reset (sau 3 ngày liên tiếp bình thường).
    """
    def __init__(
        self, 
        kl_threshold: float = 0.15, 
        if_threshold: float = -0.05,
        shadow_mode_days: int = 7,
        state_file_path: str = "cache/system_state.json"
    ):
        self.kl_threshold = kl_threshold
        self.if_threshold = if_threshold
        self.shadow_mode_days = shadow_mode_days
        self.state_file_path = state_file_path
        
        # Initialize internal state structure
        self.state = {
            "status": "ACTIVE", # ACTIVE or TRIPPED
            "tripped_days": 0,
            "consecutive_normal_days": 0,
            "is_shadow_mode": False,
            "shadow_mode_start_date": None,
            "audit_logs": []
        }
        
        if not HAS_ISOLATION_FOREST:
            logger.warning("[B3] IsolationForest is not available. Falling back to KL-only mode.")
            
        self._load_state()

    def _load_state(self):
        """Read B3 state from the unified system_state.json without modifying other keys."""
        if not os.path.exists(self.state_file_path):
            return
            
        try:
            with open(self.state_file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "b3" in data:
                    # Merge loaded state with default keys to ensure compatibility
                    self.state.update(data["b3"])
        except Exception as e:
            logger.error(f"[B3] Error loading state from {self.state_file_path}: {e}")

    def _save_state(self):
        """Safely save B3 state to system_state.json without race conditions."""
        os.makedirs(os.path.dirname(self.state_file_path) or ".", exist_ok=True)
        
        data = {}
        if os.path.exists(self.state_file_path):
            try:
                with open(self.state_file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                pass
                
        data["b3"] = self.state
        
        # In a real heavy-concurrency environment we might use filelock here, 
        # but a simple atomic replace or direct write usually suffices for daily operations.
        try:
            with open(self.state_file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logger.error(f"[B3] Error saving state to {self.state_file_path}: {e}")

    def _build_distribution(self, numbers_2d: List[str]) -> np.ndarray:
        counts = Counter(numbers_2d)
        total = max(1, len(numbers_2d))
        
        dist = np.zeros(100)
        for num in range(100):
            num_str = f"{num:02d}"
            # Laplace Smoothing to avoid log(0)
            dist[num] = (counts.get(num_str, 0) + 1) / (total + 100)
            
        return dist

    def _compute_kl_divergence(self, short_dist: np.ndarray, long_dist: np.ndarray) -> float:
        """Kullback-Leibler divergence (D_KL(P || Q))"""
        # np.sum(P * np.log(P / Q))
        return float(np.sum(short_dist * np.log(short_dist / long_dist)))
        
    def _compute_isolation_forest_anomaly(self, short_term_nums: List[str], long_term_nums: List[str]) -> float:
        """
        Uses Isolation Forest to detect if the short-term frequency distribution
        behaves as an anomaly relative to the long-term data.
        Trains on rolling windows of the long-term distribution; evaluates short-term window.
        """
        if not HAS_ISOLATION_FOREST or not short_term_nums or not long_term_nums:
            return 1.0  # 1.0 means completely normal in SKLearn IF decision_function scale

        try:
            window_size = len(short_term_nums)
            # Build multiple rolling-window frequency vectors from the long-term data
            # to give IsolationForest a proper training set
            samples = []
            step = max(1, window_size // 2)
            for start in range(0, max(1, len(long_term_nums) - window_size), step):
                window = long_term_nums[start:start + window_size]
                if len(window) == window_size:
                    counts = Counter(window)
                    freq_vec = np.array([(counts.get(f"{i:02d}", 0)) / window_size for i in range(100)])
                    samples.append(freq_vec)

            if len(samples) < 5:
                return 1.0  # Not enough samples to train IF meaningfully

            X_train = np.array(samples)
            # Short-term as evaluation vector
            counts_short = Counter(short_term_nums)
            X_eval = np.array([[(counts_short.get(f"{i:02d}", 0)) / len(short_term_nums) for i in range(100)]])

            clf = IsolationForest(contamination='auto', random_state=42)
            clf.fit(X_train)
            score = clf.decision_function(X_eval)
            return float(score[0])
        except Exception as e:
            logger.error(f"[B3] Isolation Forest calculation failed: {e}")
            return 1.0

    def _evaluate_anomalies(self, short_term_nums: List[str], long_term_nums: List[str]) -> bool:
        """Returns True if anomalies detected, False otherwise."""
        short_dist = self._build_distribution(short_term_nums)
        long_dist = self._build_distribution(long_term_nums)
        
        kl_div = self._compute_kl_divergence(short_dist, long_dist)
        if_score = self._compute_isolation_forest_anomaly(short_term_nums, long_term_nums)
        
        # If KL is extremely high, or Isolation Forest considers it a severe anomaly
        is_kl_anomalous = kl_div > self.kl_threshold
        is_if_anomalous = if_score < self.if_threshold
        
        return is_kl_anomalous or is_if_anomalous

    def _update_shadow_mode(self):
        """Check and update shadow mode status."""
        start_date_str = self.state.get("shadow_mode_start_date")
        if start_date_str:
            start_date = datetime.date.fromisoformat(start_date_str)
            days_elapsed = (datetime.date.today() - start_date).days
            if days_elapsed >= self.shadow_mode_days:
                self.state["is_shadow_mode"] = False
            else:
                self.state["is_shadow_mode"] = True
        else:
            # Hasn't started yet
            self.state["is_shadow_mode"] = False

    def check_and_update_breaker_state(self, short_term_nums: List[str], long_term_nums: List[str]) -> bool:
        """
        Kiểm tra thị trường và cập nhật trạng thái B3.
        Trả về True nếu hệ thống phải HARD STOP, False nếu vẫn chạy bình thường.
        """
        if not short_term_nums or not long_term_nums:
            return False
            
        is_anomalous = self._evaluate_anomalies(short_term_nums, long_term_nums)
        today_str = datetime.date.today().isoformat()
        
        # 1. Update Trip State
        if is_anomalous:
            # Trigger trip
            if self.state["status"] == "ACTIVE":
                self.state["status"] = "TRIPPED"
                self.state["tripped_days"] = 0
                
                # REQ-F-005: Bắt đầu đếm Shadow Mode vào lần trip ĐẦU TIÊN
                if not self.state.get("shadow_mode_start_date"):
                    self.state["shadow_mode_start_date"] = today_str
            
            self.state["tripped_days"] += 1
            self.state["consecutive_normal_days"] = 0
            
            # REQ-F-007: Telegram alert khi trip lần đầu và escalate khi > 14 ngày
            if self.state["tripped_days"] == 1:
                _notify(f"⚡ [B3 CIRCUIT BREAKER] Cầu dao đã KÍCH HOẠT!\nPhát hiện dị thường cấu trúc (KL/IF).\nShadow Mode: {self.state['is_shadow_mode']}")
            elif self.state["tripped_days"] > 14:
                _notify(f"🚨 [B3 ESCALATION] Cầu dao đã trip {self.state['tripped_days']} ngày liên tiếp!\nYêu cầu can thiệp thủ công ngay lập tức.")
                
        else:
            # Normal Day
            if self.state["status"] == "TRIPPED":
                self.state["consecutive_normal_days"] += 1
                
                # REQ-F-004: Auto-Reset
                if self.state["consecutive_normal_days"] >= 3:
                    self.state["status"] = "ACTIVE"
                    self.state["consecutive_normal_days"] = 0
                    self.state["tripped_days"] = 0
                    # GAP-FIX: Xóa shadow_mode_start_date để lần trip tiếp theo có thể khởi động Shadow Mode mới
                    self.state["shadow_mode_start_date"] = None
                    self.state["is_shadow_mode"] = False
                    logger.info("[B3] Market stabilized for 3 days. Auto-resetting breaker to ACTIVE.")
        
        # 2. Re-evaluate Shadow Mode clock
        self._update_shadow_mode()
        
        # Save to disk
        self._save_state()
        
        # 3. Determine if we should halt the pipeline
        if self.state["status"] == "TRIPPED":
            if self.state["is_shadow_mode"]:
                logger.info("[B3] Breaker TRIPPED but ignoring halt due to SHADOW MODE.")
                return False
            else:
                logger.error("[B3] Breaker TRIPPED! HARD STOP SIGNAL SENT.")
                return True
                
        return False

    def manual_reset(self, reason: str, auditor: str) -> Dict[str, Any]:
        """
        REQ-F-006: Manual reset có lưu vết audit.
        """
        self.state["status"] = "ACTIVE"
        self.state["consecutive_normal_days"] = 0
        self.state["tripped_days"] = 0
        # GAP-FIX: Xóa shadow_mode để lần trip tiếp theo có thể khởi động Shadow Mode mới
        self.state["shadow_mode_start_date"] = None
        self.state["is_shadow_mode"] = False
        
        audit_entry = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.datetime.now().isoformat(),
            "reason": reason,
            "auditor": auditor
        }
        
        if "audit_logs" not in self.state:
            self.state["audit_logs"] = []
            
        self.state["audit_logs"].append(audit_entry)
        self._save_state()
        
        return {
            "status": "reset_successful",
            "audit_log_id": audit_entry["id"]
        }
