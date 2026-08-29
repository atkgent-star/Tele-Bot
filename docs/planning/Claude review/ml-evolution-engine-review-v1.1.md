# ML Evolution Upgrade v1.1 — True Continual Evolution Engine
**ABI Research Council Deep Review — 2026-08-29**

---

## Tóm tắt đánh giá bản gốc

Root Cause Analysis đúng — 5 nguyên nhân "Gene Song Sinh" (HP space hẹp, thiếu warm-start, dedup không xuyên thế hệ, feature set cố định, thiếu áp lực cạnh tranh) là chẩn đoán chính xác. Phase 1, 2, 4 định hướng đúng.

Council phát hiện **3 mâu thuẫn nội tại** giữa các Phase — nếu implement đúng như bản gốc, các Phase sẽ **tự triệt tiêu lẫn nhau** hoặc **vi phạm nguyên tắc Vault Isolation** đã khóa ở review trước (Match2/A_Allocator v1.4). Đây là phần quan trọng nhất của review này.

---

## I. 🔴 3 Mâu Thuẫn Nội Tại Cần Xử Lý Trước Khi Code

### MÂU THUẪN 1: Warm-Start (Phase 1) tự làm Trial #0 bị Diversity Gate (Phase 2) loại

**Vấn đề logic**: Phase 1 enqueue chính Gene của Champion hiện tại làm Trial #0. Phase 2 tính correlation giữa mọi ứng viên với các Champion hiện có trên `models_champion/`. Trial #0 **chính là** Champion hiện tại → correlation với chính nó ≈ 1.0 → Diversity Gate sẽ **luôn luôn reject Trial #0** với lý do "Song Sinh" — dù đó là hành vi đúng-như-thiết-kế, không phải bug.

Đây không hẳn là lỗi, nhưng nếu không nói rõ trong code, người review log sau này sẽ hoang mang thấy Trial #0 luôn bị reject.

**Giải pháp**: Làm rõ vai trò của Trial #0 — nó **không nhằm được promote**, chỉ dùng để:
1. Thiết lập baseline `best_existing_dsr` cho Survival Gate (Phase 1).
2. "Mồi" TPE surrogate model biết vùng nào đã tốt, để khám phá lân cận hiệu quả hơn random.

```python
# Đánh dấu rõ trial nào là warm-start, để loại khỏi promotion candidate pool
def optuna_objective(trial):
    is_warm_start_trial = (trial.number == 0 and _was_warm_started)
    ...
    if is_warm_start_trial:
        trial.set_user_attr("is_reference_only", True)  # không xét promote

# Trong vòng lặp chọn ứng viên để promote:
candidates = [t for t in study.trials if not t.user_attrs.get("is_reference_only")]
```

### MÂU THUẪN 2: Warm-Start làm TPE hội tụ hẹp hơn — ngược mục tiêu đa dạng hóa

**Vấn đề toán học sâu hơn**: `study.enqueue_trial(gene)` không chỉ "gợi ý" — nó **định hình trực tiếp** surrogate model $l(x)$/$g(x)$ của TPE ngay từ đầu. Vì TPE là thuật toán exploitation-biased quanh các điểm tốt đã biết, việc mồi bằng chính Champion cũ có xu hướng khiến **các trial tiếp theo tập trung quanh vùng lân cận Champion cũ nhiều hơn**, chứ không phải ít hơn — **về mặt bản chất đi ngược lại mục tiêu chống Song Sinh** của toàn bộ document.

**Giải pháp**: Warm-Start chỉ nên dùng cho **một phần nhỏ** budget trial (ví dụ 1-2 trong tổng 50), không để nó chi phối phần còn lại của search:
```python
if len(study.trials) < 10:
    current_champion = _load_current_champion_gene(...)
    if current_champion:
        study.enqueue_trial(current_champion)
        # Ngay sau đó, ép n_startup_trials của TPE Sampler tăng lên
        # để các trial kế tiếp không bị neo quá gần warm-start point
        sampler = optuna.samplers.TPESampler(n_startup_trials=15, multivariate=True)
```

