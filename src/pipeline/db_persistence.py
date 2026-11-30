import os
import sys
import io
import json
import logging
import glob as _glob
import numpy as np
from src.data.database import SessionLocal, ModelSignal

logger = logging.getLogger(__name__)

# Windows cp1252 Safe UTF-8 Handling
os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def _extract_n_combos_target(th_data: dict, model_name: str):
    """
    Trích xuất số vé combo mục tiêu (n_combos_target) từ _threshold.json.
    Hỗ trợ cả schema mới (Sprint 54+) và fallback cho schema cũ (pre-Sprint 54).
    """
    is_combo = "combo" in model_name.lower() or "cb" in model_name.lower()
    if not is_combo:
        return None

    k_combo = 3 if ("combo3" in model_name.lower() or "cb3" in model_name.lower()) else 2

    # 1. Kiểm tra field n_combos_target trực tiếp ở root (Sprint 54+) hoặc top_k
    n_target = th_data.get("n_combos_target")
    if n_target is None:
        n_target = th_data.get("top_k")
    if n_target is not None:
        try:
            return int(n_target)
        except (ValueError, TypeError):
            pass

    # 2. Kiểm tra trong gene / best_gene
    gene = th_data.get("gene") or th_data.get("best_gene") or {}
    if isinstance(gene, dict):
        if "n_combos_target" in gene:
            try:
                return int(gene["n_combos_target"])
            except (ValueError, TypeError):
                pass
        if "top_k" in gene:
            try:
                return int(gene["top_k"])
            except (ValueError, TypeError):
                pass
        gene_thr = gene.get("thr_pct")
        if gene_thr is not None:
            try:
                gene_thr_f = float(gene_thr)
                # Case 2a: gene.thr_pct <= 20 -> NEW schema (chính là số vé combo 1..15)
                if 0 < gene_thr_f <= 20:
                    return int(round(gene_thr_f))
                # Case 2b: gene.thr_pct > 20 -> OLD schema (phân vị 0..99)
                elif gene_thr_f > 20:
                    import math
                    n_nums = max(k_combo, int(round(100.0 - gene_thr_f)))
                    return math.comb(n_nums, k_combo)
            except (ValueError, TypeError):
                pass

    # 3. Fallback theo root thr_pct / threshold_pct
    root_thr = th_data.get("thr_pct")
    if root_thr is not None:
        try:
            rf = float(root_thr)
            if 0 < rf <= 20:
                return int(round(rf))
            elif rf > 20:
                import math
                n_nums = max(k_combo, int(round(100.0 - rf)))
                return math.comb(n_nums, k_combo)
        except (ValueError, TypeError):
            pass

    # 4. Safe default
    return 3 if k_combo == 2 else 1


_VERIFICATION_THRESHOLD_OVERRIDES = {}


def set_verification_threshold_override(stream: str, threshold_dict: dict):
    """Thiết lập override threshold phục vụ kiểm định candidate verification."""
    _VERIFICATION_THRESHOLD_OVERRIDES[stream] = threshold_dict


def clear_verification_threshold_overrides():
    """Xóa toàn bộ threshold override sau khi kiểm định xong."""
    _VERIFICATION_THRESHOLD_OVERRIDES.clear()


