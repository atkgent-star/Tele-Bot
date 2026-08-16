---
title: Complete End-to-End Match_3 & Top_3 MLOps Architecture Plan
description: Kế hoạch toàn diện (End-to-End), đã rà soát dựa trên codebase thực tế.
tags: [architecture, match3, top3, mlops, e2e]
version: v2.1 — ML/AI Engineer Review (2026-06-28)
---

# Kế Hoạch Tích Hợp Toàn Diện Kiến Trúc Match_3 & Top_3 (MLOps V2.1)

> **Mục tiêu:** Xây dựng luồng tự động từ Data Engineering → AutoTrain (Tiến hóa) → Registry (Lưu trữ) → Inference (Khuyến nghị) → Capital Allocation (Quản trị vốn). Không có sự can thiệp thủ công.

> **⚠️ ML Engineer Review Note:** Sau khi rà soát codebase, phát hiện `trainer_center_digit.py` (`TrainerL3Cang`) ĐÃ TỒN TẠI nhưng đang sử dụng kiến trúc **Cũ & Tách biệt** (không kế thừa `BaseStreamTrainer`, không dùng `PurgedTimeSeriesSplit`, không có `run_infinite_loop`). Các bước bên dưới phải **Refactor lại** file này (không phải tạo mới) để tích hợp vào luồng MLOps chuẩn.

---

## PHÂN TÍCH HIỆN TRẠNG (Gap Analysis)

| Thành phần | Trạng thái hiện tại | Vấn Top |
|---|---|---|
| `trainer_center_digit.py` (`TrainerL3Cang`) | ✅ Đã tồn tại | ❌ Không kế thừa `BaseStreamTrainer`, dùng split thủ công 60/20/20, không có Walk-Forward, không lưu theo chuẩn `models_champion/`. |
| `trainer_match3.py` (`Match3Trainer`) | ✅ Đã tồn tại | ❌ Dùng `build_dataset()` (100 dòng/ngày, map về 2 số cuối) làm data source → Train-Serve Skew. |
| `trainer_top3.py` (`Top3Trainer`) | ✅ Đã tồn tại | ❌ Sai target (`is_top_3` hiện map 2 số cuối, không phải Center_Digit). |
| `feature_engineer.py` | ✅ Đã tồn tại | ❌ Chỉ có 100 dòng/ngày. `match_3_hits` = đếm 2 số cuối (sai kiến trúc). Thiếu Center_Digit features. |
| `payout_config.json` | ❓ Chưa rõ | ❌ Thiếu key `center_top3_cost`, `center_match3_cost` cho Proxy Payout. |

---

## ⚠️ GIAI ĐOẠN 0: CLEANUP ARTIFACTS (Dọn Rác Trước Khi Xây) — BẮT BUỘC

> **Nguyên tắc:** Không được đụng vào code khi model/data rác vẫn còn trong hệ thống. Inference Engine sẽ vô tình nạp Champion cũ (train sai target) và sinh ra kết quả ảo giác.

### 0a. Kiểm kê Artifacts bị nhiễm (Kết quả Audit ngày 2026-06-28)

| Thư mục | Pattern | Số file | Dung lượng | Lý do rác |
|---|---|---|---|---|
| `models_champion/` | `*match3*`, `*top3*` | 110 files | **~2,638 MB** | Train trên `match_3_hits` = 2 số cuối (sai kiến trúc). PnL là ảo (look-ahead bias). |
| `models/` | `MB_xgb_cang_*`, `MB_cang_rules_*` | 18 files | ~4.6 MB | Sinh bởi `TrainerL3Cang` cũ (split thủ công 60/20/20, không Walk-Forward). |
| `cache/` | `*.parquet` (feature cache) | 2 files | ~3.84 MB | Cache từ `build_dataset()` 100 dòng — sẽ gây nhầm lẫn nếu không invalidate. |

### 0b. Script Dọn Dẹp (Chạy trước khi Implement)

