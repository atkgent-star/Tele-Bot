import json
import glob
import os
from datetime import datetime

class ModelEvaluator:
    def __init__(self, settings_path="config/evolution_settings.json"):
        self.settings = {}
        if os.path.exists(settings_path):
            with open(settings_path, 'r', encoding='utf-8') as f:
                self.settings = json.load(f)
        
        self.criteria = self.settings.get("ranking_criteria", {
            "champion": {
                "min_holdout_pnl": 1500000,
                "max_drawdown_pct": 25.0,
                "min_win_rate_pct": 20.0,
                "min_bets": 50
            },
            "contender": {
                "min_holdout_pnl": 500000,
                "max_drawdown_pct": 35.0,
                "min_win_rate_pct": 10.0,
                "min_bets": 20
            }
        })

    def assign_rank(self, holdout_pnl, max_dd, win_rate, bets, test_pnl):
        champ_c = self.criteria.get("champion", {})
        contender_c = self.criteria.get("contender", {})
        
        if (holdout_pnl > champ_c.get("min_holdout_pnl", 1500000) and
            max_dd < champ_c.get("max_drawdown_pct", 25.0) and
            win_rate > champ_c.get("min_win_rate_pct", 20.0) and
            bets > champ_c.get("min_bets", 50)):
            return "Champion"
            
        if (holdout_pnl > contender_c.get("min_holdout_pnl", 500000) and
            max_dd < contender_c.get("max_drawdown_pct", 35.0)):
            return "Contender"
            
        if holdout_pnl > 0:
            return "Prospect"
            
        if holdout_pnl <= 0 and test_pnl > 0:
            return "Zombie"
            
        return "Eliminated"

    def evaluate_model(self, report_path):
        with open(report_path, 'r', encoding='utf-8') as file:
            report = json.load(file)
            
        holdout_pnl = report.get('holdout_pnl', 0)
        max_dd = report.get('holdout_max_dd', 100.0)
        win_rate = report.get('holdout_win_rate', 0.0)
        bets = report.get('holdout_bets', 0)
        test_pnl = report.get('test_pnl', 0)
        
        rank = self.assign_rank(holdout_pnl, max_dd, win_rate, bets, test_pnl)
        
        model_path = report.get('model_path', '')
        rules_path = report.get('rules_path', '')
        
        # Load allocation rules if available
        rules = {}
        if rules_path and os.path.exists(rules_path):
            try:
                with open(rules_path, 'r', encoding='utf-8') as f:
                    rules = json.load(f)
            except Exception:
                pass
        else:
            # Try to guess rules path in the same dir
            guess_rules_path = report_path.replace("_holdout_report.json", "_allocation_rules.json")
            if os.path.exists(guess_rules_path):
                 try:
                     with open(guess_rules_path, 'r', encoding='utf-8') as f:
                         rules = json.load(f)
                 except Exception:
                     pass

        filename = os.path.basename(report_path)
        model_id = filename.replace("_holdout_report.json", "").replace("champion_", "")
        
        # Region and module heuristics
        region = "MB"
        if "MT" in model_id: region = "MT"
        elif "MN" in model_id: region = "MN"
        
        module = "vip_ensemble"
        
        report_card = {
            "model_id": model_id,
            "rank": rank,
            "module": module,
            "region": region,
            "created_at": datetime.now().isoformat(),
            "metrics": {
                "total_bets": bets,
                "total_wins": report.get('holdout_wins', 0),
                "win_rate_pct": win_rate,
                "total_pnl_test": test_pnl,
                "total_pnl_holdout": holdout_pnl,
                "max_drawdown_pct": max_dd
            },
            "capital_rules": rules,
            "original_report_path": report_path,
            "model_path": model_path,
            "rules_path": rules_path
        }
        return report_card

    def scan_and_evaluate(self, scan_dirs=["models_champion", "models"]):
        all_cards = []
        for d in scan_dirs:
            for f in glob.glob(f"{d}/*_holdout_report.json"):
                card = self.evaluate_model(f)
                
                # Save report card
                card_path = f.replace("_holdout_report.json", "_report_card.json")
                with open(card_path, 'w', encoding='utf-8') as out:
                    json.dump(card, out, indent=4)
                    
                all_cards.append(card)
        
        return all_cards

if __name__ == "__main__":
    evaluator = ModelEvaluator()
    cards = evaluator.scan_and_evaluate()
    print(f"Evaluated {len(cards)} models and generated report cards.")
