# -*- coding: utf-8 -*-
"""
promotion_gate.py — Shared SSoT Promotion Gate & Candidate Resolver (PR2a / AC-04 / AC-06)
===========================================================================================
Mục tiêu:
1. Candidate Resolver:
   - Ngăn chặn hoàn toàn Path Traversal (.., /, \\), Glob injection (*, ?, []), Null bytes.
   - Ngăn chặn prefix collision (cand1 vs cand10) bằng exact matching.
   - Tính toán canonical bundle_hash tuyệt đối KHÔNG bao gồm file _audit.json.
2. Shared Promotion Gate Validator:
   - Thẩm định 13 rào cản kiểm định (Missing audit, Mismatch, Version v2, Settlement, Units,
     Quarantine, Weights, PnL > 0, Stale > 60d, Non-finite, Safe status).
   - Trả về PromotionVerdict typed theo contract.
"""

import os
import re
import json
import math
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Set, Union

from src.mlops.pipeline_contracts import (
    ReasonCode,
    PromotionState,
    CandidateBundleManifest,
    PromotionVerdict,
    AuditEvidence,
)
from src.mlops.model_synthesizer import is_policy_gene_candidate
from src.data.prize_contract import settlement_version_for_stream


class CandidateResolutionError(ValueError):
    """Ném ra khi candidate_id không hợp lệ hoặc không thể phân giải an toàn."""
    pass


