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
    
    with patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value={"production_safe": False, "status": "FAIL", "bug_patterns": [], "audit_source": "log_fallback"}), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"), \
         patch("src.scripts.ml_inference_runner.run_inference"):
        
        report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_cycle_001")
        
        assert report["run_id"] == "test_cycle_001"
        assert report["mode"] == "review"
        assert len(report["stages_completed"]) >= 6
        assert report["status"] == "COMPLETED"


def test_lazy_orchestrator_proxy_and_factory():
    """Kiểm tra B-SINGLETON FIX: get_orchestrator() và autonomous_orchestrator proxy."""
    from src.mlops.autonomous_pipeline import get_orchestrator, autonomous_orchestrator, AutonomousPipelineOrchestrator

    inst = get_orchestrator()
    assert isinstance(inst, AutonomousPipelineOrchestrator)

    # Proxy phải chuyển tiếp attributes và methods tới instance
    assert hasattr(autonomous_orchestrator, "staging_dir")
    assert hasattr(autonomous_orchestrator, "run_autonomous_cycle")
    assert autonomous_orchestrator.staging_dir == "models_staging"


def test_sentinel_variables_on_early_crash(tmp_path):
    """Kiểm tra B-UNBOUND & B-SCOPE-MISS FIX: pipeline không ném UnboundLocalError khi crash ở Stage 1."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "staging")
    orchestrator.champion_dir = str(tmp_path / "champion")

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", side_effect=RuntimeError("Simulated Stage 1 failure")):
        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="crash_test_001")
        assert report["status"] == "FAILED"
        assert "Simulated Stage 1 failure" in report["error"]


def test_candidate_harvester_reset_caches():
    """Kiểm tra B-STALE-CACHE FIX: CandidateHarvester.reset_caches() xóa sạch cache."""
    from src.mlops.candidate_harvester import CandidateHarvester

    harvester = CandidateHarvester()
    harvester._champion_gene_cache = [{"dummy": 1}]
    CandidateHarvester._CIO_CACHE = {"stream": 0.5}
    CandidateHarvester._RETIRED_SET = {"retired_model"}
    CandidateHarvester._CEMETERY_SET = {"cemetery_model"}

    harvester.reset_caches()

    assert harvester._champion_gene_cache is None
    assert CandidateHarvester._CIO_CACHE is None
    assert CandidateHarvester._RETIRED_SET is None
    assert CandidateHarvester._CEMETERY_SET is None


def test_quarantine_rejected_candidate_safe_move(tmp_path):
    """Kiểm tra P1 FIX: candidate bị reject được di chuyển atomically sang quarantine/ thay vì bị xóa mất tích."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    orchestrator.cemetery_file = str(tmp_path / "cache" / "evolution_cemetery.jsonl")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)
    os.makedirs(str(tmp_path / "cache"), exist_ok=True)

    # Tạo 1 candidate lỗ vốn trong staging
    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_bad_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_bad_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # Mock audit trả về lỗ vốn (REJECT_PNL)
    mock_audit = {
        "production_safe": False,
        "overall_status": "FAIL",
        "sandbox_simulated": {"pnl": -5000000.0, "win_rate": 10.0},
        "bug_patterns": ["Loss in 90d sandbox"]
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value={}), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_quarantine_01")
        assert report["status"] == "COMPLETED"

        # Staging phải được dọn sạch
        assert not os.path.exists(cand_th)
        assert not os.path.exists(cand_weights)

        # File phải xuất hiện an toàn trong models_champion/quarantine/
        quarantine_dir = os.path.join(orchestrator.champion_dir, "quarantine")
        quarantine_th = os.path.join(quarantine_dir, "MB_m1_bad_cand_threshold.json")
        quarantine_weights = os.path.join(quarantine_dir, "MB_m1_bad_cand.json")
        assert os.path.exists(quarantine_th), "Threshold file must be moved to quarantine"
        assert os.path.exists(quarantine_weights), "Weights file must be moved to quarantine"