def _get_active_champion_threshold(model_name: str) -> tuple:
    """
    Đọc thr_pct, p_abs_threshold, kelly_fraction, n_combos_target từ _threshold.json của champion đang active (PnL cao nhất).
    
    Returns:
        tuple: (thr_pct, p_abs_threshold, kelly_fraction, n_combos_target)
    """
    if model_name in _VERIFICATION_THRESHOLD_OVERRIDES:
        th = _VERIFICATION_THRESHOLD_OVERRIDES[model_name]
        return (
            float(th.get("thr_pct", 97.0)),
            float(th.get("p_abs", 0.0)),
            float(th.get("kelly_fraction", 0.01)),
            th.get("n_combos_target")
        )

    from pathlib import Path
    from src.mlops.model_registry import ModelRegistry

    module_name = "m3" if "m3_" in model_name else ("m2" if "m2_" in model_name else ("m4" if "m4_" in model_name else "m1"))
    stream_name = model_name.replace(f"{module_name}_", "")
    try:
        reg = ModelRegistry()
        active_model_path = reg.get_best_model_path(module_name, stream_name)
    except Exception:
        active_model_path = None

    if active_model_path:
        logger.debug(f"[THRESHOLD-SSoT] Resolved active champion for '{model_name}': {active_model_path}")
        m_path = Path(active_model_path)
        best_file = str(m_path.with_name(f"{m_path.stem}_threshold.json"))
        files = [best_file] if os.path.exists(best_file) else []
    else:
        files = []

    if not files:
        files = _glob.glob(f"models_champion/*{model_name}*_threshold.json")

    if not files:
        files = _glob.glob(f"models_champion/*{module_name}*{stream_name}*win*_threshold.json")

    if not files:
        # Fallback fail-safe: vẫn tôn trọng CIO_P_ABS_* env override nếu có (REC-29 / GeneSniper)
        try:
            from src.pipeline.model_inference import resolve_p_abs
            fb_p, _ = resolve_p_abs(model_name)
            fb_p_val = float(fb_p) if (0.0 < float(fb_p) <= 1.0) else 0.0
        except Exception:
            fb_p_val = 0.0
        print(f"  [WARN][threshold] [THRESHOLD-SSoT] Không tìm thấy _threshold.json cho '{model_name}', dùng fallback (p_abs={fb_p_val:.4f})")
        return (97, fb_p_val, 0.01, None)

    # Tra cứu Sandbox PnL từ holdout_results.json
    holdout_map = {}
    holdout_path = "cache/holdout_results.json"
    if os.path.exists(holdout_path):
        try:
            with open(holdout_path, "r", encoding="utf-8") as hf:
                hdata = json.load(hf)
            for c in hdata.get("champions", []):
                pnl = None
                for k in ("net_pnl", "pnl", "oos_pnl"):
                    val = c.get(k)
                    if val is not None:
                        try:
                            pnl = float(val)
                            break
                        except (ValueError, TypeError):
                            continue
                if pnl is None:
                    pnl = 0.0
                c_name = c.get("name", "")
                if c_name:
                    holdout_map[c_name] = pnl
        except Exception:
            pass

    def _read_champ_score(path: str) -> float:
        base_name = os.path.basename(path).replace("_threshold.json", "")
        # Ưu tiên 1: holdout_results.json
        if base_name in holdout_map:
            return holdout_map[base_name]
        # Ưu tiên 2: _audit.json
        audit_file = path.replace("_threshold.json", "_audit.json")
        if os.path.exists(audit_file):
            try:
                with open(audit_file, "r", encoding="utf-8") as af:
                    adata = json.load(af)
                s_sim = adata.get("sandbox_simulated", {})
                spnl = s_sim.get("pnl") if isinstance(s_sim, dict) else None
                if spnl is None:
                    spnl = adata.get("audited", {}).get("pnl", None)
                if spnl is None:
                    spnl = adata.get("lab_metrics", {}).get("pnl", None)
                if spnl is not None:
                    return float(spnl)
            except Exception:
                pass
        # Fallback: đọc từ threshold.json
        try:
            with open(path, "r", encoding="utf-8") as fp:
                d = json.load(fp)
            gene = d.get("gene", {})
            if not gene or not isinstance(gene, dict):
                return -999_999_999.0
            pnl_val = d.get("sandbox_pnl", d.get("audited_pnl", d.get("pnl", 0.0)))
            if pnl_val is None:
                pnl_val = 0.0
            pnl_float = float(pnl_val)
            if 0 < abs(pnl_float) < 100_000:
                pnl_float *= 1000.0
            return pnl_float
        except Exception:
            return -999_999_999.0

    best_file = max(files, key=_read_champ_score)

    try:
        with open(best_file, "r", encoding="utf-8") as f:
            th_data = json.load(f)
        # BUG-FIX 62-C1: Ưu tiên đúng thứ tự — best_gene.thr_pct / gene.thr_pct (Champion) PHẢI thắng root-level threshold_pct
        _gene = th_data.get("best_gene") or th_data.get("gene") or {}
        if not isinstance(_gene, dict):
            _gene = {}
        raw_thr_pct = (
            _gene.get("thr_pct")           # 1st priority: Champion gene thr_pct
            or th_data.get("thr_pct")      # 2nd priority: root thr_pct
            or th_data.get("threshold_pct")# 3rd priority: legacy root key
            or 97                          # Fallback default
        )
        from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
        thr_pct = int(round(resolve_effective_thr_pct(raw_thr_pct, model_name)))
        
        # Sanity Guard (Bảo vệ an toàn vốn cho Combo Stream):
        # thr_pct cho combo stream là phân vị (0..100). Nếu thr_pct < 80 nghĩa là Allocate > 20 số (> 190 cặp/ngày),
        # cực kỳ nguy hiểm. Tự động fallback về 95% (top 5 số = 10 cặp/ngày).
        is_combo_stream = "combo" in model_name.lower() or "cb" in model_name.lower()
        if is_combo_stream and thr_pct < 80:
            print(
                f"  [SANITY-GUARD] {model_name}: thr_pct={thr_pct}% bất thường cho combo stream "
                f"(< 80%). Tự động fallback về 95% (top 5 số) để bảo vệ an toàn vốn."
            )
            thr_pct = 95
        raw_p_abs = float(th_data.get("p_abs_oos_p10", th_data.get("p_abs_threshold", th_data.get("p_abs", 0.0))))
        p_abs = raw_p_abs if (0.0 < raw_p_abs <= 1.0) else 0.0
        pnl_val = float(th_data.get("holdout_pnl", th_data.get("pnl", th_data.get("oos_pnl", 0.0))))
        kelly = float(th_data.get("best_gene", {}).get("kelly_fraction", th_data.get("kelly_fraction", 0.01)))
        
        # Sử dụng resolve_p_abs để đồng bộ ưu tiên 4 tầng (CIO Advisor Cache luôn ưu tiên cao nhất)
        from src.pipeline.model_inference import resolve_p_abs
        p_abs_resolved, p_abs_src = resolve_p_abs(model_name, best_file)
        if 0.0 < p_abs_resolved <= 1.0:
            p_abs = p_abs_resolved

        n_combos_target = _extract_n_combos_target(th_data, model_name)

        metric_out = pnl_val if ("holdout_pnl" in th_data) else kelly
        print(
            f"  [GENE_THRESHOLD] [THRESHOLD-SSoT] {model_name}: thr_pct={thr_pct}% "
            f"| p_abs={p_abs:.4f} | pnl={pnl_val:.1f} | kelly={kelly:.4f} "
            f"| n_combos_target={n_combos_target} "
            f"| file={os.path.basename(best_file)}"
        )
        return (thr_pct, p_abs, metric_out, n_combos_target)
    except Exception as e:
        print(f"  [WARN][threshold] Lỗi đọc {best_file}: {e}, dùng fallback (thr=97, p_abs=0.0, kelly=0.01, n_combos=None)")
        return (97, 0.0, 0.01, None)


