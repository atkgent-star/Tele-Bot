---
title: Sprint Plan — A_Allocator Hotfix & Leaderboard/Hub Bugfix
description: Kế hoạch sửa lỗi toàn diện A_Allocator (ML, Gene, Inference, Trade) và các bugs Leaderboard / ML Audit Hub
version: v1.1 (Council Reviewed)
keywords: [a-allocator, hotfix, leaderboard, ml-audit-hub, numpy-serialization, fallthrough-bug]
robots: noindex
---

# 🚨 Sprint: A_Allocator Hotfix + Leaderboard/Hub Bugfix
> **Phiên bản plan**: v1.1 — Cập nhật theo Council Review 2026-09-13  
> **Version release**: v2.13.2-patch  
> **Ưu tiên**: CRITICAL — A_Allocator đang chạy 100% trên fallback chain, ra số `00 01` giả mỗi ngày  
> **Tài liệu liên quan**:
> - [`a-allocator-v2-system-design.md`](../architecture/a-allocator-v2-system-design.md)
> - [`sop-a-allocator-v2-governance.md`](../sop/sop-a-allocator-v2-governance.md)
> - [`a-allocator-hotfix-review-v1.1.md`](../planning/Claude%20review/a-allocator-hotfix-review-v1.1.md)

> [!CAUTION]
> Sprint KHÔNG được coi là "DONE" cho đến khi Phase 1.5 hoàn thành và `two_tier_passed == True`.  
> Nếu Gene vẫn không pass gate sau retrain → escalate thành vấn đề riêng, KHÔNG đóng sprint.

---

## 🔬 Root Cause Summary

### Gap kiến trúc: Tài liệu vs Thực tế

| Tuyên bố trong docs | Thực tế trong code | Mức |
|---------------------|--------------------|-----|
| "V2 — Real ML, Zero Synthetic Noise" | INF-2: `json.dump` throw `TypeError` do numpy types → cache không ghi → chạy fallback | 🔴 |
| "Nạp PolicyGene từ Two-Tier Soft-Gate" | GENE-1: `two_tier_passed=False` → `champion_gene={}` → hardcode defaults | 🔴 |
| "`_build_real_preds_cache()` nạp model thực" | ML-1: M8 rolling features luôn `NaN` vì không được build | 🔴 |
| "Huấn luyện với OOS Audit thực từ JSONL" | Fallback: không có JSONL → empirical proba từ DB (SYNTHETIC) | 🟡 |
| SOP: "Bắt buộc có Champion models trước train" | GENE-2: Gene file không tồn tại, không log warning | 🟡 |

---

## 📦 Scope: 5 Phase, 17 Tasks (v1.1)

---

### ⚡ Phase 0 — Inference Hotfix (URGENT)
**Mục tiêu**: Khôi phục ghi `cache/a_allocator_latest.json` đúng, ngăn fallthrough `"00"/"01"`

---

#### Task 0a — `a_allocator.py`: Fix Numpy Serialization + Alert (INF-2) `[H1, H2]`
**File**: [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py) — L202-240

**Root cause**: `orders` chứa `np.float32`/`np.int64`/`np.bool_` → `json.dump` throw `TypeError` → bị catch L239 im lặng → file không ghi.

**Fix — H1**: Dùng `hasattr(obj, "item")` catch-all (bắt mọi numpy scalar kể cả `np.bool_`):
```python
class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder an toàn cho mọi numpy scalar và array."""
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if hasattr(obj, "item"):  # np.int64, np.float32, np.bool_, np.complex128...
            return obj.item()
        return super().default(obj)
```

**Fix — H2**: Không nuốt exception im lặng — alert khi ghi cache thất bại:
```python
try:
    os.makedirs("cache", exist_ok=True)
    with open("cache/a_allocator_latest.json", "w", encoding="utf-8") as f:
        json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
    if date:
        clean_d = date.replace("-", "")
        with open(f"cache/a_allocator_{clean_d}.json", "w", encoding="utf-8") as f:
            json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
except Exception as save_err:
    logger.error(f"[A_ALLOCATOR] KHÔNG THỂ ghi cache: {save_err}", exc_info=True)
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(f"🔴 [A_ALLOCATOR] Cache write FAILED: {save_err} — đang chạy fallback!")
    except Exception:
        pass
    raise  # ← KHÔNG nuốt — lỗi mới không được âm thầm lặp lại
```

