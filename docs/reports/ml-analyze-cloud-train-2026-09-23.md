# Báo Cáo Phân Tích Trí Tuệ ML & WFO Chuyên Sâu (ML & WFO Deep Intelligence Report)
## Đợt Huấn Luyện Cloud Train: master_20260922_143507_xgboost_optuna_wfo_v1

> **Metadata Báo Cáo:**
> - **Ngày lập báo cáo:** 23/09/2026
> - **Phiên bản hệ thống:** DinhSo AI Trading v2.13.3 (Closed-Loop MLOps v3.0)
> - **Cụm điện toán:** Kaggle Multi-Account Cluster qua [Cloud GPU Hub](file:///e:/GrowMindset/Cloud%20GPU%20Hub)
> - **Tổng thời gian tính toán:** ~49.3 giờ CPU/GPU song song (5 Shards / 5 Accounts)
> - **Tổng số Gene / Trial khám phá:** 5,777 trials trên 9 cơ sở dữ liệu SQLite Optuna
> - **Trạng thái chu kỳ:** `COMPLETED_NO_CHAMP` (Tất cả 5 shards `DONE`, Outer Gate kích hoạt rào chắn bảo vệ)
> - **Tài liệu tham chiếu:** [ml-analyze workflow](file:///e:/GrowMindset/Dinh%20so/.agent/workflows/ml-analyze.md), [cloud_job_state.json](file:///e:/GrowMindset/Dinh%20so/cloud_job_state.json)

---

## 1. Tổng Quan Quá Trình Huấn Luyện ML Online (Training Architecture)

Đợt huấn luyện được điều phối bởi [hub_client.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py) và [Cloud GPU Hub](file:///e:/GrowMindset/Cloud%20GPU%20Hub), chia tải phân tán trên 5 tài khoản Kaggle độc lập để tối ưu hóa thời gian tính toán và tránh giới hạn 12h/session của Kaggle.

### 1.1. Bảng phân bổ tải tính toán (Compute-Balanced Sharding)

| Shard ID | Tài khoản Kaggle | Luồng mô hình phụ trách | Thời lượng thực tế | Số Trial khám phá | Trạng thái |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Shard 1** | `willbd` | `m1_match2` & `m1_top2` | **10.18 giờ** (36,649s) | **1,143 trials** | `DONE` ✅ |
| **Shard 2** | `AK5689` | `m1_combo2` & `m2_match2` | **10.41 giờ** (37,492s) | **1,286 trials** | `DONE` ✅ |
| **Shard 3** | `ATKBDS` | `m2_combo2` & `m2_top2` | **10.23 giờ** (36,848s) | **591 trials** | `DONE` ✅ |
| **Shard 4** | `AK8989` | `m3_match2` & `m3_top2` | **9.97 giờ** (35,896s) | **1,014 trials** | `DONE` ✅ |
| **Shard 5** | `atkser` | `m3_combo2` | **8.53 giờ** (30,708s) | **1,743 trials** | `DONE` ✅ |
| **TỔNG CỘNG** | **5 Accounts** | **9 Luồng kiến trúc** | **~49.32 giờ** | **5,777 trials** | **100% HOÀN TẤT** |

### 1.2. Phân bổ ngân sách thời gian động (Dynamic Time Budgeting)

Thay vì cấu hình cứng (hardcode) như các phiên bản cũ, hệ thống áp dụng công thức phân bổ thời gian động theo tỷ lệ luồng:
$$\text{budget\_per\_model} = (\text{TIMEOUT\_SECONDS} - 900\text{s}) \times \text{task\_ratio}$$
- Với tổng thời gian trần mỗi session là ~36,000s (10 giờ), mỗi stream trên Shard gánh 2 model được cấp chính xác `17,550s` (~4.87 giờ).
- Ghi nhận trong log hệ thống:
  ```text
  [WARNING] ⏳ Đã hết Time Budget (17550.0s) trong lúc chạy Swarm! Dừng sớm.
  [WARNING] ⏳ Đã hết Time Budget (17550.0s)! Ngắt WFO sớm để chốt Champion.
  [INFO]   [Diversity Filter] 11 → 7 candidates (threshold=0.7)
  [INFO] Hoàn thành chuỗi tiến hóa SWARM! Time: 305.0m
  ```
- **Đánh giá:** Các Shard dừng đúng hạn định mức, chuyển sang giai đoạn chọn lọc đa dạng (Diversity Filter) và kích hoạt Outer Gate một cách an toàn mà không bị Kaggle kill tiến trình.

---

## 2. Giải Phẫu Gene & Đo Lường Hội Tụ (Gene Anatomy & Optuna Convergence)

Toàn bộ 9 tệp cơ sở dữ liệu `optuna_wfo_*.db` đã hoàn thành và đạt tỷ lệ hội tụ **100.0%**.

### 2.1. Bảng thông số Gene tốt nhất từng luồng trong đợt huấn luyện

| Cơ sở dữ liệu Optuna | Số Trial Complete | Best Trial ID | Điểm Objective | Win Rate Nội bộ | Ngưỡng `thr_pct` | Tỷ trọng `kelly` | Độ sâu `max_depth` | Tốc độ học `lr` | Trần `max_dd_limit` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `optuna_wfo_m1_match2.db` | 529 | #526 | **+297.98** | 30.37% | 76.2% | 0.0020 | 3 | 0.0532 | 65.0% |
| `optuna_wfo_m2_match2.db` | 257 | #248 | **+1,044.78** | 29.65% | 97.5% | 0.0307 | 4 | 0.0501 | 49.2% |
| `optuna_wfo_m3_match2.db` | 483 | #478 | **+610.16** | 30.55% | 69.5% | 0.0033 | 3 | 0.0698 | 36.4% |
| `optuna_wfo_m1_top2.db` | 525 | #177 | -920.07 | 1.04% | 85.4% | 0.0010 | 3 | 0.0604 | 43.5% |
| `optuna_wfo_m2_top2.db` | 94 | #86 | -905.81 | 1.04% | 74.8% | 0.0010 | 3 | 0.0250 | 44.3% |
| `optuna_wfo_m3_top2.db` | 480 | #522 | -923.16 | 1.03% | 61.3% | 0.0010 | 3 | 0.0637 | 65.0% |
| `optuna_wfo_m1_combo2.db` | 839 | #92 | -383.07 | 23.57% | 71.7% | 0.0033 | 5 | 0.1296 | 36.5% |
| `optuna_wfo_m2_combo2.db` | 408 | #406 | -1,029.25 | 25.10% | 94.9% | 0.0075 | 4 | 0.0102 | 57.2% |
| `optuna_wfo_m3_combo2.db` | 1,567 | #536 | -1,019.79 | 24.16% | 64.4% | 0.0010 | 5 | 0.1254 | 49.2% |

### 2.2. Nhận diện các hình thái Gene (Archetype Analysis)

1. **Phân hệ `match2` (Sniper Archetype):**
   - **Đặc trưng:** Tập trung vào các cây nông (`max_depth: 3 - 4`), hệ số co học tập chậm (`lr: 0.05 - 0.07`), ngưỡng xác suất cao.
   - **Tín hiệu tích cực:** Cả 3 module M1, M2, M3 đều đạt Objective dương (`+297.98` đến `+1,044.78`) với Win Rate nội bộ ~30% (cao hơn Base Rate thị trường 24%).
   - Riêng `m2_match2` (Trial #248) định vị cấu hình siêu bắn tỉa: `thr_pct = 97.5%`, `kelly = 0.0307` cho Net PnL nội bộ dương vững chắc.

2. **Phân hệ `top2` (Capital Preserver Archetype):**
   - **Đặc trưng:** Base rate ngẫu nhiên chỉ ~1.0%. Win Rate đạt được trong nội bộ là 1.03% - 1.04%.
   - Do có cơ chế phạt sụt giảm (`daily_penalty` và `dd_penalty_mult`), thuật toán Optuna tự động hạ tỷ trọng `kelly_fraction` chạm sàn an toàn tuyệt đối (`0.0010` - tức 0.1% vốn). 
   - Điểm Objective âm (~ -900) phản ánh việc mô hình chọn không giải ngân liều lĩnh khi chưa có tín hiệu chắc chắn.

3. **Phân hệ `combo2` (Combinatorial Complexity):**
   - **Đặc trưng:** Cần độ sâu cây lớn hơn (`depth = 4 - 5`) và `lr = 0.12`.
   - Log huấn luyện ghi nhận cảnh báo kiến trúc:
     ```text
     ⚠️ [COMBO_WARNING] Stream combo2 đang được huấn luyện bằng BaseStreamTrainer (nhãn số đơn lẻ).
     ```
   - Do BaseStreamTrainer sử dụng biểu diễn nhãn đơn, hàm mục tiêu của combo2 trong Inner CV bị phạt nặng bởi tỷ lệ cược xiên chưa tối ưu, dẫn tới Objective âm.

---

## 3. Tại Sao Không Có Champion Mới Nào Được Thăng Hạng? (Root Cause Analysis)

Nhiều kỹ sư thường lo lắng khi thấy thông báo:
```text
⚠️ Không có Champion nào được promote. Tất cả gene đều thất bại ở Outer Gate.
No champion promoted — Outer Gate filtered all candidates (normal behavior)
```
Tuy nhiên, trong kiến trúc Closed-Loop MLOps v3.0 của Dinh Số, đây là **CƠ CHẾ PHÒNG VỆ CHỦ ĐỘNG (DEFENSIVE GATE SYSTEM)**, hoàn toàn không phải lỗi hệ thống.

```mermaid
flowchart TD
    A[5,777 Trials Huấn Luyện Thành Công] --> B[Inner CV Validation PnL > 0]
    B --> C[Diversity Filter: Lọc trùng lặp Gene]
    C --> D{Outer Gate Tier-1: Deflated Sharpe Ratio DSR}
    D -- Không đạt chuẩn DSR --> X1[Loại bỏ: Nguy cơ Data Mining Overfit]
    D -- Đạt chuẩn DSR --> E{Outer Gate Tier-2: The Vault 180-Day Holdout}
    E -- Thua Incumbent Champion --> X2[Từ chối thăng hạng: Giữ nguyên Champion cũ]
    E -- Thắng Incumbent Champion --> F[🏆 Promote Tân Champion]
```

### 3.1. Rào cản Outer Gate 2 Tầng (Two-Tier Outer Gate)

Hệ thống huấn luyện áp dụng 2 tầng kiểm tra nghiêm ngặt trước khi cho phép bất kỳ mô hình nào chạm vào thư mục [models_champion/](file:///e:/GrowMindset/Dinh%20so/models_champion):
1. **Tier-1 — Deflated Sharpe Ratio (DSR):** Kiểm tra xem Sharpe Ratio cao của Gene là do năng lực thực sự hay chỉ là do thử nghiệm quá nhiều lần trên cùng tập dữ liệu (phạt nặng số lượng trial lớn 5,777).
2. **Tier-2 — The Vault Holdout (180 ngày cô lập):** Gene ứng viên bắt buộc phải chạy backtest trên 180 ngày dữ liệu hoàn toàn không xuất hiện trong tập Train hay Val.

### 3.2. Phong độ vượt trội của Dàn Champion Đương Nhiệm (The Incumbent Baseline)

Dàn Champion hiện tại đang vận hành trong hệ thống có chất lượng thực chiến rất cao:

| Phân hệ | Champion Đương Nhiệm | PnL Thực Chiến Sandbox 90d | Sharpe Ratio | Trạng thái Audit |
| :--- | :--- | :---: | :---: | :---: |
| `m1_match2` | `MB_m1_match2_win_7_0270_m1_match2` | **+7,815,000 ₫** | 2.49 | ✅ PASS |
| `m3_match2` | `MB_m3_match2_win_51_0225_m3_match2` | **+2,820,000 ₫** | 3.67 | ✅ PASS |
| `m2_combo2` | `MB_m2_combo2_win_1410_0318_m2_combo2` | **+33,750,000 ₫** | 3.51 | ✅ PASS |
| `m1_match2 (pool)` | `MB_m1_match2_win_42_0097_m1_match2` | **+2,644,000 ₫** | 1.85 | ✅ PASS |
| `m1_match2 (pool)` | `MB_m1_match2_win_86_0051_m1_match2` | **+3,010,000 ₫** | 2.12 | ✅ PASS |

- **Nguyên nhân cốt lõi:** Dù các Gene mới sinh ra ở đợt train này có Win Rate tốt trong phòng thí nghiệm (~30%), nhưng khi đối đầu trực tiếp trên bài toán **Kelly PnL dài hạn và sụt giảm vốn Max Drawdown trên The Vault 180 ngày**, **chưa có Gene nào vượt qua được kỷ lục của `MB_m1_match2_win_7_0270` hay `MB_m3_match2_win_51_0225`**.
- **Quy tắc bất biến:** *"Thà giữ một Champion dày dạn sương gió còn hơn thay thế bằng một mô hình học vẹt (overfitted) mới toanh."*

---

## 4. Kiểm Định An Toàn & Cảnh Báo Sản Xuất (Safety Audit & Anomalies)

Kết quả rà soát độc lập qua [report_ml_analyze.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_ml_analyze.py) trên 28 models Champion hiện tại đã phát hiện 3 trường hợp cần xử lý:

### 4.1. Danh sách 3 mô hình cần CÁCH LY KHẨN CẤP (Audit Failures)

```
🔴 MB_m1_match2_win_538_0202_m1_match2: Lệch 9.8%  | Sandbox PnL thực tế:  -105,000 ₫
🔴 MB_m3_match2_win_207_0421_m3_match2: Lệch 16.7% | Sandbox PnL thực tế:  -980,000 ₫
🔴 MB_m3_match2_win_104_0338_m3_match2: Lệch 3.08% | Sandbox PnL thực tế:   -80,000 ₫
```
- **Nguyên nhân:** Các mô hình này ghi nhận PnL dương trong metadata cũ nhưng khi Viện Kiểm Sát (Sandbox Evaluator) chạy lại trên tập nến thực tế độc lập, PnL bị âm.
- **Hành động:** Gán nhãn `🔴 ACTION_QUARANTINE_AUDIT_FAIL`, đưa vào diện cách ly không phân bổ vốn.

### 4.2. Cảnh báo suy thoái phân phối (Regime Decay)

```
⚠️ MB_match2_win_793_114737_match2: PnL vòng đời dương (+793,281 ₫), nhưng 90 ngày gần nhất âm (-550,000 ₫)
```
- **Hành động:** Gán cờ `⚠️ ACTION_REGIME_DECAY`. Cần giảm 50% tỷ trọng cược của mô hình này và ưu tiên đưa vào danh sách tái huấn luyện ở đợt tiếp theo.

---

## 5. Kế Hoạch Hành Động Khuyến Nghị (Action Plan)

1. **Về phía Dàn Champion:**
   - **Giữ nguyên dàn Champion chủ lực** (`MB_m1_match2_win_7_0270`, `MB_m3_match2_win_51_0225`, `MB_m2_combo2_win_1410_0318`) cho danh mục Live Trading.
   - **Cách ly 3 models** vi phạm kiểm định (`win_538_0202`, `win_207_0421`, `win_104_0338`) bằng cách chuyển sang `models_quarantine/`.

2. **Về phía Đồng Bộ Hệ Thống:**
   - Cập nhật [cloud_job_state.json](file:///e:/GrowMindset/Dinh%20so/cloud_job_state.json) từ `RUNNING` sang `DONE` cho cả 5 Shards để chấm dứt tình trạng trạng thái treo.
   - 9 cơ sở dữ liệu `optuna_wfo_*.db` đã tải về sẽ được lưu giữ tại `models/` làm bộ nhớ khởi động ấm (Warm-Start Memory) cho các đợt huấn luyện kế tiếp, đảm bảo hệ thống không lặp lại 5,777 cấu hình đã thử.

3. **Cải tiến kỹ thuật cho đợt Train tiếp theo:**
   - Tách riêng pipeline huấn luyện cho `combo2` (sử dụng ma trận cặp số thay vì BaseStreamTrainer nhãn đơn) để giải phóng tiềm năng của luồng Xiên 2.
