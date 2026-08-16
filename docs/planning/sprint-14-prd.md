---
title: "PRD Sprint 14: Evolution Engine v2"
description: "Yêu cầu sản phẩm cho 3 trục nâng cấp: Báo cáo Phân hạng, Auto-Evolution Pipeline, Data Scale-up"
date: 2026-05-31
ref:
  - docs/brainstorm/evolution-engine-v2-2026-05-31.md
  - docs/analysis/features/evolution-engine-feasibility.md
tags: [prd, sprint-14, evolution, ml]
---

# PRD Sprint 14: DestinyQuant Evolution Engine v2

> **Tầm nhìn**: Chuyển đổi hệ thống từ "ML chạy thủ công, chọn model bằng tay" sang **Hệ sinh thái ML Tự Tiến Hóa** — tự đánh giá, tự lai ghép, tự kiểm định trên 10-15 năm dữ liệu.

---

## 1. Bối cảnh & Động lực (Context)

### 1.1. Hiện trạng
- **111 Champion models** đã qua Holdout Validation (chỉ riêng MB VIP Ensemble)
- **7,946 files** trong `/models/` chiếm **2.26 GB** — không có cơ chế phân loại, pruning
- **6/8 modules** (Top 2, Center Digit, Combo, News, L2 Intraday, L2 Khung3) chưa chạy hoặc chưa được đánh giá đầy đủ
- Tương quan Test↔Holdout PnL **yếu** (r=0.25) — chứng minh cần validation mạnh hơn
- Dữ liệu chỉ **~5 năm** — split cố định 60/20/20 dễ overfitting

### 1.2. Yêu cầu từ Stakeholder (nguyên văn)
1. Nâng cấp báo cáo ML theo hướng **Phân Hạng** (tương tự TradingView Trades Analysis) — không phải L/S mà là các hạng, có customize phù hợp dự án.
2. Nâng cấp ML:
   - 2.1. Hàng tuần Top xuất model hiệu quả đưa vào triển khai.
   - 2.2. ML tiếp tục pick top rank module/models → sinh ra module/models mới → lại tiếp tục ML → vòng lặp tiến hóa.
   - Tạo ML mới có thể chạy riêng 1 module hoặc kết hợp nhiều module.
   - Hiện có 7-8 modules, Ensemble có 3 luồng (MB, MN, MT), các module còn lại chưa chạy test.
3. Nâng cấp dữ liệu:
   - Cào thêm 5-10 năm → tổng 10-15 năm.
   - ML học 5 năm, chạy thật 5-10 năm còn lại để kiểm định.
   - Phân chia 5 năm **không nhất thiết trước/sau** mà có thể **random** (VD: Model A1 tốt với 5 trước/5 sau → chạy lại với mix thời gian để double-confirm).

---

## 2. Yêu cầu chức năng (Functional Requirements)

### FR-01: Hệ thống Báo cáo ML theo Phân Hạng (Model Report Card)

**Mô tả**: Sau mỗi vòng training, hệ thống tự động đánh giá model và gán rank theo 5 hạng, tương tự bảng phân tích giao dịch TradingView (nhưng thay Long/Short bằng Hạng model).

**FR-01.1: Tiêu chí Phân Hạng (đã calibrate theo dữ liệu thực)**

| Hạng | Biểu tượng | Tiêu chí | Hành động |
|------|-----------|----------|-----------|
| **Champion** | 🏆⭐⭐⭐⭐⭐ | Holdout PnL > 1,500,000 **VÀ** DD < 25% **VÀ** WR > 20% **VÀ** Bets > 50 | → Đưa vào Production |
| **Contender** | 🥈⭐⭐⭐⭐ | Holdout PnL > 500,000 **VÀ** DD < 35% | → Theo dõi, chờ xác nhận |
| **Prospect** | 🥉⭐⭐⭐ | Holdout PnL > 0 nhưng chưa đủ Contender | → Giữ DNA, lai ghép |
| **Zombie** | 💀⭐⭐ | Holdout PnL ≤ 0 nhưng Test PnL > 0 | → Phân tích overfitting |
| **Eliminated** | 🗑️⭐ | Holdout PnL ≤ 0 **VÀ** Test PnL < 2,000,000 | → Xóa, giải phóng disk |

