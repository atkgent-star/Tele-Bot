# ML Evolution Engine Stage 2 & 3 — Standard Operating Procedures (SOP)

---
**Metadata**
- **Document ID**: `SOP-ML-EVO-STAGE2-3`
- **Version**: `2.2.0`
- **Effective Date**: `2026-08-30`
- **Scope**: Vận hành, Huấn luyện, Giám sát và Bảo trì hệ thống ML Evolution Engine
- **Target Audience**: Quant Engineers, MLOps Operators, Algorithmic Traders
- **Related Architecture**: [`ml-evolution-stage2-3-architecture.md`](ml-evolution-stage2-3-architecture.md)
---

## 1. Mục Đích & Phạm Vi (Purpose & Scope)

Quy trình chuẩn (SOP) này quy định các bước vận hành, kiểm thử, kích hoạt huấn luyện (Local & Cloud), dọn dẹp bộ nhớ và xử lý sự cố cho hệ thống **ML Evolution Engine Stage 2 & 3** nhằm đảm bảo:
1. Tuyệt đối không làm rò rỉ dữ liệu The Vault (120 ngày holdout cuối cùng).
2. Duy trì chất lượng Champion và đa dạng hành vi thông qua 125 Niches MAP-Elites.
3. Vận hành ổn định các cơ chế tự động: Genetic AutoFE, Marginal IC, DoubleEnsemble, và Caruana Greedy Stacking.

---

## 2. Quy Trình Vận Hành Hàng Ngày (Daily Operations SOP)

```mermaid
sequenceDiagram
    autonumber
    actor Quant as Quant Operator
    participant Trainer as BaseStreamTrainer
    participant Vault as VaultGuard
    participant AutoFE as AutoFeatureEvolver
    participant MapElites as MapElitesArchive
    participant GC as MapElitesGC

    Quant->>Trainer: Khởi chạy WFO loop (Local / Cloud)
    Trainer->>Vault: assert_active_pool_only(train_dates)
    Vault-->>Trainer: Assertion PASSED (date < 2026-04-18)
    Trainer->>AutoFE: Background AutoFE trigger (nếu quá 28 ngày)
    Trainer->>Trainer: DoubleEnsemble fit (6 sub-models) & Marginal IC rerank
    Trainer->>MapElites: register_champion() vào 125 niches
    MapElites-->>Trainer: Cập nhật QD Score & Archive JSON
    Trainer->>GC: gc_orphaned_champions(dry_run=False)
    GC-->>Quant: Báo cáo kết quả & Lưu trữ model mồ côi
```

---

## 3. Các Lệnh Điều Khiển Chuẩn (Standard Commands)

### 3.1. Chạy Huấn Luyện Cục Bộ (Local Training)
```powershell
# Chạy 1 vòng lặp tiến hóa cho Module M1 (Match2 / Top2)
python src/strategy/trainers/base_stream_trainer.py --module m1 --loops 1

# Chạy huấn luyện Meta-Learner M8 Consensus với Caruana Stacking
python src/strategy/trainers/trainer_m8_consensus.py --loops 1

# Chạy huấn luyện Portfolio Commander A_Allocator
python src/strategy/trainers/trainer_a_allocator.py --loops 1
```

### 3.2. Kiểm Tra Trạng Thái & Độ Phủ MAP-Elites 125 Niches
```powershell
python -c "
from src.mlops.map_elites_archive import MapElitesArchive
archive = MapElitesArchive()
summary = archive.get_archive_summary()
print(f'MAP-Elites Coverage: {summary[\"coverage_pct\"]:.2f}% ({summary[\"n_occupied_niches\"]}/125 niches)')
print(f'QD Score: {summary[\"qd_score\"]:.4f}')
"
```

### 3.3. Dọn Dẹp Champion Mồ Côi Định Kỳ (Garbage Collection)
```powershell
# Chạy Dry-Run (chỉ báo cáo, không di chuyển file)
python src/mlops/map_elites_gc.py --dry-run

# Chạy Di Chuyển Thực Tế sang models_champion_archive/
python src/mlops/map_elites_gc.py
```

### 3.4. Kiểm Thử Hệ Thống (Pytest Suite)
```powershell
# Chạy toàn bộ 43 unit tests
python -m pytest tests/test_caruana_greedy_selector.py tests/test_double_ensemble_and_regime.py tests/test_marginal_ic_reward.py tests/test_auto_feature_evolver.py tests/test_symbolic_feature_miner.py tests/test_state_utils.py tests/test_vault_guard.py tests/test_artifact_naming.py tests/test_precompute_champion_preds.py tests/test_map_elites_archive.py tests/test_map_elites_gc.py tests/test_contracts.py -v --basetemp=.abi_cache/tmp/pytest
```

---

## 4. Xử Lý Sự Cố (Troubleshooting Playbook)

### 4.1. Sự cố: `VaultLeakageError` xuất hiện trong quá trình huấn luyện
- **Nguyên nhân**: Dữ liệu huấn luyện hoặc trích xuất đặc trưng chứa các ngày $\ge 2026-04-18$ (The Vault).
- **Cách xử lý**:
  1. Kiểm tra loader dữ liệu tại `src/data/data_loader.py` hoặc bộ chia fold `cpcv_block_splitter.py`.
  2. Xác nhận `partition_manifest.json` có `vault_cutoff_date: "2026-04-18"`.
  3. Lọc lại `df[df["date"] < "2026-04-18"]` trước khi đưa vào hàm `fit()`.

### 4.2. Sự cố: Cloud Train bị lỗi `HTTP 408` hoặc `REJECTED`
- **Nguyên nhân**: Thư mục `models_champion/` hoặc payload upload vượt quá trần an toàn 500MB (thường do file `*_oos_audit.jsonl` nặng hàng trăm MB).
- **Cách xử lý**:
  1. Kiểm tra bộ lọc trong `src/mlops/hub_client.py`: chỉ cho phép `.json`, `.joblib`, `.pkl` và file $< 50\text{MB}$.
  2. Chạy lệnh xóa các file audit cũ:
     ```powershell
     Get-ChildItem -Path models_champion -Filter "*_oos_audit.jsonl" | Where-Object { $_.Length -gt 20MB } | Remove-Item
     ```

### 4.3. Sự cố: MAP-Elites Archive bị xung đột khi train đa luồng
- **Nguyên nhân**: Nhiều tiến trình đồng thời ghi vào `cache/map_elites_archive.json`.
- **Cách xử lý**:
  - `MapElitesArchive` đã tự động sử dụng `file_lock()` và `atomic_write()`. Nếu lock file bị kẹt (`.lock` còn tồn tại sau khi crash), hãy xóa file `cache/map_elites_archive.json.lock`.

---

## 5. Quy Chuẩn Đảm Bảo Chất Lượng (Quality Gate Protocol)

Trước khi commit bất kỳ thay đổi nào vào nhánh chính hoặc đóng gói release:
1. **Bắt buộc** chạy lệnh `/qa-pro` để kiểm định qua đủ 10 tầng Institutional Quality Gate.
2. Đảm bảo toàn bộ 24 ACs trong [`requirement-contract.json`](../planning/requirement-contract.json) đạt trạng thái `BACKEND_OK`.
3. Kiểm tra zero-regression trên 43 unit tests.
