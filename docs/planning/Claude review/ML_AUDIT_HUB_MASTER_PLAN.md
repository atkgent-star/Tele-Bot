# 🎯 MASTER EXECUTION PLAN: `/ml-analyze` ↔ `/ml-audit` ↔ Backtest Hub
## Bản Hợp Nhất — Sẵn Sàng Cho Agent Code (v1.3)

> **Ngày:** 2026-08-27
> **Nguồn:** Root Cause Analysis gốc + Deep Audit (9 Gap) — Hội đồng hợp nhất, khử trùng lặp, sắp thứ tự phụ thuộc, lấp các khoảng trống chưa có fix
> **Định dạng:** Mỗi Task có File, Hành động, Code spec, Acceptance Criteria, Dependency — agent có thể thực thi tuần tự không cần hỏi lại

---

## 🔴 PHÁT HIỆN QUAN TRỌNG NHẤT CỦA HỘI ĐỒNG

**Chỉ 2/7 "lỗi cốt tử" được liệt kê trong Root Cause Analysis (Mục 2B) có Proposed Change tương ứng.**

| Lỗi Cốt Tử (từ Root Cause Analysis) | Có Fix Trong Proposed Changes? |
|---|:---:|
| 1. Lack of EV Filtering | ✅ Có |
| 2. Top3 bao trọn 10 càng | ✅ Có |
| 3. **Lookahead Bias & Rò Rỉ The Vault** (thiếu `shift(1)`, PCA fit toàn bộ, DB Fallback nạp cả Vault) | ❌ **KHÔNG có** |
| 4a. **Combo2 payout tính sai** (15x đơn lẻ thay vì C(n,2)×10x) | ❌ **KHÔNG có** |
| 4b. **Base Rate lệch thang** (dùng chung `P_abs=0.60` cho mọi stream) | ❌ **KHÔNG có** |
| 4c. **Thiếu Calibration** (Platt/Isotonic khi `scale_pos_weight=999`) | ❌ **KHÔNG có** |
| 4d. **Train-Serve Skew** (`LabelEncoder` lúc train vs `pd.get_dummies` lúc inference) | ❌ **KHÔNG có** |

Kế hoạch gốc chẩn đoán đúng bệnh nhưng chỉ kê đơn cho 2/7 bệnh. Plan hợp nhất này **bổ sung Phase 2B** để lấp đầy 5 lỗ hổng còn lại — nếu bỏ qua, `RealityGapEvaluator` dù đã hết random mock vẫn sẽ cho kết quả **sai vì chính công thức PnL/payout bên dưới nó vẫn lỗi**.

**Xác nhận toán học Combo2 bug (đã verify):** Đặt Combo2 trên 5 số → C(5,2)=10 cặp. Cách tính sai: `15x - 1 = +14/lệnh`. Cách tính đúng: `9 (thắng 1 cặp) - 9 (thua 9 cặp) = 0/lệnh`. Chênh lệch +14 đơn vị/lệnh — khớp chính xác với mô tả "thổi phồng PnL +47M" trong tài liệu gốc.

---

## 🟡 3 VẤN ĐỀ NHẤT QUÁN KIẾN TRÚC CẦN XỬ LÝ SONG SONG

### V1 — Payout Số Liệu Bị Viết Lặp 2 Nơi (Rủi Ro Drift)

Ground Truth Mandate (Combo2 1:10, Combo3 1:40, Match2 23:80, Top2 1:70) **khớp chính xác** với `payout_config.json` đã thiết lập ở WFO Data Layer Addendum trước đó — tin tốt. Nhưng đang được viết **lặp lại dạng prose** thay vì tham chiếu 1 nguồn. Nếu sau này update 1 chỗ mà quên chỗ kia, 2 nguồn lệch nhau mà không ai phát hiện.

→ **Fix:** `reality_gap_evaluator.py` và `combinatorial_portfolio_engine.py` phải **đọc payout từ `payout_config.json`**, không hardcode số trong code hoặc docstring. Bổ sung `top3_real_payout` (400:23 ≈ 17.4x, phân biệt với `top3_payout` proxy 9.8x đã có) vào config này vì tài liệu gốc thảo luận nhiều về Top3/3-Càng nhưng Ground Truth Mandate lại thiếu định nghĩa payout thật cho nó.

### V2 — A_Allocator Dùng CPCV, Xung Đột Với WFOSplitter Đã Sealed

Tài liệu nhắc "180 ngày CPCV và The Vault" cho A_Allocator — đây là phương pháp split **khác** với `WFOSplitter` (Expanding Window) đã được đánh dấu `@final`/SEALED làm nguồn split DUY NHẤT trong toàn bộ codebase (WFO Sprint v2.0, Task 5). Đây là vấn đề đã được Hội đồng cảnh báo ở review trước (PCA/A_Allocator plan) — nay được xác nhận là bug thật ("PCA fit trên toàn bộ dữ liệu không cách ly Train/Val").

→ **Fix nằm trong Phase 2B-1** bên dưới: A_Allocator phải dùng `WFOSplitter`, PCA phải fit lại theo từng fold.

### V3 — Hai Khái Niệm "Audit" Dễ Nhầm Lẫn

`_oos_audit.jsonl` (per-trade log, sinh lúc training WFO) và `*_audit.json` (verdict tổng hợp, sinh lúc Promotion Gate) là **2 artifact khác nhau hoàn toàn** nhưng đặt tên gần giống nhau. Agent code cần phân biệt rõ khi implement — không được nhầm lẫn đọc nhầm file.

→ Quy ước đặt tên rõ trong toàn bộ Task bên dưới: gọi `_oos_audit.jsonl` là **"Trade Log"**, gọi `*_audit.json` là **"Promotion Verdict"**.

---

## 📋 PHASE 0 — PREREQUISITES (Không phụ thuộc gì, làm trước tiên)

### Task 0.1 — Centralize Payout Config

**File:** `payout_config.json` (đã tồn tại từ Data Layer Addendum)

