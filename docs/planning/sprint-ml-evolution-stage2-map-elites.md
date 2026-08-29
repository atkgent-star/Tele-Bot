# ML Evolution Engine — Giai Đoạn 2 & 3 (Stage 2 & Stage 3)
**ABI Research Council — Hội đồng Toàn diện · 2026-08-29**
> Tích hợp: Kết quả phân tích sâu 6 repo tham khảo (pyribs, OpenFE, AlphaGen, gplearn, Qlib, AutoGluon)
> Tiếp nối: [sprint-ml-evolution-engine-v1.2.md](file:///e:/GrowMindset/Dinh so/docs/planning/sprint-ml-evolution-engine-v1.2.md) (Giai Đoạn 1 đã hoàn tất)

---

## I. BỐI CẢNH SAU GIAI ĐOẠN 1

### Thành tựu v1.3 (Giai Đoạn 1)

| Phase | Nội dung | Trạng thái |
| :--- | :--- | :---: |
| Phase 0 | config/evolution_engine.yaml — chốt ưu tiên | ✅ Done |
| Phase 0.5 | _survival_gate() DSR cứng + diversity_index.py + HP Space mở rộng | ✅ Done |
| Phase 1 | Warm-Start Enqueue + is_reference_only marker | ✅ Done |
| Phase 2 | Cross-Generation Diversity Gate (Active Pool, không Vault) + cache preds | ✅ Done |
| Phase 4 | Champion Lineage Tracker + /api/champion/lineage | ✅ Done |
| Phase 5 | Continual Booster (tắt mặc định, mutually-exclusive Phase 2) | ✅ Done |

### Vấn đề tồn đọng cần Giai Đoạn 2 giải quyết

| # | Vấn đề | Biểu hiện | Repo Giải Pháp |
|---|---|---|---|
| 1 | Diversity Gate chỉ loại bỏ, không chủ động tối ưu đa dạng | Champions cụm 2-3 vùng HP Space sau 4-6 tuần | pyribs MAP-Elites |
| 2 | Feature Space cố định 100% | IC plateau, Sharpe không cải thiện dù 1000 Optuna trials | openfe + gplearn + lphagen |
| 3 | M8 Consensus dùng Naive Average | Overfitting khi Champions có corr thấp nhưng variance ensemble cao | utogluon Caruana |
| 4 | Không có tự healing khi Regime Shift | Drawdown kéo dài 3-4 tuần | qlib DoubleEnsemble |

---

## II. KIẾN TRÚC TỔNG THỂ

Giai Đoạn 2 (Đa Dạng Chủ Động):
- Phase 6: MAP-Elites 3D Behavioral Grid (pyribs CVTArchive + DiscountModel)
- Phase 7: Genetic AutoFE (OpenFE Two-Stage Halving + gplearn Symbolic Regression)
- Phase 8: Alpha Orthogonality Pool (AlphaGen IC/Sigma Reward, Blended 70/30)

Giai Đoạn 3 (Stacking Thông Minh):
- Phase 9: DoubleEnsemble Sample Reweighter (Qlib SR+FS) + RegimeRouter TRA
- Phase 10: Caruana Greedy Stacking (AutoGluon ICML 2004) cho M8 & A_Allocator

---

## II.A. CODE AUDIT — Phase 0-1 Không Cần Sửa + Bản Đồ Hook Chính Xác

> Kết quả audit code thực tế `base_stream_trainer.py` trước khi implement Giai Đoạn 2.

### Xác nhận Phase 0-1 đang chạy đúng (KHÔNG cần sửa)

| Cái đã có | Vị trí thực tế | Trạng thái |
| :--- | :--- | :---: |
| `warm_start` Enqueue Trial #0 | Line **1677–1691** | ✅ Đang chạy |
| `is_reference_only` marker loại Trial #0 | Line **1652–1653, 1719** | ✅ Đang chạy |
| `_survival_gate()` DSR >= 0.95 | Line **2044–2054** | ✅ Đang chạy |
| `_deduplicate_swarm()` corr_threshold 0.85 | Line **1016–1035** | ✅ Đang chạy |
| `map_elites.enabled: false` placeholder trong YAML | `config/evolution_engine.yaml` | ✅ Sẵn sàng kích hoạt |
| `val_preds_map` thu thập predictions mỗi fold | Line **1571, 1790** | ✅ Có sẵn để dùng |
| `gate_metrics_dict` có `dsr`, `pnl_vault`, `max_dd_10y` | Line **2197–2209** | ✅ Đủ cho BehavioralDescriptor |

### 3 Gap Đã Phát Hiện & Cách Fix (áp dụng trong plan bên dưới)

**Gap 1 — `avg_daily_bets` không có trong `gate_metrics_dict`**

`gate_metrics_dict` hiện tại (line 2197–2209) không chứa `avg_daily_bets`.
Fix: Tính từ `oos_log_gene` (đã có sẵn ở outer scope) — đếm số lệnh được bet mỗi ngày.

```python
# Tính avg_daily_bets từ oos_log_gene (oos_log_gene là list dict có key "allocated")
days_with_bet = {}
for r in oos_log_gene:
    if r.get("allocated", False):
        d = r.get("date", "")
        days_with_bet[d] = days_with_bet.get(d, 0) + 1
avg_daily_bets = float(np.mean(list(days_with_bet.values()))) if days_with_bet else 0.0
```

**Gap 2 — Phase 8 Marginal IC phải ở OUTER LOOP, không phải trong `optuna_objective`**

`val_preds_map` (chứa predictions của tất cả swarm candidates) chỉ available SAU khi Optuna chạy xong (line 1790). `optuna_objective` (line 1603) không có context này.
`_get_predictions_for_diversity_window()` **chưa tồn tại** trong codebase.
Fix: Phase 8 hook tại **outer `for cand in filtered_candidates:` loop (line ~1991)**, dùng `val_preds_map` đã có sẵn.

**Gap 3 — MAP-Elites hook phải ở NGOÀI `_save_swarm_champion_with_audit()`, sau `save_res` thành công**

`temporal_corr` cần `val_preds_map` từ outer scope — không available bên trong hàm `_save_swarm_champion_with_audit()`.
Fix: Hook đặt tại **line ~2214** (ngay sau `save_res = ...`), dùng `val_preds_map` và `oos_log_gene` từ outer scope.

### Bản Đồ Hook Chính Xác trong `base_stream_trainer.py`

```
base_stream_trainer.py — Outer WFO Loop
│
├── Line ~1571: val_preds_map = {}  [KHỞI TẠO SẴN CÓ]
│
├── Line ~1603: def optuna_objective(trial):  [OPTUNA OBJECTIVE — KHÔNG THÊM gì vào đây]
│   └── return fitness  (giữ nguyên)
│
├── Line ~1790: val_preds_map[gene_key] = val_preds  [POPULATE SẴN CÓ]
│
├── Line ~1980: filtered_candidates = _deduplicate_swarm(...)  [DIVERSITY GATE SẴN CÓ]
│
├── Line ~1991: for cand in filtered_candidates:  [OUTER LOOP SẴN CÓ]
│   │
│   │   [⭐ PHASE 8 HOOK — ĐẶT Ở ĐÂY, TRƯỚC survival gate]
│   │   cand_preds = val_preds_map.get(cand_gene_key, [])
│   │   pool_preds = [val_preds_map[k] for k in existing_champion_keys if k in val_preds_map]
│   │   marginal_ic = _compute_marginal_ic_reward(cand_preds, pool_preds, y_combined)
│   │   cand["marginal_ic"] = marginal_ic  # ghi vào cand dict để log
│   │
│   ├── Survival Gate DSR (line ~2045) [SẴN CÓ]
│   │
│   └── save_res = _save_swarm_champion_with_audit(...)  [line ~2210, SẴN CÓ]
│       │
│       │   [⭐ PHASE 6 HOOK — ĐẶT Ở ĐÂY, sau save_res thành công]
│       └── if save_res:
│               avg_daily_bets = tính từ oos_log_gene
│               temporal_corr  = tính từ val_preds_map (outer scope)
│               archive.try_add(EliteEntry(...))
│
└── [⭐ PHASE 7 HOOK — SAU KHI LOOP KẾT THÚC]
    threading.Thread(target=AutoFeatureEvolver(...).discover_features).start()
```

---

## III. GIAI ĐOẠN 2 — ĐA DẠNG CHỦ ĐỘNG

### Phase 6 — MAP-Elites 3D Behavioral Grid
> Ưu tiên Cao nhất Giai Đoạn 2 · Thay thế Diversity Gate thụ động
> Tham chiếu: pyribs INRIA · CVTArchive · DiscountModelManager

#### Vấn đề (pyribs-deep-dive.md)

Diversity Gate hiện chỉ reactive: loại bỏ candidate khi corr > 0.85 với Champion cũ.
Hậu quả: 50 trial đều vào cùng 1 vùng HP Space, bị loại hết — lãng phí compute.

MAP-Elites giải quyết: Chia không gian hành vi thành lưới Voronoi, mỗi ô giữ 1 Elite tốt nhất.
Optuna hướng đến các vùng chưa được phủ thay vì đoán mò.

#### [NEW] src/mlops/map_elites_archive.py

`python
"""
MAP-Elites 3D Behavioral Archive cho DinhSo Champion Management.
3 chiều hành vi:
  - Dim 0: Trade Frequency (lệnh/ngày, 0.0 -> 10.0)
  - Dim 1: Drawdown Sensitivity (Max Drawdown %, 0.0 -> 0.5)
  - Dim 2: Temporal Correlation (corr với existing champions, 0.0 -> 1.0)
"""
import numpy as np
from dataclasses import dataclass
import json
from datetime import datetime

MAP_ELITES_CONFIG = {
    "archive_type": "cvt",
    "n_cells": 200,
    "discount_alpha": 0.95,
    "elite_replacement_policy": "improvement_only",
}

@dataclass
class BehavioralDescriptor:
    trade_frequency: float
    max_drawdown: float
    temporal_corr: float

@dataclass
class EliteEntry:
    champion_hash: str
    stream: str
    dsr: float
    pnl_vault: float
    behavioral_descriptor: BehavioralDescriptor
    feature_mask_hash: str
    promoted_at: str
    discount_weight: float = 1.0

class MapElitesArchive:
    """
    Lưu trữ Elite Champions theo Behavioral Niche.
    Tích hợp DiscountModelManager: Hạ trọng số Elite cũ khi Regime Shift.
    """

    def __init__(self, archive_path: str = "cache/map_elites_archive.json"):
        self.archive_path = archive_path
        self.cells: dict = {}
        self._load()

    def _compute_cell_id(self, bd: BehavioralDescriptor, n_bins: int = 5) -> str:
        freq_bin = min(int(bd.trade_frequency / 10.0 * n_bins), n_bins - 1)
        dd_bin   = min(int(bd.max_drawdown * n_bins * 2), n_bins - 1)
        corr_bin = min(int(bd.temporal_corr * n_bins), n_bins - 1)
        return f"{freq_bin}_{dd_bin}_{corr_bin}"

    def try_add(self, candidate: EliteEntry) -> tuple:
        cell_id = self._compute_cell_id(candidate.behavioral_descriptor)
        if cell_id not in self.cells:
            self.cells[cell_id] = candidate
            self._save()
            return True, f"new_niche_discovered (cell={cell_id})"
        existing = self.cells[cell_id]
        if candidate.dsr > existing.dsr:
            self.cells[cell_id] = candidate
            self._save()
            return True, f"improvement_in_niche (cell={cell_id}, delta_dsr={candidate.dsr - existing.dsr:.4f})"
        return False, f"niche_occupied (cell={cell_id}, incumbent_dsr={existing.dsr:.4f})"

    def apply_regime_discount(self, regime_shift_detected: bool, decay: float = 0.95):
        if not regime_shift_detected:
            return
        for elite in self.cells.values():
            elite.discount_weight *= decay
        self._save()

    def get_empty_niches_count(self) -> int:
        return MAP_ELITES_CONFIG["n_cells"] - len(self.cells)

    def get_qd_score(self) -> float:
        return sum(e.dsr * e.discount_weight for e in self.cells.values())

    def get_coverage(self) -> float:
        return len(self.cells) / MAP_ELITES_CONFIG["n_cells"]

    def as_dataframe(self):
        import pandas as pd
        rows = [{
            "cell_id": cid, "champion_hash": e.champion_hash, "stream": e.stream,
            "dsr": e.dsr, "pnl_vault": e.pnl_vault,
            "trade_freq": e.behavioral_descriptor.trade_frequency,
            "max_drawdown": e.behavioral_descriptor.max_drawdown,
            "temporal_corr": e.behavioral_descriptor.temporal_corr,
            "discount_weight": e.discount_weight,
        } for cid, e in self.cells.items()]
        return pd.DataFrame(rows) if rows else pd.DataFrame()

    def _load(self):
        try:
            with open(self.archive_path) as f:
                data = json.load(f)
            for cid, raw in data.items():
                bd = BehavioralDescriptor(**raw["behavioral_descriptor"])
                self.cells[cid] = EliteEntry(
                    champion_hash=raw["champion_hash"], stream=raw["stream"],
                    dsr=raw["dsr"], pnl_vault=raw["pnl_vault"],
                    behavioral_descriptor=bd,
                    feature_mask_hash=raw["feature_mask_hash"],
                    promoted_at=raw["promoted_at"],
                    discount_weight=raw.get("discount_weight", 1.0),
                )
        except (FileNotFoundError, json.JSONDecodeError):
            self.cells = {}

    def _save(self):
        data = {cid: {
            "champion_hash": e.champion_hash, "stream": e.stream,
            "dsr": e.dsr, "pnl_vault": e.pnl_vault,
            "behavioral_descriptor": {
                "trade_frequency": e.behavioral_descriptor.trade_frequency,
                "max_drawdown": e.behavioral_descriptor.max_drawdown,
                "temporal_corr": e.behavioral_descriptor.temporal_corr,
            },
            "feature_mask_hash": e.feature_mask_hash,
            "promoted_at": e.promoted_at,
            "discount_weight": e.discount_weight,
        } for cid, e in self.cells.items()}
        with open(self.archive_path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
`

#### [MODIFY] `src/strategy/trainers/base_stream_trainer.py` — Hook Phase 6

> ⚠️ **Gap Fix #1 & #3**: Hook KHÔNG đặt bên trong `_save_swarm_champion_with_audit()`.
> Đặt tại **line ~2214** (sau `save_res` thành công) trong outer loop, dùng `val_preds_map` và `oos_log_gene` từ outer scope.

```python
# ── Đặt ngay SAU dòng: save_res = _save_swarm_champion_with_audit(...) ──
# Vị trí: outer loop ~line 2214, KHÔNG phải bên trong hàm _save_swarm_champion_with_audit
if save_res:
    _c_path, _c_hash = save_res

    # ── Phase 6 Extension: Ghi vào MAP-Elites Archive ──
    try:
        from src.mlops.map_elites_archive import MapElitesArchive, EliteEntry, BehavioralDescriptor
        from datetime import datetime

        # Gap Fix #1: Tính avg_daily_bets từ oos_log_gene (có sẵn ở outer scope)
        # oos_log_gene là list[dict] với key "allocated" và "date"
        _days_bets: dict = {}
        for _r in oos_log_gene:
            if _r.get("allocated", False):
                _d = _r.get("date", "")
                _days_bets[_d] = _days_bets.get(_d, 0) + 1
        _avg_daily_bets = float(np.mean(list(_days_bets.values()))) if _days_bets else 0.0

        # Gap Fix #3: Tính temporal_corr từ val_preds_map (outer scope)
        # val_preds_map = {gene_key: np.array preds} — đã có sẵn từ line ~1790
        _cand_preds = val_preds_map.get(gene_hash, np.array([]))
        _existing_preds = [
            val_preds_map[k] for k in val_preds_map
            if k != gene_hash and len(val_preds_map[k]) == len(_cand_preds) and len(_cand_preds) > 0
        ]
        if _existing_preds and len(_cand_preds) > 0:
            _corrs = [abs(float(np.corrcoef(_cand_preds, ep)[0, 1])) for ep in _existing_preds]
            _temporal_corr = float(np.mean(_corrs))
        else:
            _temporal_corr = 0.0

        _archive = MapElitesArchive()
        _bd = BehavioralDescriptor(
            trade_frequency=_avg_daily_bets,
            max_drawdown=abs(gate_metrics_dict.get("max_dd_10y", 0.0)),  # có sẵn từ gate_metrics_dict
            temporal_corr=_temporal_corr,
        )
        _elite = EliteEntry(
            champion_hash=_c_hash,
            stream=f"{self.module_name}_{self.stream_name}",
            dsr=gate_metrics_dict.get("dsr", 0.0),
            pnl_vault=gate_metrics_dict.get("pnl_vault", 0.0),
            behavioral_descriptor=_bd,
            feature_mask_hash=gate_metrics_dict.get("pca_ev_ratio", "default"),
            promoted_at=datetime.now().isoformat(),
        )
        _accepted, _reason = _archive.try_add(_elite)
        logger.info(f"[MAP-Elites] {_c_hash[:8]}: {_reason}")
        logger.info(f"[MAP-Elites] Coverage={_archive.get_coverage():.1%} QD={_archive.get_qd_score():.4f}")
    except Exception as _me_err:
        logger.warning(f"[MAP-Elites] Lỗi khi ghi Archive: {_me_err}")
    # ── End Phase 6 Extension ──
```

#### [NEW] API Dashboard

`python
@app.get("/api/map-elites/overview")
async def map_elites_overview():
    archive = MapElitesArchive()
    df = archive.as_dataframe()
    return {
        "coverage": archive.get_coverage(), "qd_score": archive.get_qd_score(),
        "n_elites": len(archive.cells), "empty_niches": archive.get_empty_niches_count(),
        "elites": df.to_dict(orient="records") if not df.empty else [],
    }
`

---

### Phase 7 — Genetic AutoFE: Tự Động Khám Phá Feature Phi Tuyến
> Ưu tiên Cao · Chạy SAU Phase 6 ổn định
> Tham chiếu: openfe-deep-dive.md (ICML 2023) · gplearn-deep-dive.md

#### Vấn đề

Feature space DinhSo tĩnh hoàn toàn → Loss Landscape bất biến → Optuna không thoát local optima.

OpenFE: Two-Stage Successive Halving sinh feature phi tuyến, chọn top-K bằng gradient residual (nhanh).
gplearn: Symbolic Regression sinh công thức toán học giải thích được — Thống kê × Vạn Lý/Astro.

#### [NEW] src/strategy/feature_builders/auto_feature_evolver.py

`python
"""
AutoFeatureEvolver: Tự động khám phá feature phi tuyến bằng OpenFE.
Output: cache/auto_features_{stream}.json
CRITICAL: Walk-Forward split bắt buộc. Không dùng Vault.
"""
from openfe import OpenFE
import pandas as pd, numpy as np, json, hashlib
from pathlib import Path

OPENFE_CONFIG = {
    "n_data_blocks": 8, "feature_boosting": True,
    "n_jobs": 2, "top_k_features": 30,
}

class AutoFeatureEvolver:

    def __init__(self, stream_key: str):
        self.stream_key = stream_key
        self.candidates_path = Path(f"cache/auto_features_{stream_key}.json")

    def discover_features(
        self, X_train: pd.DataFrame, y_train: pd.Series,
        X_val: pd.DataFrame, y_val: pd.Series,
    ) -> list:
        # Walk-Forward Guard
        if hasattr(X_train.index, "max") and hasattr(X_val.index, "min"):
            if X_val.index.min() <= X_train.index.max():
                raise ValueError(
                    "AutoFeatureEvolver: Data Leakage! X_val phải hoàn toàn SAU X_train."
                )
        try:
            ofe = OpenFE()
            features = ofe.fit(
                data=X_train, label=y_train,
                n_data_blocks=OPENFE_CONFIG["n_data_blocks"],
                feature_boosting=OPENFE_CONFIG["feature_boosting"],
                n_jobs=OPENFE_CONFIG["n_jobs"], verbose=False,
            )
            top_features = features[:OPENFE_CONFIG["top_k_features"]]
        except Exception as e:
            import logging; logging.getLogger(__name__).warning(f"[AutoFE] {e}")
            return []

        candidates = []
        for feat in top_features:
            name = str(feat.name) if hasattr(feat, "name") else repr(feat)
            candidates.append({
                "feature_hash": hashlib.md5(name.encode()).hexdigest()[:8],
                "feature_name": name, "stream": self.stream_key,
                "discovered_at": pd.Timestamp.now().isoformat(),
                "openfe_gain": float(getattr(feat, "gain", 0.0)),
            })
        self._merge_save(candidates)
        return candidates

    def _merge_save(self, new_cands: list):
        existing = self._load()
        hashes = {c["feature_hash"] for c in existing}
        with open(self.candidates_path, "w") as f:
            json.dump(existing + [c for c in new_cands if c["feature_hash"] not in hashes], f, indent=2, ensure_ascii=False)

    def _load(self) -> list:
        try:
            with open(self.candidates_path) as f: return json.load(f)
        except: return []
`

#### [NEW] src/strategy/feature_builders/symbolic_feature_miner.py

`python
"""
SymbolicFeatureMiner: gplearn GP sinh công thức phi tuyến
Thống kê vĩ mô x Vạn Lý/Astro signals. CRITICAL: Fit trên X_train only.
"""
from gplearn.genetic import SymbolicTransformer
import pandas as pd

GPLEARN_CONFIG = {
    "n_components": 10,
    "function_set": ["add", "sub", "mul", "div", "sqrt", "log", "abs", "max", "min"],
    "population_size": 500, "generations": 20, "tournament_size": 20,
    "parsimony_coefficient": "auto", "max_samples": 0.8,
    "n_jobs": 2, "random_state": 42, "verbose": 0,
}

DINHSO_FEATURE_GROUPS = {
    "stat_base": ["hit_rate_3d", "hit_rate_7d", "streak_win", "streak_lose", "freq_bucket"],
    "macro_cycle": ["day_of_week_sin", "day_of_week_cos", "lunar_day_norm"],
    "vltk_signals": ["m1_proba", "m2_proba", "m3_proba"],
    "metaphysical": ["nap_am_score", "lunar_phase_norm", "bazi_element_idx"],
}

class SymbolicFeatureMiner:

    def __init__(self, stream_key: str, module_name: str):
        self.stream_key = stream_key
        self.module_name = module_name

    def mine_formulas(self, X_train: pd.DataFrame, y_train: pd.Series):
        groups = self._get_groups()
        cols = [c for c in X_train.columns if any(c in DINHSO_FEATURE_GROUPS.get(g, []) for g in groups)]
        if len(cols) < 4: cols = X_train.columns.tolist()[:20]

        st = SymbolicTransformer(**GPLEARN_CONFIG)
        st.fit(X_train[cols].fillna(0.0).values, y_train.values)
        formulas = [str(p) for p in (st._best_programs or [])[:10] if p]
        return st, formulas

    def _get_groups(self):
        base = ["stat_base", "macro_cycle"]
        if "m2" in self.module_name: base.append("vltk_signals")
        if "m3" in self.module_name: base += ["vltk_signals", "metaphysical"]
        return base
`

#### Quy trình Integration

`
Trigger: Mỗi 4 tuần HOẶC Diversity Index không giảm 2 tuần liên tiếp
    -> AutoFeatureEvolver.discover_features(X_train_WFO) [background thread]
    -> SymbolicFeatureMiner.mine_formulas(X_train) [background thread]
    -> cache/auto_features_{stream}.json
    -> Optuna: suggest_categorical("feature_hash", candidates)
    -> feature_mask_hash gắn vào PCA encoder naming
    -> Candidate qua Survival Gate + Diversity Gate + MAP-Elites.try_add()
`

---

### Phase 8 — Alpha Orthogonality Pool (AlphaGen IC/Sigma Reward)
> Ưu tiên Trung bình · Implement khi Phase 6+7 ổn định >= 2 tuần
> Tham chiếu: alphagen-deep-dive.md · Linear Alpha Pool · Closed-Form IC (KDD 2023)

#### Cơ chế Blended Re-Ranking tại Outer Filtered Loop

> ⚠️ **Gap Fix #2**: Phase 8 **KHÔNG hook vào `optuna_objective`** vì `val_preds_map` chỉ có sau khi Optuna chạy xong.
> `_get_predictions_for_diversity_window()` chưa tồn tại trong codebase.
> Fix: Hook tại **outer `for cand in filtered_candidates:` loop (~line 1991)**, dùng `val_preds_map` đã có sẵn.
> Mục đích: Re-rank `filtered_candidates` theo Blended Score trước khi vào Survival Gate.

**Bước 1 — Thêm hàm tiện ích vào `base_stream_trainer.py`:**

```python
# [NEW function] — thêm trước class BaseStreamTrainer hoặc ở module level
def _compute_marginal_ic_reward(
    new_candidate_preds: np.ndarray,
    existing_pool_preds: list,
    y_true: np.ndarray,
    lambda_ridge: float = 1e-3,
) -> float:
    """
    Closed-Form Ensemble IC Optimization (AlphaGen KDD 2023).
    w* = (Sigma + lambda*I)^(-1) * r  (Rayleigh Quotient)
    Reward = IC_new_ensemble - IC_old_ensemble = Marginal IC Contribution
    """
    if not existing_pool_preds or len(new_candidate_preds) == 0:
        return 0.0
    if not existing_pool_preds:
        return float(np.corrcoef(new_candidate_preds, y_true)[0, 1])

    K = len(existing_pool_preds)
    try:
        all_preds = np.column_stack(existing_pool_preds + [new_candidate_preds])
        r = np.array([np.cov(all_preds[:, i], y_true)[0, 1] for i in range(K + 1)])
        Sigma = np.cov(all_preds, rowvar=False)
        w_new = np.linalg.solve(Sigma + lambda_ridge * np.eye(K + 1), r)
        ic_new = float(w_new @ r) / (np.sqrt(w_new @ Sigma @ w_new) * np.std(y_true) + 1e-10)
        r_old, Sigma_old = r[:K], Sigma[:K, :K]
        w_old = np.linalg.solve(Sigma_old + lambda_ridge * np.eye(K), r_old)
        ic_old = float(w_old @ r_old) / (np.sqrt(w_old @ Sigma_old @ w_old) * np.std(y_true) + 1e-10)
    except (np.linalg.LinAlgError, ValueError):
        return 0.0
    return ic_new - ic_old
```

**Bước 2 — Hook vào outer loop (~line 1991), TRƯỚC `for cand in filtered_candidates:`:**

```python
# ── Phase 8 Extension: Chuẩn bị pool preds từ existing Champions để tính IC ──
# Đặt SAU dòng: filtered_candidates = self._deduplicate_swarm(...)  (~line 1980)
# và TRƯỚC dòng: for cand in filtered_candidates:  (~line 1991)

ALPHA_IC_WEIGHT = float(evolution_cfg.get("alpha_ic_weight", 0.0))  # mặc định 0 = tắt
if ALPHA_IC_WEIGHT > 0:
    # Lấy preds của các Champion hiện tại từ val_preds_map (đã có sẵn)
    # champion_keys = danh sách gene_hash của các champion đang sống
    # (cần lấy từ models_champion/ hoặc từ current_champion_gene nếu có)
    _pool_preds_for_ic = []
    try:
        import glob, json as _json
        for _cp_file in glob.glob("models_champion/*.json"):
            try:
                with open(_cp_file) as _cf:
                    _cdata = _json.load(_cf)
                _cp_hash = _cdata.get("gene_hash", "")
                if _cp_hash in val_preds_map:
                    _pool_preds_for_ic.append(np.array(val_preds_map[_cp_hash]))
            except Exception:
                pass
    except Exception:
        pass

    # y_combined: lấy từ val labels (df_val[target_col]) — đã có ở outer scope
    _y_ic = np.array(y_combined_for_ic) if 'y_combined_for_ic' in dir() else np.array([])

    # Tính Blended Score cho từng candidate trước khi sort
    for _ci, _cand in enumerate(filtered_candidates):
        _ck = _cand.get("gene_key", "")
        _cp = val_preds_map.get(_ck, np.array([]))
        if len(_cp) > 0 and len(_y_ic) == len(_cp):
            _mic = _compute_marginal_ic_reward(np.array(_cp), _pool_preds_for_ic, _y_ic)
            _raw_pnl = _cand.get("kelly_pnl", _cand.get("net_pnl", 0.0))
            # Blended: 70% PnL rank + 30% Marginal IC (chỉ re-rank, không thay đổi gate)
            filtered_candidates[_ci]["marginal_ic"] = _mic
            filtered_candidates[_ci]["blended_score"] = (1 - ALPHA_IC_WEIGHT) * _raw_pnl + ALPHA_IC_WEIGHT * _mic * 1e4
        else:
            filtered_candidates[_ci]["marginal_ic"] = 0.0
            filtered_candidates[_ci]["blended_score"] = _cand.get("kelly_pnl", 0.0)

    # Re-sort candidates theo blended_score (không loại bỏ, chỉ ưu tiên)
    filtered_candidates.sort(key=lambda x: x.get("blended_score", 0.0), reverse=True)
    logger.info(f"[Phase 8] Marginal IC Re-Ranking: ALPHA_IC_WEIGHT={ALPHA_IC_WEIGHT}")
# ── End Phase 8 Extension ──
```

**Bước 3 — Thêm config vào `evolution_engine.yaml`:**

```yaml
# Thêm vào evolution_engine.yaml
alpha_ic_weight: 0.0    # Mặc định TẮT. Bật = 0.30 khi Phase 6+7 ổn định >= 2 tuần
                        # Chỉ re-rank candidates, không thay đổi Survival Gate DSR
```

---

## IV. GIAI ĐOẠN 3 — STACKING THÔNG MINH (Anti-Decay Ensemble)

---

### Phase 9 — DoubleEnsemble: Self-Healing Champion Anti-Decay
> Ưu tiên Cao · Áp dụng cho M8 Consensus và A_Allocator
> Tham chiếu: qlib-deep-dive.md · Microsoft DoubleEnsemble SR + FS · TRA (KDD 2021)

#### [NEW] src/mlops/double_ensemble_reweighter.py

`python
"""
DoubleEnsemble Sample Reweighter theo Microsoft Qlib.
H-value: Sample không học được qua T vòng boosting = Irreducible Noise -> hạ weight.
DinhSo: Ngày lễ/Tết/sự kiện đặc biệt thường là Irreducible Noise.
"""
import numpy as np

class DoubleEnsembleSampleReweighter:

    def __init__(self, n_models=6, alpha1=1.0, alpha2=1.0, bins_sr=10, decay=0.9):
        self.n_models = n_models; self.alpha1 = alpha1; self.alpha2 = alpha2
        self.bins_sr = bins_sr; self.decay = decay

    def compute_sample_weights(self, loss_trajectories: np.ndarray) -> np.ndarray:
        """
        loss_trajectories: (n_samples, T_rounds) — MSE của từng sample qua T vòng boosting.
        Returns: sample_weights (n_samples,) cho XGBoost sample_weight param.
        """
        n_samples, T = loss_trajectories.shape
        l_norm = (loss_trajectories - loss_trajectories.mean(0)) / (loss_trajectories.std(0) + 1e-8)
        l_start = l_norm[:, :max(1, int(0.1*T))].mean(1)
        l_end   = l_norm[:, max(1, int(0.9*T)):].mean(1)
        l_ensemble = loss_trajectories.mean(1)

        ratio = np.where(np.abs(l_start) > 1e-8, l_end / (l_start + 1e-8), 1.0)
        from scipy.stats import rankdata
        h_value = (self.alpha1 * rankdata(l_ensemble) + self.alpha2 * rankdata(ratio)) / n_samples
        h_value = h_value / (h_value.max() + 1e-8)

        bins = np.digitize(h_value, np.linspace(0, 1, self.bins_sr + 1)[:-1])
        weights = np.ones(n_samples)
        for b in range(1, self.bins_sr + 1):
            mask = bins == b
            bh = h_value[mask].mean() if mask.any() else 0.5
            weights[mask] = 1.0 / (self.decay ** (bh * 10) * bh + 0.1)
        return weights / weights.mean()
`

#### [MODIFY] src/strategy/trainers/base_stream_trainer.py

`python
from src.mlops.double_ensemble_reweighter import DoubleEnsembleSampleReweighter

def _build_xgb_with_double_ensemble(self, X_train, y_train, n_sub_models=6):
    """6 Sub-models: SR (Sample Reweighting) + FS (Feature Shuffling)."""
    reweighter = DoubleEnsembleSampleReweighter(n_models=n_sub_models)
    sub_models, loss_trajs = [], []

    for _ in range(n_sub_models):
        n_feat = X_train.shape[1]
        sel = np.random.choice(n_feat, size=max(1, int(n_feat * 0.8)), replace=False)
        X_sub = X_train[:, sel]
        sw = reweighter.compute_sample_weights(np.column_stack(loss_trajs)) if loss_trajs else None
        model = self._train_single_xgb(X_sub, y_train, sample_weight=sw)
        sub_models.append((model, sel))
        loss_trajs.append((model.predict(X_sub) - y_train) ** 2)

    return sub_models
`

#### [NEW] src/strategy/regime_router.py — TRA-inspired

`python
"""
RegimeRouter: Lightweight TRA cho DinhSo.
K=3 chuyên gia: TrendingUp / TrendingDown / Sideways.
XGBoost + KMeans + Softmax (không cần PyTorch).
"""
import numpy as np
from sklearn.cluster import KMeans
import xgboost as xgb

class RegimeRouter:

    def __init__(self, k_experts=3, temperature=0.5):
        self.k_experts = k_experts; self.temperature = temperature
        self.expert_models = []; self.router_model = None

    def fit(self, X_train, y_train, regime_features: np.ndarray):
        km = KMeans(n_clusters=self.k_experts, random_state=42, n_init=10)
        labels = km.fit_predict(regime_features)
        for k in range(self.k_experts):
            mask = labels == k
            if mask.sum() < 30: continue
            m = xgb.XGBClassifier(n_estimators=100, max_depth=4, eval_metric="logloss")
            m.fit(X_train[mask], y_train[mask])
            self.expert_models.append((k, m))
        self.router_model = xgb.XGBClassifier(n_estimators=50, max_depth=3, eval_metric="mlogloss")
        self.router_model.fit(regime_features, labels)

    def predict_proba_weighted(self, X_test, regime_features_test: np.ndarray) -> np.ndarray:
        r = self.router_model.predict_proba(regime_features_test)
        r = np.exp(r / self.temperature); r /= r.sum(axis=1, keepdims=True)
        final = np.zeros(len(X_test))
        for k, m in self.expert_models:
            if k < r.shape[1]:
                final += r[:, k] * m.predict_proba(X_test)[:, 1]
        return final
`

---

### Phase 10 — Caruana Greedy Stacking: M8 Consensus & A_Allocator 2.0
> Ưu tiên Cao · Thay Naive Average bằng Optimal Ensemble Weights
> Tham chiếu: autogluon-deep-dive.md · Caruana ICML 2004 · ensemble_selection.py

#### Vấn đề (AutoGluon)

M8 Consensus dùng simple average → không tối ưu khi Champion corr thấp nhưng variance cao.
Caruana Greedy: Tham lam chọn model giảm Val Loss nhiều nhất, S=25 vòng.
Weight = tần suất được chọn → tự động 0 cho model yếu.

#### [NEW] src/mlops/caruana_ensemble_selector.py

`python
"""
Caruana Greedy Ensemble Selection (ICML 2004).
Tìm w >= 0 tối ưu không cần hyperparameter tuning.
CRITICAL: oof_predictions phải là True Out-of-Fold (không in-sample).
"""
import numpy as np
from dataclasses import dataclass

@dataclass
class EnsembleWeights:
    model_names: list
    weights: np.ndarray
    val_loss_final: float
    n_selected_per_model: dict

class CasuanaGreedySelector:

    def __init__(self, n_iterations=25, loss_fn="brier"):
        self.n_iterations = n_iterations
        self.loss_fn = loss_fn

    def select(self, oof_predictions: dict, y_true: np.ndarray) -> EnsembleWeights:
        model_names = list(oof_predictions.keys())
        preds_matrix = np.column_stack([oof_predictions[m] for m in model_names])
        M = len(model_names)
        selection_counts = {m: 0 for m in model_names}
        ensemble_preds = np.zeros(len(y_true))

        for s in range(1, self.n_iterations + 1):
            best_loss, best_idx = float("inf"), -1
            for m_idx in range(M):
                cand = (s-1)/s * ensemble_preds + 1/s * preds_matrix[:, m_idx]
                loss = self._loss(cand, y_true)
                if loss < best_loss: best_loss, best_idx = loss, m_idx
            if best_idx >= 0:
                selection_counts[model_names[best_idx]] += 1
                ensemble_preds = (s-1)/s * ensemble_preds + 1/s * preds_matrix[:, best_idx]

        weights = np.array([selection_counts[m] / self.n_iterations for m in model_names])
        return EnsembleWeights(
            model_names=model_names, weights=weights,
            val_loss_final=self._loss(ensemble_preds, y_true),
            n_selected_per_model=selection_counts,
        )

    def _loss(self, preds, y_true):
        if self.loss_fn == "brier": return float(np.mean((preds - y_true) ** 2))
        eps = 1e-7; p = np.clip(preds, eps, 1-eps)
        return float(-np.mean(y_true * np.log(p) + (1-y_true) * np.log(1-p)))
`

#### [MODIFY] src/strategy/trainers/trainer_m8_consensus.py

`python
from src.mlops.caruana_ensemble_selector import CasuanaGreedySelector

class M8ConsensusTrainer:
    def compute_optimal_ensemble_weights(self, champion_oof_preds: dict, y_true: np.ndarray):
        """champion_oof_preds: {stream_key: OOF_preds} — True OOF, không in-sample."""
        selector = CasuanaGreedySelector(n_iterations=25, loss_fn="brier")
        weights = selector.select(champion_oof_preds, y_true)
        for m, w in zip(weights.model_names, weights.weights):
            logger.info(f"[M8-Caruana] {m}: w={w:.3f} (selected {weights.n_selected_per_model[m]}/25)")
        logger.info(f"[M8-Caruana] Val Brier: {weights.val_loss_final:.6f}")
        return weights
`

#### [MODIFY] src/strategy/trainers/trainer_a_allocator.py

`python
from src.mlops.caruana_ensemble_selector import CasuanaGreedySelector

# Trong run_infinite_loop(), sau khi có OOF preds 15 Grand Champions:
oof_preds_dict = {s: self._get_oof_predictions(s) for s in active_streams}
ensemble_weights = CasuanaGreedySelector(n_iterations=25).select(oof_preds_dict, y_combined)
policy_gene["caruana_weights"] = {
    s: float(w) for s, w in zip(ensemble_weights.model_names, ensemble_weights.weights)
}
policy_gene["caruana_brier_loss"] = ensemble_weights.val_loss_final
`

---

## V. BẢNG DỰ PHÓNG HIỆU QUẢ

| Chỉ Số | Giai Đoạn 1 | Sau Giai Đoạn 2 | Sau Giai Đoạn 3 |
| :--- | :---: | :---: | :---: |
| **Champion Song Sinh / Lần Train** | 0 (reactive) | **0 — chủ động phủ Niche** | **0** |
| **Tỷ Lệ Trials Hữu Ích** | > 80% | **> 90% (MAP-Elites guide)** | **> 95%** |
| **Tỷ Lệ Champion Mới Vượt Trội** | > 60% | **> 75% (Empty Niche priority)** | **> 85%** |
| **Recover Sau Regime Shift** | 3–4 tuần | **1–2 tuần (DiscountModel)** | **< 1 tuần (SR)** |
| **M8 Consensus (Brier Improvement)** | Baseline | **-8 đến -12%** | **-15 đến -20%** |
| **QD Score Archive Coverage** | N/A | **>= 40% (80/200 niches)** | **>= 60%** |
| **Feature Space Entropy** | 100% tĩnh | **+30% tổ hợp mới** | **+60% Symbolic** |

---

## VI. PHÂN ĐỊNH PHẠM VI SPRINT

### Giai Đoạn 2 — In-Scope (Thực thi ngay)

| Task | File | Ưu tiên |
| :--- | :--- | :---: |
| Phase 6 MAP-Elites Archive | src/mlops/map_elites_archive.py [NEW] | P0 |
| Phase 6 Hook vào save_champion | src/strategy/trainers/base_stream_trainer.py [MODIFY] | P0 |
| Phase 6 API endpoint | src/dinhso_engine.py [MODIFY] | P1 |
| Phase 7 OpenFE AutoFE | src/strategy/feature_builders/auto_feature_evolver.py [NEW] | P0 |
| Phase 7 gplearn Symbolic | src/strategy/feature_builders/symbolic_feature_miner.py [NEW] | P1 |
| Phase 8 Marginal IC Reward | ase_stream_trainer.py [MODIFY] _compute_marginal_ic_reward() | P1 |
| Config update | config/evolution_engine.yaml [MODIFY] thêm map_elites + auto_fe + alpha_ic_weight | P0 |
| Tests | 	ests/test_map_elites_archive.py [NEW] | P0 |

### Giai Đoạn 3 — Sprint Tiếp Theo (Sau Giai Đoạn 2 ổn định >= 2 tuần)

| Task | File | Ưu tiên |
| :--- | :--- | :---: |
| Phase 9 DoubleEnsemble SR | src/mlops/double_ensemble_reweighter.py [NEW] | P0 |
| Phase 9 RegimeRouter TRA | src/strategy/regime_router.py [NEW] | P1 |
| Phase 10 Caruana Selector | src/mlops/caruana_ensemble_selector.py [NEW] | P0 |
| Phase 10 M8 Upgrade | src/strategy/trainers/trainer_m8_consensus.py [MODIFY] | P0 |
| Phase 10 A_Allocator Upgrade | src/strategy/trainers/trainer_a_allocator.py [MODIFY] | P0 |
| Tests | 	ests/test_double_ensemble_reweighter.py 	est_caruana_ensemble.py [NEW] | P0 |

### Out-of-Scope (Sprint tương lai)

- NSGA-III / pymoo Pareto Frontier: Tối ưu đa mục tiêu (DSR, MaxDD, WinRate)
- AlphaGPT LLM Integration: Claude/GPT-4 sinh Symbolic Alpha từ domain Vạn Lý/Astro
- TabPFN In-Context Learning: Transformer Foundation Model cho stream ít data (< 500 ngày)

---

## VII. VERIFICATION PLAN

### Automated Tests

`ash
# Phase 6: MAP-Elites Archive
python -m pytest tests/test_map_elites_archive.py -v

# Phase 6: DiscountModel
python -c "
from src.mlops.map_elites_archive import MapElitesArchive
a = MapElitesArchive('cache/test_archive.json')
a.apply_regime_discount(True, decay=0.95)
assert all(e.discount_weight <= 1.0 for e in a.cells.values())
print('OK DiscountModel')
"

# Phase 7: Walk-Forward Guard
python -c "
import pandas as pd, numpy as np
from src.strategy.feature_builders.auto_feature_evolver import AutoFeatureEvolver
dates = pd.date_range('2021-01-01', periods=500)
X_t = pd.DataFrame(np.random.randn(400, 10), index=dates[:400])
X_v_leak = pd.DataFrame(np.random.randn(100, 10), index=dates[200:300])
evolver = AutoFeatureEvolver('test')
try:
    evolver.discover_features(X_t, pd.Series(index=dates[:400]), X_v_leak, pd.Series(index=dates[200:300]))
    print('FAIL')
except ValueError:
    print('OK Walk-Forward Guard')
"

# Phase 8: Orthogonal reward > Correlated reward
python -c "
import numpy as np
from src.strategy.trainers.base_stream_trainer import _compute_marginal_ic_reward
np.random.seed(42); y = np.random.randn(200)
pool = [np.random.randn(200)]
ortho = np.random.randn(200)
correl = pool[0] + np.random.randn(200) * 0.1
r_o = _compute_marginal_ic_reward(ortho, pool, y)
r_c = _compute_marginal_ic_reward(correl, pool, y)
assert r_o > r_c, f'Orthogonal must have higher reward: {r_o:.4f} vs {r_c:.4f}'
print(f'OK AlphaGen Reward: ortho={r_o:.4f} > correl={r_c:.4f}')
"

# Phase 10: Caruana weights sum = 1, weak model weight ~ 0
python -c "
import numpy as np
from src.mlops.caruana_ensemble_selector import CasuanaGreedySelector
np.random.seed(42); N = 300; y = np.random.randint(0, 2, N)
oof = {
    'good_A': np.clip(y + np.random.randn(N)*0.3, 0, 1),
    'good_B': np.clip(y + np.random.randn(N)*0.4, 0, 1),
    'random': np.random.uniform(0, 1, N),
}
r = CasuanaGreedySelector(25).select(oof, y)
print(dict(zip(r.model_names, r.weights.round(3))))
assert abs(r.weights.sum() - 1.0) < 0.01, 'Weights must sum to 1'
assert r.weights[r.model_names.index('random')] <= 0.08, 'Random model weight must be low'
print('OK Caruana Selector')
"
`

### Manual Verification

1. **Phase 6**: Sau 2 lần train, /api/map-elites/overview trả về coverage > 0 và QD Score > 0.
2. **Phase 7**: cache/auto_features_m1_match2.json xuất hiện sau background run với openfe_gain > 0.
3. **Phase 9**: Khi Regime Shift, Champions có discount_weight < 0.7 dễ bị thay thế hơn.
4. **Phase 10**: models_champion/MB_m8_consensus_weights.json có caruana_weights tổng ≈ 1.0.
5. **Dài hạn 6-8 tuần**: Diversity Index giảm dần. QD Score Archive tăng. Brier M8 giảm >= 8%.

---

## VIII. TÀI LIỆU THAM KHẢO & SOURCE MAP

### Repos Đã Phân Tích (MIT License — Verified Safe)

| Repo | Local Path | Key Files | Ứng Dụng |
| :--- | :--- | :--- | :--- |
| pyribs (INRIA) | references/repos/pyribs/ | _cvt_archive.py, discount_models.py | Phase 6 MAP-Elites |
| openfe (ICML 2023) | references/repos/openfe/ | openfe.py, FeatureGenerator.py | Phase 7 AutoFE |
| gplearn | references/repos/gplearn/ | genetic.py, _program.py | Phase 7 Symbolic |
| alphagen (KDD 2023) | references/repos/alphagen/ | lphagen/rl/ | Phase 8 IC Reward |
| qlib (Microsoft) | references/repos/qlib-main/ | double_ensemble.py, pytorch_tra.py | Phase 9 DoubleEnsemble |
| autogluon (AWS) | references/repos/autogluon/ | ensemble_selection.py | Phase 10 Caruana |

### Deep-Dive Documents

- [pyribs-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/pyribs-deep-dive.md)
- [openfe-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/openfe-deep-dive.md)
- [gplearn-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/gplearn-deep-dive.md)
- [alphagen-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/alphagen-deep-dive.md)
- [qlib-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/qlib-deep-dive.md)
- [autogluon-deep-dive.md](file:///e:/G_driver/Other computers/Mini/PI/GrowMindset/Repo Analyze/docs/research/repos/autogluon-deep-dive.md)

---

*DinhSo ML Architecture — Sprint Plan ML Evolution Stage 2 & 3*
*ABI Research Council | pyribs x OpenFE x gplearn x AlphaGen x Qlib x AutoGluon*
*Ngày: 2026-08-29*
