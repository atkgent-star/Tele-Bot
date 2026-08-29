# ML Evolution Upgrade v1.3 — True Continual Evolution Engine
**ABI Research Council — Hội đồng Toàn diện & State-of-the-Art Benchmark · 2026-08-29**
> Tích hợp: [Claude Review v1.1](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/ml-evolution-engine-review-v1.1.md) · Rà soát Công nghệ Đỉnh cao (pyribs MAP-Elites, OpenFE, Microsoft Qlib DoubleEnsemble, AutoGluon Stacking)

---

## 🌐 I. TỔNG QUAN NGHIÊN CỨU & THAM CHIẾU QUỐC TẾ (STATE-OF-THE-ART)

| Hướng Nghiên Cứu | Repo / Đơn Vị | Cơ Chế Cốt Lõi | Ứng Dụng Nâng Cấp Cho DinhSo |
| :--- | :--- | :--- | :--- |
| **Quality-Diversity (QD)** | **`pyribs`** (INRIA) · 1.5k★ | **MAP-Elites 3D Grid**: Chia không gian tìm kiếm thành lưới hành vi (Tần suất, Tương quan, Độ rủi ro). Mỗi ô chỉ lưu đúng 1 Elite. | **Triệt tiêu 100% Gene Song Sinh**: Hai model trùng hành vi rơi vào cùng 1 ô, chỉ bản thể có DSR cao hơn được sống. |
| **Genetic AutoFE** | **`OpenFE`** (ICML 2023) · 1.2k★<br/>**`AlphaGen`** · 2k★<br/>**`gplearn`** · 2k★ | **Symbolic Transformation & Feature Pruning**: Tự động sinh feature phi tuyến bậc cao qua toán tử di truyền (Rolling, Log, Cross-feature). | **Phá vỡ Feature Space tĩnh**: Tự động tìm ra các phối hợp đặc trưng giữa Thống kê vĩ mô và Vạn Lý/Astro. |
| **Thích ứng Regime** | **`Microsoft Qlib`** · 17k★ | **DoubleEnsemble**: Kết hợp Sample Reweighting và Feature Shuffling để chống suy thoái mô hình (OOS Decay). | **Loss Hedging cho Champion**: Tự động huấn luyện thế hệ con chuyên trị các chu kỳ mà Champion cha bị lỗ. |
| **Meta Ensembling** | **`AutoGluon`** (AWS) · 12k★ | **Multi-Layer Stacking & Caruana Fast Selection**: Tối ưu trọng số phân bổ phi tuyến không cần tuning. | **Nâng cấp `A_Allocator` & `M8_Consensus`**: Khắc phục hiện tượng gộp lệnh ngây thơ, triệt tiêu Overfitting. |
| **Tối ưu Đa Mục Tiêu** | **`pymoo` / `NSGA-III`** | **Pareto Optimal Frontier**: Tối ưu hóa song song $\max(\text{DSR})$, $\min(\text{MaxDD})$, $\max(\text{WinRate})$. | **Phân nhóm khẩu vị đầu tư**: Tách biệt rõ dòng Sniper (Conservative) và dòng High-Yield (Aggressive). |

---

## 🔴 Root Cause Analysis (Giữ nguyên từ v1.0)

| # | Triệu chứng | Nguyên nhân gốc |
|---|---|---|
| 1 | Champion trùng số trade (90/90), PnL xê xích ±5% | HP Space quá hẹp, TPE hội tụ về 1 đỉnh duy nhất |
| 2 | Mỗi lần Train lại "tái phát minh" Champion cũ | Thiếu Warm-Start Enqueue — Optuna không nhớ Champion tốt nhất |
| 3 | Deduplication chỉ lọc trong 1 phiên, không xuyên thế hệ | `_deduplicate_swarm` không so với `models_champion/` hiện tại |
| 4 | Feature set cố định → Loss Landscape bất biến | `feature_engineer.py` output cùng bộ feature cho mọi Trainer |
| 5 | Không có áp lực cạnh tranh | Champion mới không cần Allocate bại Champion cũ |

