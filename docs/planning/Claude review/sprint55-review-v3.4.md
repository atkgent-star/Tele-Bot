# Sprint 55: ML Audit & Backtest Hub — Council Review v3.4
**ABI Council Deep Review — 2026-09-10**

---

## Tóm tắt đánh giá bản v3.3

Trước tiên, xác nhận: v3.3 đã tiếp thu **chính xác và đầy đủ** toàn bộ 2 CRITICAL + 4 HIGH + 2 MEDIUM từ review v3.2 (C1, C2, H1-H4, M1-M2) — code fix đúng ý định gốc, không có trường hợp nào bị làm nhẹ đi hay hiểu sai. Đây là điều đáng ghi nhận sau 5 vòng review liên tiếp.

Phần Forensic Audit (F-A, F-B, F-C) — tự phát hiện qua đọc code thật — là kỷ luật đúng đắn. Nhưng khi rà lại chính 3 phát hiện mới này, Council tìm thấy **1 CRITICAL mới** (nghiêm trọng đủ để tự vô hiệu hoá chính mục tiêu BUG-11/12 đã fix trong cùng tài liệu), cùng một số HIGH/MEDIUM cần xử lý trước khi code.

---

## I. 🔴 1 Phát Hiện CRITICAL Mới

### CRITICAL-NEW-1: `REQUIRED_GENE_KEYS` ở Task 55.10c dùng sai tên tham số — sẽ chặn NGƯỢC toàn bộ A_Allocator, đúng lỗi mà BUG-11/12 vừa mở khoá

Task 55.10c định nghĩa:
```python
REQUIRED_GENE_KEYS = {"thr_pct", "kelly_fraction"}
```

Nhưng Optuna search space của A_Allocator đã chốt từ review Match2/A_Allocator v1.4 §3 dùng tên khác hoàn toàn:
```python
params = {
    "threshold_pct": trial.suggest_int("threshold_pct", 0, 99),
    "base_kelly_fraction": trial.suggest_float("base_kelly_fraction", 0.02, 0.10, log=True),
    "leverage_cap": trial.suggest_float("leverage_cap", 0.0, 3.0),
    ...
}
```

`"thr_pct"` ≠ `"threshold_pct"`, `"kelly_fraction"` ≠ `"base_kelly_fraction"` — không phải viết tắt tương đương, là **hai bộ tên khác nhau**. Nếu `_write_candidate_file()` check `REQUIRED_GENE_KEYS - set(params.keys())` như đã viết, mọi candidate A_Allocator **sẽ luôn thiếu 2 khoá này** (vì Gene thật của nó dùng tên khác) → `missing` luôn khác rỗng → **mọi candidate A_Allocator bị chặn ngay tại Harvester**, trước khi kịp tới bất kỳ gate nào khác.

Đây là điều mỉa mai: BUG-11 và BUG-12 trong chính tài liệu này tồn tại để "giải cứu A_Allocator khỏi vòng khoá thăng hạng" — nhưng F-C, được thêm vào cùng version, tái tạo đúng vấn đề đó qua 1 cửa khác (Harvester, thay vì Reality Gap Evaluator).

**Fix**:
```python
# Không hardcode tên tuyệt đối — kiểm tra theo tập ánh xạ tên tương đương giữa các stream
CORE_PARAM_ALIASES = {
    "threshold": {"thr_pct", "threshold_pct"},
    "kelly": {"kelly_fraction", "base_kelly_fraction"},
}

def _has_required_gene_semantics(params: dict) -> tuple[bool, set]:
    missing_concepts = set()
    for concept, aliases in CORE_PARAM_ALIASES.items():
        if not (aliases & set(params.keys())):
            missing_concepts.add(concept)
    return (len(missing_concepts) == 0, missing_concepts)

# Trong _write_candidate_file():
ok, missing_concepts = _has_required_gene_semantics(params)
if not ok:
    logger.warning(f"[MISSING-GENE-KEYS] {candidate_id}: Thiếu khái niệm bắt buộc: {missing_concepts}")
    return None
```

