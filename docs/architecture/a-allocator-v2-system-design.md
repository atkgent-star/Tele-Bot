---
title: A_Allocator V2 System Design & Multi-Stream ML Architecture
description: Thiết kế kiến trúc phân hệ phân bổ vốn định lượng A_Allocator V2, điều phối đa luồng, mô hình hóa toán học Shannon Entropy và cơ chế bảo vệ Soft-Gate
keywords: [a-allocator-v2, multi-stream, shannon-entropy, endogenous-divergence, soft-gate, staging-quarantine]
robots: index, follow
---

# 🏛️ A_Allocator V2: Multi-Stream ML Architecture & Capital Governance
### (Hệ Thống Phân Bổ Vốn Định Lượng Đa Luồng & Bộ Điều Khiển Đòn Bẩy Tối Cao)

> **Metadata**:
> - **Module**: Module A (Stream Allocator & Capital Orchestrator)
> - **Source Paths**: [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py), [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py), [`src/strategy/dynamic_leverage_policy.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_leverage_policy.py)
> - **Phiên Bản**: V2.13.2 (INF-2 Fixed, M8 NaN Cleaned & Soft-Gate Certified)
> - **Ngày Ban Hành**: 2026-09-14
> - **Chuẩn Tuân Thủ**: ABI v2.1+ / Contract `FEAT-A-ALL-ML`

---

## ⚡ 1. Tóm Tắt Nhanh (Quick Reference)

::: tip 💡 TỔNG QUAN HỆ THỐNG
A_Allocator V2 đóng vai trò **Bộ Chỉ Huy Tối Cao (Unified Commander)** trong hệ thống Định Số. Nó hợp nhất tín hiệu xác suất từ 6 luồng chuyên biệt (Match2, Top2, Combo2, Combo3, Combo4, BacNho) thành một **Ma Trận Đồng Thuận (Consensus Tensor 100x6)**, tính toán độ hỗn loạn Entropy và độ phân kỳ nội sinh thực tế để điều tiết đòn bẩy thông minh (Dynamic Leverage) và phân bổ vốn theo công thức Kelly đa chiều.
*(Ghi chú v2.13.2: Đã khắc phục triệt để lỗi INF-2 serialization numpy, loại bỏ cột M8 NaN features, và chứng thực Two-Tier Soft-Gate).*
:::

| Đặc Tính | Cơ Chế Cũ (V1 Legacy) | Cơ Chế V2 Hiện Tại (Real ML) |
|:---|:---|:---|
| **Bộ Tạo Tín Hiệu** | Hàm sóng sin giả lập `np.sin()` + mock proba 0.5 | `run_allocator()` trong `model_inference.py` tải model Champion thực |
| **Đối Soát Kết Quả** | Nhãn đơn nhị phân hoặc mock pnl 10.0 | Khai thác toàn diện 27 giải (`DailyDraw.all_prizes`) |
| **Độ Đo Entropy** | Giá trị hằng số cứng $6.10$ | Shannon Entropy thực tế: $H = -\sum p \log_2 p \approx 6.64$ |
| **Độ Đo Phân Kỳ** | Tham số cứng tĩnh | Phân kỳ nội sinh xuyên luồng (Endogenous Divergence) |
| **Cấu Hình Policy** | Tham số hardcode trong code | Tiêm động từ `PolicyGene` (Học qua Bayesian WFO) |
| **Nạp Nguồn Vốn** | Hardcode $100{,}000{,}000$ VNĐ | Đọc động từ `config/bankroll.json` hoặc cache live |
| **Cơ Chế Sát Hạch** | Ghi đè trực tiếp `models_champion/` | Soft-Gate 2 tầng + Xuất `models_champion/MB_a_allocator_v2_threshold.json` |

---

## 🏗️ 2. Mô Hình Kiến Trúc 4 Tầng (Four-Layer Pipeline)

```mermaid
flowchart TD
    subgraph L1["Tầng 1: Thu Hoạch Tín Hiệu Thật (Harvester Layer)"]
        M1[Match2 Champion] --> HARV["run_allocator() trong model_inference.py"]
        M2[Top2 Champion] --> HARV
        M3[Combo2-4 Champions] --> HARV
        DB[(DailyDraw 27 Giải Thực)] --> HARV
    end

    subgraph L2["Tầng 2: Xử Lý Tensor & Độ Đo Thông Tin (Information Theory Layer)"]
        HARV --> TENSOR["Consensus Tensor 100 x 6"]
        TENSOR --> ENTROPY["Shannon Entropy: H = -sum(p * log2(p))"]
        TENSOR --> DIVERG["Endogenous Divergence: mean(std(Tensor, axis=stream))"]
    end

    subgraph L3["Tầng 3: Tối Ưu Tổ Hợp & Đòn Bẩy Động (Policy Engine Layer)"]
        ENTROPY --> COMB["Combinatorial Solver: Weighted Scores"]
        DIVERG --> DLEVP["DynamicLeveragePolicy (Injected PolicyGene)"]
        COMB --> ALLOC["Multi-Stream Kelly Allocation"]
        DLEVP --> ALLOC
    end

    subgraph L4["Tầng 4: Sát Hạch & Cách Ly An Toàn (Gate & Governance Layer)"]
        ALLOC --> SIM["simulate_single_day() 27-Prize Payoff"]
        SIM --> GATE["Two-Tier Soft-Gate: Sharpe >= 0.70, MaxDD <= 0.35, DSR >= 0.85"]
        GATE -->|ĐẠT CHUẨN| PROM["models_champion/MB_a_allocator_v2_threshold.json"]
        GATE -->|KHÔNG ĐẠT| QUAR["models_champion/staging/gate_fail/"]
    end
```

### Diễn giải luồng dữ liệu (Text Fallback for LLM/Screen Readers)
1. **Tầng 1 (Harvester)**: Nạp các mô hình Champion hiện hữu của từng stream từ `models_champion/`. Bộ nhớ đệm suy luận thực tế được dựng qua `run_allocator()` song song với dữ liệu 27 giải thưởng thực tế từ bảng `DailyDraw`.
2. **Tầng 2 (Information Theory)**: Xây dựng tensor đồng thuận kích thước $100 \times 6$. Tính toán Shannon Entropy toán học và độ phân kỳ nội sinh.
3. **Tầng 3 (Policy Engine)**: Tiêm bộ gen chiến lược `PolicyGene` vào `DynamicLeveragePolicy`. Kết hợp điểm số tổ hợp và kiểm soát tỷ lệ đòn bẩy hiệu dụng (Effective Exposure).
4. **Tầng 4 (Gate & Governance)**: Chạy mô phỏng PnL thực tế với 27 giải thưởng. Đánh giá Two-Tier Soft-Gate. Nếu đạt chuẩn $\rightarrow$ thăng hạng xuất bản `models_champion/MB_a_allocator_v2_threshold.json`; nếu trượt $\rightarrow$ cách ly sang `staging/gate_fail/`.

---

## 📐 3. Cơ Sở Toán Học & Công Thức Định Lượng

### 3.1. Ma Trận Đồng Thuận (Consensus Tensor)
Với mỗi ngày $t$, ma trận đồng thuận $\mathbf{T}_t \in [0, 1]^{100 \times 6}$ được thiết lập:
$$\mathbf{T}_t[n, s] = P(\text{Số } n \text{ xuất hiện tại luồng } s \text{ vào ngày } t)$$
trong đó $n \in \{0, 1, \dots, 99\}$ và $s \in \{\text{match2}, \text{top2}, \text{combo2}, \dots\}$.

### 3.2. Shannon Entropy Tổ Hợp (Mathematical Entropy)
Chuẩn hóa tổng xác suất của 100 số về phân phối xác suất hợp lệ:
$$q_n = \frac{\bar{P}_n}{\sum_{j=0}^{99} \bar{P}_j} \quad \text{với} \quad \bar{P}_n = \sum_{s=1}^6 w_s \mathbf{T}_t[n, s]$$
Chỉ số Shannon Entropy tính bằng đơn vị bits:
$$H(Q) = -\sum_{n=0}^{99} q_n \log_2(q_n)$$
* **Ý nghĩa định lượng**: Đối với 100 số phân phối đều hoàn toàn ($q_n = 0.01$), Entropy cực đại:
  $$H_{\max} = \log_2(100) \approx 6.643856 \text{ bits}$$
* Khi $H(Q) < \text{entropy\_threshold}$ (thường từ $5.5 - 6.2$ bits), hệ thống phát hiện thị trường xuất hiện sự tập trung thông tin mạnh (High Information Clustering) $\rightarrow$ Tăng đòn bẩy.

### 3.3. Độ Phân Kỳ Nội Sinh (Endogenous Divergence)
Độ lệch quan điểm giữa các luồng dự báo độc lập được tính nội sinh trực tiếp từ tensor:
$$\mathcal{D}_t = \frac{1}{100} \sum_{n=0}^{99} \sigma_s\left(\mathbf{T}_t[n, :]\right)$$
trong đó $\sigma_s$ là độ lệch chuẩn mẫu xuyên suốt 6 luồng dự báo. Nếu $\mathcal{D}_t > \text{divergence\_threshold}$, các luồng có xung đột tín hiệu nghiêm trọng $\rightarrow$ `DynamicLeveragePolicy` tự động kích hoạt chế độ phòng thủ `DEFENSIVE` hoặc `NO_TRADE`.

### 3.4. Trích Xuất & Tính Toán PnL 27 Giải Thưởng Thực
Không sử dụng xấp xỉ nhị phân, hệ thống đếm tần suất xuất hiện thực tế của số $n$ trong 27 giải mở thưởng miền Bắc:
$$c_n = \sum_{k=1}^{27} \mathbb{I}\left(\text{prize}_k \pmod{100} = n\right)$$
Lợi nhuận ròng (Net PnL) của lệnh phân bổ trên số $n$ với vốn Allocate $S_n$ và tỷ lệ hoàn trả $R$:
$$\text{PnL}_n = \begin{cases} S_n \times (c_n \times R - 1) & \text{nếu } c_n > 0 \\ -S_n & \text{nếu } c_n = 0 \end{cases}$$
* **Tỷ lệ hoàn trả $R = 70$**: Trong thể thức Match miền Bắc (bao Combo 2 số cuối), Hit 1 đơn vị Allocate nhận về 70 đơn vị (lãi ròng 69 sau khi khấu trừ vốn Allocate). Do đó với $c_n$ nháy Hit và vốn Allocate $S_n$:
  $$\text{PnL}_n = S_n \times (c_n \times 70 - 1)$$
Cơ chế này mô phỏng chính xác hiện tượng "về nhiều nháy" (Multiple Hits) trong thực tế.

---

## 🛡️ 4. Quy Chuẩn Two-Tier Soft-Gate & Staging Quarantine

Nhằm triệt tiêu Overfitting và hiện tượng ghi đè làm hỏng model tốt trước đó, `AAllocatorTrainer` áp dụng quy trình kiểm định 2 tầng:

```mermaid
graph LR
    GENE[Candidate PolicyGene] --> TIER1{Tier 1 Soft-Gate}
    TIER1 -->|Sharpe < 0.70 OR MaxDD > 0.35 OR WinRate < 0.40 OR PnL <= 0| FAIL[Cách Ly: models_champion/staging/gate_fail/]
    TIER1 -->|PASS| TIER2{Tier 2 Gate: DSR >= 0.85}
    TIER2 -->|FAIL| FAIL
    TIER2 -->|PASS| PROM[Thăng Hạng: models_champion/a_allocator_champion.json]
```

### Tiêu Chí Sát Hạch Chi Tiết
| Tầng Sát Hạch | Chỉ Số Kiểm Định | Ngưỡng Tối Thiểu | Mục Đích Bảo Vệ |
|:---|:---|:---:|:---|
| **Tier 1** | Annualized Sharpe Ratio | $\ge 0.70$ | Đảm bảo hiệu suất sinh lời vượt trội so với rủi ro |
| **Tier 1** | Maximum Drawdown (MaxDD) | $\le 0.35$ | Khống chế sụt giảm tài khoản không quá 35% |
| **Tier 1** | Win Rate (Tỷ lệ ngày thắng) | $\ge 0.40$ | Tránh hiện tượng thắng ít phiên lớn nhưng thua triền miên |
| **Tier 1** | Total Net PnL | $> 0$ VNĐ | Bắt buộc hệ thống phải tạo ra giá trị gia tăng dương |
| **Tier 2** | Deflated Sharpe Ratio (DSR) | $\ge 0.85$ | Khử xác suất may mắn ngẫu nhiên do tìm kiếm Bayes |

::: danger ⚠️ NGUYÊN TẮC BẢO VỆ FOLDER CHAMPION
Tuyệt đối không sử dụng `shutil.copytree` bừa bãi hoặc ghi đè trực tiếp vào thư mục `models_champion/` khi gene chưa được Two-Tier Gate đóng dấu PASS. Mọi gene thử nghiệm hoặc không đạt chuẩn phải được cách ly vào thư mục phụ `models_champion/staging/gate_fail/` kèm báo cáo chi tiết nguyên nhân trượt gate.
:::

---

## 🔗 5. Liên Kết & Tài Liệu Kế Thừa (Cross-References)

1. [`system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) — Kiến trúc tổng thể hệ thống Định Số v2.12.0.
2. [`trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) — Tài liệu tham chiếu API cho các hàm và lớp của Module A.
3. [`sop-a-allocator-v2-governance.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-a-allocator-v2-governance.md) — Quy trình chuẩn vận hành huấn luyện và phân bổ vốn thực chiến.
4. [`requirement-contract.json`](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract.json) — Hợp đồng nghiệm thu `FEAT-A-ALL-ML`.
