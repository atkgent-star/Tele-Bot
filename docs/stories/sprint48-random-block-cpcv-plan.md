# 🏛️ SPRINT 48 MASTER BLUEPRINT: 10-YEAR PURGED RANDOM BLOCK (CPCV) ARCHITECTURE
## HỘI ĐỒNG ML, AI & DATA SCIENCE — BẢN ĐẶC TẢ HOÀN THIỆN ĐẦY ĐỦ (VERSION 2.1 - EXHAUSTIVE SPECIFICATION)

> **Metadata:**
> - **Tên Dự Án / Sprint:** Sprint 48 — 10-Year Combinatorial Purged Cross-Validation (CPCV) & Two-Tier Outer Gate Architecture.
> - **Hội Đồng Chuyên Gia:**
>   - 🧠 **Chief Quantitative ML Scientist**: Thiết kế thuật toán CPCV, toán học phân phối nhóm (Contiguous Grouping) và lý thuyết Alpha bất biến (Invariant Alpha).
>   - 🏗️ **Principal AI Systems Architect**: Thiết kế cấu trúc Interface, luồng dữ liệu (Data Pipeline), cơ chế an toàn Warm-Start và tính bất biến.
>   - 📊 **Lead Data & Feature Engineer**: Phân vùng `partition_manifest.json` (122 blocks = 116 Active + 6 Vault) và kiểm soát Purged Boundary Overhead < 10%.
>   - 🛡️ **Senior QA & Anti-Leakage Specialist**: Ma trận Two-Tier Gate đầy đủ (PnL + MaxDD + MaxStreak), kiểm định 0% rò rỉ và nghiệm thu 6 tầng QA Pro.
> - **Ngày phê duyệt:** 2026-08-15 | **Trạng thái:** FINAL APPROVED — ĐỦ CƠ SỞ TRIỂN KHAI 100%.

---