---

## 🔴 3 Mâu Thuẫn Nội Tại (Phát hiện bởi Claude Review v1.1 — ĐÃ VÁ)

### Mâu Thuẫn 1: Warm-Start (Phase 1) tự làm Trial #0 bị Diversity Gate loại

**Cơ chế**: Phase 1 enqueue Gene Champion cũ làm Trial #0 → Phase 2 tính correlation với `models_champion/` → Trial #0 chính là Champion cũ → corr ≈ 1.0 → luôn bị reject với lý do "Song Sinh".

**Giải pháp**: Đánh dấu rõ Trial #0 là `reference_only` — không đưa vào candidate pool promote, chỉ dùng để mồi TPE surrogate:

```python
def optuna_objective(trial):
    is_warm_start_trial = (trial.number == 0 and _was_warm_started)
    if is_warm_start_trial:
        trial.set_user_attr("is_reference_only", True)  # không xét promote

# Trong vòng lặp chọn ứng viên:
candidates = [t for t in study.trials if not t.user_attrs.get("is_reference_only")]
```

### Mâu Thuẫn 2: Warm-Start làm TPE hội tụ hẹp hơn — ngược mục tiêu đa dạng hóa

**Cơ chế toán học**: `enqueue_trial(gene)` định hình surrogate $l(x)/g(x)$ của TPE quanh Champion cũ → các trial kế tiếp tập trung vào lân cận đó nhiều hơn → **đi ngược mục tiêu chống Song Sinh**.

**Giải pháp**: Tăng `n_startup_trials=15` ngay sau enqueue để TPE không bị neo quá gần warm-start point:
```python
study.enqueue_trial(current_champion_gene)
sampler = optuna.samplers.TPESampler(n_startup_trials=15, multivariate=True)
```

**Chốt ưu tiên (0.5.4)**: **Diversity > Tốc độ** trong 3 tháng đầu — `n_startup_trials` không giảm xuống < 10 cho đến khi Diversity Index đo được xu hướng giảm rõ ràng.

### Mâu Thuẫn 3: Continual Booster (Phase 5) và Diversity Gate (Phase 2) triệt tiêu nhau hoàn toàn

**Cơ chế**: `xgb_model=prev_model_path` → output mới tương quan > 0.9 với model cũ → 100% candidate từ Continual mode bị Diversity Gate reject → Phase 5 vô dụng khi Phase 2 bật.

**Giải pháp**: Config guard bắt buộc:
```python
if os.environ.get("CONTINUAL_LEARNING") == "1" and os.environ.get("DIVERSITY_GATE_ENABLED", "1") == "1":
    raise ConfigError("CONTINUAL_LEARNING và DIVERSITY_GATE xung đột mục tiêu. Chọn 1 trong 2.")
```

---

## 🔴 Vault Leakage Qua Diversity Gate (Critical — Phát hiện mới)

**Vấn đề**: Bản v1.0 dùng `new_preds_on_vault` (120 ngày Vault holdout) làm cơ sở tính correlation trong Diversity Gate → **vi phạm Vault Isolation đã khóa ở review Match2/A_Allocator v1.4**.

Đây là multiple-testing trên holdout: hàng chục/trăm candidate bị lọc qua Vault → Vault "hao mòn" giá trị độc lập cho Tier 2 Bootstrap.

**Giải pháp**: Dùng **Diversity Validation Window** — 60 ngày cuối Active Pool (KHÔNG phải Vault):
```python
def _get_diversity_validation_dates(vault_cutoff_date, window_days=60):
    """60 ngày cuối Active Pool — vault_cutoff_date là ranh giới, KHÔNG được vượt qua."""
    return [d for d in active_pool_dates
            if vault_cutoff_date - timedelta(days=window_days) <= d < vault_cutoff_date]
```

