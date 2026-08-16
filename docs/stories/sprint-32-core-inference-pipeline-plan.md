---
title: Sprint 32 - Core AI Inference Pipeline Unification
version: 2.0.0
objective: Nối dây 25 Models mới (M1, M2, M3, M4) vào Luồng Thực Chiến & Làm sạch Taxonomy
status: planning
phase: "E: AI Production"
reviewed_by: "ABI Council (Deep Analysis)"
---

# Sprint 32: Core AI Inference Pipeline Unification (v2.0)

> **Phiên bản 2.0**: Đã qua vòng Deep Analysis bởi Hội đồng ABI. Bổ sung 3 lỗ hổng mới, bảng Taxonomy Audit toàn diện, và đánh giá rủi ro cho Payout Config refactoring.

---

## 1. Phân Tích Thực Trạng & Đoạn Đứt Gãy (Deep Analysis)

Qua các Sprint 29, 30, chúng ta đã phát triển thành công một hệ sinh thái AI rất đồ sộ và bài bản, bao gồm:
- **Module 1 & 2 (24 Base Models):** Xây dựng trên nền `BaseStreamTrainer`, huấn luyện 6 nhánh (Match2, Match3, Top2, Top3, Combo2, Combo3) x 4 cấu hình, được quản lý chuyên nghiệp bởi `ModelRegistry`.
- **Module 3 (M3_Top1):** Mô hình Train On-The-Fly tự động cập nhật gen tiến hóa.
- **Module 4 (M4_MetaEvolution):** Cỗ máy Meta Learner tổng hợp quyết định từ M1, M2, M3 bằng Logistic Regression.

### 🔴 6 GAP CHÍ MẠNG (Đứt gãy hệ thống lõi)

| # | Tầng | File | Mô tả Gap |
|---|------|------|-----------|
| 1 | Backend Inference | `ml_inference_runner.py` | **Hard-code** chỉ gọi 6 model tĩnh đời cũ (`xgb_lo2`, `xgb_khung3`...). Bỏ qua `ModelRegistry`, M3, M4. |
| 2 | Database | `table_model_signals` | Chỉ lưu 3 dòng signal/ngày (`xgb_vip_ensemble`, `xgb_lo2`, `xgb_top_2_intraday`). 24 models mới không tồn tại. |
| 3 | API Middleware | `dinhso_engine.py` → `/api/m4/status` | **Faking** kết quả bằng cách cộng gộp 3 tín hiệu ngẫu nhiên cao nhất, không đọc M4 thật. |
| 4 | Frontend | `M4MetaLearner.jsx` | Hiển thị dữ liệu Fake từ API thay vì phân bổ Fractional Kelly đích thực. |
| 5 | Grading Engine | `grading_engine.py` (dòng 144-147) | **String Matching sai**: dùng `"lo" in model_name` để phân loại. `m1_match2` Allocate Match_2 nhưng bị hiểu nhầm là Top_2. |
| 6 | Grading Engine | `grading_engine.py` (dòng 157-162) | **Data Parser sai**: kỳ vọng `predicted_numbers` là `["12"]`, nhưng M3/M4 sinh ra Allocation Profile `[{"stream":"top_2","numbers":["12"]}]`. |

### 🟡 3 GAP BỔ SUNG (Phát hiện qua Deep Scan v2.0)

| # | Tầng | File | Mô tả Gap |
|---|------|------|-----------|
| 7 | Payout Config | `evolutionary_gym.py` (dòng 18-24) | Biến toàn cục `PAYOUT_CONFIG` cũ vẫn dùng key `match2_cost`/`top2_cost`. Nó được **import trực tiếp** bởi `ml_inference_runner.py` (dòng 11). Đổi key ở đây = **phá vỡ toàn bộ 8 Trainers** đang reference. |
| 8 | Auto Trainer | `auto_trainer.py` (dòng 142, 224, 228) | Vẫn lưu model với prefix cũ `xgb_lo2_win_*`. Các model mới do AutoTrain sinh ra cũng bị đặt tên cũ → ModelRegistry không nhận diện. |
| 9 | Telegram Bot | `telegram_handler.py` (dòng 21) | Hiển thị text "Hệ thống AI dự báo lottery draw/phong thủy đang được tích hợp..." cho end-user. |

