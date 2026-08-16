---
title: "Brainstorm: DestinyQuant Evolution Engine v2"
description: "Phân tích & Top xuất 3 hướng nâng cấp: Báo cáo ML chuyên nghiệp, Auto-Evolution Pipeline, Data Scale-up 10-15 năm"
date: 2026-05-31
tags: [brainstorm, ml, evolution, architecture]
---

# 🧠 Brainstorm: DestinyQuant Evolution Engine v2

> **Mục tiêu cốt lõi**: Chuyển đổi hệ thống từ "ML chạy thủ công + lưu model rời rạc" sang **Hệ sinh thái ML Tự Tiến Hóa** với báo cáo chuyên nghiệp, tự lai ghép, và kiểm định trên 10-15 năm data.

---

## 📊 I. HIỆN TRẠNG (As-Is Analysis)

### 1.1. Kho Trainers hiện tại (8 modules)

| # | Module | File | Trạng thái | Models sinh ra | Ghi chú |
|---|--------|------|-----------|----------------|---------|
| S1 | **L2 Intraday** | `trainer_l2_intraday.py` | ✅ Active | ~40 | Chỉ MB, dùng `lo_hits` cũ |
| S2 | **L2 Khung3** | `trainer_l2_khung3.py` | ✅ Active | ~8 | Chỉ MB |
| S3 | **Ensemble** | `trainer_ensemble.py` | ✅ Active | ~850 | MB. Đang chạy cho MT |
| S4 | **VIP Ensemble** | `trainer_vip_ensemble.py` | ✅ Active | ~1700+ | MB. 3-Tier Capital. Đang chạy MT |
| S5 | **Top 2 (Top_2)** | `trainer_de.py` | ⚠️ Code sẵn | 0 | Chưa chạy thực tế |
| S6 | **3 Center Digit** | `trainer_top3_legacy.py` | ⚠️ Code sẵn | 0 | Chưa chạy thực tế |
| S7 | **Combo** | `trainer_combo_legacy.py` | ⚠️ Code sẵn | 0 | Chưa chạy thực tế |
| S8 | **News NLP** | `trainer_news.py` | ❌ Disabled | 0 | Cần API crawler riêng |

### 1.2. Vấn Top cốt lõi

| Vấn Top | Mức độ | Chi tiết |
|--------|--------|---------|
| **Model Explosion** | 🔴 Critical | Thư mục `/models/` đã có **2600+ files** (allocation_rules + model JSON) — phần lớn từ VIP Ensemble MB. Không có cơ chế xếp hạng hay pruning |
| **Thiếu Báo Cáo Tổng Hợp** | 🟡 Major | Output hiện tại chỉ là console log + JSON rời rạc. Không có dashboard hay bảng so sánh giữa các models |
| **Chỉ 2/8 modules thực sự chạy** | 🟡 Major | Top 2, Center Digit, Combo, News chưa bao giờ được train thực tế |
| **Data chỉ ~5 năm** | 🟡 Major | ~2020 ngày (2020-2025). OOS Test Set ngắn → dễ overfitting |
| **Không có Walk-Forward** | 🟡 Major | Split cố định 60/20/20. Model "tốt" trên 1 window có thể xịt ở window khác |
| **Không có Auto-Selection** | 🟢 Minor | Người dùng phải tự chọn model nào triển khai, không có tiêu chí tự động |

---

## 🎯 II. ĐỀ XUẤT NÂNG CẤP (3 TRỤC)

### TRỤC 1: Hệ Thống Báo Cáo ML Chuyên Nghiệp (Model Report Card)

> **Lấy cảm hứng từ**: Ảnh TradingView Trades Analysis (nhưng thay Long/Short bằng **Phân Hạng Mô Hình**)

#### 1A. Bảng Phân Hạng 5 Tiers (thay L/S)