**Quy tắc vàng**: Vault (120 ngày) chỉ chạm **đúng 1 lần** — ở bước Tier 2 Bootstrap cuối, sau khi Champion đã qua toàn bộ Survival Gate + Diversity Gate trên dữ liệu khác.

---

## Proposed Changes — Đã Hoàn Thiện

---

### Phase 0 — Quyết định Tường Minh
> **Bắt buộc** · Ghi config trước khi code bất kỳ thứ gì

#### [NEW] [config/evolution_engine.yaml](file:///e:/GrowMindset/Dinh%20so/config/evolution_engine.yaml)

```yaml
warm_start:
  enabled: true
  n_startup_trials: 15      # ưu tiên đa dạng — KHÔNG giảm < 10 trong 3 tháng đầu

diversity_gate:
  enabled: true
  corr_threshold: 0.85
  validation_window_days: 60   # Active Pool window — KHÔNG phải Vault

survival_gate:
  min_dsr: 0.95
  min_improvement_dsr: 0.02   # Champion mới phải vượt Champion cũ +2% DSR

continual_learning:
  enabled: false               # mutually-exclusive với diversity_gate
```

---

### Phase 0.5 (MỚI — BẮT BUỘC trước Phase 1) — Nền Tảng Đo Lường & Gate Cứng

---

#### [MODIFY] [src/strategy/trainers/base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

**0.5.1 — DSR là điều kiện PASS/FAIL cứng**, không phải khuyến nghị:

```python
def _survival_gate(candidate_metrics: dict, n_trials_this_session: int, best_existing_dsr: float | None) -> bool:
    """
    BƯỚC 1 của Two-Tier Gate — phải chạy TRƯỚC Diversity Gate.
    Candidate fail DSR thì không cần tốn compute inference của Phase 2.
    """
    dsr = deflated_sharpe_ratio(
        sharpe_observed=candidate_metrics["sharpe"],
        n_trials=n_trials_this_session,
        skew=candidate_metrics["skew"],
        kurtosis=candidate_metrics["kurtosis"],
        n_obs=candidate_metrics["n_obs"],
    )
    if dsr < 0.95:
        _log_cemetery(candidate_metrics, reason="dsr_below_threshold", dsr=dsr)
        return False

    if best_existing_dsr is not None and dsr < best_existing_dsr + MIN_IMPROVEMENT_DSR:
        _log_cemetery(candidate_metrics, reason="insufficient_improvement", dsr=dsr)
        return False

    return True

# Thứ tự bắt buộc:
for cand in filtered_candidates:
    if not _survival_gate(cand["metrics"], n_trials_this_session, best_existing_dsr):
        continue                          # ← thoát sớm, không chạy Diversity Gate
    is_diverse, max_corr = _cross_generation_diversity_gate(...)
    if not is_diverse:
        continue
    # → Save champion
```

**0.5.3 — Mở rộng HP Space trực diện** (không chỉ gián tiếp qua Feature Mask):

```python
# Thêm chiều tìm kiếm mới trong cùng risk cap đã khóa:
"regime_gate_sensitivity": trial.suggest_float("regime_gate_sensitivity", 0.05, 0.95),
"synergy_boost_weight": trial.suggest_float("synergy_boost_weight", 0.05, 0.40, step=0.01),
# step nhỏ hơn cho thr_pct để tăng độ phân giải:
"threshold_pct": trial.suggest_int("threshold_pct", 0, 99, step=1),
```

**0.5.4 — `validate_training_config()` — Guard bắt buộc khi khởi động:**

```python
def validate_training_config():
    if os.environ.get("CONTINUAL_LEARNING") == "1" and os.environ.get("DIVERSITY_GATE_ENABLED", "1") == "1":
        raise ConfigError(
            "CONTINUAL_LEARNING và DIVERSITY_GATE xung đột mục tiêu (kế thừa vs đa dạng hóa). "
            "Chọn 1 trong 2 cho phiên train này."
        )
```

#### [NEW] [src/mlops/diversity_index.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/diversity_index.py)

