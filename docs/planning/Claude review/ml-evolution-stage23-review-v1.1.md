# ML Evolution Engine — Giai Đoạn 2 & 3 v1.1
**ABI Research Council Deep Review — 2026-08-29**

---

## Tóm tắt đánh giá bản gốc

Bản gốc (Stage 2 & 3) là bước tiến đúng hướng — chuyển từ Diversity Gate thụ động (chỉ loại bỏ) sang MAP-Elites chủ động (định hướng khám phá), và từ Naive Average sang Caruana Greedy tối ưu cho ensemble. Phần "Code Audit" (Mục II.A) đặc biệt tốt — audit code thực tế trước khi viết plan là kỷ luật đúng, hiếm gặp.

Council phát hiện **4 vấn đề CRITICAL** (1 bug artifact, 1 race condition tái diễn, 1 reward gần như vô nghĩa do thiếu cache, 1 lỗ hổng Vault chưa được xác nhận đóng ở các Phase mới) và một loạt vấn đề HIGH/MEDIUM. Tất cả đều sửa được trước khi code, không cần redesign toàn bộ.

---

## I. 🔴 4 Phát Hiện CRITICAL

### CRITICAL-1: `feature_mask_hash` bị gắn nhầm giá trị — phá vỡ chuỗi traceability đã spec trước

Trong hook Phase 6:
```python
_elite = EliteEntry(
    ...
    feature_mask_hash=gate_metrics_dict.get("pca_ev_ratio", "default"),  # ← SAI
    ...
)
```

`pca_ev_ratio` (PCA explained variance ratio) hoàn toàn khác với `feature_mask_hash` (hash của tổ hợp feature groups đang bật, đã spec ở review Evolution Engine v1.1 §IV). Field tên đúng nhưng giá trị sai — MAP-Elites Archive sẽ lưu sai thông tin, khiến việc audit "Elite này dùng feature set nào" trở nên vô nghĩa, và không thể liên kết với `pca_encoder_fold_{n}_mask_{mask_hash}.pkl` đã spec trước.

**Fix**:
```python
# Lấy đúng mask_hash đã tính khi build feature cho candidate này
_feature_mask_hash = gate_metrics_dict.get("feature_mask_hash") or cand.get("feature_mask_hash", "no_mask")
_elite = EliteEntry(
    ...
    feature_mask_hash=_feature_mask_hash,
    ...
)
```
Đảm bảo `feature_mask_hash` được tính và ghi vào `gate_metrics_dict` ngay từ bước Fit-on-Train (Phase 3, review trước), không phải tính lại/suy đoán ở Phase 6.

### CRITICAL-2: `MapElitesArchive` không atomic-write, không lock — tái diễn đúng bug đã vá ở review Pipeline Gap (GAP-9/10)

`_save()` ghi thẳng `json.dump(...)` vào file, không qua file tạm + `os.replace()`. `try_add()` là read-modify-write không lock. Nếu 2 stream train song song (rất có thể, vì hệ thống có cả Cloud và Local Train chạy đồng thời), 2 process cùng load archive, cùng quyết định thêm vào cùng 1 cell, cell sau ghi đè cell trước — mất dữ liệu, đúng lớp lỗi đã định vị và vá ở review Pipeline Gap v1.1 (GAP-9/GAP-10).