| Hạng | Tiêu chí | Biểu tượng | Hành động |
|------|----------|------------|-----------|
| **🏆 Champion** | PnL OOS > 0 **VÀ** Drawdown < 30% **VÀ** Win% > 35% **VÀ** Bets > 100 | ⭐⭐⭐⭐⭐ | **→ Triển khai thực tế** |
| **🥈 Contender** | PnL OOS > 0 **VÀ** Drawdown < 50% | ⭐⭐⭐⭐ | → Theo dõi, chờ xác nhận |
| **🥉 Prospect** | PnL Val > 0 **NHƯNG** PnL OOS ≤ 0 (Overfitting nhẹ) | ⭐⭐⭐ | → Giữ DNA, lai ghép |
| **💀 Zombie** | PnL Val > 0 **NHƯNG** PnL OOS lỗ nặng (Drawdown > 70%) | ⭐⭐ | → Phân tích nguyên nhân |
| **🗑️ Eliminated** | PnL Val ≤ 0 (Không qua được vòng Val) | ⭐ | → Loại bỏ, giải phóng disk |

#### 1B. Báo Cáo Tổng Hợp (Model Report Card)

Mỗi model được lưu sẽ kèm theo file `*_report.json` chứa:

```json
{
  "model_id": "MB_vip_ensemble_20260531_001",
  "rank": "Champion",
  "module": "trainer_vip_ensemble",
  "region": "MB",
  "created_at": "2026-05-31T14:30:00+07:00",
  
  "metrics": {
    "total_bets": 185,
    "total_wins": 78,
    "win_rate_pct": 42.2,
    "avg_pnl_per_bet": 12500,
    "total_pnl_val": 1500000,
    "total_pnl_oos": 850000,
    "largest_win": 320000,
    "largest_loss": -92000,
    "avg_win": 45000,
    "avg_loss": -18000,
    "avg_win_loss_ratio": 2.5,
    "max_drawdown_pct": 22.5,
    "max_drawdown_duration_days": 12,
    "avg_run_up_duration_days": 8,
    "sharpe_ratio": 1.45,
    "calmar_ratio": 3.78,
    "profit_factor": 1.85
  },
  
  "capital_efficiency": {
    "cagr_pct": 45.2,
    "return_on_initial_capital_pct": 8.5,
    "capital_utilization_pct": 65.3
  },
  
  "allocation_rules": {
    "min_proba": 0.32,
    "tier2_proba": 0.48,
    "tier3_proba": 0.72,
    "tier1_pts": 2,
    "tier2_pts": 4,
    "tier3_pts": 10
  },
  
  "validation_info": {
    "train_period": "2016-01-01 → 2021-12-31",
    "val_period": "2022-01-01 → 2023-12-31", 
    "test_period": "2024-01-01 → 2025-12-31",
    "split_mode": "chronological",
    "data_years_used": 10
  }
}
```

#### 1C. Bảng Tổng Hợp (Summary Dashboard)

Module `model_leaderboard.py` sẽ quét `/models/` → Tổng hợp → In bảng kiểu:

```
╔══════════════════════════════════════════════════════════════════════╗
║                    BẢNG XẾP HẠNG MODELS - MIỀN BẮC                ║
╠════════╦══════════════╦════════╦══════════╦═════════╦══════════════╣
║ Hạng   ║ Module       ║ Bets   ║ Win %    ║ DD Max  ║ PnL OOS      ║
╠════════╬══════════════╬════════╬══════════╬═════════╬══════════════╣
║ ⭐⭐⭐⭐⭐ ║ VIP Ensemble ║ 185    ║ 42.2%   ║ 22.5%  ║ +2,589,000   ║
║ ⭐⭐⭐⭐⭐ ║ Ensemble     ║ 312    ║ 38.1%   ║ 28.3%  ║ +1,850,000   ║
║ ⭐⭐⭐⭐  ║ L2 Intraday  ║ 420    ║ 35.7%   ║ 35.1%  ║ +1,192,000   ║
║ ⭐⭐⭐   ║ L2 Khung3    ║ 89     ║ 40.4%   ║ 18.2%  ║ +405,000     ║
║ ⭐⭐    ║ Top_2 Match  ║ 15     ║ 6.7%    ║ 85.0%  ║ -350,000     ║
╚════════╩══════════════╩════════╩══════════╩═════════╩══════════════╝
```