### 🔵 END-TO-END PIPELINE AUDIT (Trả lời 3 câu hỏi lõi)

#### Q1: Train Manual/Auto cho đủ 25 ML chưa?

**Trả lời: CHƯA ĐỦ. Chỉ có 10/25 module được Auto Train nối dây.**

`TRAINER_SCRIPT_MAP` trong `dinhso_engine.py` (dòng 30-41) đăng ký **10 script**:
```
base_stream, vip_ensemble, de, xien, l2_khung3, 
l2_intraday, l3_cang, 3_cang, news, ensemble(v2)
```

**Các module THIẾU hoàn toàn khỏi Auto Train:**
| Module | File tồn tại | Có trong TRAINER_SCRIPT_MAP? | Kết luận |
|--------|-------------|------------------------------|----------|
| M1_Match2 | `trainer_match2.py` ✅ | ❌ KHÔNG | Mồ côi |
| M1_Match3 | `trainer_match3.py` ✅ | ❌ KHÔNG | Mồ côi |
| M1_Top2 | `trainer_top2.py` ✅ | ❌ KHÔNG | Mồ côi |
| M1_Top3 | `trainer_top3.py` ✅ | ❌ KHÔNG | Mồ côi |
| M1_Combo2 | `trainer_combo2.py` ✅ | ❌ KHÔNG | Mồ côi |
| M1_Combo3 | `trainer_combo3.py` ✅ | ❌ KHÔNG | Mồ côi |
| M3_Top1 | `inference_m3_top.py` ✅ | ❌ KHÔNG | Mồ côi (Train On-The-Fly) |
| M4_MetaEvolution | `module4_meta_evolution.py` ✅ | ❌ KHÔNG | Mồ côi |

**→ 8 module có code xịn nhưng KHÔNG BAO GIỜ được hệ thống tự động gọi train.**

Ngoài ra, `auto_trainer.py` (class `AutoTrainerL2`) chỉ train duy nhất 1 module: **M1_L2 (Match 2 Số)** bằng Optuna. Các Trainer khác (`trainer_de.py`, `trainer_combo_legacy.py`...) tuy được liệt kê trong `TRAINER_SCRIPT_MAP` nhưng cần kiểm tra xem chúng có `__main__` và `--loops` argument hay không.

#### Q2: Phân bổ vốn để ra kết quả tối ưu có được thực hiện chưa?

**Trả lời: CHƯA. Module1Allocator và MetaOptimizer đều tồn tại nhưng KHÔNG BAO GIỜ được gọi trong luồng chính.**

| Component | File | Chức năng | Có được gọi trong Pipeline? |
|-----------|------|-----------|---------------------------|
| `Module1Allocator` | `module1_allocator.py` | Fractional Kelly cho 6 nhánh | ❌ KHÔNG (Chỉ có `__main__` test) |
| `MetaOptimizer` | `meta_optimizer.py` | Capital allocation + Drawdown Protection | ❌ KHÔNG (Chỉ được `inference_m3_top.py` gọi, mà M3 cũng bị mồ côi) |
| `M4_MetaEvolution` | `module4_meta_evolution.py` | OOF Stacking Logistic Regression | ❌ KHÔNG (Chỉ có `__main__` test) |

**Thực tế hiện tại:** `ml_inference_runner.py` đang chọn số bằng cách sort theo xác suất và lấy Top 3/5. **Không có bất kỳ logic phân bổ vốn (Kelly Sizing) nào được thực thi.** Cái gọi là "Kelly Allocation" trên Dashboard (`/api/m4/status`) là **giả lập bằng cách chia % theo confidence_score**.

#### Q3: Luồng kết quả cuối cùng đẩy ra Telegram và Frontend đầy đủ chưa?

**Trả lời: CÓ nhưng RẤT SƠ SÀI và KHÔNG ĐÚNG.**