Cân nhắc thêm: nếu mục tiêu là **hội tụ nhanh** (giảm thời gian train, như bảng Estimated Impact ghi "-30%") thì Warm-Start đúng hướng. Nếu mục tiêu là **đa dạng hóa** thì Warm-Start và Diversity Gate đang kéo hai hướng ngược nhau. Bản gốc chưa nói rõ ưu tiên nào cao hơn khi 2 mục tiêu xung đột — cần quyết định tường minh, không để ẩn trong code.

### MÂU THUẪN 3: Continual Booster (Phase 5) và Diversity Gate (Phase 2) triệt tiêu lẫn nhau hoàn toàn

Đây là mâu thuẫn nghiêm trọng nhất. `xgb_model=prev_model_path` tiếp tục train từ cây cũ — output của model mới **gần như chắc chắn** tương quan cao (>0.9) với model cũ, vì phần lớn cấu trúc cây được giữ nguyên. Nếu Phase 2 và Phase 5 cùng bật, **100% candidate từ Continual mode sẽ bị Diversity Gate reject** — tính năng Phase 5 trở nên vô dụng khi kết hợp với Phase 2.

**Giải pháp**: Ghi rõ trong config — `CONTINUAL_LEARNING=1` và Cross-Generation Diversity Gate **loại trừ lẫn nhau** (mutually exclusive), không chạy chung 1 session:
```python
if os.environ.get("CONTINUAL_LEARNING") == "1" and os.environ.get("DIVERSITY_GATE_ENABLED", "1") == "1":
    raise ConfigError(
        "CONTINUAL_LEARNING và DIVERSITY_GATE xung đột mục tiêu (kế thừa vs đa dạng hóa). "
        "Chọn 1 trong 2 cho phiên train này."
    )
```
Council khuyến nghị: giữ Phase 5 tắt mặc định như bản gốc đã đề xuất, và nếu bật thử nghiệm, chỉ chạy trên 1 stream cô lập, tắt Diversity Gate riêng cho stream đó — không để 2 cơ chế cùng đánh giá 1 candidate pool.

---

## II. 🔴 Vault Leakage Qua Diversity Gate (phát hiện mới, nghiêm trọng)

**Vấn đề**: Phase 2 dùng `new_preds_on_vault` — dự đoán trên **chính 120 ngày Vault** — làm cơ sở tính correlation để quyết định loại hay giữ ứng viên. Điều này vi phạm trực tiếp nguyên tắc **Vault Isolation** đã khóa ở review Match2/A_Allocator v1.4 (§2-§3): *Vault chỉ được dùng cho kiểm định Tier 2 Bootstrap, không được dùng làm tín hiệu chọn lọc trong vòng lặp training.*

Cụ thể tại sao đây là leakage dù không train trực tiếp trên nhãn Vault:
- Mỗi candidate trong swarm (có thể hàng chục/trăm) đều được **chấm điểm sống-còn dựa một phần trên hành vi của nó trên Vault**.
- Đây là một dạng **multiple-testing trên tập holdout** — càng nhiều candidate bị lọc qua Vault, Vault càng "hao mòn" giá trị làm kiểm định độc lập cho Tier 2 Bootstrap sau này, vì model cuối cùng được chọn gián tiếp đã "nhìn thấy" phản hồi từ Vault nhiều lần trong quá trình evolution.

**Giải pháp**: Tách riêng "Diversity Validation Window" khỏi Vault — dùng một lát cắt cuối của **Active Training Pool** (ví dụ 60 ngày ngay trước `vault_cutoff_date`, đã có sẵn từ `partition_manifest.json`), không đụng tới 120 ngày Vault:

```python
def _get_diversity_validation_dates(vault_cutoff_date, window_days=60):
    """Lấy 60 ngày cuối của Active Pool — KHÔNG phải Vault — để làm cơ sở Diversity Gate."""
    return [d for d in active_pool_dates if vault_cutoff_date - timedelta(days=window_days) <= d < vault_cutoff_date]

# Trong _cross_generation_diversity_gate:
diversity_dates = _get_diversity_validation_dates(vault_cutoff_date)
# Dùng diversity_dates thay vault_dates cho toàn bộ Phase 2
```