---

### TRỤC 2: Auto-Evolution Pipeline (ML Tự Lai Ghép)

> **Ý tưởng cốt lõi**: Mỗi tuần, hệ thống tự động:
> 1. **Đánh giá** tất cả models hiện có → Xếp hạng
> 2. **Chọn lọc** Top Champions → Top xuất triển khai
> 3. **Lai ghép** DNA (siêu tham số) của Top models → Sinh models mới
> 4. **Lặp lại** vòng tiến hóa

#### 2A. Kiến trúc: `AutoEvolutionOrchestrator`

```
┌──────────────────────────────────────────────────────────┐
│              AUTO-EVOLUTION ORCHESTRATOR                  │
│  (Chạy hàng tuần qua APScheduler hoặc thủ công)        │
├──────────────────────────────────────────────────────────┤
│                                                          │
│  Phase 1: EVALUATE                                       │
│  ├── Quét /models/ → Load all model reports              │
│  ├── Tính metrics mới trên data mới nhất (re-eval)      │
│  └── Gán Rank (Champion/Contender/Prospect/Zombie/Dead)  │
│                                                          │
│  Phase 2: SELECT                                         │
│  ├── Pick Top-K Champions → "Production Roster"          │
│  ├── Pick Top-N Contenders → "Watch List"                │
│  └── Archive/Delete Eliminated models (Disk Cleanup)     │
│                                                          │
│  Phase 3: BREED (Lai Ghép)                               │
│  ├── Lấy DNA (hyperparams) từ Top Champions              │
│  ├── Crossover: Trộn hyperparams giữa 2 parents          │
│  ├── Mutation: Nhiễu ngẫu nhiên ±10-20%                  │
│  ├── Cross-Module Breeding:                              │
│  │   ├── Champion(Ensemble) × Champion(L2) → Hybrid      │
│  │   ├── Champion(MB) × Champion(MT) → Cross-Region      │
│  │   └── New Module Combo (VIP + Top 2 DNA) → Novel         │
│  └── Train models mới với DNA lai                        │
│                                                          │
│  Phase 4: DEPLOY                                         │
│  ├── Cập nhật models_champion/ với Production Roster     │
│  ├── Ghi log Leaderboard vào DB (model_rankings table)   │
│  └── Push báo cáo tuần qua Telegram Bot                  │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

#### 2B. Các kiểu "Lai Ghép" cụ thể

| Kiểu Lai | Input | Output | Ví dụ |
|-----------|-------|--------|-------|
| **Intra-Module** | 2 Champions cùng module | Model mới cùng module | VIP_MB_win_2589k × VIP_MB_win_1800k |
| **Cross-Module** | Champions từ 2 modules khác nhau | Hybrid module | Ensemble DNA + L2 Intraday DNA |
| **Cross-Region** | Champions từ 2 miền | Model đa miền | MB Champion × MT Champion |
| **Module Activation** | Champion DNA + Inactive module | Module mới active | VIP DNA → chạy cho trainer_de.py |
| **Feature Remix** | Champion + Bộ feature khác | Model cùng module, feature mới | Ensemble + shadow/Rơi features mới |

#### 2C. Cơ chế "Kích Hoạt Module Ngủ"

Hiện tại `trainer_de.py`, `trainer_top3_legacy.py`, `trainer_combo_legacy.py` đã có code nhưng **chưa bao giờ chạy**. Auto-Evolution sẽ:

1. Lấy hyperparams từ Top Champion (VD: VIP Ensemble)
2. Adapt hyperparams cho module target (VD: scale_pos_weight cho Top 2)
3. Chạy module đó với adapted DNA
4. Đánh giá kết quả → Nếu sinh ra Champion → Thêm vào Production Roster

---

### TRỤC 3: Data Scale-up & Advanced Validation

> **Mục tiêu**: Từ ~2,000 ngày (5 năm) → **3,650-5,475 ngày (10-15 năm)**

#### 3A. Chiến lược cào dữ liệu

| Nguồn | Phạm vi | Ưu tiên | Ghi chú |
|-------|---------|---------|---------|
| **XSMB (xskt.com.vn)** | 2011-2025 | 🔴 P1 | Scraper hiện tại hỗ trợ |
| **XSMT (lottery draw miền Trung)** | 2011-2025 | 🔴 P1 | Cần adapt parser cho multi-station |
| **XSMN (lottery draw miền Nam)** | 2011-2025 | 🟡 P2 | Cần adapt parser |
| **Vanly API (Bát tự / Kỳ Môn)** | 2011-2025 | 🟡 P2 | Batch prefetch cho 10-15 năm |

#### 3B. Chiến lược chia data (Thay thế Split cố định)

**Hiện tại**: Split cố định 60/20/20 theo thời gian → Chỉ test 1 window

**Top xuất**: 3 chế độ validation song song

| Chế độ | Cách chia | Mục đích |
|--------|----------|----------|
| **Mode A: Walk-Forward** | Train 5Y → Test 1Y → Dịch 1Y → Lặp | Mô phỏng thực tế sát nhất |
| **Mode B: Random K-Fold** | Shuffle ngày ngẫu nhiên thành 5 folds | Loại bỏ bias thời gian (kiểm tra tính tổng quát) |
| **Mode C: Adversarial** | Train trên giai đoạn "dễ" → Test trên giai đoạn "khó" (VD: COVID, biến động lớn) | Stress-test model |

```
Ví dụ Walk-Forward trên 10 năm (2016-2025):
┌─────────────────────────────────────────────┐
│ Run 1: [Train 2016-2020] [Test 2021]        │
│ Run 2: [Train 2017-2021] [Test 2022]        │
│ Run 3: [Train 2018-2022] [Test 2023]        │
│ Run 4: [Train 2019-2023] [Test 2024]        │
│ Run 5: [Train 2020-2024] [Test 2025]        │
│                                              │
│ → Model Champion = LÃI Ở TẤT CẢ 5 RUNS    │
└─────────────────────────────────────────────┘