def _get_active_champion_gate_meta(model_name: str) -> dict:
    """Resolve active champion gate_mode & rolling_gate config from threshold metadata (Sprint 63)."""
    if model_name in _VERIFICATION_THRESHOLD_OVERRIDES:
        ov = _VERIFICATION_THRESHOLD_OVERRIDES[model_name]
        return {
            "gate_mode": str(ov.get("gate_mode") or "").strip().lower(),
            "rolling_gate": dict(ov.get("rolling_gate") or {}),
        }
    from pathlib import Path
    from src.mlops.model_registry import ModelRegistry

    module_name = "m3" if "m3_" in model_name else ("m2" if "m2_" in model_name else ("m4" if "m4_" in model_name else "m1"))
    stream_name = model_name.replace(f"{module_name}_", "")
    th_file = None
    try:
        active_p = ModelRegistry().get_best_model_path(module_name, stream_name)
        if active_p:
            p = Path(active_p)
            cand = p.with_name(f"{p.stem}_threshold.json")
            if cand.exists():
                th_file = str(cand)
    except Exception:
        th_file = None
    if not th_file:
        cands = _glob.glob(f"models_champion/*{model_name}*_threshold.json") or _glob.glob(f"models_champion/*{module_name}*{stream_name}*win*_threshold.json")
        if cands:
            th_file = sorted(cands)[-1]
    if th_file and os.path.exists(th_file):
        try:
            with open(th_file, "r", encoding="utf-8") as fp:
                d = json.load(fp)
            bg = d.get("best_gene") if isinstance(d.get("best_gene"), dict) else {}
            return {
                "gate_mode": str(d.get("gate_mode") or bg.get("gate_mode") or "").strip().lower(),
                "rolling_gate": dict(d.get("rolling_gate") or {}),
            }
        except Exception:
            pass
    return {"gate_mode": "", "rolling_gate": {}}