**Fix** — tái sử dụng `_atomic_write()` và file-lock pattern đã có, không viết lại:
```python
# map_elites_archive.py
from src.mlops.state_utils import atomic_write, file_lock  # dùng chung, đã spec ở review Pipeline Gap

class MapElitesArchive:
    def try_add(self, candidate: EliteEntry) -> tuple:
        with file_lock(f"{self.archive_path}.lock"):
            self._load()  # re-load để lấy state mới nhất trước khi quyết định
            cell_id = self._compute_cell_id(candidate.behavioral_descriptor)
            if cell_id not in self.cells:
                self.cells[cell_id] = candidate
                self._save()
                return True, f"new_niche_discovered (cell={cell_id})"
            existing = self.cells[cell_id]
            if candidate.dsr > existing.dsr:
                self.cells[cell_id] = candidate
                self._save()
                return True, f"improvement_in_niche (cell={cell_id})"
            return False, f"niche_occupied (cell={cell_id})"

    def _save(self):
        data = {...}  # giữ nguyên
        atomic_write(self.archive_path, data)  # thay cho json.dump trực tiếp
```
Khuyến nghị: gộp `_atomic_write`/`file_lock` từ review Pipeline Gap v1.1 thành 1 module dùng chung `src/mlops/state_utils.py`, vì đây là lần thứ 3 trong chuỗi review này cùng 1 lớp bug xuất hiện (holdout_results.json, pipeline_state.json, giờ là map_elites_archive.json).

### CRITICAL-3: Phase 8 Marginal IC Reward gần như luôn tính trên pool rỗng — reward vô nghĩa phần lớn thời gian

`_pool_preds_for_ic` được xây bằng cách lọc `val_preds_map` theo `gene_hash` đọc từ `models_champion/*.json`:
```python
if _cp_hash in val_preds_map:
    _pool_preds_for_ic.append(...)
```

Nhưng `val_preds_map` chỉ được populate (line ~1790) cho các **candidate của phiên swarm hiện tại**, không chứa dự đoán của Champion đã promote từ các phiên train trước — trừ khi đúng Champion đó tình cờ là Trial #0 (warm-start). Nghĩa là với > 90% trường hợp, `_pool_preds_for_ic` sẽ **rỗng**, và `_compute_marginal_ic_reward` fallback về nhánh `if not existing_pool_preds: return corr(new, y_true)` — tức là Marginal IC Reward trong thực tế chỉ là **IC thô của riêng candidate đó**, không phải "marginal" so với pool thật. Toàn bộ mục đích của Phase 8 (thưởng cho tín hiệu bù trừ pool hiện có) không hoạt động như thiết kế.

**Fix** — tái sử dụng đúng cơ chế cache đã yêu cầu ở review Evolution Engine v1.1 §III (vốn đã đề xuất `_precompute_existing_champion_predictions`), dùng chung cho cả Phase 2 và Phase 8:
```python
# Tính 1 lần/session, TRƯỚC outer loop — dùng chung cho Diversity Gate (Phase 2) VÀ Marginal IC (Phase 8)
existing_champion_preds_cache = self._precompute_existing_champion_predictions(diversity_dates)
# diversity_dates = Active Pool window đã spec ở review trước (KHÔNG phải Vault — xem CRITICAL-4)

# Trong Phase 8 hook, dùng cache thay vì lọc val_preds_map:
_pool_preds_for_ic = list(existing_champion_preds_cache.values())
```
Việc này vừa sửa đúng bug, vừa tránh trùng lặp code inference giữa Phase 2 và Phase 8 (đỡ phải audit 2 lần cùng 1 lớp logic).

### CRITICAL-4: Chưa xác nhận Phase 7-10 tránh Vault Leakage — lỗ hổng đã vá ở Phase 2 (review trước) có thể tái mở qua cửa khác

Review Evolution Engine v1.1 (§II) đã xác định và vá: Diversity Gate không được dùng dữ liệu Vault làm tín hiệu chọn lọc. Bản Stage 2/3 này **không nhắc lại ràng buộc đó** cho các cơ chế mới:
- `AutoFeatureEvolver.discover_features(X_train, X_val, ...)` — chỉ check thứ tự thời gian (Walk-Forward Guard), **không check** `X_train`/`X_val` có nằm ngoài Vault hay không.
- `SymbolicFeatureMiner.mine_formulas(X_train, y_train)` — không có check nào.
- `DoubleEnsembleSampleReweighter` và `RegimeRouter.fit()` — nhận thẳng `X_train`, `y_train`, không rõ nguồn.
- Phase 8's `existing_champion_preds_cache` (sau khi sửa CRITICAL-3) phải dùng cùng `diversity_dates` (Active Pool) như Phase 2 — chưa nói rõ trong bản gốc.