```json
{
  "match2_cost": 23000, "match2_payout": 80000,
  "top2_cost": 10000,   "top2_payout": 700000,
  "combo2_cost": 1000,  "combo2_payout": 10000,
  "combo3_cost": 1000,  "combo3_payout": 40000,
  "top3_cost": 23000,   "top3_payout": 400000,
  "top3_cost_note": "3-Càng thật, KHÁC top3_payout_proxy dùng cho training threshold scan"
}
```

**Acceptance:** File tồn tại, có đủ 5 stream × (cost, payout). Không còn hardcode payout number trong bất kỳ `.py` file nào sẽ sửa ở Phase sau (`grep -rn "70000\|80000\|10x\|15x" src/strategy/ src/scripts/` phải rỗng sau khi hoàn thành toàn bộ plan).

**Dependency:** Không có — làm đầu tiên.

---

### Task 0.2 — Vá `TRAINER_SCRIPT_MAP` (Đứt Gãy Giao Bài #1)

**File:** `src/dinhso_engine.py`

```python
TRAINER_SCRIPT_MAP.update({
    "m3_center_top3":   "src/strategy/trainers/trainer_center_top3.py",
    "m3_center_match3": "src/strategy/trainers/trainer_center_match3.py",
})
```

**Acceptance:** `test_dispatcher_script_map_complete` (Test 5 trong plan gốc) pass — mọi model trong `autotrain_config.json["models"]` có script tương ứng.

**Dependency:** Không có — độc lập, làm song song Task 0.1.

---

## 📋 PHASE 1 — ENGINE LAYER (Sandbox Backtest & Allocator)

### Task 1.1 — Xóa Random Mock Trong `RealityGapEvaluator` (Gap 1)

**File:** `src/strategy/reality_gap_evaluator.py`

```python
# XÓA HOÀN TOÀN:
#   np.random.seed(abs(hash(base_name)) % (2**32))
#   simulated_drift_factor = np.random.uniform(0.88, 1.05)

# THAY BẰNG:
import sqlite3, json
from pathlib import Path

def _load_payout_config() -> dict:
    with open("payout_config.json") as f:
        return json.load(f)

def run_sandbox_90d(self, gene: dict, stream: str, db_path: str = "dinhso.db") -> dict:
    conn = sqlite3.connect(db_path)
    df = pd.read_sql(
        "SELECT * FROM table_results ORDER BY draw_date DESC LIMIT 90", conn
    )
    conn.close()
    df = df.sort_values("draw_date")   # Chronological order để tính PnL đúng trình tự

    payout_cfg = self._load_payout_config()
    cost   = payout_cfg[f"{stream}_cost"]
    payout = payout_cfg[f"{stream}_payout"]

    if stream == "a_allocator":
        allocator = self._init_allocator(gene, mode="offline")
        trades = []
        for _, row in df.iterrows():
            decision = allocator.allocate(row)   # Gọi engine thực tế, không mock
            trades.append(self._grade_allocation(decision, row, payout_cfg))
    else:
        trades = self._simulate_single_stream(df, gene, cost, payout)

    return self._compute_8_metrics(trades)
```

**Acceptance:** `test_reality_gap_evaluator_deterministic` pass — chạy 2 lần liên tiếp trên cùng gene/data cho **CÙNG MỘT** kết quả (0% random). `grep "np.random" reality_gap_evaluator.py` rỗng.

**Dependency:** Task 0.1 (cần `payout_config.json` sẵn sàng).

---

### Task 1.2 — Breadth & Concentration Check Trong Sandbox

**File:** `src/strategy/reality_gap_evaluator.py` (tiếp Task 1.1)

```python
def _check_daily_breadth(self, trades_today: list, stream: str) -> dict:
    """Đếm số vé cược thực tế/ngày, cảnh báo nếu bao dàn quá mức."""
    n_tickets = len(trades_today)
    warnings = []
    if stream == "top3" and n_tickets > 2:
        warnings.append("TURNOVER_DRAG_WARNING: Top3 bao quá 2 tâm/ngày")
    if n_tickets > 20:   # Ngưỡng chung cho bao dàn quá mức bất kỳ stream nào
        warnings.append(f"EXCESSIVE_BREADTH_DRAG: {n_tickets} vé/ngày")
    return {"n_tickets": n_tickets, "warnings": warnings}
```

**Acceptance:** Test giả lập 1 ngày Top3 phát 5 vé (5 tâm) → phải trả về `TURNOVER_DRAG_WARNING`.

**Dependency:** Task 1.1.

---

### Task 1.3 — Fix Combo Payout Combinatorial Math (Lỗi Cốt Tử 4a — CHƯA CÓ FIX TRONG PLAN GỐC)

**File:** `src/strategy/combinatorial_portfolio_engine.py`

```python
from itertools import combinations

def compute_combo_pnl(numbers_bet: list, winning_numbers: set,
                       cost_per_leg: int, payout_per_leg: int, k: int = 2) -> dict:
    """
    Combo2/Combo3: Chi phí và PnL phải tính theo TỔ HỢP thực tế (C(n,k)),
    KHÔNG được coi cả dàn số là 1 lệnh duy nhất nhân payout.

    BUG CŨ: pnl = payout_single * 15 - cost_single   (SAI — coi như 1 lệnh ăn cả dàn)
    FIX:    Mỗi tổ hợp con là 1 vé độc lập, cost riêng, chỉ vé TRÙNG mới ăn payout.
    """
    all_combos = list(combinations(numbers_bet, k))
    n_legs = len(all_combos)

    total_cost = n_legs * cost_per_leg
    n_hits = sum(1 for c in all_combos if set(c).issubset(winning_numbers))
    total_payout = n_hits * payout_per_leg

    return {
        "n_legs": n_legs,
        "total_cost": total_cost,
        "n_hits": n_hits,
        "total_payout": total_payout,
        "net_pnl": total_payout - total_cost,
    }
```