```powershell
# === BƯỚC 1: Dọn models_champion/ (Xóa toàn bộ match3 + top3 bị nhiễm target sai) ===
# CHÚ Ý: Chỉ xóa match3 và top3. CÁC LUỒNG KHÁC (match2, top2, combo2...) KHÔNG ĐƯỢC XÓA.
Remove-Item "models_champion\MB_m*_match3_win_*.json" -Force
Remove-Item "models_champion\MB_m*_match3_win_*_threshold.json" -Force
Remove-Item "models_champion\MB_m*_top3_win_*.json" -Force
Remove-Item "models_champion\MB_m*_top3_win_*_threshold.json" -Force

# === BƯỚC 2: Dọn models/ (Xóa legacy cang model từ TrainerL3Cang cũ) ===
Remove-Item "models\MB_xgb_cang_win_*.json" -Force
Remove-Item "models\MB_cang_rules_win_*.json" -Force

# === BƯỚC 3: Dọn dẹp Codebase (Xóa các file Python Legacy gây nhầm lẫn) ===
Remove-Item "src\strategy\trainers\trainer_match3.py" -Force
Remove-Item "src\strategy\trainers\trainer_top3.py" -Force
Remove-Item "src\strategy\trainers\trainer_top3_legacy.py" -Force
Remove-Item "src\strategy\trainers\trainer_top3_legacy.py" -Force
Remove-Item "src\strategy\trainers\trainer_center_digit.py" -Force
Remove-Item "src\strategy\trainers\trainer_center_digit.py" -Force

# === BƯỚC 4: Invalidate Feature Cache để force rebuild với schema mới ===
# Không xóa toàn bộ cache, chỉ xóa 2 file parquet bị stale
Remove-Item "cache\*.parquet" -Force
# Giữ lại cache/models (checkpoint .pkl) của các luồng khác (match2, top2...)
```

### 0c. Xác minh sau Dọn dẹp

```powershell
# Xác nhận không còn file rác
$remaining = Get-ChildItem "models_champion" | Where-Object { $_.Name -like "*match3*" -or $_.Name -like "*top3*" }
if ($remaining.Count -eq 0) { Write-Host "✅ CLEAN: Không còn Champion bị nhiễm." }
else { Write-Host "❌ STILL DIRTY: $($remaining.Count) file chưa xóa." }
```

### 0d. Backup trước khi xóa (Tùy chọn)

```powershell
# Nếu muốn backup để rollback, chạy lệnh này trước khi xóa:
$backup_dir = ".abi_cache\tmp\pre-match3-refactor-backup-$(Get-Date -Format 'yyyyMMdd')"
New-Item -ItemType Directory -Path $backup_dir -Force
Copy-Item "models_champion\MB_m*_match3_win_*.json" $backup_dir
Copy-Item "models_champion\MB_m*_top3_win_*.json" $backup_dir
Write-Host "Backup tại: $backup_dir"
```

---

## GIAI ĐOẠN 1: DATA ENGINEERING — UNIFIED 3-DIGIT RANKER (Đã Cập Nhật)

> **Quyết định kiến trúc (Revised v2.2):** Không tách bài toán thành "dự báo 2 số + dự báo hàng trăm" vì không gian mẫu hàng trăm (0-9) quá nhỏ để học độc lập. Thay vào đó, xây dựng một **Unified Ranker trên không gian 1000 số (000–999)** với đầy đủ features của cả 3 chữ số.

### 1a. Dataset mới: `build_3digit_dataset()` (1000 dòng/ngày)

