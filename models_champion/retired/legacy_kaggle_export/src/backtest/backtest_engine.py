"""
Backtest Engine - Kiểm tra chiến lược trên dữ liệu lịch sử.
Chạy paper-trading trên DataFrame quá khứ để tính PnL, Win Rate, Max Drawdown.
"""
import logging
import pandas as pd
import numpy as np
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
# from features.feature_engineer import FeatureEngineer
# from features.alpha_factory import AlphaFactory


@dataclass
class BacktestResult:
    """Kết quả Backtest."""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    win_rate: float = 0.0
    max_drawdown: float = 0.0
    sharpe_ratio: float = 0.0
    trades: list = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "total_pnl": round(self.total_pnl, 2),
            "win_rate": round(self.win_rate * 100, 1),
            "max_drawdown": round(self.max_drawdown * 100, 2),
            "sharpe_ratio": round(self.sharpe_ratio, 3),
        }


class BacktestEngine:
    """
    Backtest Engine sử dụng FeatureEngineer + AlphaFactory
    để mô phỏng giao dịch trên dữ liệu lịch sử.
    """

    def __init__(self, initial_capital: float = 100_000_000,
                 risk_per_trade: float = 0.02,
                 commission: float = 0.001):
        """
        Args:
            initial_capital: Vốn ban đầu (VND). Mặc định 100 triệu.
            risk_per_trade: % rủi ro tối đa mỗi lệnh. Mặc định 2%.
            commission: Phí giao dịch mỗi chiều. Mặc định 0.1%.
        """
        self.initial_capital = initial_capital
        self.risk_per_trade = risk_per_trade
        self.commission = commission
        # self.fe = FeatureEngineer()
        # self.af = AlphaFactory()
        logging.info(f"[Backtest] Khởi tạo với vốn {initial_capital:,.0f} VND")

    def run(self, df: pd.DataFrame) -> BacktestResult:
        """
        Chạy backtest trên DataFrame OHLCV.

        Args:
            df: DataFrame với cột open, high, low, close, volume.

        Returns:
            BacktestResult chứa thống kê hiệu suất.
        """
        # 1. Enrich features
        # enriched = self.fe.enrich(df.copy())
        
        # 2. Generate signals
        # signaled = self.af.generate_signals(enriched)
        signaled = df # Dummy assignment for now

        # 3. Simulate trades
        capital = self.initial_capital
        peak_capital = capital
        position = None  # None = không giữ lệnh
        trades = []
        equity_curve = []

        for i in range(len(signaled)):
            row = signaled.iloc[i]
            signal = row.get("signal", 0)
            price = row["close"]

            # Mở lệnh MUA
            if signal == 1 and position is None:
                # Tính size theo quy tắc 2%
                risk_amount = capital * self.risk_per_trade
                shares = int(risk_amount / (price * 0.05))  # SL 5%
                if shares > 0:
                    cost = shares * price * (1 + self.commission)
                    if cost <= capital:
                        position = {
                            "entry_price": price,
                            "shares": shares,
                            "entry_idx": i,
                            "cost": cost,
                        }
                        capital -= cost

            # Đóng lệnh khi SELL (-1) hoặc cuối dữ liệu
            elif position is not None and (signal == -1 or i == len(signaled) - 1):
                revenue = position["shares"] * price * (1 - self.commission)
                pnl = revenue - position["cost"]
                capital += revenue

                trades.append({
                    "entry_idx": position["entry_idx"],
                    "exit_idx": i,
                    "entry_price": position["entry_price"],
                    "exit_price": price,
                    "shares": position["shares"],
                    "pnl": round(pnl, 2),
                    "pnl_pct": round(pnl / position["cost"] * 100, 2),
                })
                position = None

            # Track equity
            current_equity = capital
            if position:
                current_equity += position["shares"] * price
            equity_curve.append(current_equity)
            peak_capital = max(peak_capital, current_equity)

        # 4. Calculate statistics
        result = BacktestResult()
        result.total_trades = len(trades)
        result.trades = trades

        if trades:
            result.winning_trades = sum(1 for t in trades if t["pnl"] > 0)
            result.losing_trades = sum(1 for t in trades if t["pnl"] <= 0)
            result.total_pnl = sum(t["pnl"] for t in trades)
            result.win_rate = result.winning_trades / result.total_trades

        # Max Drawdown
        if equity_curve:
            equity = pd.Series(equity_curve)
            peak = equity.cummax()
            drawdown = (equity - peak) / peak
            result.max_drawdown = abs(drawdown.min())

        # Sharpe Ratio (annualized, daily returns)
        if len(equity_curve) > 1:
            returns = pd.Series(equity_curve).pct_change().dropna()
            if returns.std() > 0:
                result.sharpe_ratio = (returns.mean() / returns.std()) * np.sqrt(252)

        logging.info(f"[Backtest] Hoàn thành: {result.total_trades} lệnh, "
                     f"PnL: {result.total_pnl:,.0f}, Win Rate: {result.win_rate:.0%}")
        return result
