---
title: Combo Stream Dual-Layer Architecture & Combinatorial Inversion
description: Đặc tả kiến trúc 2 lớp và toán học tổ hợp ngược cho siêu tham số thr_pct trong các phân hệ Combo Streams (CB2, CB3)
keywords: [combo-stream, dual-layer, inverse-comb, thr-pct, dynamic-sizing, quant-ml, dinhso]
author: DinhSo Quant Architecture Council
version: v1.0.0
status: APPROVED
created_at: 2026-09-09
updated_at: 2026-09-09
---

# 🧬 Kiến Trúc 2 Lớp & Toán Tổ Hợp Ngược Cho Combo Streams
### (Combo Stream Dual-Layer Architecture & Combinatorial Inversion)

> **Metadata Mục Tiêu Cốt Lõi**:
> Tài liệu này chuẩn hóa toàn bộ nền tảng toán học, cơ chế biểu diễn dữ liệu 2 lớp (Dual-Layer Representation) và ma trận tích hợp đa hệ thống cho các luồng chơi tổ hợp (Combo 2, Combo 3). Nó giải quyết triệt để nghịch lý phân vị Optuna, bảo đảm khả năng tìm kiếm số lượng vé mục tiêu chính xác theo ngày và ngăn ngừa mọi đứt gãy tương thích trong hệ thống.

---

## 📌 1. Bối Cảnh & Nghịch Lý Phân Vị (Root Problem)

### 1.1. Nghịch lý trong thiết kế cũ
Trước Sprint 54, siêu tham số `thr_pct` được dùng chung cho tất cả các stream với định nghĩa là **phân vị xác suất (percentile)** trong khoảng $[0, 99]$:
$$\text{Threshold Value} = \text{Percentile}(P, \text{thr\_pct})$$

Trong các luồng đơn lẻ như `match2` (chọn ra các con số có xác suất cao nhất) hoặc `top2`, phân vị xác suất hoạt động rất tốt. Tuy nhiên, đối với luồng **Combo (Vé tổ hợp / Combo)**:
1. **Lệch phân phối tổ hợp**: Khi Optuna tìm ra $\text{thr\_pct} \in [90, 99]$, số lượng con số thỏa mãn ngưỡng có thể dao động từ 1 đến 10 số. 
2. **Số lượng vé bùng nổ theo cấp số nhân**: Số lượng cặp vé thực tế Allocate ra là một hàm tổ hợp bậc 2 hoặc bậc 3:
   $$N_{\text{vé}} = C(N_{\text{số}}, k) = \frac{N_{\text{số}}!}{k!(N_{\text{số}} - k)!}$$
   * Nếu $N_{\text{số}} = 2 \implies 1$ cặp.
   * Nếu $N_{\text{số}} = 4 \implies 6$ cặp.
   * Nếu $N_{\text{số}} = 6 \implies 15$ cặp.
   * Nếu $N_{\text{số}} = 10 \implies 45$ cặp!
3. **Hardcode `max_k = 4` gây méo mó**: Để hạn chế cháy vốn, code cũ đã hardcode cắt Top-4 số (`max_k = 4`). Việc này vô hiệu hóa nỗ lực tối ưu hóa của Optuna: Dù Optuna chọn phân vị nào thì xuống database vẫn chỉ lấy tối đa 4 số (tức 6 cặp), làm mất tính độc lập và thích ứng theo vốn thực tế.
4. **Nghịch lý 1 số đơn lẻ**: Khi Optuna chọn phân vị quá cao (ví dụ 99%), chỉ có 1 con số vượt ngưỡng. Một con số đơn lẻ không thể tạo thành một cặp vé Combo 2, dẫn đến 0 lệnh được sinh ra nhưng model vẫn có thể bị tính toán sai lệch PnL.

---

## 🧮 2. Cơ Sở Toán Học: Tổ Hợp Ngược (Combinatorial Inversion)

Để trao quyền hoàn toàn cho Machine Learning tự quyết định số lượng vé Allocate mỗi ngày dựa trên PnL và tỷ lệ hoàn vốn (Payout), hệ thống chuyển đổi định nghĩa `thr_pct` trong Combo streams thành **Số vé mục tiêu mỗi ngày (Target Ticket Count)**:
* **Combo 2 (`cb2`)**: $\text{thr\_pct} \in [1, 15]$ (tối ưu từ 1 cặp đến 15 cặp mỗi ngày).
* **Combo 3 (`cb3`)**: $\text{thr\_pct} \in [1, 10]$ (tối ưu từ 1 bộ 3 đến 10 bộ 3 mỗi ngày).

