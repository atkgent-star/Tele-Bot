# -*- coding: utf-8 -*-
"""
pipeline_contracts.py — Typed Schemas, Reason Codes & State Machines for AutoTrain & ML Audit Hub
=================================================================================================
Mục tiêu (PR0b — Tasks T0.3, T0.4, T0.5):
1. Định nghĩa SSoT cho AuditEvidence, CandidateBundleManifest, PromotionVerdict,
   PromotionOperation, CloudDispatchIntent, AuditRun.
2. Mã lỗi (ReasonCode) bất biến, phục vụ fail-closed và phân tích nguyên nhân gốc.
3. State transitions hợp lệ giữa các chặng của vòng đời kiểm toán và thăng hạng.
"""

import math
import re
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, field_validator, model_validator


class ReasonCode:
    """Mã định danh lý do từ chối hoặc thành công (Reason Codes) — Bất biến."""
    SUCCESS = "SUCCESS"
    MISSING_AUDIT = "MISSING_AUDIT"
    INVALID_SCHEMA = "INVALID_SCHEMA"
    MALFORMED_AUDIT = "MALFORMED_AUDIT"
    STALE_AUDIT = "STALE_AUDIT"
    AUDIT_VERSION_MISMATCH = "AUDIT_VERSION_MISMATCH"
    CANDIDATE_MISMATCH = "CANDIDATE_MISMATCH"
    HASH_MISMATCH = "HASH_MISMATCH"
    SETTLEMENT_MISMATCH = "SETTLEMENT_MISMATCH"
    UNITS_MISMATCH = "UNITS_MISMATCH"
    NON_FINITE_METRICS = "NON_FINITE_METRICS"
    NEGATIVE_OR_ZERO_PNL = "NEGATIVE_OR_ZERO_PNL"
    QUARANTINED = "QUARANTINED"
    POLICY_UNSET = "POLICY_UNSET"
    MISSING_WEIGHTS = "MISSING_WEIGHTS"
    MISSING_WEIGHTS_NOT_SYNTHESIZABLE = "MISSING_WEIGHTS_NOT_SYNTHESIZABLE"
    DUPLICATE_GENE_INFERIOR = "DUPLICATE_GENE_INFERIOR"
    HORIZON_MISALIGNMENT = "HORIZON_MISALIGNMENT"
    INSUFFICIENT_SAMPLE_DAYS = "INSUFFICIENT_SAMPLE_DAYS"
    PATH_TRAVERSAL_DETECTED = "PATH_TRAVERSAL_DETECTED"
    PREFIX_COLLISION_DETECTED = "PREFIX_COLLISION_DETECTED"
    OPERATION_IN_PROGRESS = "OPERATION_IN_PROGRESS"
    OPERATION_CONFLICT = "OPERATION_CONFLICT"
    NEEDS_RECONCILIATION = "NEEDS_RECONCILIATION"
    SUBMIT_UNKNOWN = "SUBMIT_UNKNOWN"
    INFERENCE_REQUIRED = "INFERENCE_REQUIRED"
    DAY_FROZEN = "DAY_FROZEN"
    COMPONENT_NOT_PRODUCTION_SAFE = "COMPONENT_NOT_PRODUCTION_SAFE"
    COMPONENT_HASH_DRIFT = "COMPONENT_HASH_DRIFT"
    COMPONENT_SHADOW_ONLY = "COMPONENT_SHADOW_ONLY"
    BENCHMARK_UNDERPERFORM = "BENCHMARK_UNDERPERFORM"
    PARAM_SENSITIVITY_FAIL = "PARAM_SENSITIVITY_FAIL"



class PromotionState(str, Enum):
    """Vòng đời trạng thái thăng hạng ứng viên (7 bước chính + recovery)."""
    STAGED = "STAGED"
    AUDITING = "AUDITING"
    BLOCKED = "BLOCKED"
    ELIGIBLE = "ELIGIBLE"
    PROMOTING = "PROMOTING"
    POSTHOOK_PENDING = "POSTHOOK_PENDING"
    READY_FOR_INFERENCE = "READY_FOR_INFERENCE"
    STAGED_PENDING_VERIFICATION = "staged_pending_verification"
    COMPLETE = "COMPLETE"
    DAY_FROZEN_QUEUED_NEXT_DAY = "DAY_FROZEN_QUEUED_NEXT_DAY"
    SUPERSEDED = "SUPERSEDED"
    NEEDS_RECONCILIATION = "NEEDS_RECONCILIATION"


class CloudDispatchStatus(str, Enum):
    """Trạng thái điều phối Cloud Train."""
    RESERVED = "RESERVED"
    SUBMITTING = "SUBMITTING"
    SUBMIT_UNKNOWN = "SUBMIT_UNKNOWN"
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DOWNLOADING = "DOWNLOADING"
    STAGED = "STAGED"
    RETRYABLE_FAILED = "RETRYABLE_FAILED"
    COMPLETE = "COMPLETE"
    NEEDS_RECONCILIATION = "NEEDS_RECONCILIATION"


