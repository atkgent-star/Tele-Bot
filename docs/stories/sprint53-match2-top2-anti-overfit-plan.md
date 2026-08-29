# Sprint 53: Match2 & Top2 — Anti-Overfit Gate + PCA Hardening + MLOps Integrity

**Ngày tạo**: 2026-08-26  
**Giai đoạn**: Post Sprint 52 Remediation  
**Trạng thái**: `PLANNING`  
**Tài liệu gốc review**: [match2-allocator-upgrade-v1.4.md](../planning/Claude%20review/match2-allocator-upgrade-v1.4.md)

---

## 📌 Mục Tiêu Sprint

Sprint 53 bịt kín **4 lỗ hổng còn sót lại** được phát hiện từ:
1. ABI Council Review v1.4 (ngày 2026-08-26)
2. Log thực chiến Cloud Train 5 Shards (ngày 2026-08-25)

Áp dụng đồng thời cho **cả hai stream chủ lực**: `match2` và `top2`.

---

## ⚠️ Cảnh Báo Từ Hội Đồng (Không Bỏ Qua)

> **Match là quy trình ngẫu nhiên thật.** Với 100+ loops Optuna × nhiều streams,
> xác suất tìm được bộ tham số "trông có vẻ sinh lời" chỉ do **multiple-testing/data snooping**
> là rất cao (PBO — Probability of Backtest Overfitting). Mọi Champion được promote
> **BẮT BUỘC** phải vượt qua Deflated Sharpe Ratio (DSR ≥ 0.95) trước khi được
> phép xuất file ra `models_champion/`.

---

## 🚨 Tóm Tắt 4 Lỗ Hổng Phải Vá

| # | Lỗ hổng | Mức độ | Ảnh hưởng |
|---|---------|--------|-----------|
| **S53-1** | Two-Tier Gate pass khi PnL = 0 (log thực chiến xác nhận) | 🔴 CRITICAL | Retrain 100% dữ liệu vô nghĩa, tốn 3-4h Kaggle GPU |
| **S53-2** | PCA Fit-on-Train thiếu: Embargo Period + Fold Versioning + Explained Variance sanity check | 🔴 CRITICAL | Lookahead Bias tái lập qua cửa sổ rolling window |
| **S53-3** | Single-Source Vault Cutoff (2 nơi tính `vault_cutoff_date` có thể lệch) | 🟠 HIGH | Vault Breach âm thầm, dữ liệu Vault nhiễm vào Active Pool |
| **S53-4** | Circuit Breaker động (static 15% cap không chặn chuỗi ngày thua liên tiếp) | 🟠 HIGH | Cháy tài khoản dù mỗi ngày đều dưới trần |

> **Đã hoàn thành trước Sprint này (không cần làm lại)**:
> - ✅ ZeroDivisionError fix trong `base_stream_trainer.py`
> - ✅ `latest_champion_marker.json` được sinh trong template CGH
> - ✅ Route `a_allocator` đúng module `trainer_a_allocator`

---

## 📐 Bổ Sung Kiến Trúc Sprint 53 (từ Claude Review v1.4)

### § 1 — DSR Hard Gate Trước Promote (áp dụng cả `match2` & `top2`)

Hiện tại Two-Tier Gate chỉ kiểm tra PnL raw. Log Cloud Train thực chiến xác nhận:
```
🏆 Candidate passed Two-Tier Gate: 10Y PnL=0.0đ (DD=0.0%, Streak=0) | Vault PnL=0.0đ
→ kích hoạt Retrain 100% data ...
```
Gate đang **pass với PnL = 0** vì không có điều kiện `pnl > 0` cứng.

**Giải pháp**: Bắt buộc 3 điều kiện *AND* trước khi vào Retrain:

