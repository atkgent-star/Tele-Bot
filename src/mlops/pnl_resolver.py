# -*- coding: utf-8 -*-
"""
Single Source of Truth for resolving Champion & Candidate PnL and Audit Metrics.
Chân lý duy nhất để trích xuất Sandbox PnL và chỉ số Audit cho toàn bộ hệ thống MLOps.

Architecture Standards:
- RULE 1: Song ngữ (VI/EN).
- Zero falsy bug: Dùng `val is not None` thay vì `val or fallback` (tránh nuốt số 0).
- Ưu tiên 1: sandbox_simulated trong *_audit.json (chân lý thực chiến 90 ngày).
- Ưu tiên 2: lab_metrics trong *_audit.json.
- Fallback an toàn: *_threshold.json (sandbox_pnl, audited_pnl, oos_pnl, gate_verification).
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("DinhSo.MLOps.PnLResolver")


def _clean_model_name(model_name: str) -> str:
    """Làm sạch tên model, loại bỏ các đuôi mở rộng file nếu có.
    Clean model name by stripping file extensions.
    """
    clean = os.path.basename(model_name)
    for suffix in ["_threshold.json", "_audit.json", "_oos_audit.jsonl", ".json", ".joblib"]:
        if clean.endswith(suffix):
            clean = clean[:-len(suffix)]
    return clean


def resolve_sandbox_pnl(model_name: str, champion_dir: str = "models_champion") -> Optional[float]:
    """Trích xuất Sandbox PnL (VND) thực tế của model từ file _audit.json hoặc _threshold.json.
    Extract actual Sandbox PnL (VND) from _audit.json or fallback to _threshold.json.

    Returns:
        Optional[float]: PnL in VND, or None if not found. Zero (0.0) is a valid PnL and preserved.
    """
    clean_name = _clean_model_name(model_name)
    audit_path = os.path.join(champion_dir, f"{clean_name}_audit.json")

    # 1. Ưu tiên cao nhất: Đọc từ _audit.json (Nguồn chân lý chuẩn của Viện kiểm sát /ml-audit)
    if os.path.exists(audit_path):
        try:
            with open(audit_path, "r", encoding="utf-8") as fp:
                audit_data = json.load(fp)

            audit_ver = audit_data.get("audit_version")
            # 1a. v2 schema: Đọc trực tiếp từ ledger.total_pnl (P0.1 Data Integrity)
            if audit_ver == "v2":
                ledger = audit_data.get("ledger")
                if isinstance(ledger, dict):
                    pnl = ledger.get("total_pnl")
                    if pnl is not None:
                        return float(pnl)

            # 1b. Thử sandbox_simulated.pnl (chuẩn RealityGapEvaluator)
            sandbox_sim = audit_data.get("sandbox_simulated")
            if isinstance(sandbox_sim, dict):
                pnl = sandbox_sim.get("pnl")
                if pnl is not None:
                    return float(pnl)

            # 1c. Thử audited.pnl (key từ OOS audit)
            audited = audit_data.get("audited")
            if isinstance(audited, dict):
                pnl = audited.get("pnl")
                if pnl is not None:
                    return float(pnl)

            # LƯU Ý BẢO MẬT ĐỊNH LƯỢNG (H-2 / P1 FIX):
            # Tuyệt đối KHÔNG fallback sang lab_metrics.pnl ở đây!
            # Tránh tình trạng Lab PnL giả dạng Sandbox PnL gây so sánh lệch thước đo trong Harvester Clone Gate.
        except Exception as e:
            logger.debug(f"[PnLResolver] Lỗi đọc audit file {audit_path}: {e}")

    # 2. Fallback: Đọc từ _threshold.json
    threshold_path = os.path.join(champion_dir, f"{clean_name}_threshold.json")
    if os.path.exists(threshold_path):
        try:
            with open(threshold_path, "r", encoding="utf-8") as fp:
                th_data = json.load(fp)

            # Kiểm tra tuần tự với `is not None` để không nuốt số 0.0
            pnl = th_data.get("sandbox_pnl")
            if pnl is not None:
                return float(pnl)

            pnl = th_data.get("audited_pnl")
            if pnl is not None:
                return float(pnl)

            pnl = th_data.get("oos_pnl")
            if pnl is not None:
                return float(pnl)

            gv = th_data.get("gate_verification")
            if isinstance(gv, dict):
                vb = gv.get("vault_bootstrap")
                if isinstance(vb, dict):
                    pnl = vb.get("mean_pnl")
                    if pnl is not None:
                        return float(pnl)

                cm = gv.get("cpcv_metrics")
                if isinstance(cm, dict):
                    pnl = cm.get("mean_pnl")
                    if pnl is not None:
                        return float(pnl)

            # Không fallback về 'pnl' thô (Inner-CV trial.value) để tuân thủ nghiêm ngặt H-2:
            # Tránh so sánh lệch thước đo giữa Inner-CV và Sandbox PnL thực chiến
        except Exception as e:
            logger.debug(f"[PnLResolver] Lỗi đọc threshold file {threshold_path}: {e}")

    return None


def resolve_audit_metrics(model_name: str, champion_dir: str = "models_champion") -> Dict[str, Any]:
    """Trích xuất đầy đủ thông tin kiểm toán (Audit Metrics) cho Model.
    Extract full audit metrics for a given model.

    Returns dictionary with standard keys:
    - has_audit: bool
    - status: str (e.g. PASS, FAIL, UNCHECKED)
    - production_safe: bool
    - sandbox_pnl: Optional[float]
    - sandbox_win_rate: Optional[float]
    - sandbox_max_dd: Optional[float]
    - sandbox_trades: Optional[int]
    - lab_pnl: Optional[float]
    - lab_win_rate: Optional[float]
    - max_diff_pct: Optional[float]
    - bug_patterns: List[str]
    - audit_date: Optional[str]
    - raw_audit: Dict[str, Any]
    """
    clean_name = _clean_model_name(model_name)
    audit_path = os.path.join(champion_dir, f"{clean_name}_audit.json")

    default_result: Dict[str, Any] = {
        "has_audit": False,
        "status": "UNCHECKED",
        "production_safe": False,
        "sandbox_pnl": None,
        "sandbox_win_rate": None,
        "sandbox_max_dd": None,
        "sandbox_trades": None,
        "lab_pnl": None,
        "lab_win_rate": None,
        "max_diff_pct": None,
        "bug_patterns": ["Chưa qua kiểm toán độc lập (/ml-audit)"],
        "audit_date": None,
        "raw_audit": {}
    }

    if not os.path.exists(audit_path):
        # Fallback thử lấy sandbox_pnl từ threshold nếu có
        fallback_pnl = resolve_sandbox_pnl(clean_name, champion_dir=champion_dir)
        if fallback_pnl is not None:
            default_result["sandbox_pnl"] = fallback_pnl
        return default_result

    try:
        with open(audit_path, "r", encoding="utf-8") as fp:
            data = json.load(fp)

        status = data.get("status", data.get("verdict", "UNKNOWN"))
        prod_safe = data.get("production_safe", status == "PASS")
        diff_pct = data.get("max_diff_pct")
        if diff_pct is None and isinstance(data.get("diff_pct"), dict):
            diff_pct = data.get("diff_pct", {}).get("pnl")

        sandbox_sim = data.get("sandbox_simulated", {})
        lab = data.get("lab_metrics", {})
        audited_sec = data.get("audited", {})
        ledger_data = data.get("ledger", {})

        audit_ver = data.get("audit_version")
        is_legacy = (audit_ver is None or audit_ver == "v1")
        settlement_ver = data.get("settlement_version", "LEGACY" if is_legacy else "ONCE_PER_DAY")

        # Xác định sandbox_pnl: Ưu tiên ledger.total_pnl nếu là v2
        s_pnl = None
        if audit_ver == "v2" and isinstance(ledger_data, dict) and ledger_data.get("total_pnl") is not None:
            s_pnl = float(ledger_data["total_pnl"])
        elif sandbox_sim.get("pnl") is not None:
            s_pnl = float(sandbox_sim["pnl"])
        elif isinstance(audited_sec, dict) and audited_sec.get("pnl") is not None:
            s_pnl = float(audited_sec["pnl"])

        l_pnl = lab.get("pnl")

        return {
            "has_audit": True,
            "status": status,
            "production_safe": bool(prod_safe),
            "audit_version": audit_ver or "v1",
            "is_legacy_audit": is_legacy,
            "settlement_version": settlement_ver,
            "ledger": ledger_data,
            "sandbox_pnl": float(s_pnl) if s_pnl is not None else None,
            "sandbox_win_rate": float(sandbox_sim["win_rate"]) if sandbox_sim.get("win_rate") is not None else None,
            "sandbox_max_dd": float(sandbox_sim["max_drawdown_vnd"]) if sandbox_sim.get("max_drawdown_vnd") is not None else None,
            "sandbox_trades": int(sandbox_sim["trades"]) if sandbox_sim.get("trades") is not None else None,
            "lab_pnl": float(l_pnl) if l_pnl is not None else None,
            "lab_win_rate": float(lab["win_rate"]) if lab.get("win_rate") is not None else None,
            "max_diff_pct": round(float(diff_pct), 1) if diff_pct is not None else None,
            "bug_patterns": data.get("bug_patterns", []),
            "audit_date": data.get("audit_date"),
            "raw_audit": data
        }
    except Exception as e:
        logger.error(f"[PnLResolver] Lỗi phân tích file audit {audit_path}: {e}")
        return {
            "has_audit": True,
            "status": "ERROR",
            "production_safe": False,
            "sandbox_pnl": None,
            "sandbox_win_rate": None,
            "sandbox_max_dd": None,
            "sandbox_trades": None,
            "lab_pnl": None,
            "lab_win_rate": None,
            "max_diff_pct": None,
            "bug_patterns": [f"Lỗi đọc file audit: {e}"],
            "audit_date": None,
            "raw_audit": {}
        }


def resolve_lab_pnl(model_name: str, champion_dir: str = "models_champion") -> Optional[float]:
    """Trích xuất riêng Lab PnL (từ lab_metrics trong _audit.json).
    Dành riêng cho Lab diagnostics, tuyệt đối không dùng trong Sandbox Clone Gate hay xếp hạng Live.
    """
    clean_name = _clean_model_name(model_name)
    audit_path = os.path.join(champion_dir, f"{clean_name}_audit.json")
    if os.path.exists(audit_path):
        try:
            with open(audit_path, "r", encoding="utf-8") as fp:
                audit_data = json.load(fp)
            lab = audit_data.get("lab_metrics")
            if isinstance(lab, dict):
                pnl = lab.get("pnl")
                if pnl is not None:
                    return float(pnl)
                pnl_kelly = lab.get("pnl_kelly")
                if pnl_kelly is not None:
                    return float(pnl_kelly)
        except Exception as e:
            logger.debug(f"[PnLResolver] Lỗi đọc lab metrics {audit_path}: {e}")
    return None