class AuditRunStatus(str, Enum):
    """Trạng thái một phiên kiểm toán độc lập (AuditRun)."""
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    INTERRUPTED = "INTERRUPTED"


# --- Ma trận chuyển đổi trạng thái hợp lệ (Valid Transitions) ---
VALID_PROMOTION_TRANSITIONS = {
    PromotionState.STAGED: {PromotionState.AUDITING, PromotionState.BLOCKED},
    PromotionState.AUDITING: {PromotionState.ELIGIBLE, PromotionState.BLOCKED, PromotionState.NEEDS_RECONCILIATION},
    PromotionState.ELIGIBLE: {PromotionState.PROMOTING, PromotionState.BLOCKED, PromotionState.STAGED_PENDING_VERIFICATION, PromotionState.READY_FOR_INFERENCE},
    PromotionState.BLOCKED: set(),  # Terminal state
    PromotionState.PROMOTING: {PromotionState.POSTHOOK_PENDING, PromotionState.READY_FOR_INFERENCE, PromotionState.STAGED_PENDING_VERIFICATION, PromotionState.NEEDS_RECONCILIATION},
    PromotionState.POSTHOOK_PENDING: {PromotionState.READY_FOR_INFERENCE, PromotionState.NEEDS_RECONCILIATION},
    PromotionState.READY_FOR_INFERENCE: {PromotionState.COMPLETE, PromotionState.NEEDS_RECONCILIATION, PromotionState.STAGED_PENDING_VERIFICATION},
    PromotionState.STAGED_PENDING_VERIFICATION: {
        PromotionState.COMPLETE,
        PromotionState.NEEDS_RECONCILIATION,
        PromotionState.BLOCKED,
        PromotionState.DAY_FROZEN_QUEUED_NEXT_DAY,
        PromotionState.SUPERSEDED,
    },
    PromotionState.COMPLETE: set(),  # Terminal state
    PromotionState.DAY_FROZEN_QUEUED_NEXT_DAY: set(),  # Terminal for this operation; retry is a separate durable queue job.
    PromotionState.SUPERSEDED: set(),  # Terminal historical replay; never activates.
    PromotionState.NEEDS_RECONCILIATION: {PromotionState.AUDITING, PromotionState.PROMOTING, PromotionState.BLOCKED},
}

VALID_DISPATCH_TRANSITIONS = {
    CloudDispatchStatus.RESERVED: {CloudDispatchStatus.SUBMITTING, CloudDispatchStatus.RETRYABLE_FAILED},
    CloudDispatchStatus.SUBMITTING: {
        CloudDispatchStatus.SUBMIT_UNKNOWN,
        CloudDispatchStatus.PENDING,
        CloudDispatchStatus.RUNNING,
        CloudDispatchStatus.RETRYABLE_FAILED,
    },
    CloudDispatchStatus.SUBMIT_UNKNOWN: {
        CloudDispatchStatus.PENDING,
        CloudDispatchStatus.RUNNING,
        CloudDispatchStatus.RETRYABLE_FAILED,
        CloudDispatchStatus.NEEDS_RECONCILIATION,
    },
    CloudDispatchStatus.PENDING: {CloudDispatchStatus.RUNNING, CloudDispatchStatus.RETRYABLE_FAILED},
    CloudDispatchStatus.RUNNING: {
        CloudDispatchStatus.DOWNLOADING,
        CloudDispatchStatus.STAGED,
        CloudDispatchStatus.RETRYABLE_FAILED,
    },
    CloudDispatchStatus.DOWNLOADING: {CloudDispatchStatus.STAGED, CloudDispatchStatus.RETRYABLE_FAILED},
    CloudDispatchStatus.STAGED: {CloudDispatchStatus.COMPLETE, CloudDispatchStatus.RETRYABLE_FAILED},
    CloudDispatchStatus.RETRYABLE_FAILED: {CloudDispatchStatus.RESERVED, CloudDispatchStatus.SUBMITTING},
    CloudDispatchStatus.COMPLETE: set(),
    CloudDispatchStatus.NEEDS_RECONCILIATION: {CloudDispatchStatus.STAGED, CloudDispatchStatus.RETRYABLE_FAILED},
}


def validate_promotion_transition(current: PromotionState, next_state: PromotionState) -> bool:
    """Xác thực tính hợp lệ của việc chuyển đổi trạng thái thăng hạng."""
    return next_state in VALID_PROMOTION_TRANSITIONS.get(current, set())


def validate_dispatch_transition(current: CloudDispatchStatus, next_state: CloudDispatchStatus) -> bool:
    """Xác thực tính hợp lệ của việc chuyển đổi trạng thái điều phối Cloud."""
    return next_state in VALID_DISPATCH_TRANSITIONS.get(current, set())


# --- Schemas Typed ---