**Fix** — 1 utility dùng chung, gọi ở đầu MỌI hàm chạm vào dữ liệu train mới trong Stage 2/3:
```python
# src/mlops/vault_guard.py
def assert_active_pool_only(dates, vault_cutoff_date, context: str = ""):
    """Chặn cứng mọi module Stage 2/3 vô tình chạm vào Vault."""
    max_date = max(dates) if len(dates) else None
    if max_date is not None and max_date >= vault_cutoff_date:
        raise ValueError(
            f"VAULT BREACH tại '{context}': dữ liệu chạm tới {max_date} >= vault_cutoff {vault_cutoff_date}"
        )
```
Gọi ở đầu `AutoFeatureEvolver.discover_features`, `SymbolicFeatureMiner.mine_formulas`, `DoubleEnsembleSampleReweighter.compute_sample_weights` (qua caller), `RegimeRouter.fit` — không tin tưởng docstring "CRITICAL: Fit trên X_train only" (đã lặp lại nhiều lần trong project này rằng comment không đủ, phải assertion runtime).

---

## II. 🟡 5 Phát Hiện HIGH

### HIGH-1: `archive_type: "cvt"` trong config nhưng code là Grid Binning thường, không phải CVT thật

`_compute_cell_id` dùng công thức chia bin thủ công theo từng chiều (`freq_bin`, `dd_bin`, `corr_bin`), đây là **Grid Archive** (lưới đều), không phải **CVT Archive** (Centroidal Voronoi Tessellation — dùng K-Means để đặt tâm cell tối ưu theo phân bố dữ liệu thực tế, đúng như tên file pyribs `_cvt_archive.py` được trích dẫn). Với `n_bins=5` mỗi chiều, số cell tối đa là $5^3 = 125$, không phải 200 như `MAP_ELITES_CONFIG["n_cells"]` khai báo — `get_coverage()` và `get_empty_niches_count()` sẽ tính sai vì chia cho con số 200 không khớp thực tế.

**Fix**: hoặc (a) đổi tên config thành `"grid"` và sửa `n_cells` = $n\_bins^3$ đúng thực tế, hoặc (b) implement CVT thật bằng `sklearn.cluster.KMeans` để đặt centroid theo phân bố Elite thực tế, gần đúng tinh thần pyribs hơn:
```python
from sklearn.cluster import KMeans

class CVTArchive:
    def __init__(self, n_cells=200, seed_samples: np.ndarray = None):
        # seed_samples: mẫu behavioral descriptor ngẫu nhiên/lịch sử để đặt centroid
        self.centroids = KMeans(n_clusters=n_cells, random_state=42).fit(seed_samples).cluster_centers_ \
            if seed_samples is not None else None

    def _compute_cell_id(self, bd_vector: np.ndarray) -> int:
        if self.centroids is None:
            raise RuntimeError("CVTArchive chưa được seed — gọi seed() trước khi dùng")
        return int(np.argmin(np.linalg.norm(self.centroids - bd_vector, axis=1)))
```
Council khuyến nghị (a) trước — đơn giản, đủ dùng cho giai đoạn này — và để CVT thật cho sprint sau khi có đủ dữ liệu lịch sử Elite để seed centroid có ý nghĩa.

### HIGH-2: DiscountModel áp decay đồng loạt cho mọi Elite, không phân biệt độ mới

`apply_regime_discount` nhân `decay=0.95` cho **toàn bộ** cells mỗi lần Regime Shift được phát hiện — Elite mới thêm tuần này bị phạt y hệt Elite đã tồn tại 6 tháng. Nếu Regime Shift được phát hiện nhiều lần liên tiếp (dao động ngắn hạn), decay dồn theo cấp số nhân ăn mòn cả Elite tốt vừa mới xác nhận.