def test_orchestrator_handles_sandbox_simulated_none_fallback_to_audited(tmp_path):
    """Kiểm tra P1 FIX: candidate có sandbox_simulated.pnl = None nhưng audited.pnl hợp lệ không ném TypeError float(None)."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)

    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_valid_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_valid_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # Mock audit có sandbox_simulated={"pnl": None, "win_rate": None} và audited={"pnl": 15000000.0, "win_rate": 35.0}
    mock_audit = {
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "stream": "m1_match2",
        "sandbox_simulated": {"pnl": None, "win_rate": None},
        "audited": {"pnl": 15000000.0, "win_rate": 35.0, "max_drawdown_vnd": 2000000.0},
        "lab_metrics": {"pnl": 12000000.0, "win_rate": 30.0},
        "bug_patterns": []
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value={}), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked"), \
         patch("subprocess.run"), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_null_pnl_fallback")

        # Pipeline phải COMPLETED, không bị crash ở Stage 4 với TypeError float(None)
        assert report["status"] == "COMPLETED"
        assert not report.get("error")

        # Kiểm tra audit summary nhận đúng aud_pnl từ audited (15,000,000)
        summaries = report.get("details", {}).get("audit_summaries", [])
        assert len(summaries) >= 1
        cand_summary = summaries[0]
        assert cand_summary["aud_pnl"] == 15000000.0
        assert cand_summary["classification"] == "🟢 PROMOTE"

        # Candidate phải được thăng hạng thành công vào allowlist và promoted_count == 1
        allowlist = report.get("details", {}).get("allowlist", [])
        assert "MB_m1_valid_cand" in allowlist
        assert report.get("details", {}).get("promoted_count") == 1

        # File mô hình phải được copy thành công sang thư mục champion
        assert os.path.exists(os.path.join(orchestrator.champion_dir, "MB_m1_valid_cand_threshold.json"))
        assert os.path.exists(os.path.join(orchestrator.champion_dir, "MB_m1_valid_cand.json"))


def test_orchestrator_rejects_negative_or_zero_pnl_even_if_audit_passed(tmp_path):
    """Kiểm tra P1 HARDENING: candidate có PnL <= 0 bị REJECT_PNL, KHÔNG vào allowlist kể cả khi audit trả PASS."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    orchestrator.cemetery_file = str(tmp_path / "cache" / "evolution_cemetery.jsonl")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)
    os.makedirs(str(tmp_path / "cache"), exist_ok=True)

    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_neg_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_neg_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # Mock audit trả về PASS & production_safe=True nhưng PnL âm (lỗ -2 triệu)
    mock_audit = {
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "stream": "m1_match2",
        "sandbox_simulated": {"pnl": -2000000.0, "win_rate": 22.0},
        "audited": {"pnl": -2000000.0, "win_rate": 22.0},
        "lab_metrics": {"pnl": 5000000.0, "win_rate": 30.0},
        "bug_patterns": []
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value={}), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked"), \
         patch("subprocess.run"), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_neg_pnl_reject")

        assert report["status"] == "COMPLETED"
        summaries = report.get("details", {}).get("audit_summaries", [])
        assert len(summaries) >= 1
        cand_summary = summaries[0]

        # Phải phân loại REJECT_PNL và production_safe == False
        assert cand_summary["classification"] == "🔴 REJECT_PNL"
        assert cand_summary["production_safe"] is False
        assert cand_summary["aud_pnl"] == -2000000.0

        # Tuyệt đối KHÔNG được vào allowlist, không được thăng hạng
        allowlist = report.get("details", {}).get("allowlist", [])
        assert "MB_m1_neg_cand" not in allowlist
        assert report.get("details", {}).get("promoted_count", 0) == 0

        # File phải được chuyển vào quarantine
        quarantine_dir = os.path.join(orchestrator.champion_dir, "quarantine")
        assert os.path.exists(os.path.join(quarantine_dir, "MB_m1_neg_cand_threshold.json"))