**Bắt buộc thêm test riêng cho A_Allocator** — test hiện tại (Test 17) chỉ dùng gene generic `{'thr_pct': 0.5}`, không hề test với gene thật của A_Allocator:
```python
def test_a_allocator_gene_not_blocked_by_key_naming():
    """CRITICAL: xác nhận Gene thật của A_Allocator (threshold_pct/base_kelly_fraction)
    không bị chặn bởi validator do tên khác thr_pct/kelly_fraction."""
    real_allocator_gene = {
        "threshold_pct": 45, "base_kelly_fraction": 0.05,
        "leverage_cap": 1.5, "divergence_gate": 0.3,
    }
    trial = {"trial_id": 1, "value": 500000.0, "params": real_allocator_gene,
             "user_attrs": {}, "completed_at": None}
    h = CandidateHarvester(staging_dir="tests/tmp_staging_allocator")
    result = h._write_candidate_file("a_allocator_v2", trial)
    assert result is not None, \
        "CRITICAL: Gene thật của A_Allocator bị chặn do REQUIRED_GENE_KEYS dùng sai tên tham số"
```

---

## II. 🟡 3 Phát Hiện HIGH Mới

### HIGH-NEW-1: F-A giả định candidate đã có tín hiệu live trong `dinhso.db` — chưa rõ candidate MỚI (chưa promote) có tín hiệu này hay không

`replay_audit_from_db()` truy vấn `table_model_signals` theo `model_name`. Nhưng `run_pre_promote_audit()` được gọi ở **Chặng 4**, tức là **trước khi candidate được promote** — một candidate còn nằm trong staging thường **chưa từng chạy live**, nên `table_model_signals` gần như chắc chắn **không có dòng nào** cho nó, trừ khi hệ thống có 1 cơ chế "Sandbox Shadow Trading" chạy candidate song song với Champion thật trong 90 ngày trước khi audit — điều này **chưa được xác nhận tồn tại** ở bất kỳ đâu trong toàn bộ 6 tài liệu review trước.

Nếu cơ chế Shadow Trading không tồn tại, `replay_audit_from_db()` sẽ luôn trả `NO_DATA` cho candidate mới → luôn fallback về `run_pre_promote_audit()` cũ (đọc log) → **F-A trên thực tế không sửa được gì cho đúng luồng nghiệp vụ chính** (pre-promote audit của candidate MỚI), mà chỉ hữu ích cho việc re-audit định kỳ Champion **đã** promote từ trước.

**Cần làm rõ trước khi code**: 
1. Nếu Shadow Trading đã tồn tại (candidate chạy song song production, tạo `table_model_signals` trước khi promote) → ghi rõ tên module đó vào Task 55.10a để tránh nhầm.
2. Nếu KHÔNG tồn tại → DoD "tỷ lệ thành công db_replay >= 80%" là không khả thi cho luồng pre-promote, cần điều chỉnh phạm vi: F-A chỉ áp dụng đúng cho audit **định kỳ Champion đã sống**, còn pre-promote audit của candidate mới vẫn hợp lý dùng Sandbox Backtest Replay (không phải Live DB Replay) — đổi tên hàm cho đúng bản chất: `replay_audit_from_backtest()` thay vì ngụ ý "đọc từ DB thật = tốt hơn log" khi thực chất cả hai đều là backtest, chỉ khác nguồn (log cache cũ vs tính lại từ `table_results` gốc).

### HIGH-NEW-2: `_gene_similarity()` — thứ tự điều kiện sai khiến crash khi Gene có tham số không phải số

```python
matches = sum(
    1 for k in common_keys
    if round(float(gene_a[k]), 3) == round(float(gene_b[k]), 3)   # ← chạy TRƯỚC
    if isinstance(gene_a[k], (int, float)) and isinstance(gene_b[k], (int, float))  # ← check kiểu chạy SAU
)
```