**Telegram:**
- `orchestrator.py` (dòng 147) gửi Telegram nhưng chỉ gửi **15 dòng cuối** của console output từ `ml_inference_runner.py`. Đây là text thô (VD: "TOP 3 Match: 12, 34, 56"), KHÔNG phải kết quả phân bổ vốn chuẩn.
- KHÔNG có tin nhắn riêng cho từng luồng (M1, M2, M3, M4).
- KHÔNG có thông tin Kelly Sizing, Confidence Score, hay Drawdown Alert.

**Frontend:**
- `/api/predictions/latest` (Overview) → Chỉ hiển thị 3 dòng signal cũ.
- `/api/m4/status` (M4MetaLearner) → **Fake data** (cộng gộp 3 tín hiệu cao nhất).
- `/api/agents/lifecycle` (Agent List) → Khi không có data thật, **trả về mock data cứng** (dòng 860-864 `dinhso_engine.py`).

### Sơ đồ Luồng AS-IS vs TO-BE

```
AS-IS (Hiện tại — ĐỨT GÃY):
┌──────────────┐     ┌──────────────┐     ┌──────────┐     ┌──────────┐
│ AutoTrain    │     │ ml_inference │     │ DB       │     │ Frontend │
│ (10 scripts) │ ──X─│ (6 model cũ) │ ──▶ │ (3 rows) │ ──▶ │ (Fake)   │
└──────────────┘     └──────────────┘     └──────────┘     └──────────┘
      │                    │                                     │
      │              [M3, M4, M1_base]                    [Tele: text thô]
      │              KHÔNG ĐƯỢC GỌI                       KHÔNG Kelly
      ▼
  ModelRegistry ──── KHÔNG AI ĐỌC ────▶ ∅

TO-BE (Sprint 32):
┌──────────────┐     ┌──────────────────┐     ┌──────────┐     ┌──────────┐
│ AutoTrain    │     │ Unified Inference│     │ DB       │     │ Frontend │
│ (16 scripts) │ ──▶ │ Engine (Nhạc     │ ──▶ │ (25+rows)│ ──▶ │ (Real)   │
│ + M3 OnFly   │     │ trưởng)          │     │ + M4 row │     │ Kelly %  │
└──────────────┘     │  ├─ ModelRegistry│     └──────────┘     └──────────┘
                     │  ├─ M3 Inference │            │
                     │  ├─ M4 Meta      │            ▼
                     │  └─ MetaOptimizer│     ┌──────────────┐
                     └──────────────────┘     │ Tele: Đầy đủ │
                                              │ Kelly + Alloc │
                                              └──────────────┘
```

---

## 2. Taxonomy Audit (Bảng Kiểm Kê Từ Nhạy Cảm Toàn Hệ Thống)

### 2.1 Bảng Chuyển Đổi Chính Thức (Data Dictionary)

| Từ cũ (Nhạy cảm) | Từ mới (Taxonomy chuẩn) | Loại | Ghi chú |
|---|---|---|---|
| `lo`, `Match` | `match_2` | Biến/ID | Luồng 2 số |
| `lo_hits` | `match_2_hits` | Cột DB/Feature | Đã đổi ở FeatureEngineer |
| `match2_cost` / `match2_payout` | `match_2_cost` / `match_2_payout` | Config Key | ⚠️ RỦI RO CAO - xem mục 2.2 |
| `de`, `Top 2` | `top_2` | Biến/ID | Luồng Giải Đặc Biệt |
| `is_de` | `is_top_2` | Cột DB/Feature | Đã đổi ở FeatureEngineer |
| `top2_cost` / `top2_payout` | `top_2_cost` / `top_2_payout` | Config Key | ⚠️ RỦI RO CAO |
| `xien`, `Combo` | `combo_2`, `combo_3` | Biến/ID | Luồng tổ hợp |
| `3cang`, `ba Center Digit` | `top_3` | Biến/ID | Luồng 3 số |
| `lottery draw` | `quantitative forecasting` | UI Text | Telegram, Frontend |
| `position`, `allocate position` | `allocate`, `position` | Comment | Docstring, print |
| `bạch thủ`, `song thủ` | `single pick`, `double pick` | UI Text | ml_inference_runner.py |
| `Allocate Combo` | `combo allocation` | UI Text | trainer_combo_legacy.py |
| `Hit Top 2` | `hit top_2` | UI Text | Reports |

