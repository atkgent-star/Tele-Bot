"""
tests/unit/test_pipeline_contracts.py — Unit Tests for MLOps Pipeline Contracts (PR0b)
=====================================================================================
TDD Red-Phase Tests:
1. Serialization/Deserialization of AuditEvidence, CandidateBundleManifest,
   PromotionVerdict, PromotionOperation, CloudDispatchIntent, AuditRun.
2. Invalid payload validation fail-closed.
3. State transition validity check.
4. ReasonCode completeness and uniqueness.
"""

import pytest
from pydantic import ValidationError
from datetime import datetime, timezone

from src.mlops.pipeline_contracts import (
    ReasonCode,
    PromotionState,
    CloudDispatchStatus,
    AuditRunStatus,
    AuditEvidence,
    CandidateBundleManifest,
    PromotionVerdict,
    PromotionOperation,
    CloudDispatchIntent,
    AuditRun,
    validate_promotion_transition,
    validate_dispatch_transition,
)


def test_reason_codes_uniqueness_and_structure():
    """T0.3: Reason codes must be distinct strings and cover core fail-closed codes."""
    codes = [getattr(ReasonCode, attr) for attr in dir(ReasonCode) if not attr.startswith("_")]
    assert len(codes) == len(set(codes)), "ReasonCodes must be distinct"
    assert ReasonCode.SUCCESS == "SUCCESS"
    assert ReasonCode.MISSING_AUDIT == "MISSING_AUDIT"
    assert ReasonCode.AUDIT_VERSION_MISMATCH == "AUDIT_VERSION_MISMATCH"
    assert ReasonCode.SETTLEMENT_MISMATCH == "SETTLEMENT_MISMATCH"
    assert ReasonCode.NEGATIVE_OR_ZERO_PNL == "NEGATIVE_OR_ZERO_PNL"
    assert ReasonCode.MISSING_WEIGHTS_NOT_SYNTHESIZABLE == "MISSING_WEIGHTS_NOT_SYNTHESIZABLE"
    assert ReasonCode.SUBMIT_UNKNOWN == "SUBMIT_UNKNOWN"


def test_audit_evidence_valid_serialization():
    """T0.3: AuditEvidence serializes and deserializes accurately with all required metrics."""
    evidence = AuditEvidence(
        candidate_id="MB_m1_combo2_win_1500_0012",
        bundle_hash="abc123def456",
        run_id="run_20261001_0001",
        audit_version="v2",
        settlement_version="ONCE_PER_DAY",
        units="VND",
        as_of=datetime.now(timezone.utc).isoformat(),
        sample_days=90,
        active_days=65,
        n_trades=130,
        status="PASS",
        production_safe=True,
        net_pnl=1500000.0,
        win_rate=42.5,
        max_drawdown=-250000.0,
        required_capital=2000000.0,
        turnover=15000000.0,
        turnover_roi=10.0,
        capital_roe=75.0,
        reason_codes=[ReasonCode.SUCCESS],
    )
    data = evidence.model_dump()
    reconstructed = AuditEvidence.model_validate(data)
    assert reconstructed.candidate_id == evidence.candidate_id
    assert reconstructed.production_safe is True
    assert reconstructed.net_pnl == 1500000.0


def test_audit_evidence_invalid_fails_closed():
    """T0.3: Invalid AuditEvidence (e.g. non-finite values or missing fields) must fail validation."""
    with pytest.raises(ValidationError):
        # Missing required net_pnl
        AuditEvidence(
            candidate_id="test_cand",
            bundle_hash="hash1",
            run_id="run1",
            audit_version="v2",
            settlement_version="ONCE_PER_DAY",
            as_of="2026-10-01T00:00:00",
            sample_days=90,
            active_days=90,
            n_trades=90,
            status="PASS",
            production_safe=True,
            # net_pnl omitted
        )

    with pytest.raises(ValidationError):
        # NaN in net_pnl should be rejected
        AuditEvidence(
            candidate_id="test_cand",
            bundle_hash="hash1",
            run_id="run1",
            audit_version="v2",
            settlement_version="ONCE_PER_DAY",
            as_of="2026-10-01T00:00:00",
            sample_days=90,
            active_days=90,
            n_trades=90,
            status="PASS",
            production_safe=True,
            net_pnl=float("nan"),
            win_rate=50.0,
            max_drawdown=0.0,
            required_capital=1000.0,
            turnover=1000.0,
            turnover_roi=1.0,
            capital_roe=1.0,
        )