Python generator với nhiều mệnh đề `if` chạy tuần tự — điều kiện `round(float(gene_a[k]), 3) == ...` được đánh giá **trước** khi kiểm tra kiểu dữ liệu. Với các Gene có tham số dạng chuỗi/nhãn (ví dụ `regime_label`, hoặc các cờ bật/tắt Feature Group dạng bool đã spec ở Phase 3 review Evolution Engine — `True`/`False` thực ra vẫn là `int` con nên không crash, nhưng nhãn kiểu `"trending"` từ RegimeRouter thì crash), `float("trending")` sẽ raise `ValueError` ngay tại bước so sánh, trước khi bộ lọc kiểu kịp chặn.

**Fix** — đảo thứ tự 2 mệnh đề:
```python
matches = sum(
    1 for k in common_keys
    if isinstance(gene_a[k], (int, float)) and isinstance(gene_b[k], (int, float))
    and round(float(gene_a[k]), 3) == round(float(gene_b[k]), 3)
)
```

**Test bổ sung** (Test 16 hiện tại chỉ dùng Gene toàn số, không phát hiện được bug này):
```python
def test_gene_similarity_handles_non_numeric_params():
    """HIGH: Gene có tham số dạng nhãn (regime_label, feature flags) không được làm crash."""
    gene_a = {"thr_pct": 0.27, "regime_label": "trending", "use_bazi": True}
    gene_b = {"thr_pct": 0.27, "regime_label": "sideways", "use_bazi": True}
    h = CandidateHarvester()
    sim = h._gene_similarity(gene_a, gene_b)  # không được raise ValueError
    assert 0.0 <= sim <= 1.0
```

### HIGH-NEW-3: Hai đường tính "PnL thực từ dữ liệu gốc" độc lập — lần thứ 5 tái diễn đúng lớp lỗi "2 nguồn chân lý"

`check_horizon_alignment()` (Task 55.3, trong `reality_gap_evaluator.py`) cần `sandbox_daily_pnls` — chuỗi PnL theo ngày để bootstrap. `replay_audit_from_db()` (Task 55.10a, trong `audit_champion_gene.py`) cũng tính PnL theo ngày từ `dinhso.db`, nhưng ở **file khác, module khác**. Không có gì trong plan xác nhận cả hai cùng gọi 1 hàm lấy dữ liệu gốc — rất có thể mỗi bên tự viết query SQL riêng, dẫn tới nguy cơ 2 con số PnL "thật" khác nhau cho cùng 1 candidate tại cùng 1 thời điểm, tuỳ vào việc đang xem qua cửa nào.

Đây là lần thứ 5 lớp lỗi này xuất hiện trong toàn bộ chuỗi review (vault_cutoff_date tính 2 nơi, DSR tính 2 công thức, artifact naming mỗi Phase tự đặt, atomic write viết lại 3 lần, giờ là PnL replay).

**Fix** — tách hàm lấy dữ liệu gốc thành 1 module dùng chung, cả hai Task cùng gọi:
```python
# src/mlops/signal_replay.py — nguồn chân lý DUY NHẤT cho "PnL ngày từ dinhso.db"
def get_daily_pnl_series(model_name: str, days: int, db_path: str = "dinhso.db") -> list[dict]:
    """Trả về [{"date": ..., "pnl": ..., "has_result": bool}, ...] — dùng chung cho
    cả check_horizon_alignment() và replay_audit_from_db(). KHÔNG viết SQL trùng ở 2 nơi."""
    ...

# reality_gap_evaluator.py
from src.mlops.signal_replay import get_daily_pnl_series
sandbox_series = get_daily_pnl_series(model_name, days=90)

# audit_champion_gene.py
from src.mlops.signal_replay import get_daily_pnl_series
series = get_daily_pnl_series(candidate_name, days=90)
```

---

## III. 🟢 3 Phát Hiện MEDIUM Mới

### MEDIUM-NEW-1: Công thức similarity dùng mẫu số là hợp của TOÀN BỘ khoá — bị pha loãng bởi Feature Mask Evolution

