import json
import glob
import os
import argparse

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
                        self.report_cards.append(card)
                except Exception as e:
                    print(f"Error loading {f}: {e}")

    def filter_and_sort(self, region=None, module=None, rank=None, top_n=20):
        filtered = self.report_cards
        if region:
            filtered = [c for c in filtered if c.get('region') == region]
        if module:
            filtered = [c for c in filtered if c.get('module') == module]
        if rank:
            filtered = [c for c in filtered if c.get('rank') == rank]
            
        # Sort by holdout_pnl descending
        srt = sorted(filtered, key=lambda x: x.get('metrics', {}).get('total_pnl_holdout', 0), reverse=True)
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

        header = f"{'Rank':>9} | {'Model ID':>35} | {'Holdout PnL':>12} | {'Test PnL':>12} | {'WR%':>5} | {'DD%':>5}"
        print(header)
        print("-" * 80)
        
        rank_emojis = {
            "Champion": "🏆",
            "Contender": "🥈",
            "Prospect": "🥉",
            "Zombie": "💀",
            "Eliminated": "🗑️"
        }
        
        for c in results:
            metrics = c.get('metrics', {})
            r_str = f"{rank_emojis.get(c.get('rank'), ' ')} {c.get('rank', 'Unranked')}"
            
            pnl_h = f"{metrics.get('total_pnl_holdout', 0):>12,}"
            pnl_t = f"{metrics.get('total_pnl_test', 0):>12,}"
            wr = f"{metrics.get('win_rate_pct', 0):>4.1f}%"
            dd = f"{metrics.get('max_drawdown_pct', 0):>4.1f}%"
            
            # Truncate model_id
            m_id = c.get('model_id', '')
            if len(m_id) > 35:
                m_id = m_id[:32] + "..."
                
            print(f"{r_str:>9} | {m_id:>35} | {pnl_h} | {pnl_t} | {wr} | {dd}")
        print("="*80 + "\n")

    def export_json(self, output_path: str, region=None, module=None, rank=None, top_n=100):
        results = self.filter_and_sort(region, module, rank, top_n)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=4)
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
