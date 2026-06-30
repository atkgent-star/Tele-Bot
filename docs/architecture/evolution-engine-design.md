---
title: "System Design: Evolution Engine v2"
description: "Kiến trúc kỹ thuật cho hệ thống ML tự tiến hóa — bổ sung vào kiến trúc 7 tầng hiện tại"
date: 2026-05-31
ref:
  - docs/planning/sprint-14-prd.md
  - docs/stories/multi-stream-architecture.md
tags: [architecture, evolution-engine, system-design]
---

# System Design: Evolution Engine v2

> **Vị trí trong kiến trúc**: Bổ sung vào **Tầng 6 (Continuous Learning Loop)** của [multi-stream-architecture.md](../stories/multi-stream-architecture.md)
> **PRD**: [sprint-14-prd.md](../planning/sprint-14-prd.md)

---

## 1. Tổng quan Module mới

```
Kiến trúc 7 Tầng (hiện tại)              Bổ sung Evolution Engine
═══════════════════════════              ═══════════════════════════
Tầng 1: Frozen Alphas                    (không thay đổi)
Tầng 2: New Streams                      (không thay đổi)  
Tầng 3: Signal Database                  (không thay đổi)
Tầng 4: Meta-Optimizer                   (không thay đổi)
Tầng 5: User Avatar Overlay              (không thay đổi)
Tầng 6: Continuous Learning Loop    ──►  + ModelEvaluator (đánh giá)
                                         + ModelLeaderboard (xếp hạng)
                                         + EvolutionOrchestrator (tiến hóa)
                                         + DNABreeder (lai ghép)
                                         + WalkForwardValidator (kiểm định)
                                         + RandomTimeSplitValidator (kiểm định)
Tầng 7: Production Runtime              + APScheduler job_weekly_evolution()
```

---

## 2. Kiến trúc Chi tiết

### 2.1. Diagram Tổng quan

```
┌─────────────────────────────────────────────────────────────────┐
│                    EVOLUTION ENGINE v2                           │
│                  (Bổ sung vào Tầng 6)                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────┐    ┌──────────────┐    ┌─────────────────┐    │
│  │   Model      │───▶│  Model       │───▶│  Leaderboard    │    │
│  │   Evaluator  │    │  Report Card │    │  (CLI + JSON)   │    │
│  └──────┬───────┘    └──────────────┘    └─────────────────┘    │
│         │                                                       │
│         ▼                                                       │
│  ┌──────────────────────────────────┐                           │
│  │    Evolution Orchestrator        │                           │
│  │    ┌──────────────────────────┐  │                           │
│  │    │ Phase 1: EVALUATE        │  │                           │
│  │    │  (Re-rank all models)    │  │                           │
│  │    └──────────┬───────────────┘  │                           │
│  │               ▼                  │                           │
│  │    ┌──────────────────────────┐  │                           │
│  │    │ Phase 2: SELECT          │  │                           │
│  │    │  (Pick Champions,       │  │                           │
│  │    │   Prune Eliminated)     │  │                           │
│  │    └──────────┬───────────────┘  │                           │
│  │               ▼                  │                           │
│  │    ┌──────────────────────────┐  │   ┌───────────────────┐  │
│  │    │ Phase 3: BREED           │──┼──▶│   DNA Breeder     │  │
│  │    │  (Crossover + Mutation)  │  │   │   ┌─────────────┐ │  │
│  │    └──────────┬───────────────┘  │   │   │ Intra-Module│ │  │
│  │               ▼                  │   │   │ Cross-Module│ │  │
│  │    ┌──────────────────────────┐  │   │   │Cross-Region │ │  │
│  │    │ Phase 4: VALIDATE        │  │   │   │Module Activ.│ │  │
│  │    │  (Walk-Forward +         │  │   │   └─────────────┘ │  │
│  │    │   Random Time-Split)     │  │   └───────────────────┘  │
│  │    └──────────┬───────────────┘  │                           │
│  │               ▼                  │                           │
│  │    ┌──────────────────────────┐  │                           │
│  │    │ Phase 5: DEPLOY          │  │                           │
│  │    │  (Update Production      │  │                           │
│  │    │   Roster + Log)          │  │                           │
│  │    └──────────────────────────┘  │                           │
│  └──────────────────────────────────┘                           │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2. File Structure (Cấu trúc file mới)

```
src/optimizer/                           ← THƯ MỤC MỚI (bổ sung)
├── __init__.py
├── model_evaluator.py                   ← Quét models, tính metrics, gán rank
├── model_leaderboard.py                 ← Dashboard CLI + JSON export
├── evolution_orchestrator.py            ← Điều phối 5 phases
└── dna_breeder.py                       ← Logic lai ghép DNA