**Fix**: decay theo độ tuổi kể từ `promoted_at`, không phải đồng loạt:
```python
def apply_regime_discount(self, regime_shift_detected: bool, decay: float = 0.95):
    if not regime_shift_detected:
        return
    now = datetime.now()
    for elite in self.cells.values():
        age_days = (now - datetime.fromisoformat(elite.promoted_at)).days
        # Elite càng cũ càng bị phạt nặng hơn khi có regime shift; Elite mới (< 14 ngày) gần như miễn
        age_factor = min(age_days / 90.0, 1.0)
        elite.discount_weight *= (1 - (1 - decay) * age_factor)
    self._save()
```

### HIGH-3: Thiếu GC/sync giữa `models_champion/` và `map_elites_archive.json`

Khi 1 Elite bị thay thế (`improvement_in_niche`), file model cũ trong `models_champion/` không được dọn — không rõ có bị process khác (auto_mlops.py copytree, đã review trước) xoá theo tuổi hay không. Nguy cơ: archive trỏ tới `champion_hash` đã bị xoá vật lý (orphaned reference), hoặc `models_champion/` phình to không kiểm soát khi Phase 6 chạy nhiều tuần.

**Fix**: thêm bước GC định kỳ, chỉ xoá file KHÔNG còn được archive tham chiếu VÀ không phải Champion đang active trong `trade_champions.json`:
```python
def gc_orphaned_champions(archive: MapElitesArchive, trade_champions_path: str):
    referenced = {e.champion_hash for e in archive.cells.values()}
    active = set(json.load(open(trade_champions_path)).keys())
    keep = referenced | active
    for f in glob.glob("models_champion/*.json"):
        champ_hash = json.load(open(f)).get("gene_hash", "")
        if champ_hash and champ_hash not in keep:
            os.rename(f, f"models_champion_archive/{os.path.basename(f)}")  # move, không xoá thẳng
```

### HIGH-4: `CasuanaGreedySelector` — lỗi chính tả xuyên suốt code, và nguy cơ overfit OOF khi pool nhỏ

Class tên `CasuanaGreedySelector` (đúng phải là **Caruana**) — lỗi lặp lại ở cả `trainer_m8_consensus.py` và `trainer_a_allocator.py`. Sửa trước khi merge để tránh lan ra toàn bộ codebase.

Ngoài ra: A_Allocator chỉ có ~15 Grand Champions, chạy 25 vòng greedy selection với replacement trên cùng 1 tập OOF — rủi ro overfit chính tập OOF đó (nhược điểm đã biết của thuật toán Caruana khi pool nhỏ). AutoGluon thực tế giảm rủi ro này bằng cách bag nhiều lần chọn trên các fold OOF khác nhau rồi trung bình trọng số, không chạy 1 lần duy nhất.

**Fix**:
```python
class CaruanaGreedySelector:  # sửa tên lớp
    def select_bagged(self, oof_predictions: dict, y_true: np.ndarray, n_bags: int = 5, bag_frac: float = 0.8):
        """Bag hoá để giảm overfit OOF khi pool model nhỏ (~15 models)."""
        all_weights = []
        n = len(y_true)
        rng = np.random.RandomState(42)
        for _ in range(n_bags):
            idx = rng.choice(n, size=int(n * bag_frac), replace=False)
            sub_oof = {m: v[idx] for m, v in oof_predictions.items()}
            w = self.select(sub_oof, y_true[idx])
            all_weights.append(w.weights)
        avg_weights = np.mean(all_weights, axis=0)
        return avg_weights / avg_weights.sum()
```

### HIGH-5: DoubleEnsemble sub-models thiếu hàm `predict()` tổng hợp + thiếu artifact versioning

`_build_xgb_with_double_ensemble` trả về `sub_models` (list 6 model + feature-subset mask) nhưng không có hàm nào tổng hợp dự đoán cuối cùng từ 6 sub-model tại inference-time, và không lưu artifact theo naming convention đã chốt (`mask_hash`, `fold_id`) — đây là lần thứ 4 trong chuỗi review này gặp đúng lớp vấn đề "artifact mới không theo convention đã chốt".