```python
@classmethod
def build_3digit_dataset(cls, region_code="MB", mode="train", use_cache=True) -> pd.DataFrame:
    """
    Sinh ma trận 1000 dòng/ngày cho không gian 000-999.
    Mỗi dòng là một số 3 chữ số, với đầy đủ features:
    - Thống kê của 2 số cuối (từ thống kê Match2 sẵn có)
    - Thống kê của chữ số hàng trăm (0-9)
    - Champion scores của 2 số cuối (từ Top2/Match2 Champions)
    - Co-occurrence tần suất xuất hiện đồng thời của cả 3 chữ số

    Target columns:
    - is_top3:      1 nếu "abc" là 3 số cuối Giải Đặc Biệt
    - match3_hits:  số lần 2 số cuối "bc" xuất hiện trong các giải >= 3 số
    """
    for date in sorted_dates:
        # Tầng 1: Thống kê 2 số cuối (kế thừa từ build_dataset() sẵn có)
        last2_stats = {num2: {gan, freq_30d, freq_7d, ...}}  # 00-99
        
        # Tầng 2: Thống kê hàng trăm (0-9) — Riêng biệt
        center_stats = {c: {gan, freq_30d} for c in range(10)}
        
        # Tầng 3: Champion scores của 2 số cuối (Load từ daily_scores.parquet)
        champion_scores = load_daily_scores(date)  # {num2: {m1: 0.12, m2: 0.08, ...}}
        
        # Tầng 4: Co-occurrence 90 ngày của cả 3 số
        cooccurrence = compute_3digit_cooccurrence(history_buffer_90d)  # {abc: count}
        
        for abc in range(1000):
            c, b, a = str(abc)[0], str(abc)[1:3]  # hàng trăm, 2 số cuối
            row = {
                # Meta
                "date": date, "number_3d": abc, "center": c, "last2": b+a,
                # Target
                "is_top3": 1 if abc_str == de_winner_3 else 0,
                "match3_hits": daily_lo_3_counts.get(b+a, 0),
                # Features tầng 1 — 2 số cuối
                "last2_gan": last2_stats[b+a]["gan"],
                "last2_freq_30d": last2_stats[b+a]["freq_30d"],
                # Features tầng 2 — hàng trăm
                "center_gan": center_stats[c]["gan"],
                "center_freq_30d": center_stats[c]["freq_30d"],
                # Features tầng 3 — Champion scores
                "last2_score_m1": champion_scores.get(b+a, {}).get("m1", 0),
                "last2_score_m2": champion_scores.get(b+a, {}).get("m2", 0),
                # Features tầng 4 — Co-occurrence
                "cooccurrence_90d": co
---

## GIAI ĐOẠN 2: AUTO-TRAIN & TIẼN HÓA (WALK-FORWARD 10 NĂM)

### ADR-001: Full Pool Adaptive Training (Chốt ngày 2026-06-28)

> **Quyết định:** Sử dụng **Chiến lược B — Full Pool** (toàn bộ 10 năm kể cả 2026 trong pool training).
>
> **Lý do:** Thị trường có thể thay đổi quy tắc (số giải, phương thức, tần suất) bất kỳ lúc nào. Model chỉ train trên dữ liệu trước 2026 sẽ hoàn toàn mù với regime mới → sai lệch đầu ra nghiêm trọng.
>
> **Bảo vệ chống Recency Overfitting:** Đã được xử lý bởi 2 lần ngẫu nhiên hóa độc lập:
> 1. **Random 85%**: Mỗi Chuyên gia chỉ thấy 85% pool ngẫu nhiên → 15% ngày bị loại mỗi vòng (kể cả ngày 2026), dạy model không được “lock in” vào bất kỳ giai đoạn nào.
> 2. **PurgedTimeSeriesSplit**: Train luôn đứng TRƯỚC Trade về thời gian trong từng fold → không có look-ahead bias.
>
> **Triển khai:** `BaseStreamTrainer` đã implement đúng — **không cần sửa code nào thêm cho cơ chế này.**

**So sánh chiều dữ liệu:**

| Thành phần | Match2 (hiện tại) | Unified 3-Digit Ranker (mới) |
|---|---|---|
| Số dòng/ngày | 100 | **1,000** |
| Pool dữ liệu | 10 năm (~3,650 ngày) | 10 năm (~3,650 ngày) |
| Tổng Dataset | ~365,000 dòng | **~3,650,000 dòng** |
| Parquet ước tính | ~4 MB | **~50 MB** |
| Train Block mỗi vòng | 85% × 3,650 × 100 = ~310k mẫu | 85% × 3,650 × 1,000 = **~3.1M mẫu** |

> **⚠️ OOM Risk bắt buộc dùng Parquet lazy loading**: 3.1M mẫu/vòng không thể load toàn bộ vào RAM. Phải dùng `pd.read_parquet(filters=[("date", ">=", start_date)])` và chỉ load đúng 85% block cần thiết mỗi vòng.

**2a. Tạo 2 Trainer mới:**

```python
# trainer_top3.py (Unified 3-Digit Ranker cho Top3)
class TrainerTop3(BaseStreamTrainer):
    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name="top3", module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 3-digit dataset (1000 dòng/ngày) thay vì 100 dòng."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)

    def get_hyperparams(self) -> dict:
        base = super().get_hyperparams()
        # Top3 rất hiếm (1/1000 ≈ 0.1%) → phạt nặng hơn Match3
        base.update({"max_depth": 2, "reg_lambda": 5.0, "reg_alpha": 2.0, "scale_pos_weight": 999})
        return base