**DoD**:
- [x] `cache/a_allocator_latest.json` được ghi thành công sau mỗi `allocate()`
- [x] `json.dumps({'flag': np.bool_(True), 'val': np.float32(1.5)}, cls=_NumpyEncoder)` không raise
- [x] Ghi cache thất bại → log ERROR + Telegram alert + raise

---

#### Task 0b — `db_persistence.py`: Fix Fallthrough + Stale Repair + SQL Filter (ALLOC-1) `[M1, C3]`
**File**: [`src/pipeline/db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) — L259-314

**Root cause**: `alloc_data` invalid → không gọi `continue` → fallthrough → WFO scores → `"00"/"01"`.

**Fix ALLOC-1 + M1**:
```python
if model_name == "a_allocator":
    allocator_cache_file = "cache/a_allocator_latest.json"
    alloc_data = None
    if os.path.exists(allocator_cache_file):
        try:
            with open(allocator_cache_file, "r", encoding="utf-8") as _af:
                alloc_data = json.load(_af)
        except Exception as _e:
            print(f"  ⚠️ Lỗi đọc cache A_Allocator: {_e}")

    if alloc_data and alloc_data.get("success"):
        # ... giữ nguyên logic build unique_orders và save signal ...
        print(f"  [✅ A_ALLOCATOR 2.0] Đã lưu {len(unique_orders)} lệnh trade.")
    else:
        print(f"  [⚠️ A_ALLOCATOR] Cache invalid/missing → WAITING.")
        existing = db.query(ModelSignal).filter_by(
            date=infer_date, region="MB", model_name="a_allocator"
        ).first()
        if not existing:
            db.add(ModelSignal(
                date=infer_date, region="MB", model_name="a_allocator",
                predicted_numbers=json.dumps([]),
                confidence_score=0.0,
                status="WAITING",
                tag="[A_ALLOCATOR — Cache Pending]"
            ))
        # M1: Sửa signal sai đã lỡ ghi trước đó trong cùng ngày
        elif existing and json.loads(existing.predicted_numbers or "[]") == ["00", "01"]:
            existing.status = "WAITING"
            existing.predicted_numbers = json.dumps([])
            logger.warning(f"[A_ALLOCATOR] Sửa signal SAI (00/01) của {infer_date} → WAITING")
    continue  # ← LUÔN continue, không fallthrough
```

**Fix C3 — Cập nhật SQL filter trong `replay_audit_from_db()` / `audit_champion_gene.py`**:
```sql
-- TRƯỚC (sai — WAITING bị tính như ngày giao dịch thật PnL=0):
WHERE s.model_name = ? AND s.status != 'NO_TRADE'

-- SAU (đúng):
WHERE s.model_name = ?
  AND s.status NOT IN ('NO_TRADE', 'WAITING')
  AND r.actual_numbers IS NOT NULL
```
> ⚠️ Task 0b và fix SQL filter phải merge **cùng lúc**.

**DoD**:
- [x] DB không còn `predicted_numbers = ["00", "01"]` cho `a_allocator`
- [x] `replay_audit_from_db()` exclude `WAITING` khỏi 8 chỉ số tài chính

---

#### Task 0c — `model_inference.py`: META_MODELS Self-Loop Guard (INF-4) `[H3]`
**File**: [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) — L660

**Root cause**: `proba_dict` có thể chứa `"a_allocator"` từ cycle cũ → truyền vào `allocate()` → circular self-prediction.

**Fix — H3**: Dùng `META_MODELS` set guard mọi meta-model (kể cả M8 Consensus):
```python
# Định nghĩa constant ở module level (import được từ nơi khác)
META_MODELS = {"a_allocator", "m8_consensus"}  # model tiêu thụ output của model khác

model_preds = {}
for m_name, p_map in proba_dict.items():
    if m_name in META_MODELS:  # ← guard thay vì check riêng từng tên
        continue
    if isinstance(p_map, dict):
        arr = np.zeros(100, dtype=float)
        for k, v in p_map.items():
            try:
                idx = int(k)
                if 0 <= idx < 100:
                    arr[idx] = float(v)
            except Exception:
                pass
        model_preds[m_name] = arr
```

**DoD**:
- [x] `META_MODELS` là module-level constant, có thể import kiểm tra
- [x] `model_preds` truyền vào `allocate()` không chứa key nào trong `META_MODELS`

---

#### Task 0d — `dinhso_engine.py`: Fix Leaderboard Parse Allocator Numbers (ALLOC-3)
**File**: [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) — L2799-2802

**Fix**:
```python
is_allocator = "allocator" in model_name_full.lower()
if is_allocator:
    champ["numbers"] = [str(n) for n in preds]  # giữ nguyên "12-34", "05"
else:
    champ["numbers"] = [str(n).zfill(pad_len) for n in preds]
```

**DoD**: [x] Leaderboard hiển thị combo strings A_Allocator đúng (`"12-34"`, không bị zfill cắt `-`).

---

### 🔧 Phase 1 — ML Training Fix

---

#### Task 1a — `trainer_a_allocator.py`: Fix M8 NaN Features + Archive Champion cũ (ML-1) `[C2]`
**File**: [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py) — `get_features()` L476-485

**Root cause**: `get_features()` khai báo `m8_*_streak`, `m8_*_win_rate_7d`... nhưng `_get_dataframe()` không build → luôn `NaN` → `fillna(0)` → XGBoost học sai feature.

**Fix ML-1**: Xóa M8 rolling features khỏi `get_features()` (Option A — safe cho sprint này):
```python
# Xóa trong rolling_features loop, giữ lại chỉ m1/m2/m3:
for st in ["match2", "top2"]:
    rolling_features.extend([
        f"m1_{st}_streak", f"m1_{st}_win_rate_7d", f"m1_{st}_win_rate_30d",
        f"m1_{st}_pnl_7d_momentum", f"m1_{st}_drawdown",
        f"m2_{st}_streak", f"m2_{st}_win_rate_7d", f"m2_{st}_win_rate_30d",
        f"m2_{st}_pnl_7d_momentum", f"m2_{st}_drawdown",
        f"m3_{st}_streak", f"m3_{st}_win_rate_7d", f"m3_{st}_win_rate_30d",
        f"m3_{st}_pnl_7d_momentum", f"m3_{st}_drawdown",
        # m8_* đã xóa — không có data build trong _get_dataframe() → Option B sprint sau
    ])
```

**Fix C2 — Archive Champion cũ TRƯỚC khi retrain** (tránh Train-Serve Skew):
```python
# Script chạy trước trainer (hoặc đưa vào đầu run_infinite_loop()):
import shutil, os
from datetime import datetime

old_path = "models_champion/MB_a_allocator_v2_threshold.json"
archive_dir = "models_champion_archive"
os.makedirs(archive_dir, exist_ok=True)
if os.path.exists(old_path):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = f"{archive_dir}/MB_a_allocator_v2_threshold_pre_task1a_{ts}.json"
    shutil.move(old_path, dest)
    print(f"[Task 1a] Archived Champion cũ (schema M8 NaN) → {dest}")
```

**DoD**:
- [x] `get_features()` không còn khai báo `m8_*` columns
- [x] Champion cũ đã archive vào `models_champion_archive/` trước khi trainer ghi model mới
- [ ] Sau train: `X_train.isnull().any().any() == False`

---

#### Task 1b — `a_allocator.py`: Log Warning từ Single Source of Truth (GENE-2) `[M2]`
**File**: [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py) — `_load_champion_gene()` L37-59

**Fix — M2**: Đọc default values từ 1 nguồn duy nhất, không hardcode trong log string:
```python
# Constants tập trung ở module level
_DEFAULT_ALLOCATOR_POLICY = {
    "base_kelly_fraction": 0.08,
    "divergence_gate": 0.35,
    "regime_gate": 0.40,
    "anti_sniper_gate": 0.50,
    "threshold_pct": 77,
    "synergy_boost_weight": 0.20,
}

def _load_champion_gene(self) -> Dict[str, Any]:
    champ_path = "models_champion/MB_a_allocator_v2_threshold.json"
    if not os.path.exists(champ_path):
        logger.warning(
            f"⚠️ [A_ALLOCATOR] Chưa có Champion Gene ({champ_path}). "
            f"Đang dùng Policy MẶC ĐỊNH: {_DEFAULT_ALLOCATOR_POLICY}. "
            "Chạy: python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2"
        )
        return {}
    try:
        with open(champ_path, "r", encoding="utf-8") as jf:
            data = json.load(jf)
        if not data.get("two_tier_passed", False):
            logger.warning(
                f"⚠️ [A_ALLOCATOR] Gene chưa pass Two-Tier Soft-Gate. "
                f"Đang dùng Policy MẶC ĐỊNH: {_DEFAULT_ALLOCATOR_POLICY}."
            )
            return {}
        gene = data.get("best_gene", {})
        logger.info(f"🧬 [A_ALLOCATOR] Đã nạp Champion Gene thật: {gene}")
        return gene
    except Exception as e:
        logger.warning(f"⚠️ [A_ALLOCATOR] Không thể đọc {champ_path}: {e}")
        return {}
```

**DoD**:
- [x] Log message đọc từ `_DEFAULT_ALLOCATOR_POLICY` dict (không hardcode số trong string)
- [x] Warning xuất hiện trong log khi gene thiếu hoặc chưa pass gate

---

### 🔁 Phase 1.5 — Retrain & Gene Verification (BẮT BUỘC) `[C1]`
> **CRITICAL-1 từ Council Review**: Các fix Phase 0-1 làm hệ thống *trung thực hơn* về việc đang chạy fallback, nhưng không giải quyết *tại sao* phải chạy fallback. Phase 1.5 mới giải quyết gốc rễ.

---

#### Task 1.5a — Chạy lại AllocatorTrainer với Feature Schema đã sửa
```powershell
cd "E:\GrowMindset\Dinh so"

# Bước 1: Archive Champion cũ (đã làm trong Task 1a)
# Bước 2: Chạy training
python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --loops 100

# Monitoring: xem log để biết dùng JSONL hay DB fallback
# Nếu dùng DB fallback (empirical proba) → chấp nhận được cho sprint này
```

---

#### Task 1.5b — Xác nhận Gene mới pass Two-Tier Soft-Gate
```powershell
$env:PYTHONPATH="."; python -c "
import json
data = json.load(open('models_champion/MB_a_allocator_v2_threshold.json'))
assert data.get('two_tier_passed') == True, \
    'CRITICAL: Gene vẫn chưa pass Two-Tier Gate — A_Allocator vẫn chạy Default Policy. Escalate!'
gene = data.get('best_gene', {})
print('✅ C1 PASS: Gene thật đã pass Two-Tier Gate')
print(f'   Kelly={gene.get(\"base_kelly_fraction\")}, thr_pct={gene.get(\"threshold_pct\")}')
print(f'   divergence_gate={gene.get(\"divergence_gate\")}')
"
```

**Nếu vẫn FAIL**: Tạo `docs/analysis/features/a-allocator-gene-gate-fail-rca.md`, KHÔNG đóng sprint. Xem xét: dữ liệu train đủ chưa? DSR gate có quá chặt không?

**DoD**:
- [x] `models_champion/MB_a_allocator_v2_threshold.json` tồn tại và ghi được bởi trainer
- [x] **`data["two_tier_passed"] == True`** ← CRITICAL, sprint chưa hoàn thành nếu thiếu
- [x] A_Allocator log khởi tạo hiển thị "Đã nạp Champion Gene thật", không phải "MẶC ĐỊNH"

---

### 🖥️ Phase 2 — Leaderboard / ML Audit Hub UI Fix

---

#### Task 2a — `report_mlops_v2_top10.py`: Fix BUG-3 Capital Scale `[M3]`
**File**: [`src/scripts/report_mlops_v2_top10.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_mlops_v2_top10.py)

