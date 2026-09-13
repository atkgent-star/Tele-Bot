# Kế Hoạch Triển Khai Hoàn Thiện v3.2 — Chu Trình Khép Kín 8 Chặng
**ABI Council Deep Review — 2026-08-29**

---

## Tóm tắt đánh giá bản gốc

Bản v3.1 là audit rất kỹ lưỡng — 15 bug được định vị đúng dòng code, 9 thành phần mock được phân loại rủi ro hợp lý, và có 5 bug "Hội đồng mới phát hiện" (BUG-11 đến BUG-15) cho thấy vòng review trước đã làm việc nghiêm túc. Hướng xử lý BUG-02/12 (thay hardcode bằng mô phỏng Kelly 90 ngày thật) và M-03 (cấm PCA giả, fail loudly thay vì fallback) đúng kỷ luật đã thiết lập xuyên suốt các review trước.

Council phát hiện **2 vấn đề CRITICAL** — một trong số đó nghiêm trọng nhất trong toàn bộ chuỗi review này, vì nó làm chính module được xây để bắt lỗi ảo giác lại trở thành nguồn tạo ra ảo giác mới — và một loạt HIGH/MEDIUM liên quan đến kiểm thử yếu và sự trùng lặp logic promote lần thứ ba.

---

## I. 🔴 2 Phát Hiện CRITICAL

### CRITICAL-1: Fix BUG-01 không triệt tiêu Synthetic Fallback — nó NGỤY TRANG Synthetic Fallback thành `REAL_XGBOOST`

Đây là phát hiện nghiêm trọng nhất trong toàn bộ chuỗi review. `reality_gap_evaluator.py` tồn tại với đúng một mục đích: **phát hiện khi ML claims không khớp thực tế**. Fix đề xuất cho BUG-01:

> "Trong `_find_model_files()`: Tự động gọi `synthesize_booster_weights(base_name, fast_mode=True)` nạp file trọng số mới tạo trước khi trả về."

Và test verification xác nhận:
```python
res = ev.evaluate_candidate('MB_m1_match2_win_7_0270_m1_match2', days=90)
assert res['inference_mode'] == 'REAL_XGBOOST'   # ← đây chính là vấn đề
```

**Tại sao đây không phải là fix, mà là một dạng fallback mới, nguy hiểm hơn fallback cũ:**

- PATH C cũ (ước tính PnL từ win_rate) ít nhất còn "trung thực" theo nghĩa nó không giả vờ là kết quả từ 1 booster XGBoost thật.
- PATH B mới **tạo ra 1 file trọng số booster tổng hợp (synthesized)** — không hề đi qua Optuna, Survival Gate (DSR ≥ 0.95), Diversity Gate, hay bất kỳ cơ chế kiểm định nào đã xây dựng xuyên suốt các review trước — rồi **gắn nhãn `inference_mode == 'REAL_XGBOOST'`** cho nó.
- Hậu quả: một model **chưa từng được train và kiểm định thật** có thể đi thẳng qua toàn bộ chuỗi audit (BUG-09, BUG-11, `production_ready`) như thể nó là Champion chính danh, vì mọi gate downstream chỉ check `inference_mode == 'REAL_XGBOOST'` mà không phân biệt được nguồn gốc.
- Đây chính xác là loại "ảo giác PnL" mà toàn bộ tài liệu này đặt mục tiêu #1 để triệt tiêu — nhưng fix lại tái tạo nó dưới một cái tên đáng tin cậy hơn.

**Fix đúng**: KHÔNG bao giờ để synthesized booster mạo danh `REAL_XGBOOST`. Tạo `inference_mode` riêng, và loại nó khỏi mọi đường dẫn tới `production_ready`:

```python
# _find_model_files() — sửa lại
def _find_model_files(self, base_name: str):
    model_path = self._locate_real_booster(base_name)
    if model_path is not None:
        return model_path, "REAL_XGBOOST"

    # KHÔNG tự ý synthesize để lấp chỗ trống.
    # Đây là audit thất bại — phải báo cáo trung thực, không che giấu bằng dữ liệu giả.
    logger.error(
        f"[RealityGap] Không tìm thấy booster thật cho {base_name}. "
        f"Audit KHÔNG THỂ tiếp tục — model này chưa được đưa vào evaluation."
    )
    raise ModelArtifactMissingError(
        f"{base_name}: thiếu file booster thật. Không audit bằng dữ liệu tổng hợp."
    )
```