```python
return matches / len(keys_a | keys_b)
```
Với Phase 3 (Feature Mask Evolution, review Evolution Engine v1.1) đã thêm các khoá bật/tắt nhóm feature (`use_stat_base`, `use_macro`...) vào Gene, 2 Gene có thể có core hyperparameter giống hệt nhau nhưng khác nhau ở tổ hợp feature mask → mẫu số bị kéo dài bởi các khoá không liên quan tới "có phải song sinh chiến lược hay không" → similarity bị đánh giá thấp giả tạo, có thể để lọt song sinh thật.

**Fix**: chuẩn hoá trên `len(common_keys)` thay vì hợp toàn bộ:
```python
return matches / len(common_keys) if common_keys else 0.0
```
Đồng thời ghi rõ trong docstring: đây là Gate khác biệt (so sánh **hyperparameter**), bổ sung chứ không thay thế Cross-Generation Diversity Gate (Phase 2, so sánh **output prediction**) — 2 cơ chế bắt 2 loại song sinh khác nhau, không được coi là trùng lặp khi review sau này.

### MEDIUM-NEW-2: `_load_champion_genes()` fallback về `oos_pnl` (Lab PnL) khi thiếu `sandbox_pnl` — tái mở đúng lỗ hổng BUG-09/M-02

```python
'sandbox_pnl': data.get('sandbox_pnl', data.get('oos_pnl', 0))
```
Nếu 1 Champion cũ chưa có field `sandbox_pnl` (ví dụ Champion được promote trước khi Sprint 55 triển khai), hàm này âm thầm dùng `oos_pnl` (PnL Lab/Optuna) để so sánh với `candidate_sandbox_pnl` của ứng viên mới — đúng loại so sánh "táo với cam" mà BUG-09/M-02 đã sửa ở nơi khác.

**Fix**: không fallback âm thầm — bỏ qua Champion đó khỏi phép so sánh, log rõ:
```python
sandbox_pnl = data.get('sandbox_pnl')
if sandbox_pnl is None:
    logger.warning(f"[F-B] Champion {f} thiếu sandbox_pnl — bỏ qua khỏi Cross-Champion Gate")
    continue
```

### MEDIUM-NEW-3: `LEFT JOIN table_results` trong `replay_audit_from_db()` không lọc ngày chưa có kết quả xổ số

```sql
LEFT JOIN table_results r ON s.draw_date = r.draw_date
```
Nếu `r.actual_numbers IS NULL` (kết quả xổ số ngày đó chưa được ghi vào `table_results`, ví dụ do lag đồng bộ), dòng đó vẫn lọt vào `signals` và có thể bị `compute_8_financial_metrics()` tính nhầm thành thua/0đ.

**Fix**: lọc rõ, và log số ngày bị loại để minh bạch:
```sql
WHERE s.model_name = ? AND s.draw_date >= ? AND s.status != 'NO_TRADE'
  AND r.actual_numbers IS NOT NULL
```

---

## IV. Bảng Tổng Hợp Phát Hiện Mới (v3.4)

| # | Phát hiện | Mức độ | Vị trí |
|---|---|---|---|
| CN1 | `REQUIRED_GENE_KEYS` sai tên tham số — chặn ngược toàn bộ A_Allocator | 🔴 CRITICAL | Task 55.10c (F-C) |
| HN1 | F-A giả định candidate mới có live signals — chưa xác nhận Shadow Trading tồn tại | 🟡 HIGH | Task 55.10a (F-A) |
| HN2 | `_gene_similarity()` thứ tự if sai — crash với Gene có tham số không phải số | 🟡 HIGH | Task 55.10b (F-B) |
| HN3 | 2 implementation độc lập cho "PnL ngày thật từ DB" — lần thứ 5 tái diễn | 🟡 HIGH | Task 55.3 vs 55.10a |
| MN1 | Mẫu số similarity dùng union toàn bộ khoá — bị pha loãng bởi Feature Mask | 🟢 MEDIUM | Task 55.10b |
| MN2 | Fallback `oos_pnl` khi thiếu `sandbox_pnl` — tái mở BUG-09/M-02 | 🟢 MEDIUM | Task 55.10b |
| MN3 | LEFT JOIN không lọc ngày chưa có kết quả xổ số | 🟢 MEDIUM | Task 55.10a |

---

