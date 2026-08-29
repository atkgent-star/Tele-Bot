# Plan Fix Toàn Diện — Khắc Phục Điểm Nghẽn PnL Âm — Bản Hoàn Thiện v3.0
*Hội đồng chuyên gia: Chief Quant ML Scientist · Anti-Leakage Data Engineer · MLOps Architect*
*Đánh giá: Plan Fix v2.0 (đã qua Review Council 21/08/2026)*
*Version: 3.0 — Trả lời Q1/Q2/Q3 kèm phương án xử lý cuối cùng*

---

## Verdict hội đồng

Plan v2.0 có chất lượng bằng chứng rất tốt — trích dẫn cụ thể số dòng code, số liệu thực tế (1,600+ trials, -1K đến -240K VND). Tuy nhiên khi đối chiếu với lịch sử các Sprint trước (đặc biệt Sprint 47, 48, 49), hội đồng phát hiện **2 vấn đề nghiêm trọng** cần xử lý trước khi triển khai — một trong số đó có khả năng là **lời giải thích thực sự** cho N1, đơn giản hơn nhiều so với chẩn đoán ban đầu.

| # | Vấn đề | Mức độ |
|---|---|---|
| 1 | Line 1141 (`vault_days=180`) có thể là dấu vết Sprint 49 chưa từng được triển khai đầy đủ — N1 có thể chỉ cần sửa về 120, không cần xuống 30 | **Blocking** |
| 2 | Công thức penalty mới (N4) có lỗi đổi dấu — trở thành DƯƠNG khi `survival_days > 400` | **Blocking** |
| 3 | N3 (nới Kelly) có thể chỉ che triệu chứng của N4, không phải nguyên nhân độc lập | Quan trọng |
| 4 | Recency Sample Weighting mâu thuẫn triết lý với chính mục tiêu "Alpha bất biến" của CPCV | Quan trọng |
| 5 | Gộp cả 5 thay đổi (N1-N4 + Recency) vào 1 lần validate — không biết thay đổi nào thực sự có tác dụng | Quan trọng |
| 6 | `transform_fold_pca()` được viết nhưng chưa được gọi ở đâu trong Phase 2/3 | Nhẹ |

---

## Mục lục

