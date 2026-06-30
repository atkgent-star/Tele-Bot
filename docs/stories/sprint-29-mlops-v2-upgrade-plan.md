---
title: Sprint 29 MLOps V2 Upgrade Plan
version: 2.0.0
objective: Nang cap dong loat 9 Trainer, toi uu hoa RAM (bo get_dummies, dung factorize), sua loi Gradient Optuna va khoi phuc du lieu Huyen hoc cho Base Models.
status: ready-to-execute
---

# Sprint 29: MLOps V2 — Ke Hoach Phau Thuat Ma Nguon

**Muc tieu:** Chuan hoa 9 file Trainer theo 3 thay doi duy nhat:
- **T1 — Encoding Fix:** Thay `pd.get_dummies(X_raw)` bang vong lap `pd.factorize()`
- **T2 — Optuna Gradient Fix:** Xoa lenh `return -99999999` khi `pnl <= 0`; chi giu penalty khi so lenh qua it
- **T3 — Logging Fix:** Doi `optuna.logging.WARNING` thanh `optuna.logging.INFO`

> [!CAUTION]
> **Bug Chi Mang da duoc phat hien trong `base_stream_trainer.py` dong 79-80:** Logic `pd.to_numeric(..., errors='coerce').fillna(0)` dang am tham bien toan bo cot chu Can Chi / Tu Vi thanh so `0`. 18 mo hinh M1/M2/M3 dang train tren du lieu Huyen hoc bi hong hoan toan. **Task 0 phai sua truoc tien.**

---

## Thu Tu Thuc Thi

```
Task 0 → Task 1 → Task 2 → Task 3 → Task 4
Task 5 → Task 6 → Task 7 → Task 8 → Task 9
```

---

## Task 0 — CRITICAL BUG FIX: `base_stream_trainer.py`

**File:** `src/strategy/trainers/base_stream_trainer.py`
**Dong:** 77-80

**Target (xoa):**
```python
        # Ep kieu cho an toan
        for col in X.columns:
            if X[col].dtype == 'object':
                X[col] = pd.to_numeric(X[col], errors='coerce').fillna(0)
```

**Replacement (thay vao):**
```python
        # Label Encoding cho cot chu (Can Chi, Tu Vi, Ky Mon)
        # Dung factorize thay vi to_numeric de KHONG mat du lieu Huyen hoc
        for col in X.columns:
            if X[col].dtype == 'object' or str(X[col].dtype) == 'category':
                X[col] = pd.factorize(X[col])[0]
```

- [x] Hoan thanh

---

## Task 1 — `trainer_vip_ensemble.py`

**File:** `src/strategy/trainers/trainer_vip_ensemble.py`

**T1 - Encoding Fix — Dong 138:**
Target: `X = pd.get_dummies(X_raw)`
Replacement:
```python
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
```

**T2 - Gradient Fix:** Dong `if pnl <= 0` da duoc xoa session truoc. GIU NGUYEN dong `if max_drawdown > 0.50`.

**T3 - Logging — Dong 243:**
Target: `optuna.logging.set_verbosity(optuna.logging.WARNING)`
Replacement: `optuna.logging.set_verbosity(optuna.logging.INFO)`

- [x] Hoan thanh

---

## Task 2 — `trainer_de.py`

**File:** `src/strategy/trainers/trainer_de.py`

**T1 - Encoding Fix — Dong 130:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong, tuong tu Task 1)

**T2 - Gradient Fix — Khoang dong 183-186:**
- Them `bets_placed = 0` truoc vong lap PnL
- Them `bets_placed += 1` khi dat cuoc ben trong vong lap
- Doi doan penalty thanh:
```python
                if bets_placed < 50:
                    return -99999999
                return balance - self.initial_balance
```

**T3 - Logging:** Tim dong WARNING, doi sang INFO

- [x] Hoan thanh

---

## Task 3 — `trainer_combo_legacy.py`

**File:** `src/strategy/trainers/trainer_combo_legacy.py`

**T1 - Encoding Fix — Dong 42:**
Target: `X = pd.get_dummies(X_raw.drop(columns=['date']))`
Replacement:
```python
        X = X_raw.drop(columns=['date']).copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
```

