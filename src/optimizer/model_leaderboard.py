import json
import glob
import os
import argparse
from dataclasses import dataclass
from typing import Dict, Any, List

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
            
        # Sort by PRUDEX Score descending
        srt = sorted(filtered, key=lambda x: x.prudex_score, reverse=True)
        return srt[:top_n]

    def print_leaderboard(self, region=None, module=None, rank=None, top_n=20):
        results = self.filter_and_sort(region, module, rank, top_n)
        
        print("\n" + "="*80)
        print(f"🏆 MODEL LEADERBOARD (Top {top_n})")
        print(f"Filter - Region: {region or 'ALL'} | Module: {module or 'ALL'} | Rank: {rank or 'ALL'}")
        print("="*80)
        
        if not results:
            print("No models found matching criteria.")
            return

        header = f"{'Rank':>9} | {'Model ID':>35} | {'PRUDEX':>7} | {'Holdout PnL':>12} | {'WR%':>5} | {'DD%':>5}"
        print(header)
        print("-" * 85)
        
        rank_emojis = {
            "Champion": "🏆",
            "Contender": "🥈",
            "Prospect": "🥉",
            "Zombie": "💀",
            "Eliminated": "🗑️"
        }
        
        for agent in results:
            metrics = agent.metrics
            r_str = f"{rank_emojis.get(agent.rank, ' ')} {agent.rank}"
            
            pnl_h = f"{metrics.get('total_pnl_holdout', 0):>12,}"
            prudex = f"{agent.prudex_score:>7.1f}"
            wr = f"{metrics.get('win_rate_pct', 0):>4.1f}%"
            dd = f"{metrics.get('max_drawdown_pct', 0):>4.1f}%"
            
            # Truncate model_id
            m_id = agent.model_id
            if len(m_id) > 35:
                m_id = m_id[:32] + "..."
                
            print(f"{r_str:>9} | {m_id:>35} | {prudex} | {pnl_h} | {wr} | {dd}")
        print("="*85 + "\n")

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