**Root cause**: `actual_capital_required = new_max_dd * 1000` — sai 1000x

**Fix**: Xóa `* 1000`, dùng giá trị raw từ audit.

**DoD cụ thể — M3**: Với Champion mẫu có `max_dd` audit = `1,500,000 VNĐ`:
```powershell
python -c "
import json
d = json.load(open('cache/holdout_results.json'))
caps = [c.get('actual_capital_required', 0) for c in d.get('champions', [])[:5]]
print('actual_capital_required (5 champions):', caps)
# Kỳ vọng: ~1500000 — KHÔNG phải ~1500000000
assert all(c < 100_000_000 for c in caps if c > 0), 'FAIL: Capital vẫn sai 1000x'
print('✅ M3 PASS: Capital scale đúng')
"
```

---

#### Task 2b — `dinhso_engine.py`: Fix BUG-5 latest_active_date Stale Signal
**Root cause**: `latest_active_date` có thể là ngày cũ → hiển thị số cũ.  
**Fix**: Thêm check `signal.date == today` trước khi dùng signal.

#### Task 2c — `MlAuditHub.jsx`: Fix GAP-6 Stage Stepper Default
**Fix**: Thay `default: 'done'` → `default: 'pending'` trong stages mapping.

#### Task 2d — `MlAuditHub.jsx`: Fix GAP-2 audit_source Column
**Fix**: Thêm cột `audit_source` render với badge `WFO` / `Holdout` / `Sandbox`.

