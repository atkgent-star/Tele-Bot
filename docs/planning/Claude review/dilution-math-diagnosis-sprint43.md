# Deep-Dive: Vì Sao Không Tạo Được Champion — Chẩn Đoán Lại & Phương Án Xử Lý
*Hội đồng chuyên gia: Data Scientist · ML Engineer · Quant Risk*
*Đánh giá: Báo cáo Quality Gate đêm 2026-07-10 + code thực tế `base_stream_trainer.py` (có Cemetery-Aware Sampler)*
*Version: 1.0*

---

## Mục lục

1. [Kiểm chứng lại 3 claim của báo cáo trước](#1-kiểm-chứng-3-claim)
2. [Nguyên nhân gốc rễ thực sự — Toán học pha loãng](#2-nguyên-nhân-gốc-rễ)
3. [Vì sao match2 (vốn khỏe) cũng sập — bằng chứng quyết định](#3-bằng-chứng-quyết-định)
4. [Trả lời trực tiếp 3 câu hỏi cần xác nhận](#4-trả-lời-3-câu-hỏi)
5. [Script chẩn đoán bắt buộc TRƯỚC khi sửa bất cứ gì](#5-script-chẩn-đoán)
6. [Phương án xử lý — theo thứ tự](#6-phương-án-xử-lý)
7. [Rủi ro cần theo dõi sau khi sửa](#7-rủi-ro-theo-dõi)

---

## 1. Kiểm chứng 3 claim

| Claim gốc | Kết luận hội đồng | Bằng chứng |
|---|---|---|
| Inner CV và Outer Gate dùng công thức PnL khác nhau | **SAI** — đã chứng minh đại số tương đương | Xem Section 1.1 |
| Bankroll cạn vì cost=23 cố định | **Sai cơ chế** — Kelly dùng % bankroll, không dùng cost cố định | Xem Section 1.2 |
| Cemetery Sampler chặn quá chặt gây "kẹt" | **Đúng hiện tượng, sai vai trò nhân-quả** | Xem Section 1.3 |

### 1.1 — Chứng minh Inner CV và Outer Gate tương đương

**Inner CV** (`_inner_cv()`):
```python
bet_amount_per_num = (bankroll * kelly_fraction) / day_bets
day_cost    = bet_amount_per_num * day_bets
day_revenue = bet_amount_per_num * day_hits * (win_payout / cost)
bankroll   += (day_revenue - day_cost)
```

Khai triển: đặt `b = bet_amount_per_num`, `misses = day_bets - day_hits`
```
day_revenue - day_cost = b·hits·(payout/cost) - b·(hits + misses)
                        = b·hits·(payout - cost)/cost - b·misses
```

**Outer Gate** (khối `_daily_signals` loop):
```python
ratio_net   = (payout - cost) / cost
budget_per  = (bankroll * kelly_f) / n
daily_pnl   = hits * budget_per * ratio_net - misses * budget_per
```

Đặt `b = budget_per`:
```
daily_pnl = b·hits·(payout-cost)/cost - b·misses
```

**Hai công thức giống hệt nhau.** Claim 1 của báo cáo trước cần được đính chính — đây không phải nguồn gốc của vấn đề.

### 1.2 — Vì sao "cost=23 cố định" không phải cơ chế đúng

Trong nhánh `kelly_fraction > 0`, biến `cost` **chỉ được dùng để tính `ratio_net = (payout-cost)/cost`** — một hệ số nhân, không phải số tiền cược thực tế. Số tiền cược thực tế luôn là `bankroll × kelly_fraction`, tức **tỷ lệ phần trăm của vốn hiện tại**. Với `kelly_fraction ≤ 0.30`:

```
bankroll_sau_N_ngày_toàn_thua = bankroll_0 × (1 - kelly_fraction)^N
```

Đây là suy giảm **hình học** (geometric decay), không bao giờ chạm đúng 0 qua hữu hạn bước — nhưng **tiệm cận 0** rất nhanh nếu edge âm liên tục. Đây chính là chìa khóa cho nguyên nhân thực sự.

### 1.3 — Cemetery Sampler đang phản ánh đúng thực tế, không phải nguyên nhân

Với 2182 lượt chạy đã tích lũy, nếu **toàn bộ vùng search space khả dụng** (`thr_pct ∈ [80,93]`) về cơ bản đều dẫn đến tử vong dưới Outer Gate (vì lý do toán học ở Section 2), thì việc Cemetery lấp đầy gần hết vùng đó là **hệ quả đúng đắn**, không phải lỗi của cơ chế Cemetery. Reset file cemetery mà không sửa search space sẽ chỉ khiến Optuna lặp lại đúng những cái chết tương tự.

---

## 2. Nguyên nhân gốc rễ thực sự — Toán học pha loãng (Dilution Math)

### Công thức hòa vốn cho target "1-trong-100"

Với target kiểu top2 (chỉ đúng 1 số Hit/ngày trong 100 số khả dĩ), nếu chọn basket N số **hoàn toàn ngẫu nhiên** (zero-skill), kỳ vọng PnL/ngày:

```
E[daily_pnl] = budget_per × N × [(payout/cost)/100 - 1]
```

Với `payout=80, cost=23`: `(payout/cost)/100 = 80/2300 ≈ 0.0348`. Ngoặc vuông = `0.0348 - 1 = -0.9652` — **âm nặng, không phụ thuộc vào N**. Điều này đúng theo lý thuyết xác suất cờ bạc cơ bản: để hòa vốn với "1-trong-100" cần `payout/cost ≥ 100`. Hiện tại chỉ có **~3.48x**.

### Hit-rate cần thiết để hòa vốn theo độ rộng basket

| thr_pct | Số lượng bet/ngày (~) | Hit-rate cần để hòa vốn |
|---|---|---|
| 80 | ~20 số | ~28.6% |
| 93 | ~7 số | ~28.6% (không đổi — tỷ lệ cố định) |
| 97 | ~3 số | ~28.6% (không đổi) |

**Lưu ý quan trọng:** hit-rate hòa vốn **không phụ thuộc vào độ rộng basket** trong mô hình zero-skill — nó luôn là `100/(payout/cost) ≈ 28.7%`. Cái thực sự thay đổi theo basket width là: **basket hẹp hơn cho phép model TẬP TRUNG vào những dự đoán có confidence cao nhất, nơi hit-rate THỰC TẾ (không phải baseline ngẫu nhiên) có cơ hội vượt ngưỡng 28.6% nếu model có edge thật sự.** Basket rộng (20 số) pha loãng edge đó — kể cả những ngày model "đúng hướng", 19/20 số vẫn trật, khiến net PnL âm hầu hết các ngày.

### Vấn Top then chốt: search space Optuna hiện tại bị khóa

```python
"threshold_pct": trial.suggest_int("thr_pct", 80, 93),  # bị khóa cứng
```

Comment gốc trong code giải thích quyết định này: *"thr_pct=97 chỉ bet 3 số/kỳ → không đủ để học và tiến hóa. thr_pct=80 → bet 20 số/kỳ → AI có đủ volume để tích lũy edge."* — đây là quyết định **trước khi có cơ chế Kelly compounding + Outer Gate**. Sau Sprint 42, quyết định này trở nên mâu thuẫn trực tiếp với yêu cầu sống sót: basket rộng để "học nhanh" chính là basket rộng dẫn đến pha loãng edge và sụp đổ dưới Kelly compounding.

---

## 3. Vì sao match2 (vốn khỏe) cũng sập — bằng chứng quyết định

Baseline Audit (Sprint 42) cho thấy `m1_match2` có `max_lose_streak=11`, `m2_match2=15` — **khỏe mạnh**, không phải target khó như top2/top3. Nhưng đêm nay cả hai đều FAIL với DD=100%.

**Đây là bằng chứng loại trừ quyết định**: nếu nguyên nhân là "model mất tín hiệu riêng lẻ cho từng stream", match2 (vốn có base rate cao hơn nhiều, ~27% thay vì ~1%) không có lý do gì để đột ngột sập cùng lúc với top2. Cách giải thích duy nhất khớp với TẤT CẢ triệu chứng quan sát được:

**Kelly compounding khuếch đại BẤT KỲ edge-per-trade âm nào (dù nhỏ) thành sụp đổ hình học nếu kéo dài đủ lâu (365 ngày OOS).** PnL cộng dồn tuyến tính kiểu cũ (baseline, dùng để đo `max_lose_streak=11-20`) **không bao giờ lộ ra** vấn đề này vì nó chỉ cộng số dương/âm theo tỷ lệ cố định, không nhân theo phần trăm vốn hiện tại. Baseline khỏe mạnh về mặt "chuỗi ngày thua liên tiếp" nhưng **không hề đảm bảo an toàn dưới Kelly compounding** — đây là hai thước đo rủi ro hoàn toàn khác nhau, và baseline chỉ đo được một trong hai.

---

## 4. Trả lời trực tiếp 3 câu hỏi cần xác nhận

### Câu hỏi 1 — "Có nên reset Cemetery file không?"

**Khuyến nghị: KHÔNG reset ngay.** Trước tiên phải mở rộng search space (`thr_pct`) và chạy lại. Nếu sau khi mở rộng, Optuna vẫn liên tục chết ở vùng mới — lúc đó reset mới có ý nghĩa (để không bị nhiễu bởi các cái chết cũ trong vùng search space đã lỗi thời). Reset trước khi sửa search space chỉ khiến Optuna lặp lại đúng những cái chết tương tự trong 2182 lượt vừa qua.

### Câu hỏi 2 — "Có nên giảm thr_pct tối thiểu xuống 70 để có nhiều bets hơn?"

**Khuyến nghị: NGƯỢC LẠI — mở rộng search space lên trên (95-99), không giảm xuống dưới.** Theo toán học Section 2, giảm `thr_pct` xuống 70 sẽ làm basket **rộng hơn nữa** (nhiều số hơn/ngày), pha loãng edge **nhiều hơn**, khiến vấn đề tệ hơn chứ không tốt hơn. Hướng đúng là cho Optuna khả năng tìm về basket **hẹp hơn** (thr_pct 95-99), nơi model có thể tập trung vào các dự đoán confidence cao nhất.

### Câu hỏi 3 — "A_Allocator DD=100% vì thiếu OOS audit data mới — có cho skip Gate không?"

**Khuyến nghị: KHÔNG skip Gate.** Đây chính xác là Gap A đã cảnh báo ở lượt review trước (thứ tự retrain M1/M2/M3 → M8 → A_Allocator chưa được verify). Skip Gate sẽ promote một A_Allocator đang predict dựa trên feature sai/thiếu — nguy hiểm hơn nhiều so với việc tạm thời không có champion nào. Đúng quy trình: chạy `verify_retrain_order_sprint42.py` (đã Top xuất ở review trước), xác nhận M1/M2/M3 đã retrain xong với audit log mới, rồi mới retrain A_Allocator.

---

## 5. Script chẩn đoán bắt buộc TRƯỚC khi sửa bất cứ gì

```python
# scripts/diagnose_dilution_sprint43.py
"""
Xác nhận giả thuyết Dilution Math bằng dữ liệu thực tế TRƯỚC khi
thay đổi search space. Đo hit-rate thực tế theo từng độ rộng basket
để biết chính xác model có edge ở vùng nào.
"""
import json
import glob
import numpy as np
from collections import defaultdict


def diagnose_basket_dilution(stream: str) -> dict:
    """
    Đọc oos_log của stream, nhóm theo thr_pct thực tế đã dùng,
    tính hit-rate thực tế theo từng nhóm để xác nhận giả thuyết.
    """
    audit_files = glob.glob(f"models_champion/*{stream}*_oos_audit.jsonl")
    if not audit_files:
        return {"error": f"Không tìm thấy audit log cho {stream}"}

    results = defaultdict(lambda: {"days": 0, "days_with_hit": 0, "total_bets": 0})

    for f in audit_files:
        with open(f) as fh:
            lines = fh.readlines()[1:]  # Bỏ header
        by_date = defaultdict(list)
        for line in lines:
            t = json.loads(line)
            by_date[t["date"]].append(t)

        for date, trades in by_date.items():
            gene = trades[0].get("gene_used", {})
            thr_pct = gene.get("thr_pct", gene.get("threshold_pct", "unknown"))
            bucket = f"thr_{thr_pct}"

            results[bucket]["days"] += 1
            results[bucket]["total_bets"] += len(trades)
            if any(t["hit"] for t in trades):
                results[bucket]["days_with_hit"] += 1

    # Tính hit-rate theo ngày cho từng bucket
    summary = {}
    for bucket, stats in results.items():
        if stats["days"] > 0:
            summary[bucket] = {
                "days_observed":       stats["days"],
                "avg_bets_per_day":    round(stats["total_bets"] / stats["days"], 1),
                "day_hit_rate_pct":    round(stats["days_with_hit"] / stats["days"] * 100, 2),
                "breakeven_needed_pct": 28.7,  # Từ công thức Section 2
                "verdict": (
                    "CÓ EDGE — trên breakeven"
                    if stats["days_with_hit"] / stats["days"] > 0.287
                    else "DƯỚI BREAKEVEN — pha loãng đang thắng"
                ),
            }

    return summary


def verify_payout_config(streams: list):
    """
    QUAN TRỌNG: Xác nhận payout_cfg thực tế cho từng stream KHÔNG bị
    nhầm lẫn (vd top2 vô tình dùng payout của match2).
    lô đề Việt Nam thực tế: top2 (Top) thường có tỷ lệ ăn ~1:70-99,
    match2 (Combo) thường thấp hơn nhiều (~1:3-4 do có 27 cơ hội/ngày).
    Nếu payout_cfg cho top2 đang gần giống match2 → đây là bug
    nghiêm trọng hơn cả vấn đề search space.
    """
    from src.strategy.evolutionary_gym import get_payout_config
    cfg = get_payout_config("MB", "offline")

    print("=== VERIFY PAYOUT CONFIG ===")
    for stream in streams:
        cost = cfg.get(f"{stream}_cost")
        payout = cfg.get(f"{stream}_payout")
        ratio = payout / cost if cost else None
        print(f"  {stream}: cost={cost}, payout={payout}, ratio={ratio}")
        if stream in ("top2", "top3") and ratio and ratio < 20:
            print(f"    ⚠️ CẢNH BÁO: ratio={ratio:.1f}x quá thấp cho target "
                  f"'1-trong-100'. lô đề thực tế thường ~70-99x. "
                  f"KIỂM TRA XEM CÓ NHẦM CONFIG VỚI match2 KHÔNG.")


if __name__ == "__main__":
    for stream in ["m1_match2", "m2_match2", "m1_top2", "m2_top2", "m3_top2"]:
        print(f"\n=== {stream} ===")
        result = diagnose_basket_dilution(stream)
        for bucket, stats in sorted(result.items()):
            print(f"  {bucket}: hit_rate={stats['day_hit_rate_pct']}% "
                  f"(cần {stats['breakeven_needed_pct']}%) → {stats['verdict']}")

    verify_payout_config(["match2", "top2", "top3", "combo2", "combo3"])
```

**Chạy script này TRƯỚC bất kỳ thay đổi code nào.** Hai kết quả có thể xảy ra:

1. **Nếu `verify_payout_config()` phát hiện `top2_payout/top2_cost < 20`** → đây là bug cấu hình đơn giản hơn nhiều so với vấn đề search space, sửa nhanh, không cần đụng vào Optuna.
2. **Nếu payout config đúng (top2 thực sự có ratio ~70-99x) nhưng `diagnose_basket_dilution()` cho thấy hit-rate thực tế dưới breakeven ở mọi bucket** → xác nhận giả thuyết Dilution Math, tiến hành Phương án xử lý Section 6.

---

## 6. Phương án xử lý — theo thứ tự

### Bước 1 (bắt buộc trước tiên) — Chạy script chẩn đoán

Chạy `diagnose_dilution_sprint43.py`. **Không sửa gì cho đến khi có kết quả.**

### Bước 2a — Nếu phát hiện payout config sai (top2/top3 nhầm dùng số của match2)

```python
# Sửa trong get_payout_config() — cần xác nhận giá trị thực tế
# với business trước khi hardcode, đây chỉ là ví dụ minh họa cấu trúc
PAYOUT_CONFIG_MB_OFFLINE = {
    "match2_cost": 23.0,  "match2_payout": 80.0,   # ratio ~3.48x — hợp lý cho 27 cơ hội/ngày
    "top2_cost":   23.0,  "top2_payout":   1_610.0, # ratio ~70x — cần XÁC NHẬN với thực tế kinh doanh
    "top3_cost":   23.0,  "top3_payout":  16_100.0, # ratio ~700x — cần XÁC NHẬN
}
```

**Không tự hardcode các con số trên** — chỉ là minh họa cấu trúc. Giá trị thực tế phải lấy từ bảng tỷ lệ ăn thực tế của nhà cái/sàn đang dùng.

### Bước 2b — Nếu payout config đúng, mở rộng search space thr_pct

```python
# Trong optuna_objective(), thay:
"threshold_pct": trial.suggest_int("thr_pct", 80, 93),

# Bằng:
"threshold_pct": trial.suggest_int("thr_pct", 80, 99),
# Cho phép Optuna tự tìm — không ép buộc basket hẹp, chỉ MỞ RỘNG khả năng lựa chọn.
# Nếu model thực sự có edge tập trung ở nhóm confidence cao nhất,
# Optuna sẽ tự học cách chọn thr_pct cao (basket hẹp) để sống sót qua Outer Gate.
```

**Lưu ý quan trọng:** Không ép cứng `thr_pct` về một giá trị cao — chỉ mở rộng search space để Optuna **có quyền** khám phá, kết hợp với Cemetery-Aware Sampler (đã có sẵn) để tự tránh vùng chết. Đây là thay đổi tối thiểu, đúng tinh thần "để AI tự học" của toàn bộ Sprint 42.

### Bước 3 — Reset Cemetery CHỈ SAU Bước 2b

```bash
# Backup trước khi reset — không xóa vĩnh viễn
mv cache/evolution_cemetery.jsonl cache/evolution_cemetery_pre_sprint43.jsonl.bak
```

Lý do reset sau (không phải trước): với search space mới (80-99), nhiều gene "chết" trong cemetery cũ (đo trên search space cũ 80-93) không còn liên quan trực tiếp đến vùng mới (94-99) — nhưng cũng không hoàn toàn vô nghĩa (vùng 80-93 cũ vẫn còn giá trị tham khảo). Khuyến nghị: **giữ nguyên cemetery cũ, không reset**, để Optuna tiếp tục học từ toàn bộ lịch sử — chỉ reset nếu sau khi chạy Bước 2b vẫn thấy signal Cemetery đang chặn cả vùng mới một cách bất thường.

### Bước 4 — Chạy lại toàn bộ 18 stream, ưu tiên match2 trước

Chạy `match2` (m1/m2/m3) trước — đây là bằng chứng quyết định (Section 3), nếu sau khi mở rộng search space mà match2 vẫn sập DD=100%, giả thuyết Dilution Math cần xem xét lại, có khả năng còn nguyên nhân khác chưa phát hiện.

### Bước 5 — Verify A_Allocator theo đúng thứ tự đã cảnh báo

Chỉ retrain `a_allocator` sau khi TOÀN BỘ M1/M2/M3 đã pass Outer Gate với search space mới, và `verify_retrain_order_sprint42.py` (đã Top xuất ở review trước) chạy PASS.

---

## 7. Rủi ro cần theo dõi sau khi sửa

| Rủi ro | Cách phát hiện | Hành động |
|---|---|---|
| Mở rộng thr_pct lên 99 khiến bet quá ít (< 3 số/ngày) → không đủ volume để học | Log `avg_bets_per_day` trong mỗi Optuna trial | Nếu volume quá thấp, xem xét kéo dài `time_budget_seconds` để bù |
| Sau khi sửa, TẤT CẢ stream vẫn fail Outer Gate ở mọi thr_pct | Chạy diagnose script lại, kiểm tra `day_hit_rate_pct` ở mọi bucket | Đây là tín hiệu model THỰC SỰ không có edge — cần quay lại review feature engineering, không phải risk management |
| Payout config verify cho thấy số liệu đúng NHƯNG vẫn quá thấp theo tiêu chuẩn thị trường thực | So sánh với tỷ lệ ăn thực tế của nhà cái | Đây không phải bug code — là giới hạn kinh doanh thực sự, cần đánh giá lại tính khả thi của việc trade top2/top3 |
| A_Allocator tiếp tục fail dù M1/M2/M3 đã pass | Chạy lại `verify_retrain_order` | Kiểm tra sâu hơn feature `_build_performance_features()` có đang đọc đúng audit log mới không |

---

*Phân tích được thực hiện bởi Hội đồng chuyên gia AI, kiểm chứng bằng đại số trực tiếp trên code thực tế*
*Version: 1.0 | Liên kết: sprint42-final-completion-plan.md*