Nếu có nhu cầu nghiệp vụ thực sự cần một baseline tạm thời (ví dụ để không chặn toàn bộ pipeline khi 1 file bị lỗi mạng lúc sync), baseline đó phải:
1. Có `inference_mode` riêng biệt, ví dụ `"SYNTHESIZED_PLACEHOLDER"`.
2. **Không bao giờ** được phép đạt `production_ready = True`, khoá cứng bằng assertion, không chỉ bằng quy ước đặt tên:
```python
PRODUCTION_ELIGIBLE_MODES = {"REAL_XGBOOST", "PORTFOLIO_ALLOCATOR", "TRADE_LOG"}  # KHÔNG chứa SYNTHESIZED_PLACEHOLDER

production_ready = (
    status == "PASS"
    and inference_mode in PRODUCTION_ELIGIBLE_MODES  # chặn cứng tại đây, không dựa vào logic rải rác
    and ...
)
```
3. Được gắn cờ hiển thị rõ trên Dashboard (`MlAuditHub.jsx`) — ví dụ badge "⚠️ Dữ liệu tổng hợp — chưa audit thật" — để người vận hành không nhầm với Champion đã qua kiểm định.

**Sửa lại Test 1** cho đúng mục đích (bắt lỗi, không xác nhận hành vi nguy hiểm):
```python
# Test đúng: khi thiếu booster thật, evaluator PHẢI báo lỗi trung thực, KHÔNG âm thầm tổng hợp
from src.strategy.reality_gap_evaluator import RealityGapEvaluator, ModelArtifactMissingError
ev = RealityGapEvaluator()
try:
    ev.evaluate_candidate('MB_nonexistent_model_test', days=90)
    assert False, "Phải raise ModelArtifactMissingError khi không có booster thật"
except ModelArtifactMissingError:
    print("✅ Đúng: evaluator từ chối audit bằng dữ liệu tổng hợp, không giả vờ là REAL_XGBOOST")
```

### CRITICAL-2: Fix BUG-13 là con đường promote **thứ ba** tự phát minh lại logic đã fix ở review Pipeline Gap — không tái sử dụng

BUG-13 mô tả đúng 3 triệu chứng: không dọn staging, không cập nhật `holdout_results.json`, thiếu Deduplication Gate. Đây **chính xác là GAP-2, GAP-4, GAP-7** đã được định vị và vá ở review Champion Pipeline Gap v1.1 (`post_promote_hook_locked()`, `pipeline_state.json`, atomic write) — nhưng qua 1 code path khác (`autonomous_pipeline.py` Chặng 7, thay vì `hub_client.py`).

Cộng thêm document Stage 2/3 vừa review cũng có 1 con đường promote thứ ba khác nữa (Evolution Engine hook trong `base_stream_trainer.py`, Mục V của review đó). Vậy hiện tại có **3 code path độc lập cùng làm 1 việc** ("khi có model mới đủ tốt → promote → cập nhật leaderboard → dọn dẹp"), mỗi path tự viết lại logic riêng, mỗi path có bug khác nhau ở các điểm khác nhau. Đây là nguồn gốc trực tiếp của việc bug cứ tái diễn (GAP-4/5 → BUG-13 → rồi sẽ còn tái diễn ở path thứ tư nếu không hợp nhất ngay bây giờ).

**Fix đúng — KHÔNG viết lại logic Chặng 7, mà gọi thẳng hook đã có**:
```python
# autonomous_pipeline.py — Chặng 7, thay vì tự viết lại toàn bộ logic
from src.mlops.post_promote_hook import run_post_promote_hook_locked  # đã spec ở review Pipeline Gap v1.1

def _stage_7_auto_promote(self, candidate_path: str, champion_hash: str):
    shutil.copy2(candidate_path, "models_champion/")
    os.remove(candidate_path)  # dọn staging — BUG-13 triệu chứng 1

    # Không tự gọi report_mlops_v2_top10 / dedup ở đây — hook đã làm đủ và đúng thứ tự
    run_post_promote_hook_locked(champion_hash=champion_hash)  # xử lý cả BUG-13 triệu chứng 2 & 3
```