### 2.2 Vùng Nguy Hiểm: `PAYOUT_CONFIG` Key Refactoring

> [!CAUTION]
> File `evolutionary_gym.py` hiện tại đang tồn tại **CẢ key cũ LẪN key mới song song** trong cùng 1 dict (VD: `match2_cost` + `match2_cost`). Hàm `get_payout_config()` (dòng 129-132) đã có logic map ngược: `res["match2_cost"] = r_config.get("match2_cost", 23000)`.
>
> **Điều này có nghĩa:** Toàn bộ 8 Trainers (`trainer_vip_ensemble.py`, `trainer_l2_intraday.py`, `trainer_l2_khung3.py`, `trainer_ensemble.py`, `trainer_vip_ensemble_v2.py`, `holdout_validator.py`, `auto_trainer.py`, `evolutionary_gym.py`) đang dùng key cũ (`self.config['match2_cost']`).
>
> **Chiến lược an toàn:** KHÔNG xóa key cũ ngay. Thay vào đó, giữ nguyên cả 2 key (alias) trong `PAYOUT_CONFIG` và `get_payout_config()` cho đến khi toàn bộ 8 Trainers được migrate xong trong Sprint 33.

### 2.3 Files Bị Ảnh Hưởng Bởi Taxonomy Refactoring

**Backend (Python) — 20+ files:**
| File | Vấn Top | Mức độ |
|------|--------|--------|
| `ml_inference_runner.py` | Hard-code 6 model cũ, print "TOP 3 Match", "TOP 3 Top 2" | 🔴 Critical |
| `grading_engine.py` | String matching `"lo" in`, `"de" in` | 🔴 Critical |
| `inference_bot.py` | Drop `lo_hits`, `is_de` columns; print "BẠCH THỦ" | 🟡 Medium |
| `auto_trainer.py` | Prefix model `xgb_lo2` | 🟡 Medium |
| `evolutionary_gym.py` | `PAYOUT_CONFIG` global dict key cũ | 🟡 Medium (Alias) |
| `meta_optimizer.py` | Comment "position", "Top 2 (top_2)", "Match (match_2)" | 🟢 Low |
| `module1_allocator.py` | Comment "position" | 🟢 Low |
| `trainer_combo_legacy.py` | Print "Allocate Combo CÓ LÃI!" | 🟡 Medium |
| `trainer_center_digit.py` | Docstring "Top 3 (Center Digit Match)" | 🟢 Low |
| `telegram_handler.py` | Text "dự báo lottery draw" | 🟡 Medium |
| `report_top10_experts.py` | Rename map `lo_hits` → `match_2_hits` (Đã có) | ✅ Done |
| `feature_engineer.py` | Comment "lottery draw" (2 chỗ) | 🟢 Low |
| `backtest_consensus.py` | Comment "Allocate Match" | 🟢 Low |
| `sequence_scraper.py` | Comment "Kết Quả lottery draw" | 🟢 Low |
| `avatar_evolution.py` | Comment/print "position" (6 chỗ) | 🟢 Low |
| `rl_trading_gym.py` | Comment "lottery draw", "allocate position" | 🟢 Low |
| `allocation_optimizer_gym.py` | Comment "position thăm dò", "position tất tay" | 🟢 Low |
| `holdout_validator.py` | Config key `match2_cost` | 🟡 Medium (Alias) |
| 8x Trainer files | Config key `match2_cost`, `match2_payout` | 🟡 Medium (Alias) |

**Frontend (React) — 1 file chính:**
| File | Vấn Top | Mức độ |
|------|--------|--------|
| `StreamManager.jsx` | ID: `de`, `xien`, `l2_khung3`, `3_cang`; Label: "Top 2 M1/M2", "Combo 2/3" | 🔴 Critical |

---

## 3. Plan Fix — TASK-LEVEL IMPLEMENTATION GUIDE

> [!IMPORTANT]
> **Thứ tự bắt buộc:** Task phải thực hiện tuần tự theo số thứ tự. KHÔNG được bỏ qua.
> **Trước khi bắt đầu:** Backup `dinhso.db` và `models/` directory.

