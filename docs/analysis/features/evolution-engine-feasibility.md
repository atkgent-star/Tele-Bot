---
title: "Feasibility Analysis: DestinyQuant Evolution Engine v2"
description: "Phân tích khả thi 3 hướng nâng cấp dựa trên dữ liệu thực từ 111 Champion models"
date: 2026-05-31
ref: docs/brainstorm/evolution-engine-v2-2026-05-31.md
tags: [analysis, feasibility, ml]
---

# 📊 Phân Tích Khả Thi: DestinyQuant Evolution Engine v2

> **Nguồn dữ liệu**: 111 Champion Models trong `/models_champion/`, 7946 files trong `/models/` (~2.26 GB)
> **Ref**: [Brainstorm gốc](../brainstorm/evolution-engine-v2-2026-05-31.md)

---

## I. PHÁT HIỆN QUAN TRỌNG TỪ DỮ LIỆU THỰC

### 1.1. Tổng quan 111 Champion Models (MB — VIP Ensemble)

| Metric | Min | Max | Trung bình | Median |
|--------|-----|-----|-----------|--------|
| **Holdout PnL** | 8,000 VND | 4,268,000 VND | 1,783,703 VND | 1,779,000 VND |
| **Test PnL** | 3,411,000 VND | 7,478,000 VND | 4,356,820 VND | — |
| **Win Rate (Holdout)** | 14.5% | 37.6% | 23.1% | — |
| **Max Drawdown** | 4.8% | 35.4% | 15.0% | — |
| **Số lệnh (Bets)** | 20 | 432 | 98 | — |

### 1.2. 🔴 Phát hiện #1: BOTTLENECK — Win Rate là nút thắt cổ chai

Khi áp tiêu chí Champion từ brainstorm (PnL>0, DD<30%, WR>35%, Bets>100):

| Điều kiện | Đạt | Tỷ lệ | Đánh giá |
|-----------|-----|--------|----------|
| DD < 30% | 108/111 | **97%** | ✅ Rất dễ đạt — hệ thống quản rủi ro tốt |
| WR > 35% | **1/111** | **1%** | 🔴 **GẦN NHƯ KHÔNG MODEL NÀO ĐẠT** |
| Bets > 100 | 39/111 | 35% | ⚠️ Trung bình — nhiều model quá sniper |

> **Kết luận**: Ngưỡng WR > 35% **quá khắt khe** cho loại hình Match (match_2). Win Rate thực tế trung bình chỉ 23.1%. Cần **điều chỉnh lại tiêu chí phân hạng** phù hợp với đặc thù xác suất cơ sở (~3.7% cho mỗi số Match 2 chữ số, nhân odds 80/23 ≈ 3.48x).

**→ ĐỀ XUẤT ĐIỀU CHỈNH TIÊU CHÍ CHAMPION:**

| Hạng | Tiêu chí mới (đã calibrate) |
|------|----------------------------|
| 🏆 **Champion** | Holdout PnL > 1,500,000 **VÀ** DD < 25% **VÀ** WR > 20% **VÀ** Bets > 50 |
| 🥈 **Contender** | Holdout PnL > 500,000 **VÀ** DD < 35% |
| 🥉 **Prospect** | Holdout PnL > 0 nhưng không đủ tiêu chí Contender |
| 💀 **Zombie** | Holdout PnL < 0 nhưng Test PnL > 0 (overfitting rõ) |
| 🗑️ **Eliminated** | Holdout PnL < 0 **VÀ** Test PnL < 2,000,000 |

### 1.3. 🔴 Phát hiện #2: CORRELATION YẾU — Test PnL ≠ Holdout PnL

```
Pearson r = 0.2538  →  TƯƠNG QUAN YẾU
```

**Ý nghĩa**: Model lãi to trên Test Set **KHÔNG đảm bảo** lãi to trên Holdout. Điều này chứng minh:
- Selection bias khi chọn model dựa trên Test PnL đơn thuần
- **Walk-Forward validation LÀ BẮT BUỘC**, không phải nice-to-have
- Holdout validator hiện tại (1 window) chỉ là bước đầu, cần nhiều windows hơn

### 1.4. 🟡 Phát hiện #3: 60% Models sụt > 50% hiệu suất

| Nhóm | Số lượng | Tỷ lệ |
|------|----------|--------|
| Giữ >= 50% hiệu suất (Test → Holdout) | 44 | 40% |
| **Sụt > 50% hiệu suất** | **67** | **60%** |