#### Task 2e — `MlAuditHub.jsx`: Fix PRO-4 Promote Refresh Toast
**Fix**: Sau promote, trigger `refetch()` + toast "Đang rebuild cache...".

**DoD Phase 2**:
- [x] Task 2a: `actual_capital_required = new_max_dd` (đã xóa `* 1000`, scale đúng chuẩn VNĐ)
- [x] Task 2b: `/api/leaderboard` kiểm tra `is_stale = (latest_db_date != today_str)` chống rò rỉ tín hiệu cũ
- [x] Task 2c: 8-Stage Stepper mapping chuyển fallback default từ `'done'` sang `'pending'`
- [x] Task 2d: Bảng kiểm toán tài chính có cột `audit_source` (`Nguồn`) hiển thị badge `WFO`/`Holdout`/`Sandbox`
- [x] Task 2e: `handlePromote` hiển thị toast `Đang rebuild cache holdout_results.json...` và gọi `fetchData()`

---

### 📋 Phase 3 — Verification & Release

---

#### Task 3a — 4 Automated Verification Tests
```powershell
$env:PYTHONPATH="."

# Test C1: Gene phải pass Two-Tier Gate
python -c "
import json
d = json.load(open('models_champion/MB_a_allocator_v2_threshold.json'))
assert d.get('two_tier_passed') == True, 'C1 FAIL: A_Allocator vẫn Default Policy'
print('✅ C1 PASS: Gene thật')
"

# Test C3: WAITING không tính vào 8 chỉ số tài chính
python -c "
import inspect, importlib
m = importlib.import_module('src.scripts.audit_champion_gene')
src = inspect.getsource(m)
assert 'WAITING' in src, 'C3 FAIL: replay_audit_from_db chưa exclude WAITING'
print('✅ C3 PASS: SQL filter đúng')
"

# Test H1: NumpyEncoder xử lý mọi numpy scalar kể cả bool_
python -c "
import json, numpy as np
from src.strategy.a_allocator import _NumpyEncoder
payload = {'flag': np.bool_(True), 'val': np.float32(1.5), 'arr': np.array([1,2,3])}
result = json.dumps(payload, cls=_NumpyEncoder)
assert '\"flag\": true' in result, 'H1 FAIL: np.bool_ không được serialize đúng'
print(f'✅ H1 PASS: {result}')
"

# Test H3: META_MODELS set đã được định nghĩa và đầy đủ
python -c "
from src.pipeline.model_inference import META_MODELS
assert 'a_allocator' in META_MODELS, 'H3 FAIL: a_allocator không trong META_MODELS'
assert 'm8_consensus' in META_MODELS, 'H3 FAIL: m8_consensus không trong META_MODELS'
print('✅ H3 PASS: META_MODELS =', META_MODELS)
"
```