> **Lưu ý**: Ngưỡng WR > 20% (không phải 35%) vì WR trung bình thực tế của Match MB chỉ 23.1% (dữ liệu từ 111 champions).

**FR-01.2: Model Report Card (Thẻ Báo cáo)**

Mỗi model phải có file `*_report_card.json` chuẩn hóa chứa:

| Nhóm Metrics | Trường dữ liệu | Nguồn cảm hứng |
|-------------|----------------|----------------|
| **Tổng quan** | model_id, rank, module, region, created_at | — |
| **Hiệu suất** | total_bets, total_wins, win_rate_pct, profit_factor | TradingView: "Total Trades", "Win Rate" |
| **Lãi/Lỗ** | total_pnl_val, total_pnl_oos, total_pnl_holdout, avg_pnl_per_bet | TradingView: "Net Profit" |
| **Phân tích Win** | avg_win, largest_win, avg_win_bars_duration | TradingView: "Avg Win", "Largest Win" |
| **Phân tích Loss** | avg_loss, largest_loss, avg_loss_bars_duration | TradingView: "Avg Loss", "Largest Loss" |
| **Rủi ro** | max_drawdown_pct, max_drawdown_duration_days, avg_win_loss_ratio | TradingView: "Max Drawdown", "Avg Win/Loss Ratio" |
| **Chất lượng** | sharpe_ratio, calmar_ratio, return_dd_ratio | Quant metrics |
| **Capital Rules** | min_proba, tier2_proba, tier3_proba, tier1_pts, tier2_pts, tier3_pts | Đặc thù dự án |
| **Validation** | train_period, val_period, test_period, holdout_period, split_mode | Đặc thù dự án |

**FR-01.3: Bảng Xếp Hạng Tổng Hợp (Leaderboard)**

- Module quét toàn bộ `/models/` + `/models_champion/` → tổng hợp → in bảng xếp hạng
- Hỗ trợ filter theo: Region (MB/MT/MN), Module (VIP/Ensemble/Top 2...), Rank
- Output: CLI table + JSON file + (tương lai) Telegram push

**Acceptance Criteria FR-01:**
- [ ] AC-01.1: Chạy `python -m src.optimizer.model_evaluator` quét được tất cả models và gán rank đúng tiêu chí
- [ ] AC-01.2: Mỗi model có file `*_report_card.json` với đầy đủ trường dữ liệu
- [ ] AC-01.3: Chạy `python -m src.optimizer.model_leaderboard --region MB` in được bảng xếp hạng

---

### FR-02: Auto-Evolution Pipeline (ML Tự Tiến Hóa)

**Mô tả**: Hệ thống tự động hóa vòng đời model theo chu kỳ **hàng tuần**: Đánh giá → Chọn lọc → Lai ghép → Train → Đánh giá lại → Lặp.

**FR-02.1: Evaluate Phase (Đánh giá)**
- Quét tất cả models hiện có
- Re-eval trên data mới nhất (nếu có data mới)
- Gán/cập nhật rank theo FR-01

**FR-02.2: Select Phase (Chọn lọc)**
- Pick Top 150-300 Champions → "Production Roster" (model triển khai thực tế)
- Pick Top-N Contenders → "Watch List" (theo dõi)
- Models bị xóa binary nhưng có PnL tốt → **Archive metadata** (xem FR-04)
- Archive/Delete Eliminated models → Giải phóng disk

**FR-02.3: Breed Phase (Lai ghép)**

Các kiểu lai ghép:

| Kiểu | Mô tả | Ví dụ |
|------|-------|-------|
| **Intra-Module** | 2 Champions cùng module → model mới cùng module | VIP_MB_win_4730k × VIP_MB_win_7448k |
| **Cross-Module** | DNA Champion từ module A → adapt sang module B | VIP DNA → trainer_de.py |
| **Cross-Region** | Champion từ region A → train cho region B | MB Champion DNA → MT |
| **Module Activation** | Dùng Champion DNA để kích hoạt module chưa chạy | VIP DNA → Top 2, Center Digit, Combo |
| **Feature Remix** | Cùng module, thay đổi bộ features | Ensemble + Shadow features mới |

