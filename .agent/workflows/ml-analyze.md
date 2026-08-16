---
description: ML/WFO Deep Analyze — Champion, Gene, Optuna Intelligence Report (DinhSo-specific)
---

# /ml-analyze — ML & WFO Intelligence Analyst 🧬

## Muc dich
Workflow chuyen biet de **doc nao** he thong ML sau moi vong train:
- 📊 Phan tich **toan bo Champion** hien co (OOS PnL, WinRate, Gene anatomy)
- 🧬 Giai phau **Gene cua Champion** tim pattern thang thua
- 📉 Phan tich **Optuna DB** (tong trials, hoi tu, gradient, best objective)
- ☁️ Kiem tra **Cloud Artifacts** (da tai ve chua, co model nao qua Gate khong)
- 🚨 Phat hien **anomaly**: PnL am sau, WinRate 100% bat thuong, Kelly=0, Thr=99 bi phat oan

## Cu phap

```
/ml-analyze              → Full analysis (Champions + Optuna DBs + Cloud State)
/ml-analyze champions    → Chi phan tich Champion leaderboard
/ml-analyze optuna       → Chi phan tich Optuna DB (trial counts, convergence)
/ml-analyze gene         → Giai phau gene cua Top 5 Champions
/ml-analyze cloud        → Kiem tra cloud_job_state.json + download artifacts thu cong
/ml-analyze compare      → So sanh Champion batch moi nhat vs batch truoc
```

---

## Quy trinh Agent (AI Execution Steps)

### BUOC 0: Nap context
```bash
# Doc .brain -> biet version hien tai, last_train, last_champion
# Doc cloud_job_state.json -> biet trang thai Cloud
```

### BUOC 1: Kiem tra Cloud State

```python
import json
with open('cloud_job_state.json', 'r') as f:
    state = json.load(f)
# Bao cao: master_job_id, shards status, tong ket
```

**Logic xu ly:**
- Tat ca shards terminal + status=RUNNING → Bug webhook, can download thu cong
- Con shard RUNNING → Canh bao "Train chua xong"
- Tat ca COMPLETED → Kiem tra artifact da duoc promote chua

**Download thu cong khi webhook khong ve:**
```python
import sys; sys.path.append('.')
from dotenv import load_dotenv; load_dotenv('.env')
from src.mlops.hub_client import download_and_promote

for shard_id in state['shards'].keys():
    result = download_and_promote(shard_id)
    print(f"[{shard_id}] → {result}")
```

---

### BUOC 2 & 3: Champion Leaderboard & Optuna DB Analysis

Chay script phan tich da duoc chuan hoa de tu dong thu thap va sinh bao cao toan dien cho tat ca Champions va Optuna DBs:

```bash
python -m src.scripts.report_ml_analyze
```

Script nay se tu dong:
- Quet toan bo `models_champion/*_threshold.json`
- Trich xuat OOS PnL, WinRate, thong so Gene (thr_pct, kelly, max_dd_limit)
- Quet toan bo Optuna DB (`models/*.db` va `models/cloud_artifacts/*/models/*.db`)
- Tinh toan do hoi tu, tong trial, top PnL cua cac DB
- Tu dong danh dau ✅ (duong) va ❌ (am) cho Champions

**Bang nguong canh bao:**

| Chi so | Nguong tot | Nguong can dieu tra |
|--------|-----------|---------------------|
| OOS PnL | > 0 VND | < -10,000 VND |
| WinRate | 20-40% (Xien2) | < 1% hoac = 100% |
| n_trades | > 200 | < 10 hoac > 50,000 |
| thr_pct | 14-90% | = 99% (xem Gene bi phat oan?) |
| kelly_fraction | 0.01-0.30 | = 0 (Gene bi cat Kelly) |
| max_dd_limit | 0.15-0.55 | > 0.8 (qua rui ro) |

---

**Phan tich hoi tu (Convergence) tren Optuna DB:**
- `last_100_best / overall_best > 0.95` → Optuna da hoi tu tot (khong can them trials)
- `top_pnl < 0` → **CANH BAO**: Khong co gene nao sinh loi trong toan bo search space

**Dau hieu float bug:**
- Gia tri top PnL cuc lon (> 1e50) → Bug trong objective function
- Nguyen nhan: daily_results rong, PnL = 0 * Kelly_compound = so rac

---

### BUOC 4: Gene Anatomy (Giai phau Gene Champion)

Voi moi Champion co OOS PnL > 0, phan tich gene:

| Pattern | Dau hieu | Y nghia |
|---------|---------|---------|
| **Sniper** | thr_pct >= 95 | It trade, can cu, kho nuoi |
| **Aggressive** | kelly_fraction > 0.2 | Dat cuoc lon, loi/lo cao |
| **Cautious** | max_dd_limit < 0.3 | So rut von, bo qua nhieu co hoi |
| **Penalty Sensitive** | daily_penalty > 500 | Rat so ngay lo, bo cuoc som |
| **Legacy Bug** | thr_pct=99 AND kelly=0 | Victim cua Evaluation Distortion Bug (Sprint 45-) |

**Chien luoc giai phau:**
```python
# Kiem tra pattern dac biet: WinRate=100% nhieu trades → co the overfit hoac OOS leak
# Kiem tra: center_match3 luon co WinRate cao → do cach tinh khac biet
# Kiem tra: kelly=0 → Gene co PnL duong nhung bi cat Kelly boi Outer Gate cu
```

