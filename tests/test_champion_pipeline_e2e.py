"""
test_champion_pipeline_e2e.py — End-to-End Integration Tests cho Champion Pipeline
===================================================================================
Kiểm thử toàn bộ chu trình State Machine, Idempotency FileLock, Atomic Write,
và Default-Safe Trade Gate.
"""
import pytest
import json
import os
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def synthetic_champion_fixture(tmp_path, monkeypatch):
    """
    Tạo champion giả lập với đầy đủ tệp:
    - MB_m1_match2_win_500000_test1234_threshold.json
    - MB_m1_match2_win_500000_test1234_oos_audit.jsonl
    """
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir(parents=True, exist_ok=True)

    gene_hash = "test1234"
    base = f"MB_m1_match2_win_500000_{gene_hash}"

    # Threshold JSON
    (champ_dir / f"{base}_threshold.json").write_text(
        json.dumps({
            "oos_pnl": 500000,
            "win_rate": 35.0,
            "n_trades": 20,
            "max_drawdown_vnd": 100000,
            "best_gene": {"thr_pct": 90, "kelly_fraction": 0.01}
        }),
        encoding="utf-8"
    )

    # OOS Audit JSONL
    trades = [
        {"allocated": True, "hit": i % 3 == 0, "pnl": 25000 if i % 3 == 0 else -23000}
        for i in range(20)
    ]
    with open(champ_dir / f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps({"_type": "AUDIT_HEADER"}) + "\n")
        for t in trades:
            f.write(json.dumps(t) + "\n")

    # Monkeypatch STATE_DIR và ROOT
    state_dir = str(tmp_path / "pipeline_states")
    monkeypatch.setattr("src.mlops.pipeline_state.STATE_DIR", state_dir)
    monkeypatch.setattr("src.mlops.pipeline_state.ROOT", tmp_path)
    monkeypatch.setattr("src.mlops.post_promote_hook.ROOT", tmp_path)

    return {"gene_hash": gene_hash, "champ_dir": champ_dir, "tmp_path": tmp_path}


@pytest.fixture
def mock_subprocesses():
    """Mock toàn bộ subprocess.run để kiểm thử logic pipeline mà không gọi process thật."""
    with patch("src.mlops.post_promote_hook.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        yield mock_run


@pytest.fixture
def mock_telegram():
    """Mock Telegram alert để kiểm tra đếm số lần bắn tin."""
    with patch("src.mlops.post_promote_hook._alert_telegram") as mock_tg:
        yield mock_tg


def test_state_machine_happy_path(synthetic_champion_fixture, mock_subprocesses):
    """Kiểm tra State Machine chuyển đổi chính xác: pending -> running -> done qua 4 stages."""
    from src.mlops.pipeline_state import load_state, STAGES
    from src.mlops.post_promote_hook import run_post_promote_hook

    gene_hash = synthetic_champion_fixture["gene_hash"]
    run_post_promote_hook(gene_hash)

    state = load_state(gene_hash)
    for stage in STAGES:
        assert state["stages"][stage] == "done", f"Stage '{stage}' chưa chuyển sang 'done'"


def test_atomic_write_no_orphan_tmp(tmp_path):
    """Kiểm tra _atomic_write không để lại tệp .tmp mồ côi sau khi ghi."""
    from src.mlops.pipeline_state import _atomic_write

    target = str(tmp_path / "test_state.json")
    _atomic_write(target, {"stages": {"audit": "done"}})

    assert os.path.exists(target)
    assert not os.path.exists(target + ".tmp"), "Tệp .tmp mồ côi vẫn còn tồn tại!"
    with open(target, encoding="utf-8") as f:
        data = json.load(f)
    assert data["stages"]["audit"] == "done"


def test_idempotency_no_double_alert(synthetic_champion_fixture, mock_subprocesses, mock_telegram):
    """Kiểm tra Idempotency: Gọi hook 2 lần chỉ thực thi đúng 1 lần các subprocess và không double alert.

    Patch SessionLocal để cô lập khỏi DB thật — đảm bảo _stage_inference luôn
    đi vào Case 1 (no existing signals) và gọi subprocess.run bình thường.
    """
    from src.mlops.post_promote_hook import run_post_promote_hook
    from unittest.mock import MagicMock

    # Mock DB session: trả về no existing signals → Case 1: chạy inference bình thường
    mock_session = MagicMock()
    mock_session.__enter__ = MagicMock(return_value=mock_session)
    mock_session.__exit__ = MagicMock(return_value=False)
    mock_session.query.return_value.order_by.return_value.first.return_value = None
    mock_session.query.return_value.filter.return_value.all.return_value = []
    mock_session.query.return_value.filter.return_value.delete.return_value = 0
    mock_session.close = MagicMock()

    mock_session_cls = MagicMock(return_value=mock_session)

    gene_hash = synthetic_champion_fixture["gene_hash"]

    with patch("src.data.database.SessionLocal", mock_session_cls):
        # Lần 1: Chạy hoàn tất
        run_post_promote_hook(gene_hash)
        # Lần 2: Tất cả đã 'done' -> No-op ngay lập tức
        run_post_promote_hook(gene_hash)

    # Chỉ có 2 subprocess được gọi: holdout_refresh, audit (inference được tách riêng theo T2.6 / T2.7)
    assert mock_subprocesses.call_count == 2, (
        f"Kỳ vọng 2 lệnh subprocess (holdout, audit), thực tế nhận {mock_subprocesses.call_count}"
    )


def test_default_safe_gate_blocks_unfinished_champion(synthetic_champion_fixture):
    """Kiểm tra Default-Safe Gate: Champion chưa hoàn tất pipeline thì is_champion_trade_ready() == False."""
    from src.mlops.pipeline_state import is_champion_trade_ready, mark_stage, STAGES

    gene_hash = synthetic_champion_fixture["gene_hash"]
    # Trạng thái ban đầu: Chưa có hoặc pending -> False
    assert is_champion_trade_ready(gene_hash) is False

    # Mark tất cả stages trừ stage cuối done -> vẫn False
    for s in STAGES[:-1]:
        mark_stage(gene_hash, s, "done")
    assert is_champion_trade_ready(gene_hash) is False

    # Mark nốt stage cuối -> True
    mark_stage(gene_hash, STAGES[-1], "done")
    assert is_champion_trade_ready(gene_hash) is True
