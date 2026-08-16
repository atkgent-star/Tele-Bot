---
title: Release Notes v2.9.0
description: Release Notes v2.9.0 - Dynamic Rolling 120-Day The Vault & Zero-Leakage Market Regime Vectors
tags: [release, v2.9.0, changelog]
---

# Release Notes - v2.9.0 (Dynamic Rolling Vault & Zero-Leakage Regime Vectors)

> **Phiên bản:** v2.9.0  
> **Ngày phát hành:** 2026-08-17  
> **Trạng thái:** 🟢 PASS (99/99 Tests OK, QA Pro 6-Layer Gate 100/100)

---

## 🚀 Tính Năng Mới & Đột Phá Kiến Trúc (New Features & Architecture)

1. **10.2-Year 125-Block CPCV Partitioning (`partition_manifest.json`):**
   * Phân vùng dữ liệu 10.2 năm (3,728 ngày) thành **121 Active Blocks + 4 Vault Blocks = 125 blocks**.
   * Cố định 120 ngày liên tục gần nhất làm **The Vault Holdout**, ngăn chặn 100% rò rỉ tương lai vào tập huấn luyện.
2. **Monthly Vault Rotator (`src/data/vault_rotator.py`):**
   * Tự động trượt phân vùng vào ngày 01 hàng tháng qua chuỗi 6 bước bất biến (Manifest Shift $\to$ PCA Refit $\to$ M1-3 $\to$ M8 $\to$ Allocator $\to$ CIO).
   * Lưu trữ snapshot PCA không gian ẩn theo tháng (`cache/regime_pca/pca_YYYYMM.pkl`).
3. **16-D Market Regime Vectors (`market_regime_builder.py`):**
   * Trích xuất 16 chiều đặc trưng thị trường qua 4 phân lớp: Distribution Drift (4D), Markov Dynamics (4D), Spectral Fourier FFT 90d (4D), Latent PCA (4D).
   * Vector hóa với **2D Numpy Coordinate Indexing (`np.add.at`)**, giảm thời gian tính 10 năm từ 36s xuống **5ms**.
   * Đạt 0% Training-Serving Skew giữa chế độ Batch và Live Inference.
4. **Two-Tier Soft-Gate Bootstrap (`base_stream_trainer.py`):**
   * Xóa bỏ ngưỡng tĩnh, áp dụng 1,000 resamples Bootstrap để tính cận dưới tin cậy PnL (`point_estimate >= -0.5 * sigma_bootstrap`).
5. **Dynamic Multi-Stream Sizing Controller (`dynamic_sizing_controller.py`):**
   * Điều khiển quy mô lệnh động $K_T$ cho 15 models với 3 chế độ: `CONCENTRATED_ALPHA` (Kelly 1.0), `DEFENSIVE_SHIELD` (Kelly 0.5), `SYSTEM_PASS` (K=0).
6. **Cloud Train Payload Guard (`hub_client.py`):**
   * Khống chế kích thước gói nén `dinhso_core.zip` chỉ còn **48.34 MB**, khắc phục triệt để lỗi Kaggle HTTP 408 và REJECTED.

---

## 🛡️ Nâng Cấp & Tối Ưu Hóa (Enhancements & Polish)

* **FinTech Dark Mode Leaderboard:** Giao diện thẻ Bento Grid, KPI Ribbon 4 chỉ số, bộ lọc đa tầng và Silent Background Sync qua SSE.
* **Chuẩn Hóa PnL Cặp Combo 2/3:** Tính toán thưởng và Max Drawdown theo tổ hợp cặp $C(n, 2)$ thực tế.
* **Taxonomy Guard:** Mở rộng quét tự động cả Frontend và Backend, đạt 100% sạch từ cấm.

---

## 🧪 Chất Lượng Kiểm Thử (Quality Metrics)
* **Backend Unit & Integration Tests:** 99/99 PASSED (19.20s).
* **Frontend Production Build:** Vite build exit code 0 (2,369 modules, 4.63s).
* **Security & Leakage Gate:** 0 plain-text secrets, 0 temporal lookahead bias.
