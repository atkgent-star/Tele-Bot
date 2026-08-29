---
title: API Reference - Trainers & Stream Allocators
description: Tài liệu tham chiếu API chi tiết cho BaseStreamTrainer, HierarchicalStreamTrainer, A_Allocator và WFOSplitter
keywords: [api, trainers, allocator, wfo-splitter, base-stream-trainer, dsr]
robots: index, follow
---

# 📚 API Reference: Trainers & Stream Allocators

> **Vị Trí Mã Nguồn**: `src/strategy/trainers/`, `src/strategy/wfo_splitter.py`

---

## 1. `BaseStreamTrainer`

Lớp cơ sở trừu tượng (`ABC`) định nghĩa toàn bộ quy trình WFO, DSR Two-Tier Gate và PCA Fit-on-Train.

### `compute_deflated_sharpe_ratio()`
```python
def compute_deflated_sharpe_ratio(
    sharpe_observed: float,
    n_trials: int,
    n_obs: int,
    skew: float = 0.0,
    kurtosis: float = 3.0
) -> float
```
* **Mô tả**: Tính toán Deflated Sharpe Ratio theo Bailey & López de Prado (2014).
* **Tham số**:
  - `sharpe_observed` (*float*): Điểm Sharpe quan sát được trên tập xác thực.
  - `n_trials` (*int*): Tổng số trials đã thực hiện trong quá trình tối ưu hóa siêu tham số.
  - `n_obs` (*int*): Số lượng mẫu quan sát (ngày giao dịch).
  - `skew` (*float*): Hệ số bất đối xứng của chuỗi lợi nhuận (mặc định 0.0).
  - `kurtosis` (*float*): Hệ số độ nhọn của chuỗi lợi nhuận (mặc định 3.0).
* **Trả về**: `dsr` (*float* $\in [0.0, 1.0]$). Ngưỡng thăng hạng là $\text{DSR} \ge 0.95$.

---

### `get_features()`
```python
def get_features(self, df_columns: list) -> list
```
* **Mô tả**: Lọc danh sách cột đặc trưng hợp lệ, tự động loại bỏ các cột target, metadata và các cột có nguy cơ lookahead.

---

## 2. `A_Allocator`

Bộ chỉ huy tối cao tổng hợp tín hiệu từ cả 6 luồng (Match2, Top2, Combo2-4).

### `allocate_daily_portfolio()`
```python
def allocate_daily_portfolio(
    self,
    date_str: str,
    bankroll: float = 100_000_000,
    recent_drawdown_pct: float = 0.0
) -> Dict[str, Any]
```
* **Mô tả**: Phân bổ vốn cho ngày hôm nay, kết hợp giữa tỷ lệ Kelly cơ sở, đòn bẩy động và trần an toàn cứng `MAX_EFFECTIVE_EXPOSURE = 0.15`.
* **Trả về**:
  ```python
  {
      "date": "2026-08-26",
      "mode": "BALANCED",
      "allocated_stake_fraction": 0.08,
      "total_stake_amount": 8_000_000,
      "recommendations": {
          "match2": ["12", "68", "79"],
          "top2": ["68"]
      },
      "circuit_breaker_active": False
  }
  ```

---

## 3. `WFOSplitter`

Bộ chia nếp Walk-Forward Optimization hỗ trợ Purged & Embargoed Cross-Validation.

```python
class WFOSplitter:
    def __init__(
        self,
        n_folds: int = 5,
        train_size_min: int = 730,
        val_size: int = 180,
        embargo_days: int = 30
    )
```
* **Tham số**:
  - `n_folds`: Số lượng folds dịch chuyển.
  - `train_size_min`: Kích thước tối thiểu của tập huấn luyện (mặc định 2 năm = 730 ngày).
  - `val_size`: Kích thước tập xác thực (mặc định 6 tháng = 180 ngày).
  - `embargo_days`: Số ngày đệm cách ly giữa Train và Val (mặc định 30 ngày).
