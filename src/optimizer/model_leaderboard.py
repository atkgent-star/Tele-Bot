import sys
import json
import glob
import os
import argparse
from dataclasses import dataclass
from typing import Dict, Any, List

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

@dataclass
class AgentProfile:
    model_id: str
    region: str
    module: str
    rank: str
    metrics: Dict[str, Any]
    prudex_score: float = 0.0
    profitability: float = 0.0
    risk_control: float = 0.0
    consistency: float = 0.0
    recovery: float = 0.0
    diversity: float = 10.0 # Placeholder
    elo: float = 1000.0
    status: str = "probation" # probation → active → legend → dead
    days_alive: int = 0
    last_traded_days_ago: int = 0 # Số ngày chưa giao dịch (Để tính Zombie Elo)
    bankroll: float = 10000000.0
    
    def vote_weight(self) -> float:
        """
        Agent mới (probation) chỉ được vote với trọng số thấp,
        tăng dần theo ngày sống để tránh gây nhiễu M4.
        """
        if self.status == "probation":
            return min(0.1 + self.days_alive * 0.014, 0.3)
        elif self.status == "active":
            return self.elo / 1000.0
        elif self.status == "legend":
            return min(self.elo / 1000.0 * 1.2, 2.0)
        return 0.0
        
    def promote_if_ready(self, min_prudex: float = 0.45):
        """Sau 14 ngày probation, promote nếu PRUDEX đủ ngưỡng."""
        if self.status == "probation" and self.days_alive >= 14:
            if self.prudex_score >= min_prudex:
                self.status = "active"
            else:
                self.status = "dead"
                
        # Nếu sống trên 6 tháng (>180 ngày) và vẫn active thì lên Legend
        if self.status == "active" and self.days_alive > 180:
            self.status = "legend"
            
    def apply_confidence_decay(self):
        """Cải tiến 2: Khấu hao Elo (Chống Zombie). Trừ 2% mỗi ngày nếu nằm im."""
        if self.last_traded_days_ago > 0:
            decay_factor = (0.98) ** self.last_traded_days_ago
            # Ép về Elo cơ bản 500 nếu nghỉ quá lâu
            self.elo = max(500.0, self.elo * decay_factor)
                
    def calculate_prudex(self):
        pnl = self.metrics.get('total_pnl_holdout', 0)
        dd_pct = self.metrics.get('max_drawdown_pct', 0)
        dd_vnd = self.metrics.get('max_drawdown', 0)
        wr = self.metrics.get('win_rate_pct', 0)
        
        # 1. Profitability (Max 30) - Thang điểm nhạy cảm với lợi nhuận
        pnl_positive = max(0.0, float(pnl))
        # Cho điểm tuyến tính: với PnL = 500,000đ đạt 15đ; PnL >= 1,000,000đ đạt 30đ
        self.profitability = min(30.0, (pnl_positive / 1_000_000.0) * 30.0)
        
        # 2. Risk-Control (Max 20)
        self.risk_control = min(20.0, max(0.0, 100.0 - float(dd_pct)) * 0.2)
        
        # 3. Consistency (Max 20)
        self.consistency = min(20.0, float(wr) * 0.5)
        
        # 4. Recovery (Max 20) - Calmar Ratio (PnL VND / Max Drawdown VND)
        # dd_vnd tính theo nghìn đồng -> nhân 1000 để cùng đơn vị VNĐ với pnl
        dd_total_vnd = float(dd_vnd) * 1000.0 if float(dd_vnd) > 0 else 1.0
        calmar = pnl_positive / (dd_total_vnd + 1.0)
        self.recovery = min(20.0, max(0.0, calmar * 10.0))
        
        # 5. Diversity (Max 10) - Gap 2: Tính dựa trên Jensen-Shannon Divergence
        jsd_score = self.metrics.get('jsd_diversity_score', None)
        if jsd_score is not None:
            # JSD thường chạy từ [0, 1]. Nếu JSD = 0 (Giống hệt đám đông) -> Điểm = 0
            self.diversity = min(10.0, float(jsd_score) * 10.0)
        else:
            self.diversity = float(self.metrics.get('diversity_score', 5.0))
        
        self.prudex_score = self.profitability + self.risk_control + self.consistency + self.recovery + self.diversity

