import logging
from src.strategy.expert_divergence_scanner import ExpertDivergenceScanner
from src.strategy.antisniper_state import DynamicAntiSniper

logger = logging.getLogger(__name__)

class Module1Allocator:
    """
    Trình phân bổ vốn. Kết hợp Divergence Score để chỉnh Kelly Fraction.
    """
    
    def __init__(self):
        self.scanner = ExpertDivergenceScanner()
        self.anti_sniper = DynamicAntiSniper()
        
    def calculate_final_kelly_multiplier(
        self,
        proba_m1: float,
        proba_m2: float,
        proba_m3: float,
        stream_name: str = "match2",
        active_modules: list = None,
    ) -> float:
        """
        COMP-D: Áp dụng Kelly Multiplier (0.0 -> 2.0).
        Only evaluates divergence and Anti-Sniper penalties across participating active experts
        so disabled/unloaded modules (proba=0.0) never cause false 1.4142 divergence veto.
        (Chỉ tính phân kỳ & phạt Anti-Sniper trên các mô hình thực sự tham gia dự đoán.)
        """
        if active_modules is None:
            active_mods = [
                m for m, p in (("m1", proba_m1), ("m2", proba_m2), ("m3", proba_m3)) if float(p or 0.0) > 0.0
            ]
            if not active_mods:
                active_mods = ["m1", "m2", "m3"]
        else:
            active_mods = [m for m in active_modules if m in ("m1", "m2", "m3")]

        w = self.scanner.weights
        if len(active_mods) <= 1:
            # Single active module: neutral 1.0x divergence factor (no multi-expert bonus or veto)
            # (Chỉ có 1 chuyên gia chạy -> hệ số phân kỳ trung tính 1.0x, không thưởng/phạt ảo)
            multiplier = 1.0
            avg_penalty = (
                self.anti_sniper.get_repricing_multiplier(f"{active_mods[0]}_{stream_name}")
                if active_mods else 1.0
            )
            final_multiplier = multiplier * avg_penalty
            logger.info(f"Single active expert {active_mods} -> Neutral Multiplier=1.0, Penalty={avg_penalty:.4f} -> Final={final_multiplier:.4f}")
            return final_multiplier

        # 1. Đo lường sự bất đồng giữa các mô hình đang active
        divergence = self.scanner.compute_divergence_score(
            proba_m1, proba_m2, proba_m3, active_modules=active_mods
        )
        logger.info(f"Divergence Score = {divergence:.4f}")
        
        multiplier = 1.0
        
        # 2. Xử lý phân kỳ (Divergence -> Anti-Sniper)
        if divergence > 0.3:
            logger.warning("Phân kỳ cao giữa các mô hình. Giảm vốn cấp phát.")
            # Khi bất đồng cao, vốn giảm tuyến tính (hoặc bậc 2) theo độ lệch
            multiplier = max(0.0, 1.0 - (divergence - 0.3) * 2) 
            
        # 3. Xử lý đồng thuận (Convergence -> Amplifier)
        elif divergence < 0.1:
            logger.info("Mô hình đồng thuận cao. Kích hoạt Amplifier.")
            # Khi đồng ý cao, thưởng vốn lên tối đa 1.5x
            multiplier = min(1.5, 1.0 + (0.1 - divergence) * 5)
            
        # 4. Áp dụng Anti-Sniper Penalty trên các mô hình active
        penalties = {m: self.anti_sniper.get_repricing_multiplier(f"{m}_{stream_name}") for m in active_mods}
        if len(active_mods) == 3:
            avg_penalty = (
                w.get("m1", 0.33) * penalties["m1"]
                + w.get("m2", 0.33) * penalties["m2"]
                + w.get("m3", 0.33) * penalties["m3"]
            )
        else:
            raw_weights = [float(w.get(m, 0.33)) for m in active_mods]
            w_sum = sum(raw_weights) or float(len(active_mods))
            avg_penalty = sum((rw / w_sum) * penalties[m] for rw, m in zip(raw_weights, active_mods))
                       
        final_multiplier = multiplier * avg_penalty
        logger.info(f"Anti-Sniper Avg Penalty: {avg_penalty:.4f} -> Final Kelly Multiplier: {final_multiplier:.4f}")
        
        return final_multiplier


def _get_active_champion_kelly(stream_name: str) -> float:
    """
    Đọc kelly_fraction từ _threshold.json của champion đang active (PnL cao nhất).
    Fallback về 0.10 (10%) nếu không tìm thấy.
    """
    import glob, json, os
    files = glob.glob(f"models_champion/*{stream_name}*_threshold.json")
    if not files:
        return 0.10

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

    def _extract_sandbox_pnl(path: str) -> float:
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
        try:
            part = path.split("_win_")[-1]
            return float(part.split("_")[0].split(".")[0])
        except Exception:
            return -999_999_999.0

    best_file = max(files, key=_extract_sandbox_pnl)
    try:
        with open(best_file, "r", encoding="utf-8") as f:
            th_data = json.load(f)
        # Hỗ trợ lấy kelly_fraction trực tiếp hoặc từ best_gene
        kelly = float(th_data.get("kelly_fraction", th_data.get("best_gene", {}).get("kelly_fraction", 0.10)))
        return max(0.01, min(0.30, kelly))
    except Exception as e:
        logger.warning(f"Lỗi đọc kelly_fraction từ {best_file}: {e}, fallback=0.10")
        return 0.10


def run_kelly_allocation(proba_dict: dict) -> tuple:
    """
    Facade cho Module1Allocator — được gọi từ ml_inference_runner và post_train_inference_job.
    Returns: (kelly_allocations, drawdown_warnings)
    Nếu proba_dict là None hoặc rỗng, trả về (None, None) an toàn.
    (Safe facade called from ml_inference_runner and post_train_inference_job)
    """
    if not proba_dict:
        return None, None

    try:
        allocator = Module1Allocator()
        streams = ["match2", "top2", "match3", "top3"]
        kelly_allocations = {}
        drawdown_warnings = {}

        for stream in streams:
            active_mods = [m for m in ("m1", "m2", "m3") if proba_dict.get(f"{m}_{stream}")]
            if not active_mods:
                continue

            p_m1 = max(proba_dict.get(f"m1_{stream}", {}).values(), default=0.0)
            p_m2 = max(proba_dict.get(f"m2_{stream}", {}).values(), default=0.0)
            p_m3 = max(proba_dict.get(f"m3_{stream}", {}).values(), default=0.0)

            if p_m1 + p_m2 + p_m3 == 0.0:
                continue

            multiplier = allocator.calculate_final_kelly_multiplier(
                p_m1, p_m2, p_m3, stream, active_modules=active_mods
            )
            base_kelly = _get_active_champion_kelly(stream)  # [REFAC] Đọc chuẩn xác từ Gene Champion
            final_kelly = base_kelly * multiplier
            kelly_allocations[stream] = round(final_kelly, 4)

            if multiplier < 0.5:
                drawdown_warnings[f"m1_{stream}"] = f"Kelly giảm mạnh ({multiplier:.2f}x) do phân kỳ cao"

        return kelly_allocations, drawdown_warnings if drawdown_warnings else None

    except Exception as e:
        logger.warning(f"run_kelly_allocation lỗi (bỏ qua, không ảnh hưởng inference): {e}")
        return None, None