## V. Khuyến Nghị Bổ Sung (không phải bug, nhưng nên làm)

### Data Window Glossary — chấm dứt nhầm lẫn thuật ngữ thời gian xuyên tài liệu

Qua 6 review liên tiếp, các khái niệm **Sandbox 90 ngày** (live/forward sau promote), **Vault 120 ngày** (historical holdout cố định), **Holdout 5-10 năm** (toàn bộ WFO backtest), **Active Pool** (dữ liệu train trừ Vault), **Diversity Validation Window** (60 ngày cuối Active Pool) đã bị nhầm lẫn/tính sai ít nhất 4 lần (BUG-15, Vault leakage ở Diversity Gate, Vault leakage tiềm ẩn ở Phase 7-10, và giờ là mập mờ ở F-A). Khuyến nghị tạo 1 file duy nhất:

```markdown
# docs/architecture/data-window-glossary.md
| Tên | Định nghĩa | Công thức ngày | Dùng ở đâu |
|---|---|---|---|
| Active Pool | Toàn bộ dữ liệu train, TRỪ Vault | date < vault_cutoff_date | Mọi training/feature discovery |
| Vault (Tier 2 Holdout) | 120 ngày cố định, chỉ dùng Bootstrap CI | [vault_cutoff - 120, vault_cutoff) | Chỉ Tier 2 Bootstrap, KHÔNG BAO GIỜ dùng để chọn model |
| Sandbox (Live Forward) | N ngày SAU khi model được promote/chạy live | [promoted_at, now) | Reality Gap Evaluator, F-A replay |
| Holdout (Full Backtest) | Toàn bộ 5-10 năm WFO | Toàn bộ lịch sử trừ Vault | So sánh Horizon Alignment (Bootstrap CI) |
```
Mọi Task mới từ Sprint 56 trở đi bắt buộc trích dẫn đúng tên từ bảng này, không tự đặt cách gọi khác.

### Lint Check chống "default ngầm về REAL_XGBOOST"

Bổ sung vào Task 55.1's grep check (đã có cho payout hardcode) một pattern tương tự cho inference_mode:
```bash
grep -rn 'inference_mode.*\.get(.*REAL_XGBOOST' src/ && echo "❌ FOUND: default ngầm về REAL_XGBOOST — vi phạm nguyên tắc C1"
```

---

## VI. Sprint Sequencing Đã Cập Nhật

```
Phase 0-NEW (giữ nguyên v3.3) — Fail Honestly First
  + Task 55.0d (MỚI): Xác nhận Shadow Trading có tồn tại cho candidate staging hay không (HN1)
    → Quyết định phạm vi thật của F-A trước khi code Task 55.10a

Phase 1 — ĐỔI TÊN Task 55.3's data-fetch thành gọi src/mlops/signal_replay.py::get_daily_pnl_series() (HN3)

Phase 2A-EXT (Forensic Gaps) — thứ tự sửa:
  1. Task 55.10a: dùng chung get_daily_pnl_series(), lọc actual_numbers IS NOT NULL (MN3),
     đổi tên hàm nếu HN1 xác nhận không có Shadow Trading
  2. Task 55.10b: SỬA THỨ TỰ if trong _gene_similarity (HN2) TRƯỚC khi viết test;
     mẫu số dùng common_keys (MN1); bỏ fallback oos_pnl (MN2)
  3. Task 55.10c: SỬA REQUIRED_GENE_KEYS thành CORE_PARAM_ALIASES (CN1) —
     BẮT BUỘC test với Gene thật của a_allocator_v2 trước khi merge, không chỉ gene generic

Phase 6 (Verification) — thêm 4 test mới: 
  test_a_allocator_gene_not_blocked_by_key_naming (CN1)
  test_gene_similarity_handles_non_numeric_params (HN2)
  test_signal_replay_single_source_of_truth (HN3 — verify cả 2 caller dùng chung hàm)
  test_replay_excludes_unposted_draw_dates (MN3)
```

---

## VII. Verification Plan Bổ Sung