## 📑 MỤC LỤC
1. [Executive Summary & Verdict Hội Đồng](#1-executive-summary--verdict-hội-đồng)
2. [Phân Tích Thực Trạng & 3 Điểm Đau Cốt Tử (Pain Points)](#2-phân-tích-thực-trạng--3-điểm-đau-cốt-tử-pain-points)
3. [Kiến Trúc Đột Phá: CPCV Theo Nhóm Lớn (Contiguous Group Partitioning)](#3-kiến-trúc-đột-phá-cpcv-theo-nhóm-lớn)
4. [Nguyên Tắc Chống Rò Rỉ & Kiểm Soát Purge Overhead < 10%](#4-nguyên-tắc-chống-rò-rỉ--kiểm-soát-purge-overhead)
5. [Đặc Tả Chi Tiết 6 Tasks Triển Khai (Kèm Code Chuẩn 100% Không Code Lung Tung)](#5-đặc-tả-chi-tiết-6-tasks-triển-khai)
6. [Ma Trận Kiểm Định & Tiêu Chuẩn Nghiệm Thu (Acceptance Criteria & DoD)](#6-ma-trận-kiểm-định--tiêu-chuẩn-nghiệm-thu)
7. [Ma Trận Ảnh Hưởng & Kế Hoạch Tích Hợp Full-Stack 8 Phân Lớp](#7-ma-trận-ảnh-hưởng--kế-hoạch-tích-hợp-full-stack)

---

## 1. EXECUTIVE SUMMARY & VERDICT HỘI ĐỒNG

Sau khi tiến hành kiểm định điều tra chuyên sâu 5 Shards Kaggle của đợt Cloud Train vừa qua (13,800+ trials trong 40 Optuna DBs), Hội đồng đã xác nhận:
* Cơ sở dữ liệu `dinhso.db` đang lưu trữ một kho báu định lượng: **3,666 ngày dữ liệu (10.2 năm liên tục từ 01/06/2016 đến 15/08/2026)**.
* Tuy nhiên, hệ thống lại đang chia dữ liệu huấn luyện theo mô hình **Sequential Expanding Window (WFO Tuần Tự Cũ)**.
* Điều này làm sai lệch tinh thần tài liệu thiết kế kiến trúc gốc (`evolution-engine-design.md` Mục 3.6 và `checklist.md` Task 19.1 & 19.7) — vốn yêu cầu mô hình phải được tôi luyện bằng **Random Block Subsampling trải dài khắp 10 năm**.

**Bảng Tổng Hợp 5 Điểm Vá Cốt Tử Được Đồng Bộ 100%:**

| # | Vấn Đề Phát Hiện | Mức Độ | Giải Pháp Đã Khóa Cứng Trong Blueprint |
|---|---|:---:|---|
| **1** | Chia block-level mịn 30 ngày $\implies$ bùng nổ ~57 điểm giáp ranh $\implies$ purge ăn mất 20%+ dữ liệu | **Blocking** | **Contiguous Grouping (`GROUP_SIZE_BLOCKS = 10`)** $\implies$ giảm xuống 5-6 điểm giáp ranh, Purge overhead $< 8\%$. |
| **2** | Two-Tier Outer Gate chỉ check `max_dd`, bỏ sót `max_lose_streak` từ Sprint 42/43 | **Blocking** | **Two-Tier Gate Đầy Đủ**: Check CẢ PnL, MaxDD VÀ MaxLoseStreak ở cả Tier 1 (10Y Val) và Tier 2 (Vault 6M với `VAULT_STRICTNESS = 0.80`). |
| **3** | Warm-start xung đột với Fit-on-Train Encoder Isolation giữa các Fold | **Quan Trọng** | **Bộ Ngắt `is_warm_start_safe()`**: So sánh snapshot `encode_maps`, vô hiệu hóa warm-start nếu mapping không khớp. |
| **4** | $P_{abs}$ / CIO Advisor cũ bị stale sau khi retrain CPCV | **Quan Trọng** | **Script `verify_post_cpcv_retrain.py`**: Bắt buộc chạy lại `CIOConfidenceAdvisor.run_full_advisory()` sau khi retrain CPCV. |
| **5** | Phân bổ ngẫu nhiên 5 fold độc lập có thể bỏ rơi một số block | **Cải Thiện** | **Hàm `validate_block_coverage_balance()`**: Xác nhận 0% block bị bỏ rơi hoàn toàn (>5%) qua 5 folds. Hằng số `CPCV_SPLIT_SEED = 4208`. |

---

## 2. PHÂN TÍCH THỰC TRẠNG & 3 ĐIỂM ĐAU CỐT TỬ (PAIN POINTS)

```
THỰC TRẠNG CƠ CHẾ WFO TUẦN TỰ HIỆN TẠI (SEQUENTIAL EXPANDING):
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ Fold 1: Train [2016-2018] ──► Val [2018-2019] (MÙ HOÀN TOÀN 2020-2026, 8 NĂM CŨ KỸ)   │
│ Fold 2: Train [2016-2020] ──► Val [2020-2021] (CHỈ BIẾT DỮ LIỆU CŨ, KHÔNG CÓ HIỆN ĐẠI)│
│ Fold 3: Train [2016-2021] ──► Val [2022-2023]                                         │
│ Fold 4: Train [2016-2023] ──► Val [2023-2024]                                         │
│ Fold 5: Train [2016-2025] ──► Val [2025-2026] (9 NĂM DỮ LIỆU CŨ ĐÈ BẸP NĂM GẦN NHẤT)  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 🔴 PAIN POINT 1: Mù Phân Phối Hiện Đại (Regime Drift & Era Blindness)
* **Thực trạng:** Ở Fold 1 và 2, mô hình chỉ học dữ liệu 2016–2020.
* **Hậu quả:** Quy luật số học và cơ cấu giải thưởng 8–10 năm trước khác xa thời kỳ 2024–2026 $\to$ Gene đạt điểm rất cao trên năm 2017 nhưng thua lỗ nặng khi áp dụng vào dữ liệu thực chiến năm 2026.

### 🔴 PAIN POINT 2: Pha Loãng Tín Hiệu Ở Các Fold Gần Nhất (Information Dilution)
* **Thực trạng:** Ở Fold 5, tập Train kéo dài 9 năm (2016–2025).
* **Hậu quả:** Tín hiệu đặc trưng của năm gần nhất chỉ chiếm $< 10\%$ tổng số dòng dữ liệu. 9 năm quá khứ đã lấn át tín hiệu mới, khiến mô hình chậm phản ứng với sự thay đổi của phân phối hiện tại.

### 🔴 PAIN POINT 3: Không Học Được Alpha Bất Biến (Overfitting to Specific Epochs)
* **Thực trạng:** Mỗi Fold trong WFO tuần tự chỉ kiểm tra mô hình trên 1 năm cục bộ.
* **Hậu quả:** Gene ăn may ở 1 năm cũ sẽ sập ở các năm khác. Tại vòng sát hạch cuối cùng (**Outer Gate** trên toàn bộ lịch sử), 100% Gene bị loại vì $PnL_{OOS} \le 0$.

---

## 3. KIẾN TRÚC ĐỘT PHÁ: CPCV THEO NHÓM LỚN (CONTIGUOUS GROUPING)

### ⚠️ Phát Hiện Toán Học Quan Trọng:
Nếu chia Bernoulli 50/50 ở cấp độ từng Block 30 ngày đơn lẻ:
* Với 116 blocks $\implies \mathbb{E}[\text{số điểm giáp ranh}] = 115 \times 0.5 = 57.5$ điểm giáp ranh!
* Mỗi điểm giáp ranh purge 7 ngày cả 2 phía $\implies$ **Thiệt hại gộp lên đến $20\% - 23\%$ dữ liệu**, làm méo mó kích thước tập Validation!

### 💡 Giải Pháp Chuẩn López de Prado: Phân Bổ Theo Nhóm Lớn (`GROUP_SIZE_BLOCKS = 10`)
Gom các block 30 ngày liên tiếp thành các **Nhóm Lớn (~300 ngày/nhóm)** trước khi bốc ngẫu nhiên 50/50:
* Với 116 blocks Active Pool $\implies$ Có **~11-12 nhóm lớn**.
* Số điểm giáp ranh giảm từ ~57 xuống **chỉ còn ~5-6 điểm giáp ranh**!
* **Purge Overhead giảm 5 lần (xuống dưới 5-8%)**, trong khi mỗi Fold vẫn rải đều khắp 10 năm!

```
TỔNG THỂ 10.2 NĂM DỮ LIỆU (3.666 NGÀY: 01/06/2016 ──► 15/08/2026 = 122 BLOCKS)
  │
  ├── 🏛️ THE VAULT HOLDOUT (6 Blocks cuối = 180 ngày: 15/02/2026 ──► 15/08/2026)
  │    └── Khóa cứng 100% làm bài kiểm tra Tử Huyệt (Outer Gate Tier-2).
  │
  └── 🔄 ACTIVE POOL (116 Blocks đầu = 3.486 ngày: 01/06/2016 ──► 14/02/2026)
       └── Gom thành 12 Nhóm Lớn (mỗi nhóm ~10 blocks = 300 ngày).
            │
            ├── Với mỗi Fold k ∈ [1..5]:
            │    ├── Bốc ngẫu nhiên 6 Nhóm (50%) làm TẬP TRAIN (Rải đều 10 năm).
            │    └── Lấy 6 Nhóm còn lại (50%) làm TẬP VALIDATION (Rải đều 10 năm).
            │
            └── ✂️ PURGED BOUNDARY SHIELD (Vùng Đệm 7 Ngày):
                 └── Cắt bỏ 7 ngày ranh giới giữa 2 nhóm tiếp giáp khác loại. Purge Overhead < 8%!
```

---

## 4. NGUYÊN TẮC CHỐNG RÒ RỈ & KIỂM SOÁT PURGE OVERHEAD

| Nguyên Tắc Bảo Vệ | Mô Tả Kỹ Thuật | Mục Tiêu Bảo Vệ |
|:---:|---|---|
| **1. Contiguous Grouping** | Gom 10 blocks (300 ngày) thành 1 nhóm, bốc 50/50 ở cấp độ nhóm. | Giảm số điểm giáp ranh, khống chế **Purge Overhead < 10%**. |
| **2. Purged Boundary 7 Ngày** | Cắt bỏ 7 ngày ở ranh giới giữa các nhóm Train và Val liền kề. | Ngắt quãng 100% các feature trượt (`trending_3d`, `frequency_7d`). |
| **3. Fit-on-Train Only** | `encode_maps` chỉ được fit trên Train Blocks của từng Fold. | Chống Target Leakage và Look-ahead Leakage qua bộ mã hóa. |
| **4. Safe Warm-Start Guard** | Hàm `is_warm_start_safe()` vô hiệu hóa warm-start nếu `encode_maps` không khớp. | Ngăn ngừa việc làm hỏng ngữ nghĩa đặc trưng categorical (Corrupt Feature Semantics). |
| **5. Two-Tier Strict Outer Gate** | Sát hạch đầy đủ `pnl > 0`, `max_dd <= limit`, `max_streak <= limit` ở cả 2 Tier. | Chặn 100% mô hình overfit quá khứ hoặc có rủi ro chuỗi thua kéo dài. |

---

## 5. ĐẶC TẢ CHI TIẾT 6 TASKS TRIỂN KHAI

---

### 📦 PHASE 0: SAO LƯU AN TOÀN TRƯỚC KHI CODE (ĐÃ HOÀN TẤT)
Tất cả 5 file master lõi đã được sao lưu nguyên trạng tại `.abi_cache/tmp/backup_sprint48/`:
* `src/strategy/wfo_splitter.py` $\to$ `.abi_cache/tmp/backup_sprint48/wfo_splitter.py.bak`
* `src/strategy/trainers/base_stream_trainer.py` $\to$ `.abi_cache/tmp/backup_sprint48/base_stream_trainer.py.bak`
* `src/data/partition_manifest.json` $\to$ `.abi_cache/tmp/backup_sprint48/partition_manifest.json.bak`
* `src/data/partition_loader.py` $\to$ `.abi_cache/tmp/backup_sprint48/partition_loader.py.bak`
* `src/strategy/random_split_validator.py` $\to$ `.abi_cache/tmp/backup_sprint48/random_split_validator.py.bak`

---

### 🧱 TASK S48-1: Nâng Cấp Manifest Phân Vùng 10 Năm (`src/data/partition_loader.py`)

#### 🛠️ Chi Tiết Triển Khai:
1. File chỉnh sửa: [`src/data/partition_loader.py`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py), [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json).
2. Mở rộng dải thời gian: `2016-06-01` đến `2026-08-15` (**122 blocks 30 ngày**).
3. Làm rõ cấu trúc phân vùng trong metadata JSON:
   - **Tổng 122 blocks = 116 blocks Active Pool + 6 blocks Vault Holdout (180 ngày ÷ 30 = 6 blocks)**.
   - Metadata đính kèm: `block_size_days: 30`, `purge_days: 7`, `vault_days: 180`, `group_size_blocks: 10`, `total_blocks: 122`.
4. Logic cập nhật trong `generate_manifest()`:
   ```python
   def generate_manifest(
       start_date="2016-06-01",
       end_date="2026-08-15",
       block_size_days=30,
       vault_days=180,
       purge_days=7,
       group_size_blocks=10,
       output_path=MANIFEST_PATH
   ):
       # Tạo danh sách toàn bộ 122 blocks
       # 6 blocks cuối (180 ngày) -> gán nhãn vault_holdout_blocks
       # 116 blocks đầu -> active_blocks
       # Ghi manifest JSON chuẩn
   ```

#### 🧪 Unit Test: [`tests/unit/test_partition_manifest_10y.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_partition_manifest_10y.py)
* Assertions:
  - `manifest["total_blocks"] == 122` (116 active + 6 vault).
  - `vault_holdout_blocks` bao phủ chính xác 180 ngày gần nhất (`2026-02-15` $\to$ `2026-08-15`).
  - Không có ngày nào giao thoa giữa Active Pool và Vault Holdout.

---

### 🧩 TASK S48-2: Xây Dựng `CombinatorialPurgedBlockSplitter` (`src/strategy/cpcv_block_splitter.py`)

#### 🛠️ Chi Tiết Triển Khai:
1. File tạo mới: [`src/strategy/cpcv_block_splitter.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cpcv_block_splitter.py).
2. Hằng số chuẩn và Data Class:
   ```python
   GROUP_SIZE_BLOCKS = 10
   CPCV_SPLIT_SEED = 4208

   @dataclass
   class BlockFold:
       fold_id: int
       train_indices: np.ndarray      # Index các dòng thuộc 50% Train Blocks
       val_indices: np.ndarray        # Index các dòng thuộc 50% Val Blocks (đã cắt Purged Gap)
       train_dates: List[str]
       val_dates: List[str]
       vault_indices: np.ndarray      # Index các dòng thuộc Vault Holdout 180 ngày
       vault_dates: List[str]
       train_block_ids: List[int]
       val_block_ids: List[int]
       n_train_blocks: int
       n_val_blocks: int
       purge_days: int = 7
   ```
3. Thuật toán phân bổ Contiguous Grouping:
   ```python
   def build_contiguous_groups(all_blocks: list, group_size: int = GROUP_SIZE_BLOCKS) -> list:
       """Gom các block 30 ngày liên tiếp thành nhóm lớn trước khi bốc ngẫu nhiên."""
       groups = []
       for i in range(0, len(all_blocks), group_size):
           groups.append(all_blocks[i:i + group_size])
       return groups

   def assign_groups_to_train_val(groups: list, seed: int) -> tuple:
       """Bốc 50/50 ở cấp độ Nhóm Lớn."""
       rng = np.random.default_rng(seed)
       shuffled = rng.permutation(len(groups))
       n_train = len(groups) // 2
       train_groups = [groups[i] for i in shuffled[:n_train]]
       val_groups = [groups[i] for i in shuffled[n_train:]]
       return train_groups, val_groups
   ```
4. Hàm kiểm tra cân bằng phân bổ `validate_block_coverage_balance()`:
   ```python
   def validate_block_coverage_balance(all_folds: list, all_blocks: list) -> dict:
       train_app = {b: 0 for b in range(len(all_blocks))}
       val_app = {b: 0 for b in range(len(all_blocks))}
       for fold in all_folds:
           for b in fold.train_block_ids: train_app[b] += 1
           for b in fold.val_block_ids: val_app[b] += 1
       never_trained = [b for b, cnt in train_app.items() if cnt == 0]
       never_val = [b for b, cnt in val_app.items() if cnt == 0]
       return {"never_trained": never_trained, "never_validated": never_val}
   ```

#### 🧪 Unit Test: [`tests/unit/test_cpcv_block_splitter.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_cpcv_block_splitter.py)
```python
def test_purge_overhead_within_acceptable_range():
    splitter = CombinatorialPurgedBlockSplitter(n_folds=5)
    for fold in splitter.split(df_10y_mock):
        total_purged = (fold.n_train_blocks + fold.n_val_blocks) * 30 - len(fold.train_indices) - len(fold.val_indices)
        purge_pct = total_purged / ((fold.n_train_blocks + fold.n_val_blocks) * 30)
        assert purge_pct < 0.10, f"Fold {fold.fold_id}: purge overhead {purge_pct:.1%} vượt 10%!"
```

---

### ⚡ TASK S48-3: Tích Hợp CPCV & Two-Tier Outer Gate Đầy Đủ Vào `BaseStreamTrainer`

#### 🛠️ Chi Tiết Triển Khai:
1. File chỉnh sửa: [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py).
2. Tích hợp `CombinatorialPurgedBlockSplitter` thay thế `WFOSplitter`.
3. Triển khai **Two-Tier Outer Gate Đầy Đủ** (Check CẢ Drawdown LẪN Max Lose Streak):
   ```python
   # Tier 1: Sát hạch trên 50% Validation Blocks 10 năm
   gate_eval_10y = self._evaluate_gene_on_daily_results(cand["daily_results_eval"], gene, win_payout, cost)
   pnl_10y      = gate_eval_10y["kelly_pnl"]
   max_dd_10y   = gate_eval_10y["max_dd"]
   streak_10y   = gate_eval_10y["max_lose_streak"]

   # Tier 2: Sát hạch trên The Vault Holdout 180 ngày gần nhất (nghiêm ngặt hơn 20%)
   VAULT_STRICTNESS_FACTOR = 0.80
   dd_limit     = gene.get("max_dd_limit", 0.50)
   streak_limit = gene.get("max_l_streak_limit", 30)
   vault_dd_limit     = dd_limit * VAULT_STRICTNESS_FACTOR
   vault_streak_limit = int(streak_limit * VAULT_STRICTNESS_FACTOR)

   vault_eval   = self._evaluate_gene_on_daily_results(cand["vault_results_eval"], gene, win_payout, cost)
   pnl_vault    = vault_eval["kelly_pnl"]
   max_dd_vault = vault_eval["max_dd"]
   streak_vault = vault_eval["max_lose_streak"]

   if (
       pnl_10y > 0 and pnl_vault > 0
       and max_dd_10y <= dd_limit
       and streak_10y <= streak_limit
       and max_dd_vault <= vault_dd_limit
       and streak_vault <= vault_streak_limit
   ):
       # PROMOTED TO CHAMPION!
       pass
   else:
       fail_reasons = []
       if pnl_10y <= 0: fail_reasons.append("pnl_10y<=0")
       if pnl_vault <= 0: fail_reasons.append("pnl_vault<=0")
       if max_dd_10y > dd_limit: fail_reasons.append(f"dd_10y({max_dd_10y:.1%})>limit({dd_limit:.1%})")
       if streak_10y > streak_limit: fail_reasons.append(f"streak_10y({streak_10y})>limit({streak_limit})")
       if max_dd_vault > vault_dd_limit: fail_reasons.append(f"dd_vault({max_dd_vault:.1%})>vault_limit({vault_dd_limit:.1%})")
       if streak_vault > vault_streak_limit: fail_reasons.append(f"streak_vault({streak_vault})>vault_limit({vault_streak_limit})")
       logger.error(f"[TWO-TIER GATE FAILED] {fail_reasons}")
       # Ghi nhận Cemetery như Sprint 42/43
   ```
4. Bảo toàn nguyên vẹn cơ chế $P_{abs}$ Confidence Gate (Sprint 47).

#### 🧪 Unit Test: [`tests/unit/test_cpcv_base_trainer.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_cpcv_base_trainer.py)
* Assertions:
  - Outer Gate loại bỏ các Gene có `streak_vault > vault_streak_limit` hoặc `pnl_vault <= 0`.
  - Xuất file artifact `_threshold.json` đầy đủ metadata CPCV và $P_{abs}$.

---

### 🔒 TASK S48-4: Cách Ly Bộ Mã Hóa & Kiểm Soát An Toàn Warm-Start

#### 🛠️ Chi Tiết Triển Khai:
1. File chỉnh sửa: [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py).
2. Xây dựng hàm kiểm tra an toàn Warm-Start:
   ```python
   def is_warm_start_safe(existing_model, current_encode_maps: dict) -> bool:
       checkpoint_meta_path = "cache/models/.last_encode_maps_snapshot.json"
       if not os.path.exists(checkpoint_meta_path):
           return False
       try:
           with open(checkpoint_meta_path, "r", encoding="utf-8") as f:
               old_maps = json.load(f)
           return old_maps == current_encode_maps
       except Exception:
           return False
   ```
3. Trong hàm `train()`, nếu `is_warm_start_safe()` trả về `False` $\to$ Vô hiệu hóa warm-start, huấn luyện độc lập từ đầu để bảo vệ ngữ nghĩa đặc trưng categorical.

#### 🧪 Unit Test: [`tests/unit/test_encoder_isolation.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_encoder_isolation.py)
* Assertions:
  - Khi `encode_maps` khác nhau $\to$ `is_warm_start_safe()` trả về `False`.
  - Giá trị mới lạ ở tập Val được ánh xạ thành `-1`, không làm thay đổi mapping gốc.

---

### 🚀 TASK S48-5: Retrain Xác Thực $P_{abs}$ & Vượt Cổng 6 Tầng QA Pro

#### 🛠️ Chi Tiết Triển Khai:
1. File chỉnh sửa: [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py), `src/scripts/verify_post_cpcv_retrain.py` *(Mới)*.
2. Xây dựng script kiểm định sau khi retrain:
   ```python
   # src/scripts/verify_post_cpcv_retrain.py
   CPCV_DEPLOY_TIMESTAMP = "2026-08-16T00:00:00"

   def verify_p_abs_recomputed_post_cpcv():
       errors = []
       for f in glob.glob("cache/cio_confidence_thresholds.json"):
           data = json.loads(Path(f).read_text(encoding="utf-8"))
           for stream, info in data.items():
               computed_at = info.get("computed_at", "")
               if computed_at < CPCV_DEPLOY_TIMESTAMP:
                   errors.append(f"{stream}: P_abs tính lúc {computed_at} (Cũ). Cần chạy lại CIOConfidenceAdvisor.")
       return errors
   ```
3. Kích hoạt `CIOConfidenceAdvisor.run_full_advisory()` sau khi retrain xong.
4. Chạy toàn bộ Test Suite và cập nhật báo cáo tại [`.forgewright/qa-engineer/qa-report.md`](file:///e:/GrowMindset/Dinh%20so/.forgewright/qa-engineer/qa-report.md).

---

### 🎨 TASK S48-6: Đồng Bộ & Nâng Cấp Giao Diện Frontend (Frontend UI Alignment)

#### 🛠️ Chi Tiết Triển Khai:
1. File chỉnh sửa: [`src/frontend_app/src/components/Leaderboard.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/Leaderboard.jsx), [`src/frontend_app/src/components/AutoTrainManager.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/AutoTrainManager.jsx).
2. `Leaderboard.jsx`: Hiển thị huy hiệu tím **"CPCV 10Y"** và bổ sung chỉ số `Vault 6M (2026) PnL` trong modal chi tiết.
3. `AutoTrainManager.jsx`: Hiển thị log SSE nhóm `[CPCV Fold k: 6 Train Groups / 6 Val Groups]` và tag Outer Gate 2 Tầng.
4. Kiểm tra bản build production Vite (`npm run build`) đạt exit code 0.

---

## 6. MA TRẬN KIỂM ĐỊNH & TIÊU CHUẨN NGHIỆM THU (ACCEPTANCE CRITERIA & DOD)

```
[CHECKLIST ĐIỀU KIỆN TIÊN QUYẾT (DEFINITION OF DONE)]:
□ CombinatorialPurgedBlockSplitter phân bổ theo NHÓM (GROUP_SIZE_BLOCKS = 10).
□ test_purge_overhead_within_acceptable_range() PASS, Purge Overhead < 10%.
□ Two-Tier Outer Gate kiểm tra CẢ max_dd LẪN max_lose_streak ở CẢ Tier-1 và Tier-2.
□ The Vault (Tier-2) áp dụng ngưỡng nghiêm ngặt hơn 20% (VAULT_STRICTNESS_FACTOR = 0.80).
□ is_warm_start_safe() tự động vô hiệu hóa warm-start khi encode_maps không khớp.
□ validate_block_coverage_balance() xác nhận 0% block bị bỏ rơi (>5%).
□ verify_p_abs_recomputed_post_cpcv() PASS, CIOConfidenceAdvisor tính lại P_abs mới.
□ Toàn bộ 6 Tasks (S48-1 → S48-6) pass 100% unit tests và Vite build exit code 0.
□ QA Pro 6 Layers đạt trạng thái ALL 6 LAYERS GREEN.
```

---

## 7. MA TRẬN ẢNH HƯỞNG & KẾ HOẠCH TÍCH HỢP FULL-STACK (8 PHÂN LỚP)

| Phân Lớp Hệ Thống | Các Module / Tệp Bị Tác Động | Mức Độ Ảnh Hưởng | Kế Hoạch Tích Hợp Chi Tiết | Biện Pháp Phòng Vệ Rủi Ro |
|---|---|:---:|---|---|
| **1. Data Partitioning** | `src/data/partition_manifest.json`<br>`src/data/partition_loader.py` | 🟡 **Trung Bình** | Mở rộng 122 blocks (116 Active + 6 Vault). | Thêm metadata `group_size_blocks: 10`, `vault_days: 180`. |
| **2. Splitter Core** | `src/strategy/cpcv_block_splitter.py`<br>`src/strategy/wfo_splitter.py` | 🔴 **Trọng Yếu** | Xây dựng `CombinatorialPurgedBlockSplitter` phân nhóm 10 blocks. | Purge 7 ngày ranh giới, giữ `wfo_splitter.py` làm fallback. |
| **3. Base Trainers** | `src/strategy/trainers/base_stream_trainer.py` | 🔴 **Trọng Yếu** | Tích hợp Two-Tier Gate (PnL + MaxDD + MaxStreak) và `is_warm_start_safe`. | Bảo toàn $P_{abs}$ Confidence Gate. |
| **4. Meta & Allocators** | `src/strategy/trainers/trainer_a_allocator.py`<br>`src/strategy/trainers/trainer_combo_meta.py` | 🟡 **Trung Bình** | Chuyển sang import `CombinatorialPurgedBlockSplitter`. | Dùng chung `seed=CPCV_SPLIT_SEED` (4208) để đồng bộ 100%. |
| **5. Feature Cache** | `src/strategy/feature_engineer.py` | 🟢 **Không Đổi Mã** | Dùng chung bảng Feature 10 năm, slice bằng index. | Tốc độ cực nhanh, không tốn thêm RAM. |
| **6. Live Inference** | `src/pipeline/model_inference.py`<br>`src/dinhso_engine.py` | 🟢 **Tương Thích 100%** | Nhận diện Champion CPCV mới đúng định dạng chuẩn. | Không có breaking change. |
| **7. Cloud MLOps** | `src/mlops/hub_client.py`<br>`verify_post_cpcv_retrain.py` | 🟡 **Trung Bình** | Thêm `cpcv_block_splitter.py` vào ZIP; tính lại $P_{abs}$ mới. | Payload Guard $< 150\text{MB}$. |
| **8. Frontend UI** | `Leaderboard.jsx`<br>`AutoTrainManager.jsx` | 🟡 **Trung Bình** | Badge "CPCV 10Y", chỉ số Vault 6M PnL, tag Outer Gate 2 Tầng. | Optional chaining `?.` chống crash UI. |

---

*Bản đặc tả Master Blueprint Version 2.1 Exhaustive đã được Hội đồng hoàn thiện 100% và chính thức phê duyệt để triển khai.*