**Acceptance:** Unit test với ví dụ 5 số, C(5,2)=10 cặp, đúng 1 cặp trúng: `net_pnl` phải = `10000 - 1000 - 9000 = 0` (theo `payout_config.json` combo2: cost=1000, payout=10000) — **không được ra +14000 như bug cũ**.

**Dependency:** Task 0.1.

---

### Task 1.4 — Strict EV Filtering + Top3 Center-Digit Cap

**File:** `src/strategy/combinatorial_portfolio_engine.py`

```python
MAX_CENTERS_PER_TAIL = 2   # Khóa cứng — cấm fallback bao trọn 10 càng

def solve_top3(self, center_probs: dict, tail_probs: dict) -> list:
    top_centers = sorted(center_probs.items(), key=lambda x: x[1], reverse=True)[:MAX_CENTERS_PER_TAIL]
    signals = []
    for center, c_prob in top_centers:
        for tail, t_prob in tail_probs.items():
            ev = self._compute_ev(center, tail, c_prob, t_prob)
            if ev > 0:   # Strict EV Filtering — không phát lệnh nếu EV <= 0
                signals.append({"number": f"{center}{tail}", "ev": ev})
    return signals
```

**Acceptance:** `test_top3_center_digit_cap` pass — `solve_top3()` không bao giờ trả về > 2 center digit khác nhau cho mỗi tail.

**Dependency:** Task 0.1.

---

## 📋 PHASE 2A — CANDIDATE PIPELINE INTEGRITY

> **Thứ tự bắt buộc trong Phase này:** 2A.1 → 2A.2 → 2A.3 → 2A.4 (mỗi task phụ thuộc trực tiếp task trước, không thể làm song song)

### Task 2A.1 — Xây `CandidateHarvester` (Đứt Gãy 3)

**File mới:** `src/mlops/candidate_harvester.py`

```python
import sqlite3, json, glob, os
import pandas as pd

class CandidateHarvester:
    """Cầu nối: Optuna SQLite DBs → models_staging/ → ML Audit Hub."""

    def harvest_from_all_dbs(self, models_dir: str = "models/", top_n: int = 3) -> list:
        harvested = []
        for db_path in glob.glob(f"{models_dir}/optuna_*.db"):
            stream = self._extract_stream_name(db_path)   # optuna_wfo_match2.db -> match2
            top_trials = self._query_top_trials(db_path, top_n)
            for trial in top_trials:
                staging_path = self._write_candidate(stream, trial)
                harvested.append(staging_path)
        return harvested

    def _query_top_trials(self, db_path: str, top_n: int) -> list:
        conn = sqlite3.connect(db_path)
        rows = conn.execute("""
            SELECT trial_id, value, params
            FROM trials
            WHERE state = 'COMPLETE'
            ORDER BY value DESC LIMIT ?
        """, (top_n,)).fetchall()
        conn.close()
        return rows

    def _write_candidate(self, stream: str, trial) -> str:
        os.makedirs("models_staging", exist_ok=True)
        trial_id, value, params_json = trial
        path = f"models_staging/{stream}_candidate_{trial_id}_threshold.json"
        with open(path, "w") as f:
            json.dump({
                "stream": stream, "trial_id": trial_id,
                "objective_value": value, "params": json.loads(params_json),
                "harvested_at": str(pd.Timestamp.now()),
            }, f, indent=2)
        return path
```

**Acceptance:** `test_candidate_harvester_from_optuna_db` pass — harvest đúng Top-3 trials từ 1 DB test giả lập, sinh đúng file `*_candidate_*_threshold.json`.

**Dependency:** Task 0.1.

---

### Task 2A.2 — `hub_client.py`: Tự Ingest Dù Thiếu Marker + Đồng Bộ Đội Hình Shard

**File:** `src/mlops/hub_client.py`

```python
def download_and_promote(self, job_id: str) -> dict:
    artifact = self._download_artifact(job_id)
    marker_exists = self._check_champion_marker(artifact)

    # ✅ FIX: Không còn coi "thiếu marker" == REJECTED tuyệt đối
    if not marker_exists:
        logger.warning(f"Job {job_id}: Không có marker, nhưng vẫn tiến hành Harvest...")

    self._extract_artifact(artifact)   # Luôn giải nén, bất kể marker

    from src.mlops.candidate_harvester import CandidateHarvester
    harvester = CandidateHarvester()
    candidates = harvester.harvest_from_all_dbs(models_dir=self._extracted_dir(artifact))

    return {
        "job_id": job_id,
        "had_marker": marker_exists,
        "candidates_harvested": len(candidates),
        "status": "HARVESTED" if candidates else "EMPTY",   # Không còn "REJECTED"
    }

# Đồng bộ đội hình Shard:
STAGE1_BASE_MODELS = [
    # ... 20 models hiện có ...
]
STAGE2_META_MODELS = [
    "m8_consensus",   # ← BỔ SUNG — bị thiếu trước đây
    "a_allocator",    # ← BỔ SUNG — bị thiếu trước đây
]
```

**Acceptance:** Giả lập job không có marker → `download_and_promote()` vẫn trả `candidates_harvested > 0` nếu có Optuna DB trong artifact. `STAGE2_META_MODELS` chứa đủ 2 model.

**Dependency:** Task 2A.1 (`CandidateHarvester` phải tồn tại trước).

---

### Task 2A.3 — Sửa Chặng 1 & Chặng 4 Trong `autonomous_pipeline.py`

**File:** `src/mlops/autonomous_pipeline.py`