Vault (120 ngày) chỉ chạm tới **đúng 1 lần** — ở bước Tier 2 Bootstrap cuối cùng, sau khi Champion đã được chọn qua toàn bộ Survival + Diversity Gate trên dữ liệu khác.

---

## III. 🟡 Vấn Đề Hiệu Năng: Diversity Gate tính lại prediction của Champion cũ cho MỌI candidate

**Vấn đề**: Pseudocode gọi `_run_inference_for_dates(model_file, ...)` **bên trong** `_cross_generation_diversity_gate`, tức là mỗi candidate mới đều chạy lại inference cho tối đa 5 Champion cũ. Với swarm 50-100 candidates/session, đây là 250-500 lần inference thừa cho các model **không hề đổi** trong suốt phiên train đó.

**Giải pháp**: Tính prediction của các Champion hiện có **1 lần duy nhất** ở đầu phiên (`run_swarm_evolution`), cache lại, tái sử dụng cho toàn bộ candidate:

```python
def run_swarm_evolution(self, ...):
    # Cache 1 lần — không tính lại trong vòng lặp candidate
    existing_champion_preds_cache = self._precompute_existing_champion_predictions(diversity_dates)
    ...
    for candidate in swarm:
        is_diverse, max_corr = self._cross_generation_diversity_gate(
            candidate_preds, existing_champion_preds_cache  # truyền cache vào, không tính lại
        )
```

Việc này giảm chi phí Phase 2 từ $O(n\_candidates \times n\_champions)$ inference calls xuống $O(n\_champions)$ — quan trọng vì bảng Estimated Impact của bản gốc ước tính train nhanh hơn 30% nhờ Warm-Start, nhưng chưa trừ chi phí phát sinh của Phase 2 (và Phase 3) — nếu không sửa bug cache này, con số 30% gần như chắc chắn sai lệch theo hướng lạc quan.

---

## IV. 🟡 Feature Mask Evolution (Phase 3) cần khớp với PCA Fit-on-Train (đã spec ở review trước)

Review Match2/A_Allocator v1.4 §1 đã yêu cầu versioning riêng cho `pca_encoder` theo từng fold. Phase 3 giờ làm cho **không gian feature thay đổi theo từng Gene** — nghĩa là PCA phải fit trên đúng tập feature đã được mask cho Gene đó, và encoder phải lưu kèm **feature mask đã dùng**, không chỉ `fold_id`:

```python
# Mở rộng artifact naming đã spec trước đó:
# pca_encoder_fold_{n}.pkl  →  pca_encoder_fold_{n}_mask_{mask_hash}.pkl
mask_hash = hashlib.md5(str(sorted(active_feature_groups)).encode()).hexdigest()[:8]
encoder_path = f"pca_encoder_fold_{fold_id}_mask_{mask_hash}.pkl"
```

Nếu bỏ qua điều này: model inference sau này load nhầm encoder được fit trên bộ feature khác với bộ feature đang có tại thời điểm trade → lỗi shape mismatch hoặc tệ hơn, silent wrong-dimension bug.

Ngoài ra, cần scope `FEATURE_GROUPS` theo `module_name` — bản gốc để `m2_personal` và `m3_autoregr` cùng nằm trong 1 search space chung cho mọi Trainer, trong khi comment ghi rõ chỉ dùng cho M2/M3 riêng. Nên lọc nhóm feature theo module trước khi đưa vào Optuna space, tránh lãng phí trial cho combination vô nghĩa (M1 toggling feature của M2/M3 không tồn tại).

---

## V. Liên Kết Với Pipeline Promotion (review trước — Champion Pipeline Gap v1.1)

