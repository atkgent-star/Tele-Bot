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

Bộ chỉ huy tối cao tổng hợp tín hiệu từ cả 6 luồng (Match2, Top2, Combo2-4, BacNho).

### `allocate_daily_portfolio()`
```python
def allocate_daily_portfolio(
    self,
    date_str: str,
    bankroll: Optional[float] = None,
    recent_drawdown_pct: float = 0.0
) -> Dict[str, Any]
```
* **Mô tả**: Phân bổ vốn cho ngày giao dịch, kết hợp giữa tỷ lệ Kelly cơ sở, đòn bẩy động được tiêm từ `PolicyGene` và trần an toàn cứng `MAX_EFFECTIVE_EXPOSURE = 0.15`.
* **Nguồn Vốn Động**: Nếu `bankroll=None`, tự động nạp từ `config/bankroll.json` (fallback `cache/current_bankroll.json` hoặc $100{,}000{,}000$ VNĐ).

### `_load_champion_gene()`
```python
def _load_champion_gene(self, champion_path: Optional[str] = None) -> Optional[Dict[str, Any]]
```
* **Mô tả**: Tự động tìm nạp tệp `models_champion/a_allocator_champion.json`. Nếu tồn tại, trích xuất cấu hình và tiêm thẳng các trọng số (`weights`), hệ số pha thị trường (`regime_multipliers`), trần Kelly (`kelly_max`) và ngưỡng Entropy vào `DynamicLeveragePolicy`.

### `_calculate_consensus_entropy()`
```python
def _calculate_consensus_entropy(self, consensus_probs: np.ndarray) -> float
```
* **Mô tả**: Tính toán Shannon Entropy toán học $H = -\sum p_i \log_2(p_i)$ dựa trên phân phối xác suất chuẩn hóa của 100 số ($H_{\max} \approx 6.64$ bits).

### `_calculate_endogenous_divergence()`
```python
def _calculate_endogenous_divergence(self, tensor_matrix: np.ndarray) -> float
```
* **Mô tả**: Tính toán độ phân kỳ nội sinh (Endogenous Divergence) bằng cách đo độ lệch chuẩn mẫu xuyên suốt 6 luồng dự báo độc lập.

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

---

## 4. `AAllocatorTrainer` & `PolicyGene`

Trình huấn luyện chính sách phân bổ vốn tối ưu hóa Bayes WFO (`src/strategy/trainers/trainer_a_allocator.py`).

### `PolicyGene` (Dataclass)
```python
@dataclass
class PolicyGene:
    weights: Dict[str, float]               # Trọng số phân bổ cho 6 streams
    thresholds: Dict[str, float]          # Ngưỡng kích hoạt lệnh của từng stream
    regime_multipliers: Dict[str, float]  # Hệ số co giãn theo Regimes
    kelly_base: float                     # Tỷ lệ Allocate Kelly cơ sở (0.01 - 0.05)
    kelly_max: float                      # Trần tỷ lệ Allocate Kelly (0.05 - 0.15)
    entropy_threshold: float              # Ngưỡng Shannon Entropy kích hoạt Allocate lớn
    divergence_threshold: float           # Ngưỡng phân kỳ kích hoạt phòng thủ
    target_streams: List[str]             # Danh sách streams tham gia tối ưu
```

### `_build_real_preds_cache()`
```python
def _build_real_preds_cache(
    self,
    start_date: str,
    end_date: str
) -> Dict[str, Dict[str, np.ndarray]]
```
* **Mô tả**: Bộ thu hoạch nạp trực tiếp ma trận xác suất thực tế từ các Champion models đang hoạt động. Triệt tiêu 100% dữ liệu giả lập hình sin `np.sin()`.

### `simulate_single_day()`
```python
def simulate_single_day(
    self,
    date_str: str,
    gene: PolicyGene,
    draw_prizes: List[str],
    current_bankroll: float
) -> Tuple[float, float, int]
```
* **Mô tả**: Mô phỏng ngày giao dịch sử dụng đầy đủ 27 giải thưởng thực tế từ bảng `DailyDraw.all_prizes`. Tính toán chính xác số nháy Hit và trả về `(pnl, stake_amount, win_count)`.

### `save_champion_gene()` & Gate Guard Quarantine
```python
def save_champion_gene(
    self,
    gene: PolicyGene,
    metrics: Dict[str, float],
    passed_gate: bool
) -> str
```
* **Mô tả**: Cơ chế bảo vệ toàn vẹn thư mục Champion:
  - Nếu `passed_gate=True`: Lưu vào `models_champion/a_allocator_champion.json`.
  - Nếu `passed_gate=False`: Tự động cách ly vào `models_champion/staging/gate_fail/failed_gene_<timestamp>.json` để phục vụ hậu kiểm.