```python
# === CHẶNG 1: Train Check — PHẢI thực sự làm việc, không tự mark "done" ===
def _stage1_train_check(self, run_id: str):
    set_stage_status(run_id, "train", "running")

    from src.mlops.candidate_harvester import CandidateHarvester
    new_candidates = CandidateHarvester().harvest_from_all_dbs()

    cloud_status = self._check_cloud_train_schedule()   # Polling CGH thật

    report = getattr(self, "report", {})
    report["new_candidates_found"] = len(new_candidates)
    report["cloud_status"] = cloud_status
    set_stage_status(run_id, "train", "done")


# === CHẶNG 4: Audit TỪNG candidate, không chỉ candidates[0] ===
def _stage4_financial_audit(self, run_id: str, candidates: list) -> list:
    """Returns: allowlist các candidate PASS — dùng cho Chặng 7."""
    set_stage_status(run_id, "audit", "running")
    allowlist = []

    for cand in candidates:   # ✅ FIX: loop qua TẤT CẢ, không chỉ [0]
        cand_path = os.path.join(self.staging_dir, cand)
        audit_result = run_pre_promote_audit(cand_path, days=90)

        audit_json_path = cand_path.replace(".json", "_audit.json")   # Promotion Verdict
        with open(audit_json_path, "w") as f:
            json.dump(audit_result, f, indent=2)

        if audit_result.get("production_safe", False):
            allowlist.append(cand)
        else:
            self._move_to_cemetery(cand_path, reason=audit_result.get("bug_patterns"))

    set_stage_status(run_id, "audit", "done")
    return allowlist
```

**Acceptance:** `test_a_allocator_portfolio_audit` pass. Giả lập 3 candidates (1 PASS, 2 FAIL) → allowlist trả về đúng 1 candidate, 2 candidate còn lại nằm trong `cemetery/`.

**Dependency:** Task 2A.1, Task 1.1 (`run_pre_promote_audit` cần Reality Gap Evaluator thật, không mock).

---

### Task 2A.4 — Sửa Chặng 7: Chỉ Promote Theo Allowlist

**File:** `src/mlops/autonomous_pipeline.py` (tiếp Task 2A.3)

```python
def _stage7_auto_promote(self, run_id: str, allowlist: list):
    """✅ FIX: Chỉ copy file có trong allowlist (đã PASS ở Chặng 4)."""
    set_stage_status(run_id, "promote", "running")

    if not allowlist:
        logger.info("Không có candidate nào PASS audit — bỏ qua Auto-Promote.")
        set_stage_status(run_id, "promote", "done")
        return

    for cand in allowlist:   # ✅ Không còn os.listdir(staging_dir) copy tất cả
        src = os.path.join(self.staging_dir, cand)
        dst = os.path.join("models_champion", os.path.basename(cand))
        shutil.copy2(src, dst)
        for suffix in ["_threshold.json", "_audit.json"]:
            extra_src = src.replace(".json", suffix)
            if os.path.exists(extra_src):
                shutil.copy2(extra_src, dst.replace(".json", suffix))

    set_stage_status(run_id, "promote", "done")
```

**Acceptance:** Với `allowlist=[1 candidate]` và `staging/` có 35 files → chỉ đúng 1 candidate (+ file companion) xuất hiện trong `models_champion/` sau khi chạy.

**Dependency:** Task 2A.3 (cần allowlist output).

---

## 📋 PHASE 2B — MODEL QUALITY FIXES (Lỗ Hổng Chưa Có Fix Trong Plan Gốc — BỔ SUNG MỚI)

> Đây là phần **quan trọng nhất bị thiếu** trong tài liệu gốc — 4 sub-task dưới đây giải quyết trực tiếp các "lỗi cốt tử" mà Root Cause Analysis liệt kê nhưng không có Proposed Change.

### Task 2B.1 — Fix PCA Global-Fit Leakage & The Vault Contamination

**File:** `src/strategy/trainers/trainer_a_allocator.py`

```python
# BUG: PCA.fit() chạy 1 lần trên TOÀN BỘ 10 năm → components chứa thông tin tương lai
#      DB Fallback nạp luôn 120 ngày The Vault (holdout) vào training data

# FIX 1: PCA phải fit lại theo từng WFO fold — dùng WFOSplitter đã sealed
from src.strategy.wfo_splitter import WFOSplitter
from sklearn.decomposition import PCA

def _fit_pca_per_fold(self, df: pd.DataFrame, fold) -> PCA:
    """PCA chỉ fit trên Train của fold — KHÔNG fit trên toàn bộ dataset."""
    train_data = df.iloc[fold.train_idx]
    tensor = self._build_100xD_tensor(train_data)   # (100, D) chỉ từ Train
    pca = PCA(n_components=5, random_state=42)
    pca.fit(tensor)
    return pca   # Dùng pca.transform() cho cả train_idx và val_idx của fold NÀY

def run_infinite_loop(self, loops: int = 1):
    splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
    df_full = self._get_dataframe()
    for fold in splitter.split(df_full):
        pca_model = self._fit_pca_per_fold(df_full, fold)
        # ... train với pca_model.transform(), không dùng PCA global ...

# FIX 2: DB Fallback KHÔNG được đụng vào 16 ngày Vault Holdout cuối
def _get_dataframe(self) -> pd.DataFrame:
    HOLDOUT_GAP_DAYS = 16   # Đồng bộ với WFOSplitter.gap_days
    audit_glob = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_glob:
        df = self._load_from_db_fallback()
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=HOLDOUT_GAP_DAYS)
        df = df[pd.to_datetime(df["date"]) <= cutoff]   # ✅ Cắt bỏ Vault trước khi trả về
        return df
    return self._load_from_audit_logs(audit_glob)
```

**Acceptance:** Unit test: PCA components fit ở Fold 1 (train 2016-2019) phải **khác** PCA components fit ở Fold 5 (train 2016-2025) — nếu giống hệt nhau → vẫn đang fit global, fail test. `_get_dataframe()` không bao giờ trả về ngày nằm trong 16 ngày cuối khi dùng Fallback.

**Dependency:** Task 0.1. Có thể làm song song Phase 2A.

---

### Task 2B.2 — Per-Stream Calibrated Threshold

**File:** `src/strategy/a_allocator.py`

