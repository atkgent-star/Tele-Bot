# Feature Dead Columns Diagnosis (2026-11-21)

- **Metadata / Mục tiêu cốt lõi:** Chẩn đoán và xử lý triệt để các nhóm feature chết (`zero-variance` / hằng số) phát hiện trong Forensic Audit v2 trước khi rebuild 10Y feature cache (`F1-R1`).
- **Task Reference:** `F1-R0` — [ml-forensic-remediation-v2-plan.md](../../stories/ml-forensic-remediation-v2-plan.md) | [ml-forensic-remediation-v2-tasks.md](../../plans/ml-forensic-remediation-v2-tasks.md)
- **Requirement Contract:** `AC-FOR-014` — [requirement-contract-ml-forensic-remediation-v2.json](../../planning/requirement-contract-ml-forensic-remediation-v2.json)
- **Verification Script:** [diagnose_dead_features.py](../../../src/scripts/diagnose_dead_features.py)

---

## 1. Technical Root-Cause Analysis (English)

### 1.1 Dead Columns in `cache/regime_stats_12d_MB.parquet` (`regime_dim_4..12`)
Baseline inspection prior to patching [market_regime_builder.py](../../../src/strategy/feature_builders/market_regime_builder.py) revealed `last60_std = 0.000000` on `regime_dim_4..12`:
1. **Markov Transition Vector (`regime_dim_4..7`)**: `compute_batch` previously constructed 100-column day-number pivots (`df_30`) without normalizing or weighting by daily hit mask, or collapsed rows on inference tail so steady-state projections evaluated identically across days.
2. **FFT Spectral Features (`regime_dim_8..12`)**: Spectral energy across lags produced per-number energy without collapsing cleanly into a day-level non-constant series, and fallback `z1` used `0.0` instead of `np.percentile(p_30, 90)`.

### 1.2 Upstream Cache Tables (`dinhso.db`) & Secondary Dead Columns
1. **`event_feature_cache`**: Table contains `0` rows (`count = 0`).
2. **`regional_astro_cache`**: Table contains `12,372` rows, and parsed `bazi_features` JSON records omit the `jieqi` key (causing `bazi_day_element` and `jieqi_idx` in [bazi_qimen_builder.py](../../../src/strategy/feature_builders/bazi_qimen_builder.py) to evaluate fallback defaults unless `bazi_features` carries solar-term metadata).
3. **M3 Raw-vs-Current Alias Duplication**: [feature_engineer.py](../../../src/strategy/feature_engineer.py) emits both `{m3_key}` and `{m3_key}_current` with bit-identical binary flags per row. Removing `{m3_key}` duplicate eliminates double-counting and collinearity in XGBoost splits (addressed in `F1-06*`).

---

## 2. Phân tích Tác động Nghiệp vụ & Vận hành (Tiếng Việt)

- Trước khi sửa, 9 chiều liên tiếp (`regime_dim_4..12`) trong bảng regime có độ lệch chuẩn bằng `0.000000` ở 60 ngày gần nhất, khiến mô hình không nhận biết được thay đổi trạng thái chu kỳ (Markov) và phổ dao động (FFT).
- Bảng `event_feature_cache` rỗng (`0` dòng) và `regional_astro_cache` thiếu trường `jieqi`, cần được ghi nhận minh bạch để phân tách rõ feature thực sự mang thông tin và feature fallback trước khi bật rebuild cache ở `F1-R1`.
- Việc giữ lại đồng thời `{m3_key}` và `{m3_key}_current` giống hệt nhau gây nhiễu tầm quan trọng feature của M3 và làm trùng lặp phân nhánh cây quyết định.

---

## 3. Verification Status (Post-Fix Regime Rebuild)

Chạy lại cache thông qua `build_regime_stats_cache` (3,763 ngày: `2016-06-01` → `2026-11-20`) và xác minh bằng `diagnose_dead_features --json`:

- **Status:** `PASS` (`regime_4_12_dead = []`, `regime_4_12_nonzero = true`)
- **DB Snapshot:** `dinhso.db` — `event_feature_cache = 0` dòng; `regional_astro_cache = 12,372` dòng (`sample_bazi_keys = ['day', 'day_detail', 'hour', 'hour_detail', 'month', 'year']`, `has_jieqi_key = false`, `has_solar_term_key = false`).

| Column | Overall Std | Last60 Std | NUnique | Last60 NUnique | Status |
|--------|------------:|-----------:|--------:|---------------:|--------|
| `regime_dim_0` | 0.00038785 | 0.00017873 | 453 | 54 | ACTIVE |
| `regime_dim_1` | 0.01774926 | 0.00132071 | 2905 | 60 | ACTIVE |
| `regime_dim_2` | 0.02288993 | 0.01093699 | 1853 | 60 | ACTIVE |
| `regime_dim_3` | 0.62337836 | 0.77726665 | 3748 | 60 | ACTIVE |
| `regime_dim_4` | 0.01562776 | 0.00144273 | 2917 | 60 | FIXED |
| `regime_dim_5` | 0.01635157 | 0.00737076 | 3579 | 60 | FIXED |
| `regime_dim_6` | 0.01205272 | 0.00293725 | 3398 | 60 | FIXED |
| `regime_dim_7` | 0.03411382 | 0.00129404 | 3035 | 58 | FIXED |
| `regime_dim_8` | 5646496964453.35 | 0.14034027 | 3752 | 60 | FIXED |
| `regime_dim_9` | 0.03986550 | 0.02047216 | 3691 | 60 | FIXED |
| `regime_dim_10` | 13.88086532 | 6.37407945 | 46 | 8 | FIXED |
| `regime_dim_11` | 23481.41313671 | 9213.21935008 | 3755 | 60 | FIXED |
| `regime_dim_12` | 0.00094702 | 0.00066260 | 34 | 6 | FIXED |
| `regime_dim_13` | 0.00047722 | 0.00016131 | 321 | 49 | ACTIVE |
| `regime_dim_14` | 0.00254819 | 0.00177213 | 35 | 7 | ACTIVE |
| `regime_dim_15` | 0.00100115 | 0.00067489 | 16 | 3 | ACTIVE |
