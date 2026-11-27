# -*- coding: utf-8 -*-
"""
test_promotion_gate.py — Comprehensive Unit Tests for Promotion Gate & Resolver (PR2a / AC-04 / AC-06)
========================================================================================================
Test-Driven Development (Red -> Green -> Refactor):
1. Candidate Resolver: path traversal, glob injection, prefix collision prevention (cand1 vs cand10).
2. Shared Promotion Gate Negative Matrix:
   - Missing audit
   - Candidate ID mismatch
   - Bundle hash mismatch
   - Audit version != 'v2'
   - Settlement version != 'ONCE_PER_DAY'
   - Units != 'VND'
   - Quarantined model
   - Missing weights
   - Negative or zero PnL
   - Stale audit (> 60 days)
   - Non-finite metrics (NaN, Inf)
   - Status != 'PASS' / production_safe != True
3. Positive Case: candidate đạt 100% tiêu chuẩn -> ELIGIBLE.
"""

import json
import pytest
from datetime import datetime, timedelta

from src.mlops.pipeline_contracts import ReasonCode, CandidateBundleManifest
from src.mlops.promotion_gate import (
    resolve_candidate_bundle,
    PromotionGate,
    CandidateResolutionError,
)


@pytest.fixture
def staging_env(tmp_path):
    staging_dir = tmp_path / "models_staging"
    staging_dir.mkdir(parents=True)
    return staging_dir


def test_resolver_blocks_path_traversal_and_glob(staging_env):
    """Candidate ID chứa ký tự điều hướng hoặc glob phải bị chặn ngay lập tức."""
    bad_ids = [
        "../evil_cand",
        "../../shadow",
        "cand/with/slash",
        "cand\\with\\backslash",
        "cand*glob",
        "cand?wildcard",
        "cand[0-9]",
        "cand\x00null",
    ]
    for bad_id in bad_ids:
        with pytest.raises(CandidateResolutionError):
            resolve_candidate_bundle(str(staging_env), bad_id)


def test_resolver_prevents_prefix_collision(staging_env):
    """cand1 KHÔNG được khớp nhầm file của cand10."""
    # Tạo files cho cand10
    cand10_thr = staging_env / "cand10_threshold.json"
    cand10_weights = staging_env / "cand10.json"
    with open(cand10_thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.5}, f)
    with open(cand10_weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [1, 2]}, f)

    # Thử resolve cand1 khi chỉ có cand10 trong staging
    with pytest.raises(CandidateResolutionError) as exc_info:
        resolve_candidate_bundle(str(staging_env), "cand1")
    assert "Không tìm thấy threshold file" in str(exc_info.value)


def test_resolver_bundle_hash_excludes_audit_file(staging_env):
    """File _audit.json tuyệt đối không được tham gia tính bundle_hash."""
    cand_id = "MB_m2_match2_test"
    thr = staging_env / f"{cand_id}_threshold.json"
    weights = staging_env / f"{cand_id}.json"
    audit = staging_env / f"{cand_id}_audit.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2]}, f)
    with open(audit, "w", encoding="utf-8") as f:
        json.dump({"status": "PASS"}, f)

    manifest_before = resolve_candidate_bundle(str(staging_env), cand_id)

    # Sửa nội dung file _audit.json
    with open(audit, "w", encoding="utf-8") as f:
        json.dump({"status": "FAIL", "tampered": True}, f)

    manifest_after = resolve_candidate_bundle(str(staging_env), cand_id)

    # bundle_hash phải hoàn toàn giống nhau bất kể _audit.json thay đổi thế nào
    assert manifest_before.bundle_hash == manifest_after.bundle_hash
    assert f"{cand_id}_audit.json" not in manifest_before.files


def test_promotion_gate_positive_case(staging_env):
    """Ứng viên thỏa mãn toàn bộ tiêu chí -> ELIGIBLE."""
    cand_id = "MB_m2_match2_good"
    thr = staging_env / f"{cand_id}_threshold.json"
    weights = staging_env / f"{cand_id}.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2]}, f)

    manifest = resolve_candidate_bundle(str(staging_env), cand_id)

    audit_payload = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500_000.0,
        "win_rate": 60.0,
        "max_drawdown": 50_000.0,
        "required_capital": 1_000_000.0,
        "turnover": 2_000_000.0,
        "turnover_roi": 25.0,
        "capital_roe": 50.0,
        "n_trades": 100,
    }

    gate = PromotionGate()
    verdict = gate.validate(
        manifest=manifest,
        audit=audit_payload,
        policy={"max_age_days": 60},
        quarantine=set(),
    )

    assert verdict.eligible is True
    assert verdict.status == "ELIGIBLE"
    assert ReasonCode.SUCCESS in verdict.reason_codes