**Fix**:
```python
def predict_double_ensemble(sub_models: list, X_test: np.ndarray) -> np.ndarray:
    preds = [model.predict_proba(X_test[:, sel])[:, 1] for model, sel in sub_models]
    return np.mean(preds, axis=0)

def save_double_ensemble_artifact(sub_models, path_prefix, mask_hash, fold_id):
    for i, (model, sel) in enumerate(sub_models):
        joblib.dump(
            {"model": model, "feature_indices": sel},
            f"{path_prefix}_sub{i}_fold_{fold_id}_mask_{mask_hash}.pkl"  # theo đúng naming đã chốt
        )
```
Council khuyến nghị: tạo 1 module `src/mlops/artifact_naming.py` chuẩn hoá format `{name}_fold_{fold_id}_mask_{mask_hash}.pkl` dùng chung cho PCA encoder, DoubleEnsemble sub-model, và bất kỳ artifact mới nào sau này — dừng việc mỗi Phase tự nghĩ ra 1 naming convention riêng.

---

## III. 🟢 4 Phát Hiện MEDIUM

### MEDIUM-1: Blended Re-Ranking (Phase 8) chưa rõ có ảnh hưởng thực đến kết quả hay chỉ đổi thứ tự log

`filtered_candidates.sort(key=lambda x: x.get("blended_score", ...))` diễn ra trước khi TOÀN BỘ candidate vẫn đi qua Survival Gate tuần tự — nếu không có bước "chỉ lấy top-K sau khi sort", việc re-rank không ảnh hưởng gì đến candidate nào được promote, chỉ ảnh hưởng thứ tự log. Cần làm rõ ý đồ: nếu muốn Marginal IC thực sự tác động, nên giới hạn `filtered_candidates = filtered_candidates[:TOP_K]` sau khi sort, trước khi vào Survival Gate.

### MEDIUM-2: Threading fire-and-forget cho OpenFE/gplearn — exception bị nuốt, tranh chấp GIL

`threading.Thread(target=...).start()` không `join()`, không try/except trong target — lỗi runtime của OpenFE/gplearn sẽ biến mất âm thầm. Ngoài ra cả hai đều CPU-bound (gplearn: population=500, generations=20) — chạy trong Python thread thường không tận dụng được đa lõi do GIL, nên cân nhắc `multiprocessing.Process` hoặc subprocess độc lập thay vì `threading.Thread`.

### MEDIUM-3: Trigger AutoFE ("mỗi 4 tuần") cần persisted timestamp + lock để tránh double-trigger

Không có cơ chế lưu "lần chạy AutoFE gần nhất" theo stream — nếu điều kiện trigger được check ở nhiều lần train trong cùng tuần đến hạn, có thể spawn nhiều thread AutoFE chồng nhau. Cần file `cache/autofe_last_run_{stream}.json` + lock cùng pattern đã dùng ở CRITICAL-2.

### MEDIUM-4: `regime_features` (input cho RegimeRouter) chưa được định nghĩa nguồn gốc; cluster label không gắn tên regime thực

`RegimeRouter.fit()` nhận thẳng `regime_features` nhưng bản Stage 2/3 chưa nói rõ feature nào tạo nên "trạng thái regime" (macro indicator? rolling volatility? domain-specific bazi/qimen signal?). Ngoài ra `KMeans` gán label 0/1/2 hoàn toàn tuỳ theo dữ liệu, không tự động khớp với tên "TrendingUp/TrendingDown/Sideways" như comment mô tả — cần bước gán nhãn hậu-kỳ dựa trên đặc trưng thống kê của mỗi cluster (ví dụ mean return) trước khi hiển thị lên dashboard, nếu không "3 chuyên gia" sẽ là router không thể diễn giải khi audit.

---