def _detect_flat_probas(probas_vals: list, model_name: str) -> bool:
    """
    Phát hiện khi probas bị phẳng hoàn toàn (variance ≈ 0).
    Đây là dấu hiệu HierarchicalWrapper bị lỗi fallback hoặc model predict constant.
    
    Returns:
        True nếu probas bị phẳng → cần cảnh báo.
    """
    numeric_vals = [
        float(v)
        for v in probas_vals
        if isinstance(v, (int, float, np.number)) and not isinstance(v, bool)
    ]
    if len(numeric_vals) < 2:
        return False
    variance = float(np.var(numeric_vals))
    if variance < 1e-8:
        print(
            f"  [⚠️ FLAT_PROBA][{model_name}] Tất cả {len(numeric_vals)} probas xấp xỉ bằng nhau "
            f"(variance={variance:.2e}, mean={np.mean(numeric_vals):.4f}). "
            f"Model có thể đang bị fallback về macro_model. "
            f"Kiểm tra HierarchicalWrapper.set_predict_context()!"
        )
        return True
    return False


def build_signal_rows(proba_dict=None, m3_allocation=None, infer_date=None, skip_models=None, **kwargs) -> list:
    """
    Pure builder: Sinh danh sách dictionary đại diện cho các dòng ModelSignal mà KHÔNG truy cập Database.
    Mỗi phần tử:
    {
        "date": infer_date,
        "region": "MB",
        "model_name": str,
        "predicted_numbers": str (JSON list),
        "confidence_score": float,
        "status": str ("PENDING" | "NO_TRADE" | "WAITING"),
        "tag": str
    }
    """
    rows = []
    if proba_dict is None:
        proba_dict = {}
    if infer_date is None:
        from datetime import datetime
        infer_date = datetime.now().strftime("%Y-%m-%d")

    for model_name, probas in proba_dict.items():
        if model_name.startswith("_") or model_name in {"is_no_trade", "reason", "orders", "targets", "stance"}:
            continue
        if skip_models and model_name in skip_models:
            continue

        # --- XỬ LÝ CHUYÊN BIỆT CHO A_ALLOCATOR 2.0 (SWARM COMMANDER) ---
        if model_name == "a_allocator":
            if proba_dict.get("is_no_trade"):
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": "a_allocator",
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": 0.0,
                    "status": "NO_TRADE",
                    "tag": "[A_ALLOCATOR 2.0 - NO_TRADE]",
                })
                continue

            allocator_cache_file = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")
            alloc_data = None
            if os.path.exists(allocator_cache_file):
                try:
                    with open(allocator_cache_file, "r", encoding="utf-8") as _af:
                        alloc_data = json.load(_af)
                except Exception as _e:
                    logger.warning(f"Lỗi đọc cache A_Allocator: {_e}")

            cache_date = alloc_data.get("date") if isinstance(alloc_data, dict) else None
            if cache_date and infer_date and str(cache_date) != str(infer_date):
                logger.warning(
                    f"🛑 [A_ALLOCATOR] Cache A_Allocator lệch ngày ({cache_date} != {infer_date}) -> Chặn dùng cache cũ (NO_TRADE)."
                )
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": "a_allocator",
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": 0.0,
                    "status": "NO_TRADE",
                    "tag": "[A_ALLOCATOR 2.0 - STALE_CACHE_BLOCKED]",
                })
                continue

            if isinstance(alloc_data, dict) and str((alloc_data.get("stance") or {}).get("mode", "")).upper() == "NO_TRADE":
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": "a_allocator",
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": 0.0,
                    "status": "NO_TRADE",
                    "tag": "[A_ALLOCATOR 2.0 - NO_TRADE]",
                })
                continue

            if alloc_data and alloc_data.get("success"):
                stance = alloc_data.get("stance", {})
                mode_label = stance.get("mode", "BALANCED")
                exposure = float(stance.get("effective_exposure_fraction", 0.15))
                targets = alloc_data.get("targets", {})

                orders_display = []
                for t_name in ["top2", "match2", "cb2", "cb3", "cb4", "top3"]:
                    t_info = targets.get(t_name, {})
                    orders = t_info.get("orders", [])
                    for ord_item in orders:
                        sel = ord_item.get("selection")
                        if isinstance(sel, list):
                            orders_display.append("-".join(sel))
                        elif sel is not None:
                            orders_display.append(str(sel))

                seen = set()
                unique_orders = [x for x in orders_display if not (x in seen or seen.add(x))]
                tag_str = f"[A_ALLOCATOR 2.0 - {mode_label}]"
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": "a_allocator",
                    "predicted_numbers": json.dumps(unique_orders),
                    "confidence_score": exposure,
                    "status": "PENDING" if unique_orders else "NO_TRADE",
                    "tag": tag_str,
                })
            else:
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": "a_allocator",
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": 0.0,
                    "status": "WAITING",
                    "tag": "[A_ALLOCATOR — Cache Pending]",
                })
            continue

        # Lấy thông số Gene của Champion đang active
        thr_pct, p_abs_threshold, kelly_frac, n_combos_target = _get_active_champion_threshold(model_name)
        _gate_meta_map = proba_dict.get("_gate_metadata") if isinstance(proba_dict, dict) else None
        _rg_runtime = _gate_meta_map.get(model_name) if isinstance(_gate_meta_map, dict) else None
        _rg_disk = _get_active_champion_gate_meta(model_name) if _rg_runtime is None else {}
        _eff_gate_mode = str(
            (_rg_runtime or {}).get("gate_mode") or _rg_disk.get("gate_mode") or ""
        ).strip().lower()
        _is_rolling_2gate = (_eff_gate_mode == "rolling_2gate")
        _rg_tag = ""
        if _is_rolling_2gate:
            _rg_info = _rg_runtime if isinstance(_rg_runtime, dict) else {}
            _rg_sub = str(_rg_info.get("submode") or (_rg_disk.get("rolling_gate") or {}).get("submode") or "sniper_2gate")
            _rg_tier = str(_rg_info.get("tier") or ("T2" if probas else "T0"))
            _rg_mult = float(_rg_info.get("stake_multiplier") if "stake_multiplier" in _rg_info else (1.0 if probas else 0.0))
            _rg_tag = f"[RG:{_rg_sub}|{_rg_tier}|{_rg_mult:.1f}x]"
            # Tách Day Gate khỏi chọn số: không áp p_abs tĩnh để tránh lặp nghịch lý 0..5
            p_abs_threshold = 0.0
        # Áp dụng sàn an toàn tối thiểu cho p_abs nếu <= 0.0 (chỉ cho non-rolling_2gate)
        elif p_abs_threshold <= 0.0:
            p_abs_threshold = 0.20 if ("combo" in model_name.lower() or "cb" in model_name.lower()) else 0.05

        if not probas:
            actual_p_max = 0.0
            try:
                status_cache = "cache/today_confidence_status.json"
                if os.path.exists(status_cache):
                    with open(status_cache, "r", encoding="utf-8") as _sf:
                        s_data = json.load(_sf)
                        if model_name in s_data:
                            actual_p_max = float(s_data[model_name].get("p_max", 0.0))
            except Exception:
                pass

            rows.append({
                "date": infer_date,
                "region": "MB",
                "model_name": model_name,
                "predicted_numbers": json.dumps([]),
                "confidence_score": actual_p_max,
                "status": "NO_TRADE",
                "tag": _rg_tag,
            })
            continue

        # Use raw probabilities for Confidence Gate (p_abs) comparison when B2 Calibrator compressed proba_dict
        # (Dùng xác suất gốc _raw_probas khi đối chiếu ngưỡng p_abs vốn định nghĩa ở không gian raw; không ảnh hưởng A_Allocator)
        _raw_map = proba_dict.get("_raw_probas") if isinstance(proba_dict, dict) else None
        _eval_probas = _raw_map.get(model_name) if (isinstance(_raw_map, dict) and _raw_map.get(model_name)) else probas

        if isinstance(_eval_probas, dict):
            probas_items = _eval_probas
            probas_vals = list(_eval_probas.values())
        elif isinstance(_eval_probas, (list, tuple, np.ndarray)):
            probas_vals = [float(p) for p in _eval_probas]
            probas_items = {f"{i:02d}": float(p) for i, p in enumerate(_eval_probas)}
        else:
            probas_items = {}
            probas_vals = []

        is_flat = _detect_flat_probas(probas_vals, model_name)
        p_max = float(max(probas_vals)) if probas_vals else 0.0

        # --- KIỂM TRA ĐIỀU KIỆN GENE SNIPER (P_max >= P_abs, bỏ qua nếu rolling_2gate quản lý) ---
        if not _is_rolling_2gate and p_abs_threshold > 0 and p_max < p_abs_threshold:
            rows.append({
                "date": infer_date,
                "region": "MB",
                "model_name": model_name,
                "predicted_numbers": json.dumps([]),
                "confidence_score": p_max,
                "status": "NO_TRADE",
                "tag": "",
            })
            continue

        is_combo = "combo" in model_name.lower() or "cb" in model_name.lower()
        is_3d = "top3" in model_name.lower() or "match3" in model_name.lower()
        valid_p_abs = 0.0 if _is_rolling_2gate else (p_abs_threshold if (0.0 < p_abs_threshold <= 1.0) else 0.0)

        if is_flat:
            top_nums = sorted(probas_items.items(), key=lambda x: (-float(x[1]), str(x[0]).zfill(2)))[:1]
        elif is_combo:
            k_combo = 3 if ("combo3" in model_name.lower() or "cb3" in model_name.lower()) else 2
            from src.strategy.trainers.base_stream_trainer import _inverse_comb

            target_n_combos = n_combos_target if (n_combos_target and n_combos_target > 0) else 1
            target_nums = max(k_combo, _inverse_comb(target_n_combos, k_combo))
            max_k = target_nums

            qualified = [(n, p) for n, p in probas_items.items() if (valid_p_abs <= 0 or p >= valid_p_abs)]
            qualified = sorted(qualified, key=lambda x: x[1], reverse=True)

            if len(qualified) < k_combo:
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": model_name,
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": p_max,
                    "status": "NO_TRADE",
                    "tag": "",
                })
                continue
            top_nums = qualified[:max_k]
        else:
            threshold_val = float(np.percentile(probas_vals, thr_pct))
            effective_threshold = max(threshold_val, valid_p_abs) if valid_p_abs > 0 else threshold_val
            top_nums = [(n, p) for n, p in probas_items.items() if p >= effective_threshold]

            # BUG-FIX 62-C2: Xóa hardcode min_k=2. M1/M2 là Match2 (Adaptive Dynamic), không phải Sniper.
            # Champion Gene tự quyết k=0 (NO_TRADE), k=1, k=2, k=3... KHÔNG được ép tối thiểu.
            # min_k=0: Nếu không số nào vượt qua effective_threshold -> NO_TRADE hoàn toàn hợp lệ.
            min_k = 0
            if not top_nums:
                pass


            if not top_nums:
                rows.append({
                    "date": infer_date,
                    "region": "MB",
                    "model_name": model_name,
                    "predicted_numbers": json.dumps([]),
                    "confidence_score": p_max,
                    "status": "NO_TRADE",
                    "tag": _rg_tag,
                })
                continue

            if _is_rolling_2gate:
                # Deterministic tie-breaker matching _select_daily_mask_by_thr_pct (ascending number on exact tie)
                top_nums = sorted(top_nums, key=lambda x: (-float(x[1]), str(x[0]).zfill(2)))
            else:
                top_nums = sorted(top_nums, key=lambda x: x[1], reverse=True)
            if is_3d:
                max_k = 6
            elif "m4_top2" in model_name:
                max_k = 2  # Sniper Top 2 số theo Sweet Spot ROI/Drawdown
            else:
                thr_pct_int = int(round(float(thr_pct)))
                if _is_rolling_2gate and thr_pct_int >= 99:
                    max_k = 1
                else:
                    target_k = max(1, 100 - thr_pct_int)
                    max_k = max(1, min(5, target_k))
            top_nums = top_nums[:max_k]

        if "top3" in model_name or "match3" in model_name:
            numbers = [str(n).zfill(3) for n, p in top_nums]
        else:
            numbers = [str(n).zfill(2) for n, p in top_nums]
        mean_proba = sum(p for n, p in top_nums) / len(top_nums) if top_nums else 0.0

        rows.append({
            "date": infer_date,
            "region": "MB",
            "model_name": model_name,
            "predicted_numbers": json.dumps(numbers),
            "confidence_score": mean_proba,
            "status": "PENDING",
            "tag": _rg_tag,
        })

    # Save M3
    m3_written_streams = set()
    if m3_allocation:
        m3_list = m3_allocation.get("allocations", []) if isinstance(m3_allocation, dict) else m3_allocation
        from collections import defaultdict
        m3_grouped = defaultdict(lambda: {"numbers": [], "confidences": []})

        for alloc in m3_list:
            stream = alloc.get("stream", "top2")
            nums = alloc.get("numbers", [])
            proba = alloc.get("confidence") or alloc.get("conf") or alloc.get("proba") or 0.0
            stream = (stream
                .replace("top_2", "top2")
                .replace("match_2", "match2")
                .replace("top_3", "top3")
                .replace("match_3", "match3")
                .replace("combo_2", "combo2")
                .replace("combo_3", "combo3")
            )
            if nums:
                for n in nums:
                    if n not in m3_grouped[stream]["numbers"]:
                        m3_grouped[stream]["numbers"].append(n)
                m3_grouped[stream]["confidences"].append(proba)

        for stream, grp in m3_grouped.items():
            nums = grp["numbers"]
            if not nums:
                continue
            model_name = f"m3_{stream}"
            if skip_models and model_name in skip_models:
                continue
            # Chống ghi đè/duplicate nếu stream này đã được xử lý chuẩn từ proba_dict
            if any(r["model_name"] == model_name for r in rows):
                continue

            s_lower = stream.lower()
            is_3d = any(k in s_lower for k in ["top3", "match3", "top_3", "match_3", "3cang", "center_top3", "center_match3"])
            if is_3d:
                formatted_nums = [str(n).zfill(3) for n in nums]
            else:
                formatted_nums = [str(n).zfill(2) for n in nums]

            mean_conf = sum(grp["confidences"]) / len(grp["confidences"]) if grp["confidences"] else 0.0
            if mean_conf == 0.0 and proba_dict and model_name in proba_dict:
                p_items = proba_dict[model_name]
                if isinstance(p_items, dict) and p_items:
                    mean_conf = float(max(p_items.values()))
                elif isinstance(p_items, (list, np.ndarray)) and len(p_items) > 0:
                    mean_conf = float(max(p_items))

            pred_json = json.dumps([{"stream": stream, "numbers": formatted_nums}])

            rows.append({
                "date": infer_date,
                "region": "MB",
                "model_name": model_name,
                "predicted_numbers": pred_json,
                "confidence_score": mean_conf,
                "status": "PENDING",
                "tag": "",
            })
            m3_written_streams.add(stream)

    # G-01: Ghi M3 NO_TRADE Sentinel Rows nếu MetaOptimizer PASS hoặc stream không có signal
    existing_model_names = {r["model_name"] for r in rows}
    M3_INFERENCE_STREAMS = ["top2", "match2", "combo2"]
    for stream_suffix in M3_INFERENCE_STREAMS:
        m3_model_name = f"m3_{stream_suffix}"
        if skip_models and m3_model_name in skip_models:
            continue
        if m3_model_name not in existing_model_names:
            conf_fallback = 0.0
            if proba_dict and m3_model_name in proba_dict:
                p_items = proba_dict[m3_model_name]
                if isinstance(p_items, dict) and p_items:
                    conf_fallback = float(max(p_items.values()))
                elif isinstance(p_items, (list, np.ndarray)) and len(p_items) > 0:
                    conf_fallback = float(max(p_items))
            if conf_fallback == 0.0:
                try:
                    status_cache = "cache/today_confidence_status.json"
                    if os.path.exists(status_cache):
                        with open(status_cache, "r", encoding="utf-8") as _sf:
                            s_data = json.load(_sf)
                            if m3_model_name in s_data:
                                conf_fallback = float(s_data[m3_model_name].get("p_max", 0.0))
                except Exception:
                    pass

            rows.append({
                "date": infer_date,
                "region": "MB",
                "model_name": m3_model_name,
                "predicted_numbers": json.dumps([]),
                "confidence_score": conf_fallback,
                "status": "NO_TRADE",
                "tag": "[M3 — MetaOptimizer PASS]",
            })
            existing_model_names.add(m3_model_name)

    return rows