---

### TASK 1 — Đăng ký 6 Trainer Mồ Côi vào Auto Train Dispatcher
**File:** `src/dinhso_engine.py` (dòng 30-41)  
**Thao tác:** Thêm 6 key mới vào `TRAINER_SCRIPT_MAP`

```python
# THÊM VÀO TRAINER_SCRIPT_MAP (giữ nguyên các key cũ):
"match2": "src/strategy/trainers/trainer_match2.py",
"match3": "src/strategy/trainers/trainer_match3.py",
"top2":   "src/strategy/trainers/trainer_top2.py",
"top3":   "src/strategy/trainers/trainer_top3.py",
"combo2": "src/strategy/trainers/trainer_combo2.py",
"combo3": "src/strategy/trainers/trainer_combo3.py",
```

**Kiểm tra trước:** Mở từng file trainer, xác nhận có `if __name__ == "__main__":` và accept `--loops` argument. Nếu thiếu → bổ sung argparse block sau `if __name__ == "__main__":`.

**Acceptance:** `TRAINER_SCRIPT_MAP` có ≥ 16 keys.

---

### TASK 2 — Refactor `ml_inference_runner.py` thành Unified Inference Engine
**File:** `src/scripts/ml_inference_runner.py`  
**Thao tác:** Viết lại hàm `main()` hoàn toàn. **GIỮ NGUYÊN** hàm `load_best_model()` và `adapt_dmatrix_for_model()` (vẫn cần cho backward compat).

**Logic mới của `main()`:**

```python
def main():
    # PHASE 1: Load M1+M2 từ ModelRegistry (24 base models)
    from src.mlops.model_registry import ModelRegistry
    registry = ModelRegistry()
    
    STREAMS = ["match2", "match3", "top2", "top3", "combo2", "combo3"]
    MODULES = ["m1", "m2"]
    
    loaded_models = {}
    for module in MODULES:
        for stream in STREAMS:
            model = registry.load_latest_model(module, stream)
            if model:
                loaded_models[f"{module}_{stream}"] = model
    
    # PHASE 2: Chạy M3 On-The-Fly (inference_m3_top.py)
    from src.strategy.inference_m3_top import M3TopInference
    m3_bot = M3TopInference()
    m3_allocation = m3_bot.generate_tomorrow_signals()
    
    # PHASE 3: Thu thập probabilities từ M1+M2
    fe = FeatureEngineer()
    df_infer = fe.build_dataset(region_code="MB", mode="inference")
    # ... encode features ...
    proba_dict = {}  # {model_name: {number: proba}}
    for model_key, model in loaded_models.items():
        # predict và lưu vào proba_dict
    
    # PHASE 4: Đẩy vào Module1Allocator để tính Kelly
    from src.strategy.module1_allocator import Module1Allocator
    allocator = Module1Allocator()
    # aggregate probabilities theo stream → allocate
    
    # PHASE 5: Lưu vào DB với model_name chuẩn Taxonomy
    # Lưu: m1_match2, m1_top2, m2_match2, m2_top2, m3_top1, m4_meta_evolution
    save_all_signals_to_db(proba_dict, m3_allocation, infer_date)
    
    # PHASE 6: Gửi Telegram với format đầy đủ (Kelly %, số chốt, Drawdown)
    send_formatted_telegram_report(proba_dict, m3_allocation, infer_date)
```

**Hàm `save_all_signals_to_db()` mới:**
- Nhận `proba_dict` (M1+M2) và `m3_allocation` (M3)
- Lưu mỗi model với `predicted_numbers=json.dumps(["12","34"])` (format mảng đơn giản)
- Lưu M4 aggregation vào `model_name="m4_meta_evolution"` với `predicted_numbers` là top pick

**Hàm `send_formatted_telegram_report()` mới:**
```
📊 DESTINY-QUANT DAILY REPORT
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: {date}
🎯 Top Pick (M4 Consensus): {number} ({confidence}%)
💰 Kelly Sizing: {kelly_pct}% vốn
⚠️ Drawdown: {drawdown}%
━━━━━━━━━━━━━━━━━━━━━━━━
📈 M1 Match2: {nums}
📈 M1 Top2:   {nums}
📈 M3 OnFly:  {nums}
```

