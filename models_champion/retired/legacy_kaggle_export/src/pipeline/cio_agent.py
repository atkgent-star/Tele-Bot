import json
import os
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class Directive:
    def __init__(self, model_id: str, action: str, reason: str, status: str = "AUTO_APPROVED"):
        self.model_id = model_id
        self.action = action
        self.reason = reason
        self.status = status
        self.timestamp = datetime.now().isoformat()

class CIOAgent:
    """
    CIO Strategic Brain (Master Risk Manager).
    Đọc _oos_audit.jsonl và ra chỉ thị chiến lược cho các model.
    """
    def __init__(self, cache_dir: str = "cache", models_dir: str = "models_champion"):
        self.cache_dir = cache_dir
        self.models_dir = models_dir
        self.antisniper_file = os.path.join(cache_dir, "antisniper_state.json")
        self.directives_log = os.path.join(cache_dir, "cio_directives.json")
        
        self._ensure_files()

    def _ensure_files(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        if not os.path.exists(self.directives_log):
            with open(self.directives_log, "w") as f:
                json.dump([], f)

    def parse_audit_logs(self) -> List[Dict[str, Any]]:
        """V5-10.1: Data Digestion Engine - Reads from all *_oos_audit.jsonl files in models_dir"""
        if not os.path.exists(self.models_dir):
            return []
            
        records = []
        for filename in os.listdir(self.models_dir):
            if not filename.endswith("_oos_audit.jsonl"):
                continue
                
            filepath = os.path.join(self.models_dir, filename)
            with open(filepath, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        # We only care about performance metrics logs for the CIO analysis
                        if "_type" in data and data["_type"] == "LIFECYCLE_EVENT":
                            continue # Skip lifecycle events for performance parsing
                        
                        required_fields = ["date", "model_id", "val_pr_auc", "baseline_pr_auc", "win_streak", "loss_streak", "feature_mi_scores"]
                        if all(k in data for k in required_fields):
                            records.append(data)
                        else:
                            logger.warning(f"Malformed OOS record skipped: {line}")
                    except json.JSONDecodeError:
                        logger.warning(f"Invalid JSON line skipped: {line}")
        return records

    def analyze_and_dispatch(self) -> List[Directive]:
        """V5-10.2: Strategy Dispatcher & Rule Engine"""
        records = self.parse_audit_logs()
        if not records:
            return []
            
        # Analyze only the latest record for each model
        latest_records = {}
        for r in records:
            model_id = r["model_id"]
            if model_id not in latest_records or r["date"] > latest_records[model_id]["date"]:
                latest_records[model_id] = r
                
        directives = []
        for model_id, data in latest_records.items():
            baseline = data["baseline_pr_auc"]
            current = data["val_pr_auc"]
            
            if baseline == 0:
                continue
                
            drift = (baseline - current) / baseline
            loss_streak = data["loss_streak"]
            win_streak = data["win_streak"]
            
            # Kiểm tra Conflict Resolution với LifecycleManager
            # Giả sử loss_streak > 0 nghĩa là LifecycleManager (Epic 6/Epic 2) đang nhắm vào model này
            is_penalized_by_lifecycle = loss_streak > 0
            
            if drift > 0.3 or loss_streak > 5:
                # BENCH
                directives.append(Directive(model_id, "BENCH", f"Drift > 30% ({drift:.1%}) hoặc Loss streak > 5"))
            elif 0.1 <= drift <= 0.3:
                # RETRAIN
                if is_penalized_by_lifecycle:
                    logger.info(f"DEFERRED: Capital already cut by LifecycleManager for {model_id}. Proceeding with RETRAIN anyway as CIO has higher priority for RETRAIN.")
                directives.append(Directive(model_id, "RETRAIN", f"Drift 10-30% ({drift:.1%})"))
            elif drift < 0.1 and drift > 0:
                # TUNE
                directives.append(Directive(model_id, "TUNE", f"Minor drift ({drift:.1%})"))
            elif win_streak > 5 and drift <= 0:
                # AMPLIFY
                if is_penalized_by_lifecycle:
                    logger.info(f"HOLD: Cannot AMPLIFY {model_id} as it is currently penalized by LifecycleManager.")
                else:
                    directives.append(Directive(model_id, "AMPLIFY", f"Win streak > 5 and performing above baseline", status="PENDING_HUMAN"))

        self._save_directives(directives)
        return directives

    def _save_directives(self, new_directives: List[Directive]):
        with open(self.directives_log, "r") as f:
            try:
                history = json.load(f)
            except json.JSONDecodeError:
                history = []
                
        history.extend([d.__dict__ for d in new_directives])
        with open(self.directives_log, "w") as f:
            json.dump(history, f, indent=4)

    def process_human_approval(self, model_id: str, action: str, is_approved: bool):
        """HITL Timeout Policy processing"""
        with open(self.directives_log, "r") as f:
            try:
                history = json.load(f)
            except json.JSONDecodeError:
                return
                
        # Find latest pending directive
        for d in reversed(history):
            if d["model_id"] == model_id and d["action"] == action and d["status"] == "PENDING_HUMAN":
                # Check timeout (4 hours)
                directive_time = datetime.fromisoformat(d["timestamp"])
                if datetime.now() - directive_time > timedelta(hours=4):
                    d["status"] = "AUTO_HOLD"
                    logger.info(f"Directive {action} for {model_id} timed out. Set to AUTO_HOLD.")
                else:
                    d["status"] = "APPROVED" if is_approved else "REJECTED"
                    logger.info(f"Directive {action} for {model_id} has been {'APPROVED' if is_approved else 'REJECTED'}.")
                break
                
        with open(self.directives_log, "w") as f:
            json.dump(history, f, indent=4)