```python
"""
Diversity Index — Đo tương quan trung bình pairwise giữa các Champion đang active.
Chạy 1 lần/tuần (không phải mỗi lần train), ghi kết quả vào Champion Lineage.
Thấp = đa dạng tốt. Cao = vẫn trùng lặp dù đã qua Diversity Gate.
"""
def compute_diversity_index(active_champions: list[str], diversity_dates: list) -> float:
    preds = {c: _run_inference_for_dates(c, diversity_dates) for c in active_champions}
    corrs = []
    for a, b in itertools.combinations(active_champions, 2):
        corrs.append(abs(np.corrcoef(preds[a], preds[b])[0, 1]))
    return float(np.mean(corrs)) if corrs else 0.0
```

**Quy tắc vận hành**: Nếu Diversity Index không giảm sau 4-6 tuần → `corr_threshold=0.85` đang set quá lỏng, cần siết xuống 0.75 hoặc mở thêm HP space.

---

### Phase 1 — Warm-Start Enqueue + Survival Gate
> **Ưu tiên Cao nhất** · Implement sau Phase 0.5

#### [MODIFY] [src/strategy/trainers/base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

```python
def _load_current_champion_gene(stream_key: str) -> dict | None:
    """Tìm file threshold.json của Champion tốt nhất (DSR cao nhất, không phải PnL) trong models_champion/."""
    import glob, json
    pattern = f"models_champion/MB_{stream_key}_win_*_threshold.json"
    files = glob.glob(pattern)
    best_gene, best_dsr = None, -1.0
    for f in files:
        try:
            with open(f) as fp:
                data = json.load(fp)
                dsr = data.get("gate_metrics", {}).get("dsr", -1.0)
                gene = data.get("gene") or data.get("best_gene")
                if gene and dsr > best_dsr:
                    best_gene, best_dsr = gene, dsr
        except Exception:
            pass
    return best_gene, best_dsr

# Trong run_swarm_evolution, trước create_study:
current_champion_gene, best_existing_dsr = _load_current_champion_gene(stream_key)
study = optuna.create_study(...)

if len(study.trials) < 10 and current_champion_gene:
    study.enqueue_trial(current_champion_gene)
    _was_warm_started = True
    logger.info(f"[Warm-Start] Enqueued current champion gene (DSR={best_existing_dsr:.4f}) as Trial #0")

# Quan trọng: đánh dấu trial #0 không được promote
# (xem Mâu Thuẫn 1 — Trial #0 luôn bị Diversity Gate reject nếu không đánh dấu)
```

---

### Phase 2 — Cross-Generation Diversity Gate
> **Ưu tiên Cao** · Chạy SAU Survival Gate

#### [MODIFY] [src/strategy/trainers/base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

**CRITICAL: Cache predictions của Champion cũ 1 lần/session**, không tính lại trong vòng lặp:

```python
def run_swarm_evolution(self, ...):
    # Tính 1 lần — O(n_champions) thay vì O(n_candidates × n_champions)
    diversity_dates = _get_diversity_validation_dates(vault_cutoff_date, window_days=60)
    existing_champion_preds_cache = self._precompute_existing_champion_predictions(diversity_dates)

    for cand in filtered_candidates:
        # Bước 1: Survival Gate (DSR) — thoát sớm nếu fail
        if not _survival_gate(cand["metrics"], n_trials_this_session, best_existing_dsr):
            continue
        # Bước 2: Diversity Gate — dùng cache, không tính lại
        is_diverse, max_corr = self._cross_generation_diversity_gate(
            cand_preds_on_diversity_window,
            existing_champion_preds_cache   # ← cache, không gọi inference lại
        )
        if not is_diverse:
            _log_cemetery(cand, reason="twin_detected", max_corr=max_corr)
            continue
        # Bước 3: Promotion
        self._save_swarm_champion_with_audit(...)
        run_post_promote_hook_locked(champion_hash)  # ← nối pipeline (Mục V)
```