def test_candidate_bundle_manifest_validation():
    """T0.3: CandidateBundleManifest validates path safety and hash presence."""
    manifest = CandidateBundleManifest(
        candidate_id="MB_m1_combo2_win_1500_0012",
        stream="combo2",
        region="MB",
        bundle_hash="sha256_canonical_hash",
        files={
            "MB_m1_combo2_win_1500_0012.joblib": "hash_weights",
            "MB_m1_combo2_win_1500_0012_threshold.json": "hash_threshold",
        },
        weights_file="MB_m1_combo2_win_1500_0012.joblib",
        threshold_file="MB_m1_combo2_win_1500_0012_threshold.json",
        staged_at=datetime.now(timezone.utc).isoformat(),
    )
    assert manifest.bundle_hash == "sha256_canonical_hash"

    # Reject path traversal in file names
    with pytest.raises(ValidationError):
        CandidateBundleManifest(
            candidate_id="evil_cand",
            stream="combo2",
            region="MB",
            bundle_hash="hash",
            files={"../../evil.json": "hash"},
            threshold_file="../../evil.json",
            staged_at="2026-10-01T00:00:00",
        )


def test_promotion_state_transitions():
    """T0.3: Promotion state transitions must enforce strict lifecycle."""
    # STAGED -> AUDITING: Valid
    assert validate_promotion_transition(PromotionState.STAGED, PromotionState.AUDITING) is True
    # AUDITING -> ELIGIBLE: Valid
    assert validate_promotion_transition(PromotionState.AUDITING, PromotionState.ELIGIBLE) is True
    # AUDITING -> BLOCKED: Valid
    assert validate_promotion_transition(PromotionState.AUDITING, PromotionState.BLOCKED) is True
    # ELIGIBLE -> PROMOTING: Valid
    assert validate_promotion_transition(PromotionState.ELIGIBLE, PromotionState.PROMOTING) is True
    # PROMOTING -> POSTHOOK_PENDING: Valid
    assert validate_promotion_transition(PromotionState.PROMOTING, PromotionState.POSTHOOK_PENDING) is True
    # POSTHOOK_PENDING -> READY_FOR_INFERENCE: Valid
    assert validate_promotion_transition(PromotionState.POSTHOOK_PENDING, PromotionState.READY_FOR_INFERENCE) is True
    # READY_FOR_INFERENCE -> COMPLETE: Valid
    assert validate_promotion_transition(PromotionState.READY_FOR_INFERENCE, PromotionState.COMPLETE) is True

    # Invalid transitions: Cannot jump from STAGED directly to COMPLETE or PROMOTING
    assert validate_promotion_transition(PromotionState.STAGED, PromotionState.COMPLETE) is False
    assert validate_promotion_transition(PromotionState.STAGED, PromotionState.PROMOTING) is False
    assert validate_promotion_transition(PromotionState.BLOCKED, PromotionState.COMPLETE) is False


def test_cloud_dispatch_intent_lifecycle():
    """T0.3: CloudDispatchIntent tracks state and shard mapping accurately."""
    intent = CloudDispatchIntent(
        intent_id="intent_20261001_slot2135",
        slot_key="2026-10-01_21:35",
        status=CloudDispatchStatus.RESERVED,
        created_at=datetime.now(timezone.utc).isoformat(),
        updated_at=datetime.now(timezone.utc).isoformat(),
    )
    assert intent.status == CloudDispatchStatus.RESERVED
    assert intent.retry_count == 0

    assert validate_dispatch_transition(CloudDispatchStatus.RESERVED, CloudDispatchStatus.SUBMITTING) is True
    assert validate_dispatch_transition(CloudDispatchStatus.SUBMITTING, CloudDispatchStatus.SUBMIT_UNKNOWN) is True
    assert validate_dispatch_transition(CloudDispatchStatus.RESERVED, CloudDispatchStatus.COMPLETE) is False


def test_audit_run_lifecycle():
    """T0.3: AuditRun requires run_id, candidate_id, and bundle_hash."""
    run = AuditRun(
        run_id="run_12345",
        candidate_id="cand_test",
        bundle_hash="hash_abc",
        status=AuditRunStatus.QUEUED,
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    assert run.run_id == "run_12345"
    assert run.status == AuditRunStatus.QUEUED