**FR-02.4: Deploy Phase (Triển khai)**
- Cập nhật `/models_champion/` với Production Roster mới
- Ghi log lịch sử ranking vào DB (bảng `model_rankings`)
- Push báo cáo tuần qua Telegram (tương lai)

**FR-02.5: Kích hoạt Modules chưa chạy**
- `trainer_de.py` (Top 2), `trainer_top3_legacy.py` (3 Center Digit), `trainer_combo_legacy.py` (Combo) đã có code nhưng chưa chạy
- Auto-Evolution sẽ lấy hyperparams từ Top Champion, adapt cho module target, chạy và đánh giá

**FR-02.6: Chu kỳ tiến hóa có thể cấu hình**
- Mặc định: **Weekly** (giai đoạn đầu, khi đang tìm Champion)
- Sau khi ổn định: Chuyển sang **Monthly** 
- Cấu hình qua file `config/evolution_settings.json` → không cần sửa code

**Acceptance Criteria FR-02:**
- [ ] AC-02.1: Chạy `python -m src.optimizer.evolution_orchestrator` thực hiện được 4 phases (Evaluate → Select → Breed → Deploy)
- [ ] AC-02.2: Sau 1 vòng, số models Eliminated bị archive metadata + xóa binary, disk giảm
- [ ] AC-02.3: Ít nhất 1 module mới (Top 2 hoặc Center Digit) được kích hoạt và sinh model
- [ ] AC-02.4: Có thể tích hợp vào APScheduler, chu kỳ configurable (weekly/monthly)
- [ ] AC-02.5: File `config/evolution_settings.json` cho phép thay đổi frequency mà không sửa code

---

### FR-03: Data Scale-up & Advanced Validation

**Mô tả**: Mở rộng tập dữ liệu lịch sử lên 10-15 năm và thay thế split cố định bằng hệ thống validation đa chiều.

**FR-03.1: Mở rộng dữ liệu (ALL regions)**
- Cào thêm dữ liệu draw_result **2011-2020** cho **cả 3 miền (MB, MT, MN)** đồng thời
- Batch prefetch Vanly API cho dữ liệu Bát tự/Kỳ Môn tương ứng (nếu API hỗ trợ)
- Target: DB từ ~2,000 ngày → ~5,500 ngày × 3 regions (15 năm mỗi miền)

**FR-03.2: Hệ thống Validation đa chiều**

3 chế độ validation, chạy **tuần tự** cho mỗi model:

| Mode | Cách chia | Mục đích | Tiêu chí đạt |
|------|----------|----------|--------------|
| **A: Walk-Forward** | Train 5Y → Test 1Y → Dịch 1Y → Lặp (5 windows) | Mô phỏng thực tế | PnL > 0 ở **TẤT CẢ** 5 windows |
| **B: Random Time-Split** | Shuffle ngày ngẫu nhiên thành 2 phần (5Y train / 5-10Y test) | Loại bỏ bias thời gian | PnL > 0 ở **ĐA SỐ** folds |
| **C: Double-Confirm** | Model đã thắng ở Mode A → chạy lại ở Mode B | Xác nhận tổng quát hóa | Phải pass CẢ A và B |

```
Flow cho 1 model:
  Model train xong
    → Chạy Walk-Forward (Mode A) → Pass?
       → YES: Chạy Random Time-Split (Mode B) → Pass?
           → YES: Phong Champion ✅
           → NO: Giữ Contender, chờ re-eval
       → NO: Prospect hoặc Zombie
```

**FR-03.3: Optimize Pipeline cho data lớn**
- Index DB để tăng tốc query
- Chunk processing trong `build_dataset()` để tránh OOM
- Lazy loading khi data > 3GB

