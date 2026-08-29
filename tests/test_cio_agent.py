import pytest
import os
import json
import shutil
from pathlib import Path
from datetime import datetime, timedelta
from src.pipeline.cio_agent import CIOAgent, Directive

TEST_DIR = Path(".abi_cache/tmp/test_cio_agent")

def setup_function():
    if TEST_DIR.exists():
        shutil.rmtree(TEST_DIR, ignore_errors=True)
    TEST_DIR.mkdir(parents=True, exist_ok=True)

def teardown_function():
    if TEST_DIR.exists():
        shutil.rmtree(TEST_DIR, ignore_errors=True)

def test_cio_agent_parse_audit():
    """Test AC1: Ingest JSONL and validate schema"""
    cache_dir = TEST_DIR / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    audit_file = cache_dir / "_oos_audit.jsonl"
    
    # Valid record
    valid_record = json.dumps({
        "date": "2026-07-03", "model_id": "m1", "val_pr_auc": 0.12, 
        "baseline_pr_auc": 0.15, "win_streak": 0, "loss_streak": 2, 
        "feature_mi_scores": {"gan": 0.1}
    })
    # Invalid record (missing date)
    invalid_record = json.dumps({
        "model_id": "m2", "val_pr_auc": 0.12, 
        "baseline_pr_auc": 0.15, "win_streak": 0, "loss_streak": 2, 
        "feature_mi_scores": {"gan": 0.1}
    })
    
    with open(audit_file, "w") as f:
        f.write(valid_record + "\n")
        f.write(invalid_record + "\n")
        f.write("malformed string\n")
        
    agent = CIOAgent(cache_dir=str(cache_dir), models_dir=str(cache_dir))
    records = agent.parse_audit_logs()
    
    assert len(records) == 1
    assert records[0]["model_id"] == "m1"

def test_cio_agent_directives():
    """Test V5-10.2: Rule Engine conditions"""
    cache_dir = TEST_DIR / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    audit_file = cache_dir / "_oos_audit.jsonl"
    
    records = [
        {"date": "2026-07-03", "model_id": "m1", "val_pr_auc": 0.1, "baseline_pr_auc": 0.2, "win_streak": 0, "loss_streak": 0, "feature_mi_scores": {}},
        {"date": "2026-07-03", "model_id": "m2", "val_pr_auc": 0.16, "baseline_pr_auc": 0.2, "win_streak": 0, "loss_streak": 0, "feature_mi_scores": {}},
        {"date": "2026-07-03", "model_id": "m3", "val_pr_auc": 0.19, "baseline_pr_auc": 0.2, "win_streak": 0, "loss_streak": 0, "feature_mi_scores": {}},
        {"date": "2026-07-03", "model_id": "m4", "val_pr_auc": 0.22, "baseline_pr_auc": 0.2, "win_streak": 6, "loss_streak": 0, "feature_mi_scores": {}},
    ]
    with open(audit_file, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
            
    agent = CIOAgent(cache_dir=str(cache_dir), models_dir=str(cache_dir))
    directives = agent.analyze_and_dispatch()
    
    assert len(directives) == 4
    d_dict = {d.model_id: d for d in directives}
    
    assert d_dict["m1"].action == "BENCH"
    assert d_dict["m2"].action == "RETRAIN"
    assert d_dict["m3"].action == "TUNE"
    assert d_dict["m4"].action == "AMPLIFY"
    assert d_dict["m4"].status == "PENDING_HUMAN"

def test_cio_agent_conflict_resolution():
    """Test Conflict Resolution with LifecycleManager"""
    cache_dir = TEST_DIR / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    audit_file = cache_dir / "_oos_audit.jsonl"
    
    records = [
        {"date": "2026-07-03", "model_id": "m1", "val_pr_auc": 0.22, "baseline_pr_auc": 0.2, "win_streak": 6, "loss_streak": 1, "feature_mi_scores": {}},
    ]
    with open(audit_file, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
            
    agent = CIOAgent(cache_dir=str(cache_dir), models_dir=str(cache_dir))
    directives = agent.analyze_and_dispatch()
    
    assert len(directives) == 0

def test_cio_agent_hitl_timeout():
    """Test HITL Timeout Policy"""
    cache_dir = TEST_DIR / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    agent = CIOAgent(cache_dir=str(cache_dir), models_dir=str(cache_dir))
    
    d = Directive("m1", "AMPLIFY", "reason", "PENDING_HUMAN")
    d.timestamp = (datetime.now() - timedelta(hours=5)).isoformat()
    
    agent._save_directives([d])
    agent.process_human_approval("m1", "AMPLIFY", True)
    
    with open(agent.directives_log, "r") as f:
        history = json.load(f)
    
    assert history[0]["status"] == "AUTO_HOLD"