**BẮT BUỘC: Dùng Diversity Validation Window, không phải Vault:**

```python
def _cross_generation_diversity_gate(self, new_cand_preds, existing_preds_cache, corr_threshold=0.85):
    """
    KHÔNG dùng vault_dates. Chỉ dùng diversity_dates (Active Pool window).
    Vault chỉ chạm đúng 1 lần ở Tier 2 Bootstrap — không được dùng ở đây.
    """
    for champ_name, champ_preds in existing_preds_cache.items():
        if len(champ_preds) == len(new_cand_preds) and len(champ_preds) > 10:
            corr = abs(float(np.corrcoef(new_cand_preds, champ_preds)[0, 1]))
            if corr >= corr_threshold:
                return False, corr  # Song Sinh
    return True, 0.0
```

---

### Phase 3 — Feature Mask Evolution
> **Hỏi user trước** · Khi implement: bắt buộc gắn `mask_hash` vào PCA encoder

#### [MODIFY] [src/strategy/trainers/base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

**Scope FEATURE_GROUPS theo `module_name`** để tránh lãng phí trial cho combination vô nghĩa:

```python
def _get_available_feature_groups(module_name: str) -> dict:
    base = {
        "stat_base":   [...],
        "macro":       [...],
        "bazi":        [...],
        "astro":       [...],
    }
    if module_name == "m2":
        base["m2_personal"] = [...]   # Chỉ thêm cho M2
    if module_name == "m3":
        base["m3_autoregr"] = [...]   # Chỉ thêm cho M3
    return base
```

**Bắt buộc: gắn `mask_hash` với PCA encoder** (đồng bộ naming với review Match2/Allocator):

```python
mask_hash = hashlib.md5(str(sorted(active_feature_groups)).encode()).hexdigest()[:8]
encoder_path = f"models_champion/pca_encoder_fold_{fold_id}_mask_{mask_hash}.pkl"
# Ghi kèm mask_hash vào threshold.json để inference biết encoder nào cần load
meta_dict["feature_mask_hash"] = mask_hash
meta_dict["active_feature_groups"] = list(active_feature_groups)
```

---

### Phase 4 — Champion Lineage Tracker
> **Sau Phase 1+2 ổn định**

#### [NEW] [src/mlops/champion_lineage.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/champion_lineage.py)

```python
"""
Ghi nhật ký gia phả tiến hóa mỗi khi Champion mới được promote:
  - DSR thế hệ này vs thế hệ trước (delta cải thiện)
  - Delta PnL Vault
  - Feature Mask thay đổi gì so với Champion cũ
  - max_corr với Champion cũ (để biết model mới mang góc nhìn thị trường mới gì)
  - Diversity Index tại thời điểm promote (chạy hàng tuần)
"""
def record_promotion_event(new_champion: dict, prev_champion: dict | None, diversity_index: float):
    lineage_record = {
        "promoted_at": datetime.now().isoformat(),
        "champion_hash": new_champion["hash"],
        "stream": new_champion["stream"],
        "dsr_new": new_champion["dsr"],
        "dsr_prev": prev_champion["dsr"] if prev_champion else None,
        "dsr_delta": new_champion["dsr"] - prev_champion["dsr"] if prev_champion else None,
        "pnl_vault_new": new_champion["pnl_vault"],
        "max_corr_with_prev": new_champion.get("max_corr_with_prev"),
        "feature_mask_hash": new_champion.get("feature_mask_hash"),
        "diversity_index_at_promote": diversity_index,
    }
    with open("cache/champion_lineage.jsonl", "a") as f:
        f.write(json.dumps(lineage_record) + "\n")
```

#### [NEW] API Endpoint `GET /api/champion/lineage?stream=m1_combo2`

---

### Phase 5 — Continual Booster Learning (Optional / Tắt mặc định)

#### [MODIFY] `BaseStreamTrainer.train()`

