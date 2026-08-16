# 🧪 QA Pro Test Plan — Sprint 49
**Run Date:** 2026-08-16  
**Scope:** Sprint 49 — Dynamic Rolling 120-Day The Vault & Zero-Leakage Market Regime Vectors (v2.1)

---

## 1. Mục Tiêu (Objectives)
Đảm bảo toàn bộ kiến trúc Sprint 49 (Rolling Vault 120 ngày, Soft-Gate Bootstrap Resampling, Monthly Vault Rotator 6 bước, 16-D Latent Regime Vectors, và Dynamic Sizing Engine) hoạt động chính xác 100%, 0% Data Leakage, 0% Training-Serving Skew, và tuân thủ toàn diện các quy chuẩn bảo mật/taxonomy.

## 2. Phạm Vi Kiểm Thử (In-Scope)
- **Layer 1: Environment Check**: Kiểm tra tính toàn vẹn của dependencies và modules (`scipy`, `sklearn`, `xgboost`, `pandas`, `joblib`, `numpy`).
- **Layer 2: Security & Taxonomy Guard**: Kiểm tra lộ lọt bí mật, token, và quét sạch từ ngữ nhạy cảm qua `tools/taxonomy_guard.py`.
- **Layer 3: Validation**: Cấu trúc phân vùng `partition_manifest.json` (121 Active + 4 Vault = 125 Blocks, 0 gap), tính cách ly $T-1$, Gene Schema v3.0 constraints.
- **Layer 4: Test Execution**: Thực thi toàn bộ test suite Unit, Integration, Benchmark across `tests/unit/` và `tests/`.
- **Layer 5: Quality Metrics**: Test pass rate (100%), thực thi không có lỗi OOM/Zombie process, tốc độ lọc vector hóa.
- **Layer 6: Alignment Check**: Đối chiếu chéo 100% mã nguồn thực tế với 6 điểm Phản biện của Hội đồng trong Blueprint v2.1.

## 3. Ma Trận Kịch Bản Kiểm Thử (Test Traceability Matrix)

| ID | Module / Task | Kịch bản kiểm thử | Kỳ vọng (Expected) | Trạng thái |
|---|---|---|---|---|
| TC-01 | Partition Manifest | Kiểm tra liên tục lịch & tổng blocks (`test_partition_manifest_10y.py`). | 121 Active + 4 Vault = 125 Blocks, 0 ngày gap, 0 ngày overlap. | ✅ PASS |
| TC-02 | BaseStreamTrainer | Soft-Gate Bootstrap `compute_vault_confidence_bound()`. | Siêu gene âm nhẹ do nhiễu mẫu $N=120$ vẫn pass khi `point >= -0.5*sigma`. | ✅ PASS |
| TC-03 | VaultRotator | Chuỗi Retrain 6 bước tuần tự (`test_vault_rotator.py`). | Thực thi đúng thứ tự Manifest $\to$ PCA $\to$ M1-3 $\to$ M8 $\to$ Allocator $\to$ CIO. Dừng ngay nếu gate fail. | ✅ PASS |
| TC-04 | MarketRegimeVectorBuilder | Tính 16-D Regime Vectors qua 4 phân lớp (`market_regime_builder.py`). | Vector 16D đầy đủ; FFT dùng 90d window (~45 bins); PCA lưu snapshot theo tháng. | ✅ PASS |
| TC-05 | Regime Consistency | Training-Serving Consistency (`test_regime_vector_consistency.py`). | Sai số giữa Batch Mode và Live Mode $< 10^{-5}$ trên 5 ngày mẫu; 0% Leakage tại ngày T. | ✅ PASS |
| TC-06 | Ablation Benchmark | A/B Ablation Benchmark (`test_regime_ablation_benchmark.py`). | 16D Regime Vectors đóng góp $>0$ Feature Importance trong XGBoost (thực tế 55.07%). | ✅ PASS |
| TC-07 | Dynamic Sizing | Điều khiển Dynamic K cho 15 models (`test_dynamic_sizing_controller.py`). | Chuyển đổi chính xác giữa CONCENTRATED_ALPHA, DEFENSIVE_SHIELD, và SYSTEM_PASS. | ✅ PASS |
| TC-08 | Model Inference | Tích hợp Dynamic Sizing vào Combo 2 (`src/pipeline/model_inference.py`). | Tự động hạ $K=0$ khi SYSTEM_PASS hoặc co cụm VIP pairs khi Concentrated. | ✅ PASS |
| TC-09 | Taxonomy Guard | Quét toàn bộ codebase qua `tools/taxonomy_guard.py`. | 0 vi phạm từ nhạy cảm. | ✅ PASS |
| TC-10 | Full Pytest Suite | Chạy full test suite (`pytest tests/unit tests/`). | 99/99 tests thực thi PASS 100%. | ✅ PASS |