```python
# File: src/strategy/trainers/base_stream_trainer.py
# Hàm: run_infinite_loop() — vùng Two-Tier Gate Decision

from scipy.stats import norm

def _compute_dsr(sharpe_observed: float, n_trials: int, n_obs: int,
                 skew: float = 0.0, kurtosis: float = 3.0) -> float:
    """Deflated Sharpe Ratio — Bailey & López de Prado (2014).
    DSR < 0.95: Sharpe likely due to search luck, not real edge."""
    if n_obs <= 1 or n_trials <= 0:
        return 0.0
    sr_std = ((1 - skew * sharpe_observed + (kurtosis - 1) / 4 * sharpe_observed**2)
              / (n_obs - 1)) ** 0.5
    if sr_std <= 0:
        return 0.0
    expected_max_sr = sr_std * (
        (1 - 0.5772) * norm.ppf(1 - 1 / n_trials) +
        0.5772 * norm.ppf(1 - 1 / (n_trials * 2.71828))
    )
    dsr = norm.cdf((sharpe_observed - expected_max_sr) / sr_std)
    return float(dsr)

# Thay thế điều kiện cũ (chỉ kiểm tra PnL) bằng:
DSR_PROMOTE_THRESHOLD = 0.95
passed_gate = (
    pnl_10y > 0             # Hard filter #1: PnL phải dương thực sự
    and pnl_vault > 0       # Hard filter #2: Vault PnL cũng phải dương
    and _compute_dsr(       # Hard filter #3: Sharpe không phải do may mắn
        sharpe_observed=best_gene.get("sharpe", 0.0),
        n_trials=study.n_trials,
        n_obs=len(oos_log_gene),
    ) >= DSR_PROMOTE_THRESHOLD
)

if not passed_gate:
    logger.warning(
        f"⛔ [DSR Gate] Champion bị từ chối: 10Y PnL={pnl_10y:,}đ, "
        f"Vault PnL={pnl_vault:,}đ, DSR={dsr:.3f} (ngưỡng={DSR_PROMOTE_THRESHOLD}). "
        f"Bỏ qua retrain."
    )
    continue  # Không tốn 48 phút retrain vô nghĩa
```

**Lưu metadata DSR vào Champion**:
```python
# Trong _save_swarm_champion_with_audit()
meta_dict["dsr"] = dsr_value
meta_dict["dsr_n_trials"] = study.n_trials  # Phải log để tính đúng
meta_dict["dsr_certified"] = (dsr_value >= DSR_PROMOTE_THRESHOLD)
```

---

### § 2 — PCA Fit-on-Train Hoàn Chỉnh (Embargo + Versioning + Sanity)

**v1.3 đã có**: `pca_encoder` fit trên từng fold Train, không dùng Val data.  
**v1.4 bổ sung thêm 3 ràng buộc**:

#### 2a. Embargo Period
```python
# File: src/strategy/trainers/base_stream_trainer.py
# Hàm: prepare_data() hoặc vùng chia fold

MAX_ROLLING_WINDOW = int(os.environ.get("EMBARGO_DAYS", "30"))  # MA30 = 30

# Sau khi lấy train_end từ WFO split:
embargo_end = train_end + pd.Timedelta(days=MAX_ROLLING_WINDOW)
# Val chỉ bắt đầu sau embargo
X_val_clean = X_val[df.loc[X_val.index, "date"] >= embargo_end]
y_val_clean = y_val[X_val_clean.index]
```

#### 2b. Versioning Encoder Per Fold
```python
# Trong run_infinite_loop, vòng for fold_id, (train_idx, val_idx) in enumerate(folds):
pca_encoder_fold = PCA(n_components=5, random_state=42)
pca_encoder_fold.fit(X_train[pca_cols])  # Fit-on-Train only
X_train_pca = pca_encoder_fold.transform(X_train[pca_cols])
X_val_pca   = pca_encoder_fold.transform(X_val[pca_cols])   # Transform Val

# Lưu encoder fold để traceability (KHÔNG dùng cho inference)
fold_encoder_path = f"cache/models/pca_encoder_{self.module_name}_{self.stream_name}_fold{fold_id}.pkl"
joblib.dump(pca_encoder_fold, fold_encoder_path)

# Khi Retrain 100% data (sau khi Gate pass):
pca_encoder_final = PCA(n_components=5, random_state=42)
pca_encoder_final.fit(X_full_active[pca_cols])  # Fit trên Active Pool (trừ Vault)
# Đóng gói cùng Model Champion
final_encoder_path = f"models_champion/{prefix}_win_{int(oos_pnl)}_{gene_hash}_pca_encoder.pkl"
joblib.dump(pca_encoder_final, final_encoder_path)
```

#### 2c. Sanity Check Explained Variance
```python
ev_ratio = pca_encoder_final.explained_variance_ratio_.sum()
if ev_ratio < 0.35:
    logger.warning(
        f"[PCA Sanity] ⚠️ Stream={self.stream_name}: 5-D PCA chỉ giải thích "
        f"{ev_ratio:.1%} variance (< 35%). Tín hiệu PCA có thể yếu."
    )
# Log luôn vào Champion metadata
meta_dict["pca_explained_variance_ratio"] = float(ev_ratio)
meta_dict["pca_n_components"] = 5
```