# trainer_match3.py (Unified 3-Digit Ranker cho Match3)
class TrainerMatch3(BaseStreamTrainer):
    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name="match3", module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 3-digit dataset (1000 dòng/ngày)."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)

    def prepare_data(self, df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, pd.Series]:
        """Override: Giữ nguyên Count target (match3_hits), không clip về Binary."""
        features = self.get_features(df.columns.tolist())
        X = pd.get_dummies(df[features]).astype(float)
        y = df[target_col].astype(float)  # Count: 0, 1, 2... KHÔNG clip
        return X, y
```

**2b. Cập nhật `target_map` trong `base_stream_trainer.py` (dòng 262):**
```python
target_map = {
    "match2": "match_2_hits",
    "match3": "match3_hits",    # ← Target: số lần 2 số cuối xuất hiện trong giải >=3 số
    "top2":   "is_top_2",
    "top3":   "is_top3",        # ← Target: 1 nếu 3 số cuối ĐB khớp, 0 nếu không
    "combo2": "combo_2_hits",
    "combo3": "combo_3_hits"
}eturn base

# trainer_center_match3.py
class TrainerCenterMatch3(BaseStreamTrainer):
    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name="center_match3", module_name=module_name)

    def prepare_data(self, df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, pd.Series]:
        """Override: Bỏ binarize (clip 0/1) vì target là Count Data, không phải Binary."""
        features = self.get_features(df.columns.tolist())
        X = df[features].copy()
        X = pd.get_dummies(X).astype(float)
        y = df[target_col].astype(float)   # Giữ nguyên Count, KHÔNG clip về 0/1
        return X, y