```powershell
# Test CN1 (CRITICAL): Gene thật của A_Allocator không bị chặn bởi validator sai tên
$env:PYTHONPATH="."; python -c "
from src.mlops.candidate_harvester import CandidateHarvester
real_gene = {'threshold_pct': 45, 'base_kelly_fraction': 0.05, 'leverage_cap': 1.5}
trial = {'trial_id': 1, 'value': 500000.0, 'params': real_gene, 'user_attrs': {}, 'completed_at': None}
h = CandidateHarvester(staging_dir='tests/tmp_staging_cn1')
result = h._write_candidate_file('a_allocator_v2', trial)
assert result is not None, 'CRITICAL CN1: A_Allocator gene bị chặn do REQUIRED_GENE_KEYS sai tên'
print('✅ CN1 PASS')
"

# Test HN2: gene similarity không crash với tham số không phải số
$env:PYTHONPATH="."; python -c "
from src.mlops.candidate_harvester import CandidateHarvester
h = CandidateHarvester()
gene_a = {'thr_pct': 0.27, 'regime_label': 'trending'}
gene_b = {'thr_pct': 0.27, 'regime_label': 'sideways'}
sim = h._gene_similarity(gene_a, gene_b)
assert 0.0 <= sim <= 1.0
print(f'✅ HN2 PASS: sim={sim:.2f}, không crash')
"

# Test HN3: cả 2 caller dùng chung 1 hàm lấy dữ liệu, không tính 2 lần khác công thức
$env:PYTHONPATH="."; python -c "
import inspect
from src.strategy.reality_gap_evaluator import RealityGapEvaluator
from src.scripts.audit_champion_gene import replay_audit_from_db
src1 = inspect.getsource(RealityGapEvaluator.check_horizon_alignment) if hasattr(RealityGapEvaluator, 'check_horizon_alignment') else ''
src2 = inspect.getsource(replay_audit_from_db)
assert 'get_daily_pnl_series' in src1 or 'signal_replay' in src1
assert 'get_daily_pnl_series' in src2 or 'signal_replay' in src2
print('✅ HN3 PASS: cả 2 nơi dùng chung nguồn dữ liệu')
"

# Test MN3: ngày chưa có kết quả xổ số bị loại khỏi audit
$env:PYTHONPATH="."; python -c "
from src.scripts.audit_champion_gene import replay_audit_from_db
result = replay_audit_from_db('MB_m1_match2_win_7_0270_m1_match2', days=90)
assert result.get('status') != 'ERROR'
# Không assert cứng số ngày vì phụ thuộc dữ liệu thật — chỉ xác nhận hàm chạy không crash
print('✅ MN3 PASS (smoke test)')
"
```

---

## VIII. Next Steps

1. **CRITICAL-NEW-1 phải sửa trước khi Task 55.10c merge** — nếu không, Sprint 55 sẽ tự vô hiệu hoá chính mục tiêu BUG-11/12 mà nó vừa dày công sửa, qua một cửa hoàn toàn khác (Harvester thay vì Reality Gap Evaluator). Đây là lý do tại sao mọi Gate mới cần test bằng đúng Gene thật của A_Allocator, không phải gene generic.
2. Trả lời câu hỏi thiết kế HN1 (Shadow Trading có tồn tại không) **trước khi** viết code Task 55.10a — quyết định này ảnh hưởng tên hàm, phạm vi DoD, và cả kỳ vọng "80% db_replay success rate".
3. Tạo `src/mlops/signal_replay.py` như nguồn chân lý duy nhất cho "PnL ngày thật từ DB" (HN3) — đây là lần thứ 5 lớp lỗi "2 nguồn chân lý" xuất hiện; nên coi đây là bài học tổ chức đội nhóm, không chỉ bug đơn lẻ.
4. Sau khi sửa CN1/HN1/HN2/HN3, chạy lại toàn bộ 17 test gốc + 4 test mới (21 tổng) trước khi coi Sprint 55 là hoàn tất.
5. Viết `docs/architecture/data-window-glossary.md` — không bắt buộc cho Sprint 55, nhưng nên làm trước Sprint 56 để tránh lặp lại đúng lớp lỗi này lần thứ 6.