---

### § 3 — Single-Source Vault Cutoff (chống Off-by-One)

**Vấn đề**: `AllocatorTrainerV2` tính `vault_cutoff_date` bằng `datetime.now() - timedelta(120)`,
`BaseStreamTrainer._get_dataframe()` đọc từ `partition_manifest.json`.
Hai nguồn này có thể lệch ±2 ngày.

**Giải pháp**: Tập trung tại một hàm duy nhất:

```python
# File: src/data/data_loader.py (hoặc partition_loader)
def get_vault_cutoff_date() -> str:
    """Single-Source-of-Truth cho Vault cutoff date.
    Luôn đọc từ partition_manifest.json — không tính lại bằng công thức riêng."""
    manifest_path = os.environ.get(
        "PARTITION_MANIFEST_PATH",
        "src/data/partition_manifest.json"
    )
    with open(manifest_path, "r") as f:
        manifest = json.load(f)
    cutoff = manifest["vault_start_date"]
    return cutoff
```

```python
# File: src/strategy/trainers/trainer_a_allocator.py
# Thay thế:
vault_cutoff = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d")  # ❌ XÓA

# Bằng:
from src.data.data_loader import get_vault_cutoff_date
vault_cutoff = get_vault_cutoff_date()  # ✅ Single Source

# Assertion bắt buộc:
active_draws = [d for d in draws if str(d.date) < vault_cutoff]
assert not any(str(d.date) >= vault_cutoff for d in active_draws), \
    f"VAULT BREACH: Active Pool chứa dữ liệu Vault (cutoff={vault_cutoff})"
```

---

### § 4 — Circuit Breaker Động Theo Drawdown Thực Tế

**Vấn đề**: `MAX_EFFECTIVE_EXPOSURE = 0.15` (tĩnh) không bảo vệ khỏi chuỗi ngày thua liên tiếp.
Mỗi ngày dưới 15% nhưng cộng dồn 20 ngày thua vẫn cháy tài khoản.

```python
# File: src/strategy/dynamic_leverage_policy.py
# Thêm vào hàm compute_final_stake_fraction():

def compute_final_stake_fraction(
    base_kelly: float,
    leverage: float,
    stance: float,
    recent_drawdown_pct: float = 0.0  # Rolling 20 ngày live thực tế
) -> float:
    """Áp trần kép: Static cap (15%) + Dynamic Circuit Breaker (Drawdown-based)."""
    raw_exposure = base_kelly * leverage * stance
    capped = min(raw_exposure, MAX_EFFECTIVE_EXPOSURE)

    # Circuit Breaker động — Ngưỡng tune riêng, không vào Optuna search space
    if recent_drawdown_pct >= 0.30:
        logger.warning("[CB] Drawdown ≥ 30% — NO_TRADE (manual review required)")
        return 0.0
    elif recent_drawdown_pct >= 0.20:
        return capped * 0.25
    elif recent_drawdown_pct >= 0.10:
        return capped * 0.5

    return capped
```

**Nguồn dữ liệu `recent_drawdown_pct`**:
```python
# File: src/strategy/b3_circuit_breaker.py (đã có sẵn)
# Tính rolling 20 ngày từ live_trade_log, không phải backtest
recent_dd = b3_circuit_breaker.get_rolling_drawdown(window_days=20)
```

---

### § 5 — Giám Sát Phân Kỳ Live-vs-Backtest (Job độc lập)

```python
# File: src/scripts/live_backtest_divergence_monitor.py (NEW)

def check_live_backtest_divergence(
    stream: str,
    live_sharpe_20d: float,
    backtest_sharpe: float,
    threshold: float = 0.5
) -> bool:
    """
    Nếu Sharpe live < 50% kỳ vọng backtest trong 20 ngày liên tiếp,
    đây là dấu hiệu backtest overfit — không phải xui rủi ngắn hạn.
    """
    if live_sharpe_20d < backtest_sharpe * threshold:
        logger.critical(
            f"[DIVERGENCE ALERT] {stream}: Live Sharpe={live_sharpe_20d:.3f} "
            f"< {threshold*100:.0f}% Backtest Sharpe={backtest_sharpe:.3f}. "
            f"Khóa leverage = 0."
        )
        # Ghi audit log
        with open("audit_log/live_backtest_divergence.jsonl", "a") as f:
            f.write(json.dumps({
                "stream": stream,
                "live_sharpe_20d": live_sharpe_20d,
                "backtest_sharpe": backtest_sharpe,
                "triggered_at": str(pd.Timestamp.now()),
                "action": "LEVERAGE_ZERO"
            }) + "\n")
        return True  # Trigger cắt leverage
    return False
```