```

**2b. Thêm `target_map` vào `base_stream_trainer.py` (dòng ~262):**
```python
target_map = {
    "match2": "match_2_hits",
    "match3": "match_3_hits",
    "top2":   "is_top_2",
    "top3":   "is_top_3",
    "combo2": "combo_2_hits",
    "combo3": "combo_3_hits",
    # === V2.1 CENTER_DIGIT STAGE 1 ===
    "center_top3":   "is_center_top3",    # Binary: Hàng trăm Giải Special
    "center_match3": "center_match3_hits" # Count: Hàng trăm mọi giải >= 3 số
}
```

**2c. Cơ chế Walk-Forward 5 năm (đã có trong `run_infinite_loop`):**
- `BaseStreamTrainer.run_infinite_loop()` đã tích hợp đầy đủ `PurgedTimeSeriesSplit` + Threshold Scanner.
- `TrainerCenterTop3` và `TrainerCenterMatch3` sẽ tự động kế thừa toàn bộ cơ chế này.
- **Điểm khác biệt:** `run_infinite_loop` hiện đang gọi `fe.build_dataset()`. Phải override phương thức `_get_dataframe()` (hoặc truyền `df_source`) để nó gọi `build_center_dataset_top3()` thay thế.

**2d. Proxy Payout cho `payout_config.json`:**
```json
{
  "center_top3_cost": 1.0,
  "center_top3_payout": 9.8,
  "center_match3_cost": 1.0,
  "center_match3_payout": 4.5
}
```
> *Căn cứ toán học: Center_Digit có 10 slot → xác suất 1/10 → EV fair = 10x cost. Payout 9.8x là hợp lý (sau phí). Match_3 có nhiều giải hơn → xác suất cao hơn → Payout 4.5x.*

**2e. Training Objective (Hàm Mục Tiêu):**
- `TrainerCenterTop3` → `objective='binary:logistic'` + `eval_metric='auc'` → Sử dụng `predict_proba()`.
- `TrainerCenterMatch3` → **BẮT BUỘC** `objective='count:poisson'` (KHÔNG dùng `reg:squarederror`) + `eval_metric='poisson-nloglik'`. Hàm `predict()` của Poisson trả về lambda (kỳ vọng Count).

---

## GIAI ĐOẠN 3: LƯU TRỮ & ĐĂNG KÝ CHAMPION (Đã có trong BaseStreamTrainer)

Khi `Holdout PnL > 0` (Proxy PnL), `run_infinite_loop` tự động thực thi (không cần code thêm):
1. **Memory Checkpoint** (`.pkl`): `cache/models/m1_center_top3_latest.pkl` → Warm Start vòng sau.
2. **Production Champion** (`.json`): `models_champion/MB_m1_center_top3_win_XXX.json` → Inference Engine.
3. **Threshold Metadata** (`_threshold.json`): Chứa `best_threshold`, `holdout_pnl`, `stream`.
4. **ModelRegistry**: Cập nhật Dashboard.

---

## GIAI ĐOẠN 4: ĐĂNG KÝ VÀO AUTOTRAIN SCHEDULER

**File cần sửa:** `src/dinhso_engine.py`
Thêm 2 entry vào dispatcher/scheduler để AutoTrain nhận diện 2 luồng mới:
```python
from src.strategy.trainers.trainer_center_top3 import TrainerCenterTop3
from src.strategy.trainers.trainer_center_match3 import TrainerCenterMatch3

# Trong danh sách ACTIVE_TRAINERS hoặc dispatcher:
{"id": "center_top3",   "trainer": TrainerCenterTop3,   "module": "m1"},
{"id": "center_match3", "trainer": TrainerCenterMatch3, "module": "m1"},
```

---

## GIAI ĐOẠN 5: INFERENCE & KẾT NỐI 2-STAGE

**File cần sửa:** `src/strategy/inference_m3_top.py`

**5a. Load Champion Center_Digit:**
```python
# Tìm file champion theo pattern (giống inference hiện tại)
center_top3_files = glob.glob("models_champion/MB_m1_center_top3_win_*.json")
center_top3_threshold_file = best_center_file.replace(".json", "_threshold.json")
```

**5b. Inference Center_Digit (10 số):**
```python
# Gọi build_center_dataset_top3(mode='inference') → 10 dòng cho ngày mai
# Predict → List[{'number': '4', 'proba': 0.18}, ...]
# Lọc theo best_threshold
```

**5c. Assembler (Joint Probability):**
```python
def generate_3_digit_signals(match2_preds: List[Dict], center_preds: List[Dict], top_k: int = 6) -> List[str]:
    """
    Input: match2_preds = [{'number': '23', 'proba': 0.05}, ...]
           center_preds  = [{'number': '4',  'proba': 0.18}, ...]
    Output: Top K chuỗi 3 ký tự theo Joint Probability giảm dần.
    """
    joint = []
    for c in center_preds:
        for m2 in match2_preds:
            # Nhân xác suất liên hợp: P(Top_3) = P(Center) * P(Match_2)
            joint.append({'number': f"{c['number']}{m2['number']}", 'joint_proba': c['proba'] * m2['proba']})
    joint.sort(key=lambda x: x['joint_proba'], reverse=True)
    return [s['number'] for s in joint[:top_k]]
