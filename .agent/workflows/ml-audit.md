---
description: ML Champion Audit — Tính toán lại độc lập và so sánh thông số Gene/Champion (Sandbox Backtest)
---

# /ml-audit — Champion Gene Auditor 🔬

## Muc Dich
Cong cu "Vien Kiem Sat" doc lap: **Chay Backtest lai tu dau** voi Gene cua Champion,
sau do SO SANH (Diff) ket qua Tinh toan lai vs con so da Ghi trong JSON.
Bac bo bai oan nhung model bi danh gia sai, phat hien Leak/Overfit/Bug ham tinh toan.

**Khac biet vs /ml-analyze:**
- `/ml-analyze` → **Doc data nhanh** toa chiem tu JSON (< 1 giay, buc tranh toan canh)
- `/ml-audit`   → **Tinh lai tu dau** bang Sandbox doc lap (5-30 giay, kiem chung sau)

## Cu phap

```
/ml-audit                               → Audit toan bo Champions (chay lau hon)
/ml-audit --model MB_m3_center_match3   → Audit 1 model cu the (nhanh ~10s)
/ml-audit --recent N                    → Audit N Champions moi nhat duoc them vao
/ml-audit --anomaly                     → Chi audit cac model da bi Anomaly Detection danh co do
/ml-audit --stream match2               → Audit toan bo stream match2
```

---

## Danh Sach Cong Viec (Task List)

### NHIEM VU 1: Sandbox Backtest (Core Task)
**Muc tieu:** Tai Gene tu JSON, to lai moi truong Evaluator doc lap, chay Backtest trung thuc.

**Cac buoc cu the:**
- [ ] Load `*_threshold.json` cua model dang audit
- [ ] Trich xuat `best_gene` dict (thr_pct, kelly_fraction, max_dd_limit, max_l_streak_limit, daily_penalty, dd_penalty_mult)
- [ ] Xac dinh Region (MB/MT/MN) va Stream (match2/top2/combo2/center_match3) tu ten model
- [ ] Nap tap du lieu OOS Holdout (20% cuoi cua lich su)
  - Dung `FeatureEngineer(region=...).build_dataset()` lay toan bo data
  - Split OOS = 20% cuoi cung, TUYET DOI KHONG DUNG IN-SAMPLE
- [ ] Load XGBoost model tu `.json` hoac `.pkl`
- [ ] Chay Inference: Model predict ra xac suat cho tung ngay OOS
- [ ] Loc ngay co xac suat >= `thr_pct`-percentile (ngay duoc chon danh)
- [ ] Goi ham `_evaluate_gene_on_daily_results(daily_results, gene, win_payout, cost)` tu `base_stream_trainer`
- [ ] Thu ve: `audited_pnl`, `audited_winrate`, `audited_n_trades`, `audited_maxdd`, `audited_max_lose_streak`

### NHIEM VU 2: Diff Report (So Sanh va Danh gia)
**Muc tieu:** Doi chieu co so gay soc giua "Ghi Nhan" va "Kiem Chung".

**Bang so sanh can tao ra:**

| Metric | Recorded (JSON) | Audited (Tinh Lai) | Diff % | Status |
|--------|-----------------|--------------------|--------|--------|
| PnL (VND) | +177,441 | ??? | ??? | PASS/FAIL |
| WinRate (%) | 100.0% | ??? | ??? | PASS/FAIL |
| n_trades | 3,113 | ??? | ??? | PASS/FAIL |
| Max Drawdown | ??? | ??? | ??? | PASS/FAIL |
| Max Lose Streak | ??? | ??? | ??? | PASS/FAIL |

**Nguong danh gia:**
- `|Diff| <= 1%` → ✅ PASS (Sai so do lam tron, chap nhan duoc)
- `1% < |Diff| <= 10%` → ⚠️ WARN (Co the la logic khac nhau, can xem xet)
- `|Diff| > 10%` → ❌ FAIL (Co bug nghiem trong trong ham tinh toan hoac du lieu bi leak)

### NHIEM VU 3: Anomaly Classification (Phan loai nguyen nhan bug)
**Muc tieu:** Neu FAIL, tu dong suy luan nguyen nhan goc re.

**Cac pattern Bug can nhan dien:**

| Pattern Bug | Dau hieu | Cach kiem chung |
|-------------|---------|-----------------|
| **OOS Data Leak** | WinRate >> Thuc te, PnL cao bat thuong | Chay lai voi pure holdout, check index OOS |
| **Evaluator WinRate Bug** | WinRate=100% nhung n_trades cao, PnL thap | Dem thu cong so lan hit/allocated trong oos_log |
| **Kelly=0 Phantom** | OOS PnL duong nhung kelly=0 trong gene | Gate cu cat Kelly truoc khi luu (check lineage) |
| **center_match3 Count Bug** | WinRate=100%, moi hit duoc dem nhieu lan | Check cach dem `hit` khi 1 ngay co nhieu combo |
| **Flat Bet vs Kelly Mismatch** | PnL Recorded la flat, Audited la Kelly | Kiem tra `win_payout/cost` cua stream |
| **Negative Trade PnL** | n_trades=0 trong JSON nhung co giao dich thuc te | Loi filter `allocated` khi ghi JSON |

### NHIEM VU 4: Auto-Suggest Action
**Muc tieu:** Sau moi audit, tu dong goi y hanh dong tiep theo.