**Ý nghĩa**: Đa số models bị **suy giảm nghiêm trọng** khi chuyển sang data chưa thấy. Đây là dấu hiệu overfitting hệ thống, cần:
- Tăng data training (10-15 năm thay vì 5 năm)
- Walk-Forward multi-window thay vì 1 split cố định
- Feature engineering robustness (giảm features nhạy cảm thời gian)

### 1.5. ✅ Phát hiện #4: Drawdown Management tốt

- 97% models có DD < 30% → Hệ thống 3-Tier Capital Allocation hoạt động hiệu quả
- Trung bình DD chỉ 15% → Quản trị rủi ro là thế mạnh hiện tại

### 1.6. 🟡 Phát hiện #5: Disk Usage CRITICAL — 2.26 GB cho /models/

| Thư mục | Dung lượng | Số files |
|---------|-----------|----------|
| `/models/` | **2,257 MB** | 7,946 |
| `/models_champion/` | 98.6 MB | 333 |

→ **~2.16 GB rác** (models không dùng) cần cleanup ngay lập tức.

---

## II. ĐÁNH GIÁ 3 TRỤC NÂNG CẤP

### TRỤC 1: Hệ Thống Báo Cáo ML (Model Report Card)

| Tiêu chí | Đánh giá | Chi tiết |
|----------|----------|---------|
| **Khả thi** | ⭐⭐⭐⭐⭐ | Dữ liệu đã có sẵn, chỉ cần aggregate và format |
| **Giá trị** | ⭐⭐⭐⭐⭐ | Hiện đang "mù" — không biết model nào tốt nhất |
| **Rủi ro** | ⭐ (thấp) | Thuần đọc/phân tích, không can thiệp training |
| **Effort** | 2-3 ngày code | `model_evaluator.py` + `model_leaderboard.py` |

**VERDICT: TRIỂN KHAI NGAY** ✅

**Lưu ý quan trọng**: Cần **calibrate lại tiêu chí** trước khi code:
- WR > 35% → hạ xuống **WR > 20%** (phù hợp thực tế Match MB)
- Bets > 100 → hạ xuống **Bets > 50** (nhiều model chất lượng snipe ít)
- Thêm metric mới: **Profit Factor** và **Return/DD Ratio** (Calmar)

---

### TRỤC 2: Auto-Evolution Pipeline

| Tiêu chí | Đánh giá | Chi tiết |
|----------|----------|---------|
| **Khả thi** | ⭐⭐⭐⭐ | XGBoost hyperparams dễ lai ghép; code trainers đã modular |
| **Giá trị** | ⭐⭐⭐⭐ | Tự động hóa thay vì chạy tay → tiết kiệm thời gian cực lớn |
| **Rủi ro** | ⭐⭐⭐ (trung bình) | Lai ghép có thể sinh rác nhanh hơn → cần pruning mạnh |
| **Effort** | 5-7 ngày code | Orchestrator + Breeder + Pruner + Scheduler |

**VERDICT: TRIỂN KHAI SAU KHI CÓ REPORT CARD** ⏳

**Rủi ro cần kiểm soát:**
1. **Model Explosion v2**: Nếu mỗi tuần sinh 50 models mới × 8 modules × 3 regions = **1,200 models/tuần** → Phải có Pruner mạnh
2. **CPU Budget**: Train 1 model VIP Ensemble ≈ 3-5 phút. 1200 models = **60-100 giờ** → Cần batch scheduling thông minh
3. **Kích hoạt Top 2/Center Digit/Combo**: Code có sẵn nhưng cần audit kỹ trước — chưa bao giờ chạy thực tế, có thể có bugs ẩn

**Kịch bản khả thi nhất:**
- Tuần 1-2: Chỉ chạy Intra-Module breeding (VIP × VIP, Ensemble × Ensemble)
- Tuần 3-4: Mở rộng Cross-Module (VIP DNA → Top 2, Center Digit)
- Tuần 5+: Cross-Region (MB DNA → MT, MN)

---

### TRỤC 3: Data Scale-up 10-15 năm