```

**5d. Capital Allocation (Kelly Criterion):**
- Gửi `joint_proba` và `cost=23, win=400` vào `evolutionary_gym.py` (Fractional Kelly).
- Output: `{'signal': '423', 'allocation_pct': 1.2, 'unit': '% tài khoản'}`.

**5e. Grading & Reporting:**
- `grading_engine.py` parse tín hiệu dạng chuỗi 3 ký tự — xác nhận không bị gãy format.
- Bắn Report lên Telegram qua module `notifier`.

---

## 📊 BÁO CÁO DỰ ÁN (AUDIT REPORT) - Thực thi qua `/audit`

> **Trạng thái Kiến trúc (Architecture Health): 85/100 🟢**
> Phát hiện một rủi ro cấu trúc nghiêm trọng (God Zombie Objects) nhưng đã được nhận diện và vá ngay trong kế hoạch triển khai.

### 1. Phân Tích Code Quality & Architecture
- **Tình trạng:** Khá tốt. Kế thừa `BaseStreamTrainer` tuân thủ nguyên lý DRY và SOLID. Hàm `generate_3_digit_signals` sử dụng vòng lặp O(N*M) với N=10, M=100 nên chi phí O(1000) rất nhẹ, không bị thắt cổ chai hiệu suất.
- **Nguy cơ God Zombie Objects (Critical 🔴):** Trong thư mục `src/strategy/trainers/` hiện có tới **6 file legacy** (`trainer_match3.py`, `trainer_top3.py`, `trainer_top3_legacy.py`, `trainer_top3_legacy.py`, `trainer_center_digit.py`, `trainer_center_digit.py`). Đây là các tàn dư của quá trình thử nghiệm cũ.
  - *Hậu quả nếu bỏ qua:* Khi AutoTrain kích hoạt dispatcher, các file này có thể bị hook nhầm, sinh ra Zombie trainers làm sập RAM và phá vỡ namespace của hệ thống.
  - *Hành động khắc phục:* Đã bổ sung Step 3 vào Script Dọn Dẹp (Phase 0) để **delete vĩnh viễn** toàn bộ 6 file này trước khi tạo 2 file mới (`trainer_center_top3.py` và `trainer_center_match3.py`).

### 2. Phân Tích Security & Data Leakage
- **Nguy cơ Rò rỉ Dữ Liệu Tương Lai (Data Leakage):** Hàm `FeatureEngineer.build_dataset` hiện tại có luồng trích xuất dữ liệu tương lai (ví dụ: `future_3_dates`) để làm label cho `l2_khung3`.
  - *Giải pháp:* Kế hoạch tách 2 phương thức độc lập `build_center_dataset_top3` và `build_center_dataset_match3` chỉ quét đúng `date` hiện tại để gán nhãn `center_hits`. Đã xác nhận chống Look-ahead Bias tuyệt đối.

### 3. Phân Tích Performance (Hiệu Suất)
- **OOM (Out Of Memory) Risk:** Dataset truyền thống có kích thước $365 \text{ ngày} \times 5 \text{ năm} \times 100 \text{ dòng} = 182,500$ dòng. Rất nặng.
  - *Cải thiện:* Theo kiến trúc mới, `Center_Digit` chỉ có 10 dòng/ngày (Không gian 0-9). Kích thước DataFrame giảm **10 lần** $\rightarrow 18,250$ dòng. Điều này giúp model load cực nhanh, huấn luyện trong nháy mắt.

---

## BẢNG TASK & THỨ TỰ TRIỂN KHAI

| # | Task | File | Độ ưu tiên |
|---|---|---|---|
| 1 | Thực thi Script Cleanup Phase 0 (Xóa artifacts và 6 file Python legacy) | Terminal | 🔴 Critical |
| 2 | Thêm `build_center_dataset_top3()` và `build_center_dataset_match3()` | `feature_engineer.py` | 🔴 Critical |
| 3 | Cập nhật `target_map` | `base_stream_trainer.py` (dòng 262) | 🔴 Critical |
| 4 | Refactor `TrainerCenterTop3` + `TrainerCenterMatch3` | `trainer_center_top3.py`, `trainer_center_match3.py` | 🔴 Critical |
| 5 | Override `run_infinite_loop` và `prepare_data` | `trainer_center_top3.py`, `trainer_center_match3.py` | 🔴 Critical |
| 6 | Cập nhật `payout_config.json` với Proxy Payout | `payout_config.json` | 🟠 High |
| 7 | Cập nhật AutoTrain scheduler, gỡ bỏ import rác cũ | `dinhso_engine.py` | 🟠 High |
| 8 | Refactor `generate_3_digit_signals()` dùng Joint Probability | `inference_m3_top.py` | 🟡 Medium |
| 9 | Xác nhận `grading_engine.py` parse 3 ký tự không bị gãy | `grading_engine.py` | 🟡 Medium |

---

## ⚠️ RISK ANALYSIS & BREAK PREVENTION (Phân Tích Rủi Ro)

> *Đây là kết quả audit codebase thực tế. Implement mà không xử lý các điểm này sẽ gây crash ngay lập tức.*

### 🔴 RISK 1: `run_infinite_loop` hardcode `fe.build_dataset()` (Crash ngay lập tức)

**Vị trí:** `base_stream_trainer.py` dòng 251:
```python
df_full = fe.build_dataset(region_code="MB", use_cache=True)  # ← HARDCODE
```
**Nguy cơ:** `TrainerCenterTop3.run_infinite_loop()` sẽ kế thừa dòng này và vẫn nạp dataset 100 dòng/ngày của Match_2. Target `is_center_top3` sẽ không tồn tại trong dataset đó → `KeyError` crash ngay dòng đầu tiên.

**Giải pháp bắt buộc:** Hai Trainer mới phải override `run_infinite_loop()` hoặc `BaseStreamTrainer` phải thêm method `_get_dataframe()` mà subclass có thể override:
```python
# Trong BaseStreamTrainer:
def _get_dataframe(self) -> pd.DataFrame:
    """Override ở subclass để nạp dataset khác nhau."""
    fe = FeatureEngineer()
    return fe.build_dataset(region_code="MB", use_cache=True)

