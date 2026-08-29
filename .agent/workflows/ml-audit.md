---
description: ML Champion Audit — Tính toán lại độc lập 8 chỉ số tài chính và so sánh thông số Gene/Champion (Sandbox Backtest v2.0)
---

# /ml-audit — Champion Gene & Financial Metrics Auditor (v2.0) 🔬

## Mục Đích
Công cụ "Viện Kiểm Sát" độc lập: **Chạy Sandbox Backtest lại từ đầu** với Gene của Champion,
đối soát **8 CHỈ SỐ TÀI CHÍNH CỐT LÕI** giữa con số "Ghi nhận trong JSON" và "Thực tế tính lại":
- 💵 **Net PnL (₫)**: Lợi nhuận ròng thực tế.
- 🎯 **Tỷ lệ thắng (Win Rate %)**: Tỷ lệ trúng cược thực tế.
- 📊 **Tổng số lệnh (n_trades)**: Số lượng lượt giải ngân.
- 📉 **Sụt giảm vốn lớn nhất bằng tiền (Max Drawdown VND)**: Mức lỗ sâu nhất từ đỉnh.
- 🛡️ **Vốn Thực Bỏ / Required Capital (₫)**: Vốn đệm cần thiết móc hầu bao.
- 🔄 **Tổng Vốn Luân Chuyển / Turnover (₫)**: Tiền cược quay vòng tích lũy.
- 📈 **Biên Lợi Nhuận ROI trên Vốn Luân Chuyển (%)**.
- 🚀 **Tỷ Suất Hoàn Vốn ROE trên Vốn Thực Bỏ (%)**.
- ⏳ **Phân tích Thoái Hóa Theo Thời Gian (Temporal Drift)**: So sánh WinRate nửa đầu vs nửa sau OOS.

**Khác biệt so với `/ml-analyze`:**
- `/ml-analyze` $\to$ **Đọc dữ liệu nhanh** tổng hợp từ JSON (< 1 giây, bức tranh toàn cảnh 9 bước).
- `/ml-audit`   $\to$ **Tính toán lại từ đầu** bằng Sandbox độc lập (5-20 giây, kiểm chứng sâu 8 chỉ số).

---

## Cú Pháp Lệnh

```bash
/ml-audit                               → Kiểm toán toàn bộ Champions
/ml-audit --model MB_m2_combo2_win_468  → Kiểm toán 1 model cụ thể
/ml-audit --recent 5                    → Kiểm toán 5 Champions mới nhất
/ml-audit --anomaly                     → Chỉ kiểm toán các model bị nghi vấn (WinRate=100%, Kelly=0, ROE ảo)
/ml-audit --stream match2               → Kiểm toán toàn bộ stream match2
/ml-audit --compare model_A model_B     → So sánh 2 thế hệ Model cùng stream
/ml-audit --json                        → Xuất kết quả kiểm toán định dạng JSON
```

---

## Quy Trình Kiểm Toán 5 Nhiệm Vụ

### NHIỆM VỤ 1: Sandbox Backtest Đa Chiều
1. Nạp `*_threshold.json` của model đang kiểm toán (`best_gene`, `lineage`, `recorded metrics`).
2. Xác định Region (MB/MT/MN) và Stream (match2/top2/combo2...) để nạp bảng Payout chuẩn.
3. Thu thập dữ liệu OOS từ `_oos_audit.jsonl` hoặc `_equity_curve.json`.
4. Chạy mô phỏng Sandbox Backtest qua `evaluate_gene_sandbox()`.
5. Thu về 8 chỉ số tài chính tính lại và phân tích Temporal Drift.

---

### NHIỆM VỤ 2: Bảng Đối Soát 8 Chỉ Số Tài Chính (Diff Report)