```
[FAIL] PnL Diff > 50% → GQI NGAY model nay khoi production, danh dau "CORRUPTED"
[WARN] WinRate = 100% → De xuat /debug center_match3_evaluator
[PASS] All metrics match → Danh dau "VERIFIED" trong file JSON, them truong audit_date
```

### NHIEM VU 5: Batch Audit Log
**Muc tieu:** Ghi ket qua Audit vao file de theo doi theo thoi gian.

```
docs/reports/champion_audit_YYYY-MM-DD.md   → Bao cao Markdown hang ngay
models_champion/{model}_audit.json          → Tung model co 1 file audit rieng
  {
    "audit_date": "2026-08-13",
    "status": "FAIL",       # PASS / WARN / FAIL
    "diff_pnl_pct": 45.2,
    "diff_winrate_pct": 3800,
    "audited_pnl": 1234,
    "audited_winrate": 2.5,
    "bug_pattern": "center_match3 Count Bug",
    "action": "REMOVE_FROM_PRODUCTION"
  }
```

---

## Quy Trinh Agent (AI Execution Steps)

### BUOC 0: Nap context va muc tieu
```bash
# Xac dinh --model hoac quet toan bo models_champion
# Neu chi dinh --recent N: sort by file mtime, lay N cuoi
# Neu chi dinh --anomaly: doc file anomaly_log truoc
```

### BUOC 1: Chay script Audit (Core Tool)
```bash
python -m src.scripts.audit_champion_gene --model [TEN_MODEL]
# hoac
python -m src.scripts.audit_champion_gene --all
# hoac
python -m src.scripts.audit_champion_gene --recent 5
```

### BUOC 2: Doc ket qua Audit va trinh bay
- Hien thi bang Diff (Recorded vs Audited) cho tung model
- Goi cac FAIL: in ro bug pattern nao duoc nhan dien
- Goi cac WARN: de xuat next step

### BUOC 3: Update Audit JSON
- Ghi ket qua vao `models_champion/{model}_audit.json`
- Neu FAIL: them truong `"production_safe": false`
- Neu PASS: them truong `"production_safe": true, "audit_date": "..."`

### BUOC 4: Khuyen nghi hanh dong
```markdown
### Ket qua Audit [YYYY-MM-DD]
- FAIL: MB_m3_center_match3 — WinRate 100% la BUG, PnL thuc 2.5% → DE XUAT XOA
- PASS: MB_m1_combo2 — All metrics match ± 0.5%
- WARN: MB_m2_match2 — PnL diff 8.3%, co the do su khac biet flat/kelly
```

---

## Script can tao moi

### [NEW] `src/scripts/audit_champion_gene.py`
Script chay doc lap:
1. Nhan tham so: `--model`, `--all`, `--recent N`, `--anomaly`, `--stream`
2. Import `BaseStreamTrainer._evaluate_gene_on_daily_results` qua monkey-patch (khong can khoi tao full trainer)
3. Load data qua `FeatureEngineer.build_dataset()`
4. Chay Backtest Sandbox
5. Xuat Diff Report
6. Ghi audit log

### [NEW] `src/pipeline/daily_champion_auditor.py`
Daemon script chay tu dong:
1. Theo doi thu muc `models_champion/` (watchdog hoac polling)
2. Khi co file `*_threshold.json` moi → Tu dong kich hoat audit cho model do
3. Neu FAIL → Gui Telegram Alert
4. Ghi vao log tap trung `docs/reports/auto_audit.log`

---

## Files tao ra / sua doi

| File | Loai | Muc dich |
|------|------|----------|
| `src/scripts/audit_champion_gene.py` | [NEW] | Core audit script |
| `src/pipeline/daily_champion_auditor.py` | [NEW] | Auto-audit daemon |
| `models_champion/*_audit.json` | [GENERATED] | Ket qua audit per-model |
| `docs/reports/champion_audit_*.md` | [GENERATED] | Bao cao hang ngay |

---

## Lien Ket Workflow

| Truoc do | Sau khi audit |
|----------|--------------|
| `/ml-analyze` phat hien Anomaly | → `/ml-audit --anomaly` kiem chung |
| `/ml-audit` bao FAIL | → `/debug` tim nguyen nhan |
| `/ml-audit` bao PASS | → `/top10-experts` chay du bao |
| Daily auto-audit ket qua FAIL | → Telegram Alert → `/debug` |

---

## Ghi Chu Ky Thuat (Technical Notes)

### Cach lay OOS data chuan xac
```python
# TUYET DOI KHONG DUNG random split - phai dung Time-Based split
df = fe.build_dataset(region_code="MB")
split_idx = int(len(df) * 0.8)
df_oos = df.iloc[split_idx:]   # 20% cuoi cung theo thoi gian
```

### Cach monkey-patch _evaluate_gene_on_daily_results
```python
# Khong can khoi tao full trainer, chi lay ham eval
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
evaluator = BaseStreamTrainer.__new__(BaseStreamTrainer)
evaluator.stream_name = "match2"  # hoac lay tu ten model
result = evaluator._evaluate_gene_on_daily_results(daily_results, gene, win_payout, cost)
```

### Cac hang so can biet
- `INITIAL_BANKROLL`: import tu `src.config.gene_schema`
- `win_payout/cost` cua tung stream: xem trong config hoac `autotrain_config.json`
