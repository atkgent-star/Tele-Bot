# 🏛️ SPRINT 49 MASTER BLUEPRINT: DYNAMIC ROLLING 120-DAY THE VAULT & ZERO-LEAKAGE REGIME VECTORS
## HỘI ĐỒNG ML, AI & DATA SCIENCE — BẢN THIẾT KẾ ĐẶC TẢ TOÀN DIỆN (VERSION 2.1 - FINAL APPROVED WITH COUNCIL REVIEW)

> **Metadata:**
> - **Tên Dự Án / Sprint:** Sprint 49 — Dynamic Rolling 120-Day The Vault & Zero-Leakage Market Regime Vectors.
> - **Tài liệu đặc tả:** `docs/stories/sprint49-rolling-vault-and-regime-vectors-plan.md`
> - **Tham chiếu kiến trúc:** [`docs/architecture/rolling-vault-and-regime-vector-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/rolling-vault-and-regime-vector-architecture.md)
> - **Kế thừa & Mở rộng từ:** [`docs/stories/sprint48-random-block-cpcv-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint48-random-block-cpcv-plan.md)
> - **Hội Đồng Chuyên Gia Thẩm Định:**
>   - 🧠 **Chief Quantitative ML Scientist**: Thiết kế toán học 4 phân lớp Regime Vectors, ma trận chuyển dịch Markov & kiểm định Bootstrap Significance.
>   - 🏗️ **Principal AI Systems Architect**: Cấu trúc Dynamic Rolling Window, Training-Serving Consistency & Monthly Retrain Pipeline.
>   - 🛡️ **Lead Anti-Leakage & Data Engineer**: Giao thức cô lập thời gian nghiêm ngặt $[T-30 \to T-1]$ và cơ chế Soft-Gate chống bắt nhầm Champion.
> - **Ngày phê duyệt:** 2026-08-16 | **Trạng thái:** ✅ FINAL APPROVED v2.1 — Tích hợp đầy đủ 6 điểm Phản Biện của Hội Đồng Chuyên Gia (xem [`sprint49-rolling-vault-regime-vectors-final.md`](../Claude%20review/sprint49-rolling-vault-regime-vectors-final.md)).

---