Khi Survival Gate + Diversity Gate cùng PASS và một Champion mới được ghi vào `models_champion/`, đây chính là sự kiện `promoted_count > 0` đã nói ở review Champion Pipeline Gap v1.1. Cần gọi `run_post_promote_hook_locked(champion_hash)` ngay tại điểm này — không lặp lại logic report/audit riêng trong `base_stream_trainer.py`.

```python
# Cuối _save_swarm_champion_with_audit, sau khi ghi file thành công:
from src.mlops.post_promote_hook import run_post_promote_hook_locked
run_post_promote_hook_locked(champion_hash=new_champion_hash)
```

Tránh tình trạng có 2 con đường promote (Local Train qua Evolution Engine mới, và Cloud Train qua `hub_client.py`) mỗi con đường tự viết logic report/audit riêng — dễ lệch nhau y hệt GAP-4/GAP-5 đã phát hiện trước đó.

---

## VI. Phase 0.5 (mới, bắt buộc) — DSR Gate Cứng & Diversity Index Tracking

Phần II-V xử lý được "không còn song sinh trong `models_champion/`" — nhưng không tự động đảm bảo cái sống sót **tốt hơn**, chỉ đảm bảo nó **khác hơn**. 4 khoảng trống dưới đây đóng nốt phần đó.

### 0.5.1 — DSR là điều kiện BẮT BUỘC, không phải khuyến nghị

Survival Gate hiện tại (Phase 1 bản gốc) so `gate_metrics.get("dsr", 0)` — nhưng để đúng chuẩn đã khóa ở review Match2/A_Allocator §5, "dsr" ở đây phải là **Deflated Sharpe Ratio**, tính đến số trials đã thử trong toàn bộ swarm, không phải Sharpe/PnL thô. Khóa cứng bằng assertion, không để trainer nào bỏ qua được:

```python
# base_stream_trainer.py — Survival Gate v2
from src.strategy.deflated_sharpe import deflated_sharpe_ratio  # đã spec ở review trước

def _survival_gate(candidate_metrics: dict, n_trials_this_session: int, best_existing_dsr: float | None) -> bool:
    dsr = deflated_sharpe_ratio(
        sharpe_observed=candidate_metrics["sharpe"],
        n_trials=n_trials_this_session,
        skew=candidate_metrics["skew"],
        kurtosis=candidate_metrics["kurtosis"],
        n_obs=candidate_metrics["n_obs"],
    )
    if dsr < 0.95:
        _log_cemetery(candidate_metrics, reason="dsr_below_threshold", dsr=dsr)
        return False  # Từ chối ngay — dù Diversity Gate có PASS cũng không được promote

    if best_existing_dsr is not None and dsr < best_existing_dsr + MIN_IMPROVEMENT_DSR:
        _log_cemetery(candidate_metrics, reason="insufficient_improvement", dsr=dsr)
        return False

    return True
```

**Thứ tự gate bắt buộc**: `_survival_gate()` (DSR) chạy **trước** `_cross_generation_diversity_gate()` — vì đa dạng hóa một model đã fail DSR là vô nghĩa, chỉ tổ tốn compute inference thừa (đã sửa ở Mục III).

### 0.5.2 — Diversity Index: đo hiệu quả theo thời gian, không chỉ pass/fail một lần

Thêm 1 metric chạy định kỳ (không phải per-candidate), đo tương quan trung bình giữa các Champion **đang active** trong `trade_champions.json`:

```python
# src/mlops/diversity_index.py
def compute_diversity_index(active_champions: list[str], diversity_dates: list) -> float:
    """
    Trả về correlation trung bình (pairwise) giữa toàn bộ Champion đang active.
    Thấp = đa dạng tốt. Cao = vẫn đang trùng lặp dù đã qua Diversity Gate.
    Dùng diversity_dates (Active Pool, KHÔNG phải Vault) — nhất quán với Mục II.
    """
    preds = {c: _run_inference_for_dates(c, diversity_dates) for c in active_champions}
    corrs = []
    for a, b in itertools.combinations(active_champions, 2):
        corrs.append(abs(np.corrcoef(preds[a], preds[b])[0, 1]))
    return float(np.mean(corrs)) if corrs else 0.0
```