src/strategy/                            ← THƯ MỤC HIỆN CÓ (bổ sung)
├── walk_forward_validator.py            ← Walk-Forward 5 windows
└── random_split_validator.py            ← Random Time-Split validation
```

---

## 3. Thiết kế Chi tiết từng Module

### 3.1. ModelEvaluator (`model_evaluator.py`)

**Trách nhiệm**: Quét `/models/` + `/models_champion/`, tính toán metrics đầy đủ, gán rank.

**Input**: 
- Thư mục chứa model files (`*.json`) + allocation rules (`*_allocation_rules_*.json`)  
- Holdout report nếu có (`*_holdout_report.json`)

**Output**:
- File `*_report_card.json` cho mỗi model
- Dict `{model_id: rank}` cho Leaderboard

**Interface dự kiến**:
```python
class ModelEvaluator:
    def __init__(self, models_dir="models", champions_dir="models_champion"):
        ...
    
    def scan_models(self) -> list[dict]:
        """Quét tất cả models, trả về list metadata"""
        
    def evaluate_model(self, model_meta: dict) -> dict:
        """Tính đầy đủ metrics cho 1 model"""
        
    def assign_rank(self, metrics: dict) -> str:
        """Gán rank dựa trên tiêu chí: Champion/Contender/Prospect/Zombie/Eliminated"""
        
    def generate_report_card(self, model_meta: dict) -> dict:
        """Tạo report card JSON đầy đủ cho 1 model"""
        
    def evaluate_all(self) -> list[dict]:
        """Quét + đánh giá + rank toàn bộ → trả về sorted list"""
```

### 3.2. ModelLeaderboard (`model_leaderboard.py`)

**Trách nhiệm**: Nhận kết quả từ Evaluator → In bảng xếp hạng CLI + Xuất JSON

**Interface dự kiến**:
```python
class ModelLeaderboard:
    def __init__(self, evaluator: ModelEvaluator):
        ...
    
    def print_leaderboard(self, region=None, module=None, top_n=20):
        """In bảng xếp hạng lên console"""
        
    def export_json(self, output_path: str):
        """Xuất leaderboard ra file JSON"""
        
    def get_production_roster(self, top_k=10) -> list[dict]:
        """Trả về Top-K Champions cho triển khai thực tế"""
```

### 3.3. EvolutionOrchestrator (`evolution_orchestrator.py`)

**Trách nhiệm**: Điều phối 5 phases theo chu kỳ hàng tuần

**Interface dự kiến**:
```python
class EvolutionOrchestrator:
    def __init__(self, evaluator, breeder, walk_forward, random_split):
        ...
    
    def run_evolution_cycle(self):
        """Chạy 1 vòng tiến hóa đầy đủ (5 phases)"""
        
    def phase_evaluate(self) -> list[dict]:
        """Phase 1: Re-rank all models"""
        
    def phase_select(self, ranked_models) -> dict:
        """Phase 2: Pick Production Roster + Prune"""
        
    def phase_breed(self, champions) -> list[dict]:
        """Phase 3: Crossover + Mutation → New DNA configs"""
        
    def phase_validate(self, new_models) -> list[dict]:
        """Phase 4: Walk-Forward + Random Split"""
        
    def phase_deploy(self, validated_models):
        """Phase 5: Copy to models_champion/ + Log"""
```

### 3.4. DNABreeder (`dna_breeder.py`)

**Trách nhiệm**: Logic lai ghép siêu tham số (hyperparams) giữa các model

**Cơ chế**:
- **Crossover**: Với 2 parents, mỗi hyperparameter lấy ngẫu nhiên từ parent A hoặc B
- **Mutation**: Nhiễu ±10-20% trên giá trị số, random flip trên giá trị boolean
- **Adaptation**: Khi Cross-Module, scale lại các tham số cho phù hợp (VD: scale_pos_weight cho Top 2 khác Match)

**Interface dự kiến**:
```python
class DNABreeder:
    def __init__(self):
        ...
    
    def crossover(self, parent_a: dict, parent_b: dict) -> dict:
        """Lai 2 bộ tham số → bộ tham số con"""
        
    def mutate(self, dna: dict, mutation_rate=0.15) -> dict:
        """Đột biến ±mutation_rate trên mỗi tham số"""
        
    def adapt_for_module(self, dna: dict, target_module: str) -> dict:
        """Điều chỉnh DNA phù hợp module đích (VD: VIP → Top 2)"""
        
    def breed_population(self, champions: list, n_offspring=10) -> list[dict]:
        """Sinh n offspring từ pool champions"""