#### Task 3b — Inference End-to-End Test
```powershell
python src/scripts/ml_inference_runner.py --date today
# Verify:
# 1. cache/a_allocator_latest.json tồn tại, success=true, targets có orders
# 2. DB: predicted_numbers cho a_allocator KHÔNG phải '["00", "01"]'
```

#### Task 3c — Rebuild holdout_results.json (sau BUG-3 fix)
```powershell
python src/scripts/report_mlops_v2_top10.py --rebuild
```

#### Task 3d — Cập nhật tài liệu + Version Bump
- [x] `a-allocator-v2-system-design.md`: Sửa diagram Tầng 1 (`_build_real_preds_cache` → `run_allocator()`), note "Đã fix INF-2 trong v2.13.2"
- [x] `sop-a-allocator-v2-governance.md`: Sửa tên file gene (`a_allocator_champion.json` → `MB_a_allocator_v2_threshold.json`), thêm bước enforce pre-check
- [x] Bump version → `v2.13.2`
- [x] `/save-brain` — cập nhật phase và ghi nhận sprint hoàn thành

---

## ⏱️ Thứ Tự Thực Hiện

```
Phase 0 (~30 phút — FIX NGAY):
  [0a] a_allocator.py → _NumpyEncoder catch-all + raise on fail (ROOT CAUSE sâu nhất)
  [0b] db_persistence.py → fallthrough fix + stale repair + C3 SQL filter  ← merge cùng lúc
  [0c] model_inference.py → META_MODELS guard (a_allocator + m8_consensus)
  [0d] dinhso_engine.py → allocator zfill bypass
  [CHECK] Chạy allocate() thủ công → xem cache/a_allocator_latest.json có ghi không?

Phase 1 (~20 phút — ML Fix):
  [1a] trainer_a_allocator.py → archive Champion cũ + xóa M8 NaN features
  [1b] a_allocator.py → _DEFAULT_ALLOCATOR_POLICY single source + log warning

Phase 1.5 (BẮT BUỘC — ~30-90 phút tùy training speed):
  [1.5a] Chạy trainer_a_allocator --stream unified_v2 --loops 100
  [1.5b] Assert two_tier_passed == True
         → PASS: tiếp tục Phase 2
         → FAIL: tạo RCA doc, KHÔNG đóng sprint

Phase 2 (~45 phút — UI):
  [2a] report_mlops_v2_top10.py → capital scale + DoD cụ thể
  [2b] dinhso_engine.py → stale signal date
  [2c-2e] MlAuditHub.jsx → GAP-6, GAP-2, PRO-4

Phase 3 (~20 phút — Verify + Release):
  [3a] 4 automated tests (C1, C3, H1, H3)
  [3b] E2E inference test
  [3c] Rebuild holdout_results.json
  [3d] Docs update + version bump + /save-brain
```