```python
# BUG: Dùng chung P_abs=0.60 cho mọi stream — Top2 base rate 1.43% không bao giờ đạt 0.60

# FIX: Threshold phải per-stream, đọc từ chính _threshold.json của Champion stream đó
def get_effective_threshold(self, stream: str) -> float:
    threshold_path = self._find_champion_threshold_file(stream)
    with open(threshold_path) as f:
        meta = json.load(f)
    return meta.get("threshold_pct", meta.get("threshold", None))
    # KHÔNG BAO GIỜ hardcode P_abs=0.60 chung cho mọi stream trong a_allocator.py
```

**Acceptance:** Với Top2 (base rate 1.43%) và Match2 (base rate 24%), `get_effective_threshold()` phải trả về 2 giá trị khác nhau đọc từ 2 file threshold khác nhau — không có giá trị cứng `0.60` nào còn sót trong code.

**Dependency:** Task 2B.1 (cùng file `a_allocator.py`, nên làm nối tiếp để tránh conflict merge).

---

### Task 2B.3 — Isotonic Calibration Cho Model `scale_pos_weight=999`

**File:** `src/strategy/trainers/base_stream_trainer.py`

```python
# Áp dụng đúng khuyến nghị đã có sẵn từ DS/ML Review trước (chưa được implement)
from sklearn.isotonic import IsotonicRegression

def calibrate_probabilities(self, raw_probs, y_true) -> IsotonicRegression:
    calibrator = IsotonicRegression(out_of_bounds="clip")
    calibrator.fit(raw_probs, y_true)
    return calibrator

def predict_proba_calibrated(self, X):
    raw = self.predict_proba(X)   # Method đã có từ WFO Sprint v2.0
    if getattr(self, "_calibrator", None) is not None:
        return self._calibrator.transform(raw)
    return raw   # Fallback nếu chưa calibrate — nhưng log warning
```

**Acceptance:** Với model `scale_pos_weight=999`, so sánh ECE (Expected Calibration Error) trước/sau calibration — ECE sau phải < 0.02 (ngưỡng đã thiết lập ở review trước), trong khi trước calibration thường > 0.1.

**Dependency:** Có thể làm song song Phase 2A, độc lập với 2B.1/2B.2.

---

### Task 2B.4 — Fix Train-Serve Skew: Thống Nhất Categorical Encoding

**File:** `src/strategy/trainers/base_stream_trainer.py`

```python
# BUG: prepare_data() lúc TRAIN dùng LabelEncoder, lúc INFERENCE dùng pd.get_dummies
#      → Số cột/thứ tự cột khác nhau → feature mismatch silent (không crash, chỉ sai)

import pickle
from sklearn.preprocessing import LabelEncoder

def prepare_data(self, df: pd.DataFrame, target_col: str, fit_encoder: bool = False):
    cat_cols = df.select_dtypes(include=["object", "category"]).columns.tolist()

    if fit_encoder:
        # Lúc TRAIN: fit encoder mới, LƯU LẠI để dùng khi inference
        self._encoders = {}
        for col in cat_cols:
            le = LabelEncoder()
            df[col] = le.fit_transform(df[col].astype(str))
            self._encoders[col] = le
        with open(f"cache/models/{self.stream_name}_encoders.pkl", "wb") as f:
            pickle.dump(self._encoders, f)
    else:
        # Lúc INFERENCE: nạp LẠI encoder đã lưu, dùng transform() (KHÔNG fit lại)
        with open(f"cache/models/{self.stream_name}_encoders.pkl", "rb") as f:
            self._encoders = pickle.load(f)
        for col in cat_cols:
            le = self._encoders[col]
            df[col] = df[col].astype(str).map(
                lambda x: le.transform([x])[0] if x in le.classes_ else -1
            )

    X = df[self.get_features(df.columns.tolist())]
    y = df[target_col] if target_col in df.columns else None
    return X, y
```

**Acceptance:** Test: Train trên df A (`fit_encoder=True`) → predict trên df B khác (`fit_encoder=False`) → số cột và thứ tự cột của `X` phải **giống hệt** giữa 2 lần gọi. Không còn `pd.get_dummies()` nào trong pipeline inference.

**Dependency:** Task 2B.1 (cùng file, làm nối tiếp).

---

## 📋 PHASE 3 — AUDIT & REPORT LAYER

### Task 3.1 — Chuẩn Hóa `compute_8_financial_metrics()` + Delta Metrics

**File:** `src/scripts/audit_champion_gene.py`

```python
def compute_8_financial_metrics(trades: list) -> dict:
    """Nguồn DUY NHẤT cho 8 chỉ số — dùng chung giữa /ml-analyze và /ml-audit."""
    allocated = [t for t in trades if t.get("allocated")]
    wins = [t for t in allocated if t.get("hit")]
    pnl_series = pd.Series([t["pnl"] for t in trades])
    cum = pnl_series.cumsum()

    return {
        "simulated_pnl":        int(pnl_series.sum()),
        "simulated_win_rate":   round(len(wins) / max(len(allocated), 1) * 100, 2),
        "simulated_trades":     len(allocated),
        "simulated_max_dd_vnd": int((cum.cummax() - cum).max()),
        "required_capital":     int(max(cum.cummax().max(), 0) + abs(cum.min())),
        "turnover":             int(sum(t.get("cost", 0) for t in allocated)),
        "turnover_roi_pct":     round(pnl_series.sum() / max(sum(t.get("cost", 0) for t in allocated), 1) * 100, 2),
        "capital_roe_pct":      0.0,   # tính sau khi có required_capital ở caller
    }

def compute_delta_metrics(lab_metrics: dict, sandbox_metrics: dict) -> dict:
    """✅ MỚI — chưa có spec trong plan gốc, cần cho Frontend Diff Table (Gap 6)."""
    deltas = {}
    for key in lab_metrics:
        lab_v = lab_metrics.get(key, 0)
        sb_v  = sandbox_metrics.get(key, 0)
        if lab_v == 0:
            deltas[f"{key}_delta_pct"] = 0.0 if sb_v == 0 else 100.0
        else:
            deltas[f"{key}_delta_pct"] = round((sb_v - lab_v) / abs(lab_v) * 100, 2)
    return deltas
```