Nếu Evolution Engine (base_stream_trainer.py) và Autonomous Pipeline (autonomous_pipeline.py) là 2 quy trình train khác nhau (Local Swarm Evolution vs Cloud Autonomous Cycle) thật sự cần tồn tại song song, thì **cả hai đều phải gọi chung 1 hook**, không phải mỗi bên viết phiên bản riêng. Đây là điều kiện tiên quyết trước khi merge BUG-13.

---

## II. 🟡 4 Phát Hiện HIGH

### HIGH-1: Test verification cho BUG-11/BUG-12 dùng điều kiện `OR` yếu — luôn PASS kể cả khi bug chưa fix

```python
assert res['sandbox_simulated']['max_drawdown_vnd'] != 1500000.0 or res['sandbox_simulated']['pnl'] is not None
```
`pnl is not None` gần như luôn đúng ngay cả với code cũ (code cũ vẫn gán `pnl` từ Gene, chỉ có `max_drawdown` mới bị hardcode) — nghĩa là test này **PASS ngay cả khi BUG-12 chưa được fix thật sự**, cho cảm giác an toàn giả.

**Fix**:
```python
assert res['sandbox_simulated']['max_drawdown_vnd'] != 1500000.0, \
    "BUG-12 CHƯA fix: max_drawdown_vnd vẫn là giá trị hardcode 1.5 triệu"
assert res['sandbox_simulated']['total_wagered_vnd'] != res['sandbox_simulated'].get('trade_count', 0) * 50000.0, \
    "BUG-12 CHƯA fix: total_wagered_vnd vẫn tính theo công thức cố định 50k/lệnh"
```

### HIGH-2: Fix BUG-15 (Audit Horizon Alignment) chưa đủ chặt — nên dùng khoảng tin cậy (Bootstrap CI) thay vì % chênh lệch phẳng

"Chuẩn hóa đối soát theo Daily Average PnL hoặc ROI%" đúng hướng nhưng còn hời hợt: so sánh trung bình ngày của 90 ngày Sandbox với trung bình ngày của 5-10 năm Holdout **giả định tính dừng (stationarity)** — điều mà chính review Match2/Allocator v1.4 đã cảnh báo không đúng (Circuit Breaker động §3, DiscountModel theo Regime Shift ở review Evolution Engine). Một cửa sổ 90 ngày may/rủi vẫn có thể lệch xa trung bình dài hạn mà không phải do model sai — chỉ do biến động ngẫu nhiên tự nhiên.

**Fix**: tái sử dụng khái niệm **Bootstrap 95% CI** đã dùng cho Tier 2 Vault Verification (Match2/Allocator v1.4):
```python
def check_horizon_alignment(sandbox_daily_pnls: list, holdout_daily_pnls: list, confidence=0.95) -> dict:
    """
    Thay vì so % chênh lệch phẳng, kiểm tra Sandbox trung bình 90 ngày
    có nằm trong khoảng tin cậy bootstrap của phân phối Holdout hay không.
    """
    boot_means = [np.mean(np.random.choice(holdout_daily_pnls, size=90, replace=True)) for _ in range(2000)]
    lower, upper = np.percentile(boot_means, [(1-confidence)/2*100, (1+confidence)/2*100])
    sandbox_mean = np.mean(sandbox_daily_pnls)
    within_ci = lower <= sandbox_mean <= upper
    return {"within_ci": within_ci, "ci_lower": lower, "ci_upper": upper, "sandbox_mean": sandbox_mean}
```
Nếu `within_ci == False` mới cảnh báo `PNL_MISMATCH` — tránh false positive do coi 90 ngày là mẫu quá nhỏ so với 10 năm nhưng vẫn đòi khớp % tuyệt đối.

### HIGH-3: Phụ thuộc BUG-09 → BUG-02/12 chỉ dựa vào thứ tự Giai Đoạn, chưa có guard runtime

Bản gốc đặt đúng thứ tự (Giai Đoạn 1 sửa `_run_allocator_portfolio_simulation` trước khi Giai Đoạn 2 đổi nguồn dữ liệu `quality_gate.py` sang `_audit.json`) — nhưng đây chỉ là quy ước tổ chức sprint, không phải ràng buộc code. Nếu 2 kỹ sư làm song song hoặc merge nhầm thứ tự, `quality_gate.py` có thể đọc `_audit.json` chứa PnL vẫn còn hardcode.

