# 🗺️ KIẾN TRÚC PCA TRONG HỆ THỐNG ĐỊNH SỐ: BẢN ĐỒ PHÂN ĐỊNH MỤC ĐÍCH (PCA USAGE MAP)

> **Mã tài liệu:** ARCH-PCA-55.0c  
> **Phiên bản:** v1.0 (Sprint 55 — Task 55.0c / Phát hiện H4)  
> **Trạng thái:** APPROVED BY COUNCIL  
> **Mục tiêu:** Phân định rõ ràng mục đích, phạm vi, đầu vào và kỷ luật Fit-on-Train giữa hai module PCA trong hệ thống: `vault_rotator.py` (Regime PCA) và `base_stream_trainer.py` (Feature Compression PCA 5-D), xác nhận **KHÔNG TRÙNG LẶP**.

---

## 1. TỔNG QUAN HAI PHÂN LỚP PCA

Hệ thống Dinh So sử dụng giải thuật Phân tích Thành phần Chính (PCA - Principal Component Analysis) tại hai tầng kiến trúc hoàn toàn tách biệt:

| Tiêu chí | 1. Market Regime PCA (Vĩ mô) | 2. Feature Compression PCA (Vi mô) |
|---|---|---|
| **Module triển khai** | [`src/data/vault_rotator.py`](file:///e:/GrowMindset/Dinh%20so/src/data/vault_rotator.py) & [`market_regime_builder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_builders/market_regime_builder.py) | [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) & [`vector_gene_encoder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vector_gene_encoder.py) |
| **Không gian áp dụng** | Cấp độ Thị trường (Market-level State) | Cấp độ Mô hình (Model-level Feature Space) |
| **Số chiều nén** | **4 chiều** (`z1, z2, z3, z4`) | **5 chiều** (`pca_c0, pca_c1, pca_c2, pca_c3, pca_c4`) |
| **Dữ liệu đầu vào (Input)** | Ma trận tần suất xuất hiện 100 số (`[n_windows, 100]`) theo các cửa sổ rolling 30/90 ngày | Ma trận đặc trưng đã chuẩn hóa của các số (Feature Matrix) trước khi nạp vào XGBoost |
| **Mục đích nghiệp vụ** | Nhận diện Chế độ thị trường (Regime: Low Vol, Trending, Mean-Reverting) để nắn chỉnh Kelly đòn bẩy | Giảm chiều dữ liệu đặc trưng (Feature Reduction), triệt tiêu đa cộng tuyến cho từng cây quyết định |
| **Chu kỳ cập nhật (Refit)** | Hàng tháng (Monthly Vault Rotation) trên Active Pool | Từng Fold trong quá trình huấn luyện Walk-Forward / CPCV |
| **File Artifacts lưu trữ** | `cache/regime_pca/pca_YYYYMM.pkl` | Đi kèm Champion Model: `models_champion/<model>_pca_encoder.pkl` |

---

## 2. CHI TIẾT TỪNG MODULE

### 2.1. Market Regime PCA (4-D)
- **Class chịu trách nhiệm:** `MarketRegimeVectorBuilder` (được gọi từ `MonthlyVaultRotator.refit_regime_pca()`).
- **Đặc điểm:**
  - Phân tích sự biến thiên của phân phối xác suất 100 con số trên toàn thị trường.
  - 4 thành phần chính phản ánh 4 trạng thái tiềm ẩn (Latent States):
    1. $z_1$: Cường độ tập trung (Entropy/Clustering).
    2. $z_2$: Độ lệch chu kỳ đầu-đuôi (Head-Tail Skew).
    3. $z_3$: Động lượng biến thiên ngắn hạn (Short-term Momentum).
    4. $z_4$: Sóng hài phổ tần số (Spectral Harmonic Drift).
- **Kỷ luật chống rò rỉ:** Được fit duy nhất trên `Active Pool` (dữ liệu nằm trước ngày `vault_cutoff_date`). Tuyệt đối không chạm vào 120 ngày của `The Vault`.

### 2.2. Feature Compression PCA (5-D)
- **Class chịu trách nhiệm:** `VectorGeneEncoder` (được tích hợp trong `BaseStreamTrainer.prepare_data()`).
- **Đặc điểm:**
  - Nén không gian đặc trưng phức tạp của từng số thành 5 chiều để làm đầu vào trực tiếp cho thuật toán `XGBClassifier`.
  - Giúp mô hình không bị quá khớp (Overfitting) khi số lượng features vượt quá số lượng mẫu quan sát.
- **Kỷ luật chống rò rỉ:** 
  - **Fit-on-Train duy nhất:** Encoder được `fit()` trên tập `X_train` của từng fold, sau đó chỉ dùng `transform()` trên `X_val` và `The Vault`.
  - Không bao giờ fit PCA trên toàn bộ 10 năm dữ liệu (Zero Lookahead Bias).

---

## 3. KẾT LUẬN CỦA HỘI ĐỒNG (COUNCIL VERDICT)

1. **Xác nhận không trùng lặp (No Overlap):** Hai module PCA xử lý hai đối tượng dữ liệu khác nhau (Tần suất thị trường 100 số vs Đặc trưng mẫu dự đoán của model) với số chiều khác nhau (4D vs 5D) và mục tiêu độc lập.
2. **Duy trì độc lập:** Không sáp nhập hai module làm một vì sẽ vi phạm nguyên lý Phân tách Trách nhiệm (Single Responsibility Principle) giữa tầng Data Ops vĩ mô và tầng Model Training vi mô.
3. **Tiêu chuẩn nghiệm thu:** Cả hai module đều đã tuân thủ nghiêm ngặt nguyên tắc **Fit-on-Train + Embargo**, được bảo vệ bằng các bài kiểm thử tự động `test_pca_refit_per_fold_not_global`.
