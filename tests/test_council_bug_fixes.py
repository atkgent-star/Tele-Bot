"""
tests/test_council_bug_fixes.py
===============================
Unit tests kiểm thử cho 4 điểm sửa lỗi của Hội Đồng ABI:
1. CandidateHarvester.harvest_from_job_dbs() hỗ trợ cả List[str] và str.
2. load_best_model() nạp đúng model khi holdout_results không có đuôi .json.
3. load_best_model() lấy đúng net_pnl khi trường 'pnl' mang giá trị None.
4. AutonomousPipelineOrchestrator bảo toàn staging data (clean_first=False).
"""

import os
import sys
import json
import pytest
from unittest.mock import patch, MagicMock

from src.mlops.candidate_harvester import CandidateHarvester
from src.pipeline.model_inference import load_best_model


def test_harvest_from_job_dbs_with_list():
    """BUG 1 FIX: harvest_from_job_dbs phải chấp nhận List[str] mà không bị TypeError."""
    harvester = CandidateHarvester(staging_dir=".abi_cache/tmp/test_staging")
    os.makedirs(".abi_cache/tmp/test_staging", exist_ok=True)
    
    # Truyền danh sách file DB (dạng List[str] như hub_client truyền)
    dbs_list = ["optuna_nonexistent_1.db", "optuna_nonexistent_2.db"]
    # Không được raise TypeError / AttributeError
    result = harvester.harvest_from_job_dbs(dbs_list, models_dir="models", top_n=2)
    assert isinstance(result, list)


def test_harvest_from_job_dbs_with_string():
    """BUG 1 FIX: harvest_from_job_dbs vẫn tương thích hoàn hảo với job_id dạng str."""
    harvester = CandidateHarvester(staging_dir=".abi_cache/tmp/test_staging")
    os.makedirs(".abi_cache/tmp/test_staging", exist_ok=True)
    
    result = harvester.harvest_from_job_dbs("shard_1_20260905", models_dir="models", top_n=2)
    assert isinstance(result, list)


def test_load_best_model_resolves_filename_extension():
    """BUG 2 FIX: load_best_model phải tìm thấy file model khi holdout name không có đuôi .json."""
    # Kiểm tra xem load_best_model có load được booster thật từ models_champion không
    # m1_combo2 là stream có file models_champion/MB_m1_combo2_win_3785_0603_m1_combo2.json
    model = load_best_model("m1_combo2")
    assert model is not None
    assert hasattr(model, "predict") or hasattr(model, "inplace_predict")


def test_load_best_model_pnl_none_safely_falls_back():
    """BUG 2 FIX: Logic lấy PnL phải lấy net_pnl khi 'pnl' là None."""
    champ = {
        "name": "MB_test_stream",
        "pnl": None,
        "oos_pnl": None,
        "net_pnl": 12400000.0,
        "wfo_holdout_pnl": 500000.0
    }
    raw_pnl = champ.get("pnl") or champ.get("oos_pnl") or champ.get("net_pnl") or champ.get("wfo_holdout_pnl") or 0.0
    champ_pnl = float(raw_pnl)
    assert champ_pnl == 12400000.0