**Acceptance:** Gọi `compute_8_financial_metrics()` từ cả `/ml-analyze` và `/ml-audit` code path — verify bằng `grep -rn "def compute_8" src/` chỉ có **đúng 1 định nghĩa** trong toàn bộ codebase.

**Dependency:** Task 1.1, Task 1.3 (cần PnL/payout đã đúng trước khi tổng hợp metric).

---

### Task 3.2 — Portfolio-Level Audit Mode (`--portfolio`)

**File:** `src/scripts/audit_champion_gene.py`

```python
def run_portfolio_audit(days: int = 90) -> dict:
    """Kiểm toán TOÀN DANH MỤC A_Allocator, không phải từng Champion đơn lẻ."""
    evaluator = RealityGapEvaluator()
    result = evaluator.run_sandbox_90d(gene=load_current_allocator_gene(), stream="a_allocator")

    anomalies = []
    if result.get("capital_roe_pct", 0) > 15:
        anomalies.append("ROE_CAPITAL_DISTORTION")
    if result.get("simulated_max_dd_vnd", 0) > result.get("required_capital", 1) * 0.5:
        anomalies.append("MAX_DD_UNDERESTIMATION")
    if result.get("n_tickets_avg", 0) > 20:
        anomalies.append("EXCESSIVE_BREADTH_DRAG")

    result["anomalies"] = anomalies
    result["production_safe"] = len(anomalies) == 0
    with open("models_staging/a_allocator_audit.json", "w") as f:
        json.dump(result, f, indent=2)
    return result
```

**Acceptance:** `test_a_allocator_portfolio_audit` pass — phát hiện đúng số lệnh và chặn trần rủi ro 15%.

**Dependency:** Task 3.1, Task 2B.1/2B.2 (portfolio audit chỉ có ý nghĩa sau khi Allocator hết leakage và threshold đúng per-stream).

---

### Task 3.3 — Quality Gate: Đọc Audit Thật, Không Đọc Tên File

**File:** `src/quality_gate.py`

```python
# XÓA: pnl_str = fname.split("win_")[1]...  (đọc PnL từ TÊN FILE)

def verify_candidate(candidate_path: str) -> Verdict:
    audit_path = candidate_path.replace(".json", "_audit.json")
    if not os.path.exists(audit_path):
        return Verdict(False, "Chưa có audit report — chạy audit trước khi promote", "Missing audit")

    with open(audit_path) as f:
        audit_data = json.load(f)

    if not audit_data.get("production_safe", False):
        return Verdict(False, f"Audit FAIL: {audit_data.get('anomalies', audit_data.get('bug_patterns'))}", "Audit failed")

    return Verdict(True, "Audit PASS", "OK")
```

**Acceptance:** Candidate với tên file `win_47000000.json` nhưng `_audit.json` báo `production_safe: false` → `verify_candidate()` phải trả `Verdict(False, ...)`, KHÔNG được pass chỉ vì số trong tên file cao.

**Dependency:** Task 3.1 (cần format `_audit.json` chuẩn hóa).

---

### Task 3.4 — Report Warning Flags

**File:** `src/scripts/report_ml_analyze.py`

```python
def check_warning_flags(audit_data: dict) -> list:
    flags = []
    if audit_data.get("regime_drift_detected"):
        flags.append("⚠️ ACTION_REGIME_DECAY")
    if "EXCESSIVE_BREADTH_DRAG" in audit_data.get("anomalies", []):
        flags.append("⚠️ ACTION_EXCESSIVE_BREADTH")
    return flags
```

**Acceptance:** Module 3 Leaderboard hiển thị đúng cờ cảnh báo khi đọc từ `*_audit.json` có `anomalies` tương ứng.

**Dependency:** Task 3.1, Task 3.2.

---

## 📋 PHASE 4 — API SAFETY GATES

### Task 4.1 — `promote-candidate`: Chặn FAIL Candidate

**File:** `src/dinhso_engine.py`

```python
@app.post("/api/pipeline/promote-candidate")
def promote_candidate(req: PromoteRequest):
    staging_dir = "models_staging"
    audit_file = os.path.join(staging_dir, f"{req.candidate_id}_audit.json")

    if not os.path.exists(audit_file):
        return JSONResponse(status_code=400, content={
            "success": False,
            "message": "Chưa có audit — chạy Kiểm Toán Ngay trước khi promote"
        })

    with open(audit_file) as f:
        audit_data = json.load(f)

    if not audit_data.get("production_safe", False):
        return JSONResponse(status_code=400, content={
            "success": False,
            "message": f"Audit FAIL — không thể promote: {audit_data.get('anomalies')}"
        })

    matching_files = glob.glob(os.path.join(staging_dir, f"{req.candidate_id}*"))
    for src in matching_files:
        dst = os.path.join("models_champion", os.path.basename(src))
        shutil.copy2(src, dst)

    return {"success": True, "message": "Promoted", "files_copied": len(matching_files)}
```

**Acceptance:** `test_promote_safety_gate_blocks_fail_candidate` pass. `curl` promote 1 candidate FAIL → nhận đúng `HTTP 400`.

**Dependency:** Task 3.3, Task 2A.4.

---

### Task 4.2 — Dynamic Time Budgeting

**File:** `src/dinhso_engine.py`

```python
TIME_BUDGET_MINUTES = {
    "default": 21,
    "a_allocator": 45,
    "m3_center_match3": 45,
    "m3_center_top3": 45,
}

def get_time_budget(model_name: str) -> int:
    return TIME_BUDGET_MINUTES.get(model_name, TIME_BUDGET_MINUTES["default"])
```