---

## 🗂️ Danh Sách Tasks Sprint 53

### Epic 1: Anti-Overfit Gate (match2 + top2)

#### S53-1: Triển khai DSR Hard Gate trong BaseStreamTrainer
- **File**: `src/strategy/trainers/base_stream_trainer.py`
- **Thay đổi**: Thêm hàm `_compute_dsr()`, thêm điều kiện `pnl_10y > 0 and pnl_vault > 0 and dsr >= 0.95` vào vùng Two-Tier Gate Decision trong `run_infinite_loop()`
- **Lưu**: `meta_dict["dsr"]`, `meta_dict["dsr_n_trials"]`, `meta_dict["dsr_certified"]`
- **DoD**: Unit test xác nhận model với `pnl_10y = 0` bị từ chối; model với `pnl_10y = 0 AND dsr < 0.95` bị từ chối; model hợp lệ vẫn pass

#### S53-2: Thêm DSR vào metadata Champion JSON
- **File**: `src/strategy/trainers/base_stream_trainer.py` — hàm `_save_swarm_champion_with_audit()`
- **DoD**: File `*_threshold.json` có field `dsr`, `dsr_n_trials`, `dsr_certified`

---

### Epic 2: PCA Fit-on-Train Hardening (match2 + top2)

#### S53-3: Embargo Period
- **File**: `src/strategy/trainers/base_stream_trainer.py`
- **Thay đổi**: Sau khi chia fold (WFO), lọc `X_val` bỏ `embargo_days = 30` ngày đầu tính từ `train_end`
- **DoD**: Unit test xác nhận không có hàng nào trong X_val mà rolling window chạm vào X_train

#### S53-4: PCA Encoder Versioning + Sanity Check
- **File**: `src/strategy/trainers/base_stream_trainer.py`
- **Thay đổi**: Lưu `pca_encoder_fold{n}.pkl` cho mỗi fold; lưu `pca_encoder_final.pkl` cùng Champion; log `pca_explained_variance_ratio` vào metadata
- **DoD**: File `*_pca_encoder.pkl` tồn tại cùng mỗi Champion; test xác nhận encoder của fold_0 ≠ encoder của fold_4; warning xuất hiện khi EV < 35%

#### S53-5: Nạp PCA Encoder đúng cách khi Inference Live
- **File**: `src/pipeline/model_inference.py`
- **Thay đổi**: Khi load Champion, tìm và load `*_pca_encoder.pkl` tương ứng để transform trước khi predict
- **DoD**: Test xác nhận inference không bị "degraded macro-only" do thiếu encoder

---

### Epic 3: MLOps Integrity

#### S53-6: Single-Source Vault Cutoff
- **File mới**: Thêm hàm `get_vault_cutoff_date()` vào `src/data/data_loader.py`
- **File sửa**: `src/strategy/trainers/trainer_a_allocator.py` — thay `timedelta(120)` bằng `get_vault_cutoff_date()`
- **DoD**: Unit test so khớp kết quả `get_vault_cutoff_date()` với giá trị hardcode `2026-04-18`; assert Vault Breach fail loudly

#### S53-7: Circuit Breaker Động (Dynamic Drawdown Governor)
- **File**: `src/strategy/dynamic_leverage_policy.py`
- **Thay đổi**: Thêm param `recent_drawdown_pct` vào `compute_final_stake_fraction()`; tích hợp 3 ngưỡng 10/20/30%
- **DoD**: Unit test: DD=0.35 → return 0.0; DD=0.25 → capped*0.25; DD=0.15 → capped*0.5; DD=0.05 → capped

#### S53-8: Audit Log Circuit Breaker & Vault Breach
- **File**: `src/strategy/dynamic_leverage_policy.py`, `src/strategy/trainers/trainer_a_allocator.py`
- **Thay đổi**: Mọi kích hoạt Circuit Breaker và Vault Breach ghi vào `audit_log/circuit_breaker_events.jsonl` và `audit_log/vault_breach.jsonl`
- **DoD**: File `audit_log/` tồn tại và ghi đúng định dạng khi trigger

---

### Epic 4: Live-vs-Backtest Monitor