def write_signal_rows(session, rows: list, publication_context=None) -> list:
    """
    Ghi / cập nhật danh sách các dòng signal vào session hiện tại (Transactional).
    TUYỆT ĐỐI KHÔNG commit hay rollback trong hàm này để transaction owner quản lý toàn vẹn.
    
    Args:
        session: SQLAlchemy session đang mở.
        rows: Danh sách dict signal từ build_signal_rows.
        publication_context: Metadata ngữ cảnh publication (nếu có).
        
    Returns:
        committed_models: Danh sách tên model đã được ghi.
    """
    committed_models = []
    for r in rows:
        infer_date = r["date"]
        region = r.get("region", "MB")
        model_name = r["model_name"]
        pred_json = r.get("predicted_numbers", "[]")
        conf_score = float(r.get("confidence_score", 0.0))
        status = r.get("status", "PENDING")
        tag = r.get("tag", "")

        existing = session.query(ModelSignal).filter_by(
            date=infer_date, region=region, model_name=model_name
        ).first()

        if existing:
            existing.predicted_numbers = pred_json
            existing.confidence_score = conf_score
            existing.status = status
            if tag:
                existing.tag = tag
        else:
            signal = ModelSignal(
                date=infer_date,
                region=region,
                model_name=model_name,
                predicted_numbers=pred_json,
                confidence_score=conf_score,
                status=status,
                tag=tag,
            )
            session.add(signal)
        committed_models.append(model_name)

    return committed_models