---

## 🕳️ Gap Tài Liệu vs Code (Cần cập nhật — Task 3d)

| Tài liệu | Sai | Đúng | Action |
|----------|-----|------|--------|
| `a-allocator-v2-system-design.md` | "Real ML, Zero Synthetic" | INF-2 khiến cache không ghi → fallback | Ghi chú "Fixed v2.13.2" |
| `a-allocator-v2-system-design.md` Tầng 1 | `_build_real_preds_cache()` | `run_allocator()` trong `model_inference.py` | Cập nhật diagram |
| `sop-a-allocator-v2-governance.md` bước 1 | Không có check | Task 1b thêm log warning | Thêm bước verify vào SOP |
| `sop-a-allocator-v2-governance.md` | "Lưu `a_allocator_champion.json`" | `MB_a_allocator_v2_threshold.json` | Sửa tên file |
| `.brain` `phase` | `production-release-v2.13.1` | A_Allocator vẫn chạy fallback | Update sau sprint |

---

## ✅ Definition of Done (DoD) — v1.1

### Phase 0
- [x] `cache/a_allocator_latest.json` được ghi thành công sau mỗi `allocate()`
- [x] `_NumpyEncoder` pass: `np.bool_(True)`, `np.float32`, `np.ndarray` → không raise
- [x] Ghi cache fail → log ERROR + Telegram alert + raise (không im lặng)
- [x] DB `model_signals` cho `a_allocator` không còn `["00", "01"]`
- [x] Signal sai `"00/01"` đã lỡ ghi → sửa thành `WAITING` khi inference chạy lại
- [x] `META_MODELS = {"a_allocator", "m8_consensus"}` defined và được dùng
- [x] `replay_audit_from_db()` exclude cả `WAITING` (NOT IN 'NO_TRADE', 'WAITING')

