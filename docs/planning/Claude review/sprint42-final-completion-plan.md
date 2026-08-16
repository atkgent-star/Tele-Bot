# Sprint 42 — Bản Hoàn Thiện Cuối Cùng (Sprint 42.5 Pre-flight)
*Hội đồng chuyên gia: Data Scientist · ML Engineer · AI Architect*
*Đánh giá: sprint42-evolutionary-renaissance.md (v2, đã approved + đã triển khai một phần)*
*Version: 3.0 — Final polish trước khi coi Sprint 42 là DONE*

---

## Xác nhận trước tiên: Lỗ hổng chí mạng đã được vá đúng

Ở lượt review trước, hội đồng đã chỉ ra: *"Sprint 42 chỉ sửa Inner CV, nhưng Outer WFO Gate vẫn promote champion dựa trên `total_oos_pnl >= min_pnl`, bỏ qua hình dạng equity curve — nghĩa là 115-ngày losing streak vẫn có thể lọt qua."*

Bản cập nhật này đã thêm chính xác **Bước 5b — Outer Gate Check** ở đúng vị trí (trước `promote_if_qualified()`, kiểm tra `max_lose_streak`, `max_drawdown_pct`, `final_bankroll` trên toàn bộ OOS set gộp từ tất cả fold). Đây là điểm mấu chốt nhất và đã được giải quyết đúng.

Baseline Audit (Bước 0) cũng đã chạy và cho ra số liệu định lượng cụ thể (Section 9.4) — đây là bằng chứng khoa học tốt để so sánh trước/sau.

**Kết luận: Không cần sửa lại kiến trúc.** Phần còn lại là 6 điểm tinh chỉnh kỹ thuật để đảm bảo các cơ chế mới hoạt động đúng như thiết kế, không có lỗ hổng ẩn.

---

## Mục lục