| Tiêu chí | Đánh giá | Chi tiết |
|----------|----------|---------|
| **Khả thi** | ⭐⭐⭐ | Scraper hiện tại chỉ hỗ trợ MB. MT/MN cần viết thêm parser |
| **Giá trị** | ⭐⭐⭐⭐⭐ | **Quan trọng nhất** vì r=0.25 chứng minh model đang overfitting |
| **Rủi ro** | ⭐⭐⭐⭐ (cao) | DB có thể phình 3-5GB; Vanly API chưa chắc hỗ trợ trước 2016 |
| **Effort** | 7-10 ngày | Scraper upgrade + Vanly batch + DB optimize + Walk-Forward |

**VERDICT: ƯU TIÊN CAO NHƯNG CẦN CHUẨN BỊ KỸ** ⚠️

**Phân tích chi tiết rủi ro DB:**

```
Hiện tại:  dinhso.db ≈ 326 MB (5 năm MB + 2 năm MT/MN)
Dự kiến:   +10 năm × 3 regions × 365 ngày × ~100 features/row
Ước tính:  1.5-2.5 GB cho DB mới → Tổng ~3 GB
```

**Giải pháp**:
- **Phase 1**: Chỉ mở rộng MB → 10 năm (ít rủi ro nhất, nguồn data chắc chắn)
- **Phase 2**: MT/MN 10 năm (cần viết parser mới cho nhiều đài)
- **Phase 3**: Vanly batch prefetch (phụ thuộc API support)

---

## III. KỊCH BẢN TRIỂN KHAI ĐỀ XUẤT

### Kịch bản A: Tối ưu (Khuyến nghị) — 4 Sprint tuần tự

```
Sprint 14 (Tuần 1-2): MODEL REPORT CARD
├── 14.1: model_evaluator.py — Quét + phân hạng 111 champions
├── 14.2: model_leaderboard.py — Dashboard CLI + JSON export
├── 14.3: Cleanup 2.16 GB rác trong /models/
└── 14.4: Calibrate tiêu chí phân hạng (WR>20%, Bets>50)

Sprint 15 (Tuần 3-4): DATA SCALE-UP MB
├── 15.1: Bulk scrape MB 2011-2020 (thêm ~3,000 ngày)
├── 15.2: Vanly batch prefetch (nếu API hỗ trợ trước 2016)
├── 15.3: WalkForwardValidator — 5 windows × train/test
└── 15.4: Re-train VIP Ensemble trên 10Y data

Sprint 16 (Tuần 5-6): AUTO-EVOLUTION v1
├── 16.1: EvolutionOrchestrator — Evaluate + Select phases
├── 16.2: DNA Breeder — Intra-Module crossover + mutation
├── 16.3: Pruner — Auto-delete models dưới threshold
└── 16.4: APScheduler integration (Weekly cycle)

Sprint 17 (Tuần 7-8): MULTI-STREAM ACTIVATION
├── 17.1: Kích hoạt trainer_de.py với adapted DNA
├── 17.2: Kích hoạt trainer_top3_legacy.py
├── 17.3: Cross-Region breeding (MB→MT→MN)
└── 17.4: Telegram Weekly Leaderboard Report
```

### Kịch bản B: Fast-Track — Chạy song song Sprint 14 + 15

Nếu muốn nhanh hơn, Sprint 14 (Report) và Sprint 15 (Data) có thể chạy **song song** vì không phụ thuộc nhau. Tuy nhiên cần 2 track làm việc đồng thời.

---

## IV. QUYẾT ĐỊNH CẦN XÁC NHẬN

| # | Câu hỏi | Options | Khuyến nghị |
|---|---------|---------|-------------|
| Q1 | **Tiêu chí Champion mới?** | (A) WR>20%, Bets>50, DD<25%, PnL>1.5M / (B) Tinh chỉnh khác | **A** — phù hợp với data thực |
| Q2 | **Cleanup /models/ 2.16 GB?** | (A) Xóa hết, giữ champion / (B) Archive ra ổ khác / (C) Giữ nguyên | **A** — giải phóng disk ngay |
| Q3 | **Sprint order?** | (A) Tuần tự 14→15→16→17 / (B) Song song 14+15 | **A** — an toàn hơn |
| Q4 | **Data scale-up target?** | (A) 10 năm MB only / (B) 10 năm all regions / (C) 15 năm | **A** — giảm rủi ro |
| Q5 | **Auto-Evolution frequency?** | (A) Weekly / (B) Bi-weekly / (C) Manual trigger | **A** — weekly auto |

---

> **Bước tiếp theo**: Sau khi có xác nhận Q1-Q5, mình sẽ chuyển sang `/plan` để tạo PRD chi tiết và checklist cho Sprint 14.