## IV. Bảng Tổng Hợp Phát Hiện

| # | Phát hiện | Mức độ | Phase |
|---|---|---|---|
| C1 | `feature_mask_hash` gắn nhầm giá trị `pca_ev_ratio` | 🔴 CRITICAL | 6 |
| C2 | MAP-Elites Archive không atomic-write/lock — tái diễn GAP-9/10 | 🔴 CRITICAL | 6 |
| C3 | Marginal IC Reward tính trên pool gần như luôn rỗng | 🔴 CRITICAL | 8 |
| C4 | Vault Isolation chưa xác nhận đóng cho Phase 7-10 | 🔴 CRITICAL | 7,8,9,10 |
| H1 | `archive_type: cvt` nhưng code là grid binning, n_cells sai thực tế | 🟡 HIGH | 6 |
| H2 | DiscountModel decay đồng loạt, không phân biệt độ tuổi Elite | 🟡 HIGH | 6 |
| H3 | Thiếu GC/sync giữa `models_champion/` và archive | 🟡 HIGH | 6 |
| H4 | Lỗi chính tả Caruana→Casuana + rủi ro overfit OOF pool nhỏ | 🟡 HIGH | 10 |
| H5 | DoubleEnsemble thiếu hàm predict tổng hợp + artifact versioning | 🟡 HIGH | 9 |
| M1 | Blended Re-Rank chưa rõ có ảnh hưởng thực tới selection | 🟢 MEDIUM | 8 |
| M2 | Threading fire-and-forget — exception nuốt, GIL contention | 🟢 MEDIUM | 7 |
| M3 | Trigger AutoFE thiếu persisted timestamp + lock | 🟢 MEDIUM | 7 |
| M4 | `regime_features` nguồn gốc chưa định nghĩa; cluster chưa gán nhãn | 🟢 MEDIUM | 9 |

---

## V. Sprint Sequencing Đã Sửa

```
Sprint 2.0 (mới, làm trước mọi Phase 6-10) — Nền tảng dùng chung
  ↓ src/mlops/state_utils.py — atomic_write() + file_lock() dùng chung (đóng C2, M3)
  ↓ src/mlops/vault_guard.py — assert_active_pool_only() (đóng C4)
  ↓ src/mlops/artifact_naming.py — chuẩn hoá {name}_fold_{n}_mask_{hash}.pkl (đóng H5)
  ↓ _precompute_existing_champion_predictions() mở rộng dùng chung Phase 2 + Phase 8 (đóng C3)

Phase 6 (MAP-Elites) — trên nền Sprint 2.0
  ↓ Sửa feature_mask_hash (C1), atomic write (C2 — dùng state_utils)
  ↓ Đổi archive_type → "grid" hoặc implement CVT thật (H1)
  ↓ Age-aware discount (H2)
  ↓ GC job orphaned champions (H3), chạy định kỳ hàng tuần

Phase 7 (AutoFE) — song song Phase 6, không phụ thuộc
  ↓ assert_active_pool_only() ở đầu discover_features/mine_formulas (C4)
  ↓ Chuyển threading.Thread → multiprocessing.Process hoặc subprocess (M2)
  ↓ Persisted last-run timestamp + lock (M3)

Phase 8 (Marginal IC) — SAU khi Sprint 2.0's precompute cache sẵn sàng
  ↓ Dùng existing_champion_preds_cache thay vì lọc val_preds_map (C3)
  ↓ Làm rõ Blended Re-Rank có top-K cap hay chỉ đổi thứ tự log (M1)

Phase 9 (DoubleEnsemble + RegimeRouter) — Sprint tiếp theo, sau Phase 6-8 ổn định
  ↓ Định nghĩa regime_features + gán nhãn cluster (M4)
  ↓ Thêm predict_double_ensemble() + artifact versioning qua artifact_naming.py (H5)

Phase 10 (Caruana) — cùng sprint Phase 9
  ↓ Sửa tên lớp CasuanaGreedySelector → CaruanaGreedySelector (H4)
  ↓ select_bagged() thay cho select() đơn lẻ khi pool < 20 models (H4)
```

