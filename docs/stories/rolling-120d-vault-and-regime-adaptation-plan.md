# 📋 KẾ HOẠCH TRIỂN KHAI: ROLLING 120-DAY THE VAULT & ZERO-LEAKAGE REGIME VECTORS

> **Metadata:**
> - **Tài Liệu:** `docs/stories/rolling-120d-vault-and-regime-adaptation-plan.md`
> - **Tham chiếu kiến trúc:** [`docs/architecture/rolling-vault-and-regime-vector-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/rolling-vault-and-regime-vector-architecture.md)
> - **Mục tiêu cốt lõi:**
>   1. Chuyển đổi The Vault Holdout từ 180 ngày sang **Rolling 120 Ngày Gần Nhất (4 blocks)**.
>   2. Tự động hóa cơ chế trượt cửa sổ hàng tháng (Monthly Vault Rotator & Champion Retrain).
>   3. Tích hợp phân lớp **16-D Market Regime Vectors** vào `FeatureEngineer` để mô hình học được luật chơi mới mà 0% rò rỉ nhãn.
> - **Ngày phê duyệt:** 2026-08-16 | **Trạng thái:** READY TO IMPLEMENT.

---

## 🎯 DANH SÁCH 4 TASKS THỰC THI (ACTIONABLE TASKS)

### Task 1: Cập Nhật Phân Vùng `partition_manifest.json` & `partition_loader.py`
- **Mục tiêu**: Thiết lập cấu trúc **121 Blocks Active (Train/Val)** và **4 Blocks The Vault (120 ngày: 18/04/2026 → 15/08/2026)**.
- **File sửa đổi**:
  - `src/data/partition_manifest.json`
  - `src/data/partition_loader.py` (`vault_holdout_blocks` = `['b121', 'b122', 'b123', 'b124']`)
- **Assertion kiểm thử**:
  - `len(manifest["vault_holdout_blocks"]) == 4`
  - `len(manifest["train_blocks"]) == 121`

---

### Task 2: Cập Nhật Cấu Hình Sát Hạch Two-Tier Outer Gate
- **Mục tiêu**: Đồng bộ hằng số `VAULT_HOLDOUT_DAYS = 120` và cơ chế Soft-Gate trong `BaseStreamTrainer`.
- **File sửa đổi**:
  - `src/strategy/trainers/base_stream_trainer.py`
  - `src/strategy/cpcv_block_splitter.py`
- **Logic cập nhật**:
  - Đánh giá Tier 2 trên 120 ngày The Vault với ngưỡng an toàn Drawdown $\le 25\%$.

---

### Task 3: Xây Dựng `MarketRegimeVectorBuilder` (16-D Zero-Leakage Vectors)
- **Mục tiêu**: Xây dựng module trích xuất đặc trưng trạng thái thị trường dựa trên cửa sổ lùi $[T-30 \to T-1]$.
- **File tạo mới**:
  - `src/strategy/feature_builders/market_regime_builder.py`
- **Tích hợp**:
  - Gọi trong `FeatureEngineer.build_dataset()` với `shift(1)` triệt để.

---

### Task 4: Xây Dựng Tự Động Hóa Trượt Cửa Sổ Hàng Tháng (`monthly_vault_rotator.py`)
- **Mục tiêu**: Tự động hóa việc cập nhật dữ liệu tháng mới và kích hoạt Retrain định kỳ.
- **File tạo mới**:
  - `src/pipeline/monthly_vault_rotator.py`
- **Cơ chế**:
  - Quét ngày mới nhất trong `dinhso.db` $\to$ Cập nhật 4 block mới nhất làm The Vault $\to$ Đẩy block cũ vào Active Train $\to$ Kích hoạt `auto_trainer.py`.

---

## 🛡️ MA TRẬN KIỂM ĐỊNH CHẤT LƯỢNG (DOD)
1. [ ] Test case `test_rolling_vault_120d.py` vượt qua 100%.
2. [ ] Test case `test_zero_leakage_regime_vectors.py` xác nhận 0% rò rỉ nhãn tương lai.
3. [ ] Full test suite Backend + Frontend Vite build thành công 0 lỗi.