**Acceptance Criteria FR-03:**
- [ ] AC-03.1: DB chứa ≥ 10 năm dữ liệu draw_result cho **cả 3 miền** MB, MT, MN (≥ 3,650 ngày/miền)
- [ ] AC-03.2: `WalkForwardValidator` chạy được 5 windows và output kết quả mỗi window
- [ ] AC-03.3: `RandomTimeSplitValidator` chạy được với random seed và output kết quả
- [ ] AC-03.4: Model Champion phải pass cả Walk-Forward VÀ Random Time-Split

---

### FR-04: Model Archive (Kho Lưu Trữ Nhẹ)

**Mô tả**: Khi model bị loại khỏi Production nhưng vẫn có PnL tốt, KHÔNG xóa hoàn toàn mà lưu metadata nhẹ để phân tích và tham khảo.

**FR-04.1: Cơ chế Archive 2 tầng**

| Tầng | Lưu gì | Xóa gì | Dung lượng |
|------|--------|--------|------------|
| **Active** (models/) | Model binary (.json ~500KB-2MB) + Allocation Rules + Report Card | — | ~2.26 GB hiện tại |
| **Archive** (models_archive/) | Chỉ giữ **Report Card** (~300 bytes) + **Allocation Rules** (~200 bytes) + **DNA fingerprint** | Xóa Model binary (.json nặng) | ~500 bytes/model |

**FR-04.2: Lợi ích Archive**
- **Phân tích lịch sử**: Có thể query toàn bộ lịch sử model từng tồn tại → tìm pattern
- **DNA tái sinh**: Nếu 1 archived model có DNA tốt → Breeder có thể dùng DNA đó lai ghép mà không cần model binary
- **Audit trail**: Biết chính xác model nào đã tồn tại, rank gì, bị loại khi nào, lý do gì
- **Tiết kiệm disk**: 7,000 models × 500 bytes = ~3.5 MB (thay vì ~2.26 GB)

**FR-04.3: Cấu trúc file Archive**
```json
{
  "model_id": "MB_xgb_vip_ensemble_win_4730000",
  "archived_at": "2026-06-07",
  "archive_reason": "Eliminated — Holdout PnL < 0",
  "last_rank": "Prospect",
  "report_card": { ... },
  "allocation_rules": { ... },
  "dna_fingerprint": {
    "n_estimators": 200,
    "max_depth": 5,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.7
  }
}
```

**Acceptance Criteria FR-04:**
- [ ] AC-04.1: Thư mục `models_archive/` chứa metadata của models đã bị xóa binary
- [ ] AC-04.2: Mỗi archived model có report card + DNA fingerprint đầy đủ
- [ ] AC-04.3: Script `model_leaderboard.py` có thể query cả active + archived models
- [ ] AC-04.4: `DNABreeder` có thể đọc DNA từ archive để lai ghép

---

### FR-05: Tiêu Chí Phân Hạng Tự Tiến Hóa (Adaptive Ranking Criteria)

**Mô tả**: Ngưỡng phân hạng hiện tại (WR>20%, DD<25%, PnL>1.5M, Bets>50) là **tạm thời**, hệ thống cần tự học và điều chỉnh ngưỡng theo thời gian dựa trên phân bố thực tế của models.

**FR-05.1: Cơ chế tự điều chỉnh**
- Sau mỗi vòng Evolution, hệ thống tính toán:
  - Phân vị 75% (P75) của Holdout PnL toàn bộ models → Ngưỡng Champion PnL
  - Phân vị 50% (P50) → Ngưỡng Contender PnL
  - Trung bình WR thực tế × 0.85 → Ngưỡng WR tối thiểu
- Ngưỡng mới được **Top xuất** (không tự động áp) → Stakeholder approve/reject qua log

**FR-05.2: Settings file**
```json
// config/evolution_settings.json
{
  "evolution_frequency": "weekly",
  "max_active_models": 300,
  "max_champion_roster": 150,
  "ranking_criteria": {
    "champion": {
      "min_holdout_pnl": 1500000,
      "max_drawdown_pct": 25,
      "min_win_rate_pct": 20,
      "min_bets": 50
    },
    "contender": {
      "min_holdout_pnl": 500000,
      "max_drawdown_pct": 35
    }
  },
  "adaptive_mode": true,
  "adaptive_recalc_after_n_cycles": 4
}
```