1. [Vấn đề 1 — Line 1141 có thể là rollout gap từ Sprint 49](#1-vấn-đề-1)
2. [Vấn đề 2 — Lỗi đổi dấu trong công thức penalty N4](#2-vấn-đề-2)
3. [Vấn đề 3 — N3 có thể chỉ che triệu chứng của N4](#3-vấn-đề-3)
4. [Vấn đề 4 — Recency Weighting mâu thuẫn triết lý CPCV](#4-vấn-đề-4)
5. [Vấn đề 5 — Cần validate từng thay đổi riêng lẻ, không gộp chung](#5-vấn-đề-5)
6. [Trả lời trực tiếp Q1 / Q2 / Q3](#6-trả-lời-q1-q2-q3)
7. [Lộ trình hoàn chỉnh — thứ tự thực hiện đã sửa](#7-lộ-trình-hoàn-chỉnh)
8. [Checklist DoD cuối cùng](#8-checklist-dod)

---

## 1. Vấn đề 1 — Line 1141 có thể là rollout gap từ Sprint 49 (Blocking)

### Phát hiện

Bảng bằng chứng N1 ghi: *"vault_days=120 tại base_stream_trainer.py:1141"*. Nhưng Phase 2/B4 lại viết: *"Cũng cập nhật dòng 1141... vault_days=180 → vault_days=30"* — nghĩa là **giá trị thực tế tại dòng 1141 hiện đang là 180, không phải 120** như bảng bằng chứng N1 nêu.

Đối chiếu lịch sử: Sprint 48 dùng `vault_days=180` (6 block). Sprint 49 quyết định giảm xuống `vault_days=120` (4 block), dựa trên phân tích thống kê công phu (`σ≈±0.81%` với N=120, "Goldilocks Zone"). Nếu dòng 1141 **thực tế vẫn là 180**, điều này gợi ý mạnh mẽ rằng **quyết định của Sprint 49 chưa bao giờ được áp dụng đầy đủ tại điểm gọi thực tế** — class `CombinatorialPurgedBlockSplitter` có thể đã đổi default thành 120, nhưng **call site cụ thể** trong `base_stream_trainer.py` vẫn override bằng giá trị cũ 180 (sót lại từ Sprint 48).

### Vì sao điều này quan trọng

Nếu đúng là vậy, "vấn đề N1" (model học mẫu cũ, không thấy 4 tháng gần nhất) **có thể chỉ là do Sprint 49 chưa triển khai xong**, chứ không phải bằng chứng rằng 120 ngày là sai. Nhảy thẳng xuống 30 ngày sẽ:
- Bỏ qua hoàn toàn cơ sở thống kê đã xây dựng công phu ở Sprint 49 (`σ` với N=30 sẽ là `√(0.5×0.5/30) ≈ ±9.1%` — nhiễu gấp hơn 10 lần so với N=120)
- Không kiểm tra xem đơn giản sửa về đúng 120 (hoàn thành ý định gốc của Sprint 49) có đã đủ giải quyết vấn đề chưa

### Giải pháp — Sửa đúng thứ tự, đo trước khi nhảy tiếp

```python
# BƯỚC 1: Sửa dòng 1141 về ĐÚNG 120 (hoàn thành Sprint 49, chưa vội xuống 30)
# base_stream_trainer.py line 1141
vault_days = 120  # Hoàn thành ý định gốc của Sprint 49 — TRƯỚC, chưa nhảy xuống 30

# BƯỚC 2: Kiểm tra xem Monthly Vault Rotator (Sprint 49, Task S49-3) đã
# được deploy và chạy theo lịch chưa. Nếu ĐÃ chạy, Vault sẽ tự động trượt
# tới các tháng gần nhất theo đúng thiết kế — không cần can thiệp thủ công.
import os
rotator_log = "logs/monthly_vault_rotator.log"
if not os.path.exists(rotator_log):
    logger.warning(
        "[N1 DIAGNOSIS] Monthly Vault Rotator CHƯA từng chạy lần nào. "
        "Đây có thể là nguyên nhân THỰC SỰ của N1 — không phải vault_days=120 sai, "
        "mà là cơ chế rolling chưa được kích hoạt."
    )

# BƯỚC 3: Chạy lại validate_local_retrain.py VỚI vault_days=120 (đã sửa),
# đo Best Objective. CHỈ nếu vẫn âm mới cân nhắc giảm tiếp — và khi đó
# cần công thức σ mới thay thế lý do Sprint 49, không chỉ vì "cần thêm data".
```

**DoD Vấn đề 1:**
- [ ] Sửa dòng 1141 về `vault_days=120` (không phải 30) — bước đầu tiên bắt buộc
- [ ] Kiểm tra trạng thái triển khai Monthly Vault Rotator (Sprint 49 S49-3) — đã chạy lần nào chưa
- [ ] Chạy `validate_local_retrain.py` với `vault_days=120` TRƯỚC, ghi lại kết quả
- [ ] CHỈ giảm xuống 30 nếu bước trên vẫn cho Best Objective âm, kèm cơ sở thống kê thay thế cho quyết định N=120 cũ

---

## 2. Vấn đề 2 — Lỗi đổi dấu trong công thức penalty N4 (Blocking)

### Phát hiện

Công thức đề xuất trong N4/Q2:
```python
BANKRUPT_BASE_PENALTY = -2.0 * INITIAL_BANKROLL
fold_pnl = BANKRUPT_BASE_PENALTY + (survival_days * (INITIAL_BANKROLL * 0.005))
```

Với `INITIAL_BANKROLL=10,000`: `BANKRUPT_BASE_PENALTY = -20,000`. Điểm "hòa vốn" (penalty = 0) xảy ra tại:
```
survival_days = 2.0 / 0.005 = 400 ngày
```

**Với `survival_days > 400`, `fold_pnl` trở thành DƯƠNG.** Một gene phá sản (bankrupt) nhưng sống đủ lâu (>400 ngày) trước khi phá sản sẽ nhận điểm **dương**, tức là Optuna sẽ coi nó **tốt hơn** một gene không hề phá sản nhưng PnL thực tế chỉ hơi dương. Đây là đảo ngược hoàn toàn tín hiệu rủi ro mà toàn bộ cơ chế Sudden Death được thiết kế để truyền tải.

Công thức gốc (`-1,000,000 + survival_days*1000`) cũng có cùng lỗi cấu trúc (điểm hòa vốn tại `survival_days=1000`), nhưng ngưỡng đó khó chạm tới hơn trong một fold điển hình. Công thức mới hạ ngưỡng xuống 400 ngày — **dễ chạm tới hơn nhiều**, biến một lỗi tiềm ẩn hiếm gặp thành lỗi có khả năng xảy ra thực tế cao hơn đáng kể.

### Giải pháp — Công thức có cận trên chứng minh được, không thể đổi dấu

```python
def compute_bankruptcy_penalty(
    survival_days: int,
    total_days_in_fold: int,
    initial_bankroll: float,
) -> float:
    """
    Công thức MỚI — về mặt toán học KHÔNG BAO GIỜ có thể dương,
    bất kể survival_days lớn đến đâu, vì hệ số (1 - survival_days/total_days)
    luôn nằm trong [0, 1] khi survival_days <= total_days_in_fold.

    Đồng thời vẫn giữ được gradient rõ ràng cho Optuna:
    - Phá sản sớm (survival_days nhỏ) → penalty gần -initial_bankroll (rất xấu)
    - Phá sản muộn (survival_days gần total_days) → penalty gần 0 (đỡ xấu hơn)
    - KHÔNG BAO GIỜ vượt quá 0
    """
    survival_ratio = min(survival_days / max(total_days_in_fold, 1), 1.0)
    penalty = -initial_bankroll * (1.0 - survival_ratio)
    return penalty  # Luôn <= 0, chứng minh được bằng cấu trúc công thức


# Kiểm chứng nhanh với INITIAL_BANKROLL=10,000:
# survival 10%  → -10,000 × 0.9 = -9,000
# survival 50%  → -10,000 × 0.5 = -5,000
# survival 90%  → -10,000 × 0.1 = -1,000
# survival 100% → 0 (không bankrupt thực sự nếu sống hết fold)
# → Gradient tốt hơn công thức cũ (chênh lệch 9x giữa 10% và 90%,
#   so với chỉ ~6% chênh lệch tương đối của công thức gốc)
```

**DoD Vấn đề 2:**
- [ ] Dùng `compute_bankruptcy_penalty()` thay cho công thức `-2×BANKROLL + survival×0.005×BANKROLL` đề xuất trong Q2
- [ ] Test: `compute_bankruptcy_penalty(survival_days=10000, total_days_in_fold=365, initial_bankroll=10000)` — xác nhận vẫn `<= 0` dù truyền `survival_days` cực lớn (edge case an toàn)
- [ ] Xóa/không dùng công thức đề xuất gốc trong Q2 — đã có lỗi đổi dấu được xác nhận

---

## 3. Vấn đề 3 — N3 có thể chỉ che triệu chứng của N4 (Quan trọng)

### Phát hiện

N3 quan sát: *"Kelly search space (0.01, 0.15) bị TPE dồn về 0.01"* — TPE liên tục chọn giá trị Kelly THẤP NHẤT có thể. Đề xuất: mở rộng lên `(0.015, 0.25)`.

Nhưng hãy xem xét: nếu TPE đang chọn kelly_fraction thấp nhất **vì đó thực sự là lựa chọn an toàn nhất** trong bối cảnh model chưa có đủ edge (đúng hành vi mong muốn của cơ chế risk-management!), thì mở rộng thêm range **không giải quyết được** vấn đề gốc — nó chỉ cho TPE thêm không gian để khám phá vùng rủi ro cao hơn, đúng vùng mà Sprint 47 đã specifically thu hẹp lại (từ 0.30 xuống 0.15) vì gây "tự sát" trước đó.

**Khả năng cao hơn:** N4 (công thức penalty làm phẳng gradient) khiến TPE **không phân biệt được** gene nào thực sự tốt ở BẤT KỲ mức kelly_fraction nào — kể cả 0.01 cũng cho ra kết quả âm gần giống nhau về "cảm giác" thống kê đối với TPE. Nếu N4 được sửa đúng (Vấn đề 2), TPE có thể tự tìm ra gene tốt **trong chính range hiện có** (0.01-0.15) mà không cần mở rộng lên 0.25.

### Giải pháp — Thứ tự đúng: sửa N4 trước, đo lại, rồi mới xét N3

```python
# Thứ tự kiểm định đề xuất:
# 1. Sửa N4 (Vấn đề 2) — công thức penalty có cận trên đúng
# 2. Chạy validate_local_retrain.py CHỈ với N4 đã sửa, GIỮ NGUYÊN Kelly (0.01, 0.15)
# 3. Nếu best_value > 0 VÀ best_params['kelly_fraction'] không còn kẹt ở 0.01
#    → N3 KHÔNG CẦN THIẾT, giữ nguyên range an toàn của Sprint 47
# 4. Nếu vẫn kẹt ở 0.01 sau khi N4 đã sửa đúng
#    → Lúc đó mới cân nhắc N3, nhưng nên verify payout_cfg trước
#      (câu hỏi còn bỏ ngỏ từ Sprint 43 — xem ghi chú bên dưới)
```

**Ghi chú liên quan chưa được giải quyết:** Sprint 43 (Dilution Math) từng khuyến nghị chạy `verify_payout_config()` để xác nhận tỷ lệ ăn của top2/top3 có đúng (~70-99x) hay vô tình dùng nhầm số của match2 (~3.5x). Tài liệu này không đề cập gì đến việc xác minh đó đã hoàn thành hay chưa. Nếu payout_cfg vẫn sai, nới rộng Kelly range chỉ giúp nhiều gene "xấu" hơn sống sót qua Optuna, không giải quyết vấn đề gốc.

**DoD Vấn đề 3:**
- [ ] Sửa N4 trước, chạy validate CHỈ với N4, giữ nguyên Kelly range Sprint 47
- [ ] Chỉ mở rộng Kelly range nếu bước trên vẫn không đủ, và SAU KHI xác nhận `verify_payout_config()` (Sprint 43) cho kết quả đúng

---

## 4. Vấn đề 4 — Recency Weighting mâu thuẫn triết lý CPCV (Quan trọng)

### Phát hiện

```python
weights_tr = np.where(years_tr >= 2025, 2.5, np.where(years_tr >= 2023, 1.5, 1.0))
```

Toàn bộ lý do chuyển sang CPCV (Sprint 48, "Pain Point 3: Không Học Được Alpha Bất Biến") là để **buộc model tìm ra quy luật bất biến xuyên suốt 10 năm**, không thiên vị bất kỳ giai đoạn nào. Recency Weighting đưa trọng số 2.5x cho dữ liệu 2025+ — trực tiếp **tái đưa thiên vị theo thời gian** vào đúng cơ chế được thiết kế để loại bỏ nó.

Nếu giai đoạn gần đây thực sự quan trọng hơn (do Regime hiện tại khác biệt), cơ chế ĐÚNG để xử lý là **Regime Vector features** (N2) — để model *học được* "khi Regime giống X, dự đoán theo cách Y" — chứ không phải áp đặt trọng số thô theo năm lịch bất kể Regime thực tế của giai đoạn đó ra sao.

**DoD Vấn đề 4:**
- [ ] Triển khai N2 (Regime features) trước, validate riêng
- [ ] CHỈ thêm Recency Weighting nếu N2 một mình chưa đủ giải quyết vấn đề Era Blindness — và khi đó, test độc lập, không gộp chung với N2 trong cùng 1 lần đo

---

## 5. Vấn đề 5 — Cần validate từng thay đổi riêng lẻ, không gộp chung (Quan trọng)

### Phát hiện

B7 (Validate) chạy 50 trials với **cả 5 thay đổi cùng lúc** (N1+N2+N3+N4+Recency Weighting) rồi chỉ kiểm tra `best_value > 0`. Nếu kết quả dương, **không có cách nào biết thay đổi nào thực sự đóng góp** — có thể chỉ N4 (sửa lỗi rõ ràng nhất) đã đủ, trong khi N1/N3/Recency Weighting là những thay đổi có rủi ro riêng (Vấn đề 1, 3, 4) lại được "đi kèm miễn phí" mà không ai biết chúng có thực sự cần thiết hay không.

### Giải pháp — Ablation tuần tự, đúng tinh thần A/B đã thiết lập ở Sprint 49

```python
# Thứ tự validate đề xuất — CHẠY RIÊNG TỪNG BƯỚC, không gộp
validation_sequence = [
    {"name": "baseline",              "changes": []},
    {"name": "N4_only",               "changes": ["N4_penalty_fix"]},
    {"name": "N4_plus_vault120fix",   "changes": ["N4_penalty_fix", "N1_vault_120_correct"]},
    {"name": "N4_plus_vault_plus_N2", "changes": ["N4_penalty_fix", "N1_vault_120_correct", "N2_regime"]},
    # N3 (Kelly widening) và Recency Weighting CHỈ thêm nếu các bước trên
    # chưa đủ — xem Vấn đề 3, 4
]

for step in validation_sequence:
    result = run_validate_local_retrain(changes=step["changes"])
    logger.info(f"[{step['name']}] best_value={result['best_value']:,.0f}")
    if result["best_value"] > 0:
        logger.info(f"✓ Đạt mục tiêu tại bước '{step['name']}' — "
                    f"các thay đổi sau không cần thiết, dừng lại đây.")
        break
```

**DoD Vấn đề 5:**
- [ ] Chạy validate theo trình tự tăng dần, không gộp hết 1 lần
- [ ] Dừng lại ở bước SỚM NHẤT đạt `best_value > 0` — không áp dụng thêm thay đổi không cần thiết
- [ ] Ghi lại rõ ràng trong báo cáo: thay đổi nào thực sự cần, thay đổi nào không cần thiết trong lần fix này

---

## 6. Trả lời trực tiếp Q1 / Q2 / Q3

### Q1 — Đồng ý giảm vault_days 120→30?

**Khuyến nghị: CHƯA đồng ý ngay.** Trước tiên sửa dòng 1141 về đúng **120** (hoàn thành ý định gốc của Sprint 49, hiện tại vẫn đang là 180 — xem Vấn đề 1). Đo lại kết quả. Chỉ xuống 30 nếu 120 vẫn không đủ, và khi đó cần derivation thống kê thay thế lý luận `σ` mà Sprint 49 đã xây dựng cho N=120.

### Q2 — Đồng ý công thức penalty mới?

**Khuyến nghị: KHÔNG dùng công thức đề xuất trong tài liệu gốc** — đã xác nhận có lỗi đổi dấu tại `survival_days > 400` (Vấn đề 2). Dùng công thức thay thế `-BANKROLL × (1 - survival_days/total_days)` — có cận trên chứng minh được, không thể đổi dấu, và có gradient tốt hơn công thức gốc.

### Q3 — Bỏ qua PCA per-fold, chỉ dùng 12D raw stats?

**Khuyến nghị: Đồng ý cho lần validate đầu tiên.** Đây là quyết định hợp lý để lặp nhanh — 12D (Distribution/Markov/Spectral) không cần "fit" nên an toàn để dùng ngay. Lưu ý: `transform_fold_pca()` đã viết trong Phase 1 nhưng chưa được gọi ở đâu trong Phase 2/3 — cần đánh dấu rõ ràng trong code là "chưa tích hợp, để dành cho vòng lặp cải tiến sau" (không để như code chết không rõ trạng thái).

---

## 7. Lộ trình hoàn chỉnh — thứ tự thực hiện đã sửa

```
BƯỚC 0: Sửa dòng 1141 về vault_days=120 ĐÚNG (không phải 180, không phải 30 ngay)
    └── Kiểm tra Monthly Vault Rotator (Sprint 49) đã deploy/chạy chưa

BƯỚC 1: Sửa N4 — công thức penalty có cận trên đúng (Vấn đề 2)
    └── Validate riêng: baseline vs N4_only

BƯỚC 2: Nếu N4_only chưa đủ, thêm N1 (vault=120 đã sửa đúng)
    └── Validate: N4 + vault120fix

BƯỚC 3: Nếu vẫn chưa đủ, thêm N2 (Regime 12D, bỏ qua PCA theo Q3)
    └── Validate: N4 + vault120fix + N2

BƯỚC 4 (chỉ nếu cần): Cân nhắc N3 (Kelly widening) — SAU KHI verify payout_cfg
    └── Validate riêng, không gộp

BƯỚC 5 (chỉ nếu cần): Cân nhắc Recency Weighting — test độc lập, không gộp với N2
    └── Cân nhắc kỹ vì mâu thuẫn triết lý CPCV (Vấn đề 4)

BƯỚC 6: Dừng ở bước sớm nhất đạt best_value > 0, ghi rõ thay đổi nào cần thiết

BƯỚC 7: Submit Cloud Train 5 Shards với cấu hình đã xác nhận
```

---

## 8. Checklist DoD cuối cùng

```
□ Dòng 1141 đã sửa về vault_days=120 (bước đầu tiên, KHÔNG nhảy thẳng xuống 30)
□ Monthly Vault Rotator (Sprint 49) đã được kiểm tra trạng thái triển khai
□ compute_bankruptcy_penalty() thay thế công thức có lỗi đổi dấu trong Q2
□ Test edge case: penalty luôn <= 0 dù survival_days cực lớn
□ Validate chạy theo trình tự tăng dần (baseline → N4 → +vault → +N2 → ...),
    không gộp hết 5 thay đổi trong 1 lần đo
□ Dừng ở bước sớm nhất đạt best_value > 0 — không áp dụng thay đổi thừa
□ N3 (Kelly widening) chỉ cân nhắc SAU KHI N4 đã sửa và verify_payout_config()
    (Sprint 43) đã chạy xác nhận
□ Recency Weighting chỉ thêm nếu N2 một mình chưa đủ, test độc lập
□ transform_fold_pca() được đánh dấu rõ "chưa tích hợp" nếu Q3 chọn bỏ qua PCA
□ Báo cáo cuối cùng ghi rõ thay đổi nào thực sự cần thiết, thay đổi nào không
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI dựa trên Plan Fix Toàn Diện v2.0 (đã qua Review Council 21/08/2026)*
*Version: 3.0 | Liên kết: sprint49-rolling-vault-regime-vectors-final.md · dilution-math-diagnosis-sprint43.md · sprint47-vanguard-integrity-final.md*