def get_regime_kelly_fraction(regime: str, status: str) -> float:
    """
    Cải tiến 3: Regime-Aware Kelly
    Hàm phân bổ vốn linh hoạt theo Thị trường (M5) và Hạng của người chơi (Leaderboard).
    """
    # 1. Base Kelly theo Hạng người chơi
    base_kelly = {
        "probation": 0.08, # Phân bổ cực thấp (8%) vì đang trong 14 ngày thử việc
        "active": 0.25,    # Chuẩn 1/4 Kelly
        "legend": 0.40     # Legend được phép Allocate 40% vốn
    }.get(status, 0.05)
    
    # 2. Multiplier theo Regime (Khắc nghiệt hóa)
    regime_mult = {
        "trending": 1.0,   # Bình thường
        "ranging": 1.2,    # Ranging dễ ăn -> Bơm thêm vốn
        "chaos": 0.5       # Chaos (Hỗn loạn) -> Rút nửa vốn phòng thủ
    }.get(regime, 0.5)
    
    return round(base_kelly * regime_mult, 3)

class ModelLeaderboard:
    def __init__(self, dirs=["models_champion"]):
        self.dirs = dirs
        self.report_cards = []
        self.load_cards()

    def load_cards(self):
        self.report_cards = []
        # Ưu tiên nạp từ cache/holdout_results.json nếu có
        holdout_path = "cache/holdout_results.json"
        if os.path.exists(holdout_path):
            try:
                with open(holdout_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for c in data.get("champions", []):
                        oop = float(c.get("out_of_pocket_capital", 0))
                        ytd_26 = c.get("ytd_2026", {})
                        agent = AgentProfile(
                            model_id=c.get("name", ""),
                            region=c.get("region", "MB"),
                            module=c.get("model_type", "unknown"),
                            rank="Champion" if c.get("net_pnl", 0) > 0 else "Prospect",
                            metrics={
                                "total_pnl_holdout": float(c.get("net_pnl", 0)),
                                "out_of_pocket_capital": oop,
                                "max_drawdown": float(c.get("max_drawdown_vnd", 0)),
                                "max_drawdown_pct": float(c.get("max_drawdown_pct", 0)),
                                "turnover_cost": float(c.get("turnover_cost", 0)),
                                "turnover_roi": float(c.get("turnover_roi", 0)),
                                "capital_roi": float(c.get("capital_roi", 0)),
                                "roe": float(c.get("roe", 0)),
                                "win_rate_pct": float(c.get("win_rate", 0)),
                                "ytd_2026_pnl": float(ytd_26.get("pnl", 0)),
                                "ytd_2026_oop": float(ytd_26.get("out_of_pocket_capital", 0)),
                                "ytd_2026_roe": float(ytd_26.get("roe", 0)),
                                "ytd_2026_turnover": float(ytd_26.get("turnover_cost", 0)),
                                "ytd_2026_win_rate": float(ytd_26.get("win_rate", 0))
                            }
                        )
                        agent.calculate_prudex()
                        self.report_cards.append(agent)
            except Exception as e:
                print(f"Lỗi đọc {holdout_path}: {e}")

        for d in self.dirs:
            if not os.path.exists(d):
                continue
            for f in glob.glob(f"{d}/*_report_card.json"):
                try:
                    with open(f, 'r', encoding='utf-8') as file:
                        card = json.load(file)
                        agent = AgentProfile(
                            model_id=card.get('model_id', ''),
                            region=card.get('region', 'MB'),
                            module=card.get('module', 'unknown'),
                            rank=card.get('rank', 'Prospect'),
                            metrics=card.get('metrics', {})
                        )
                        agent.calculate_prudex()
                        # Avoid duplicates
                        if not any(r.model_id == agent.model_id for r in self.report_cards):
                            self.report_cards.append(agent)
                except Exception as e:
                    print(f"Error loading {f}: {e}")

    def filter_and_sort(self, region=None, module=None, rank=None, top_n=20) -> List[AgentProfile]:
        filtered = self.report_cards
        if region:
            filtered = [c for c in filtered if c.region == region]
        if module:
            filtered = [c for c in filtered if c.module == module]
        if rank:
            filtered = [c for c in filtered if c.rank == rank]
            
        # Sort by PRUDEX Score descending then Net PnL
        srt = sorted(filtered, key=lambda x: (x.prudex_score, x.metrics.get('total_pnl_holdout', 0)), reverse=True)
        return srt[:top_n]

    def print_leaderboard(self, region=None, module=None, rank=None, top_n=20):
        results = self.filter_and_sort(region, module, rank, top_n)
        
        print("\n" + "="*110)
        print(f"🏆 BẢNG XẾP HẠNG CHAMPION / GENE LEADERBOARD (Top {top_n})")
        print(f"Bộ lọc: Vùng = {region or 'ALL'} | Phân hệ = {module or 'ALL'} | Thứ hạng = {rank or 'ALL'}")
        print("="*110)
        
        if not results:
            print("Không tìm thấy model nào phù hợp.")
            return

        header = f"{'Hạng':>4} | {'Model ID':<30} | {'Vốn Thực Bỏ':>12} | {'Max DD':>10} | {'Tổng PnL':>12} | {'ROE %':>8} | {'2026 PnL':>11} | {'2026 ROE':>8} | {'PRUDEX':>7}"
        print(header)
        print("-" * 110)
        
        for idx, agent in enumerate(results, 1):
            m = agent.metrics
            m_id = agent.model_id
            if len(m_id) > 30:
                m_id = m_id[:27] + "..."
                
            pnl_val = m.get('total_pnl_holdout', 0)
            pnl_str = f"{pnl_val:+,.0f}" if abs(pnl_val) < 1_000_000 else f"{pnl_val/1_000_000:+,.2f}M"
            
            oop_val = m.get('out_of_pocket_capital', 0)
            oop_str = f"{oop_val:,.0f}" if oop_val < 1_000_000 else f"{oop_val/1_000_000:,.2f}M"
            
            dd_val = m.get('max_drawdown', 0)
            dd_str = f"{dd_val:,.0f}" if dd_val < 1_000_000 else f"{dd_val/1_000_000:,.2f}M"
            
            roe_val = m.get('roe', 0)
            roe_str = f"{roe_val:+.1f}%"
            
            pnl_26 = m.get('ytd_2026_pnl', 0)
            pnl_26_str = f"{pnl_26:+,.0f}" if abs(pnl_26) < 1_000_000 else f"{pnl_26/1_000_000:+,.2f}M"
            
            roe_26 = m.get('ytd_2026_roe', 0)
            roe_26_str = f"{roe_26:+.1f}%"
            
            prudex = f"{agent.prudex_score:.1f}"
            
            print(f"#{idx:<3} | {m_id:<30} | {oop_str:>12} | {dd_str:>10} | {pnl_str:>12} | {roe_str:>8} | {pnl_26_str:>11} | {roe_26_str:>8} | {prudex:>7}")
        print("="*110 + "\n")

    def export_json(self, output_path: str, region=None, module=None, rank=None, top_n=100):
        results = self.filter_and_sort(region, module, rank, top_n)
        # Convert AgentProfile to dict for JSON serialization
        export_data = [{
            "model_id": r.model_id,
            "region": r.region,
            "module": r.module,
            "rank": r.rank,
            "prudex_score": round(r.prudex_score, 2),
            "metrics": r.metrics
        } for r in results]
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=4)
        print(f"Exported {len(results)} models to {output_path}")

    def get_production_roster(self, top_k=10):
        # Return top K Champions
        return self.filter_and_sort(rank="Champion", top_n=top_k)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Model Leaderboard")
    parser.add_argument("--region", type=str, help="Filter by region (MB/MT/MN)")
    parser.add_argument("--module", type=str, help="Filter by module")
    parser.add_argument("--rank", type=str, help="Filter by rank")
    parser.add_argument("--top", type=int, default=20, help="Top N results")
    parser.add_argument("--export", type=str, help="Export to JSON path")
    
    args = parser.parse_args()
    
    # Can also add models_archive here later
    lb = ModelLeaderboard(dirs=["models_champion"])
    lb.print_leaderboard(region=args.region, module=args.module, rank=args.rank, top_n=args.top)
    
    if args.export:
        lb.export_json(args.export, region=args.region, module=args.module, rank=args.rank, top_n=args.top)