**Fix**: thêm 1 sentinel check trong `_audit.json` writer, để `quality_gate.py` tự chối nếu dữ liệu chưa qua mô phỏng thật:
```python
# Trong reality_gap_evaluator.py, khi ghi _audit.json cho A_Allocator
audit_result["simulation_source"] = "portfolio_simulation_v2" if used_real_sim else "legacy_hardcoded"

# Trong quality_gate.py
if audit_data.get("simulation_source") != "portfolio_simulation_v2":
    raise QualityGateError("A_Allocator audit chưa qua mô phỏng thật — không thể dùng để Quality Gate")
```

### HIGH-4: M-03 (Dummy PCA trong `vault_rotator.py`) có thể là bản triển khai PCA thứ hai, song song với PCA Fit-on-Train đã spec ở Match2/Allocator v1.4

`vault_rotator.py::refit_regime_pca()` là 1 hàm PCA khác với PCA 5-D trong `base_stream_trainer.py` (Match2 review). Chưa rõ đây là 2 mục đích khác nhau (regime detection PCA vs feature PCA) hay là 1 module bị trùng lặp logic. Nếu là 2 mục đích khác nhau thì không sao — nhưng cần xác nhận rõ trong plan, và nếu đúng là PCA khác mục đích, vẫn nên tuân theo cùng kỷ luật Fit-on-Train + embargo đã chốt, không tự có luật riêng.

**Khuyến nghị**: trước khi implement M-03, xác nhận với code thật: `refit_regime_pca()` phục vụ Regime Router (Phase 9, review Stage 2/3) hay là artifact khác. Nếu trùng mục đích với PCA 5-D, hợp nhất thành 1 module dùng chung.

---

## III. 🟢 2 Phát Hiện MEDIUM

### MEDIUM-1: Test E2E (Test 4) chỉ verify `status == COMPLETED`, không verify nội dung fix BUG-13 thật sự đúng

```python
report = autonomous_orchestrator.run_autonomous_cycle(mode='review')
assert report['status'] == 'COMPLETED'
assert len(report['stages_completed']) == 8
```
Test này pass được ngay cả khi staging chưa được dọn hay leaderboard chưa cập nhật — nó chỉ chứng minh pipeline chạy hết 8 chặng, không chứng minh chặng 7 làm đúng việc.

**Fix** — bổ sung assertion nội dung:
```python
promoted_file_still_in_staging = os.path.exists(f"models_staging/{promoted_candidate_filename}")
assert not promoted_file_still_in_staging, "BUG-13 triệu chứng 1 chưa fix: file vẫn còn trong staging"

holdout_mtime_before = os.path.getmtime("cache/holdout_results.json")
# ... chạy cycle ...
holdout_mtime_after = os.path.getmtime("cache/holdout_results.json")
assert holdout_mtime_after > holdout_mtime_before, "BUG-13 triệu chứng 2 chưa fix: holdout_results.json không được cập nhật"
```

### MEDIUM-2: `_run_allocator_portfolio_simulation()` nên tái sử dụng `compute_final_stake_fraction()` đã chốt, không viết lại logic Kelly riêng

BUG-02/12 mô tả "chạy logic Kelly động từ Gene" — cần xác nhận đây là gọi lại đúng hàm `compute_final_stake_fraction()` (bao gồm Circuit Breaker động, trần `MAX_EFFECTIVE_EXPOSURE=0.15`) đã chốt ở Match2/Allocator v1.4 §3, không phải một bản Kelly tính riêng cho mục đích audit. Nếu là 2 công thức khác nhau, kết quả Sandbox audit có thể không phản ánh đúng hành vi production thật — chính là lỗi Audit Horizon dạng khác.

---

## IV. Bảng Tổng Hợp Phát Hiện