class AuditEvidence(BaseModel):
    """Bằng chứng thẩm định thực chiến 8 chặng từ Viện Kiểm Sát (Audit Evidence)."""
    candidate_id: str
    bundle_hash: str
    run_id: str
    audit_version: str = Field(default="v2", description="Bắt buộc là 'v2' cho Live Gate")
    settlement_version: str = Field(default="ONCE_PER_DAY")
    units: str = Field(default="VND")
    as_of: str
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    sample_days: int
    active_days: int
    n_trades: int
    status: str
    production_safe: bool
    net_pnl: float
    win_rate: float
    max_drawdown: float
    required_capital: float
    turnover: float
    turnover_roi: float
    capital_roe: float
    reason_codes: List[str] = Field(default_factory=list)
    quarantine_flag: bool = False

    @field_validator("net_pnl", "win_rate", "max_drawdown", "required_capital", "turnover", "turnover_roi", "capital_roe")
    @classmethod
    def check_finite(cls, v: float, info) -> float:
        if v is None or not math.isfinite(v):
            raise ValueError(f"Trường {info.field_name} phải là số hữu hạn (không được là NaN hoặc Inf)")
        return v


class CandidateBundleManifest(BaseModel):
    """Manifest định danh gói Candidate bất biến tại Staging."""
    candidate_id: str
    stream: str
    region: str
    bundle_hash: str
    files: Dict[str, str] = Field(description="Tên file -> mã băm sha256")
    weights_file: Optional[str] = None
    threshold_file: str
    gene_file: Optional[str] = None
    staged_at: str

    @field_validator("files", "threshold_file", "weights_file", "gene_file")
    @classmethod
    def check_path_traversal(cls, v):
        if v is None:
            return v
        items = v.keys() if isinstance(v, dict) else [v]
        for name in items:
            if ".." in name or "/" in name or "\\" in name:
                raise ValueError(f"Tên file {name} chứa ký tự điều hướng thư mục (Path traversal)")
        return v


class PromotionVerdict(BaseModel):
    """Phán quyết từ Promotion Gate."""
    candidate_id: str
    eligible: bool
    status: str
    reason_codes: List[str] = Field(default_factory=list)
    audit_hash: Optional[str] = None
    bundle_hash: Optional[str] = None
    evaluated_at: str


class PromotionOperation(BaseModel):
    """Thao tác thăng hạng có khả năng phục hồi (Recoverable Operation)."""
    operation_id: str
    candidate_id: str
    bundle_hash: str
    state: PromotionState
    created_at: str
    updated_at: str
    error_message: Optional[str] = None
    reason_codes: List[str] = Field(default_factory=list)
    files_copied: List[str] = Field(default_factory=list, description="Danh sách files thực tế đã sao chép sang models_champion/")
    is_idempotent: bool = Field(default=False, description="Đánh dấu candidate đã tồn tại cùng hash từ trước, cấm rollback xóa nhầm")


class CloudDispatchIntent(BaseModel):
    """Ý định điều phối Cloud bền vững (Durable Dispatch Intent)."""
    intent_id: str
    slot_key: str
    status: CloudDispatchStatus
    master_job_id: Optional[str] = None
    shards: Dict[str, str] = Field(default_factory=dict)
    created_at: str
    updated_at: str
    retry_count: int = 0
    error: Optional[str] = None


class AuditRun(BaseModel):
    """Theo dõi một phiên chạy kiểm toán độc lập."""
    run_id: str
    candidate_id: str
    bundle_hash: str
    status: AuditRunStatus
    started_at: str
    finished_at: Optional[str] = None
    exit_code: Optional[int] = None
    output_artifact_path: Optional[str] = None
    error: Optional[str] = None


class PortfolioComponentRole(BaseModel):
    """Một thành phần cấu thành Portfolio (Sprint 59)."""
    role: str
    candidate_id: str
    bundle_hash: str
    required_mode: str = "LIVE"  # LIVE hoặc SHADOW


class PortfolioBundleManifest(BaseModel):
    """Manifest định danh gói Portfolio bất biến tại Staging (Sprint 59 Task 59.2c)."""
    portfolio_id: str
    portfolio_name: str
    bundle_hash: str
    version: str = "1.0"
    components: Dict[str, PortfolioComponentRole] = Field(
        description="Ánh xạ role -> thông tin component (candidate_id, bundle_hash, required_mode)"
    )
    allocation_rules: Dict[str, Any] = Field(
        default_factory=dict, description="Bộ quy tắc phân bổ tỷ trọng và điều kiện ghép lệnh"
    )
    stake_table: Dict[str, float] = Field(
        default_factory=dict, description="Bảng mức Allocate cơ sở (Match2 HĐ, Top2 VNĐ, Combo2 VNĐ)"
    )
    staged_at: str

    @field_validator("portfolio_id", "portfolio_name")
    @classmethod
    def check_path_traversal(cls, v):
        if v and (".." in v or "/" in v or "\\" in v):
            raise ValueError(f"Tên định danh {v} chứa ký tự điều hướng thư mục (Path traversal)")
        return v

