---
title: API Reference - Risk Governor & Circuit Breakers
description: Tài liệu tham chiếu API cho DynamicLeveragePolicy, compute_final_stake_fraction và LiveBacktestDivergenceMonitor
keywords: [api, risk-governor, dynamic-leverage, circuit-breaker, divergence-monitor]
robots: index, follow
---

# 🛡️ API Reference: Risk Governor & Circuit Breakers

> **Vị Trí Mã Nguồn**: `src/strategy/dynamic_leverage_policy.py`, `src/scripts/live_backtest_divergence_monitor.py`

---

## 1. `compute_final_stake_fraction`

Hàm tính toán tỷ lệ vốn hiệu dụng áp dụng trần an toàn cứng và 3 cấp độ Circuit Breaker.

```python
def compute_final_stake_fraction(
    base_kelly_fraction: float,
    leverage_multiplier: float,
    trading_stance: float = 1.0,
    recent_drawdown_pct: float = 0.0
) -> float
```

### Bảng Logic Giảm Vốn (Drawdown Stepping)
| Drawdown Thực Tế | Hành Động Quản Trị Vốn | Tỷ Lệ Vốn Cuối Cùng |
|:---|:---|:---|
| $< 10\%$ | Vận hành bình thường | $\min(\text{Raw}, 0.15)$ |
| $10\% \le \text{DD} < 20\%$ | Giảm 50% vốn (Circuit Breaker Cấp 1) | $\text{Capped} \times 0.50$ |
| $20\% \le \text{DD} < 30\%$ | Giảm 75% vốn (Circuit Breaker Cấp 2) | $\text{Capped} \times 0.25$ |
| $\ge 30\%$ | **Khóa Vốn Toàn Bộ (Cấp 3 - NO_TRADE)** | **$0.0$** |

---

## 2. `DynamicLeveragePolicy`

Bộ điều khiển chế độ giao dịch và đòn bẩy thông minh.

### `evaluate_trading_stance()`
```python
def evaluate_trading_stance(
    self,
    tensor_result: Dict[str, Any],
    divergence_score: float = 0.20,
    anti_sniper_penalty: float = 1.0,
    regime_score: float = 0.70,
    p_abs_threshold: float = 0.50,
    recent_drawdown_pct: float = 0.0
) -> Dict[str, Any]
```

### Các Chế Độ Trả Về (`TradingMode`)
* `NO_TRADE`: Đòn bẩy $0.0\times$ (Khi thị trường bất đồng cao, DD $\ge 30\%$).
* `DEFENSIVE`: Đòn bẩy $0.5\times$ (Khi thị trường rung lắc hoặc DD $\ge 10\%$).
* `BALANCED`: Đòn bẩy $1.0\times$ (Điều kiện tiêu chuẩn).
* `SNIPER_OVERDRIVE`: Đòn bẩy $2.0\times - 3.0\times$ (Khi có sự hội tụ của $\ge 2$ Alpha Kings).

---

## 3. `LiveBacktestDivergenceMonitor`

Bộ giám sát phát hiện mô hình suy giảm hiệu suất (Model Decay).

### `compute_live_sharpe_20d()`
```python
def compute_live_sharpe_20d(daily_pnls: List[float]) -> float
```
* **Mô tả**: Tính Sharpe Ratio thường niên hóa của 20 ngày live gần nhất.

### `check_live_backtest_divergence()`
```python
def check_live_backtest_divergence(
    stream: str,
    live_sharpe_20d: float,
    backtest_sharpe: float,
    threshold_ratio: float = 0.50
) -> bool
```
* **Mô tả**: So sánh Sharpe Live với Backtest. Trả về `True` nếu Live Sharpe $< 50\%$ Backtest Sharpe $\rightarrow$ Kích hoạt cảnh báo và hạ Leverage về 0.
