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

    # 1. Kiểm tra field n_combos_target trực tiếp ở root (Sprint 54+)
    n_target = th_data.get("n_combos_target")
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


def _get_active_champion_threshold(model_name: str) -> tuple:
    """
    Đọc thr_pct, p_abs_threshold, kelly_fraction, n_combos_target từ _threshold.json của champion đang active (PnL cao nhất).
    
    Returns:
        tuple: (thr_pct, p_abs_threshold, kelly_fraction, n_combos_target)
    """
    files = _glob.glob(f"models_champion/*{model_name}*_threshold.json")
    if not files:
        # Fallback tìm kiếm linh hoạt hơn
        module_name = "m3" if "m3_" in model_name else ("m2" if "m2_" in model_name else "m1")
        stream_name = model_name.replace(f"{module_name}_", "")
        files = _glob.glob(f"models_champion/*{module_name}*{stream_name}*win*_threshold.json")

    if not files:
        print(f"  [WARN][threshold] Không tìm thấy _threshold.json cho '{model_name}', dùng fallback (thr=97, p_abs=0.0, kelly=0.01, n_combos=None)")
        return (97, 0.0, 0.01, None)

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
        raw_thr_pct = th_data.get("threshold_pct", th_data.get("thr_pct", th_data.get("best_gene", {}).get("thr_pct", 97)))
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
        kelly = float(th_data.get("best_gene", {}).get("kelly_fraction", th_data.get("kelly_fraction", 0.01)))
        
        # Sử dụng resolve_p_abs để đồng bộ ưu tiên 4 tầng (CIO Advisor Cache luôn ưu tiên cao nhất)
        from src.pipeline.model_inference import resolve_p_abs
        p_abs_resolved, p_abs_src = resolve_p_abs(model_name, best_file)
        if 0.0 < p_abs_resolved <= 1.0:
            p_abs = p_abs_resolved

        n_combos_target = _extract_n_combos_target(th_data, model_name)

        print(
            f"  [GENE_THRESHOLD] {model_name}: thr_pct={thr_pct}% "
            f"| p_abs={p_abs:.4f} | kelly={kelly:.5f} "
            f"| n_combos_target={n_combos_target} "
            f"| file={os.path.basename(best_file)}"
        )
        return (thr_pct, p_abs, kelly, n_combos_target)
    except Exception as e:
        print(f"  [WARN][threshold] Lỗi đọc {best_file}: {e}, dùng fallback (thr=97, p_abs=0.0, kelly=0.01, n_combos=None)")
        return (97, 0.0, 0.01, None)


def _detect_flat_probas(probas_vals: list, model_name: str) -> bool:
    """
    Phát hiện khi probas bị phẳng hoàn toàn (variance ≈ 0).
    Đây là dấu hiệu HierarchicalWrapper bị lỗi fallback hoặc model predict constant.
    
    Returns:
        True nếu probas bị phẳng → cần cảnh báo.
    """
    if len(probas_vals) < 2:
        return False
    variance = float(np.var(probas_vals))
    if variance < 1e-8:
        print(
            f"  [⚠️ FLAT_PROBA][{model_name}] Tất cả {len(probas_vals)} probas xấp xỉ bằng nhau "
            f"(variance={variance:.2e}, mean={np.mean(probas_vals):.4f}). "
            f"Model có thể đang bị fallback về macro_model. "
            f"Kiểm tra HierarchicalWrapper.set_predict_context()!"
        )
        return True
    return False