1. [Gap A — Thứ tự retrain M1/M2/M3 → M8 → A_Allocator chưa là gate bắt buộc](#1-gap-a)
2. [Gap B — MAX_ALLOWED_LOSE_STREAK không dựa trên baseline thực tế](#2-gap-b)
3. [Gap C — Cemetery Distance chưa chuẩn hóa scale](#3-gap-c)
4. [Gap D — Outer Gate concatenation qua nhiều fold chưa rõ ràng](#4-gap-d)
5. [Gap E — Backfill OOS Audit cần là Task chính thức, không chỉ ghi chú rủi ro](#5-gap-e)
6. [Gap F — Thiếu Post-Fix Audit đối chứng với Baseline](#6-gap-f)
7. [Bổ sung nhỏ — VND unit documentation](#7-bổ-sung-nhỏ)
8. [Sprint 42.5 — Bảng Task cuối cùng](#8-sprint-425-bảng-task)
9. [Checklist trước khi tuyên bố Sprint 42 DONE](#9-checklist-hoàn-tất)

---

## 1. Gap A — Thứ tự retrain chưa là gate bắt buộc

### Vấn Top

Kiến trúc: `M1/M2/M3 → M8 → A_Allocator`, mỗi tầng đều tiêu thụ OOS Audit Log của tầng dưới. Task DS-1 (Bankroll Tracking OOS) thêm 3 trường mới (`bankroll_before`, `bankroll_after`, `drawdown_pct`) vào audit log — nhưng Task DS-1 và Bước 4 (A_Allocator) đều đánh dấu "✅ DONE" trong Section 9 **mà không có xác nhận rõ ràng về thứ tự thực hiện**. Nếu A_Allocator được train bằng audit log **cũ** (trước khi DS-1 chạy), feature `current_drawdown` trong `_build_performance_features()` sẽ tính từ dữ liệu thiếu hoặc placeholder, không phải giá trị thật.

### Giải pháp — Verification Task bắt buộc

```python
# scripts/verify_retrain_order_sprint42.py
"""
Xác nhận A_Allocator và M8 được train trên audit log ĐÃ có bankroll tracking
(sau Outer Gate + DS-1), không phải audit log cũ.
"""
import json
import glob
from pathlib import Path

def verify_audit_log_freshness():
    errors = []

    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    if not audit_files:
        errors.append("Không tìm thấy file audit log nào.")
        return errors

    for f in audit_files:
        with open(f) as fh:
            lines = fh.readlines()
        if len(lines) < 2:
            continue
        # Dòng đầu là header, dòng 2 là trade đầu tiên
        first_trade = json.loads(lines[1])
        required_fields = {"bankroll_before", "bankroll_after", "drawdown_pct"}
        missing = required_fields - set(first_trade.keys())
        if missing:
            errors.append(
                f"{f}: THIẾU trường {missing}. "
                f"File này được tạo TRƯỚC Task DS-1 — cần retrain lại."
            )

    return errors


def verify_a_allocator_feature_source():
    """
    Kiểm tra A_Allocator model hiện tại được train sau khi nào,
    so với timestamp mới nhất của các audit log nó tiêu thụ.
    """
    a_model_meta = Path("cache/models/a_allocator_latest_pkl_meta.json")
    if not a_model_meta.exists():
        return ["A_Allocator model metadata không tồn tại — chưa train."]

    a_trained_at = json.loads(a_model_meta.read_text())["created_at"]

    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    newest_audit_mtime = max(Path(f).stat().st_mtime for f in audit_files)

    errors = []
    import pandas as pd
    if pd.Timestamp(a_trained_at) < pd.Timestamp.fromtimestamp(newest_audit_mtime):
        errors.append(
            "A_Allocator được train TRƯỚC KHI audit log mới nhất được tạo. "
            "Cần retrain lại A_Allocator SAU KHI toàn bộ M1/M2/M3/M8 đã retrain xong."
        )
    return errors


if __name__ == "__main__":
    all_errors = verify_audit_log_freshness() + verify_a_allocator_feature_source()
    if all_errors:
        print("[VERIFY FAIL]")
        for e in all_errors:
            print(f"  ✗ {e}")
        raise SystemExit(1)
    print("[VERIFY PASS] Thứ tự retrain đúng, dữ liệu nhất quán.")
```

**Thứ tự retrain bắt buộc — chốt lại tường minh:**

```
1. Retrain TOÀN BỘ M1/M2/M3 (18 streams) với Inner CV mới + Outer Gate + DS-1
   → Audit log mới có đủ bankroll_before/after/drawdown_pct
2. Chạy verify_audit_log_freshness() → PHẢI PASS trước khi sang bước 3
3. Retrain M8 (dùng audit log MỚI của M1/M2/M3)
4. Retrain A_Allocator (dùng audit log MỚI của M1/M2/M3 + M8)
5. Chạy verify_a_allocator_feature_source() → PHẢI PASS
```

**DoD Gap A:**
- [ ] `scripts/verify_retrain_order_sprint42.py` tồn tại và chạy PASS
- [ ] Nếu bất kỳ audit log nào thiếu 3 trường DS-1 → retrain lại stream đó TRƯỚC
- [ ] A_Allocator chỉ được coi là "DONE" thật sự sau khi verify pass, không chỉ vì code đã chạy không lỗi

---

## 2. Gap B — MAX_ALLOWED_LOSE_STREAK không dựa trên baseline thực tế

### Vấn Top

Bước 5b ví dụ: *"M1 strict hơn (max 20 ngày), M3 loose hơn (max 35 ngày)"*. Nhưng Baseline Audit (Section 9.4) cho thấy con số thực tế hoàn toàn khác quy mô:

```
m1_match2: max_lose_streak = 11    ← 20 ngày là hợp lý
m1_top2:   max_lose_streak = 144   ← 20 ngày sẽ loại bỏ MỌI champion
m1_top3:   max_lose_streak = 876   ← 20 hay 35 đều vô nghĩa
```

Rủi ro đã tự nêu trong Section 6: *"Outer Gate quá strict → không có Champion nào pass. Bắt đầu với ngưỡng loose, siết dần."* Nhưng giá trị ví dụ (20/35) lại **không nhất quán với chính khuyến nghị "bắt đầu loose" đó** — với stream top2/top3, 20-35 ngày không phải "loose", mà là "loại bỏ hoàn toàn ngay từ đầu".

### Giải pháp — Data-driven initial threshold

```python
# src/config/outer_gate_config.py

def compute_initial_lose_streak_thresholds(
    baseline_audit_path: str = "cache/baseline_audit_sprint42.json",
    tightening_factor: float = 0.70,  # Sprint 42: siết 30% so với baseline
) -> dict:
    """
    Tính MAX_ALLOWED_LOSE_STREAK ban đầu cho từng stream dựa trên
    số liệu baseline thực tế, KHÔNG dùng giá trị tùy ý cố định.

    Logic: threshold_initial = baseline_max_lose_streak * tightening_factor
    Đây là bước siết đầu tiên (30%), các sprint sau sẽ tiếp tục siết dần
    (vd: 0.70 → 0.50 → 0.30 qua các sprint tiếp theo) cho đến khi đạt
    mức chấp nhận được về business (vd: không quá 20-30 ngày thực sự).
    """
    import json
    baseline = json.loads(open(baseline_audit_path).read())

    thresholds = {}
    for stream, metrics in baseline.items():
        baseline_streak = metrics["max_lose_streak"]
        initial_threshold = max(10, int(baseline_streak * tightening_factor))
        thresholds[stream] = initial_threshold

    return thresholds


# Kết quả dự kiến với data baseline hiện có:
# {
#   "m1_match2": 10,   # 11 * 0.7 ≈ 7.7 → floor tại 10
#   "m2_match2": 10,   # 15 * 0.7 = 10.5 → 10
#   "m3_match2": 14,   # 20 * 0.7 = 14
#   "m1_top2":   100,  # 144 * 0.7 ≈ 100  ← Vẫn "loose" so với 20 cứng nhắc
#   "m2_top2":   113,
#   "m3_top2":   130,
#   "m1_top3":   613,  # 876 * 0.7 ≈ 613  ← Sprint 42 SIẾT LẦN 1, chưa phải mục tiêu cuối
# }
```

**Lộ trình siết dần qua các Sprint** (Top xuất, cần xác nhận với business):

| Sprint | tightening_factor | Ý nghĩa |
|---|---|---|
| 42 (hiện tại) | 0.70 | Siết 30% — chặn các trường hợp cực đoan nhất trước |
| 43 | 0.50 | Siết thêm nếu Inner CV mới đã cải thiện đáng kể |
| 44 | 0.30 hoặc mục tiêu cố định (vd 30 ngày) | Mục tiêu cuối cùng theo risk tolerance thực tế |

**Lưu ý quan trọng cho stream top3:** Nếu ngay cả sau nhiều sprint siết dần, `top3` vẫn không thể đưa `max_lose_streak` xuống dưới ngưỡng chấp nhận được (business risk tolerance), đây có thể là tín hiệu rằng **stream này không khả thi để trade với feature/kiến trúc hiện tại** — quyết định đúng khi đó là tạm dừng (bench) stream, không phải hạ tiếp threshold để ép nó pass.

**DoD Gap B:**
- [ ] `compute_initial_lose_streak_thresholds()` chạy trên `baseline_audit_sprint42.json` thực tế
- [ ] Bảng threshold theo stream được lưu vào `config/outer_gate_thresholds_sprint42.json`
- [ ] Outer Gate đọc threshold theo stream từ file này, không hardcode 20/35 trong code
- [ ] Ghi rõ trong docs: nếu stream nào không pass được sau 3 sprint siết dần → Top xuất bench thay vì tiếp tục nới lỏng

---

## 3. Gap C — Cemetery Distance chưa chuẩn hóa scale

### Vấn Top

`CemeteryAwareSampler` tính khoảng cách Euclidean giữa gene ứng viên và các "bia mộ". Nhưng gene có 4+ tham số với scale rất khác nhau:

```
kelly_fraction:   0.01 - 0.30      (range = 0.29)
max_dd_limit:     0.15 - 0.60      (range = 0.45)
daily_penalty:    1,000 - 50,000   (range = 49,000)
dd_penalty_mult:  0.5 - 5.0        (range = 4.5)
max_depth:        2 - 8            (range = 6)
learning_rate:    0.01 - 0.15      (log-scale)
```

Nếu tính Euclidean distance trực tiếp trên các giá trị thô, `daily_penalty` (range ~49,000) sẽ **áp đảo hoàn toàn** mọi chiều khác — hệ thống thực chất chỉ đang so sánh "daily_penalty gần nhau hay không", bỏ qua kelly_fraction/max_dd_limit/max_depth gần như hoàn toàn.

### Giải pháp — Min-Max normalize trước khi tính distance

```python
# src/strategy/cemetery_aware_sampler.py

GENE_SEARCH_SPACE = {
    "max_depth":        (2, 8),
    "lr":               (0.01, 0.15),      # log-scale, xem note bên dưới
    "sub":              (0.6, 1.0),
    "col":              (0.6, 1.0),
    "lambda":           (0.5, 5.0),
    "kelly_fraction":   (0.01, 0.30),
    "max_dd_limit":     (0.15, 0.60),
    "daily_penalty":    (1_000, 50_000),   # log-scale, xem note bên dưới
    "dd_penalty_mult":  (0.5, 5.0),
}

LOG_SCALE_PARAMS = {"lr", "daily_penalty"}  # Các param suggest với log=True trong Optuna


def normalize_gene_vector(gene: dict) -> np.ndarray:
    """
    Chuẩn hóa TẤT CẢ tham số về [0, 1] trước khi tính Euclidean distance.
    Bắt buộc — nếu không, daily_penalty sẽ áp đảo mọi chiều khác.
    """
    normalized = []
    for param, (lo, hi) in GENE_SEARCH_SPACE.items():
        val = gene.get(param, (lo + hi) / 2)  # Fallback về giữa range nếu thiếu

        if param in LOG_SCALE_PARAMS:
            # Normalize trong không gian log để phản ánh đúng cách Optuna sample
            log_lo, log_hi = np.log(lo), np.log(hi)
            log_val = np.log(max(val, lo))
            norm_val = (log_val - log_lo) / (log_hi - log_lo)
        else:
            norm_val = (val - lo) / (hi - lo)

        normalized.append(np.clip(norm_val, 0, 1))

    return np.array(normalized)


def compute_cemetery_distance(candidate_gene: dict, dead_gene: dict) -> float:
    v1 = normalize_gene_vector(candidate_gene)
    v2 = normalize_gene_vector(dead_gene)
    return float(np.linalg.norm(v1 - v2))
```

**DoD Gap C:**
- [ ] `normalize_gene_vector()` tồn tại, áp dụng min-max (hoặc log-scale cho `lr`/`daily_penalty`)
- [ ] `compute_cemetery_distance()` dùng vector đã chuẩn hóa, không dùng giá trị thô
- [ ] Test: 2 gene chỉ khác `daily_penalty` (giữ nguyên các tham số khác) phải cho distance nhỏ hơn nhiều so với 2 gene khác nhau ở `kelly_fraction` — xác nhận không bị 1 chiều áp đảo

---

## 4. Gap D — Outer Gate concatenation qua nhiều fold chưa rõ ràng

### Vấn Top

Bước 5b nói "kiểm tra toàn bộ OOS set (không phải chỉ fold cuối)" — đúng hướng, nhưng chưa rõ **cách nối các fold lại thành một chuỗi bankroll simulation**. Có 2 cách khả dĩ:
1. Reset bankroll ở đầu mỗi fold, đánh giá pass/fail độc lập từng fold, rồi yêu cầu TẤT CẢ fold đều pass.
2. Gộp toàn bộ `oos_log` từ 5 fold theo thứ tự ngày thực tế (`date`), chạy MỘT bankroll simulation liên tục từ đầu đến cuối — mô phỏng đúng như hệ thống chạy live liên tục qua nhiều năm.

Cách 2 đúng về mặt triết lý Walk-Forward hơn (phản ánh "nếu triển khai live suốt từ 2018 đến 2024 thì sẽ ra sao"), nhưng cần lưu ý: mỗi fold có thể có `best_gene` khác nhau (Optuna độc lập mỗi fold) — cần lưu **gene nào được dùng cho từng trade** để mô phỏng đúng, vì kelly_fraction/max_dd_limit thay đổi theo từng giai đoạn retrain thực tế.

### Giải pháp — Concatenate theo ngày + lưu gene_used per trade

```python
# Bổ sung vào oos_log khi build trong run_infinite_loop() — mỗi trade cần biết
# gene nào tạo ra threshold/kelly_fraction của nó
oos_log.append({
    "date":          str(df_row.get("date", "")),
    "number":        int(df_row.get("number", 0)),
    "fold_id":       fold.fold_id,
    "proba":         round(pred, 6),
    "threshold":     round(threshold, 6),
    "allocated":     allocated,
    "hit":           hit,
    "pnl":           int(pnl),
    "train_period":  f"{fold.train_start}→{fold.train_end}",
    "gene_used":      best_gene,          # ← MỚI: gene của fold này
})


def run_outer_gate_bankroll_simulation(
    all_oos_logs: list,
    initial_bankroll: float,
    max_allowed_lose_streak: int,
    max_allowed_drawdown: float,
) -> dict:
    """
    Concatenate TOÀN BỘ oos_log từ mọi fold theo thứ tự ngày thực tế,
    chạy MỘT chuỗi bankroll simulation liên tục — mô phỏng đúng
    'nếu hệ thống chạy live liên tục qua toàn bộ giai đoạn OOS'.

    Mỗi trade dùng kelly_fraction/max_dd_limit từ gene_used của CHÍNH
    fold đã tạo ra nó — không dùng một gene cố định cho toàn bộ simulation.
    """
    sorted_trades = sorted(all_oos_logs, key=lambda t: t["date"])

    bankroll = initial_bankroll
    peak = bankroll
    current_lose_streak = 0
    max_lose_streak_observed = 0
    max_dd_observed = 0.0

    for trade in sorted_trades:
        if not trade["allocated"]:
            continue

        gene = trade["gene_used"]
        kelly_fraction = gene.get("kelly_fraction", 0.05)
        bet_size = bankroll * kelly_fraction

        if trade["hit"]:
            bankroll += bet_size * gene.get("payout_ratio", 2.5)
            current_lose_streak = 0
        else:
            bankroll -= bet_size
            current_lose_streak += 1
            max_lose_streak_observed = max(max_lose_streak_observed, current_lose_streak)

        peak = max(peak, bankroll)
        dd = (peak - bankroll) / peak if peak > 0 else 1.0
        max_dd_observed = max(max_dd_observed, dd)

        if bankroll <= 0:
            break  # Sudden death trong outer gate — dừng luôn

    return {
        "final_bankroll":     bankroll,
        "max_lose_streak":    max_lose_streak_observed,
        "max_drawdown_pct":   max_dd_observed,
        "passed": (
            max_lose_streak_observed <= max_allowed_lose_streak and
            max_dd_observed <= max_allowed_drawdown and
            bankroll > 0
        ),
    }
```

**DoD Gap D:**
- [ ] `gene_used` được lưu vào mỗi trade trong `oos_log`
- [ ] `run_outer_gate_bankroll_simulation()` nối các fold theo ngày thực tế, không đơn giản cộng dồn theo fold riêng lẻ
- [ ] Test: simulation dừng ngay khi `bankroll <= 0`, không tiếp tục tính các trade sau đó

---

## 5. Gap E — Backfill OOS Audit cần là Task chính thức

### Vấn Top

Rủi ro trong Section 6: *"M8 cần OOS audit của M1+M2+M3 để train, nhưng OOS audit chưa đủ → Backfill OOS audit từ lịch sử"*. Đây chỉ là một dòng ghi chú giảm thiểu rủi ro, không có Task/Acceptance riêng như các phần khác của tài liệu — không nhất quán với mức độ chi tiết của toàn bộ plan.

### Giải pháp — Định nghĩa thành Task chính thức

```
Task BF-1: Backfill Historical OOS Audit (P0 — chặn trước khi train M8/A_Allocator)

Mục tiêu: Đảm bảo mỗi stream M1/M2/M3 có tối thiểu N năm audit log
liên tục để M8/A_Allocator có đủ dữ liệu tính rolling features
(win_rate_30d cần tối thiểu 30 ngày liên tục, current_streak cần lịch sử
đủ dài để không bị nhiễu bởi những ngày đầu thiếu warm-up).

Acceptance:
- [ ] Mỗi stream có audit log liên tục tối thiểu 3 năm (tính từ ngày sớm nhất
      đến ngày muộn nhất trong oos_log, không có khoảng trống quá 30 ngày)
- [ ] Script `scripts/check_audit_completeness.py` chạy PASS cho tất cả 18 stream
- [ ] Nếu stream nào thiếu, chạy lại run_infinite_loop() cho đúng stream đó
      trước khi cho phép M8/A_Allocator đọc dữ liệu của nó
```

```python
# scripts/check_audit_completeness.py
import glob, json
import pandas as pd

MIN_YEARS_REQUIRED = 3
MAX_GAP_DAYS = 30

def check_audit_completeness() -> dict:
    results = {}
    for f in glob.glob("models_champion/*_oos_audit.jsonl"):
        stream = f.split("/")[-1].split("_win_")[0]
        with open(f) as fh:
            lines = [json.loads(l) for l in fh.readlines()[1:]]  # Bỏ header

        if not lines:
            results[stream] = {"pass": False, "reason": "Audit log rỗng"}
            continue

        dates = sorted(pd.to_datetime([t["date"] for t in lines]))
        span_years = (dates[-1] - dates[0]).days / 365.25
        gaps = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
        max_gap = max(gaps) if gaps else 0

        passed = span_years >= MIN_YEARS_REQUIRED and max_gap <= MAX_GAP_DAYS
        results[stream] = {
            "pass": passed,
            "span_years": round(span_years, 2),
            "max_gap_days": max_gap,
        }

    return results
```

**DoD Gap E:**
- [ ] Task BF-1 chính thức có trong bảng tổng hợp Section 8.4
- [ ] `check_audit_completeness()` chạy PASS cho toàn bộ 18 stream trước khi train M8/A_Allocator

---

## 6. Gap F — Thiếu Post-Fix Audit đối chứng với Baseline

### Vấn Top

Bước 0 (Baseline Audit) đã tạo `cache/baseline_audit_sprint42.json` với số liệu rất giá trị (Section 9.4). Nhưng Section 9.5 "Còn lại cho Sprint 43" chỉ ghi *"Chạy lại WFO training lần đầu với code mới để kiểm tra Outer Gate hoạt động đúng"* — không có kế hoạch tường minh để tạo **Post-Fix Audit** cùng schema và so sánh trực tiếp với Baseline. Nếu không khép vòng so sánh này, Sprint 42 sẽ thiếu bằng chứng định lượng cho việc "đã sửa xong".

### Giải pháp — Task chính thức cho Sprint 43

```python
# src/scripts/post_fix_audit_sprint43.py
"""
Chạy lại đúng logic của baseline_audit_sprint42.py NHƯNG trên các champion
MỚI (đã qua Inner CV Bankroll + Outer Gate), để so sánh trực tiếp.
"""
import json

def generate_comparison_report():
    baseline = json.loads(open("cache/baseline_audit_sprint42.json").read())
    post_fix = json.loads(open("cache/post_fix_audit_sprint43.json").read())

    comparison = []
    for stream in baseline:
        b = baseline[stream]
        p = post_fix.get(stream, {})
        comparison.append({
            "stream":                  stream,
            "max_lose_streak_before":  b["max_lose_streak"],
            "max_lose_streak_after":   p.get("max_lose_streak", "N/A"),
            "max_drawdown_before":     b["max_drawdown_pct"],
            "max_drawdown_after":      p.get("max_drawdown_pct", "N/A"),
            "improvement_pct": round(
                (1 - p.get("max_lose_streak", b["max_lose_streak"]) /
                 max(b["max_lose_streak"], 1)) * 100, 1
            ) if p.get("max_lose_streak") is not None else "N/A",
        })

    with open("reports/sprint42_before_after_comparison.json", "w") as f:
        json.dump(comparison, f, indent=2, ensure_ascii=False)

    print("=== Sprint 42 — Before/After Comparison ===")
    for row in comparison:
        print(f"{row['stream']:15s} | streak: {row['max_lose_streak_before']:>5} → "
              f"{row['max_lose_streak_after']:>5} | "
              f"improvement: {row['improvement_pct']}%")
```

**DoD Gap F:**
- [ ] `post_fix_audit_sprint43.py` chạy và tạo `cache/post_fix_audit_sprint43.json` cùng schema với baseline
- [ ] `reports/sprint42_before_after_comparison.json` tồn tại
- [ ] Đặc biệt xác nhận: stream `m1_top3` (876 ngày baseline) có cải thiện đáng kể hoặc được quyết định bench

---

## 7. Bổ sung nhỏ — VND unit documentation

Section 9.2 ghi *"Bankroll `100_000.0` (100 tỷ VND)"* — không khớp về đơn vị. Nếu `INITIAL_BANKROLL` dùng đơn vị "nghìn VND" (nhất quán với `cost=23.0`, `payout=80.0` là nghìn đồng/điểm), thì `100_000` đơn vị = 100,000,000 VND = **100 triệu VND**, không phải 100 tỷ. Top xuất sửa lại chú thích trong changelog và thêm một dòng comment cố định trong code để tránh nhầm lẫn tương lai:

```python
# src/config/gene_schema.py — thêm comment rõ ràng, một lần duy nhất
INITIAL_BANKROLL = 10_000.0
# ĐƠN VỊ: nghìn VND (nhất quán với cost/payout trong get_payout_config()).
# 10_000.0 đơn vị = 10,000,000 VND = 10 triệu VND.
# TUYỆT ĐỐI không đổi đơn vị này mà không cập nhật đồng bộ cost/payout.
```

**DoD:** Comment về đơn vị được thêm vào nơi định nghĩa `INITIAL_BANKROLL`, chú thích sai trong Section 9.2 được sửa lại thành "100 triệu VND".

---

## 8. Sprint 42.5 — Bảng Task cuối cùng

| # | Task | Priority | Phụ thuộc | Acceptance |
|---|------|---------|-----------|-----------|
| A | Verify retrain order (M1/2/3 → M8 → A) | **P0** | Sau khi tất cả stream retrain xong | `verify_retrain_order_sprint42.py` PASS |
| B | Data-driven MAX_ALLOWED_LOSE_STREAK | **P0** | Baseline Audit đã có | `outer_gate_thresholds_sprint42.json` tồn tại, theo từng stream |
| BF-1 | Backfill Historical OOS Audit | **P0** | Trước khi train M8/A | `check_audit_completeness()` PASS cho 18 stream |
| C | Normalize Cemetery Distance | P1 | Không phụ thuộc | Test 2 gene khác 1 chiều distance nhỏ hơn khác nhiều chiều |
| D | Outer Gate concat theo ngày + gene_used | P1 | Cần sau khi retrain xong M1/2/3 | `gene_used` có trong oos_log, simulation dừng đúng lúc bankroll<=0 |
| F | Post-Fix Audit đối chứng | P1 (Sprint 43) | Sau khi A hoàn tất | `sprint42_before_after_comparison.json` tồn tại |
| — | Sửa chú thích VND | P2 | Không phụ thuộc | Comment rõ đơn vị trong `gene_schema.py` |

---

## 9. Checklist trước khi tuyên bố Sprint 42 DONE

```
□ Tất cả 18 stream M1/M2/M3 đã retrain với Inner CV Bankroll + Outer Gate mới
□ verify_retrain_order_sprint42.py PASS — không stream nào dùng audit log cũ
□ MAX_ALLOWED_LOSE_STREAK được tính từ baseline thực tế, không phải số tùy ý
□ check_audit_completeness() PASS cho toàn bộ 18 stream
□ Cemetery distance đã normalize, test xác nhận không bị 1 chiều áp đảo
□ Outer Gate simulation nối các fold theo ngày thực tế, có gene_used per trade
□ M8 retrain SAU KHI M1/M2/M3 xong, dùng audit log MỚI
□ A_Allocator retrain SAU KHI M8 xong, dùng audit log MỚI của cả 2 tầng dưới
□ post_fix_audit_sprint43.json được tạo, so sánh trực tiếp với baseline
□ Stream nào không cải thiện đáng kể (đặc biệt m1_top3) có quyết định rõ ràng:
    tiếp tục siết threshold, hay bench (tạm dừng) stream đó
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI, dựa trên Sprint 42 v2 đã approved và log triển khai thực tế*
*Version: 3.0 | Liên kết: epic12-vanguard-architecture-v2.md · sprint-20-full-review-v2.1.md*