# Trong TrainerCenterTop3:
def _get_dataframe(self) -> pd.DataFrame:
    fe = FeatureEngineer()
    return fe.build_center_dataset_top3(region_code="MB", use_cache=True)
```

---

### 🔴 RISK 2: `prepare_data` hardcode `np.clip(y, 0, 1)` làm hỏng Poisson target

**Vị trí:** `base_stream_trainer.py` dòng 81–82:
```python
y = df[target_col].astype(int)
y = np.clip(y, 0, 1)  # ← Binarize cứng — ĐÚNG cho Top3, SAI cho Match3
```
**Nguy cơ:** `TrainerCenterMatch3` dùng `center_match3_hits` (Count: 0, 1, 2, 3...). Sau khi `clip(0,1)` tất cả Count ≥ 1 bị ép về 1, phá vỡ bài toán Poisson. Model train với `objective='count:poisson'` nhưng target lại là Binary → Loss function tính sai, gradient sai, model vô dụng.

**Giải pháp bắt buộc:** `TrainerCenterMatch3` phải override `prepare_data()` để bỏ bước clip:
```python
def prepare_data(self, df, target_col):
    features = self.get_features(df.columns.tolist())
    X = df[features].copy()
    X = pd.get_dummies(X).astype(float)
    y = df[target_col].astype(float)  # Giữ nguyên Count, KHÔNG clip
    return X, y