**Acceptance:** Dispatcher gọi `_force_kill_process_tree()` sau đúng số phút theo `get_time_budget(model_name)`, không còn cào bằng 21 phút cho `a_allocator`.

**Dependency:** Task 0.2 (cùng khu vực code dispatcher).

---

### Task 4.3 — Chống Deadlock Cloud Scheduler

**File:** `src/dinhso_engine.py`

```python
def _check_cloud_train_schedule(self) -> dict:
    state = self._load_cloud_state()
    STALE_TTL_HOURS = 12

    for job in state.get("jobs", []):
        if job["status"] in ("RUNNING", "PENDING"):
            age_hours = (time.time() - job["updated_at"]) / 3600
            if age_hours > STALE_TTL_HOURS:
                job["status"] = "STALE_TIMEOUT"   # ✅ Tự động dọn, phá deadlock
                logger.warning(f"Job {job['job_id']} stale {age_hours:.1f}h — reset để lịch tiếp tục")

    has_active = any(j["status"] in ("RUNNING", "PENDING") for j in state.get("jobs", []))
    self._save_cloud_state(state)
    return {"has_active": has_active, "jobs": state.get("jobs", [])}
```

**Acceptance:** Giả lập 1 job `RUNNING` với `updated_at` = 13 giờ trước → sau khi gọi `_check_cloud_train_schedule()`, job chuyển `STALE_TIMEOUT`, `has_active=False`, lịch Cloud Train ngày tiếp theo không còn bị khóa.

**Dependency:** Task 0.2.

---

### Task 4.4 — Cloud Shards API: Fallback Đọc DB Thật Khi State Cũ

**File:** `src/dinhso_engine.py`

```python
@app.get("/api/pipeline/cloud-shards")
def get_cloud_shards():
    state_path = "cloud_job_state.json"
    state_age = time.time() - os.path.getmtime(state_path) if os.path.exists(state_path) else 999999

    if state_age > 3600:   # Stale > 1 giờ
        hub_db = "E:/GrowMindset/Cloud GPU Hub/hub_state.db"
        if os.path.exists(hub_db):
            conn = sqlite3.connect(hub_db)
            rows = conn.execute("""
                SELECT * FROM hub_jobs WHERE project_name='Dinh_SO'
                ORDER BY created_at DESC LIMIT 10
            """).fetchall()
            conn.close()
            return {"source": "hub_db_live", "jobs": [dict(r) for r in rows]}

    return {"source": "cached_json", "jobs": _load_cloud_state().get("jobs", [])}
```

**Acceptance:** Với `cloud_job_state.json` có mtime > 1 giờ trước → response phải có `source: "hub_db_live"`.

**Dependency:** Task 4.3.

---

## 📋 PHASE 5 — FRONTEND

### Task 5.1 — Fix Runtime Crash `setStagingCandidates`

**File:** `src/frontend_app/src/components/MlAuditHub.jsx`

```jsx
// Dòng 83 — THAY:
// setStagingCandidates(prev => prev.filter(c => c.candidate_id !== candId));
// BẰNG:
setCandidates(prev => prev.filter(c => c.candidate_id !== candId));
```

**Acceptance:** `npm run build` không lỗi. Click "Duyệt" một candidate → không crash, danh sách cập nhật đúng.

**Dependency:** Không có — có thể làm ngay, độc lập.

---

### Task 5.2 — Thêm Cột Audit Status + Sandbox 90d + Diff Table

**File:** `src/frontend_app/src/components/MlAuditHub.jsx`

```jsx
<th>Audit Status</th>
<th>Sandbox 90d PnL</th>

<td>
  <Badge color={
    cand.audit_status === 'PASS' ? 'green' :
    cand.audit_status === 'FAIL' ? 'red' : 'gray'
  }>
    {cand.audit_status || 'UNCHECKED'}
  </Badge>
</td>
<td>{cand.sandbox_pnl?.toLocaleString() ?? '—'}</td>

<button
  disabled={!cand.audit_status || cand.audit_status !== 'PASS'}
  onClick={() => handlePromote(cand.candidate_id)}
>
  ✅ Phê Duyệt Thăng Hạng
</button>

<table>
  <thead><tr><th>Chỉ số</th><th>Lab</th><th>Sandbox 90d</th><th>Độ Lệch</th></tr></thead>
  <tbody>
    {Object.keys(cand.lab_metrics || {}).map(key => (
      <tr key={key}>
        <td>{key}</td>
        <td>{cand.lab_metrics[key]}</td>
        <td>{cand.sandbox_metrics?.[key] ?? '—'}</td>
        <td className={Math.abs(cand.deltas?.[`${key}_delta_pct`] || 0) > 15 ? 'text-red' : ''}>
          {cand.deltas?.[`${key}_delta_pct`] ?? '—'}%
        </td>
      </tr>
    ))}
  </tbody>
</table>
```

**Acceptance:** UI hiển thị đúng badge màu theo `audit_status`. Nút Duyệt tự động disable khi `audit_status !== 'PASS'`.

**Dependency:** Task 5.1 (cùng file, làm nối tiếp), Task 3.1 (cần `compute_delta_metrics` output từ backend), API `getStagingCandidates` phải trả thêm field `audit_status`, `lab_metrics`, `sandbox_metrics`, `deltas`.

---

## 📋 PHASE 6 — TESTS (Chạy Sau Cùng, Bao Phủ Toàn Bộ Phase 1-5)

**File:** `tests/test_ml_audit_hub_integration.py` (bổ sung 4 test mới, giữ 6 test gốc)