**Acceptance Criteria FR-05:**
- [ ] AC-05.1: File `config/evolution_settings.json` tồn tại và được load bởi tất cả modules
- [ ] AC-05.2: Sau 4 vòng Evolution, hệ thống Top xuất ngưỡng mới dựa trên P75/P50
- [ ] AC-05.3: Ngưỡng mới chỉ áp dụng sau khi được log (không tự động override)

---

## 3. Yêu cầu phi chức năng (Non-Functional Requirements)

| # | Yêu cầu | Tiêu chí |
|---|---------|----------|
| NFR-01 | **Performance** | Leaderboard quét 7,946 files trong < 60 giây |
| NFR-02 | **Disk** | Sau cleanup Eliminated, `/models/` giảm ≥ 50% dung lượng |
| NFR-03 | **Memory** | `build_dataset()` với 15 năm data không vượt 4GB RAM |
| NFR-04 | **Compatibility** | Không break bất kỳ trainer nào đang chạy (VD: MT đang train) |
| NFR-05 | **Traceability** | Mỗi model report card phải truy vết được: ai sinh ra nó, DNA parent là gì |

---

## 4. Phạm vi ngoài (Out of Scope — Sprint 14)

- Web Dashboard / UI cho bảng xếp hạng (sẽ làm Sprint sau)
- Telegram Bot push leaderboard tự động (sẽ làm Sprint sau)
- Adversarial Validation (stress-test trên giai đoạn khó — Sprint 17)
- Bonferroni Correction cho Multiple Testing (Sprint 17)

---

## 5. Rủi ro & Giải pháp

| Rủi ro | Xác suất | Giải pháp |
|--------|----------|-----------|
| Vanly API không hỗ trợ data trước 2016 | Trung bình | Fallback: train XGBoost chỉ với features thống kê (bỏ Bát tự/Kỳ Môn) cho giai đoạn cũ |
| DB phình > 3GB làm chậm query | Trung bình | Thêm index, partition data theo năm |
| Auto-Evolution sinh rác nhanh (1,200 models/tuần) | Cao | Pruner tự động xóa Eliminated ngay sau mỗi vòng |
| CPU quá tải khi train 8 modules × 3 regions | Cao | Batch scheduling: chỉ train 2-3 modules/đêm, ưu tiên theo rank |

---

## 6. Decision Log (Đã xác nhận 2026-05-31)

| # | Câu hỏi | Quyết định | Trạng thái |
|---|---------|-----------|------------|
| Q1 | Tiêu chí Champion: WR>20%, DD<25%, PnL>1.5M, Bets>50? | **Tạm OK** — nhưng phải tự học và tiến hóa ngưỡng theo thời gian (xem FR-05) | ✅ Confirmed |
| Q2 | Cleanup `/models/`: Giữ gì, xóa gì? | **Giữ Champion + Contender**. Phần xóa binary → lưu metadata vào Archive (xem FR-04) | ✅ Confirmed |
| Q3 | Data target: MB trước hay all regions? | **ALL regions (MB, MT, MN)** đồng thời | ✅ Confirmed |
| Q4 | Auto-Evolution frequency? | **Weekly** (giai đoạn đầu) → **Monthly** (sau khi ổn định). Configurable qua settings | ✅ Confirmed |
| Q5 | Top bao nhiêu Champions giữ lại? | **150-300** Champions active. Models bị xóa binary nhưng có PnL tốt → **Archive metadata** để đọc/phân tích | ✅ Confirmed |

---

> **Trạng thái**: ✅ PRD đã được xác nhận. Sẵn sàng triển khai.
> **Tài liệu kỹ thuật**: [evolution-engine-design.md](../architecture/evolution-engine-design.md)
> **Sprint Plan**: [sprint-14-plan.md](../stories/sprint-14-plan.md)