#### S53-9: Xây dựng Live-Backtest Divergence Monitor
- **File mới**: `src/scripts/live_backtest_divergence_monitor.py`
- **Hành vi**: Chạy hàng ngày sau inference (18:50), so Sharpe live 20 ngày vs backtest Sharpe từ `_threshold.json`; nếu diverge → ghi `audit_log/live_backtest_divergence.jsonl` + Telegram alert
- **DoD**: Unit test xác nhận: `live_sharpe=0.1, backtest_sharpe=0.5 → trigger=True`; `live_sharpe=0.4, backtest_sharpe=0.5 → trigger=False`

#### S53-10: Tích hợp vào Scheduler
- **File**: `src/orchestrator.py`
- **Thay đổi**: Thêm job `live_backtest_divergence_monitor` chạy lúc 18:50 hàng ngày (sau inference 18:40)
- **DoD**: Job xuất hiện trong danh sách APScheduler; không conflict với các job hiện có

---

### Epic 5: Test & Verification

#### S53-11: Bộ Tests Mới (7 test cases từ v1.4 §Verification)
- **Test 1**: PnL = 0 → DSR Gate từ chối
- **Test 2**: DSR < 0.95 → Gate từ chối dù Sharpe raw cao
- **Test 3**: Embargo Period — không có hàng val nào chạm train window
- **Test 4**: Vault Cutoff Single-Source — `get_vault_cutoff_date()` khớp manifest
- **Test 5**: Vault Breach assertion fail loudly
- **Test 6**: Circuit Breaker DD=0.35 → stake = 0.0
- **Test 7**: Permutation test data (biết trước là nhiễu ngẫu nhiên) → DSR < 0.95

---

## 📋 Definition of Done (DoD Sprint 53)

| # | Điều kiện | Kiểm tra |
|---|----------|---------|
| 1 | DSR Hard Gate từ chối mọi Champion có PnL ≤ 0 | Unit test S53-1 |
| 2 | DSR Hard Gate từ chối Champion khi DSR < 0.95 | Unit test S53-2 |
| 3 | PCA encoder được lưu cùng Champion, khác nhau theo fold | Unit test S53-4 |
| 4 | Embargo period: 0 hàng val chạm train window | Unit test S53-3 |
| 5 | `get_vault_cutoff_date()` là nguồn duy nhất, không có hardcode `timedelta(120)` | grep codebase |
| 6 | Circuit Breaker động 3 ngưỡng hoạt động đúng | Unit test S53-7 |
| 7 | Audit logs ghi đúng khi Circuit Breaker/Vault Breach kích hoạt | Unit test S53-8 |
| 8 | Live-Backtest Monitor chạy đúng và trigger khi live < 50% backtest | Unit test S53-9 |
| 9 | 100% đơn vị test của Sprint 53 pass (≥ 7 test mới + không regression) | `pytest` |
| 10 | 0 Taxonomy violation | `python tools/taxonomy_guard.py` |
| 11 | Payload Cloud Train < 500MB sau khi bổ sung `*_pca_encoder.pkl` | Kiểm tra staging size |

---

## 🔢 Thứ Tự Ưu Tiên Triển Khai

```
S53-1 → S53-2          # Epic 1: DSR Gate (CRITICAL, làm trước)
    → S53-6             # Epic 3: Vault Cutoff (nền tảng cho S53-3)
    → S53-3 → S53-4 → S53-5  # Epic 2: PCA Hardening
    → S53-7 → S53-8     # Epic 3: Circuit Breaker
    → S53-9 → S53-10    # Epic 4: Monitor
    → S53-11            # Epic 5: Tests (chạy song song và cuối sprint)
```

---

## 🔗 Tài Liệu Liên Quan

- [match2-allocator-upgrade-v1.4.md](../planning/Claude%20review/match2-allocator-upgrade-v1.4.md) — Nguồn review
- [base_stream_trainer.py](../../src/strategy/trainers/base_stream_trainer.py) — File sửa chính
- [dynamic_leverage_policy.py](../../src/strategy/dynamic_leverage_policy.py) — Circuit Breaker
- [trainer_a_allocator.py](../../src/strategy/trainers/trainer_a_allocator.py) — Single-Source Vault Cutoff
- [data_loader.py](../../src/data/data_loader.py) — `get_vault_cutoff_date()` sẽ đặt tại đây
- [hierarchical_trainer.py](../../src/strategy/trainers/hierarchical_trainer.py) — Top2 & Match2 shared code
