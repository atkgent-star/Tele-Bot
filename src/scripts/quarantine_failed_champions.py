"""Safe quarantine cleanup for corrupt e2e fixtures and audit-FAIL ML models (W1-05).

Usage:
  .venv/Scripts/python.exe -m src.scripts.quarantine_failed_champions --dry-run
  .venv/Scripts/python.exe -m src.scripts.quarantine_failed_champions --apply
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


def cusum_kill_switch(
    pnl_series: List[float],
    baseline_mean: float = 0.0,
    k_slack: float = 0.5,
    h_threshold: float = 4.0,
) -> Dict[str, Any]:
    """One-sided downward CUSUM kill-switch over settled PnL observations.
    (Kiểm định CUSUM một phía phát hiện chuỗi PnL live suy giảm vượt ngưỡng.)
    """
    if not pnl_series:
        return {
            "triggered": False,
            "cusum_value": 0.0,
            "max_cusum": 0.0,
            "trigger_index": None,
            "h_threshold": float(h_threshold),
            "k_slack": float(k_slack),
            "n_obs": 0,
        }

    vals = [float(x) for x in pnl_series]
    n = len(vals)
    if n >= 2:
        mean_v = sum(vals) / n
        var_v = sum((x - mean_v) ** 2 for x in vals) / (n - 1)
        sigma = math.sqrt(var_v) if var_v > 0.0 else 0.0
    else:
        sigma = 0.0
    scale = sigma if sigma > 1e-9 else 1.0

    s_neg = 0.0
    max_s = 0.0
    trigger_idx = None
    for idx, x in enumerate(vals):
        z_loss = (float(baseline_mean) - x) / scale
        s_neg = max(0.0, s_neg + z_loss - float(k_slack))
        if s_neg > max_s:
            max_s = s_neg
        if s_neg >= float(h_threshold) and trigger_idx is None:
            trigger_idx = idx

    return {
        "triggered": bool(trigger_idx is not None),
        "cusum_value": round(s_neg, 4),
        "max_cusum": round(max_s, 4),
        "trigger_index": trigger_idx,
        "h_threshold": float(h_threshold),
        "k_slack": float(k_slack),
        "n_obs": n,
    }


def compute_z_live(hits: List[int], baseline_rate: float = 0.305) -> float:
    """Compute one-sample binomial z-score for live hit rate vs baseline_rate.
    (Tính z-score nhị thức cho tỷ lệ hit thực tế so với baseline_rate.)
    """
    if not hits:
        return 0.0
    n = len(hits)
    p0 = max(1e-6, min(1.0 - 1e-6, float(baseline_rate)))
    k = sum(1 for h in hits if int(h) > 0)
    p_hat = k / n
    se = math.sqrt(p0 * (1.0 - p0) / n)
    return float((p_hat - p0) / se)


def _load_drift_throttle_params(config_path: Path | str = "config/evolution_engine.yaml") -> Dict[str, Any]:
    defaults = {
        "baseline_hitrate": 0.305,
        "min_live_trades": 30,
        "red_z_live": -2.0,
    }
    p = Path(config_path)
    if p.exists():
        try:
            import yaml
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            dt = data.get("drift_throttle") or {}
            for k in list(defaults.keys()):
                if k in dt and dt[k] is not None:
                    defaults[k] = dt[k]
        except Exception:
            pass
    return defaults


def check_live_cusum_and_suspend(
    champion_dir: Path | str = "models_champion",
    db_path: Path | str = "dinhso.db",
    evo_config_path: Path | str = "config/evolution_engine.yaml",
    apply: bool = True,
) -> Dict[str, Any]:
    """Check live settled signals via CUSUM & z_live; mark breaching champions SUSPENDED in *_activation.json.
    (Kiểm tra tín hiệu đã kết toán qua CUSUM/z_live và đánh dấu SUSPENDED trong *_activation.json.)
    """
    champ_path = Path(champion_dir)
    db_file = Path(db_path)
    params = _load_drift_throttle_params(evo_config_path)
    baseline_rate = float(params["baseline_hitrate"])
    min_trades = int(params["min_live_trades"])
    red_z = float(params["red_z_live"])

    checked: List[Dict[str, Any]] = []
    suspended: List[str] = []

    if not champ_path.exists() or not db_file.exists():
        return {"checked": checked, "suspended": suspended, "applied": apply}

    conn = sqlite3.connect(f"{db_file.resolve().as_uri()}?mode=ro", uri=True)
    try:
        for thr_file in sorted(champ_path.glob("*_threshold.json")):
            if "_audit" in thr_file.name:
                continue
            model_name = thr_file.name.replace("_threshold.json", "")
            if model_name.startswith("PF_"):
                continue
            try:
                thr_data = json.loads(thr_file.read_text(encoding="utf-8"))
                stream_name = str(thr_data.get("stream") or "")
            except Exception:
                stream_name = ""

            query_keys = [model_name] + ([stream_name] if stream_name and stream_name != model_name else [])
            placeholders = ",".join("?" for _ in query_keys)
            rows = conn.execute(
                f"SELECT status, actual_pnl FROM table_model_signals "
                f"WHERE model_name IN ({placeholders}) "
                f"AND status IN ('WIN', 'LOSE', 'LOSS', 'HIT', 'MISS') "
                f"ORDER BY date ASC, id ASC",
                tuple(query_keys),
            ).fetchall()

            if not rows:
                continue

            hits = [1 if str(r[0]).upper() in ("WIN", "HIT") else 0 for r in rows]
            pnl_series = [float(r[1] or 0.0) for r in rows]
            cusum_res = cusum_kill_switch(pnl_series)
            z_live = compute_z_live(hits, baseline_rate=baseline_rate)

            breach_reasons = []
            if len(hits) >= min_trades and z_live <= red_z:
                breach_reasons.append(f"z_live={z_live:.2f}<={red_z:.2f}")
            if len(pnl_series) >= min_trades and cusum_res["triggered"]:
                breach_reasons.append(f"cusum={cusum_res['max_cusum']:.2f}>={cusum_res['h_threshold']:.2f}")

            breached = bool(breach_reasons)
            entry = {
                "candidate_id": model_name,
                "stream": stream_name,
                "n_trades": len(hits),
                "z_live": round(z_live, 4),
                "cusum": cusum_res,
                "breached": breached,
                "reasons": breach_reasons,
            }
            checked.append(entry)

            if breached:
                suspended.append(model_name)
                if apply:
                    act_path = champ_path / f"{model_name}_activation.json"
                    act_data: Dict[str, Any] = {}
                    if act_path.exists():
                        try:
                            act_data = json.loads(act_path.read_text(encoding="utf-8")) or {}
                        except Exception:
                            act_data = {}
                    act_data["candidate_id"] = model_name
                    act_data["active"] = False
                    act_data["status"] = "SUSPENDED"
                    act_data["suspended_reason"] = "; ".join(breach_reasons)
                    act_data["suspended_at"] = datetime.now().isoformat()
                    tmp_act = act_path.with_suffix(".json.tmp")
                    tmp_act.write_text(json.dumps(act_data, indent=2, ensure_ascii=False), encoding="utf-8")
                    os.replace(str(tmp_act), str(act_path))
    finally:
        conn.close()

    return {"checked": checked, "suspended": suspended, "applied": apply}


ROOT = Path(__file__).resolve().parents[2]
CORRUPT_E2E_PREFIX = "MB_m1_match2_e2e_champion"
WEIGHT_EXTS = (".joblib", ".json", ".ubj", ".pkl")


def _collect_sibling_files(champion_dir: Path, model_name: str) -> List[Path]:
    """Return all artifact and sidecar files belonging strictly to model_name."""
    siblings: List[Path] = []
    for entry in champion_dir.iterdir():
        if not entry.is_file():
            continue
        name = entry.name
        if any(name == f"{model_name}{ext}" for ext in WEIGHT_EXTS) or name.startswith(f"{model_name}_"):
            siblings.append(entry)
    return sorted(siblings)


def run_quarantine_cleanup(
    champion_dir: Path | str = "models_champion",
    config_path: Path | str = "config/trade_champions.json",
    apply: bool = False,
) -> Dict[str, Any]:
    """Identify and optionally quarantine corrupt e2e artifacts and FAIL ML champions.
    (Xác định và cách ly file e2e lỗi cùng các ML champion FAIL kiểm toán.)
    """
    champ_path = Path(champion_dir)
    cfg_path = Path(config_path)
    if not champ_path.exists():
        return {"corrupt_targets": [], "fail_targets": [], "moved_files": [], "applied": apply}

    corrupt_targets: List[str] = []
    fail_targets: List[str] = []
    target_reasons: Dict[str, tuple[str, Path]] = {}

    quarantine_root = champ_path / "quarantine"
    corrupt_dir = quarantine_root / "corrupt_e2e_test"

    # 1. Explicitly detect corrupt e2e test artifact or any < 64B weight file with _threshold.json
    e2e_files = [
        p for p in champ_path.iterdir()
        if p.is_file() and (p.stem == CORRUPT_E2E_PREFIX or p.name.startswith(f"{CORRUPT_E2E_PREFIX}_"))
    ]
    if e2e_files:
        corrupt_targets.append(CORRUPT_E2E_PREFIX)
        target_reasons[CORRUPT_E2E_PREFIX] = ("corrupt_e2e_test_artifact", corrupt_dir)

    # 2. Scan ML models having _threshold.json (never touch PF_* portfolio audits)
    for thr_file in sorted(champ_path.glob("*_threshold.json")):
        if "_audit" in thr_file.name:
            continue
        model_name = thr_file.name.replace("_threshold.json", "")
        if model_name == CORRUPT_E2E_PREFIX or model_name.startswith("PF_"):
            continue

        # Check corrupt weights (< 64B across existing weight files)
        weight_files = [champ_path / f"{model_name}{ext}" for ext in WEIGHT_EXTS if (champ_path / f"{model_name}{ext}").exists()]
        if weight_files and all(p.stat().st_size < 64 for p in weight_files):
            corrupt_targets.append(model_name)
            target_reasons[model_name] = ("corrupt_weight_under_64B", corrupt_dir)
            continue

        # Check _audit.json FAIL / production_safe == False
        audit_path = champ_path / f"{model_name}_audit.json"
        if audit_path.exists():
            try:
                audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
                status = str(audit_data.get("status", "")).upper()
                prod_safe = audit_data.get("production_safe")
                if status == "FAIL" or prod_safe is False:
                    fail_targets.append(model_name)
                    target_reasons[model_name] = (f"audit_fail (status={status}, safe={prod_safe})", quarantine_root)
            except Exception:
                fail_targets.append(model_name)
                target_reasons[model_name] = ("malformed_audit_json", quarantine_root)

    planned_moves: List[Dict[str, str]] = []
    for model_name, (reason, dest_dir) in target_reasons.items():
        for src in _collect_sibling_files(champ_path, model_name):
            planned_moves.append({
                "model": model_name,
                "reason": reason,
                "src": str(src),
                "dest": str(dest_dir / src.name),
            })

    moved_files: List[str] = []
    if apply:
        for item in planned_moves:
            src_p = Path(item["src"])
            dest_p = Path(item["dest"])
            dest_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src_p), str(dest_p))
            moved_files.append(item["src"])

        # Atomically update trade_champions.json (remove exact model names & dead stream keys)
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                selected = list(cfg.get("selected_models", []))
                quarantined = list(cfg.get("quarantined", []))
                existing_q = {q.get("model") if isinstance(q, dict) else str(q) for q in quarantined}

                # Remove any exact quarantined model name from selected_models
                selected = [s for s in selected if s not in target_reasons]

                # Also untick a stream key if ALL non-quarantined ML models for that stream are now gone
                remaining_streams = set()
                for thr in champ_path.glob("*_threshold.json"):
                    m_base = thr.name.replace("_threshold.json", "")
                    if m_base.startswith("PF_") or m_base in target_reasons:
                        continue
                    for part_stream in ("m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2", "m4_top2", "a_allocator"):
                        if part_stream in m_base:
                            remaining_streams.add(part_stream)

                final_selected = []
                for s in selected:
                    if s in ("m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2", "m4_top2"):
                        if s in remaining_streams:
                            final_selected.append(s)
                    else:
                        final_selected.append(s)

                now_iso = datetime.now().isoformat()
                for m_name, (reason, _) in target_reasons.items():
                    if m_name not in existing_q:
                        quarantined.append({
                            "model": m_name,
                            "quarantined_at": now_iso,
                            "reason": reason,
                        })
                        existing_q.add(m_name)

                cfg["selected_models"] = final_selected
                cfg["quarantined"] = quarantined
                cfg["_last_updated"] = now_iso
                tmp_cfg = cfg_path.with_suffix(".json.tmp")
                tmp_cfg.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
                os.replace(str(tmp_cfg), str(cfg_path))
            except Exception as err:
                raise RuntimeError(f"Failed to update {cfg_path}: {err}") from err

    return {
        "corrupt_targets": sorted(set(corrupt_targets)),
        "fail_targets": sorted(set(fail_targets)),
        "planned_moves": planned_moves,
        "moved_files": moved_files,
        "applied": apply,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quarantine corrupt e2e artifacts & FAIL champions")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Preview targets without moving files (default)")
    group.add_argument("--apply", action="store_true", help="Move target artifacts into models_champion/quarantine/")
    parser.add_argument("--check-live-cusum", action="store_true", help="Check live settled signals with CUSUM/z_live and mark breaching champions SUSPENDED")
    parser.add_argument("--db-path", default=str(ROOT / "dinhso.db"), help="Path to SQLite database")
    args = parser.parse_args(argv)

    result = run_quarantine_cleanup(
        champion_dir=ROOT / "models_champion",
        config_path=ROOT / "config" / "trade_champions.json",
        apply=bool(args.apply),
    )
    output: Dict[str, Any] = {
        "applied": result["applied"],
        "corrupt_targets": result["corrupt_targets"],
        "fail_targets": result["fail_targets"],
        "file_count": len(result["planned_moves"]),
    }
    if args.check_live_cusum:
        cusum_res = check_live_cusum_and_suspend(
            champion_dir=ROOT / "models_champion",
            db_path=args.db_path,
            evo_config_path=ROOT / "config" / "evolution_engine.yaml",
            apply=not bool(args.dry_run),
        )
        output["live_cusum"] = cusum_res
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