def save_all_signals_to_db(proba_dict, m3_allocation, infer_date, skip_models=None):
    """Lưu kết quả M1, M2, M3 vào DB theo kỷ luật Gene Tuyệt Đối"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database (Tuân thủ Kỷ luật Gene Sniper)...")
    db = SessionLocal()
    try:
        # Save M1, M2 models
        for model_name, probas in proba_dict.items():
            if skip_models and model_name in skip_models:
                print(f"  [⏭️ SKIP][{model_name}] Đã được xử lý bởi Meta-Learner (Layer 2), bỏ qua lưu trữ Layer 1.")
                continue

            # --- XỬ LÝ CHUYÊN BIỆT CHO A_ALLOCATOR 2.0 (SWARM COMMANDER) ---
            # NC-5 FIX: a_allocator có cơ chế lưu trữ riêng (từ cache 6 targets),
            # tuyệt đối không để lọt vào bộ lọc percentile và min_k của model thông thường.
            if model_name == "a_allocator":
                allocator_cache_file = f"cache/a_allocator_latest.json"
                alloc_data = None
                if os.path.exists(allocator_cache_file):
                    try:
                        with open(allocator_cache_file, "r", encoding="utf-8") as _af:
                            alloc_data = json.load(_af)
                    except Exception as _e:
                        print(f"  ⚠️ Lỗi đọc cache A_Allocator: {_e}")
                
                if alloc_data and alloc_data.get("success"):
                    stance = alloc_data.get("stance", {})
                    mode_label = stance.get("mode", "BALANCED")
                    exposure = float(stance.get("effective_exposure_fraction", 0.15))
                    targets = alloc_data.get("targets", {})
                    
                    # Gom danh sách lệnh trực quan từ 6 Targets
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
                    
                    # Loại bỏ trùng lặp giữ nguyên thứ tự
                    seen = set()
                    unique_orders = [x for x in orders_display if not (x in seen or seen.add(x))]
                    
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name="a_allocator"
                    ).first()
                    
                    tag_str = f"[A_ALLOCATOR 2.0 - {mode_label}]"
                    if existing:
                        existing.predicted_numbers = json.dumps(unique_orders)
                        existing.confidence_score = exposure
                        existing.status = "PENDING" if unique_orders else "NO_TRADE"
                        existing.tag = tag_str
                    else:
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name="a_allocator",
                            predicted_numbers=json.dumps(unique_orders),
                            confidence_score=exposure,
                            status="PENDING" if unique_orders else "NO_TRADE",
                            tag=tag_str
                        )
                        db.add(signal)
                    print(f"  [✅ A_ALLOCATOR 2.0] Đã lưu {len(unique_orders)} lệnh trade từ 6 Targets ({tag_str}).")
                else:
                    print(f"  [⚠️ A_ALLOCATOR] Cache invalid/missing → WAITING.")
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name="a_allocator"
                    ).first()
                    if not existing:
                        db.add(ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name="a_allocator",
                            predicted_numbers=json.dumps([]),
                            confidence_score=0.0,
                            status="WAITING",
                            tag="[A_ALLOCATOR — Cache Pending]"
                        ))
                    elif existing and json.loads(existing.predicted_numbers or "[]") == ["00", "01"]:
                        existing.status = "WAITING"
                        existing.predicted_numbers = json.dumps([])
                        logger.warning(f"[A_ALLOCATOR] Sửa signal SAI (00/01) của {infer_date} → WAITING")
                continue

            # Lấy thông số Gene của Champion đang active (bao gồm n_combos_target)
            thr_pct, p_abs_threshold, kelly_frac, n_combos_target = _get_active_champion_threshold(model_name)
            
            if not probas:
                # Đọc p_max thực tế từ cache/today_confidence_status.json nếu có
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

                # Trường hợp model bị Confidence Gate chặn (PASS / Đứng ngoài)
                print(
                    f"  [🛡️ NO_TRADE][{model_name}] Confidence Gate: P_max={actual_p_max:.4f} < P_abs={p_abs_threshold:.4f}. "
                    f"Tuân thủ Kỷ luật Gene -> ĐỨNG NGOÀI (PASS) bảo toàn vốn."
                )
                existing = db.query(ModelSignal).filter_by(
                    date=infer_date, region="MB", model_name=model_name
                ).first()
                if existing:
                    existing.predicted_numbers = json.dumps([])
                    existing.confidence_score = actual_p_max
                    existing.status = "NO_TRADE"
                else:
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=model_name,
                        predicted_numbers=json.dumps([]),
                        confidence_score=actual_p_max,
                        status="NO_TRADE"
                    )
                    db.add(signal)
                continue
            
            probas_vals = list(probas.values())
            is_flat = _detect_flat_probas(probas_vals, model_name)
            p_max = float(max(probas_vals)) if probas_vals else 0.0
            
            # --- KIỂM TRA ĐIỀU KIỆN GENE SNIPER (P_max >= P_abs) ---
            if p_abs_threshold > 0 and p_max < p_abs_threshold:
                print(
                    f"  [🛡️ NO_TRADE][{model_name}] P_max={p_max:.4f} < P_abs={p_abs_threshold:.4f}. "
                    f"Tuân thủ Gene Sniper -> ĐỨNG NGOÀI (PASS) để bảo toàn vốn."
                )
                existing = db.query(ModelSignal).filter_by(
                    date=infer_date, region="MB", model_name=model_name
                ).first()
                if existing:
                    existing.predicted_numbers = json.dumps([])
                    existing.confidence_score = p_max
                    existing.status = "NO_TRADE"
                else:
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=model_name,
                        predicted_numbers=json.dumps([]),
                        confidence_score=p_max,
                        status="NO_TRADE"
                    )
                    db.add(signal)
                continue
            
            is_combo = "combo" in model_name.lower() or "cb" in model_name.lower()
            is_3d = "top3" in model_name.lower() or "match3" in model_name.lower()
            valid_p_abs = p_abs_threshold if (0.0 < p_abs_threshold <= 1.0) else 0.0

            if is_flat:
                # Nếu phẳng, ép lấy top 1 để tránh cháy túi
                top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:1]
                print(f"  [⚠️ FLAT_PROBA_FALLBACK] Ép {model_name} chỉ Allocate 1 số duy nhất để bảo vệ vốn.")
            elif is_combo:
                # SPRINT 54+: Lọc số Combo theo đúng n_combos_target từ Gene
                # TUYỆT ĐỐI KHÔNG FALLBACK THEO GENE (No-Fallback Mandate)
                k_combo = 3 if ("combo3" in model_name.lower() or "cb3" in model_name.lower()) else 2
                from src.strategy.trainers.base_stream_trainer import _inverse_comb

                target_n_combos = n_combos_target if (n_combos_target and n_combos_target > 0) else 1
                target_nums = max(k_combo, _inverse_comb(target_n_combos, k_combo))
                max_k = target_nums

                # Các số đạt chuẩn Confidence Gate (p >= valid_p_abs)
                qualified = [(n, p) for n, p in probas.items() if (valid_p_abs <= 0 or p >= valid_p_abs)]
                qualified = sorted(qualified, key=lambda x: x[1], reverse=True)

                # Nếu số lượng số vượt gate ít hơn k_combo (không đủ ghép ít nhất 1 cặp/combo):
                # Đứng ngoài bảo toàn vốn (NO_TRADE), tuyệt đối không bổ sung số dưới gate
                if len(qualified) < k_combo:
                    print(
                        f"  [🛡️ NO_TRADE][{model_name}] Số lượng số đạt chuẩn ({len(qualified)}) < k_combo ({k_combo}). "
                        f"ĐỨNG NGOÀI (PASS) bảo toàn vốn."
                    )
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name=model_name
                    ).first()
                    if existing:
                        existing.predicted_numbers = json.dumps([])
                        existing.confidence_score = p_max
                        existing.status = "NO_TRADE"
                    else:
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name=model_name,
                            predicted_numbers=json.dumps([]),
                            confidence_score=p_max,
                            status="NO_TRADE"
                        )
                        db.add(signal)
                    continue

                # Lấy tối đa max_k số hạt nhân (nếu qualified ít hơn max_k thì lấy đúng số qualified, không fallback bù)
                top_nums = qualified[:max_k]
            else:
                # Non-combo models (Match2, Top2, Top3, Match3)
                threshold_val = float(np.percentile(probas_vals, thr_pct))
                effective_threshold = max(threshold_val, valid_p_abs) if valid_p_abs > 0 else threshold_val
                top_nums = [(n, p) for n, p in probas.items() if p >= effective_threshold]
                
                # NC-3 FIX: Cho phép sniper gene (thr_pct >= 99) lấy đúng 1 số, không ép min_k = 2
                gene_min_k = 1 if thr_pct >= 99 else 2
                min_k = max(1, gene_min_k)
                if not top_nums or len(top_nums) < min_k:
                    # Lấy từ qualified numbers nếu có
                    qualified = [(n, p) for n, p in probas.items() if (valid_p_abs <= 0 or p >= valid_p_abs)]
                    if len(qualified) >= min_k:
                        top_nums = sorted(qualified, key=lambda x: x[1], reverse=True)[:min_k]
                    else:
                        top_nums = []

                if not top_nums:
                    print(
                        f"  [🛡️ NO_TRADE][{model_name}] Không đủ số đạt ngưỡng Confidence Gate (p_abs={valid_p_abs:.4f}). "
                        f"ĐỨNG NGOÀI (PASS) để bảo toàn vốn."
                    )
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name=model_name
                    ).first()
                    if existing:
                        existing.predicted_numbers = json.dumps([])
                        existing.confidence_score = p_max
                        existing.status = "NO_TRADE"
                    else:
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name=model_name,
                            predicted_numbers=json.dumps([]),
                            confidence_score=p_max,
                            status="NO_TRADE"
                        )
                        db.add(signal)
                    continue

                top_nums = sorted(top_nums, key=lambda x: x[1], reverse=True)
                if is_3d:
                    max_k = 6
                else:
                    target_k = max(1, int(round((100 * (100 - thr_pct)) / 100)) or 1)
                    max_k = max(gene_min_k, min(5, target_k))
                top_nums = top_nums[:max_k]

            if "top3" in model_name or "match3" in model_name:
                numbers = [str(n).zfill(3) for n, p in top_nums]
            else:
                numbers = [str(n).zfill(2) for n, p in top_nums]
            mean_proba = sum(p for n, p in top_nums) / len(top_nums)
            


            existing = db.query(ModelSignal).filter_by(
                date=infer_date, region="MB", model_name=model_name
            ).first()
            
            if existing:
                existing.predicted_numbers = json.dumps(numbers)
                existing.confidence_score = mean_proba
                existing.status = "PENDING"
            else:
                signal = ModelSignal(
                    date=infer_date,
                    region="MB",
                    model_name=model_name,
                    predicted_numbers=json.dumps(numbers),
                    confidence_score=mean_proba,
                    status="PENDING"
                )
                db.add(signal)
            
        # Save M3
        if m3_allocation:
            m3_list = m3_allocation.get("allocations", []) if isinstance(m3_allocation, dict) else m3_allocation
            from collections import defaultdict
            m3_grouped = defaultdict(lambda: {"numbers": [], "confidences": []})

            for alloc in m3_list:
                stream = alloc.get("stream", "top2")
                nums = alloc.get("numbers", [])
                proba = alloc.get("confidence", 0.0)
                # BUG-M3 Fix: Normalize stream name (top_2 -> top2, match_2 -> match2, etc.)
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
                s_lower = stream.lower()
                is_3d = any(k in s_lower for k in ["top3", "match3", "top_3", "match_3", "3cang", "center_top3", "center_match3"])
                if is_3d:
                    formatted_nums = [str(n).zfill(3) for n in nums]
                else:
                    formatted_nums = [str(n).zfill(2) for n in nums]

                model_name = f"m3_{stream}"
                mean_conf = sum(grp["confidences"]) / len(grp["confidences"]) if grp["confidences"] else 0.0
                pred_json = json.dumps([{"stream": stream, "numbers": formatted_nums}])


                existing = db.query(ModelSignal).filter_by(
                    date=infer_date, region="MB", model_name=model_name
                ).first()

                if existing:
                    existing.predicted_numbers = pred_json
                    existing.confidence_score = mean_conf
                    existing.status = "PENDING"
                else:
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=model_name,
                        predicted_numbers=pred_json,
                        confidence_score=mean_conf,
                        status="PENDING"
                    )
                    db.add(signal)
                    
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
        db.close()