**Acceptance:** 
- DB có ≥ 6 dòng signal với ngày hôm nay
- Telegram nhận được tin nhắn có "M4 Consensus"
- Không còn in "TOP 3 Match" hay "TOP 3 Top 2"

---

### TASK 3 — Fix `grading_engine.py` (2 lỗ hổng chí mạng)
**File:** `src/strategy/grading_engine.py` (dòng 144-162)

**Fix lỗ hổng 1 — Categorization:** Thay thế logic string matching cũ:
```python
# XÓA CODE CŨ:
is_lo = "lo" in model_name or "ensemble" in model_name
is_de = "de" in model_name or "top_2" in model_name
is_3cang = "3cang" in model_name or "3_cang" in model_name
is_xien = "xien" in model_name

# THAY BẰNG logic mới (match taxonomy):
is_lo = any(k in model_name for k in ["match_2", "match2", "ensemble", "lo2", "khung3", "intraday"])
is_de = any(k in model_name for k in ["top_2", "top2", "intraday_de", "m4_meta"])
is_3cang = any(k in model_name for k in ["top_3", "top3", "3cang", "3_cang", "l3_cang"])
is_xien = any(k in model_name for k in ["combo_2", "combo_3", "combo2", "combo3", "xien"])
```

**Fix lỗ hổng 2 — Data Parser:** Thêm xử lý Allocation Profile trước khi parse:
```python
# THÊM TRƯỚC dòng parse preds:
try:
    raw = json.loads(signal.predicted_numbers)
    # Nếu là Allocation Profile format [{stream, numbers, ...}]
    if isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict):
        preds = []
        for alloc in raw:
            nums = alloc.get("numbers", [])
            preds.extend([str(n) for n in nums])
    else:
        preds = [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
except:
    preds = [str(signal.predicted_numbers)]
```

**Acceptance:** `evaluate_daily_predictions()` không crash khi có signal của M3/M4.

---

### TASK 4 — Fix `/api/m4/status` (Xóa Fake Data)
**File:** `src/dinhso_engine.py` (dòng 793-834)

**Thao tác:** Thay thế toàn bộ body của `get_m4_status()`:
```python
@app.get("/api/m4/status")
def get_m4_status():
    db = SessionLocal()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        # Tìm M4 signal thật
        m4_signal = db.query(ModelSignal).filter(
            ModelSignal.date == today,
            ModelSignal.model_name == "m4_meta_evolution"
        ).first()
        
        # Fallback: lấy ngày gần nhất có M4
        if not m4_signal:
            m4_signal = db.query(ModelSignal).filter(
                ModelSignal.model_name == "m4_meta_evolution"
            ).order_by(ModelSignal.date.desc()).first()
        
        if not m4_signal:
            return {"success": False, "message": "Chưa có dữ liệu M4. Hãy chạy ml_inference_runner."}
        
        nums = json.loads(m4_signal.predicted_numbers) if m4_signal.predicted_numbers else []
        
        # Lấy breakdown từ các model con (M1, M2, M3) cùng ngày
        sub_signals = db.query(ModelSignal).filter(
            ModelSignal.date == m4_signal.date,
            ModelSignal.status == "PENDING"
        ).order_by(ModelSignal.confidence_score.desc()).limit(10).all()
        
        allocations = [{"model": s.model_name, "region": s.region, 
                        "pct": round(s.confidence_score * 100, 1)} for s in sub_signals]
        
        return {
            "success": True,
            "date": m4_signal.date,
            "final_decision": {
                "number": nums[0] if nums else "N/A",
                "confidence": round(m4_signal.confidence_score * 100, 1),
                "action": "BET" if m4_signal.confidence_score >= 0.25 else "OBSERVE",
                "region": m4_signal.region or "MB"
            },
            "allocations": allocations,
            "drawdown_pct": 0  # TODO: Sprint 33 - tính từ lịch sử PnL
        }
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()
```