### 2.1. Hàm giải mã tổ hợp ngược: `_inverse_comb(target_combos, k)`
Hàm tính toán số lượng số đơn lẻ tối thiểu $N$ cần chọn từ phân phối xác suất sao cho số tổ hợp chập $k$ của $N$ phần tử bao phủ đủ số vé mục tiêu:
$$N = \min \{ n \in \mathbb{N} \mid C(n, k) \ge \text{target\_combos} \}$$

```python
def _inverse_comb(target_combos: int, k: int = 2) -> int:
    """
    Tính số con số N nhỏ nhất sao cho C(N, k) >= target_combos.
    """
    if target_combos <= 0:
        return 0
    n = k
    while math.comb(n, k) < target_combos:
        n += 1
    return n
```

**Bảng ánh xạ chuẩn hóa cho Combo 2 ($k=2$):**

| Số vé mục tiêu ($T$) | $N = \text{\_inverse\_comb}(T, 2)$ | Số cặp sinh ra $C(N, 2)$ | Phân vị tương đương ($100 - N$) |
| :---: | :---: | :---: | :---: |
| **1 cặp** | 2 số | $C(2, 2) = 1$ | **98.0%** |
| **2 – 3 cặp** | 3 số | $C(3, 2) = 3$ | **97.0%** |
| **4 – 6 cặp** | 4 số | $C(4, 2) = 6$ | **96.0%** |
| **7 – 10 cặp** | 5 số | $C(5, 2) = 10$ | **95.0%** |
| **11 – 15 cặp** | 6 số | $C(6, 2) = 15$ | **94.0%** |

---

## 🏛️ 3. Kiến Trúc 2 Lớp (Dual-Layer Representation)

Để tương thích ngược hoàn toàn với hệ thống Frontend, Swarm Harvester, và Database mà không làm gãy vỡ các module khác, hệ thống triển khai kiến trúc 2 lớp:

```mermaid
flowchart TD
    subgraph Optuna_Layer ["Lớp Tìm Kiếm Siêu Tham Số (Optuna Search Space)"]
        Trial["Optuna Trial: suggest_int('thr_pct', 1, 15)"]
        Gene["Gene Dictionary: {'thr_pct': 10, 'thr_pct_v2': True}"]
    end

    subgraph Universal_Bridge ["Chốt Chặn Giải Mã (Universal Decoder)"]
        Bridge["resolve_effective_thr_pct(val, stream)"]
        Decision{"val <= 20 and is_combo?"}
        Convert["Percentile = 100.0 - _inverse_comb(val, k)"]
        PassThrough["Percentile = float(val)"]
    end

    subgraph Dual_Storage ["Lớp Lưu Trữ Metadata 2 Chiều (_threshold.json)"]
        Field1["'threshold_pct': 95.0 (Phân vị chuẩn hóa cho UI/Swarm)"]
        Field2["'thr_pct': 10 (Số vé mục tiêu cho Sizing & Persistence)"]
        Field3["'n_combos_target': 10 (Tường minh số vé)"]
    end

    Trial --> Gene --> Bridge
    Bridge --> Decision
    Decision -- Yes --> Convert --> Dual_Storage
    Decision -- No --> PassThrough --> Dual_Storage
```

### 3.1. Bộ giải mã vạn năng `resolve_effective_thr_pct`
Được đặt tại [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) và tái sử dụng ở mọi consumers:
```python
def resolve_effective_thr_pct(val: float, stream_name: str) -> float:
    """
    Bộ giải mã vạn năng chuyển đổi thr_pct sang phân vị thực tế.
    - Nếu val <= 20 trên stream combo: Tự quy đổi sang phân vị (100 - N).
    - Nếu val > 20 hoặc trên stream khác: Giữ nguyên phân vị.
    """
    if stream_name in ("combo2", "combo3", "cb2", "cb3") or "combo" in stream_name.lower():
        if val <= 20:
            k = 3 if ("combo3" in stream_name.lower() or "cb3" in stream_name.lower()) else 2
            return _n_combos_to_thr_pct(int(round(val)), k=k)
    return float(val)
```