@pytest.mark.parametrize("scenario,mutation,expected_reason", [
    ("missing_audit", lambda m, a: (m, None), ReasonCode.MISSING_AUDIT),
    ("candidate_mismatch", lambda m, a: (m, {**a, "candidate_id": "other_cand"}), ReasonCode.CANDIDATE_MISMATCH),
    ("hash_mismatch", lambda m, a: (m, {**a, "bundle_hash": "deadbeef" * 8}), ReasonCode.HASH_MISMATCH),
    ("version_mismatch", lambda m, a: (m, {**a, "audit_version": "v1"}), ReasonCode.AUDIT_VERSION_MISMATCH),
    ("settlement_mismatch", lambda m, a: (m, {**a, "settlement_version": "PER_TICKET"}), ReasonCode.SETTLEMENT_MISMATCH),
    ("units_mismatch", lambda m, a: (m, {**a, "units": "USD"}), ReasonCode.UNITS_MISMATCH),
    ("negative_pnl", lambda m, a: (m, {**a, "net_pnl": -50_000.0}), ReasonCode.NEGATIVE_OR_ZERO_PNL),
    ("zero_pnl", lambda m, a: (m, {**a, "net_pnl": 0.0}), ReasonCode.NEGATIVE_OR_ZERO_PNL),
    ("nan_metric", lambda m, a: (m, {**a, "net_pnl": float("nan")}), ReasonCode.NON_FINITE_METRICS),
    ("inf_metric", lambda m, a: (m, {**a, "win_rate": float("inf")}), ReasonCode.NON_FINITE_METRICS),
    ("status_fail", lambda m, a: (m, {**a, "status": "FAIL"}), ReasonCode.MALFORMED_AUDIT),
    ("not_production_safe", lambda m, a: (m, {**a, "production_safe": False}), ReasonCode.MALFORMED_AUDIT),
    ("stale_audit", lambda m, a: (m, {**a, "as_of": "2020-01-01"}), ReasonCode.STALE_AUDIT),
])
def test_promotion_gate_negative_matrix(staging_env, scenario, mutation, expected_reason):
    """Ma trận kiểm thử loại trừ (Negative Matrix) cho mọi trường hợp rủi ro (AC-04)."""
    cand_id = f"cand_{scenario}"
    thr = staging_env / f"{cand_id}_threshold.json"
    weights = staging_env / f"{cand_id}.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2]}, f)

    manifest = resolve_candidate_bundle(str(staging_env), cand_id)

    base_audit = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500_000.0,
        "win_rate": 60.0,
        "max_drawdown": 50_000.0,
        "required_capital": 1_000_000.0,
        "turnover": 2_000_000.0,
        "turnover_roi": 25.0,
        "capital_roe": 50.0,
        "n_trades": 100,
    }

    mut_manifest, mut_audit = mutation(manifest, base_audit)

    gate = PromotionGate()
    verdict = gate.validate(
        manifest=mut_manifest,
        audit=mut_audit,
        policy={"max_age_days": 60},
        quarantine=set(),
    )

    assert verdict.eligible is False
    assert verdict.status == "BLOCKED"
    assert expected_reason in verdict.reason_codes


def test_promotion_gate_quarantine_block(staging_env):
    """Model trong quarantine phải bị chặn với QUARANTINED."""
    cand_id = "MB_quarantined_cand"
    thr = staging_env / f"{cand_id}_threshold.json"
    weights = staging_env / f"{cand_id}.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1]}, f)

    manifest = resolve_candidate_bundle(str(staging_env), cand_id)
    audit = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 100_000.0,
    }

    gate = PromotionGate()
    verdict = gate.validate(
        manifest=manifest,
        audit=audit,
        policy={"max_age_days": 60},
        quarantine={cand_id},
    )

    assert verdict.eligible is False
    assert ReasonCode.QUARANTINED in verdict.reason_codes