**Acceptance:** `/api/m4/status` trả về dữ liệu thật với `model_name="m4_meta_evolution"`.

---

### TASK 5 — Sửa `StreamManager.jsx` (Frontend Taxonomy)
**File:** `src/frontend_app/src/components/StreamManager.jsx` (dòng 5-15)

**Thao tác:** Đổi `id` và `name` của tất cả luồng:
```javascript
// THAY THẾ TOÀN BỘ STREAMS_CONFIG:
const STREAMS_CONFIG = [
  { id: 'top_2',    name: 'Top 2 (M1/M2)',        status: 'idle', payout: 'All' },
  { id: 'match_2',  name: 'Match 2 (Intraday)',    status: 'idle', payout: 'All' },
  { id: 'combo_2',  name: 'Combo 2 (Pair)',        status: 'idle', payout: 'All' },
  { id: 'top_3',    name: 'Top 3 (Three-Digit)',   status: 'idle', payout: 'All' },
  { id: 'l2_match_khung3', name: 'Match 2 - Frame 3D', status: 'idle', payout: 'All' },
  { id: 'l2_match_intraday', name: 'Match 2 - Intraday', status: 'idle', payout: 'All' },
];
```

**Acceptance:** Không còn text "Top 2", "Match", "Combo" nào hiển thị trên UI.

---

### TASK 6 — Fix Telegram Bot Text
**File:** `src/telegram_handler.py` (dòng 21)

```python
# ĐỔI:
yield "Hệ thống AI dự báo lottery draw/phong thủy đang được tích hợp... 🚀"
# THÀNH:
yield "Hệ thống Định Lượng AI (DestinyQuant) đang sẵn sàng phân tích... 🚀"
```

---

### TASK 7 — Bổ sung argparse cho 6 Trainer Mồ Côi (nếu thiếu)
**Files:** `trainer_match2.py`, `trainer_top2.py`, `trainer_combo2.py`, v.v.

Kiểm tra từng file: nếu `if __name__ == "__main__":` không có `--loops` argument thì thêm:
```python
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--region", type=str, default="MB")
    args = parser.parse_args()
    
    trainer = Match2Trainer(module_name="m1")
    # Gọi train loop theo số loops
```

---

### TASK 8 — Tích hợp Module1Allocator vào ml_inference_runner.py (Phân Bổ Vốn Động)
**File:** `src/scripts/ml_inference_runner.py`
**Thao tác:** Thay thế logic hard-code bằng Fractional Kelly thực tế.
- Khởi tạo `Module1Allocator` ở PHASE 4.
- Truyền `proba_dict` vào allocator để thu thập `kelly_allocations` và `drawdown_warnings`.
- Cắt giảm % vốn khi mô hình rơi vào chuỗi thua (Drawdown).
- Truyền `kelly_allocations` vào hàm `send_formatted_telegram_report` để hiển thị phần trăm vốn linh hoạt (VD: `7.2%`, `0% - Veto`) thay vì fix cứng `15.0%`.

---

### TASK 9 — Cập nhật Taxonomy cho Auto Trainer & Giữ lại Legacy Trainers
**File:** `src/strategy/trainers/auto_trainer.py`, `src/dinhso_engine.py`
**Thao tác:** 
- Giữ lại `trainer_l2_intraday.py` và `trainer_l2_khung3.py` làm luồng backup/legacy theo yêu cầu của User vì chúng đã sinh lời tốt trong quá khứ.
- Sửa `AutoTrainerL2` trong `auto_trainer.py` để ghi tên file model đầu ra theo Taxonomy mới (VD: `m1_match2_win_{pnl}.json` thay vì `xgb_lo2_win_{pnl}.json`).
- Thêm tiền tố M1/M2 vào `TRAINER_SCRIPT_MAP` trong `dinhso_engine.py`.

---

