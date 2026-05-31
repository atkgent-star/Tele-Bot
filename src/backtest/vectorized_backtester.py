"""
VectorizedBacktester — Core Engine cho Dynamic Strategy Arena

Hệ thống kiểm định (Backtest) nhiều chiến thuật YAML đồng thời trên dữ liệu
OHLCV lịch sử. Sử dụng numpy/pandas vectorized operations để đạt tốc độ cao
mà không cần vòng lặp Python chậm chạp.
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Optional
import warnings

warnings.filterwarnings("ignore", category=RuntimeWarning)

# Import YAML Loader nếu có
# try:
#     from strategy.yaml_loader import StrategyConfig
# except ImportError:
#     StrategyConfig = None  # Fallback khi chạy standalone


RISK_FREE_RATE_ANNUAL = 0.05   # 5% lãi suất phi rủi ro (chuẩn VN)
TRADING_DAYS_YEAR = 252


@dataclass
class BacktestMetrics:
    """Kết quả đo lường hiệu suất của một chiến thuật trên khoảng thời gian đã cho."""
    strategy_name: str
    display_name: str
    total_trades: int = 0
    win_trades: int = 0
    win_rate: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    total_return_pct: float = 0.0
    composite_score: float = 0.0       # Điểm tổng hợp để xếp hạng
    signals: pd.Series = field(default_factory=pd.Series)   # 1=BUY, -1=SELL, 0=HOLD

    def __str__(self) -> str:
        return (
            f"{self.display_name}: "
            f"WR={self.win_rate:.1%}  Sharpe={self.sharpe_ratio:.2f}  "
            f"DD={self.max_drawdown_pct:.1%}  Score={self.composite_score:.2f}"
        )


class VectorizedBacktester:
    """
    Chạy Backtest nhiều chiến thuật song song trên một DataFrame OHLCV.
    """

    def __init__(
        self,
        df: pd.DataFrame,
        initial_capital: float = 100_000_000,   # 100 triệu VND mặc định
        commission_pct: float = 0.001,           # 0.1% phí giao dịch mỗi bên
    ):
        self.df = df.copy()
        self.initial_capital = initial_capital
        self.commission = commission_pct
        self._precompute_indicators()

    def _precompute_indicators(self):
        """Tính trước các indicator cần thiết nếu chưa có trong DataFrame."""
        df = self.df
        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        # RSI (14)
        if "rsi" not in df.columns:
            delta = close.diff()
            gain = delta.clip(lower=0)
            loss = -delta.clip(upper=0)
            avg_gain = gain.ewm(com=13, adjust=False).mean()
            avg_loss = loss.ewm(com=13, adjust=False).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            df["rsi"] = 100 - (100 / (1 + rs))

        # MACD (12, 26, 9)
        if "macd" not in df.columns:
            ema12 = close.ewm(span=12, adjust=False).mean()
            ema26 = close.ewm(span=26, adjust=False).mean()
            df["macd"] = ema12 - ema26
            df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
            df["macd_hist"] = df["macd"] - df["macd_signal"]

        # Moving Averages
        for period in [20, 50, 200]:
            col = f"ma{period}"
            if col not in df.columns:
                df[col] = close.rolling(period).mean()

        # ATR (14)
        if "atr" not in df.columns:
            tr = pd.concat([
                high - low,
                (high - close.shift(1)).abs(),
                (low - close.shift(1)).abs(),
            ], axis=1).max(axis=1)
            df["atr"] = tr.rolling(14).mean()

        # Volume MA (20)
        if "vol_ma20" not in df.columns:
            df["vol_ma20"] = volume.rolling(20).mean()

        # Bollinger Bands (20, 2)
        if "bb_upper" not in df.columns:
            rolling = close.rolling(20)
            df["bb_mid"] = rolling.mean()
            bb_std = rolling.std()
            df["bb_upper"] = df["bb_mid"] + 2 * bb_std
            df["bb_lower"] = df["bb_mid"] - 2 * bb_std

        self.df = df

    # ─────────────────────────── Signal Generators ────────────────────────────

    def _signals_macd_cross(self) -> pd.Series:
        hist = self.df["macd_hist"]
        rsi = self.df["rsi"]
        buy = (hist.shift(1) < 0) & (hist >= 0) & (rsi < 70)
        sell = (hist.shift(1) > 0) & (hist <= 0) & (rsi > 30)
        return buy.astype(int) - sell.astype(int)

    def _signals_rsi_bounce(self) -> pd.Series:
        rsi = self.df["rsi"]
        close = self.df["close"]
        bb_lower = self.df["bb_lower"]
        bb_upper = self.df["bb_upper"]
        buy = (rsi.shift(1) < 30) & (rsi >= 30) & (close <= bb_lower * 1.01)
        sell = (rsi.shift(1) > 70) & (rsi <= 70) & (close >= bb_upper * 0.99)
        return buy.astype(int) - sell.astype(int)

    def _signals_ma_trend(self) -> pd.Series:
        close = self.df["close"]
        ma20 = self.df["ma20"]
        ma50 = self.df["ma50"]
        buy = (close > ma20) & (ma20 > ma50)
        sell = (close < ma20) & (ma20 < ma50)
        return buy.astype(int) - sell.astype(int)

    def _signals_volume_breakout(self) -> pd.Series:
        close = self.df["close"]
        volume = self.df["volume"]
        vol_ma = self.df["vol_ma20"]
        high_20 = close.rolling(20).max().shift(1)
        low_20 = close.rolling(20).min().shift(1)
        buy = (close > high_20) & (volume > vol_ma * 1.5)
        sell = (close < low_20) & (volume > vol_ma * 1.5)
        return buy.astype(int) - sell.astype(int)

    def _signals_sr_bounce(self) -> pd.Series:
        close = self.df["close"]
        high = self.df["high"]
        low = self.df["low"]
        resistance = high.rolling(20).max().shift(1)
        support = low.rolling(20).min().shift(1)
        near_support = close <= support * 1.005
        near_resistance = close >= resistance * 0.995
        body = (close - self.df["open"]).abs()
        lower_wick = close - low
        hammer = lower_wick > 2 * body.clip(lower=0.001)
        buy = near_support & hammer
        sell = near_resistance
        return buy.astype(int) - sell.astype(int)

    # ─────────────────────────── Trade Simulation ─────────────────────────────

    def _simulate_trades(
        self,
        signals: pd.Series,
        sl_multiplier: float = 2.0,
        tp_rr: float = 2.0,
        max_hold: int = 20,
    ) -> pd.DataFrame:
        df = self.df
        trades = []
        position = None 

        opens = df["open"].values
        highs = df["high"].values
        lows = df["low"].values
        closes = df["close"].values
        atrs = df["atr"].values
        sigs = signals.values

        for i in range(1, len(df)):
            if position is not None:
                entry = position
                direction = entry["direction"]
                exit_price = None
                exit_reason = None

                if direction == 1:
                    if lows[i] <= entry["sl"]:
                        exit_price = entry["sl"]
                        exit_reason = "SL"
                    elif highs[i] >= entry["tp"]:
                        exit_price = entry["tp"]
                        exit_reason = "TP"
                    elif (i - entry["entry_idx"]) >= max_hold:
                        exit_price = closes[i]
                        exit_reason = "MAX_HOLD"
                else: 
                    if highs[i] >= entry["sl"]:
                        exit_price = entry["sl"]
                        exit_reason = "SL"
                    elif lows[i] <= entry["tp"]:
                        exit_price = entry["tp"]
                        exit_reason = "TP"
                    elif (i - entry["entry_idx"]) >= max_hold:
                        exit_price = closes[i]
                        exit_reason = "MAX_HOLD"

                if exit_price is not None:
                    raw_pnl = direction * (exit_price - entry["entry_price"]) / entry["entry_price"]
                    pnl_pct = raw_pnl - 2 * self.commission  # Phí 2 bên
                    trades.append({
                        "entry_idx": entry["entry_idx"],
                        "exit_idx": i,
                        "direction": direction,
                        "entry_price": entry["entry_price"],
                        "exit_price": exit_price,
                        "exit_reason": exit_reason,
                        "pnl_pct": pnl_pct,
                        "duration": i - entry["entry_idx"],
                        "win": pnl_pct > 0,
                    })
                    position = None

            if position is None and i < len(df) - 1:
                sig = sigs[i - 1] 
                if sig == 0:
                    continue
                atr = atrs[i] if not np.isnan(atrs[i]) else atrs[max(0, i-1)]
                direction = sig 
                entry_price = opens[i]
                sl = entry_price - direction * sl_multiplier * atr
                tp = entry_price + direction * tp_rr * sl_multiplier * atr
                position = {
                    "entry_price": entry_price,
                    "sl": sl,
                    "tp": tp,
                    "entry_idx": i,
                    "direction": direction,
                }

        return pd.DataFrame(trades) if trades else pd.DataFrame(
            columns=["entry_idx", "exit_idx", "direction", "entry_price",
                     "exit_price", "exit_reason", "pnl_pct", "duration", "win"]
        )

    # ─────────────────────────── Metrics Calculation ──────────────────────────

    def _compute_metrics(self, trades_df: pd.DataFrame, strategy_name: str, display_name: str) -> BacktestMetrics:
        m = BacktestMetrics(strategy_name=strategy_name, display_name=display_name)

        if trades_df.empty or len(trades_df) < 3:
            return m 

        pnls = trades_df["pnl_pct"].values
        wins = pnls[pnls > 0]
        losses = pnls[pnls <= 0]

        m.total_trades = len(trades_df)
        m.win_trades = int(trades_df["win"].sum())
        m.win_rate = m.win_trades / m.total_trades
        m.avg_win_pct = float(wins.mean()) if len(wins) > 0 else 0.0
        m.avg_loss_pct = float(losses.mean()) if len(losses) > 0 else 0.0
        m.total_return_pct = float(np.prod(1 + pnls) - 1)
        m.profit_factor = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else 0.0

        rf_daily = RISK_FREE_RATE_ANNUAL / TRADING_DAYS_YEAR
        excess = pnls - rf_daily
        if excess.std() > 1e-10:
            m.sharpe_ratio = float(np.sqrt(TRADING_DAYS_YEAR) * excess.mean() / excess.std())

        neg_excess = excess[excess < 0]
        if len(neg_excess) > 1 and neg_excess.std() > 1e-10:
            m.sortino_ratio = float(np.sqrt(TRADING_DAYS_YEAR) * excess.mean() / neg_excess.std())

        cum = np.cumprod(1 + pnls)
        rolling_max = np.maximum.accumulate(cum)
        drawdowns = (cum - rolling_max) / rolling_max
        m.max_drawdown_pct = float(drawdowns.min()) if len(drawdowns) > 0 else 0.0

        score = (
            m.win_rate * 30
            + min(m.sharpe_ratio / 3, 1.0) * 30
            + (1 + m.max_drawdown_pct) * 20
            + min(m.profit_factor / 3, 1.0) * 20
        )
        m.composite_score = float(score * 100)

        return m

    # ─────────────────────────── Public API ───────────────────────────────────

    def run_strategy(
        self,
        strategy_name: str,
        display_name: str,
        sl_multiplier: float = 2.0,
        tp_rr: float = 2.0,
        max_hold: int = 20,
    ) -> BacktestMetrics:
        signal_fn_map = {
            "macd_cross": self._signals_macd_cross,
            "rsi_bounce": self._signals_rsi_bounce,
            "ma_trend_follow": self._signals_ma_trend,
            "volume_breakout": self._signals_volume_breakout,
            "support_resistance_bounce": self._signals_sr_bounce,
        }
        fn = signal_fn_map.get(strategy_name)
        if fn is None:
            return BacktestMetrics(strategy_name=strategy_name, display_name=display_name)

        signals = fn()
        trades = self._simulate_trades(signals, sl_multiplier, tp_rr, max_hold)
        metrics = self._compute_metrics(trades, strategy_name, display_name)
        metrics.signals = signals
        return metrics

    def run_all(self, strategies: Optional[list] = None) -> list[BacktestMetrics]:
        if strategies:
            results = [
                self.run_strategy(
                    s.name,
                    s.display_name,
                    sl_multiplier=s.risk_management.stop_loss_atr_multiplier,
                    tp_rr=s.risk_management.take_profit_rr_ratio,
                    max_hold=s.risk_management.max_holding_candles,
                )
                for s in strategies
            ]
        else:
            default_strategies = [
                ("macd_cross", "MACD Cross", 2.0, 2.0, 20),
                ("rsi_bounce", "RSI Bounce", 1.5, 1.5, 10),
                ("ma_trend_follow", "MA Trend Follow", 2.5, 3.0, 50),
                ("volume_breakout", "Volume Breakout", 1.0, 2.5, 15),
                ("support_resistance_bounce", "S/R Bounce", 0.5, 2.0, 12),
            ]
            results = [
                self.run_strategy(name, display, sl, tp, hold)
                for name, display, sl, tp, hold in default_strategies
            ]

        results.sort(key=lambda x: x.composite_score, reverse=True)
        return results

    def print_leaderboard(self, results: Optional[list[BacktestMetrics]] = None):
        if results is None:
            results = self.run_all()

        print("\n" + "=" * 75)
        print(f"{'BẢNG XẾP HẠNG CHIẾN THUẬT (BACKTEST LEADERBOARD)':^75}")
        print("=" * 75)
        header = f"{'Rank':<5} {'Tên Chiến Thuật':<28} {'WinRate':>7} {'Sharpe':>7} {'MaxDD':>8} {'Score':>8}"
        print(header)
        print("-" * 75)
        for i, m in enumerate(results, 1):
            flag = " 🏆" if i == 1 else ""
            print(
                f"{i:<5} {m.display_name:<28} "
                f"{m.win_rate:>6.1%}  {m.sharpe_ratio:>6.2f}  "
                f"{m.max_drawdown_pct:>7.1%}  {m.composite_score:>7.1f}{flag}"
            )
        print("=" * 75)