```

### 3.5. WalkForwardValidator (`walk_forward_validator.py`)

**Trách nhiệm**: Chia data thành N windows liên tiếp, train/test tuần tự

```
10 năm data (2016-2025):
  Window 1: Train [2016-2020] → Test [2021]
  Window 2: Train [2017-2021] → Test [2022]
  Window 3: Train [2018-2022] → Test [2023]
  Window 4: Train [2019-2023] → Test [2024]
  Window 5: Train [2020-2024] → Test [2025]
  
  → Model phải lãi ở TẤT CẢ 5 windows
```

### 3.6. RandomTimeSplitValidator (`random_split_validator.py`)

**Trách nhiệm**: Shuffle ngày ngẫu nhiên, chia train/test không theo thứ tự thời gian

```
10 năm data (3,650 ngày):
  Fold 1 (seed=42): Train = random 50% days → Test = remaining 50%
  Fold 2 (seed=99): Train = random 50% days → Test = remaining 50%
  
  → Model phải lãi ở ĐA SỐ folds
```

**Mục đích**: Nếu model lãi ở Walk-Forward (tuần tự) VÀ Random-Split (trộn) → Model thật sự tổng quát hóa, không phải chỉ "bắt trend" ngẫu nhiên.

---

## 4. Data Flow

```
[Weekly Trigger via APScheduler]
         │
         ▼
[Phase 1: EVALUATE]
  ├── Quét /models/ + /models_champion/
  ├── Load holdout_report.json cho mỗi model
  └── Gán rank → Output: ranked_models[]
         │
         ▼
[Phase 2: SELECT]
  ├── Top-K Champions → production_roster[]
  ├── Top-N Contenders → watch_list[]
  ├── Prospect → keep_for_breeding[]
  └── Eliminated → DELETE files (giải phóng disk)
         │
         ▼
[Phase 3: BREED]
  ├── Lấy DNA (hyperparams) từ production_roster
  ├── DNABreeder.crossover() + mutate() → new_dna_configs[]
  ├── Adapt DNA cho modules chưa chạy (Top 2, Center Digit, Combo)
  └── Spawn training jobs với new_dna_configs
         │
         ▼
[Phase 4: VALIDATE]
  ├── WalkForwardValidator (5 windows)
  ├── Model pass Walk-Forward → RandomTimeSplitValidator
  └── Model pass BOTH → Phong Champion
         │
         ▼
[Phase 5: DEPLOY]
  ├── Copy Champions mới vào /models_champion/
  ├── Ghi log ranking vào model_rankings DB table
  └── Chuẩn bị data cho Telegram report (tương lai)
         │
         ▼
[DONE — Chờ tuần sau lặp lại]
```

---

## 5. Database Schema bổ sung

```sql
-- Bảng lưu lịch sử xếp hạng model qua các tuần (Audit trail)
CREATE TABLE IF NOT EXISTS model_rankings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id TEXT NOT NULL,           -- VD: "MB_xgb_vip_ensemble_win_4730000"
    module TEXT NOT NULL,             -- VD: "trainer_vip_ensemble"
    region TEXT NOT NULL,             -- MB / MT / MN
    rank TEXT NOT NULL,               -- Champion / Contender / Prospect / Zombie / Eliminated
    holdout_pnl REAL,
    holdout_win_rate REAL,
    holdout_max_dd REAL,
    holdout_bets INTEGER,
    parent_a TEXT,                    -- DNA parent A (nếu là model lai)
    parent_b TEXT,                    -- DNA parent B (nếu là model lai)
    generation INTEGER DEFAULT 1,    -- Thế hệ (1 = gốc, 2 = con lai, ...)
    eval_date TEXT NOT NULL,          -- Ngày đánh giá (YYYY-MM-DD)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 6. Constraints & Guardrails (Rào chắn)

| Rule | Mô tả | Lý do |
|------|-------|-------|
| **Max Models** | Tối đa 500 models trong `/models/` tại mọi thời điểm | Tránh disk explosion |
| **Breed Limit** | Mỗi vòng Evolution sinh tối đa 50 offspring | Kiểm soát CPU budget |
| **Champion Cap** | Tối đa 20 Champions trong Production Roster | Tập trung vốn |
| **Min Bets** | Model cần ≥ 50 bets trên Holdout để được rank | Tránh model "sniper may mắn" |
| **No Retro** | Không train model với data tương lai (look-ahead bias) | Integrity |
| **GC Enforce** | Bắt buộc `gc.collect()` sau mỗi model train + evaluate | Phòng OOM |

---

> **Trạng thái**: ⬜ Chờ review & xác nhận từ Stakeholder trước khi implement.