| # | Phát hiện | Mức độ | Liên quan |
|---|---|---|---|
| C1 | BUG-01 fix ngụy trang synthesized booster thành `REAL_XGBOOST` | 🔴 CRITICAL | Toàn bộ mục tiêu #1 của tài liệu |
| C2 | BUG-13 fix là con đường promote thứ 3 tự phát minh lại, không tái sử dụng `post_promote_hook` | 🔴 CRITICAL | Review Pipeline Gap v1.1 (GAP-2/4/7) |
| H1 | Test BUG-11/12 dùng `OR` yếu — luôn pass kể cả bug chưa fix | 🟡 HIGH | Verification Suite |
| H2 | BUG-15 fix dùng % chênh lệch phẳng thay vì Bootstrap CI | 🟡 HIGH | Review Match2/Allocator v1.4 §5 (Tier 2 Bootstrap) |
| H3 | Phụ thuộc BUG-09→BUG-02/12 chỉ dựa thứ tự sprint, thiếu runtime guard | 🟡 HIGH | — |
| H4 | M-03 PCA có thể trùng lặp với PCA 5-D đã spec, cần xác nhận | 🟡 HIGH | Review Match2/Allocator v1.4 §1 |
| M1 | Test E2E không verify nội dung fix BUG-13, chỉ verify pipeline chạy hết | 🟢 MEDIUM | Verification Suite |
| M2 | Portfolio Simulation nên tái dùng `compute_final_stake_fraction()`, không viết lại Kelly riêng | 🟢 MEDIUM | Review Match2/Allocator v1.4 §3 |

---

## V. Quy Trình Thực Thi Đã Sửa

```
Giai Đoạn 0 (mới, bắt buộc trước Giai Đoạn 1) — Định nghĩa lại "thất bại trung thực"
  ↓ Thêm ModelArtifactMissingError, inference_mode "SYNTHESIZED_PLACEHOLDER" bị chặn cứng khỏi production_ready (C1)
  ↓ Xác nhận vault_rotator.py::refit_regime_pca() có trùng PCA 5-D không (H4)

Giai Đoạn 1: CORE REALITY GAP SANDBOX ENGINE
  1. _find_model_files() KHÔNG synthesize — raise lỗi trung thực khi thiếu booster thật (C1, sửa lại BUG-01)
  2. _run_allocator_portfolio_simulation() — BẮT BUỘC gọi compute_final_stake_fraction() đã chốt, không viết Kelly riêng (M2)
  3. Mở rộng inference_mode cho A_Allocator (BUG-11) — CHỈ sau khi bước 2 xong, có sentinel simulation_source (H3)
  4. _benchmark_against_current_champion() — dùng Bootstrap CI thay vì % phẳng (H2, sửa lại BUG-15)

Giai Đoạn 2: QUALITY GATE & PRE-PROMOTE AUDIT
  1. Đổi nguồn dữ liệu sang _audit.json — CHỈ chấp nhận nếu simulation_source == "portfolio_simulation_v2" (H3)
  2. Áp dụng check_horizon_alignment() Bootstrap CI cho run_pre_promote_audit() (H2)

Giai Đoạn 3: DATA INTEGRITY & VAULT ROTATOR
  1. Xóa dummy_df, raise exception khi thiếu feature cache (M-03) — giữ nguyên hướng bản gốc, đúng kỷ luật

Giai Đoạn 4: AUTONOMOUS MASTER PIPELINE
  1. Chặng 7: gọi run_post_promote_hook_locked() thay vì tự viết lại logic dedup/report (C2, sửa lại BUG-13)
  2-5. Giữ nguyên các fix BUG-04/05/06/07/08/14 của bản gốc — không có vấn đề kiến trúc

Giai Đoạn 5: API SAFETY & FRONTEND DASHBOARD POLISH
  1. Thêm badge "⚠️ Dữ liệu tổng hợp" trên MlAuditHub.jsx cho mọi entry inference_mode == SYNTHESIZED_PLACEHOLDER (C1)
  2. Giữ nguyên phần còn lại của bản gốc
```

---

## VI. Verification Plan Bổ Sung