| Thành phần | Ảnh hưởng | Rủi ro |
|-----------|-----------|--------|
| Database (`table_model_signals`) | Ghi nhận thêm 24+ dòng signal/ngày (An toàn, schema không đổi) | 🟢 Thấp |
| Orchestrator (`orchestrator.py`) | Bước 5 tăng thời gian chạy từ ~10s lên ~1-2 phút | 🟢 Chấp nhận |
| 8 Trainer files | Giữ nguyên, sử dụng Alias strategy cho PAYOUT_CONFIG | 🟢 Không ảnh hưởng |
| Auto Train Scheduler | Model mới vẫn lưu prefix cũ `xgb_lo2`. Sẽ fix ở Sprint 33 | 🟡 Deferred |
| Grading Engine | Cần test kỹ sau khi sửa parser → nếu sai sẽ chấm điểm PnL sai | 🔴 Phải test |
| Frontend | Nếu rename ID sai sẽ khiến Dashboard trắng xóa | 🔴 Phải test |

---

## 5. User Review Required & Open Questions

> [!WARNING]
> **Câu hỏi 1:** Bạn có muốn giữ lại kết quả của 6 model cũ (như `xgb_lo2`) trong DB để tham khảo, hay loại bỏ hoàn toàn và chỉ lưu 24 models mới + M3 + M4?

> [!WARNING]  
> **Câu hỏi 2:** Bạn có đồng ý với chiến lược Alias (giữ cả key cũ+mới song song) cho `PAYOUT_CONFIG` để tránh phá vỡ 8 Trainers không? Hay bạn muốn refactor triệt để luôn trong Sprint 32?

---

## 6. Verification Plan

### Automated Tests
1. Chạy `python -m src.scripts.ml_inference_runner` → Kiểm tra console output có đủ 25+ models.
2. Query SQLite: `SELECT model_name, COUNT(*) FROM table_model_signals WHERE date=TODAY GROUP BY model_name` → Phải có ≥ 25 dòng.
3. Chạy `python -c "from src.strategy.grading_engine import evaluate_daily_predictions; evaluate_daily_predictions()"` → Không crash, chấm điểm đúng.

### Manual Verification
1. Mở Dashboard `http://localhost:5174/` → Widget "Dự Báo Chốt Số" phải hiển thị M3_Top1 và M4_MetaEvolution.
2. Kiểm tra `StreamManager.jsx` không còn text nhạy cảm nào.
3. Grep toàn dự án: `grep -rn "Allocate Match\|Hit Top 2\|bạch thủ" src/` → Phải trả về 0 kết quả trên các file Critical.

---

## 7. MLOps V2 Gap Analysis & Extensions (v3.0)

> **CẬP NHẬT (21/06/2026):** Sprint 32 Plan ban đầu đã thiếu sót một số cơ chế chất lượng (Quality Gates), Memory (Checkpoint), và End-to-End Holdout.
> 
> **Toàn bộ 18 Task hoàn chỉnh (Bao gồm TASK 10-18 mới được bổ sung) để đạt chuẩn Ready-to-Code đã được lưu tại:**
> 👉 [docs/analysis/features/mlops-v2-gap-analysis.md](../analysis/features/mlops-v2-gap-analysis.md)
> 
> Các tác vụ tiếp theo của Sprint 32 **BẮT BUỘC** phải tuân theo tài liệu Gap Analysis v3.0 ở trên để tránh tình trạng crash code (Task 14), fake data (Task 4, 12), và thiếu memory (Task 16).

---

## 8. Hotfix M8 Inference Refactoring (CẬP NHẬT 22/06/2026)

Hệ thống đã hoàn tất xuất sắc Phase 1 Operationalization (Dọn dẹp God Objects):
- **Decoupling `FeatureEngineer`:** Tách logic tính toán (Kỳ Môn, shadow, Trending) sang các tệp tin trong `src/strategy/feature_builders/`.
- **Pipeline Architecture:** Phân rã tiến trình dài dòng của `ml_inference_runner.py` thành 6 phase độc lập trong `src/pipeline/`.
- **Triệt tiêu Bug Lõi:** Vá thành công Schema thiếu cột `tag` trong SQLite (gây `OperationalError`), sửa JSON Parsing Schema, và di dời thành công Notification Notification sang `subprocess` để chặn xung đột OpenMP/OpenSSL.
- **QA Gate:** Passed 100% (Quy trình `qa-pro`), đảm bảo hệ thống hoàn toàn Ready-to-Merge.