- Chạy 1 lần/tuần (không phải mỗi lần train), ghi vào `champion_lineage.py` (Phase 4) như 1 cột theo thời gian.
- Nếu Diversity Index không giảm sau 4-6 tuần vận hành dù Diversity Gate đã bật → tín hiệu cho biết `corr_threshold=0.85` đang set quá lỏng, hoặc HP space vẫn chưa đủ rộng (đóng nốt khoảng trống #2 dưới).
- Đây là cách duy nhất để biết plan có **thực sự** hiệu quả sau khi triển khai, không chỉ đúng về lý thuyết thiết kế.

### 0.5.3 — Nới trực diện HP Space, không chỉ nới gián tiếp qua Feature Mask

Root cause #1 gốc ("HP Space quá hẹp, TPE luôn hội tụ về cùng 1 đỉnh") mới được xử lý **gián tiếp** qua Feature Mask (Phase 3) — đổi feature space, không đổi HP bounds. Trong cùng 1 feature subset, TPE vẫn có thể hội tụ lặp lại giữa các phiên train khác nhau.

Bổ sung: mở rộng bounds cho các tham số vốn đã hẹp theo Survival Constraint đã khóa ở review trước (`base_kelly ∈ [0.02, 0.10]`, `leverage ∈ [0.0, 3.0]`) — **không nới trần rủi ro** (`MAX_EFFECTIVE_EXPOSURE=0.15` giữ nguyên), chỉ nới độ phân giải tìm kiếm bên trong trần đó:
```python
# Thêm chiều tìm kiếm mới không đụng risk cap:
"threshold_pct": trial.suggest_int("threshold_pct", 0, 99, step=1),  # giữ nguyên
"regime_gate_sensitivity": trial.suggest_float("regime_gate_sensitivity", 0.05, 0.95),  # MỚI — tăng độ phân giải
"synergy_boost_weight": trial.suggest_float("synergy_boost_weight", 0.05, 0.40, step=0.01),  # step nhỏ hơn thay vì continuous mặc định
```
Đây không phải nới rủi ro tài chính — chỉ nới không gian *tìm kiếm chiến lược* trong cùng trần rủi ro đã khóa.

### 0.5.4 — Quyết định Phase 0 (chốt, không để mở)

Council khuyến nghị chốt **ưu tiên Diversity trên Tốc độ** cho giai đoạn đầu triển khai (3 tháng đầu), vì:
- Root cause gốc là "vô ích" (song sinh), không phải "chậm" — vá đúng bệnh trước.
- Sau khi Diversity Index (0.5.2) ổn định (đo được xu hướng giảm rõ ràng qua vài tuần), có thể tăng `n_startup_trials` xuống để lấy lại tốc độ hội tụ mà không đánh đổi lại đa dạng hóa.

```yaml
# config/evolution_engine.yaml
warm_start:
  enabled: true
  n_startup_trials: 15      # ưu tiên đa dạng — KHÔNG giảm xuống < 10 trong 3 tháng đầu
diversity_gate:
  enabled: true
  corr_threshold: 0.85
continual_learning:
  enabled: false             # mutually-exclusive với diversity_gate — xem Mâu thuẫn 3
```

---

## VII. Bảng Tổng Hợp Phát Hiện (đầy đủ)

| # | Phát hiện | Mức độ | Thuộc Phase |
|---|---|---|---|
| 1 | Trial #0 (warm-start) sẽ luôn bị Diversity Gate tự-reject | 🟡 Cần làm rõ logic, không phải bug nghiêm trọng | 1 + 2 |
| 2 | Warm-Start có thể làm TPE hội tụ hẹp hơn, ngược mục tiêu đa dạng hóa | 🔴 Xung đột mục tiêu, đã chốt ở 0.5.4 | 1 |
| 3 | Continual Booster (Phase 5) và Diversity Gate (Phase 2) triệt tiêu lẫn nhau | 🔴 Phải mutually-exclusive bằng config guard | 2 + 5 |
| 4 | Diversity Gate dùng Vault predictions làm tín hiệu chọn lọc → vi phạm Vault Isolation | 🔴 CRITICAL — leakage xuyên document | 2 |
| 5 | Tính lại inference Champion cũ cho mọi candidate — lãng phí compute | 🟡 Bug hiệu năng, làm sai lệch ước tính -30% | 2 |
| 6 | Feature Mask chưa gắn với PCA encoder versioning đã spec trước | 🟡 Rủi ro shape-mismatch khi inference | 3 |
| 7 | FEATURE_GROUPS không scope theo module_name | 🟢 Lãng phí trial, không phải bug nghiêm trọng | 3 |
| 8 | Promotion event chưa nối với `post_promote_hook` đã spec ở review pipeline | 🟡 Nguy cơ lệch giữa 2 con đường promote | 1 + Pipeline |
| **9** | **Diversity Gate lọc "khác nhau" nhưng không đảm bảo "tốt hơn" — thiếu DSR bắt buộc** | 🔴 CRITICAL — mục tiêu gốc (nâng hiệu năng) chưa đạt nếu bỏ qua | 0.5.1 |
| **10** | **Không có cách đo hiệu quả plan theo thời gian sau triển khai** | 🟡 Thiếu observability dài hạn | 0.5.2 |
| **11** | **HP Space vẫn hẹp — Feature Mask chỉ nới gián tiếp, không trực diện** | 🟡 Root cause #1 gốc chưa xử lý hết | 0.5.3 |

---

## VIII. Implementation Sequence Đã Sửa (bản đầy đủ)

```
Phase 0 — Quyết định tường minh: đã CHỐT ở 0.5.4 — ưu tiên Diversity trên Tốc độ trong 3 tháng đầu
  ↓ Ghi vào config/evolution_engine.yaml, không để ẩn trong code

Phase 0.5 (mới, BẮT BUỘC, làm trước Phase 1) — Nền tảng đo lường & gate cứng
  ↓ deflated_sharpe_ratio() tích hợp làm điều kiện PASS/FAIL cứng trong Survival Gate (0.5.1)
  ↓ diversity_index.py — chưa cần chạy ngay, nhưng phải tồn tại trước khi Phase 2 lên production (0.5.2)
  ↓ Mở rộng HP space trực diện trong cùng risk cap (0.5.3)

Phase 1 (Warm-Start + Survival Gate)
  ↓ Survival Gate BẮT BUỘC dùng DSR từ Phase 0.5, không dùng Sharpe/PnL thô
  ↓ Đánh dấu is_reference_only cho Trial #0 (Mâu thuẫn 1)
  ↓ n_startup_trials=15 theo config đã chốt (Mâu thuẫn 2 / 0.5.4)

Phase 2 (Cross-Generation Diversity Gate)
  ↓ Chạy SAU Survival Gate (DSR fail thì không cần tính diversity — tiết kiệm compute)
  ↓ BẮT BUỘC: dùng Diversity Validation Window (Active Pool, không phải Vault) — Mục II
  ↓ BẮT BUỘC: cache existing-champion predictions 1 lần/session — Mục III
  ↓ Kiểm tra: cemetery.jsonl có twin_detected/dsr_below_threshold, và có reference_only cho Trial #0

Phase 3 (Feature Mask Evolution)     ← Hỏi user; khi implement, bắt buộc gắn mask_hash vào encoder naming (Mục IV)
Phase 4 (Champion Lineage Tracker)   ← Thêm Diversity Index (0.5.2) như 1 cột theo thời gian, chạy hàng tuần
Phase 5 (Continual Booster)          ← Config guard mutually-exclusive với Phase 2 (Mâu thuẫn 3), mặc định tắt
```

---

## IX. Verification Plan Bổ Sung

### Automated Tests mới

```bash
# Test: Trial #0 warm-start được đánh dấu reference_only, không lọt vào candidate pool
python -c "
from src.strategy.trainers.base_stream_trainer import optuna_objective
# giả lập trial #0 sau khi warm-start, xác nhận user_attrs['is_reference_only'] == True
"

# Test: Diversity Gate KHÔNG được gọi bằng Vault dates
python -c "
import inspect
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
src = inspect.getsource(BaseStreamTrainer._cross_generation_diversity_gate)
assert 'vault_dates' not in src or 'diversity_dates' in src, \
    'Diversity Gate vẫn đang dùng Vault dates trực tiếp — VI PHẠM Vault Isolation'
"

# Test: Continual Learning + Diversity Gate cùng bật phải raise ConfigError
python -c "
import os
os.environ['CONTINUAL_LEARNING'] = '1'
os.environ['DIVERSITY_GATE_ENABLED'] = '1'
try:
    from src.strategy.trainers.base_stream_trainer import validate_training_config
    validate_training_config()
    assert False, 'Phải raise ConfigError khi 2 cơ chế xung đột cùng bật'
except Exception as e:
    assert 'xung đột' in str(e) or 'ConfigError' in type(e).__name__
"

# Test: Existing-champion predictions chỉ tính 1 lần/session (đo bằng mock call count)
python -m pytest src/tests/test_diversity_gate_caching.py -v

# Test: Survival Gate PHẢI dùng Deflated Sharpe Ratio, không phải Sharpe/PnL thô
python -c "
import inspect
from src.strategy.trainers.base_stream_trainer import _survival_gate
src = inspect.getsource(_survival_gate)
assert 'deflated_sharpe_ratio' in src, \
    'Survival Gate đang dùng metric thô — mục tiêu nâng hiệu năng thực sự sẽ không đạt (Phát hiện #9)'
"

# Test: candidate fail DSR không được tính Diversity Gate (đúng thứ tự, tiết kiệm compute)
python -m pytest src/tests/test_gate_ordering.py -v
```

### Manual Verification (bổ sung trên nền bản gốc)
5. Kiểm tra `pca_encoder_fold_*_mask_*.pkl` được sinh đúng khi Phase 3 bật — mỗi Gene có encoder riêng khớp feature mask của nó.
6. Kiểm tra sau khi 1 Champion mới được promote qua Evolution Engine, `pipeline_state.json` (từ review Pipeline Gap v1.1) chuyển đúng trạng thái — xác nhận đường promote mới không đi vòng qua `hub_client.py`.
7. Sau 4-6 tuần vận hành, kiểm tra `champion_lineage.py` — Diversity Index có xu hướng giảm rõ ràng. Nếu không giảm, quay lại 0.5.2 để điều chỉnh `corr_threshold` hoặc mở rộng thêm HP space (0.5.3).

---

## X. Next Steps

1. Chạy Phase 0.5 trước Phase 1 — đây là nền tảng đo lường (DSR gate + Diversity Index scaffold), không có nó thì không biết plan có thực sự hiệu quả hay chỉ đổi từ "song sinh vô ích" thành "đa dạng vô ích".
2. Sửa Diversity Validation Window trước khi bật Phase 2 trên bất kỳ stream production nào — lỗi nghiêm trọng nhất trong review vì âm thầm bào mòn giá trị Vault.
3. Thêm config guard mutually-exclusive cho Phase 5 trước khi bất kỳ ai thử bật `CONTINUAL_LEARNING=1`.
4. Khi Phase 3 implement, đồng bộ artifact naming (`mask_hash`) với PCA encoder versioning đã chốt ở review Match2/Allocator — không tạo naming convention thứ hai.
5. Nối điểm promote của Evolution Engine với `post_promote_hook` đã spec ở review Pipeline Gap — tránh có 2 con đường promote không đồng bộ.
6. Sau khi Phase 0.5-2 chạy ổn định 4-6 tuần, xem lại Diversity Index để quyết định có nới `n_startup_trials` lấy lại tốc độ hay giữ nguyên ưu tiên đa dạng hóa.