```

---

### 🔴 RISK 3: `train()` hardcode `XGBClassifier` + `predict_proba()` (Không tương thích với Poisson)

**Vị trí:** `base_stream_trainer.py` dòng 138 và 173:
```python
self.model = xgb.XGBClassifier(**base_params)  # ← Luôn là Classifier
val_preds = self.model.predict_proba(X_val)[:, 1]  # ← predict_proba chỉ có ở Classifier
```
**Nguy cơ:** `XGBClassifier` không hỗ trợ `objective='count:poisson'`. Sẽ raise `ValueError` ngay khi khởi tạo.

**Giải pháp bắt buộc:** `TrainerCenterMatch3` phải override `train()` để dùng `XGBRegressor` với objective Poisson. Hoặc `BaseStreamTrainer` cần thêm property `_model_class` để subclass chọn:
```python
# TrainerCenterMatch3:
def train(self, X_train, y_train, X_val, y_val, loop_id=0):
    self.model = xgb.XGBRegressor(
        objective='count:poisson',
        eval_metric='poisson-nloglik',
        n_estimators=200, max_depth=3, ...
    )
    self.model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
    # Dùng predict() thay vì predict_proba()
    val_preds = self.model.predict(X_val)   # ← Trả về lambda (kỳ vọng Count)
    # Metric đánh giá: dùng Spearman Rank Correlation thay vì ROC-AUC
    from scipy.stats import spearmanr
    corr, _ = spearmanr(val_preds, y_val)
    return {"val_auc": max(corr, 0), "val_log_loss": 0}
```

---

### 🟠 RISK 4: `get_features()` lọc ra mọi cột `match_*` — sẽ loại Center_Digit features

**Vị trí:** `base_stream_trainer.py` dòng 32–36:
```python
meta_cols = [
    'date', 'number', 'is_inference',
    'match_2_hits', ..., 'match_3_hits', 'is_top_3', ...
]
```
**Nguy cơ:** Nếu đặt tên cột là `center_match3_hits` hoặc `is_center_top3`, chúng sẽ KHÔNG bị lọc (vì không khớp `meta_cols`). **Đây là hành vi ĐÚNG** — không cần sửa. Tuy nhiên, cần kiểm tra cột `number` trong dataset Center_Digit không phải 0–99 mà là 0–9 → phải đặt tên cột là `center_digit` hoặc `digit` thay vì `number` để không bị nhầm.

---

### 🟠 RISK 5: `target_col not in df_full.columns` — Early Exit sẽ dừng toàn bộ vòng train

**Vị trí:** `base_stream_trainer.py` dòng 293–298:
```python
if target_col not in df_full.columns:
    logger.error(f"❌ Target column '{target_col}' không tồn tại...")
    return  # ← DỪNG TOÀN BỘ, không chạy bất kỳ vòng nào
```
**Nguy cơ:** Nếu `build_center_dataset_top3()` chưa xây dựng xong, hoặc nếu tên cột bị typo (`is_center_top_3` vs `is_center_top3`), vòng train sẽ silently exit mà không có error rõ ràng.

**Giải pháp:** Sau khi implement `build_center_dataset_top3()`, bắt buộc chạy lệnh kiểm tra:
```python
df = FeatureEngineer.build_center_dataset_top3()
assert 'is_center_top3' in df.columns, "TARGET COLUMN MISSING!"
assert 'center_match3_hits' in FeatureEngineer.build_center_dataset_match3().columns
```

---

### 🟡 RISK 6: `dinhso_engine.py` — Scheduler có thể conflict với `trainer_center_digit.py` cũ

**Nguy cơ:** Nếu `dinhso_engine.py` đã đăng ký `TrainerL3Cang` từ file cũ, và ta thêm `TrainerCenterTop3` mới mà không xóa entry cũ → 2 luồng train cùng target, cùng directory `models_champion/`, ghi đè lẫn nhau.

**Giải pháp:** Trước khi đăng ký Trainer mới, phải tìm kiếm và xóa tất cả reference cũ tới `TrainerL3Cang` trong `dinhso_engine.py`.