---

## 🔄 4. Ma Trận Tích Hợp Toàn Hệ Thống (Downstream Integration Matrix)

| Module / Phân Hệ | File Mã Nguồn | Cơ Chế Tích Hợp |
| :--- | :--- | :--- |
| **Core Trainer** | [`base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) | Optuna search space tuyến tính `[1, 15]`, tích hợp Outer Gate Tier 1 & 2, lưu song song 2 trường vào JSON metadata. |
| **Dynamic Sizing** | [`dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_sizing_controller.py) | Ưu tiên trích xuất `n_combos_target` hoặc `thr_pct` từ Gene thay vì chỉ dựa vào `top_k_pairs` và fallback cứng `k_base = 3`. |
| **DB Persistence** | [`db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) | Bỏ hardcode `max_k = 4`, tính kích thước dàn số động $N = \max(k, 100 - \text{threshold\_pct})$. |
| **Reality Gap** | [`reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) | Bọc `resolve_effective_thr_pct` trước khi truyền vào `np.percentile()`, loại bỏ lỗi phân vị rỗng. |
| **Candidate Harvester** | [`candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py) | Thu hoạch trials từ SQLite Optuna, tự động chuyển đổi sang cả 2 trường `threshold_pct` và `thr_pct`. |
| **Telegram Notifier** | [`notifications.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/notifications.py) | Bỏ giới hạn cắt cứng `[:5]` cặp số, hiển thị trọn vẹn số cặp do Gene quy định. |
| **Reporting Tools** | [`report_top10_experts.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_top10_experts.py) | Đồng bộ giải mã phân vị để tính toán chính xác số vé tham gia và tỷ lệ thắng. |

---

## 🧪 5. Bằng Chứng Thực Nghiệm & Holdout Audit

### 5.1. Khảo thí OOS 738 Ngày (2024–2026)
Sau khi di trú 3 Champions Combo hiện hữu sang chuẩn kiến trúc mới, công cụ kiểm toán độc lập [`recalculate_all_champions_holdout.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/recalculate_all_champions_holdout.py) đã thực hiện backtest chi tiết 738 ngày Out-Of-Sample:

```
========================================================================================================================
                                     BẢNG TỔNG HỢP HIỆU SUẤT CHAMPION THEO PHÂN HỆ
========================================================================================================================
STREAM               SỐ MODEL        SỐ LỆNH          SỐ THẮNG       WIN RATE (%)         TỔNG PNL (VNĐ)        TRẠNG THÁI
------------------------------------------------------------------------------------------------------------------------
combo2                      3          9,076             1,332             14.68%        +40,650,000.00          ✅ PROFIT
match2                     26        191,880            49,045             25.56%       +191,135,000.00          ✅ PROFIT
------------------------------------------------------------------------------------------------------------------------
TỔNG CỘNG                  29        200,956            50,377             25.07%       +231,785,000.00          ✅ 100% PROFIT
========================================================================================================================
```

* **`MB_m2_combo2`**: Mục tiêu 10 cặp/ngày ($N=5$, `threshold_pct` = 95.0%) $\implies$ Đạt **+30,450,000 VNĐ** PnL.
* **`MB_m1_combo2`**: Mục tiêu 1 cặp/ngày ($N=2$, `threshold_pct` = 98.0%) $\implies$ Đạt **+4,700,000 VNĐ** PnL.
* **`MB_m3_combo2`**: Mục tiêu 1 cặp/ngày ($N=2$, `threshold_pct` = 98.0%) $\implies$ Đạt **+5,500,000 VNĐ** PnL.

### 5.2. Kiểm thử Tự động (Unit & Regression Tests)
* [`tests/test_combo_thr_pct_refactor.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_combo_thr_pct_refactor.py): **10/10 tests PASSED** bao phủ toán tổ hợp ngược, giải mã đa luồng và tính lũy đẳng di trú.
* [`tests/unit/test_dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_dynamic_sizing_controller.py): **4/4 tests PASSED** bảo đảm tính tương thích của bộ điều khiển quy mô vị thế.
* **QA Pro v4.0 (10-Layer Contract Gate)**: Đạt **100% Green** trên toàn bộ 10 tầng thể chế.