---

### BUOC 5: Anomaly Detection (Phat hien bat thuong)

AI phai tu dong kiem tra va canh bao:

| Anomaly | Dau hieu | Hanh dong |
|---------|----------|-----------|
| 🔴 WinRate=100% nhieu trades | `win_rate=100 AND n_trades>100` | Kiem tra OOS leak |
| 🔴 Kelly=0 toan bo Champions | `kelly=0 for all` | Outer Gate dang reject sai |
| 🟡 Tat ca Top PnL am | `max(trial_values.value) < 0` | Search space sai, review features |
| 🟡 match2/match3 PnL = -1M | `oos_pnl < -100000 AND 'match' in name` | WinRate qua thap |
| 🟡 thr_pct=99 + kelly=0 | | Victim Evaluation Distortion Bug |
| 🟡 Cloud state=RUNNING 12h+ | | Kaggle kill, webhook khong ve |
| 🟢 center_match3 PnL > 100k | WinRate=100% | Verify khong bi overfit |

---

### BUOC 6: Bao cao tong hop cho user

**Template bao cao:**

```markdown
## ML/WFO Intelligence Report — [YYYY-MM-DD]

### Cloud Train Status
- Master Job: [job_id]
- Shards: shard1=[status], shard2=[status], shard3=[status]
- Tong trials: [N] | Artifact: [da tai / chua tai]

### Champion Leaderboard (Top 10)
[Bang ranking: Model | OOS PnL | Trades | WinRate | Thr% | Kelly | MaxDD | Certified]

### Optuna Convergence Summary
[Per model: Total | Complete | Best PnL | Converged?]

### Gene Pattern Analysis
[Sniper: X model | Aggressive: Y model | Legacy Bug: Z model]

### Anomalies Detected
[List canh bao]

### Ket luan & Khuyen nghi
- Nen retrain: [list]
- Nen promote: [list]
- Bug can dieu tra: [list]
```

---

## Files quan trong can kiem tra

| File/Dir | Muc dich |
|----------|----------|
| `cloud_job_state.json` | Trang thai Cloud Jobs |
| `models_champion/*_threshold.json` | Champion genes + PnL |
| `models_champion/*_equity_curve.json` | Duong von tu quan |
| `models_champion/*_xai_importance.json` | Feature importance |
| `models/optuna_wfo_*.db` | Optuna trial history (local) |
| `models/cloud_artifacts/*/models/*.db` | DB tai tu Cloud |
| `logs/trainer_error.log` | Loi trainer |
| `autotrain_config.json` | Cau hinh lich train |

---

## Phan biet cac loai Model trong DinhSo

| Loai | Mo ta | WinRate trung binh |
|------|-------|-------------------|
| `m1/m2/m3` | 3 Region: MB/MT/MN | - |
| `match2` | Xien 2 (2 so khop) | ~24% |
| `top2` | Top 2 (2 so cao nhat) | ~1-2% |
| `match3` | Xien 3 (3 so khop) | ~2.5% |
| `center_match3` | Trung tam Xien 3 | 100% (cach tinh khac) |
| `combo2` | Combo (mixed strategy) | ~24% |
| `a_allocator` | Phan bo von | N/A |
| `m8_consensus` | Consensus voting | N/A |

---

## Rule cot loi (BAT BUOC KIEM TRA)

> **"Toan bo cac fold khong duoc lam sai lech gene ma Champion duoc train"**
>
> Evaluation logic phai giong nhau o ca 3 giai doan:
> - Inner CV (Optuna objective)
> - Outer Gate (Champion selection)
> - OOS Holdout (Final validation)
>
> Su dung ham `_evaluate_gene_on_daily_results()` cho tat ca 3 giai doan.
> Neu khong → Gene Sniper (thr_pct=99) se bi phat oan, khong co model nao duoc phong Champion.

---

## Lien ket voi cac workflow khac

| Phat hien | Chay tiep |
|-----------|-----------|
| Champions tot, can du bao | `/top10-experts` |
| Phat hien bug evaluation | `/debug` |
| Tat ca PnL am, can retrain | `/abi build cloud train` |
| Luu ket qua vao brain | `/save-brain` |
| Phan tich PnL thuc te portfolio | `/ds-pnl` |

---

## ABI v2.4 Upgrade Block

### Skill Enrichment Map
| Khi nao | Nap Skill | Section |
|---------|-----------|---------|
| Phan tich anomaly | `cm-deep-search` | Buoc 5 |
| Viet bao cao | `cm-dockit` | Buoc 6 |

### Red Flags
- Tat ca Champions co OOS PnL < 0 (Gate dang reject sai)
- Float overflow trong Optuna DB (objective function bi loi)
- WinRate = 100% voi > 500 trades (OOS leak)
- Cloud state = RUNNING sau 13+ gio (Kaggle kill, webhook mat)

### Verification Checklist
- [ ] cloud_job_state.json da reset ve IDLE sau khi download xong?
- [ ] Co Champion nao voi thr_pct=99 va kelly=0 khong (bug cu)?
- [ ] Tat ca Optuna DB top PnL co duong khong?
- [ ] WinRate=100% co giai thich hop ly khong (center model dung tinh khac)?