def test_orchestrator_rejects_missing_pnl(tmp_path):
    """Kiểm tra P1 HARDENING: candidate thiếu toàn bộ dữ liệu PnL (null) bị REJECT_PNL, KHÔNG vào allowlist."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    orchestrator.cemetery_file = str(tmp_path / "cache" / "evolution_cemetery.jsonl")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)
    os.makedirs(str(tmp_path / "cache"), exist_ok=True)

    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_null_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_null_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # Mock audit có production_safe = True, status = "PASS" nhưng tất cả pnl đều None
    mock_audit = {
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "stream": "m1_match2",
        "sandbox_simulated": {"pnl": None, "win_rate": None},
        "audited": {"pnl": None, "win_rate": None},
        "pnl": None,
        "simulated_pnl": None,
        "total_pnl": None,
        "lab_metrics": {"pnl": None, "win_rate": None},
        "bug_patterns": []
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value={}), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked"), \
         patch("subprocess.run"), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_null_pnl_reject")

        assert report["status"] == "COMPLETED"
        summaries = report.get("details", {}).get("audit_summaries", [])
        assert len(summaries) >= 1
        cand_summary = summaries[0]

        # Phải bị REJECT_PNL vì thiếu dữ liệu PnL kiểm toán
        assert cand_summary["classification"] == "🔴 REJECT_PNL"
        assert cand_summary["production_safe"] is False

        # Không được vào allowlist, không được promote
        allowlist = report.get("details", {}).get("allowlist", [])
        assert "MB_m1_null_cand" not in allowlist
        assert report.get("details", {}).get("promoted_count", 0) == 0


def test_orchestrator_reads_db_replay_total_pnl_correctly(tmp_path):
    """Kiểm tra P2 FIX: pipeline đọc chính xác total_pnl từ nguồn db_replay thay vì ghi nhận 0.0."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)

    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_dbreplay_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_dbreplay_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # Mock replay_audit_from_db trả về kết quả có total_pnl = 28,000,000
    mock_db_audit = {
        "candidate_id": "MB_m1_dbreplay_cand",
        "production_safe": True,
        "status": "PASS",
        "audit_source": "db_replay",
        "days_evaluated": 90,
        "total_trades": 75,
        "total_pnl": 28000000.0,
        "win_rate": 42.5,
        "bug_patterns": []
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_db_audit), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value=mock_db_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked"), \
         patch("subprocess.run"), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_db_replay_pnl")

        assert report["status"] == "COMPLETED"
        summaries = report.get("details", {}).get("audit_summaries", [])
        assert len(summaries) >= 1
        cand_summary = summaries[0]

        # aud_pnl phải đọc đúng 28,000,000 từ total_pnl, không được bị 0.0
        assert cand_summary["aud_pnl"] == 28000000.0
        assert cand_summary["aud_wr"] == 42.5
        assert cand_summary["classification"] == "🟢 PROMOTE"
        assert cand_summary["production_safe"] is True

        allowlist = report.get("details", {}).get("allowlist", [])
        assert "MB_m1_dbreplay_cand" in allowlist
        assert report.get("details", {}).get("promoted_count") == 1


def test_orchestrator_falls_back_when_db_replay_insufficient_trades(tmp_path):
    """Kiểm tra G1 FIX: khi db_replay có total_trades < 5, pipeline tự động fallback sang run_pre_promote_audit (log_fallback)."""
    orchestrator = AutonomousPipelineOrchestrator()
    orchestrator.staging_dir = str(tmp_path / "models_staging")
    orchestrator.champion_dir = str(tmp_path / "models_champion")
    os.makedirs(orchestrator.staging_dir, exist_ok=True)
    os.makedirs(orchestrator.champion_dir, exist_ok=True)

    cand_th = os.path.join(orchestrator.staging_dir, "MB_m1_fewtrades_cand_threshold.json")
    with open(cand_th, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)

    cand_weights = os.path.join(orchestrator.staging_dir, "MB_m1_fewtrades_cand.json")
    with open(cand_weights, "w", encoding="utf-8") as f:
        json.dump({"trees": []}, f)

    # db_replay chỉ có 2 lệnh (total_trades = 2 < 5) -> pipeline không được dùng kết quả này
    mock_db_audit = {
        "candidate_id": "MB_m1_fewtrades_cand",
        "production_safe": False,
        "status": "FAIL",
        "audit_source": "db_replay",
        "days_evaluated": 90,
        "total_trades": 2,
        "total_pnl": -50000.0,
        "win_rate": 0.0,
        "bug_patterns": ["NEGATIVE_OR_LOW_WINRATE_PNL"]
    }

    # Fallback audit (OOS logs) trả về kết quả đạt chuẩn PASS
    mock_log_audit = {
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "stream": "m1_match2",
        "sandbox_simulated": {"pnl": 12000000.0, "win_rate": 35.0},
        "audited": {"pnl": 12000000.0, "win_rate": 35.0, "max_drawdown_vnd": 1000000.0},
        "lab_metrics": {"pnl": 10000000.0, "win_rate": 32.0},
        "bug_patterns": []
    }

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", return_value=mock_db_audit), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_log_audit) as mock_pre_promote, \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked"), \
         patch("subprocess.run"), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orchestrator.run_autonomous_cycle(mode="auto", champion_hash="test_insufficient_trades_fallback")

        assert report["status"] == "COMPLETED"
        # Bắt buộc phải gọi fallback run_pre_promote_audit
        assert mock_pre_promote.called, "Must fallback to run_pre_promote_audit when db_replay trades < 5"

        summaries = report.get("details", {}).get("audit_summaries", [])
        assert len(summaries) >= 1
        cand_summary = summaries[0]

        # Phải được promote theo kết quả của log_fallback
        assert cand_summary["classification"] == "🟢 PROMOTE"
        assert cand_summary["aud_pnl"] == 12000000.0
        assert "MB_m1_fewtrades_cand" in report.get("details", {}).get("allowlist", [])
        assert report.get("details", {}).get("promoted_count") == 1