```powershell
# Test C1: Evaluator PHẢI raise lỗi trung thực khi thiếu booster thật — KHÔNG âm thầm tổng hợp
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import RealityGapEvaluator, ModelArtifactMissingError
ev = RealityGapEvaluator()
try:
    ev.evaluate_candidate('MB_nonexistent_test_model', days=90)
    assert False, 'Phải raise ModelArtifactMissingError'
except ModelArtifactMissingError:
    print('✅ C1 PASS: Evaluator từ chối audit bằng dữ liệu tổng hợp')
"

# Test C1b: SYNTHESIZED_PLACEHOLDER (nếu có dùng cho mục đích khác) không bao giờ đạt production_ready
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import PRODUCTION_ELIGIBLE_MODES
assert 'SYNTHESIZED_PLACEHOLDER' not in PRODUCTION_ELIGIBLE_MODES
print('✅ C1b PASS')
"

# Test C2: Chặng 7 gọi đúng post_promote_hook_locked, không tự viết logic riêng
$env:PYTHONPATH="."; python -c "
import inspect
from src.mlops.autonomous_pipeline import AutonomousOrchestrator
src = inspect.getsource(AutonomousOrchestrator._stage_7_auto_promote)
assert 'run_post_promote_hook_locked' in src, 'Chặng 7 phải gọi hook dùng chung, không tự viết lại logic promote'
print('✅ C2 PASS')
"

# Test H1: Assertion BUG-12 đúng chuẩn (AND, không phải OR yếu)
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import RealityGapEvaluator
ev = RealityGapEvaluator()
res = ev.evaluate_candidate('MB_a_allocator_v2_win_0_0012_a_allocator_v2', days=90)
assert res['sandbox_simulated']['max_drawdown_vnd'] != 1500000.0
assert res['sandbox_simulated'].get('simulation_source') == 'portfolio_simulation_v2'
print('✅ H1/H3 PASS: A_Allocator dùng mô phỏng thật, có sentinel xác nhận')
"

# Test H2: Bootstrap CI check hoạt động đúng — sandbox lệch xa phải bị cảnh báo, sandbox trong khoảng phải PASS
$env:PYTHONPATH="."; python -c "
import numpy as np
from src.scripts.audit_champion_gene import check_horizon_alignment
np.random.seed(1)
holdout = np.random.normal(1000, 500, 2500).tolist()
sandbox_normal = np.random.normal(1000, 500, 90).tolist()
sandbox_extreme = (np.random.normal(1000, 500, 90) + 5000).tolist()
r1 = check_horizon_alignment(sandbox_normal, holdout)
r2 = check_horizon_alignment(sandbox_extreme, holdout)
assert r1['within_ci'] == True, 'Sandbox bình thường phải nằm trong CI'
assert r2['within_ci'] == False, 'Sandbox lệch xa phải bị phát hiện'
print('✅ H2 PASS: Bootstrap CI phân biệt đúng')
"

# Test M1: E2E verify nội dung, không chỉ status
$env:PYTHONPATH="."; python -c "
import os, json, glob
from src.mlops.autonomous_pipeline import autonomous_orchestrator
before = os.path.getmtime('cache/holdout_results.json')
report = autonomous_orchestrator.run_autonomous_cycle(mode='review')
after = os.path.getmtime('cache/holdout_results.json')
assert report['status'] == 'COMPLETED'
if report.get('promoted_count', 0) > 0:
    assert after > before, 'holdout_results.json phải được cập nhật khi có promote'
print('✅ M1 PASS')
"
```

---

## VII. Next Steps

1. **Ưu tiên tuyệt đối**: sửa CRITICAL-1 trước bất kỳ việc gì khác. Đây là lỗi có thể khiến model chưa từng qua kiểm định thật đi vào production dưới nhãn hợp lệ — rủi ro tài chính trực tiếp, không chỉ là nợ kỹ thuật.
2. Sửa CRITICAL-2 bằng cách nối Chặng 7 vào `post_promote_hook_locked()` đã có — không viết thêm 1 phiên bản logic promote nào nữa trong bất kỳ file nào của hệ thống. Nếu phát hiện thêm code path promote thứ 4 trong tương lai, quy tắc là luôn nối vào hook chung, không bao giờ viết mới.
3. Thay toàn bộ assertion kiểu `A or B` yếu trong Verification Suite bằng assertion trực tiếp đúng ý định kiểm thử (H1) — review lại các test cũ đã viết ở các plan trước để phát hiện dạng lỗi tương tự.
4. Xác nhận `vault_rotator.py::refit_regime_pca()` với code thật trước khi implement M-03 — nếu trùng PCA 5-D, hợp nhất ngay, không để 2 bản song song trôi dạt (H4).
5. Sau khi Giai Đoạn 0-2 hoàn tất, chạy lại toàn bộ Verification Suite gốc + bổ sung ở Mục VI trước khi cho phép A_Allocator thăng hạng lần đầu tiên qua cổng mới.