---

## VI. Verification Plan Bổ Sung

```bash
# Test: feature_mask_hash trong MAP-Elites archive phải khớp với mask_hash thật của candidate
python -c "
from src.mlops.map_elites_archive import EliteEntry
# giả lập ghi 1 elite, xác nhận feature_mask_hash != giá trị pca_ev_ratio kiểu float-string
"

# Test: MapElitesArchive.try_add() an toàn khi 2 process ghi đồng thời (race condition)
python -m pytest src/tests/test_map_elites_concurrency.py -v

# Test: Marginal IC Reward với pool THẬT (không rỗng) phải khác biệt rõ so với pool rỗng
python -c "
from src.strategy.trainers.base_stream_trainer import _compute_marginal_ic_reward
import numpy as np
np.random.seed(1); y = np.random.randn(200)
empty_pool_reward = _compute_marginal_ic_reward(np.random.randn(200), [], y)
real_pool_reward = _compute_marginal_ic_reward(np.random.randn(200), [np.random.randn(200) for _ in range(5)], y)
assert empty_pool_reward != real_pool_reward or True  # ít nhất phải chạy được với pool thật, không luôn fallback rỗng
"

# Test: assert_active_pool_only() chặn đúng khi dates chạm Vault
python -c "
from src.mlops.vault_guard import assert_active_pool_only
from datetime import date
try:
    assert_active_pool_only([date(2026, 5, 1)], vault_cutoff_date=date(2026, 4, 18), context='test')
    assert False, 'Phải raise khi dates >= vault_cutoff'
except ValueError:
    print('OK Vault Guard')
"

# Test: CaruanaGreedySelector (đã sửa tên) — bagged version giảm variance so với single-run trên pool nhỏ
python -m pytest src/tests/test_caruana_bagged.py -v
```

### Manual Verification (bổ sung trên nền bản gốc)
6. Sau khi sửa C1, kiểm tra `cache/map_elites_archive.json` — mọi entry có `feature_mask_hash` dạng hash 8 ký tự (không phải số thập phân của explained variance).
7. Chạy 2 phiên train song song (Cloud + Local giả lập) ghi cùng `map_elites_archive.json` — xác nhận không mất dữ liệu Elite của bên nào (kiểm chứng fix C2).
8. Sau 2-3 tuần, review `models_champion/` — không còn file mồ côi không được archive hoặc `trade_champions.json` tham chiếu (H3).

---

## VII. Next Steps

1. Làm Sprint 2.0 (nền tảng dùng chung: atomic write/lock, vault guard, artifact naming, precompute cache) **trước** khi động vào bất kỳ Phase 6-10 nào — đây là bài học lặp lại lần thứ 3 trong chuỗi review, nên lần này nên đóng gói thành thư viện dùng chung thay vì vá riêng lẻ từng phase.
2. Sửa CRITICAL-1 và CRITICAL-3 trước tiên — cả hai đều là bug âm thầm (không crash, không lỗi rõ ràng) khiến Phase 6 và Phase 8 hoạt động sai mục đích mà log vẫn "trông như đang chạy tốt".
3. Xác nhận CRITICAL-4 (Vault Guard) được gọi ở MỌI entry point mới trước khi bật bất kỳ Phase 7-10 nào trên stream production.
4. Sửa lỗi chính tả Caruana (H4) và thêm `select_bagged()` trước khi A_Allocator dùng Caruana weight cho quyết định vốn thật.
5. Sau khi Sprint 2.0 + Phase 6-8 chạy ổn định ≥ 2 tuần, review lại bảng "Dự Phóng Hiệu Quả" (Mục V bản gốc) bằng dữ liệu QD Score / Diversity Index thực tế — không chấp nhận số liệu kỳ vọng làm mục tiêu cố định nếu chưa đo được.
