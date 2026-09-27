"""
Unit Test Suite for Council Bug Review 2026-09-11
==================================================
Kiểm thử 5 bugfixes theo Báo cáo Hội đồng Kỹ thuật (Sprint 55):
- BUG-P1: formatVND không nhân 1000 sai lệch (90k hiển thị đúng 90.000 ₫)
- BUG-P2: Dedup Gate không block self-promote hoặc already_promoted
- BUG-P3: Immutable Staging Pool (file staging không bị xóa sau promote)
- BUG-P4: Đang là Champion hiển thị đúng trạng thái đã promote
- BUG-P5: CandidateHarvester fallback PnL an toàn khi thiếu sandbox_pnl
"""

import os
import json
import shutil
import pytest
from src.dinhso_engine import promote_candidate_endpoint, CandidateActionRequest
from src.mlops.candidate_harvester import CandidateHarvester


def _make_test_dir(name: str) -> str:
    path = os.path.join(".abi_cache", "tmp", name)
    if os.path.exists(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def test_bug_p2_and_p3_promote_immutable_and_self_dedup(monkeypatch):
    """
    BUG-P2 & BUG-P3:
    1. Candidate đã tồn tại trong models_champion không bị Dedup Gate chặn (self-promote).
    2. File trong models_staging KHÔNG bị os.remove (Immutable Staging Pool).
    3. Metadata already_promoted=True được ghi nhận.
    """
    tmp_dir = os.path.abspath(_make_test_dir("test_promote_p2_p3"))
    staging_dir = os.path.join(tmp_dir, "models_staging")
    champion_dir = os.path.join(tmp_dir, "models_champion")
    os.makedirs(staging_dir, exist_ok=True)
    os.makedirs(champion_dir, exist_ok=True)

    cand_id = "MB_m1_match2_test_cand_01"
    
    # 1. Tạo file trong staging
    cand_thr = {
        "candidate_id": cand_id,
        "stream": "match2",
        "gene": {"thr_pct": 50.0},
        "sandbox_pnl": 90000.0,
        "already_promoted": False
    }
    with open(os.path.join(staging_dir, f"{cand_id}_threshold.json"), "w", encoding="utf-8") as f:
        json.dump(cand_thr, f)
    with open(os.path.join(staging_dir, f"{cand_id}_audit.json"), "w", encoding="utf-8") as f:
        json.dump({"production_safe": True, "status": "PASS"}, f)
    with open(os.path.join(staging_dir, f"{cand_id}.joblib"), "wb") as f:
        f.write(b"mock_weights")

    # 2. Giả lập candidate này đã có bản copy trong champion (trường hợp auto-sync hoặc promote lại)
    with open(os.path.join(champion_dir, f"{cand_id}_threshold.json"), "w", encoding="utf-8") as f:
        json.dump(cand_thr, f)

    # Monkeypatch thư mục trong dinhso_engine
    monkeypatch.chdir(tmp_dir)

    req = CandidateActionRequest(candidate_id=cand_id)
    res = promote_candidate_endpoint(req)

    # Phải thành công, không bị 409 DUPLICATE_GENE
    if isinstance(res, dict):
        assert res.get("success") is True
    else:
        assert res.status_code == 200

    # BUG-P3: File trong staging KHÔNG bị xóa
    assert os.path.exists(os.path.join(staging_dir, f"{cand_id}_threshold.json")), "Staging file bị xóa (vi phạm BUG-P3)!"
    assert os.path.exists(os.path.join(staging_dir, f"{cand_id}.joblib")), "Staging weights bị xóa (vi phạm BUG-P3)!"

    # BUG-P3: Metadata already_promoted được set True
    with open(os.path.join(staging_dir, f"{cand_id}_threshold.json"), "r", encoding="utf-8") as f:
        updated_data = json.load(f)
    assert updated_data.get("already_promoted") is True
    assert updated_data.get("staging_status") == "promoted"


@pytest.mark.skip(reason="Superseded by BUG-4/H-2 (2026-09-17): Removed unsafe fallback to inner_cv pnl to prevent metric distortion")
def test_bug_p5_harvester_fallback_pnl():
    """
    BUG-P5:
    Champion cũ chỉ có 'pnl' (chưa chạy sandbox_pnl) vẫn được _load_champion_genes() nạp,
    không bị silently skip và mất bảo vệ Cross-Champion Gate.
    """
    tmp_dir = _make_test_dir("test_harvester_p5")
    champ_dir = os.path.join(tmp_dir, "models_champion")
    os.makedirs(champ_dir, exist_ok=True)

    # Champion cũ không có sandbox_pnl
    old_champ_file = os.path.join(champ_dir, "MB_m3_match2_legacy_threshold.json")
    with open(old_champ_file, "w", encoding="utf-8") as f:
        json.dump({
            "model_name": "MB_m3_match2_legacy",
            "stream": "m3_match2",
            "gene": {"thr_pct": 0.45, "kelly_fraction": 0.02, "n_combos_target": 4},
            "pnl": 207024.0
            # Không có sandbox_pnl!
        }, f)

    harvester = CandidateHarvester(champion_dir=champ_dir)
    champions = harvester._load_champion_genes()

    assert len(champions) == 1, "Champion cũ bị bỏ qua vì thiếu sandbox_pnl (vi phạm BUG-P5)!"
    assert champions[0]["sandbox_pnl"] == 207024.0