**T2 - Gradient Fix — Dong 125:**
- Them `bets_placed = 0` counter, doi doan penalty thanh:
```python
                if bets_placed < 20:
                    return -99999999
                return balance - 10000000
```

**T3 - Logging:** Tim WARNING, doi sang INFO

- [x] Hoan thanh

---

## Task 4 — `trainer_l2_khung3.py`

**File:** `src/strategy/trainers/trainer_l2_khung3.py`

**T1 - Encoding Fix — Dong 28:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix:**
- Dong 92: `return -99999999` (penalty bets < 50) — GIU NGUYEN
- Dong 94: `return balance` — Doi thanh: `return balance - self.initial_balance`

**T3 - Logging — Dong 102:** Doi WARNING sang INFO

- [x] Hoan thanh

---

## Task 5 — `trainer_l2_intraday.py`

**File:** `src/strategy/trainers/trainer_l2_intraday.py`

**T1 - Encoding Fix — Dong 28:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix — Dong 90:**
`return -99999999` (penalty bets < 50) — GIU NGUYEN (da dung)

**T3 - Logging:** Tim WARNING, doi sang INFO

- [x] Hoan thanh

---

## Task 6 — `trainer_center_digit.py`

**File:** `src/strategy/trainers/trainer_center_digit.py`

> [!NOTE]
> File nay tu build feature tu DB. Cac cot chu co the co: `bazi_day_stem`, `bazi_day_branch`, `qimen_duty_star`, `qimen_duty_door`. KHONG ap dung T2 vi day la mo hinh Regression (Diem so), khong phai PnL.

**T1 - Encoding Fix — Dong 110:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix:** KHONG AP DUNG. GIU NGUYEN dong 188.

**T3 - Logging — Dong 180:** Doi WARNING sang INFO

- [x] Hoan thanh

---

## Task 7 — `trainer_top3_legacy.py`

**File:** `src/strategy/trainers/trainer_top3_legacy.py`

**T1 - Encoding Fix — Dong 38:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix — Dong 80-90:**
- Them `bets_placed = 0` truoc vong lap for (dong ~81)
- Them `bets_placed += 1` sau `if val_probas[i] >= threshold:` (dong ~82)
- Doi doan dong 87-90:
```python
                if balance == 10000000:
                    return -999999999
                return balance - 10000000
```
Thanh:
```python
                if bets_placed < 20:
                    return -99999999
                return balance - 10000000
```

**T3 - Logging — Dong 94:** Doi WARNING sang INFO

- [x] Hoan thanh

---

## Task 8 — `trainer_news.py`

**File:** `src/strategy/trainers/trainer_news.py`

**T1 - Encoding Fix — Dong 49:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix — Dong 93:**
- Them `bets_placed = 0` counter, doi `return -999999999` thanh:
```python
                if bets_placed < 20:
                    return -99999999
                return balance - self.initial_balance
```

**T3 - Logging:** Tim WARNING, doi sang INFO

- [x] Hoan thanh

---

## Task 9 — `trainer_ensemble.py`

**File:** `src/strategy/trainers/trainer_ensemble.py`

**T1 - Encoding Fix — Dong 114:**
Target: `X = pd.get_dummies(X_raw)`
Replacement: (factorize pattern 3 dong)

**T2 - Gradient Fix — Dong 165-169:**
- Them `bets_placed = 0` counter, doi doan:
```python
                if balance == 10000000:
                    return -999999999
                pnl = balance - 10000000
                return pnl
```
Thanh:
```python
                if bets_placed < 20:
                    return -99999999
                return balance - 10000000
```

**T3 - Logging:** Tim WARNING, doi sang INFO

- [x] Hoan thanh

---

## Verification

Sau toan bo 10 Task, chay lenh kiem tra:
```bash
.venv\Scripts\python.exe -c "
from src.strategy.trainers.trainer_vip_ensemble import VIPEnsembleTrainer
from src.strategy.trainers.trainer_de import DETrainer
from src.strategy.trainers.trainer_combo_legacy import XienTrainer
from src.strategy.trainers.trainer_l2_khung3 import AutoTrainerL2
from src.strategy.trainers.trainer_center_digit import TrainerL3Cang
from src.strategy.trainers.trainer_top3_legacy import Trainer3Cang
print('All Trainers import OK')
"
```