```python
# MUTUALLY EXCLUSIVE với Diversity Gate — config guard ở Phase 0.5 đã ngăn chạy chung
if os.environ.get("CONTINUAL_LEARNING", "0") == "1":
    prev_model_path = _find_best_existing_champion_model(stream_key)
    if prev_model_path:
        model = xgb.train(params, dtrain, num_boost_round=100, xgb_model=prev_model_path)
```

---

## Verification Plan (Hoàn chỉnh)

### Automated Tests

```bash
# Test 0: Config guard mutually-exclusive
python -c "
import os; os.environ['CONTINUAL_LEARNING']='1'; os.environ['DIVERSITY_GATE_ENABLED']='1'
try:
    from src.strategy.trainers.base_stream_trainer import validate_training_config
    validate_training_config(); assert False
except Exception as e:
    assert 'xung đột' in str(e) or 'ConfigError' in type(e).__name__
print('✅ Config guard OK')
"

# Test 1: Trial #0 warm-start được đánh dấu reference_only
python -c "
# Giả lập Trial #0, xác nhận user_attrs['is_reference_only'] == True
# và Trial #0 không có trong candidate pool promote
"

# Test 2: Diversity Gate KHÔNG dùng Vault dates
python -c "
import inspect
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
src = inspect.getsource(BaseStreamTrainer._cross_generation_diversity_gate)
assert 'vault_dates' not in src, 'Diversity Gate vi phạm Vault Isolation'
assert 'diversity_dates' in src, 'Diversity Gate phải dùng Active Pool window'
print('✅ Vault Isolation OK')
"

# Test 3: Survival Gate phải dùng DSR, không phải Sharpe thô
python -c "
import inspect
from src.strategy.trainers.base_stream_trainer import _survival_gate
src = inspect.getsource(_survival_gate)
assert 'deflated_sharpe_ratio' in src, 'Survival Gate đang dùng metric thô'
print('✅ DSR gate OK')
"

# Test 4: Existing-champion predictions chỉ tính 1 lần/session
python -m pytest src/tests/test_diversity_gate_caching.py -v

# Test 5: Gate ordering — DSR fail không trigger Diversity Gate
python -m pytest src/tests/test_gate_ordering.py -v

# Test 6: Payload Cloud Train vẫn < 500MB sau Phase 3
Get-ChildItem -Path export_to_kaggle_staging -Recurse -File |
  Measure-Object -Property Length -Sum |
  ForEach-Object { "Staging size: $([math]::Round($_.Sum/1MB, 1)) MB" }
```

### Manual Verification

1. **Phase 1**: Chạy Local Train `m1_combo2` 50 trials → log phải có `[Warm-Start] Enqueued champion gene` ở Trial #0, và Trial #0 phải có `is_reference_only=True` trong DB.
2. **Phase 2**: Kiểm tra `cache/evolution_cemetery.jsonl` có record với `reason: twin_detected` và `reason: dsr_below_threshold`.
3. **Phase 3**: Sau khi implement, kiểm tra `models_champion/pca_encoder_fold_*_mask_*.pkl` sinh đúng, và `threshold.json` ghi đúng `feature_mask_hash`.
4. **Pipeline**: Sau promote, kiểm tra `pipeline_state.json` chuyển đúng trạng thái (không đi vòng qua `hub_client.py`).
5. **Dài hạn** (4-6 tuần): Diversity Index trong `champion_lineage.jsonl` phải có xu hướng giảm rõ. Nếu không → siết `corr_threshold` từ 0.85 → 0.75, hoặc mở thêm HP space (Phase 0.5.3).

---

## Implementation Sequence (Đã sửa theo Review v1.1)

