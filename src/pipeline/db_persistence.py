import json
import glob as _glob
import numpy as np
from src.data.database import SessionLocal, ModelSignal


def _get_active_champion_threshold(model_name: str) -> int:
    """
    Đọc thr_pct từ _threshold.json của champion đang active (PnL cao nhất).
    
    Bug cũ: glob() không sort → lấy file ngẫu nhiên, thường là champion cũ nhất.
    Fix: sort theo PnL trong tên file (giống load_best_model), lấy file PnL cao nhất.
    
    Returns:
        int: threshold_pct từ gene của champion đang active, hoặc 97 nếu không tìm thấy.
    """
    files = _glob.glob(f"models_champion/*{model_name}*_threshold.json")
    if not files:
        print(f"  [WARN][threshold] Không tìm thấy _threshold.json cho '{model_name}', dùng fallback=97")
        return 97

    def _extract_pnl(path: str) -> int:
        # Trích PnL từ tên file: '..._win_629_...' hoặc '..._win_-11654_...'
        try:
            part = path.split("_win_")[-1]
            return int(part.split("_")[0].split(".")[0])
        except Exception:
            return -999_999_999

    # Sort giảm dần → phần tử [0] là champion có PnL cao nhất (đang active)
    best_file = max(files, key=_extract_pnl)

    try:
        with open(best_file, "r", encoding="utf-8") as f:
            th_data = json.load(f)
        # Hỗ trợ cả 2 key: 'threshold_pct' (cũ) và 'thr_pct' (trong gene)
        thr_pct = int(th_data.get("threshold_pct", th_data.get("thr_pct", 97)))
        gene_thr = th_data.get("best_gene", {}).get("thr_pct", "N/A")
        print(
            f"  [threshold] {model_name}: thr_pct={thr_pct} "
            f"| gene.thr_pct={gene_thr} "
            f"| file={best_file.split('/')[-1].split('\\\\')[-1]}"
        )
        return thr_pct
    except Exception as e:
        print(f"  [WARN][threshold] Lỗi đọc {best_file}: {e}, dùng fallback=97")
        return 97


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
    """Lưu kết quả M1, M2, M3 vào DB"""
    print("\n💾 Đang lưu dữ liệu dự báo vào Database...")
    db = SessionLocal()
    try:
        # Save M1, M2 models
        for model_name, probas in proba_dict.items():
            if not probas: continue
            
            # Sử dụng helper mới để lấy thr_pct chuẩn xác
            thr_pct = _get_active_champion_threshold(model_name)
            
            # Kiểm tra xem probas có bị phẳng do lỗi HierarchicalWrapper không
            probas_vals = list(probas.values())
            is_flat = _detect_flat_probas(probas_vals, model_name)
            
            if is_flat:
                # Nếu phẳng (ví dụ tất cả đều 0.001), percentile sẽ để lọt toàn bộ số
                # -> Ép lấy top 1 cao nhất (mặc dù bằng nhau) hoặc random để tránh cháy túi
                threshold_val = 999.0 # Không cho số nào qua bằng ngưỡng
                top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:1]
                print(f"  [⚠️ FLAT_PROBA_FALLBACK] Ép {model_name} chỉ Allocate 1 số duy nhất để bảo vệ vốn.")
            else:
                threshold_val = float(np.percentile(probas_vals, thr_pct))
                # Nếu tất cả các số đều 0 hoặc threshold_val <= 0, ta lấy top 1 hoặc fallback
                if threshold_val <= 0:
                    top_nums = sorted(probas.items(), key=lambda x: x[1], reverse=True)[:1]
                else:
                    top_nums = [(n, p) for n, p in probas.items() if p >= threshold_val]
                
            if not top_nums: continue
            
            # Sort lại theo proba giảm dần
            top_nums = sorted(top_nums, key=lambda x: x[1], reverse=True)
            
            # Giới hạn số lượng số tối đa theo đúng chuẩn định lượng (chống Tie-break và tràn số 3D)
            if "top3" in model_name or "match3" in model_name:
                max_k = 6
            else:
                max_k = max(1, int(round((100 * (100 - thr_pct)) / 100)))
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
            for alloc in m3_list:
                stream = alloc.get("stream", "top_2")
                nums = alloc.get("numbers", [])
                proba = alloc.get("confidence", 0.0)
                if nums:
                    if "3" in stream:
                        formatted_nums = [str(n).zfill(3) for n in nums]
                    else:
                        formatted_nums = [str(n).zfill(2) for n in nums]
                        
                    model_name = f"m3_{stream}"
                    pred_json = json.dumps([{"stream": stream, "numbers": formatted_nums}])
                    
                    existing = db.query(ModelSignal).filter_by(
                        date=infer_date, region="MB", model_name=model_name
                    ).first()
                    
                    if existing:
                        existing.predicted_numbers = pred_json
                        existing.confidence_score = proba
                        existing.status = "PENDING"
                    else:
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name=model_name,
                            predicted_numbers=pred_json,
                            confidence_score=proba,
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
