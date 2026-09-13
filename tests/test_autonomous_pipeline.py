import pytest
import os
import json
from unittest.mock import patch, MagicMock
from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

def test_autonomous_pipeline_orchestrator(tmp_path):
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)
    
    with patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=True), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"), \
         patch("src.scripts.ml_inference_runner.run_inference"):
        
        report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_cycle_001")
        
        assert report["run_id"] == "test_cycle_001"
        assert report["mode"] == "review"
        assert len(report["stages_completed"]) >= 6
        assert report["status"] == "COMPLETED"