```
Phase 0  — Ghi config/evolution_engine.yaml (chốt ưu tiên, không để ẩn trong code)
    ↓
Phase 0.5 (BẮT BUỘC) — DSR gate cứng · diversity_index.py scaffold · mở rộng HP space · validate_training_config()
    ↓ Kiểm tra: _survival_gate() dùng deflated_sharpe_ratio; validate_training_config() raise khi xung đột
Phase 1   — Warm-Start Enqueue · is_reference_only marker · best_existing_dsr từ Phase 0.5
    ↓ Kiểm tra: Trial #0 là reference_only, không lọt vào candidate pool
Phase 2   — Cross-Gen Diversity Gate (dùng Active Pool window, không phải Vault) · cache preds
    ↓ Kiểm tra: cemetery.jsonl có twin_detected, vault_isolation test pass
Phase 3   — Feature Mask (hỏi user) · gắn mask_hash vào PCA encoder naming
Phase 4   — Champion Lineage · Diversity Index theo thời gian (chạy hàng tuần)
Phase 5   — Continual Booster (tắt mặc định · mutually-exclusive với Phase 2)
```

---

## 📈 V. BẢNG DỰ PHÓNG HIỆU QUẢ SAU KHI NÂNG CẤP

| Chỉ Số | Hiện Tại | Sau Phase 1+2 (Sprint Này) | Sau Toàn Bộ Lộ Trình (v1.3) |
| :--- | :---: | :---: | :---: |
| **Số Champion Song Sinh / Lần Train** | 5 – 10 model trùng | **0 (Bị triệt tiêu bằng Diversity Gate)** | **0 (Tự động hóa qua MAP-Elites Grid)** |
| **Tỷ Lệ Trials Hữu Ích** | 30 – 40% | **> 80% (Warm-Start Enqueue)** | **> 95% (Genetic AutoFE)** |
| **Tỷ Lệ Champion Mới Vượt Trội Cũ** | ~10% | **> 60% (DSR Gate Cứng)** | **> 85% (Pareto Frontier)** |
| **Thời Gian Train Ra Champion Đột Phá** | Không xác định | **Giảm 15 – 20%** | **Giảm 35 – 45%** |
| **Bảo Vệ Tính Toàn Vẹn Của Vault** | Tiềm ẩn rủi ro | **Cách Ly Tuyệt Đối (Active Window)** | **Cách Ly Tuyệt Đối** |

---

## 🗺️ VI. PHÂN ĐỊNH PHẠM VI SPRINT & LỘ TRÌNH TÁCH BẢNG (SPRINT SCOPING)

```mermaid
graph LR
    subgraph SPRINT HIỆN TẠI: Giai Đoạn 1 (Khóa Cứng Nền Móng)
    A[Phase 0: Config] --> B[Phase 0.5: DSR Gate]
    B --> C[Phase 1: Warm-Start]
    C --> D[Phase 2: Diversity Gate]
    D --> E[Phase 4: Lineage Tracker]
    end

    subgraph SPRINT TIẾP THEO: Giai Đoạn 2 (Lập Plan Mới)
    E -.-> F[pyribs MAP-Elites 3D Grid]
    F -.-> G[OpenFE Genetic AutoFE]
    end

    subgraph SPRINT TƯƠNG LAI: Giai Đoạn 3 (Lập Plan Mới)
    G -.-> H[Microsoft Qlib DoubleEnsemble]
    H -.-> I[AutoGluon Multi-Layer Stacking]
    end
```

### 1. Phạm Vi Thực Thi Của Sprint Này (Giai Đoạn 1 — In-Scope 100%):
* **Phase 0**: Tạo file cấu hình `config/evolution_engine.yaml`.
* **Phase 0.5 (Bắt buộc)**:
  - Tích hợp `_survival_gate()` với Deflated Sharpe Ratio (DSR) chuẩn toán học.
  - Xây dựng scaffold `src/mlops/diversity_index.py` để đo lường độ trùng lặp hàng tuần.
  - Mở rộng độ phân giải của không gian tìm kiếm (HP Space) trong trần rủi ro an toàn.
  - Tạo hàm kiểm tra xung đột cấu hình `validate_training_config()`.
* **Phase 1**:
  - Tải Gene Quán quân tốt nhất từ `models_champion/` nạp vào `study.enqueue_trial()` làm Trial #0.
  - Đánh dấu `is_reference_only=True` cho Trial #0 để không tự loại và không chiếm vị trí xét duyệt.