Ví dụ Random K-Fold (mix thời gian):
┌─────────────────────────────────────────────┐
│ Fold 1: Train=[2016,2018,2020,2022,2024]    │
│         Test=[2017,2019,2021,2023,2025]      │
│                                              │
│ Fold 2: Train=[2017,2019,2021,2023,2025]    │
│         Test=[2016,2018,2020,2022,2024]      │
│                                              │
│ → Model phải LÃI Ở CẢ 2 FOLDS mới đạt      │
└─────────────────────────────────────────────┘
```

#### 3C. Tiêu chuẩn Champion mới (Khắt khe hơn)

Model chỉ được phong **Champion** nếu:

```
✅ PnL > 0 trên TẤT CẢ Walk-Forward runs (không phải chỉ 1 window)
✅ Max Drawdown < 30% trên MỌI window
✅ Win Rate > 35% (Match) hoặc > 3% (Top 2) trên MỌI window
✅ Bets > 100 trên MỌI window
✅ Sharpe Ratio > 1.0
✅ Profit Factor > 1.5
```

---

## 🏗️ III. ĐÁNH GIÁ ĐỘ KHẢ THI & RỦI RO

### 3.1. Risk Assessment

| Rủi ro | Xác suất | Tác động | Giải pháp |
|--------|----------|----------|-----------|
| **Overfitting trên 2600+ models** (Selection Bias) | 🔴 Cao | Tưởng có Alpha nhưng chỉ là may mắn thống kê | Walk-Forward + Bonferroni Correction |
| **DB phình thêm 2-3GB** khi cào 10-15 năm | 🟡 Trung bình | Chậm build_dataset() | Optimize query, index, hoặc split DB |
| **Vanly API không hỗ trợ data trước 2016** | 🟡 Trung bình | Thiếu feature Huyền Học cho 5 năm đầu | Dùng fallback "Unknown" hoặc tính offline |
| **Train 8 modules × 3 regions × Walk-Forward** = Tải CPU khủng | 🔴 Cao | Chạy hàng tuần trên PC cá nhân | ProcessPool + Batch scheduling + GPU nếu có |

### 3.2. Lưu ý quan trọng về Multiple Testing Bias

> **⚠️ CẢNH BÁO**
> **Với 2600+ models đã sinh, xác suất ít nhất 1 model "Hit" OOS hoàn toàn ngẫu nhiên là RẤT CAO.**
> 
> Giả sử mỗi model có 50% chance lãi ngẫu nhiên trên OOS:
> - P(ít nhất 1 lãi trong 2600 models) ≈ 100%
> 
> **Giải pháp**: Walk-Forward 5 windows. Model phải lãi trên TẤT CẢ windows → P giảm về ~3% (0.5^5).

---

## 📋 IV. PHÂN BỔ SPRINT (MoSCoW)

### Sprint 14: Model Report Card & Leaderboard (Must-Have)

- [ ] **Task 14.1**: Tạo `src/optimizer/model_evaluator.py` — Module đánh giá và gán Rank cho models
- [ ] **Task 14.2**: Tạo `src/optimizer/model_leaderboard.py` — Quét /models/ → In bảng xếp hạng
- [ ] **Task 14.3**: Refactor output của tất cả trainers → Sinh `*_report.json` chuẩn hóa
- [ ] **Task 14.4**: Tạo `models_champion/` pipeline — Auto-copy Champion models vào thư mục riêng
- [ ] **Task 14.5**: Cleanup script — Archive/delete Eliminated models (giải phóng disk)

### Sprint 15: Data Scale-up 10 năm (Must-Have)

- [ ] **Task 15.1**: Nâng cấp Scraper — Bulk scrape 10 năm (2016-2025) cho cả MB, MT, MN
- [ ] **Task 15.2**: Batch prefetch Vanly API — 10 năm × 3 regions Bát tự/Kỳ Môn
- [ ] **Task 15.3**: Optimize `build_dataset()` — Index DB, lazy loading, chunk processing
- [ ] **Task 15.4**: Tạo `WalkForwardValidator` — Module chia data theo Walk-Forward windows

### Sprint 16: Auto-Evolution Orchestrator (Should-Have)

- [ ] **Task 16.1**: Tạo `src/optimizer/evolution_orchestrator.py` — Phase 1 (Evaluate)
- [ ] **Task 16.2**: Tạo Phase 2 (Select) — Auto-pick Champions, prune Eliminated
- [ ] **Task 16.3**: Tạo Phase 3 (Breed) — Crossover + Mutation DNA logic
- [ ] **Task 16.4**: Tích hợp APScheduler — Chạy Auto-Evolution hàng tuần
- [ ] **Task 16.5**: Kích hoạt modules ngủ (Top 2, Center Digit, Combo) với adapted DNA

### Sprint 17: Advanced Validation & Polish (Could-Have)

- [ ] **Task 17.1**: Random K-Fold Validator (Mix time validation)
- [ ] **Task 17.2**: Adversarial Validator (Stress-test trên giai đoạn khó)
- [ ] **Task 17.3**: Bonferroni Correction cho Multiple Testing
- [ ] **Task 17.4**: Telegram Bot đẩy Weekly Leaderboard Report
- [ ] **Task 17.5**: Mở rộng data lên 15 năm (2011-2025) nếu nguồn cho phép

---

## ✅ V. CÂU HỎI CHỜ XÁC NHẬN

1. **Ưu tiên Sprint nào trước?** Sprint 14 (Report Card) hay Sprint 15 (Data Scale-up)?
2. **Budget thời gian mỗi tuần cho Auto-Evolution?** Chạy 24/7 hay chỉ cuối tuần?
3. **Số lượng Champions tối đa giữ lại?** Top 10, Top 20, hay không giới hạn?
4. **Vanly API có hỗ trợ data trước 2016 không?** Cần xác nhận để lên kế hoạch fallback.
5. **Có cần UI/Web Dashboard** cho bảng xếp hạng hay chỉ cần CLI + JSON + Telegram?

---

> **Ready for next step**: Sau khi xác nhận, chuyển sang `/analyze` rồi `/plan` để tạo PRD chi tiết.