def _compute_sha256(file_path: str) -> str:
    """Tính toán mã băm sha256 của file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def resolve_candidate_bundle(staging_dir: str, candidate_id: str) -> CandidateBundleManifest:
    """
    Phân giải gói ứng viên (Candidate Bundle) trong staging_dir một cách nghiêm ngặt.
    
    Quy tắc an toàn:
    - Bắt buộc kiểm tra Path Traversal và Glob injection.
    - So khớp chính xác file stem, cấm prefix globbing cand1* làm lẫn cand10.
    - File _audit.json KHÔNG bao giờ được đưa vào bundle_hash.
    """
    if not candidate_id or not isinstance(candidate_id, str):
        raise CandidateResolutionError("candidate_id phải là chuỗi không rỗng")

    # Kiểm tra path traversal và ký tự điều hướng / ký tự đặc biệt
    if ".." in candidate_id or "/" in candidate_id or "\\" in candidate_id or "\x00" in candidate_id:
        raise CandidateResolutionError(f"Path traversal detected trong candidate_id: '{candidate_id}'")

    if any(c in candidate_id for c in ("*", "?", "[", "]")):
        raise CandidateResolutionError(f"Glob metacharacter detected trong candidate_id: '{candidate_id}'")

    if not re.match(r"^[a-zA-Z0-9_-]+$", candidate_id):
        raise CandidateResolutionError(f"candidate_id chứa ký tự không hợp lệ: '{candidate_id}'")

    if not os.path.exists(staging_dir):
        raise CandidateResolutionError(f"Thư mục staging không tồn tại: {staging_dir}")

    # Threshold file là bắt buộc
    thr_filename = f"{candidate_id}_threshold.json"
    thr_path = os.path.join(staging_dir, thr_filename)
    if not os.path.isfile(thr_path):
        raise CandidateResolutionError(f"Không tìm thấy threshold file cho candidate '{candidate_id}' tại {thr_path}")

    # Đọc threshold metadata
    try:
        with open(thr_path, "r", encoding="utf-8") as f:
            thr_data = json.load(f)
    except Exception as e:
        raise CandidateResolutionError(f"Không thể đọc threshold file {thr_filename}: {e}")

    region = thr_data.get("region", "MB")
    stream = thr_data.get("stream", "match2")

    # Liệt kê chính xác các file thuộc về candidate (Loại trừ _audit.json và .tmp)
    allowed_exact_names = {
        thr_filename,
        f"{candidate_id}.json",
        f"{candidate_id}.joblib",
        f"{candidate_id}.pkl",
        f"{candidate_id}_gene.json",
        f"{candidate_id}_oos_audit.jsonl",
    }

    activation_filename = f"{candidate_id}_activation.json"
    audit_filename = f"{candidate_id}_audit.json"
    files_map: Dict[str, str] = {}
    for fname in os.listdir(staging_dir):
        if fname == audit_filename or fname == activation_filename or fname.endswith(".tmp") or fname.startswith(".") or fname.endswith("_activation.json"):
            continue
        # Khớp chính xác danh sách hoặc stem tiền tố đúng dạng {candidate_id}_*
        if (fname in allowed_exact_names or fname.startswith(f"{candidate_id}_")) and fname != audit_filename and not fname.endswith("_activation.json"):
            fpath = os.path.join(staging_dir, fname)
            if os.path.isfile(fpath):
                files_map[fname] = _compute_sha256(fpath)

    if not files_map:
        raise CandidateResolutionError(f"Không tìm thấy file nào cho candidate '{candidate_id}'")

    # Tính toán canonical bundle_hash từ tên file và sha256 sắp xếp theo alphabet
    bundle_str = ";".join(f"{k}:{v}" for k, v in sorted(files_map.items()))
    bundle_hash = hashlib.sha256(bundle_str.encode("utf-8")).hexdigest()

    # Tìm weights file nếu có
    weights_file = None
    for w_ext in (".json", ".joblib", ".pkl"):
        w_candidate = f"{candidate_id}{w_ext}"
        if w_candidate in files_map:
            weights_file = w_candidate
            break

    gene_file = f"{candidate_id}_gene.json" if f"{candidate_id}_gene.json" in files_map else None

    return CandidateBundleManifest(
        candidate_id=candidate_id,
        stream=stream,
        region=region,
        bundle_hash=bundle_hash,
        files=files_map,
        weights_file=weights_file,
        threshold_file=thr_filename,
        gene_file=gene_file,
        staged_at=datetime.now().isoformat(),
    )


def _load_evolution_gate_settings() -> Dict[str, Any]:
    """Load promotion_gate & legacy_grandfathered_models from config/evolution_engine.yaml.
    (Đọc cấu hình promotion_gate và danh sách legacy_grandfathered_models từ evolution_engine.yaml.)
    """
    defaults: Dict[str, Any] = {
        "min_roi_lcb": 0.0,
        "max_p_perm": 0.05,
        "min_active_days": 60,
        "require_recent_regime_positive": True,
        "require_promotion_evidence": False,
        "evidence_required_streams": ["m1_", "m2_", "m3_"],
        "legacy_grandfathered_models": [],
    }
    cfg_path = os.path.join("config", "evolution_engine.yaml")
    if not os.path.exists(cfg_path):
        cfg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config", "evolution_engine.yaml")
    if os.path.exists(cfg_path):
        try:
            import yaml
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            pg = data.get("promotion_gate") or {}
            for k in (
                "min_roi_lcb",
                "max_p_perm",
                "min_active_days",
                "require_recent_regime_positive",
                "require_promotion_evidence",
                "evidence_required_streams",
            ):
                if k in pg and pg[k] is not None:
                    defaults[k] = pg[k]
            pe = data.get("portfolio_execution") or {}
            legacy = pe.get("legacy_grandfathered_models") or []
            defaults["legacy_grandfathered_models"] = [str(m) for m in legacy if m]
        except Exception:
            pass
    return defaults


def _resolve_threshold_data(
    cand_id: str,
    threshold_data: Optional[Dict[str, Any]] = None,
    policy: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Resolve candidate threshold metadata from argument, policy, staging, or champion dir.
    (Đọc metadata threshold của ứng viên từ tham số, policy hoặc thư mục staging/champion.)
    """
    if isinstance(threshold_data, dict):
        return threshold_data
    if isinstance(policy, dict) and isinstance(policy.get("threshold_data"), dict):
        return policy["threshold_data"]
    search_dirs: List[str] = []
    if isinstance(policy, dict) and policy.get("staging_dir"):
        search_dirs.append(str(policy["staging_dir"]))
    search_dirs.extend(["models_staging", "models_champion"])
    for base_dir in search_dirs:
        thr_path = os.path.join(base_dir, f"{cand_id}_threshold.json")
        if os.path.isfile(thr_path):
            try:
                with open(thr_path, "r", encoding="utf-8") as f:
                    return json.load(f) or {}
            except Exception:
                pass
    return {}