```python
# 6 test gốc từ plan ban đầu (giữ nguyên):
# test_reality_gap_evaluator_deterministic
# test_candidate_harvester_from_optuna_db
# test_a_allocator_portfolio_audit
# test_top3_center_digit_cap
# test_dispatcher_script_map_complete
# test_promote_safety_gate_blocks_fail_candidate

# ✅ 4 TEST MỚI — bổ sung cho Phase 2B (chưa có trong plan gốc):

def test_combo2_payout_combinatorial_correctness():
    """Task 1.3 — Verify C(n,2) accounting, không phải single-leg 15x."""
    result = compute_combo_pnl(
        numbers_bet=["01","02","03","04","05"],
        winning_numbers={"01","02"},   # đúng 1 cặp trúng trong C(5,2)=10
        cost_per_leg=1000, payout_per_leg=10000, k=2,
    )
    assert result["n_legs"] == 10
    assert result["net_pnl"] == 0   # 10000 - 1000 - 9000, KHÔNG phải +14000

def test_pca_refit_per_fold_not_global():
    """Task 2B.1 — PCA components phải khác nhau giữa các fold."""
    trainer = AllocatorTrainerV2()
    df = trainer._get_dataframe()
    folds = list(WFOSplitter(n_folds=5).split(df))
    pca_fold1 = trainer._fit_pca_per_fold(df, folds[0])
    pca_fold5 = trainer._fit_pca_per_fold(df, folds[-1])
    assert not np.allclose(pca_fold1.components_, pca_fold5.components_), \
        "PCA components giống hệt nhau — vẫn đang fit global, LEAKAGE chưa fix!"

def test_train_serve_encoding_consistency():
    """Task 2B.4 — Cột feature phải khớp 100% giữa train và inference."""
    trainer = SomeStreamTrainer()
    X_train, _ = trainer.prepare_data(df_a, "target", fit_encoder=True)
    X_infer, _ = trainer.prepare_data(df_b, "target", fit_encoder=False)
    assert list(X_train.columns) == list(X_infer.columns)

def test_no_hardcoded_payout_outside_config():
    """Task 0.1/V1 — Không còn payout hardcode rải rác trong code."""
    import subprocess
    result = subprocess.run(
        ["grep", "-rn", "-E", "70000|80000|10x|15x|0\\.60", "src/strategy/", "src/scripts/"],
        capture_output=True, text=True
    )
    violations = [l for l in result.stdout.splitlines()
                  if "payout_config.json" not in l and "/tests/" not in l]
    assert len(violations) == 0, f"Payout hardcode còn sót: {violations}"
```

**Acceptance:** `pytest tests/test_ml_audit_hub_integration.py -v` → 10/10 PASS.

**Dependency:** Toàn bộ Phase 0-5 phải hoàn thành trước.

---

## 🗺️ SƠ ĐỒ PHỤ THUỘC TỔNG QUÁT (Cho Agent Lên Kế Hoạch Thực Thi)

```
Phase 0 (song song)
  ├─ 0.1 Centralize Payout Config
  └─ 0.2 Vá TRAINER_SCRIPT_MAP
        │
        ▼
Phase 1 (1.1 → 1.2, 1.3/1.4 song song sau 1.1)
  ├─ 1.1 Xóa Random Mock ──┬─→ 1.2 Breadth Check
  ├─ 1.3 Fix Combo Payout  │
  └─ 1.4 EV Filter + Top3 Cap
        │
        ▼
Phase 2A (tuần tự bắt buộc)
  2A.1 Harvester → 2A.2 hub_client → 2A.3 Chặng1+4 → 2A.4 Chặng7
        │
        ▼ (song song với 2A, không phụ thuộc 2A)
Phase 2B (2B.1 → 2B.2 → 2B.4 cùng file nối tiếp; 2B.3 độc lập)
  2B.1 PCA/Vault Fix → 2B.2 Per-Stream Threshold → 2B.4 Encoding Fix
  2B.3 Isotonic Calibration (song song)
        │
        ▼
Phase 3 (cần cả 1.x và 2B.x xong)
  3.1 compute_8_metrics → 3.2 Portfolio Audit → 3.3 Quality Gate → 3.4 Report Flags
        │
        ▼
Phase 4 (cần 2A.4, 3.3 xong)
  4.1 Promote Gate    4.2 Time Budget    4.3 Deadlock Fix → 4.4 Shards API
        │
        ▼
Phase 5 (5.1 độc lập ngay từ đầu; 5.2 cần 3.1 xong)
  5.1 Fix Crash → 5.2 Audit Status Column + Diff Table
        │
        ▼
Phase 6 — Chạy toàn bộ Test Suite (10 tests)
```

---

## ✅ DEFINITION OF DONE (Toàn Plan)

- [ ] `grep -rn "np.random" src/strategy/reality_gap_evaluator.py` → rỗng
- [ ] `grep -rn -E "70000|80000|0\.60" src/strategy/ src/scripts/` → rỗng ngoài `payout_config.json`
- [ ] PCA components khác nhau giữa fold 1 và fold 5 (test tự động verify)
- [ ] Combo2 test case cho `net_pnl == 0` (không phải +14000) với ví dụ chuẩn
- [ ] `TRAINER_SCRIPT_MAP` chứa đủ `m3_center_top3`, `m3_center_match3`
- [ ] `STAGE2_META_MODELS` chứa đủ `m8_consensus`, `a_allocator`
- [ ] Autonomous Pipeline Chặng 4 audit **toàn bộ** candidates, không chỉ `[0]`
- [ ] Chặng 7 chỉ copy theo allowlist, `models_champion/` không còn nhận file chưa audit
- [ ] `promote-candidate` trả `HTTP 400` cho candidate FAIL
- [ ] `MlAuditHub.jsx` build không lỗi, không còn `setStagingCandidates`
- [ ] Bảng Staging hiển thị cột Audit Status + Sandbox PnL + Diff Table
- [ ] `pytest tests/test_ml_audit_hub_integration.py -v` → 10/10 PASS
- [ ] Cloud Scheduler tự dọn job STALE > 12h, không còn deadlock lịch

---
*Master Execution Plan — Hội Đồng Kỹ Thuật — 2026-08-27*
*Hợp nhất từ Root Cause Analysis + Deep Audit gốc, bổ sung Phase 2B (5 lỗ hổng chưa có fix) và Phase 0 (payout centralization)*