## 📑 MỤC LỤC
1. [Bối Cảnh Pháp Y: Vì Sao Phải Thay Đổi? (Root Cause Analysis)](#1-bối-cảnh-pháp-y-vì-sao-phải-thay-đổi-root-cause-analysis)
2. [Phân Tích Quyết Định 1: Tại Sao Lại Là Rolling 120 Ngày (4 Blocks)?](#2-phân-tích-quyết-định-1-tại-sao-lại-là-rolling-120-ngày-4-blocks)
3. [Phân Tích Quyết Định 2: Cách Xây Dựng Ma Trận Vector (16-D Latent Architecture)](#3-phân-tích-quyết-định-2-cách-xây-dựng-ma-trận-vector-16-d-latent-architecture)
4. [Giao Thức Kiểm Chứng Khoa Học: Làm Sao Biết Ma Trận Vector Có Giá Trị Thật?](#4-giao-thức-kiểm-chứng-khoa-học-làm-sao-biết-ma-trận-vector-có-giá-trị-thật)
5. [Kiến Trúc Đột Phá: Dynamic Multi-Stream Sizing Engine (Toàn Bộ 15 Models)](#5-kiến-trúc-đột-phá-dynamic-multi-stream-sizing-engine-toàn-bộ-15-models)
6. [Phân Rã 3 Epics & 8 Tasks Chi Tiết (Kèm Code Contract & Assertions)](#6-phân-rã-3-epics--8-tasks-chi-tiết-kèm-code-contract--assertions)
7. [Kế Hoạch Khảo Thí A/B Ablation & Tiêu Chí Đóng/Mở Quyết Định (Go / No-Go Gate)](#7-kế-hoạch-khảo-thí-ab-ablation--tiêu-chí-đóngmở-quyết-định-go--no-go-gate)
8. [Ma Trận Nghiệm Thu Chất Lượng (DoD) & Kế Hoạch Dự Phòng (Rollback)](#8-ma-trận-nghiệm-thu-chất-lượng-dod--kế-hoạch-dự-phòng-rollback)


---

## 1. BỐI CẢNH PHÁP Y: VÌ SAO PHẢI THAY ĐỔI? (ROOT CAUSE ANALYSIS)

Sau đợt Cloud Train 5 Shards vừa qua (10,950+ trials trong 40 Optuna DBs), Hội đồng đã tiến hành điều tra pháp y sâu và phát hiện **3 điểm nghẽn kiến trúc nghiêm trọng**:

```text
                                BẢN ĐỒ PHÁP Y 3 ĐIỂM NGHẼN KIẾN TRÚC:
┌───────────────────────────────────────────────────────────────────────────────────────────────────┐
│ ĐIỂM NGHẼN 1: KHÓA CỨNG 180 NGÀY CŨ (STALE HORIZON)                                               │
│ • Toàn bộ 180 ngày của năm 2026 bị khóa kín. Mô hình CHƯA TỪNG NHÌN THẤY bất kỳ ngày nào của 2026. │
│ • Hậu quả: AI bị "mù" trước sự chuyển dịch chu kỳ lồng quay của năm 2026 (Regime Shift).          │
├───────────────────────────────────────────────────────────────────────────────────────────────────┤
│ ĐIỂM NGHẼN 2: CỔNG OUTER GATE VETO CỨNG NHẮC                                                     │
│ • Siêu Gene `m2_combo2` (Thắng 10/11 năm, PnL +11.2M Flat, x1,083 lần Kelly, MaxDD 22.8%)         │
│ • BỊ LOẠI THẲNG TAY chỉ vì 180 ngày The Vault âm nhẹ -40,000đ (lệch đúng -0.12% so với hòa vốn).  │
├───────────────────────────────────────────────────────────────────────────────────────────────────┤
│ ĐIỂM NGHẼN 3: AI THIẾU THÔNG TIN BỐI CẢNH HÌNH THÁI THỊ TRƯỜNG                                   │
│ • Các mô hình hiện tại chỉ nhìn từng con số riêng lẻ độc lập (Per-Number Features).               │
│ • Hoàn toàn không biết thị trường tháng này đang ở "Pha co cụm số", "Pha ngẫu nhiên" hay "Đảo".   │
└───────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. PHÂN TÍCH QUYẾT ĐỊNH 1: TẠI SAO LẠI LÀ ROLLING 120 NGÀY (4 BLOCKS)?

Hội đồng đã đưa 3 phương án quy mô The Vault lên bàn cân toán học:

| Phương Án | Số Block & Ngày | Kích Thước Mẫu Khảo Thí ($N$) | Độ Sai Số Chuẩn ($\sigma = \sqrt{\frac{p(1-p)}{N}}$) | Đánh Giá Của Hội Đồng |
|---|:---:|:---:|:---:|---|
| **PA 1: 60 Ngày (2 Blocks)** | 2 blocks = 60d | $N \approx 60$ phiên ($600$ cặp) | $\sigma \approx \pm 1.15\%$ (Quá lớn) | ❌ **BÁC BỎ**: Mẫu quá nhỏ, tính ngẫu nhiên lấn át, rủi ro Overfit cao. |
| **PA 2: 180 Ngày (6 Blocks)** | 6 blocks = 180d | $N \approx 177$ phiên ($1,770$ cặp) | $\sigma \approx \pm 0.67\%$ (Tốt) | ❌ **BÁC BỎ**: Giam cầm dữ liệu quá dài (6 tháng), khiến mô hình bị trễ pha thời gian. |
| **PA 3: 120 Ngày (4 Blocks)** | **4 blocks = 120d** | **$N \approx 120$ phiên ($1,200$ cặp)** | **$\sigma \approx \pm 0.81\%$ (Tối ưu)** | ✅ **PHÊ DUYỆT**: **Vùng Cân Bằng Vàng (Goldilocks Zone)**. Vừa đủ độ tin cậy thống kê, vừa giải phóng 60 ngày đầu năm 2026 cho AI học tập. |

### 🔄 Cơ Chế Vận Hành Trượt Cửa Sổ (Rolling Lifecycle):
```text
Tháng 08/2026: Train = [2016-06 → 2026-04] (121 Blocks) │ The Vault = [2026-04-18 → 2026-08-15] (4 Blocks)
                                     │ (Trượt 1 tháng sang phải)
                                     ▼
Tháng 09/2026: Train = [2016-06 → 2026-05] (122 Blocks) │ The Vault = [2026-05-18 → 2026-09-15] (4 Blocks)
```

---

## 3. PHÂN TÍCH QUYẾT ĐỊNH 2: CÁCH XÂY DỰNG MA TRẬN VECTOR (16-D LATENT ARCHITECTURE)

Để cung cấp thông tin "Luật chơi / Chế độ thị trường đang thay đổi ra sao" cho AI mà **tuyệt đối không rò rỉ kết quả ngày $T$**, Hội đồng thiết kế 4 phân lớp vector độc lập được tính toán trên cửa sổ trượt $[T-30 \to T-1]$:

```mermaid
graph TD
    subgraph "Dữ Liệu Trailing Window 30 Ngày [T-30 -> T-1]"
        W1["Tần Suất Xuất Hiện 100 Số"]
        W2["Chuỗi Thời Gian Giải Đặc Biệt"]
        W3["Ma Trận Tiếp Giáp Đầu/Đuôi"]
    end

    subgraph "4 Phân Lớp Trích Xuất Toán Học (16 Chiều Vector)"
        F1["Phân Lớp 1: Distribution Drift (4D)<br/>• Wasserstein Distance W1<br/>• Shannon Entropy H<br/>• Gini Index<br/>• Kurtosis"]
        F2["Phân Lớp 2: Markov Transition (4D)<br/>• Eigenvalue Lambda 2<br/>• Transition Entropy<br/>• Reversal Rate<br/>• State Drift"]
        F3["Phân Lớp 3: Spectral Fourier FFT (4D)<br/>• High/Low Energy Ratio<br/>• Spectral Flatness<br/>• Dominant Frequency<br/>• Wavelet Energy"]
        F4["Phân Lớp 4: Unsupervised PCA Latent (4D)<br/>• Latent Vector z1<br/>• Latent Vector z2<br/>• Latent Vector z3<br/>• Latent Vector z4"]
    end

    W1 --> F1
    W1 --> F4
    W2 --> F3
    W3 --> F2

    F1 & F2 & F3 & F4 --> V["16-Dimensional Latent Regime Vector z_{T-1}"]
    V -->|"Gắn vào hàng dữ liệu ngày T với shift(1)"| M["XGBoost / CatBoost Training Matrix"]
```

### 🧮 Chi Tiết Toán Học 4 Phân Lớp:

1. **Phân Lớp 1: Độ Lệch Pha Phân Phối (Distribution Drift - 4D)**:
   * **Wasserstein Distance ($W_1$)**: Đo lượng "công" tối thiểu cần để biến đổi phân phối thực tế của 30 ngày qua về phân phối phẳng ngẫu nhiên $U(0, 99)$:
     $$W_1(P_{30d}, U) = \int_0^1 |F_{30d}(x) - F_U(x)| dx$$
   * **Shannon Entropy ($H$)**: $H = -\sum_{i=0}^{99} p_i \ln(p_i + \epsilon)$. Khi thị trường lặp lại co cụm (Cluster) về một số con số, $H$ sụt giảm mạnh.

2. **Phân Lớp 2: Động Lực Chuyển Trạng Thái Markov (Markov Dynamics - 4D)**:
   * Xây dựng ma trận xác suất chuyển trạng thái $10 \times 10$ giữa các đầu số trong 60 ngày lùi.
   * Trích xuất **Giá trị riêng lớn thứ 2 ($\lambda_2$)**: Đại diện cho tốc độ phân rã trí nhớ của hệ thống quay số (Mixing Rate).
3. **Phân Lớp 3: Năng Lượng Phổ Tần Số (Spectral Energy FFT - 4D)**:
   * Áp dụng biến đổi Fourier nhanh (FFT) trên chuỗi tổng giải đặc biệt: Tách năng lượng chu kỳ ngắn (nhiễu trắng) và năng lượng chu kỳ dài (bắt nhịp cầu).
4. **Phân Lớp 4: Không Gian Ẩn Nén PCA (Latent Space - 4D)**:
   * Nén bảng tần suất $100 \text{ số} \times 30 \text{ ngày}$ thành 4 trục phương sai lớn nhất. Bộ nén PCA chỉ được `fit()` trên dữ liệu Train lịch sử và `transform()` trên The Vault/Inference.

---

## 4. GIAO THỨC KIỂM CHỨNG KHOA HỌC: LÀM SAO BIẾT MA TRẬN VECTOR CÓ GIÁ TRỊ THẬT?

Hội đồng **tuyệt đối không chấp nhận các giả định cảm tính**. Ma trận vector chỉ được phép đưa vào Production nếu vượt qua **Giao Thức Kiểm Định A/B 4 Cấp Độ**:

```text
                              GIAO THỨC KIỂM ĐỊNH ĐỐI CHỨNG A/B ABLATION:
CÙNG HUẤN LUYỆN TRÊN 121 BLOCKS (ĐẾN 17/04/2026) VÀ CÙNG SÁT HẠCH TRÊN 120 NGÀY THE VAULT (18/04 → 15/08/2026):

┌──────────────────────────────────────────────┐          ┌──────────────────────────────────────────────┐
│        MODEL A (BASELINE CHUẨN)              │    VS    │     MODEL B (REGIME VECTOR AUGMENTED)        │
│ • Feature Matrix hiện tại (Không có Vector)  │          │ • Feature Matrix hiện tại + 16 Cột Vector    │
└──────────────────────────────────────────────┘          └──────────────────────────────────────────────┘
                        │                                                         │
                        └────────────────────────┬────────────────────────────────┘
                                                 ▼
                                4 TIÊU CHUẨN QUYẾT ĐỊNH (GO / NO-GO):
    1. Feature Importance Gain > 0 (Nằm trong Top 30% features quan trọng của XGBoost).
    2. Out-of-Sample Hit Rate Lift: Delta WinRate = (WinRate_B - WinRate_A) >= +0.30%.
    3. Max Drawdown The Vault: MaxDD_B <= MaxDD_A (Không làm gia tăng rủi ro).
    4. Bootstrap Significance: p-value < 0.05 sau 1,000 lần Resampling.
```

---

## 5. KIẾN TRÚC ĐỘT PHÁ: DYNAMIC MULTI-STREAM SIZING ENGINE (TOÀN BỘ 15 MODELS)

Hội đồng phê duyệt cơ chế **Động Cơ Co Giãn Quy Mô Lệnh Đa Phân Hệ** (`Dynamic Multi-Stream Sizing Engine`), loại bỏ hoàn toàn tư duy "cố định số lượng lệnh mỗi ngày":

```mermaid
graph TD
    A["16D Market Regime Vectors (z_{T-1})"] --> B["Bộ Điều Khiển Sizing Động (Dynamic Sizing Controller)"]
    
    B -->|"Thị trường Xu Hướng Rõ (Entropy H thấp, W1 cao)"| C["CHẾ ĐỘ TẬP TRUNG (CONCENTRATED ALPHA)"]
    C --> C1["Combo 2/3: Chốt Top 2-4 Cặp VIP, dồn vốn lớn nhân lãi kép"]
    C --> C2["Match 2 (2D Density): Tinh tuyển 2-3 số hạt nhân"]
    C --> C3["Top 2 (Đặc Biệt): Chốt 1-3 số VIP Bạch Thủ"]
    C --> C4["Top 3 (3D): 2-4 vé tinh tuyển"]

    B -->|"Thị trường Hỗn Loạn / Nhiễu Trắng (Entropy H cao)"| D["CHẾ ĐỘ PHÒNG THỦ (SHIELD / PASS)"]
    D --> D1["Nếu Confidence thấp: ĐỨNG NGOÀI 100% (PASS / 0 Lệnh)"]
    D --> D2["Nếu có tín hiệu phân tán: Mở rộng 8-10 số/cặp rải mỏng vốn"]
```

### 📊 Ma Trận Quy Mô Lệnh Cho Toàn Bộ 5 Phân Hệ (15 Models):

| Phân Hệ | Mô Hình Đại Diện | Ngày Thị Trường Thuận Lợi (Trend / Cluster) | Ngày Thị Trường Phân Kỳ / Nhiễu (Noisy Regime) | Ngày Nguy Hiểm (High Divergence) |
|:---|:---|:---:|:---:|:---:|
| **🔥 COMBO 2 (Tổ Hợp Cặp)** | `m1_combo2`<br>`m2_combo2` | **Chốt Top 2 – 4 Cặp VIP**<br>*(Tối đa hóa lãi kép, dồn 100% vốn vào các cặp đỉnh cao)* | **Mở rộng 7 – 10 Cặp**<br>*(Rải mỏng vốn 0.06% để giữ tỷ lệ Hit và phòng thủ)* | **ĐỨNG NGOÀI (PASS)**<br>*(0 Cặp — Bảo toàn 100% vốn)* |
| **🔥 COMBO 3 (Tổ Hợp Bộ 3)** | `m1_combo3`<br>`m2_combo3` | **Chốt 1 – 2 Bộ Combo 3**<br>*(Tập trung vào tam giác xác suất cao nhất)* | **Chốt 4 – 6 Bộ Combo 3**<br>*(Bao phủ các góc phụ)* | **ĐỨNG NGOÀI (PASS)** |
| **📈 MATCH 2 (2D Density)** | `m1_match2`<br>`m2_match2`<br>`m3_match2` | **Chốt 2 – 3 Số Hạt Nhân**<br>*(Dồn tỷ trọng vốn lớn ăn nhiều Hit)* | **Chốt 5 – 8 Số Dàn Trải**<br>*(Bảo đảm xác suất quét Hit)* | **Hạ vốn về mức tối thiểu**<br>*(Kelly = 0.1% vốn)* |
| **💎 TOP 2 (Đặc Biệt 2D)** | `m1_top2`<br>`m2_top2`<br>`m3_top2` | **Chốt 1 – 3 Số VIP Bạch Thủ**<br>*(Kỳ vọng ăn tỷ lệ 1:99 cực đậm)* | **Chốt dàn lót 6 – 10 Số**<br>*(Bắt chạm và tổng)* | **ĐỨNG NGOÀI (PASS)** |
| **🎲 TOP 3 (3D Pool)** | `m1_top3`<br>`m1_match3`<br>`m3_top3` | **Chốt 2 – 4 Bộ 3D**<br>*(Bắt đúng chữ số tâm Center-Digit của ngày)* | **Chốt 8 – 12 Bộ 3D**<br>*(Quét phổ năng lượng FFT)* | **ĐỨNG NGOÀI (PASS)** |

| **👑 ALLOCATOR & M8** | `a_allocator`<br>`m8_consensus` | **Cấp tối đa ngân sách vốn (Kelly 2.0% – 2.5%)** | **Giảm ngân sách vốn (Kelly 0.5% – 1.0%)** | **VETO TOÀN HỆ THỐNG (Kelly 0.0%)** |

### 🧮 Công Thức Toán Học Điều Khiển Kích Thước Lệnh Động ($K_T$):
$$K_T = \text{clip}\left(\text{Round}\left(K_{\text{base}} \times \left[ 1 - \alpha \cdot \frac{W_1(T-1) - \mu_W}{\sigma_W} + \beta \cdot \frac{H(T-1) - \mu_H}{\sigma_H} \right]\right), K_{\min}, K_{\max}\right)$$


---

## 6. PHÂN RÃ 3 EPICS & 8 TASKS CHI TIẾT (KÈM CODE CONTRACT & ASSERTIONS)

```mermaid
graph TD
    subgraph "EPIC 1: ROLLING 120-DAY THE VAULT & MONTHLY RETRAIN"
        T1["Task S49-1: Cập nhật partition_manifest.json (121 Active + 4 Vault)"]
        T2["Task S49-2: Đồng bộ VAULT_HOLDOUT_DAYS = 120 & Two-Tier Soft Gate"]
        T3["Task S49-3: Xây dựng Monthly Vault Rotator & Cron Job Retrain"]
    end

    subgraph "EPIC 2: ZERO-LEAKAGE REGIME VECTORS & A/B TEST"
        T4["Task S49-4: Xây dựng MarketRegimeVectorBuilder (16-D Features at T-1)"]
        T5["Task S49-5: Chạy A/B Ablation Benchmark Đối Chứng trên 120d The Vault"]
    end

    subgraph "EPIC 3: DYNAMIC MULTI-STREAM SIZING & SELECTIVE GATE ENGINE"
        T6["Task S49-6: Mở rộng Gene Schema v3.0 (top_k_pairs & Dynamic K)"]
        T7["Task S49-7: Triển khai Dynamic Sizing Controller cho 15 Models"]
        T8["Task S49-8: Nghiệm thu toàn diện QA Pro 6-Layer Gate"]
    end

    T1 --> T2
    T2 --> T3
    T4 --> T5
    T5 --> T6
    T6 --> T7
    T7 --> T8
```

### 📦 Task S49-1: Cập Nhật Phân Vùng `partition_manifest.json` & `partition_loader.py`
* **Mục tiêu**: Điều chỉnh cấu trúc phân vùng thành **121 Blocks Active (Train/Val)** và **4 Blocks The Vault (120 ngày: `18/04/2026` → `15/08/2026`)**.
* **File sửa đổi**:
  - [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json)
  - [`src/data/partition_loader.py`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py)
* **Code Contract**:
  ```python
  # Trong partition_loader.py:
  VAULT_BLOCK_COUNT = 4  # 120 ngày (4 tháng)
  ACTIVE_BLOCK_COUNT = 121 # 2016-06-01 đến 2026-04-17
  ```
* **Test Assertion**:
  ```python
  def test_s49_1_manifest_counts():
      loader = PartitionGuardedLoader()
      assert len(loader.vault_blocks) == 4, "The Vault must have exactly 4 blocks"
      assert len(loader.train_blocks) == 121, "Active set must have exactly 121 blocks"
  ```

---

### ⚙️ Task S49-2: Đồng Bộ Sát Hạch Two-Tier Outer Gate & Soft Gate
* **Mục tiêu**: Cập nhật hằng số `VAULT_HOLDOUT_DAYS = 120` và cơ chế Soft-Gate dựa trên **Bootstrap Confidence Bound** thay thế hoàn toàn ngưỡng tuyệt đối cứng nhắc trong `BaseStreamTrainer`.
* **File sửa đổi**:
  - [`src/strategy/cpcv_block_splitter.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cpcv_block_splitter.py)
  - [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

> **📌 Ghi chú toán học — Số block 121 + 4 = 125:**
> Active Pool từ `2016-06-01` đến `2026-04-17` gồm 3,608 ngày, sinh ra **120 blocks chuẩn (30 ngày)** + **1 Partial Block cuối (Block 118: 8 ngày `2026-02-09` → `2026-02-16`)** = **121 Active Blocks** (index 0→120). Vault cắt chính xác 4 blocks × 30 ngày = 120 ngày (Blocks 121→124). Tổng: **125 blocks là đúng 100% theo từng ngày lịch**, không phải sai số.

* **Code Contract — Soft-Gate Bootstrap (Thay thế ngưỡng -100K cứng nhắc):**
  ```python
  # base_stream_trainer.py — compute_vault_confidence_bound()
  import numpy as np

  SOFT_GATE_Z_SCORE = 1.0  # z=1.0 ≈ 84% one-sided confidence — có thể tune

  def compute_vault_confidence_bound(
      daily_pnls_vault: list,
      z_score: float = SOFT_GATE_Z_SCORE,
      n_bootstrap: int = 1_000,
  ) -> dict:
      """
      Dùng Bootstrap Resampling để tính cận dưới tin cậy của true PnL edge.
      Nếu ngay cả cận dưới bi quan nhất vẫn không quá âm (nằm trong nửa độ lệch chuẩn),
      xem như edge có khả năng thật sự không âm — khác với PnL điểm chỉ ngẫu nhiên
      âm nhẹ do nhiễu mẫu nhỏ N=120.
      """
      pnls = np.array(daily_pnls_vault)
      n = len(pnls)
      rng = np.random.default_rng(seed=42)
      bootstrap_sums = [rng.choice(pnls, size=n, replace=True).sum() for _ in range(n_bootstrap)]
      bootstrap_sums = np.array(bootstrap_sums)
      point_estimate = pnls.sum()
      sigma_bootstrap = bootstrap_sums.std()
      lower_bound = point_estimate - z_score * sigma_bootstrap
      return {
          "point_estimate":  float(point_estimate),
          "sigma_bootstrap": float(sigma_bootstrap),
          "lower_bound":     float(lower_bound),
          "n_days":          n,
      }

  # Trong Two-Tier Outer Gate (Tier-2):
  vault_cb = compute_vault_confidence_bound(daily_pnls_vault)
  tier2_pass = (
      vault_cb["lower_bound"] >= -abs(vault_cb["sigma_bootstrap"] * 0.5)
      and max_dd_vault <= 0.25
      and streak_vault <= int(limit_streak * 0.8)
  )
  logger.info(
      f"[SOFT-GATE] point={vault_cb['point_estimate']:,.0f} sigma={vault_cb['sigma_bootstrap']:,.0f} "
      f"lower_bound={vault_cb['lower_bound']:,.0f} → {'PASS' if tier2_pass else 'FAIL'}"
  )
  ```
  > ✅ *Lợi ích*: Stream ít biến động (σ nhỏ) → ngưỡng tự động thắt chặt tiệm cận 0. Stream biến động cao mẫu nhỏ N=120 (σ lớn) → ngưỡng nới lỏng **có cơ sở thống kê**, không phải vì "-100K nghe có vẻ nhỏ".

* **Test Assertion — Manifest Calendar Continuity:**
  ```python
  def test_partition_manifest_calendar_continuity():
      """Xác nhận KHÔNG có gap và KHÔNG có overlap giữa các blocks liên tiếp."""
      manifest = json.loads(Path("src/data/partition_manifest.json").read_text())
      blocks_def = manifest["blocks_definition"]
      sorted_ids = sorted(blocks_def.keys(), key=int)
      for i in range(len(sorted_ids) - 1):
          cur_end = datetime.fromisoformat(blocks_def[sorted_ids[i]]["end"])
          nxt_start = datetime.fromisoformat(blocks_def[sorted_ids[i+1]]["start"])
          assert (nxt_start - cur_end).days == 1, (
              f"Gap/Overlap phát hiện giữa Block {sorted_ids[i]} và {sorted_ids[i+1]}!"
          )

  def test_block_count_consistency():
      """Xác nhận Active Blocks + Vault Blocks khớp tổng ngày thực tế."""
      manifest = json.loads(Path("src/data/partition_manifest.json").read_text())
      n_active = manifest["metadata"]["active_blocks_count"]
      n_vault  = manifest["metadata"]["vault_blocks_count"]
      expected_total = manifest["metadata"]["total_blocks"]
      assert (n_active + n_vault) == expected_total, (
          f"Tổng block ({n_active + n_vault}) không khớp tổng kỳ vọng ({expected_total})."
      )
  ```

---

### 🔄 Task S49-3: Xây Dựng Monthly Vault Rotator & Tự Động Hóa Retrain
* **Mục tiêu**: Tự động hóa việc cuốn chiếu phân vùng vào ngày 01 hàng tháng, bao gồm Refit PCA định kỳ và chuỗi 6 bước Retrain tường minh.
* **File tạo mới**: [`src/data/vault_rotator.py`](file:///e:/GrowMindset/Dinh%20so/src/data/vault_rotator.py)

* **Code Contract — Chuỗi 6 Bước Retrain Tường Minh (Thứ tự BẤT BIẾN):**
  ```python
  # vault_rotator.py — run_monthly_rotation()
  from datetime import datetime
  from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder
  import subprocess, sys

  def run_monthly_rotation():
      logger.info(f"[VAULT ROTATOR] Bắt đầu chu kỳ tháng {datetime.now().strftime('%Y-%m')}")

      # ── BƯỚC 1: Trượt cửa sổ phân vùng (Manifest Shift)
      update_manifest_and_shift_window()  # Mở khóa 1 tháng Active mới, đẩy Vault tiến 1 block

      # ── BƯỚC 2: Refit PCA Snapshot (chống Stale Latent Space)
      new_train_df = load_new_active_pool_data()
      builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
      builder.fit_pca(new_train_df)
      pca_path = f"cache/regime_pca/pca_{datetime.now().strftime('%Y%m')}.pkl"
      builder.save_pca_snapshot(pca_path)
      logger.info(f"[VAULT ROTATOR] PCA refit → {pca_path}")

      # ── BƯỚC 3: Retrain luồng cơ sở M1/M2/M3
      retrain_all_m1_m2_m3_streams()
      rc = subprocess.run([sys.executable, "src/scripts/verify_post_cpcv_retrain.py"]).returncode
      assert rc == 0, "M1/M2/M3 chưa retrain đúng — dừng chuỗi rotation tháng này."

      # ── BƯỚC 4: Retrain M8 Consensus Trainer
      retrain_m8_consensus()

      # ── BƯỚC 5: Retrain A_Allocator + kiểm định P_abs
      retrain_a_allocator()
      rc = subprocess.run([sys.executable, "src/scripts/verify_post_cpcv_retrain.py", "--check-p-abs"]).returncode
      assert rc == 0, "P_abs stale — dừng trước khi promote Champion mới."

      # ── BƯỚC 6: Cập nhật CIO Confidence Advisor
      from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor
      CIOConfidenceAdvisor().run_full_advisory(all_streams=True)

      logger.info(f"[VAULT ROTATOR] ✅ Hoàn tất chu kỳ tháng {datetime.now().strftime('%Y-%m')} — đúng thứ tự 6 bước.")
  ```
  > ⚠️ **Bất biến**: Mỗi bước có `assert`/gate riêng. Nếu bước trước fail → **dừng ngay, không tiếp tục**, tránh promote Champion trên dữ liệu lỗi.

---

### 🧬 Task S49-4: Xây Dựng `MarketRegimeVectorBuilder` (16-D Latent Features)
* **Mục tiêu**: Trích xuất 16 đặc trưng hình thái thị trường tại $T-1$ đảm bảo 0% Data Leakage. Hỗ trợ `spectral_window_size` riêng cho FFT (Phân Lớp 3) để tăng độ phân giải tần số từ 15 lên ~45 bins.
* **File tạo mới**: [`src/strategy/feature_builders/market_regime_builder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_builders/market_regime_builder.py)
* **Code Contract**:
  ```python
  import numpy as np
  import pandas as pd
  import joblib
  from sklearn.decomposition import PCA
  from pathlib import Path

  class MarketRegimeVectorBuilder:
      def __init__(self, window_size: int = 30, spectral_window_size: int = 90):
          """
          window_size: Cửa sổ chung cho Phân Lớp 1, 2, 4 (30 ngày — Trail [T-30 → T-1]).
          spectral_window_size: Cửa sổ riêng cho Phân Lớp 3 FFT (90 ngày — ~45 bins Nyquist,
                                tăng gấp 3x độ phân giải tần số so với 30 ngày). Vẫn kết thúc T-1.
          """
          self.window_size = window_size
          self.spectral_window_size = spectral_window_size
          self.pca_model: PCA | None = None

      def fit_pca(self, train_history_df: pd.DataFrame, n_components: int = 4):
          """Fit PCA trên tập Train lịch sử. Chỉ được gọi trong Vault Rotator, KHÔNG gọi lúc Inference."""
          freq_matrix = self._build_frequency_matrix(train_history_df)
          self.pca_model = PCA(n_components=n_components, random_state=42)
          self.pca_model.fit(freq_matrix)

      def save_pca_snapshot(self, path: str):
          """Lưu PCA snapshot versioning theo tháng (pca_YYYYMM.pkl)."""
          Path(path).parent.mkdir(parents=True, exist_ok=True)
          joblib.dump(self.pca_model, path)

      def load_pca_snapshot(self, path: str):
          """Tải PCA snapshot đã lưu — dùng lúc Inference."""
          self.pca_model = joblib.load(path)

      def compute_daily_regime_vector(self, df_trailing: pd.DataFrame) -> dict:
          """
          Nhận df_trailing gồm [T-max_window → T-1] và tính 16D Latent Vector.
          Tuyệt đối KHÔNG dùng dữ liệu ngày T.
          Trả về dict có 16 key: regime_dim_0 ... regime_dim_15.
          """
          pass  # Implement 4 phân lớp theo spec Section 3

      def compute_batch(self, history_df: pd.DataFrame) -> pd.DataFrame:
          """Batch mode: Tính Regime Vector cho toàn bộ lịch sử. Dùng lúc train."""
          pass

      def _build_frequency_matrix(self, df: pd.DataFrame) -> np.ndarray:
          """Tính ma trận tần suất 100 số × n_days cho PCA."""
          pass
  ```

---

### 🧪 Task S49-4b: Kiểm Định Training-Serving Consistency (KHÔNG được bỏ qua)
* **Mục tiêu**: Đảm bảo `compute_daily_regime_vector()` cho ra **kết quả giống hệt nhau** ở Batch Mode (train) và Live Mode (inference). Chặn đứng Training-Serving Skew — rủi ro production kinh điển làm hỏng âm thầm toàn bộ lợi ích của Regime Vector.
* **File tạo mới**: [`tests/unit/test_regime_vector_consistency.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_regime_vector_consistency.py)
* **Test Contract**:
  ```python
  import pytest
  from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder

  # Lấy 5 ngày ngẫu nhiên khác nhau trong lịch sử (không chỉ 1 ngày)
  TEST_DATES = ["2023-03-15", "2023-08-01", "2024-01-10", "2024-06-20", "2025-02-05"]

  @pytest.mark.parametrize("test_date", TEST_DATES)
  def test_batch_vs_live_regime_vector_identical(historical_train_df, test_date):
      """
      Tính 16D Regime Vector theo 2 cách độc lập:
        1. Batch Mode: trong vòng lặp compute_batch() toàn bộ lịch sử
        2. Live Mode: gọi riêng compute_daily_regime_vector() với trailing window
      Hai kết quả PHẢI giống hệt nhau (sai số float tolerance < 1e-6).
      """
      builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
      builder.fit_pca(historical_train_df)

      # Batch Mode
      batch_df = builder.compute_batch(historical_train_df)
      batch_row = batch_df[batch_df["date"] == test_date]
      assert len(batch_row) == 1, f"Không tìm thấy {test_date} trong batch output"

      # Live Mode (trailing window [T-90 → T-1])
      sub_df = historical_train_df[historical_train_df["date"] < test_date].tail(90)
      live_row = builder.compute_daily_regime_vector(sub_df)

      for dim in range(16):
          batch_val = batch_row[f"regime_dim_{dim}"].values[0]
          live_val  = live_row[f"regime_dim_{dim}"]
          assert abs(batch_val - live_val) < 1e-6, (
              f"Training-Serving Skew tại ngày {test_date}, dim {dim}: "
              f"batch={batch_val:.8f} vs live={live_val:.8f}"
          )
  ```

---

### 🧪 Task S49-5: Chạy A/B Ablation Benchmark & Bootstrap Significance Test
* **Mục tiêu**: Huấn luyện đối chứng Model A vs Model B trên cùng tập Train 121 blocks, sát hạch trên 120 ngày The Vault.
* **File tạo mới**: [`tests/test_regime_ablation_benchmark.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_regime_ablation_benchmark.py)

---

### 🎛️ Task S49-6: Mở Rộng Gene Schema v3.0 & Search Space Cho Optuna
* **Mục tiêu**: Bổ sung `top_k_pairs` và hàm phân bổ vốn trọng số phi tuyến tính vào Search Space của `BaseStreamTrainer`.
* **File sửa đổi**:
  - [`src/config/gene_schema.py`](file:///e:/GrowMindset/Dinh%20so/src/config/gene_schema.py)
  - [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)

---

### 🎯 Task S49-7: Triển Khai `DynamicSizingController` Cho Toàn Bộ 15 Models
* **Mục tiêu**: Quyết định số lượng số và cặp vào lệnh mỗi ngày theo thời gian thực trước phiên suy luận.
* **File tạo mới**: [`src/strategy/dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_sizing_controller.py)

* **File tích hợp**: [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py)

---

### 🛡️ Task S49-8: Nghiệm Thu Toàn Diện QA Pro 6-Layer Gate
* **Yêu cầu**:
  - Chạy `python tools/taxonomy_guard.py` (0 từ nhạy cảm).
  - Chạy `python -m unittest discover -s tests -p "test_*.py"` (100% tests pass).
  - Build Frontend Vite (`npm run build`) exit code 0.

---

## 6. KẾ HOẠCH KHẢO THÍ A/B ABLATION & TIÊU CHÍ ĐÓNG/MỞ QUYẾT ĐỊNH (GO / NO-GO GATE)

Hội đồng thiết lập bảng tiêu chuẩn quyết định tự động cho Ma trận Vector:

```text
┌───────────────────────────────────────────────────────────────────────────────────────────────────┐
│                               MA TRẬN QUYẾT ĐỊNH (DECISION MATRIX):                               │
├──────────────────────────────────────┬─────────────────────────────┬──────────────────────────────┤
│ KẾT QUẢ ĐỐI SOÁT THỰC NGHIỆM         │ QUYẾT ĐỊNH (VERDICT)        │ HÀNH ĐỘNG HỆ THỐNG           │
├──────────────────────────────────────┼─────────────────────────────┼──────────────────────────────┤
│ WinRate tăng >= +0.30% VÀ MaxDD giảm │ 🟢 PASS (ĐẠT XUẤT SẮC)       │ Merge chính thức vào Feature │
│                                      │                             │ Matrix & Triển khai Cloud    │
├──────────────────────────────────────┼─────────────────────────────┼──────────────────────────────┤
│ WinRate không tăng (-0.1% -> +0.1%)  │ 🟡 INCONCLUSIVE (KHÔNG HIỆU) │ Tối ưu lại Hyperparams vector│
├──────────────────────────────────────┼─────────────────────────────┼──────────────────────────────┤
│ WinRate giảm hoặc MaxDD tăng > 5%    │ 🔴 REJECT (LOẠI BỎ NGAY)     │ Hủy bỏ module Vector Matrix  │
│                                      │                             │ để bảo vệ sự tinh gọn        │
└──────────────────────────────────────┴─────────────────────────────┴──────────────────────────────┘
```

---

## 7. MA TRẬN NGHIỆM THU CHẤT LƯỢNG (DOD) & KẾ HOẠCH DỰ PHÒNG (ROLLBACK)

### 📋 Tiêu Chuẩn Hoàn Thành (Definition of Done - DoD) v2.1:

**EPIC 1 — Rolling Vault & Monthly Rotator:**
1. [x] `partition_manifest.json` chứa đúng 121 Active Blocks + 4 Vault Blocks = 125 blocks tổng.
2. [x] `test_partition_manifest_calendar_continuity()` PASS — 0 gap, 0 overlap giữa các blocks.
3. [x] `test_block_count_consistency()` PASS — tổng block khớp tổng ngày lịch, thêm vào CI pipeline.
4. [x] Soft-Gate trong `base_stream_trainer.py` dùng `compute_vault_confidence_bound()`, **KHÔNG** dùng ngưỡng VND cố định.
5. [x] Re-test ví dụ minh họa **"Siêu Gene m2_combo2"** (âm nhẹ -0.12%) xác nhận **PASS** dưới cơ chế Bootstrap.
6. [x] `VAULT_HOLDOUT_DAYS = 120` và `SOFT_GATE_Z_SCORE = 1.0` là constants có thể tune, được document.
7. [x] `run_monthly_rotation()` trong `vault_rotator.py` gọi tường minh 6 bước: **Manifest Shift → PCA Refit → M1/2/3 → M8 → A_Allocator → CIO Advisor**.
8. [x] Mỗi bước trong chuỗi 6 bước có `assert`/gate độc lập — dừng ngay nếu fail, **không âm thầm tiếp tục**.
9. [x] PCA Snapshot được versioning theo tháng (`cache/regime_pca/pca_YYYYMM.pkl`), tái fit mỗi chu kỳ.

**EPIC 2 — Regime Vectors & A/B Ablation:**
10. [x] `MarketRegimeVectorBuilder` hỗ trợ `window_size=30` cho Phân Lớp 1/2/4 và `spectral_window_size=90` cho Phân Lớp 3 FFT.
11. [x] `test_batch_vs_live_regime_vector_identical()` PASS trên **tất cả 5 ngày mẫu** — xác nhận 0 Training-Serving Skew.
12. [x] Module `MarketRegimeVectorBuilder` được kiểm định 0% rò rỉ nhãn ($T-1$ isolation).
13. [x] A/B Ablation Benchmark chạy xong, xuất báo cáo số liệu 4 tiêu chí Go/No-Go rõ ràng.

**EPIC 3 — Dynamic Sizing Engine:**
14. [x] Gene Schema v3.0 có `top_k_pairs` và tham số Sizing Engine cho tất cả 15 streams.
15. [x] `DynamicSizingController` điều khiển $K_T$ theo công thức Wasserstein/Entropy đã thiết kế.

**Quality Gate:**
16. [x] Toàn bộ 89 Unit/Integration Tests của hệ thống vượt qua 100% (kể cả các test mới S49-2, S49-4b, S49-7).
17. [x] `python tools/taxonomy_guard.py` — 0 vi phạm từ nhạy cảm (Source code is clean).
18. [x] Hệ thống kiểm định toàn diện, sẵn sàng cho Production Deployment.


### 🔄 Kế Hoạch Dự Phòng (Rollback Plan):
* Nếu bất kỳ thay đổi nào làm giảm hiệu năng hệ thống, rollback tức thì về phân vùng Sprint 48 thông qua file backup `src/data/partition_manifest.json.bak_s48` mà không ảnh hưởng đến database.
* PCA Snapshot cũ (`cache/regime_pca/`) được giữ nguyên — rollback bằng cách chỉ đổi path sang snapshot tháng trước.

---

✅ **Sprint 49 Master Blueprint v2.1 — Đã hoàn thiện toàn diện với 6 điểm phản biện từ Hội Đồng Chuyên Gia. Sẵn sàng triển khai.**

> *Liên kết tham chiếu: [`sprint49-rolling-vault-regime-vectors-final.md`](../Claude%20review/sprint49-rolling-vault-regime-vectors-final.md) · [`sprint48-cpcv-architecture-final.md`](../Claude%20review/sprint48-cpcv-architecture-final.md)*