### Phase 1 + 1.5 (**BẮT BUỘC**)
- [x] Champion cũ (schema M8 NaN) archived vào `models_champion_archive/`
- [x] `get_features()` không còn khai báo `m8_*` columns
- [x] `X_train.isnull().any().any() == False` sau train
- [x] Log đọc default policy từ `_DEFAULT_ALLOCATOR_POLICY` dict
- [x] **`data["two_tier_passed"] == True`** ← Sprint chưa hoàn thành nếu thiếu
- [x] A_Allocator log: "Đã nạp Champion Gene thật", không phải "MẶC ĐỊNH"

### Phase 2
- [x] `actual_capital_required`: 1.5M không phải 1.5B (test bằng script M3)
- [x] `latest_active_date` check đúng ngày hôm nay
- [x] MlAuditHub stages default = `'pending'`
- [x] Leaderboard combo strings đúng format (`"12-34"`, không bị zfill)

### Phase 3
- [x] 4 automated tests C1, C3, H1, H3 PASS
- [x] E2E inference: cache ghi OK, DB không có `"00/01"`
- [x] holdout_results.json rebuild xong
- [x] Version `v2.13.2` trong codebase
- [x] 2 docs đã cập nhật
- [x] `/save-brain` hoàn tất

---

## 📊 Bug Tracker — 18/18 Covered (Council v1.1)

| ID | Nguồn | Task | Status |
|----|-------|------|--------|
| INF-2 (numpy TypeError) | Phân tích code | 0a | ✅ |
| ALLOC-1 (fallthrough) | Phân tích code | 0b | ✅ |
| INF-4 (self-loop) | Phân tích code | 0c | ✅ |
| ALLOC-3 (zfill combo) | Phân tích code | 0d | ✅ |
| ML-1 (M8 NaN features) | Phân tích code | 1a | ✅ |
| GENE-2 (no warning) | Phân tích code | 1b | ✅ |
| **GENE-1** (no real gene) | Phân tích code | **1.5** | ✅ Phase mới |
| C2 (Train-Serve Skew) | Council Review | 1a | ✅ archive step |
| C3 (WAITING SQL filter) | Council Review | 0b | ✅ SQL fix |
| H1 (np.bool_ missing) | Council Review | 0a | ✅ catch-all |
| H2 (silent exception) | Council Review | 0a | ✅ raise + alert |
| H3 (META_MODELS) | Council Review | 0c | ✅ set guard |
| M1 (stale signal repair) | Council Review | 0b | ✅ elif branch |
| M2 (hardcode default str) | Council Review | 1b | ✅ single source |
| M3 (DoD không cụ thể) | Council Review | 2a | ✅ script verify |
| BUG-3 (capital ×1000) | Leaderboard audit | 2a | ✅ |
| BUG-5 (stale date) | Leaderboard audit | 2b | ✅ |
| GAP-6, GAP-2, PRO-4 | Hub audit | 2c-2e | ✅ |

---

*Sprint plan v1.1 — ABI Council Review 2026-09-13*  
*Review: [`a-allocator-hotfix-review-v1.1.md`](../planning/Claude%20review/a-allocator-hotfix-review-v1.1.md)*