class PromotionGate:
    """
    Rào cản kiểm định thăng hạng dùng chung (Shared Promotion Gate Validator).
    Áp dụng nhất quán cho cả Autonomous Pipeline, Manual API, Cloud Train Callback.
    """

    @classmethod
    def validate(
        cls,
        manifest: CandidateBundleManifest,
        audit: Optional[Union[Dict[str, Any], AuditEvidence]],
        policy: Optional[Dict[str, Any]] = None,
        quarantine: Optional[Union[Set[str], List[str]]] = None,
        now: Optional[datetime] = None,
        threshold_data: Optional[Dict[str, Any]] = None,
    ) -> PromotionVerdict:
        """
        Thẩm định điều kiện thăng hạng của candidate.
        Trả về PromotionVerdict với eligible=True chỉ khi đáp ứng 100% tiêu chí Live Gate.
        """
        cand_id = manifest.candidate_id
        policy = policy or {}
        quarantine_set = set(quarantine or [])
        curr_time = now or datetime.now()

        def _verdict(eligible: bool, status: str, reasons: List[str], a_hash: Optional[str] = None) -> PromotionVerdict:
            return PromotionVerdict(
                candidate_id=cand_id,
                eligible=eligible,
                status=status,
                reason_codes=reasons,
                audit_hash=a_hash,
                bundle_hash=manifest.bundle_hash,
                evaluated_at=curr_time.isoformat(),
            )

        # 1. Missing audit check
        if audit is None:
            return _verdict(False, "BLOCKED", [ReasonCode.MISSING_AUDIT])

        audit_dict = audit.model_dump() if isinstance(audit, AuditEvidence) else dict(audit)
        audit_hash = audit_dict.get("bundle_hash")

        # 2. Candidate mismatch
        if audit_dict.get("candidate_id") != cand_id:
            return _verdict(False, "BLOCKED", [ReasonCode.CANDIDATE_MISMATCH], a_hash=audit_hash)

        # 3. Bundle hash mismatch (Fail-closed: audit bắt buộc phải có bundle_hash và phải khớp)
        if not audit_hash or audit_hash != manifest.bundle_hash:
            return _verdict(False, "BLOCKED", [ReasonCode.HASH_MISMATCH], a_hash=audit_hash)

        # 4. Audit version check
        if audit_dict.get("audit_version") != "v2":
            return _verdict(False, "BLOCKED", [ReasonCode.AUDIT_VERSION_MISMATCH], a_hash=audit_hash)

        # 5. Settlement version check (F1-04a: stream-specific SSoT)
        stream_hint = getattr(manifest, "stream", "") or cand_id
        expected_settlement = settlement_version_for_stream(stream_hint)
        if audit_dict.get("settlement_version") != expected_settlement:
            return _verdict(False, "BLOCKED", [ReasonCode.SETTLEMENT_MISMATCH], a_hash=audit_hash)

        # 6. Units check
        if audit_dict.get("units", "VND").upper() != "VND":
            return _verdict(False, "BLOCKED", [ReasonCode.UNITS_MISMATCH], a_hash=audit_hash)

        # 7. Quarantine check
        if cand_id in quarantine_set:
            return _verdict(False, "BLOCKED", [ReasonCode.QUARANTINED], a_hash=audit_hash)

        # 8. Missing weights check
        if not is_policy_gene_candidate(cand_id) and not manifest.weights_file:
            return _verdict(False, "BLOCKED", [ReasonCode.MISSING_WEIGHTS], a_hash=audit_hash)

        # 9. Non-finite check trên các chỉ số tài chính
        metric_fields = ("net_pnl", "win_rate", "max_drawdown", "required_capital", "turnover", "turnover_roi", "capital_roe")
        for fld in metric_fields:
            val = audit_dict.get(fld)
            if val is not None:
                try:
                    fval = float(val)
                    if not math.isfinite(fval):
                        return _verdict(False, "BLOCKED", [ReasonCode.NON_FINITE_METRICS], a_hash=audit_hash)
                except (ValueError, TypeError):
                    return _verdict(False, "BLOCKED", [ReasonCode.NON_FINITE_METRICS], a_hash=audit_hash)

        # 10. Negative or zero PnL check
        net_pnl_val = audit_dict.get("net_pnl")
        if net_pnl_val is None:
            net_pnl_val = audit_dict.get("sandbox_simulated", {}).get("pnl")
        if net_pnl_val is None:
            net_pnl_val = audit_dict.get("audited", {}).get("pnl")
        if net_pnl_val is None:
            net_pnl_val = audit_dict.get("total_pnl")
        if net_pnl_val is None:
            net_pnl_val = audit_dict.get("pnl", 0.0)

        try:
            if float(net_pnl_val) <= 0:
                return _verdict(False, "BLOCKED", [ReasonCode.NEGATIVE_OR_ZERO_PNL], a_hash=audit_hash)
        except (ValueError, TypeError):
            return _verdict(False, "BLOCKED", [ReasonCode.NEGATIVE_OR_ZERO_PNL], a_hash=audit_hash)

        # 11. Stale audit check (> max_age_days) & Date Provenance (Fail-closed: bắt buộc phải có ngày hợp lệ)
        max_age_days = policy.get("max_age_days", 60)
        as_of_str = audit_dict.get("as_of") or audit_dict.get("evaluated_at") or audit_dict.get("audit_date")
        if not as_of_str:
            return _verdict(False, "BLOCKED", [ReasonCode.STALE_AUDIT], a_hash=audit_hash)
        try:
            as_of_dt = datetime.strptime(str(as_of_str)[:10], "%Y-%m-%d")
            if curr_time - as_of_dt > timedelta(days=max_age_days):
                return _verdict(False, "BLOCKED", [ReasonCode.STALE_AUDIT], a_hash=audit_hash)
        except Exception:
            return _verdict(False, "BLOCKED", [ReasonCode.STALE_AUDIT], a_hash=audit_hash)

        # 12. Status & production_safe check
        status_val = audit_dict.get("status", audit_dict.get("overall_status"))
        is_safe = bool(audit_dict.get("production_safe", False))
        if status_val != "PASS" or not is_safe:
            return _verdict(False, "BLOCKED", [ReasonCode.MALFORMED_AUDIT], a_hash=audit_hash)

        # 13. Selection-Bias Promotion Evidence & Legacy Grandfathering (AC-RC-027, AC-RC-035)
        gate_settings = _load_evolution_gate_settings()
        resolved_thr = _resolve_threshold_data(cand_id, threshold_data=threshold_data, policy=policy)
        legacy_set = set(gate_settings.get("legacy_grandfathered_models", [])) | set(
            policy.get("legacy_grandfathered_models", [])
        )
        is_legacy = bool(resolved_thr.get("legacy_grandfathered", False)) or (cand_id in legacy_set)

        if not is_legacy:
            ev = audit_dict.get("promotion_evidence") or resolved_thr.get("promotion_evidence")
            if "require_promotion_evidence" in policy:
                require_ev = bool(policy["require_promotion_evidence"])
            else:
                stream_hint_lower = f"{cand_id} {audit_dict.get('stream', resolved_thr.get('stream', ''))}".lower()
                req_streams = [
                    str(s).lower()
                    for s in (
                        policy.get("evidence_required_streams")
                        or gate_settings.get("evidence_required_streams")
                        or ["m1_", "m2_", "m3_"]
                    )
                ]
                stream_requires_ev = any(tok in stream_hint_lower for tok in req_streams)
                is_wfo_v27_candidate = bool(
                    resolved_thr.get("wfo_certified") is True
                    or str(resolved_thr.get("feature_schema_version", "")).startswith("v2.7")
                    or str(audit_dict.get("feature_schema_version", "")).startswith("v2.7")
                )
                require_ev = bool(gate_settings.get("require_promotion_evidence", False)) and stream_requires_ev and is_wfo_v27_candidate
            if ev is None:
                if require_ev:
                    return _verdict(False, "BLOCKED", [ReasonCode.BENCHMARK_UNDERPERFORM], a_hash=audit_hash)
            elif not isinstance(ev, dict):
                return _verdict(False, "BLOCKED", [ReasonCode.MALFORMED_AUDIT], a_hash=audit_hash)
            else:
                min_roi_lcb = float(policy.get("min_roi_lcb", gate_settings.get("min_roi_lcb", 0.0)))
                max_p_perm = float(policy.get("max_p_perm", gate_settings.get("max_p_perm", 0.05)))
                roi_lcb = ev.get("roi_lcb")
                p_perm = ev.get("p_perm")
                vault_power = ev.get("vault_power")

                try:
                    if roi_lcb is None or not math.isfinite(float(roi_lcb)) or float(roi_lcb) <= min_roi_lcb:
                        return _verdict(False, "BLOCKED", [ReasonCode.BENCHMARK_UNDERPERFORM], a_hash=audit_hash)
                    if p_perm is None or not math.isfinite(float(p_perm)) or float(p_perm) >= max_p_perm:
                        return _verdict(False, "BLOCKED", [ReasonCode.BENCHMARK_UNDERPERFORM], a_hash=audit_hash)
                except (ValueError, TypeError):
                    return _verdict(False, "BLOCKED", [ReasonCode.NON_FINITE_METRICS], a_hash=audit_hash)

                if vault_power is None:
                    return _verdict(False, "BLOCKED", [ReasonCode.INSUFFICIENT_SAMPLE_DAYS], a_hash=audit_hash)
                if isinstance(vault_power, bool):
                    if not vault_power:
                        return _verdict(False, "BLOCKED", [ReasonCode.INSUFFICIENT_SAMPLE_DAYS], a_hash=audit_hash)
                elif isinstance(vault_power, dict):
                    if (
                        vault_power.get("passed") is False
                        or vault_power.get("adequate") is False
                        or vault_power.get("sufficient") is False
                    ):
                        return _verdict(False, "BLOCKED", [ReasonCode.INSUFFICIENT_SAMPLE_DAYS], a_hash=audit_hash)
                else:
                    try:
                        vp_val = float(vault_power)
                        min_vp = float(policy.get("min_vault_power", 0.0))
                        if not math.isfinite(vp_val) or vp_val <= min_vp:
                            return _verdict(False, "BLOCKED", [ReasonCode.INSUFFICIENT_SAMPLE_DAYS], a_hash=audit_hash)
                    except (ValueError, TypeError):
                        return _verdict(False, "BLOCKED", [ReasonCode.NON_FINITE_METRICS], a_hash=audit_hash)

                require_recent = bool(
                    policy.get(
                        "require_recent_regime_positive",
                        gate_settings.get("require_recent_regime_positive", True),
                    )
                )
                recent_roi = ev.get("recent_regime_roi", ev.get("roi_offline_recent"))
                if require_recent and recent_roi is not None:
                    try:
                        if not math.isfinite(float(recent_roi)) or float(recent_roi) <= 0.0:
                            return _verdict(False, "BLOCKED", [ReasonCode.BENCHMARK_UNDERPERFORM], a_hash=audit_hash)
                    except (ValueError, TypeError):
                        return _verdict(False, "BLOCKED", [ReasonCode.NON_FINITE_METRICS], a_hash=audit_hash)

        # Toàn bộ tiêu chí thỏa mãn
        return _verdict(True, "ELIGIBLE", [ReasonCode.SUCCESS], a_hash=audit_hash)
