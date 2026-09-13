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


def _get_active_champion_threshold(model_name: str) -> tuple:
    """
    Đọc thr_pct, p_abs_threshold, kelly_fraction từ _threshold.json của champion đang active (PnL cao nhất).
    
    Returns:
        tuple: (thr_pct, p_abs_threshold, kelly_fraction)
    """
    files = _glob.glob(f"models_champion/*{model_name}*_threshold.json")
    if not files:
        # Fallback tìm kiếm linh hoạt hơn
        module_name = "m3" if "m3_" in model_name else ("m2" if "m2_" in model_name else "m1")
        stream_name = model_name.replace(f"{module_name}_", "")
        files = _glob.glob(f"models_champion/*{module_name}*{stream_name}*win*_threshold.json")

    if not files:
        print(f"  [WARN][threshold] Không tìm thấy _threshold.json cho '{model_name}', dùng fallback (thr=97, p_abs=0.0, kelly=0.01)")
        return (97, 0.0, 0.01)

    # Tra cứu Sandbox PnL từ holdout_results.json
    holdout_map = {}
    holdout_path = "cache/holdout_results.json"
    if os.path.exists(holdout_path):
        try:
            with open(holdout_path, "r", encoding="utf-8") as hf:
                hdata = json.load(hf)
            for c in hdata.get("champions", []):
                pnl = c.get("net_pnl") or c.get("pnl") or c.get("oos_pnl") or 0.0
                c_name = c.get("name", "")
                if c_name:
                    holdout_map[c_name] = float(pnl)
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
                spnl = adata.get("audited", {}).get("pnl", None)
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
        raw_p_abs = float(th_data.get("p_abs_oos_p10", th_data.get("p_abs_threshold", th_data.get("p_abs", 0.0))))
        p_abs = raw_p_abs if (0.0 < raw_p_abs <= 1.0) else 0.0
        kelly = float(th_data.get("best_gene", {}).get("kelly_fraction", th_data.get("kelly_fraction", 0.01)))
        
        # Sử dụng resolve_p_abs để đồng bộ ưu tiên 4 tầng (CIO Advisor Cache luôn ưu tiên cao nhất)
        from src.pipeline.model_inference import resolve_p_abs
        p_abs_resolved, p_abs_src = resolve_p_abs(model_name, best_file)
        if 0.0 < p_abs_resolved <= 1.0:
            p_abs = p_abs_resolved

        print(
            f"  [GENE_THRESHOLD] {model_name}: thr_pct={thr_pct}% "
            f"| p_abs={p_abs:.4f} | kelly={kelly:.5f} "
            f"| file={os.path.basename(best_file)}"
        )
        return (thr_pct, p_abs, kelly)
    except Exception as e:
        print(f"  [WARN][threshold] Lỗi đọc {best_file}: {e}, dùng fallback (thr=97, p_abs=0.0, kelly=0.01)")
        return (97, 0.0, 0.01)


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


def save_all_signals_to_db(proba_dict, m3_allocation, infer_date):
    """Lưu kết quả M1, M2, M3 vào DB theo kỷ luật Gene Tuyệt Đối"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database (Tuân thủ Kỷ luật Gene Sniper)...")
    db = SessionLocal()
    try:
        # Save M1, M2 models
        for model_name, probas in proba_dict.items():
            # Lấy thông số Gene của Champion đang active
            thr_pct, p_abs_threshold, kelly_frac = _get_active_champion_threshold(model_name)
            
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
            
            if is_flat:
                # Nếu phẳng, ép lấy top 1 để tránh cháy túi
                threshold_val = 999.0
                top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:1]
                print(f"  [⚠️ FLAT_PROBA_FALLBACK] Ép {model_name} chỉ Allocate 1 số duy nhất để bảo vệ vốn.")
            else:
                threshold_val = float(np.percentile(probas_vals, thr_pct))
                # Bảo vệ: nếu p_abs_threshold bị ghi nhầm phân vị (> 1.0), bỏ qua
                valid_p_abs = p_abs_threshold if (0.0 < p_abs_threshold <= 1.0) else 0.0
                effective_threshold = max(threshold_val, valid_p_abs) if valid_p_abs > 0 else threshold_val
                top_nums = [(n, p) for n, p in probas.items() if p >= effective_threshold]
                
                is_combo = "combo" in model_name.lower() or "cb" in model_name.lower()
                is_3d = "top3" in model_name.lower() or "match3" in model_name.lower()
                if is_combo:
                    k_combo = 3 if ("combo3" in model_name.lower() or "cb3" in model_name.lower()) else 2
                    min_k = k_combo
                else:
                    min_k = 2

                if not top_nums or len(top_nums) < min_k:
                    top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:min_k]
                
            if not top_nums: continue
            
            # Sort lại theo proba giảm dần
            top_nums = sorted(top_nums, key=lambda x: x[1], reverse=True)
            
            # Giới hạn số lượng số tối đa theo đúng chuẩn định lượng (chống Tie-break và tràn số 3D)
            if is_3d:
                max_k = 6
            elif is_combo:
                # SPRINT 54: Nang cap tu max_k = 4 co dinh sang kich thuoc dong do Gene quyet dinh
                k_combo = 3 if ("combo3" in model_name.lower() or "cb3" in model_name.lower()) else 2
                target_nums = max(k_combo, int(round(100.0 - thr_pct)))
                max_k = max(k_combo, target_nums)
            else:
                max_k = max(2, min(5, int(round((100 * (100 - thr_pct)) / 100)) or 2))
            top_nums = top_nums[:max_k]

            if "top3" in model_name or "match3" in model_name:
                numbers = [str(n).zfill(3) for n, p in top_nums]
            else:
                numbers = [str(n).zfill(2) for n, p in top_nums]
            mean_proba = sum(p for n, p in top_nums) / len(top_nums)
            
            # --- XỬ LÝ CHUYÊN BIỆT CHO A_ALLOCATOR 2.0 (SWARM COMMANDER) ---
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
