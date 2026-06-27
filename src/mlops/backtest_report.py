import json
import os
from dataclasses import dataclass, asdict
from typing import Dict, List, Any

@dataclass
class BacktestReport:
    sprint_id: str
    run_timestamp: str
    mode: str               # "baseline" | "m1" | "m2" | "m3" | "m4_stacked"
    random_seed: int
    train_blocks: List[str]
    holdout_blocks: List[str]

    # Performance tổng hợp
    total_pnl: float
    win_rate: float
    roi_pct: float
    max_drawdown: float
    sharpe_ratio: float
    avg_daily_pnl: float

    # Breakdown theo stream
    stream_pnl: Dict[str, float]        # {'match2': 12500, 'top2': -3000, ...}
    stream_win_rate: Dict[str, float]
    stream_bet_count: Dict[str, int]

    # Model quality
    model_auc: Dict[str, float]
    feature_importances: Dict[str, Any]

    # So sánh vs Baseline
    pnl_vs_baseline: float
    ml_alpha: float

    def to_markdown_summary(self) -> str:
        """Sinh báo cáo chuẩn Markdown (Backtest Summary)"""
        lines = [
            f"## Sprint {self.sprint_id} — {self.mode.upper()} ({self.run_timestamp})",
            "",
            "### 1. Tổng quan Hiệu suất (Performance Summary)",
            "| Metric | Value |",
            "|---|---|",
            f"| **Total PnL** | `{self.total_pnl:+,.0f} VND` |",
            f"| **Win Rate** | `{self.win_rate:.1%}` |",
            f"| **ROI** | `{self.roi_pct:.1%}` |",
            f"| **Max Drawdown** | `{self.max_drawdown:.1%}` |",
            f"| **Sharpe Ratio** | `{self.sharpe_ratio:.2f}` |",
            f"| **Avg Daily PnL** | `{self.avg_daily_pnl:+,.0f} VND` |",
            "",
            "### 2. So sánh với Baseline (Alpha Analysis)",
            "| Metric | Value |",
            "|---|---|",
            f"| **PnL vs Baseline** | `{self.pnl_vs_baseline:+,.0f} VND` |",
            f"| **ML Alpha (Edge)** | `{self.ml_alpha:+,.0f} VND` |",
            "",
            "### 3. Phân rã theo Luồng (Stream Breakdown)",
            "| Stream | PnL | Win Rate | Bets | Model AUC |",
            "|---|---|---|---|---|"
        ]
        
        # Add stream rows
        for stream in self.stream_pnl.keys():
            pnl = self.stream_pnl.get(stream, 0.0)
            wr = self.stream_win_rate.get(stream, 0.0)
            bets = self.stream_bet_count.get(stream, 0)
            auc = self.model_auc.get(stream, 0.0)
            
            lines.append(
                f"| `{stream}` | {pnl:+,.0f} | {wr:.1%} | {bets} | {auc:.3f} |"
            )
            
        return "\n".join(lines)
        
    def save_to_disk(self, output_dir: str = "docs/backtests/"):
        """Lưu cả bản JSON (Raw data) và Markdown (Human readable)"""
        os.makedirs(output_dir, exist_ok=True)
        
        # Save JSON
        json_path = os.path.join(output_dir, f"backtest_{self.sprint_id}_{self.mode}_{self.run_timestamp.replace(':', '')}.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(asdict(self), f, indent=4, ensure_ascii=False)
            
        # Save Markdown
        md_path = os.path.join(output_dir, f"backtest_{self.sprint_id}_{self.mode}_{self.run_timestamp.replace(':', '')}.md")
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(self.to_markdown_summary())
            
        return md_path
