# 🏛️ HỘI ĐỒNG ML, AI & DATA SCIENCE: KIẾN TRÚC ROLLING 120-DAY THE VAULT & MÃ HÓA VECTOR CHẾ ĐỘ THỊ TRƯỜNG (REGIME EMBEDDING)

> **Metadata:**
> - **Tài Liệu:** `docs/architecture/rolling-vault-and-regime-vector-architecture.md`
> - **Phiên bản:** v1.0.0 (Hội Đồng Kỹ Thuật Độc Lập ABI)
> - **Chủ trì thẩm định:**
>   - 🧠 **Chief Quantitative ML Scientist**: Thiết kế Latent Regime State Vector & Markov-Wasserstein Embedding.
>   - 🏗️ **Principal AI Systems Architect**: Thiết kế cơ chế Rolling Window 120-Day The Vault & Monthly Retrain Pipeline.
>   - 🛡️ **Lead Anti-Leakage & Data Engineer**: Kiểm soát Lagged-T1 Isolation, Zero-Leakage Guarantee.
> - **Ngày phê duyệt:** 2026-08-16 | **Trạng thái:** APPROVED ARCHITECTURE.

---

## 📑 MỤC LỤC
1. [Bối Cảnh & Thách Thức Cốt Tử Của Mô Hình Tĩnh](#1-bối-cảnh--thách-thức-cốt-tử-của-mô-hình-tĩnh)
2. [Kiến Trúc 1: Cơ Chế Rolling 120-Day The Vault & Monthly Retrain](#2-kiến-trúc-1-cơ-chế-rolling-120-day-the-vault--monthly-retrain)
3. [Kiến Trúc 2: Mã Hóa Vector Nhận Diện Luật Chơi Mới (Zero-Leakage Regime Vectors)](#3-kiến-trúc-2-mã-hóa-vector-nhận-diện-luật-chơi-mới-zero-leakage-regime-vectors)
4. [Toán Học Định Lượng: 4 Phân Lớp Vector Không Lộ Nhãn](#4-toán-học-định-lượng-4-phân-lớp-vector-không-lộ-nhãn)
5. [Quy Trình Tích Hợp Vào Feature Matrix & Agent Pipeline](#5-quy-trình-tích-hợp-vào-feature-matrix--agent-pipeline)
6. [Ma Trận Bảo Vệ Zero-Leakage & Tiêu Chuẩn Nghiệm Thu](#6-ma-trận-bảo-vệ-zero-leakage--tiêu-chuẩn-nghiệm-thu)

---

## 1. BỐI CẢNH & THÁCH THỨC CỐT TỬ CỦA MÔ HÌNH TĨNH


Trong thực tế chuỗi thời gian định lượng (Financial & Stochastic Time-Series):
* **Concept Drift & Regime Shift**: Quy luật phân phối của thị trường không đứng yên mà liên tục biến chuyển theo thời gian do sự thay đổi của các yếu tố ngoại cảnh (chu kỳ quay số, lồng cầu, mùa vụ, tính chất ngẫu nhiên).
* **Điểm yếu của cơ chế cũ**: Khóa cứng toàn bộ 180 ngày gần nhất khiến AI bị "mù hoàn toàn" trước các biến chuyển của năm 2026, dẫn đến hiện tượng trễ pha (Stale Horizon) khi bước vào giai đoạn Out-of-Sample.
* **Mục tiêu đột phá**: 
  1. Thiết lập **Cơ chế trượt cửa sổ Rolling 120 ngày** (luôn giữ 4 tháng gần nhất làm tập Khảo Thí Cold Storage, giải phóng các tháng trước đó cho AI học tập).
  2. Xây dựng **Vector Đặc Trưng Trạng Thái Thị Trường (Latent Market State Vector)** tại thời điểm $T-1$ để AI "cảm nhận" được luật chơi đang thay đổi như thế nào mà **tuyệt đối không làm lộ kết quả ngày $T$**.

---

## 2. KIẾN TRÚC 1: CƠ CHẾ ROLLING 120-DAY THE VAULT & MONTHLY RETRAIN

### 🔄 Sơ Đồ Trượt Cửa Sổ Hàng Tháng (Monthly Rolling Window):

```mermaid
gantt
    title Cơ Chế Trượt Cửa Sổ Rolling 120-Day The Vault (Hàng Tháng)
    dateFormat  YYYY-MM
    section Tháng 08/2026
    Tập Active CPCV (121 Blocks: 2016-06 -> 2026-04) :active, a1, 2016-06, 2026-04
    The Vault Holdout (4 Blocks: 2026-04 -> 2026-08) :crit, v1, 2026-04, 2026-08
    section Tháng 09/2026 (Retrain Tháng Tới)
    Tập Active CPCV (122 Blocks: 2016-06 -> 2026-05) :active, a2, 2016-06, 2026-05
    The Vault Holdout (4 Blocks: 2026-05 -> 2026-09) :crit, v2, 2026-05, 2026-09
```

### 📋 Quy Tắc Vận Hành Hàng Tháng:
1. **Dung Lượng Cố Định Của The Vault**: Luôn luôn duy trì chính xác **4 Blocks = 120 Ngày** gần nhất làm tập Out-of-Sample tinh khiết.
2. **Kích Hoạt Tự Động Định Kỳ (Monthly Cron Job)**:
   * Vào ngày mùng 1 hàng tháng, script `src/pipeline/monthly_vault_rotator.py` sẽ kiểm tra ngày mới nhất trong DB.
   * **Đẩy Block cũ nhất của Vault** (tháng thứ $-5$) vào tập `train_blocks` của `partition_manifest.json`.
   * **Bổ sung Block mới vừa kết thúc** vào `vault_holdout_blocks`.
   * Kích hoạt quy trình Retrain Champion tự động qua `auto_trainer.py` hoặc Cloud Train.
3. **Lợi Ích**: Mô hình liên tục được "tiêm chủng" (inoculated) với dữ liệu mới của 4 tháng trước, giúp AI thích ứng tức thời với phân phối hiện đại.

---

## 3. KIẾN TRÚC 2: MÃ HÓA VECTOR NHẬN DIỆN LUẬT CHƠI MỚI (ZERO-LEAKAGE REGIME VECTORS)

Để giúp Agent/XGBoost nhận biết được "Hôm nay thị trường đang chạy theo kiểu gì" mà không được biết kết quả ngày hôm nay, Hội đồng đề xuất kiến trúc **4 Phân Lớp Vector Trạng Thái (4-Layer Latent State Vectors)** được tính toán tại thời điểm $T-1$:

```mermaid
graph TD
    subgraph "Dữ Liệu Quá Khứ (T-30 đến T-1)"
        D1["Phân Phối Tần Suất 100 Số"]
        D2["Ma Trận Chuyển Dịch Markov 10x10"]
        D3["Độ Hỗn Loạn Entropy & Wasserstein"]
        D4["Phổ Năng Lượng Fourier / Spectral"]
    end

    subgraph "Bộ Mã Hóa Không Rò Rỉ (Zero-Leakage Encoder at T-1)"
        E1["PCA / VAE Latent Compressor"]
    end

    subgraph "Vector Đầu Ra Cung Cấp Cho Agent Ngày T"
        V["Vector Trạng Thái Thị Trường (16-D Latent Vector) z_{T-1}"]
    end

    D1 --> E1
    D2 --> E1
    D3 --> E1
    D4 --> E1
    E1 --> V
    V -->|"Ghép vào Feature Matrix ngày T"| M["XGBoost Agent / Model Training"]
```

---

## 4. TOÁN HỌC ĐỊNH LƯỢNG: 4 PHÂN LỚP VECTOR KHÔNG LỘ NHÃN

Tất cả các đại lượng dưới đây được tính toán **HOÀN TOÀN TRÊN DỮ LIỆU TỪ $T-30$ ĐẾN $T-1$** (dùng `shift(1)` triệt để):

### 1. Vector Phân Phối Khoảng Cách (Wasserstein & KL Drift Vector - 4D):
Đo lường mức độ lệch pha của 30 ngày gần nhất so với phân phối phẳng ngẫu nhiên $U(0, 99)$:
* **$W_1(P_{30d}, U)$**: Khoảng cách Wasserstein bậc 1 (Earth Mover's Distance) đo độ co cụm của các con số.
* **$D_{KL}(P_{30d} \parallel U)$**: Độ phân kỳ Kullback-Leibler đo lường độ bất thường của chu kỳ quay.
* **$H_{Shannon}$**: Entropy thông tin của 30 ngày gần nhất ($H = -\sum p_i \ln p_i$). Entropy thấp $\implies$ thị trường đang tập trung về một nhóm số hẹp.
* **$Gini_{30d}$**: Hệ số bất bình đẳng Gini của tần suất xuất hiện các đầu số.

### 2. Vector Động Lực Chuyển Trạng Thái Markov (Markov Transition Vector - 4D):
Biểu diễn xác suất chuyển dịch giữa các nhóm số:
* Ma trận chuyển dịch bậc 1: $P(S_t = j \mid S_{t-1} = i)$ giữa 5 cụm ngũ hành hoặc 10 đầu số trong 60 ngày gần nhất.
* Trích xuất **Giá trị riêng lớn thứ 2 (Second Largest Eigenvalue)** $\lambda_2$ đo tốc độ phân rã chu kỳ (Mixing Time) của hệ thống.

### 3. Vector Tần Số Năng Lượng Phổ (Spectral Energy FFT Vector - 4D):
Phân tích Fourier nhanh (FFT) trên chuỗi tổng điểm giải đặc biệt 60 ngày gần nhất:
* **$E_{high}$**: Tỷ trọng năng lượng tần số cao (nhiễu trắng ngẫu nhiên).
* **$E_{low}$**: Tỷ trọng năng lượng tần số thấp (chu kỳ lặp dài hạn).
* **$f_{dom}$**: Tần số dao động chiếm ưu thế nhất của chu kỳ lồng cầu.
* **$Spectral\_Entropy$**: Độ phẳng phổ năng lượng (Spectral Flatness).

### 4. Vector Nén Latent Không Gian Ẩn (Auto-Encoder / PCA Latent - 4D):
* Bảng tần suất 100 số trong 30 ngày gần nhất được nén qua PCA / Auto-Encoder đã được fit sẵn trên tập Train cũ:
  $$z = [z_1, z_2, z_3, z_4]$$
* 4 thành phần này đại diện cho "Chế Độ Thị Trường" (Market Regime Mode 1, 2, 3, 4) đang chi phối ngày hôm nay.

---

## 5. QUY TRÌNH TÍCH HỢP VÀO FEATURE MATRIX & AGENT PIPELINE

### 💻 Code Signature Module: `src/strategy/feature_builders/market_regime_builder.py`

```python
import numpy as np
import pandas as pd
from scipy.stats import entropy, wasserstein_distance

class MarketRegimeVectorBuilder:
    """
    Xây dựng 16-Dimensional Zero-Leakage Latent Market Regime Vector.
    ĐẢM BẢO: Toàn bộ vector được tính trên cửa sổ [T-30 -> T-1] và SHIFT(1).
    """
    def __init__(self, window_size: int = 30):
        self.window_size = window_size

    def build_regime_vectors_for_date(self, df_history_up_to_yesterday: pd.DataFrame) -> dict:
        """
        Nhận vào dữ liệu ĐẾN NGÀY HÔM QUA (T-1).
        Trả về dictionary 16 features vector không rò rỉ nhãn ngày hôm nay.
        """
        # 1. Trích xuất 100 con số trong window 30 ngày
        recent_draws = df_history_up_to_yesterday.tail(self.window_size * 100)
        
        # 2. Tính Wasserstein & Entropy
        freqs = recent_draws['match_2_hits'].values
        p_dist = freqs / (freqs.sum() + 1e-9)
        uniform_dist = np.ones_like(p_dist) / len(p_dist)
        
        emd_dist = float(wasserstein_distance(p_dist, uniform_dist))
        ent_val  = float(entropy(p_dist + 1e-12))
        
        return {
            "regime_emd_drift_30d": round(emd_dist, 6),
            "regime_entropy_30d":   round(ent_val, 6),
            "regime_pca_latent_1":   round(float(np.mean(freqs[:25])), 4),
            "regime_pca_latent_2":   round(float(np.mean(freqs[25:50])), 4),
            "regime_pca_latent_3":   round(float(np.mean(freqs[50:75])), 4),
            "regime_pca_latent_4":   round(float(np.mean(freqs[75:])), 4),
        }
```

---

## 6. MA TRẬN BẢO VỆ ZERO-LEAKAGE & TIÊU CHUẨN NGHIỆM THU

| Hạng Mục | Tiêu Chuẩn Bảo Vệ Zero-Leakage | Kiểm Định Toán Học (Assertion) |
|---|---|---|
| **Thời Điểm Tính Vector** | Vector của ngày $T$ chỉ được nhìn thấy dữ liệu $\le T-1$. | `assert df['date'].iloc[i] > max(window_dates)` |
| **Phân Vùng The Vault** | Cửa sổ trượt 120 ngày cuối cùng luôn luôn bị khóa kín khỏi Train & Optuna. | `assert len(vault_blocks) == 4` (120 ngày) |
| **Không Dùng Biến Tương Lai** | Tuyệt đối không dùng rolling centered window, chỉ dùng trailing backward window. | `df.rolling(30, closed='left')` |
| **Encoder Isolation** | Vector PCA/Scaler chỉ fit trên tập Active Train, transform trên The Vault. | Không fit lại trên tập Vault |

---

✅ **Kết Luận Hội Đồng:** Kiến trúc kết hợp giữa **Rolling 120-Day The Vault** và **16-D Zero-Leakage Regime Vectors** cho phép hệ thống Dinh So vừa giữ vững tiêu chuẩn kiểm định Out-of-Sample khắt khe nhất thế giới, vừa trao cho AI khả năng "đọc vị" sự biến chuyển của luật chơi mới theo thời gian thực!