* **Phase 2**:
  - Xây dựng **Cross-Generation Diversity Gate** so sánh tương quan với các Champion cũ.
  - **Bảo vệ tuyệt đối Vault Isolation**: Sử dụng Diversity Validation Window = 60 ngày cuối Active Pool (không chạm Vault).
  - Cache dự báo của các Champion cũ 1 lần/session để tối ưu hiệu năng $O(n\_\text{champions})$.
* **Phase 4**:
  - Ghi nhật ký gia phả tiến hóa `src/mlops/champion_lineage.py` và endpoint API theo dõi tiến trình.

---

### 2. Các Nội Dung Chuyển Sang Sprint Plan Mới (Out-of-Scope Sprint Này):

* 📋 **Sprint Kế Tiếp (Giai đoạn 2 — `sprint-ml-evolution-stage2-map-elites.md`)**:
  - Thay thế TPE Sampler bằng **`pyribs` MAP-Elites 3D Grid** (Quản lý Champion theo lưới hành vi Niche).
  - Tích hợp module **`OpenFE` / `gplearn`** để tự động sinh các feature tương tác phi tuyến bậc cao.
* 📋 **Sprint Sau Nữa (Giai đoạn 3 — `sprint-ml-evolution-stage3-double-ensemble.md`)**:
  - Triển khai thuật toán **DoubleEnsemble** (Microsoft Qlib) tự động Loss-Hedging cho Champion khi gặp chu kỳ Drawdown.
  - Nâng cấp `A_Allocator` lên chuẩn **Caruana Multi-Layer Stacking** (AutoGluon).

---

## Phát Hiện Bổ Sung Từ Claude Review v1.1 — Bảng Tổng Hợp

| # | Phát hiện | Mức độ | Đã xử lý ở |
|---|---|---|---|
| 1 | Trial #0 warm-start tự bị Diversity Gate reject | 🟡 | Phase 1 — `is_reference_only` marker |
| 2 | Warm-Start → TPE hội tụ hẹp hơn, ngược mục tiêu | 🔴 | Phase 0.5.4 + `n_startup_trials=15` |
| 3 | Continual Booster + Diversity Gate triệt tiêu nhau | 🔴 | Phase 0.5 — Config guard mutually-exclusive |
| 4 | **Diversity Gate dùng Vault → Vault Leakage** | 🔴 CRITICAL | Phase 2 — Active Pool window thay thế |
| 5 | Tính lại inference Champion cũ mỗi candidate | 🟡 Bug hiệu năng | Phase 2 — Cache 1 lần/session |
| 6 | Feature Mask chưa gắn PCA encoder versioning | 🟡 Shape-mismatch risk | Phase 3 — `mask_hash` trong encoder naming |
| 7 | FEATURE_GROUPS không scope theo module_name | 🟢 | Phase 3 — `_get_available_feature_groups(module)` |
| 8 | Promotion chưa nối `post_promote_hook` | 🟡 | Phase 2 — `run_post_promote_hook_locked()` |
| 9 | Diversity Gate không đảm bảo "tốt hơn", chỉ "khác hơn" | 🔴 CRITICAL | Phase 0.5.1 — DSR gate cứng |
| 10 | Không có cách đo hiệu quả sau triển khai | 🟡 | Phase 0.5.2 — Diversity Index hàng tuần |
| 11 | HP Space vẫn hẹp — Feature Mask chỉ nới gián tiếp | 🟡 | Phase 0.5.3 — Mở rộng HP space trực diện |

---

*DinhSo ML Architecture — Sprint Plan v1.3 (Master Edition) — ABI Research Council — 2026-08-29*
*Tích hợp: Claude Review v1.1 & State-of-the-Art Benchmark (pyribs, OpenFE, Qlib, AutoGluon)*
*Hội đồng duyệt: Senior ML Engineer · AI Architect · Data Scientist · Quant Researcher*
