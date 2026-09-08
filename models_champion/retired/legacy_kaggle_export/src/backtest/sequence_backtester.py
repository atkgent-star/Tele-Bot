from typing import List, Dict, Any, Tuple
import itertools
import logging

logger = logging.getLogger(__name__)

class SequenceBacktester:
    """
    Backtester chuyên dụng cho Northern Data Stream.
    Tính toán Win Rate, Lãi/Lỗ (PnL) thực tế dựa trên các Quy tắc mô phỏng truyền thống.
    """
    
    # --- ĐƠN GIÁ & TỶ LỆ TRẢ THƯỞNG (UNITS) ---
    # Broad Match (2 số cuối các giải)
    COST_PER_LO = 23000
    REWARD_PER_LO = 80000
    
    # Exact Match (2 số cuối Alpha Signal)
    COST_PER_DE = 1000
    REWARD_PER_DE = 70000
    
    # Triple Match (3 số cuối Alpha Signal)
    COST_PER_TRIPLE = 1000
    REWARD_PER_TRIPLE = 400000
    
    # Quad Match (4 số cuối Alpha Signal)
    COST_PER_QUAD = 1000
    REWARD_PER_QUAD = 8800000
    
    # Cross Matches (Combo 2, 3, 4) - Tính theo 1 điểm (10,000 Units)
    COST_PER_CROSS = 10000
    REWARD_CROSS_2 = 100000  # 1 ăn 10
    REWARD_CROSS_3 = 400000  # 1 ăn 40
    REWARD_CROSS_4 = 1000000 # 1 ăn 100

    @classmethod
    def extract_lo(cls, daily_results: Dict[str, List[str]]) -> List[str]:
        """Trích xuất danh sách 2 số cuối của TẤT CẢ các signal (Broad Match)."""
        lo_list = []
        for prize, numbers in daily_results.items():
            for num in numbers:
                if len(num) >= 2:
                    lo_list.append(num[-2:])
        return lo_list

    @classmethod
    def evaluate_lo(cls, predictions: List[str], daily_results: Dict[str, List[str]]) -> Dict[str, Any]:
        """Đánh giá Broad Match (2 số)."""
        actual_lo = cls.extract_lo(daily_results)
        hits = {}
        total_points_won = 0
        
        for p in predictions:
            p_str = str(p).zfill(2)
            count = actual_lo.count(p_str)
            if count > 0:
                hits[p_str] = count
                total_points_won += count
                
        total_bet = len(predictions) * cls.COST_PER_LO
        total_revenue = total_points_won * cls.REWARD_PER_LO
        pnl = total_revenue - total_bet
        
        return {
            "type": "BROAD_MATCH",
            "predictions": predictions,
            "hits": hits,
            "win": len(hits) > 0,
            "total_bet": total_bet,
            "total_revenue": total_revenue,
            "pnl": pnl
        }

    @classmethod
    def evaluate_de(cls, predictions: List[str], daily_results: Dict[str, List[str]]) -> Dict[str, Any]:
        """Đánh giá Exact Match (2 số cuối Alpha Signal)."""
        special_prize = daily_results.get("DB", [])
        actual_de = special_prize[0][-2:] if special_prize and len(special_prize[0]) >= 2 else None
        
        preds_formatted = [str(p).zfill(2) for p in predictions]
        is_hit = actual_de in preds_formatted if actual_de else False
            
        total_bet = len(predictions) * cls.COST_PER_DE
        total_revenue = cls.REWARD_PER_DE if is_hit else 0
        pnl = total_revenue - total_bet
        
        return {
            "type": "EXACT_MATCH",
            "predictions": predictions,
            "actual": actual_de,
            "win": is_hit,
            "total_bet": total_bet,
            "total_revenue": total_revenue,
            "pnl": pnl
        }
        
    @classmethod
    def evaluate_triple_match(cls, predictions: List[str], daily_results: Dict[str, List[str]]) -> Dict[str, Any]:
        """Đánh giá Triple Match (3 số cuối Alpha Signal)."""
        special_prize = daily_results.get("DB", [])
        actual_triple = special_prize[0][-3:] if special_prize and len(special_prize[0]) >= 3 else None
        
        preds_formatted = [str(p).zfill(3) for p in predictions]
        is_hit = actual_triple in preds_formatted if actual_triple else False
            
        total_bet = len(predictions) * cls.COST_PER_TRIPLE
        total_revenue = cls.REWARD_PER_TRIPLE if is_hit else 0
        
        return {
            "type": "TRIPLE_MATCH",
            "predictions": predictions,
            "actual": actual_triple,
            "win": is_hit,
            "total_bet": total_bet,
            "total_revenue": total_revenue,
            "pnl": total_revenue - total_bet
        }
        
    @classmethod
    def evaluate_quad_match(cls, predictions: List[str], daily_results: Dict[str, List[str]]) -> Dict[str, Any]:
        """Đánh giá Quad Match (4 số cuối Alpha Signal)."""
        special_prize = daily_results.get("DB", [])
        actual_quad = special_prize[0][-4:] if special_prize and len(special_prize[0]) >= 4 else None
        
        preds_formatted = [str(p).zfill(4) for p in predictions]
        is_hit = actual_quad in preds_formatted if actual_quad else False
            
        total_bet = len(predictions) * cls.COST_PER_QUAD
        total_revenue = cls.REWARD_PER_QUAD if is_hit else 0
        
        return {
            "type": "QUAD_MATCH",
            "predictions": predictions,
            "actual": actual_quad,
            "win": is_hit,
            "total_bet": total_bet,
            "total_revenue": total_revenue,
            "pnl": total_revenue - total_bet
        }

    @classmethod
    def evaluate_cross_match(cls, combo_size: int, predictions: List[List[str]], daily_results: Dict[str, List[str]]) -> Dict[str, Any]:
        """
        Đánh giá Cross Match (Combo 2, Combo 3, Combo 4).
        Args:
            combo_size: 2, 3, hoặc 4.
            predictions: List các bộ Combo. VD Combo 2: [['12', '34'], ['56', '78']]
        """
        actual_lo = set(cls.extract_lo(daily_results)) # Combo chỉ cần xuất hiện 1 lần là được tính
        
        reward_map = {2: cls.REWARD_CROSS_2, 3: cls.REWARD_CROSS_3, 4: cls.REWARD_CROSS_4}
        reward = reward_map.get(combo_size, 0)
        
        hits = []
        for combo in predictions:
            formatted_combo = [str(p).zfill(2) for p in combo]
            if all(num in actual_lo for num in formatted_combo):
                hits.append(formatted_combo)
                
        total_bet = len(predictions) * cls.COST_PER_CROSS
        total_revenue = len(hits) * reward
        
        return {
            "type": f"CROSS_MATCH_{combo_size}",
            "predictions": predictions,
            "hits": hits,
            "win": len(hits) > 0,
            "total_bet": total_bet,
            "total_revenue": total_revenue,
            "pnl": total_revenue - total_bet
        }

    @classmethod
    def run_backtest_series(cls, history_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Chạy Backtest trên một chuỗi thời gian lịch sử tổng hợp và tách riêng từng Mode.
        """
        strategies = ["broad", "exact", "triple", "quad", "cross_2", "cross_3", "cross_4"]
        stats = {s: {"trades": 0, "wins": 0, "pnl": 0, "total_bet": 0, "total_revenue": 0} for s in strategies}
        
        daily_reports = []
        
        for day in history_data:
            results = day.get("results", {})
            if not results: continue
            
            day_report = {"date": day.get("date")}
            
            def update_stats(mode: str, res: Dict):
                stats[mode]["trades"] += 1
                if res["win"]: stats[mode]["wins"] += 1
                stats[mode]["pnl"] += res["pnl"]
                stats[mode]["total_bet"] += res["total_bet"]
                stats[mode]["total_revenue"] += res["total_revenue"]
                day_report[mode] = res
            
            # Broad Match (Match)
            if "broad_matches" in day and day["broad_matches"]:
                update_stats("broad", cls.evaluate_lo(day["broad_matches"], results))
                
            # Exact Match (Top 2)
            if "exact_matches" in day and day["exact_matches"]:
                update_stats("exact", cls.evaluate_de(day["exact_matches"], results))
                
            # Triple (3 Center Digit)
            if "triple_matches" in day and day["triple_matches"]:
                update_stats("triple", cls.evaluate_triple_match(day["triple_matches"], results))
                
            # Quad (4 Center Digit)
            if "quad_matches" in day and day["quad_matches"]:
                update_stats("quad", cls.evaluate_quad_match(day["quad_matches"], results))
                
            # Cross (Combo)
            if "cross_matches_2" in day and day["cross_matches_2"]:
                update_stats("cross_2", cls.evaluate_cross_match(2, day["cross_matches_2"], results))
                
            if "cross_matches_3" in day and day["cross_matches_3"]:
                update_stats("cross_3", cls.evaluate_cross_match(3, day["cross_matches_3"], results))
                
            if "cross_matches_4" in day and day["cross_matches_4"]:
                update_stats("cross_4", cls.evaluate_cross_match(4, day["cross_matches_4"], results))
                
            daily_reports.append(day_report)
            
        # Tổng hợp Report
        summary = {}
        total_pnl = 0
        for s in strategies:
            total_pnl += stats[s]["pnl"]
            trades = stats[s]["trades"]
            win_rate = round((stats[s]["wins"] / trades * 100), 2) if trades > 0 else 0
            summary[s] = {
                "win_rate": win_rate,
                "trades": trades,
                "wins": stats[s]["wins"],
                "pnl": stats[s]["pnl"],
                "total_bet": stats[s]["total_bet"],
                "total_revenue": stats[s]["total_revenue"]
            }
            
        return {
            "total_pnl_all_strategies": total_pnl,
            "summary": summary,
            "daily_details": daily_reports
        }