def save_all_signals_to_db(proba_dict, m3_allocation, infer_date, skip_models=None, session=None, force=False):
    """Lưu kết quả M1, M2, M3 vào DB theo kỷ luật Gene Tuyệt Đối"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database (Tuân thủ Kỷ luật Gene Sniper)...")
    rows = build_signal_rows(
        proba_dict=proba_dict,
        m3_allocation=m3_allocation,
        infer_date=infer_date,
        skip_models=skip_models
    )

    from src.data.database import SignalDayFreeze
    from src.mlops.live_publication import PublicationFreezeConflictError

    owned_session = False
    if session is None:
        db = SessionLocal()
        owned_session = True
    else:
        db = session

    try:
        if force:
            db.query(SignalDayFreeze).filter_by(date=infer_date).delete()
            db.commit()
            print(f"🔓 [FORCE UNFREEZE] Đã mở khóa SignalDayFreeze ngày {infer_date} để cập nhật tín hiệu.")

        # Check day freeze
        streams_to_check = ["all"] + [r["model_name"] for r in rows]
        freeze_rec = db.query(SignalDayFreeze).filter(
            SignalDayFreeze.date == infer_date,
            SignalDayFreeze.stream.in_(streams_to_check)
        ).first()
        if freeze_rec:
            raise PublicationFreezeConflictError(
                f"Ngày {infer_date} (stream '{freeze_rec.stream}') đã bị đóng băng bất biến! Cấm ghi đè tín hiệu."
            )

        write_signal_rows(db, rows)

        if owned_session:
            # Retry logic for DB commit
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    db.commit()
                    print("✅ Đã lưu kết quả dự báo thành công!")
                    break
                except Exception as e:
                    db.rollback()
                    if attempt < max_retries - 1:
                        print(f"⚠️ Lỗi commit DB (Attempt {attempt+1}/{max_retries}), retrying: {e}")
                        import time
                        time.sleep(1)
                    else:
                        print(f"❌ Lỗi khi lưu dự báo vào DB sau {max_retries} lần thử: {e}")
    finally:
        if owned_session:
            db.close()