| Chỉ Số Cốt Lõi | Ghi Nhận (Recorded) | Tính Lại (Audited) | Độ Lệch (Diff %) | Tiêu Chuẩn Đánh Giá |
|---|:---:|:---:|:---:|:---|
| **1. Net PnL (₫)** | `+47,236,071 đ` | `+987,662 đ` | **97.9%** | $\le 5\%$ PASS, $> 15\%$ FAIL |
| **2. Tỷ Lệ Thắng (Win Rate)** | `49.48%` | `49.48%` | **0.0%** | $\le 5\%$ PASS, $> 15\%$ FAIL |
| **3. Tổng Số Lệnh (Trades)** | `5,160` | `5,160` | **0.0%** | $\le 5\%$ PASS, $> 10\%$ FAIL |
| **4. Max Drawdown (₫)** | `150,012 đ` | `480,000 đ` | **68.7%** | $> 20\%$ Underestimation $\to$ FAIL |
| **5. Vốn Thực Bỏ (Required Cap)** | `180,014 đ` | `576,000 đ` | **68.7%** | $> 20\%$ Underestimation $\to$ FAIL |
| **6. Vốn Luân Chuyển (Turnover)** | `10,861,784 đ` | `10,861,784 đ` | **0.0%** | $\le 5\%$ PASS, $> 15\%$ FAIL |
| **7. Turnover ROI (%)** | `434.88%` | `9.09%` | **97.9%** | $\le 5\%$ PASS, $> 15\%$ FAIL |
| **8. Capital ROE (%)** | `26,240.16%` | `171.46%` | **99.3%** | $> 15\%$ Distortion $\to$ FAIL |

---

### NHIỆM VỤ 3: Nhận Diện Dị Thường & Phân Loại Lỗi (Anomaly Classification)

| Mã Lỗi / Pattern | Dấu hiệu nhận diện | Nguy cơ & Hành động |
|---|---|---|
| 🔴 **ROE_CAPITAL_DISTORTION** | ROE lệch $> 15\%$ so với tính lại do Vốn thực bỏ bị ghi thiếu | Phóng đại lợi nhuận, bắt buộc cách ly model |
| 🔴 **MAX_DD_UNDERESTIMATION** | Max DD VND thực tế lớn hơn ghi nhận $> 20\%$ | Nguy cơ đứt vốn thực chiến, điều chỉnh vốn đệm |
| 🔴 **PnL Diff > 50%** | PnL chênh lệch lớn giữa Recorded và Audited | Rò rỉ dữ liệu OOS hoặc sai logic tính toán |
| 🔴 **WinRate = 100% Suspect** | `win_rate >= 99.9%` với `n_trades > 100` | Lỗi đếm số hit hoặc rò rỉ nhãn |
| 🟡 **Kelly = 0 Phantom** | Gene có PnL dương nhưng `kelly = 0` | Gate cũ cắt Kelly trước khi lưu |
| 🟡 **TEMPORAL_DRIFT** | WinRate nửa sau OOS giảm $> 30\%$ so với nửa đầu | Dấu hiệu Overfitting phân rã theo thời gian |
| 🟡 **FLAT_BET_MISMATCH** | Vốn luân chuyển lệch $> 30\%$ | Ghi nhận tính flat bet nhưng gene đặt Kelly |

---

### NHIỆM VỤ 4: Lưu Trữ Kết Quả Kiểm Toán
1. **Per-Model Audit JSON**: `models_champion/{model}_audit.json`
   ```json
   {
     "audit_date": "2026-08-26T09:15:00",
     "audit_version": "v2.0",
     "status": "FAIL",
     "production_safe": false,
     "max_diff_pct": 97.9,
     "recorded": { "pnl": 47236071, "roi_on_required_capital_pct": 26240.16 },
     "audited": { "pnl": 987662.0, "roi_on_required_capital_pct": 171.46 },
     "bug_patterns": ["PnL Diff > 50%", "ROE_CAPITAL_DISTORTION"]
   }
   ```
2. **Báo cáo tổng hợp Markdown**: `docs/reports/champion_audit_YYYY-MM-DD.md`

---

### NHIỆM VỤ 5: Hành Động Sau Kiểm Toán (Auto-Suggested Actions)
- `❌ FAIL` $\to$ Gán `production_safe = false`, loại khỏi danh mục phát lệnh Live Trading.
- `⚠️ WARN` $\to$ Cảnh báo theo dõi `TEMPORAL_DRIFT`, khuyến nghị Retrain trên dữ liệu gần nhất.
- `✅ PASS` $\to$ Gán `production_safe = true`, đủ điều kiện đưa vào `/top10-experts`.

---

## Công Cụ Thực Thi Chính

```bash
# Kiểm toán toàn bộ models
python -m src.scripts.audit_champion_gene --all

# Kiểm toán 5 model mới nhất
python -m src.scripts.audit_champion_gene --recent 5

# So sánh 2 thế hệ Model
python -m src.scripts.audit_champion_gene --compare MB_m2_combo2_win_46894495_e7bc390c6b34 MB_m2_combo2_win_16845073_422bdf29

# Chạy Daemon tự động hàng ngày
python -m src.pipeline.daily_champion_auditor --daily
```

---

*ABI Framework v2.1.0 — Champion Gene & Financial Metrics Audit Protocol v2.0*
