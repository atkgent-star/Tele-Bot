---
title: "Sprint 51 - Autonomous Swarm Commander (A_Allocator 2.0): End-to-End Meta-Policy Learning & Multi-Target Portfolio Evolution"
description: "Kế hoạch toàn diện nâng cấp A_Allocator thành Siêu Chỉ Huy Danh Mục Học Máy: Tự động gom kho Gene Champions/Sub-Champions, tích hợp tín hiệu M8 Consensus, học ma trận đồng thuận cấp độ con số (00-99), tự động tổ hợp chiến lược (Top2, Top3, Match2, Cb2, Cb3, Cb4), và tối ưu đòn bẩy phân bổ vốn động có trần an toàn MAX_EFFECTIVE_EXPOSURE = 0.15."
author: "Hội Đồng ABI (ABI Council of Experts)"
date: "2026-08-23"
version: "2.0.0"
status: "APPROVED"
sprint: 51
target_files:
  - "src/strategy/a_allocator.py"
  - "src/strategy/trainers/trainer_a_allocator.py"
  - "src/strategy/swarm_consensus_matrix.py"
  - "src/strategy/combinatorial_portfolio_engine.py"
  - "src/strategy/dynamic_leverage_policy.py"
  - "src/pipeline/allocation.py"
  - "src/scripts/run_live_trading.py"
  - "src/frontend_app/src/components/AllocatorWidget.jsx"
---

# 🚀 SPRINT 51: AUTONOMOUS SWARM COMMANDER (A_ALLOCATOR 2.0)
## End-to-End Meta-Policy Learning & Multi-Target Dynamic Portfolio Evolution (v2.0 Approved)

> **Chủ nhiệm đề tài:** Hội Đồng Định Lượng ABI (Architect, Senior Quant ML, Risk Officer, Full-Stack Lead)  
> **Giai đoạn dự án:** `production-ready-sprint-51`  
> **Căn cứ tài liệu & Thực nghiệm:**
> - Báo cáo H3 10-Year Backtest ([`docs/analysis/features/h3-10y-backtest-analysis.md`](../analysis/features/h3-10y-backtest-analysis.md))
> - Báo cáo H4 Swarm Consensus Hybrid vs H3 ([`docs/analysis/features/swarm-consensus-h4-vs-h3-analysis.md`](../analysis/features/swarm-consensus-h4-vs-h3-analysis.md))
> - Báo cáo Ma Trận Đồng Thuận & Giao Thoa Champions ([`docs/analysis/features/consensus-matrix-champions-trading-analysis.md`](../analysis/features/consensus-matrix-champions-trading-analysis.md))
> - Sprint 50 Swarm Sub-Champions ([`docs/stories/sprint50-polars-and-meta-ml-evolution-plan.md`](sprint50-polars-and-meta-ml-evolution-plan.md))

---

## 🔍 1. BỐI CẢNH & PHÂN TÍCH GAP KIẾN TRÚC (ARCHITECTURAL GAP AUDIT)

### 1.1. Thực Trạng Giữa "Quy Luật H3–H6" Và "A_Allocator Hiện Tại"

Trong các nghiên cứu thực nghiệm 10 năm gần đây, chuỗi chiến lược **H3 (Adaptive Confidence)** và **H4 (Swarm Consensus Hybrid)** đã chứng minh sức mạnh bùng nổ:
- **H3**: Đạt **+792.53 Triệu ₫** Net PnL trong 10 năm (10/10 năm đều dương).
- **H4**: Đạt **+1,065.12 Triệu ₫ (1.065 TỶ ₫)** Net PnL trong 10 năm với Max Drawdown chỉ 17.3M ₫ và Sharpe 3.74.

Tuy nhiên, **H3, H4, H5, H6 bản chất mới chỉ là "Các phân tích & luật thủ công do con người phát hiện" (Hand-crafted Heuristics)**. Về mặt kiến trúc định lượng, **A_Allocator (Module A - Portfolio Commander)** mới chính là thực thể máy học tối cao phải tự động gom toàn bộ Gene của kho Champions và Sub-Champions để tự học, tự tiến hóa và tự ra quyết định!

### 1.2. Mổ Xẻ 5 Nguyên Nhân Khiến A_Allocator Cũ "Rất Cancel" & Hội Đồng Review v2.0

```
┌───────────────────────────────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ KHIẾM KHUYẾT CỦA A_ALLOCATOR V1 CŨ                │ GIẢI PHÁP LẤP GAP ĐỘT PHÁ CỦA A_ALLOCATOR V2 (SPRINT 51 v2.0)         │
├───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ 1. Sai Cấp Độ: Macro Stream vs Micro Number       │ ✅ Chuyển từ cấp độ Stream sang Ma Trận 100 con số (00-99).           │
│    (Chỉ chia % vốn chung chung cho M1, M2, M3)    │    Học sự hội tụ niềm tin trên từng số để kích hoạt Lệnh Bắn Tỉa.      │
├───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ 2. Bị "Bịt Mắt": Bỏ sót Top3, Combo2 và M8        │ ✅ Quét toàn bộ kho Gene: 15 Grand Champions + 500 Swarm Sub-Champions │
│    (Filter cũ loại bỏ `top3` và `combo2`, thiếu M8│    + Tín hiệu Meta-Ensemble từ M8 Consensus Stacking XGBoost.          │
├───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ 3. Lỗi Dấu Hàm Mục Tiêu & Optuna Lazy Model       │ ✅ Thay thế phép nhân trực tiếp bằng `compute_allocator_fitness()`     │
│    (Sharpe âm x ROI âm = Dương; hoặc dự đoán 0)   │    chống triệt để việc "hủy dấu" + Two-Tier Soft-Gate Bootstrap.        │
├───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ 4. Rủi Ro Vượt Trần Đòn Bẩy Exposure              │ ✅ Áp trần cứng `MAX_EFFECTIVE_EXPOSURE = 0.15` kế thừa Sprint 47      │
│    (Leverage 3.0x x Kelly 0.15 = 45% -> Tự sát)   │    thông qua hàm an toàn `compute_final_stake_fraction()`.             │
├───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ 5. Phân Mảnh 3 File Mã Nguồn Lệch Pha Nhau        │ ✅ Hợp nhất thành 1 Pipeline duy nhất, archive có timestamp v1_interim │
│    (trainer_a_allocator vs a_allocator vs alloc)  │    chống xóa file gây đứt gãy vận hành trước khi kiểm định.            │
└───────────────────────────────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## 🎯 2. MỤC TIÊU CỐT LÕI CỦA SPRINT 51 (SPRINT OBJECTIVES)

1. **Swarm Genetic Library & Cross-Sectional Tensor Engine:**
   * Tự động thu hoạch toàn bộ Gene từ Grand Champions (`models_champion/`), 500 Elite Sub-Champions (`cache/swarm_subchampions_registry.json`), và tín hiệu M8 Consensus (`cache/models/m8_consensus_latest.pkl`).
   * Xây dựng ma trận đặc trưng bầy đàn 100 chiều ($X \in \mathbb{R}^{N \times 100 \times K}$) biểu diễn xếp hạng chéo, mật độ đồng thuận và tương tác phi tuyến giữa các mô hình.
2. **Autonomous Multi-Target Combinatorial Engine (Top2, Top3, Match2, Cb2, Cb3, Cb4):**
   * Tự động học các toán tử giao thoa tập hợp ($\cap, \cup$, Multi-Vote $\ge 2, \ge 3, \ge 4$) thay thế hoàn toàn các luật H3–H6 thủ công.
   * Tự động ghép và đánh giá tổ hợp $C(K, 2)$, $C(K, 3)$, $C(K, 4)$ theo đúng bảng Payout Offline chuẩn (`1:10` cho CB2, `1:40` cho CB3, `1:100+` cho CB4, `70.0` cho Top2).
3. **Dynamic Leverage & Multi-Tier Capital Policy (Chống Vượt Trần An Toàn):**
   * Tự động quyết định tỷ lệ phân bổ vốn và mức đòn bẩy ($\text{Leverage} \in [0.0\text{x}, 3.0\text{x}]$) với trần chặn cứng $\text{Exposure} \le 15\%$ bankroll.
   * Hỗ trợ chế độ `NO_TRADE` (Stand Aside / Cash is King) khi thị trường xấu ($P < P_{\text{abs}}$ hoặc B3 cảnh báo).
4. **Zero-Leakage CPCV 10-Year Evolution (Stage 2 Meta-Trainer):**
   * Huấn luyện mô hình Meta-Policy bằng Combinatorial Purged Block Splitter 10 năm (121 Active + 4 Vault Blocks) đảm bảo 100% không nhìn trộm tương lai (`shift(1)` triệt để).
   * Hàm mục tiêu chống hủy dấu `compute_allocator_fitness()`.
5. **Full-Stack Operationalization & Dedicated Telegram Report:**
   * Cắm `A_Allocator 2.0` vào quy trình Live Trading và phát bản tin Telegram riêng biệt chuyên sâu chuẩn Taxonomy (`MB`, `Match2`, `Top2`, `Top3`, `CB2`, `CB3`, `CB4`).
   * Hiển thị ma trận phân bổ vốn động trên React Dashboard (`AllocatorWidget.jsx`).

---

## 🏗️ 3. KIẾN TRÚC TỔNG THỂ A_ALLOCATOR 2.0 (SYSTEM ARCHITECTURE)

```mermaid
graph TD
    subgraph "TẦNG 1: THU HOẠCH GENE & MA TRẬN BẦY ĐÀN (GENE & SWARM TENSOR)"
        G1[15 Grand Champions <br/> models_champion/*.json] --> SH[Swarm Genetic Harvester <br/> src/strategy/swarm_consensus_matrix.py]
        G2[500 Elite Sub-Champions <br/> cache/swarm_subchampions_registry.json] --> SH
        G3[M8 Meta-Ensemble Stacking <br/> cache/models/m8_consensus_latest.pkl] --> SH
        G4[16-D Market Regime Vectors <br/> cache/features/market_regime_10y.parquet] --> SH
        SH --> TM[100-D Cross-Sectional Swarm Matrix <br/> Polars Zero-Copy Processing]
    end

    subgraph "TẦNG 2: MÔ HÌNH HỌC MÁY CHỈ HUY (A_ALLOCATOR META-LEARNER)"
        TM --> PL[Policy Learning Network / XGBRanker & Policy Regressor <br/> src/strategy/trainers/trainer_a_allocator.py]
        PL --> EV[Evolution Optimization <br/> 10-Year CPCV + 120d The Vault Holdout]
        EV --> FT[Hàm Mục Tiêu compute_allocator_fitness <br/> Chống Triệt Tiêu Dấu Âm]
    end

    subgraph "TẦNG 3: BỘ TỔ HỢP ĐA MỤC TIÊU (COMBINATORIAL PORTFOLIO ENGINE)"
        FT --> CE[Combinatorial Portfolio Engine <br/> src/strategy/combinatorial_portfolio_engine.py]
        CE --> T1[🎯 Top 2: Bạch Thủ / Tam Thủ / Super Sniper]
        CE --> T2[🎯 Top 3: Ghép Tâm Center_Digit 0-9 với Đuôi Champion]
        CE --> T3[🎯 Match 2: Dàn Nền P95 + Sniper Boost]
        CE --> T4[🎯 Combo 2 / 3 / 4: Guided Combinatorial C n k]
    end

    subgraph "TẦNG 4: BỘ ĐIỀU KHIỂN ĐÒN BẨY & QUẢN TRỊ VỐN (DYNAMIC LEVERAGE)"
        CE --> LP[Dynamic Leverage Policy <br/> src/strategy/dynamic_leverage_policy.py]
        LP -->|P >= P_abs & Regime Dương| LV1[⚡ Sniper Boost: 2.0x - 3.0x Leverage <br/> Clip cứng trần Max Exposure 15%]
        LP -->|Thị trường Ổn Định| LV2[💵 Base Flow: 1.0x Standard Kelly]
        LP -->|Phân Kỳ Cao / B3 Warning| LV3[🛡️ NO_TRADE / Cash Defense: 0.0x Leverage]
    end

    subgraph "TẦNG 5: THỰC THI & HIỂN THỊ (LIVE INFERENCE & DASHBOARD)"
        LP --> LIVE[src/scripts/run_live_trading.py <br/> Dedicated Telegram Report Generator]
        LP --> DASH[src/frontend_app/src/components/AllocatorWidget.jsx <br/> Real-time Swarm Allocation Matrix UI]
    end
```

---

## 📋 4. CHI TIẾT CÁC EPICS & DANH MỤC TASKS (SPRINT BACKLOG)

### 🔹 EPIC 0: PRE-VERIFICATION GATE (KIỂM TRA ĐIỀU KIỆN TIÊN QUYẾT)

#### Task 51.0: Payout & H3/H4 Baseline Verification
* **File:** `tests/test_pre_sprint51_verification.py` **[NEW]**
* **Mục tiêu:**
  1. Chạy `verify_payout_config()` xác nhận tỷ lệ Payout Top2 = 70.0 (Breakeven ~1.43%) và CB2 = 10.0 (Breakeven ~10.0%).
  2. Chạy `verify_h3_h4_out_of_sample_validity()` để kiểm định xem số liệu H3/H4 có bị bias in-sample không trước khi dùng làm tham chiếu so sánh tương đối.

---

### 🔹 EPIC 1: SWARM GENETIC HARVESTING & 100-D TENSOR ENGINE

#### Task 51.1: Swarm Genetic Harvester (Tích Hợp Grand Champions + Sub-Champions + M8)
* **File:** [`src/strategy/swarm_consensus_matrix.py`](../../src/strategy/swarm_consensus_matrix.py) **[NEW]**
* **Mục tiêu:** Quét và nạp toàn bộ Gene từ Grand Champions (`models_champion/*.json`), 500 Sub-Champions (`cache/swarm_subchampions_registry.json`), và nạp tín hiệu Meta-Ensemble từ M8 Consensus.
* **Code Signature:**
  ```python
  class SwarmGeneticHarvester:
      def __init__(
          self,
          champions_dir: str = "models_champion",
          registry_path: str = "cache/swarm_subchampions_registry.json",
          m8_path: str = "cache/models/m8_consensus_latest.pkl"
      ):
          self.champions_dir = champions_dir
          self.registry_path = registry_path
          self.m8_path = m8_path

      def harvest_all_genes(self) -> Dict[str, Any]:
          """Trả về toàn bộ Grand Champions, Sub-Champions và M8 Consensus Model."""
          genes = {
              "grand_champions": self._load_grand_champions(),
              "sub_champions": self._load_sub_champions(),
              "m8_consensus": self._load_m8_consensus()
          }
          return genes
  ```

#### Task 51.2: 100-D Number-Level Cross-Sectional Tensor Matrix
* **File:** [`src/strategy/swarm_consensus_matrix.py`](../../src/strategy/swarm_consensus_matrix.py)
* **Mục tiêu:** Tạo ma trận không gian 100 con số (00–99) cho mỗi ngày giao dịch. Tính toán các đặc trưng:
  * Xếp hạng chéo (Cross-Model Ranks): Top-1, Top-3, Top-5, Top-7.
  * Chỉ số giao thoa (Intersection Indicators): $[M_2\_CB2 \cap M_2\_T2]$, $[M_1\_T3 \cap M_2\_CB2]$, $[T3 \cap T2\_M1 \cap T2\_M2]$.
  * Mật độ đồng thuận (Consensus Density): Điểm biểu quyết có trọng số $W = 2^{\text{folds}-1}$ kết hợp M8 Consensus score.
  * Ghép 16-D Market Regime Vectors.

---

### 🔹 EPIC 2: AUTONOMOUS MULTI-TARGET COMBINATORIAL ENGINE

#### Task 51.3: Autonomous Set Synergy Miner (Khai Phá Quy Luật Giao Thoa Tự Động)
* **File:** [`src/strategy/combinatorial_portfolio_engine.py`](../../src/strategy/combinatorial_portfolio_engine.py) **[NEW]**
* **Mục tiêu:** Thay thế các quy tắc H3–H6 viết cứng bằng thuật toán khai phá hiệp đồng tự động:
  * Quét không gian tập hợp $\mathcal{P}(\text{Models})$ để tìm các cụm giao thoa có Hit Rate vượt trội so với điểm hòa vốn ($> 28.75\%$ cho Match2, $> 1.43\%$ cho Top2).

#### Task 51.4: Multi-Target Combinatorial Solver (Top2, Top3, Match2, Cb2, Cb3, Cb4)
* **File:** [`src/strategy/combinatorial_portfolio_engine.py`](../../src/strategy/combinatorial_portfolio_engine.py)
* **Mục tiêu:** Tự động sinh danh mục lệnh cho toàn bộ 6 Targets:
  1. **Top 2 (Giải Đặc Biệt):** Phân tầng Top-1 ($M_1\_T3$), Top-3 và Super Sniper khi có đồng thuận $\ge 3$ models.
  2. **Top 3 & Match 3 (3 Chữ Số):** Ghép Tâm Center_Digit 0-9 tối ưu với các số đuôi Champion.
  3. **Match 2 (Combo 27 giải):** Lập Dàn Nền (Base Flow P95) + Dàn Bắn Tỉa (+10 đến +20 HĐ).
  4. **Combo 2, Combo 3, Combo 4 (CB2/CB3/CB4):** Ghép tổ hợp $C(K, 2)$, $C(K, 3)$, $C(K, 4)$ từ Top Alpha Numbers và lọc theo $\text{EV} > 0$ dưới Payout Offline (`1:10`, `1:40`, `1:100+`).

---

### 🔹 EPIC 3: DYNAMIC LEVERAGE & MULTI-TIER CAPITAL POLICY (VỚI TRẦN AN TOÀN)

#### Task 51.5: Multi-Tier Capital & Leverage Model (Trần Cứng MAX_EFFECTIVE_EXPOSURE = 0.15)
* **File:** [`src/strategy/dynamic_leverage_policy.py`](../../src/strategy/dynamic_leverage_policy.py) **[NEW]**
* **Mục tiêu:** Xác định mức phân bổ vốn và hệ số đòn bẩy động, chặn cứng ở mức $15\%$ bankroll:
  ```python
  MAX_EFFECTIVE_EXPOSURE = 0.15  # Trần tuyệt đối kế thừa từ Sprint 47

  def compute_final_stake_fraction(
      base_kelly_fraction: float,
      leverage_multiplier: float,
      trading_stance: float = 1.0  # 0.0 nếu NO_TRADE
  ) -> float:
      raw_exposure = base_kelly_fraction * leverage_multiplier * trading_stance
      final_exposure = min(raw_exposure, MAX_EFFECTIVE_EXPOSURE)
      if raw_exposure > MAX_EFFECTIVE_EXPOSURE:
          logger.warning(
              f"[LEVERAGE CLIP] Exposure yêu cầu {raw_exposure:.1%} > trần an toàn "
              f"{MAX_EFFECTIVE_EXPOSURE:.1%}. Đã clip về mức trần."
          )
      return final_exposure
  ```
  * **Chế độ Đứng Ngoài Bảo Toàn Vốn (NO_TRADE):** $\text{Leverage} = 0.0\text{x}$ — Khi A_Allocator nhận định thị trường xấu, phân kỳ cao, $P < P_{\text{abs}}$, hoặc EV âm $\rightarrow$ Cắt $100\%$ lệnh.
  * **Chế độ Bình Thường (Normal / Balanced):** $\text{Leverage} = 1.0\text{x}$ — Duy trì khi thị trường chuẩn.
  * **Chế độ Tấn Công Bắn Tỉa (Sniper Overdrive):** $\text{Leverage} = 2.0\text{x} \to 3.0\text{x}$ — Kích hoạt khi có giao thoa Alpha cao (nhưng luôn bị chặn ở trần 15%).

#### Task 51.6: Regime-Conditioned Risk Gate
* **File:** [`src/strategy/dynamic_leverage_policy.py`](../../src/strategy/dynamic_leverage_policy.py)
* **Mục tiêu:** Liên kết với 16-D Market Regime Vectors và B3 Circuit Breaker để tự động chuyển sang chế độ `NO_TRADE` hoặc `Defensive 0.5x` khi thị trường rơi vào vùng nhiễu loạn phân phối.

---

### 🔹 EPIC 4: META-TRAINER WFO CPCV EVOLUTION (STAGE 2 LOCAL)

#### Task 51.7: A_Allocator V2 WFO Policy Trainer & compute_allocator_fitness
* **File:** [`src/strategy/trainers/trainer_a_allocator.py`](../../src/strategy/trainers/trainer_a_allocator.py) **[REFACTOR]**
* **Mục tiêu:** Viết lại toàn diện `trainer_a_allocator.py`:
  * Nạp dữ liệu từ `SwarmConsensusMatrix` (kèm tín hiệu M8).
  * Huấn luyện mô hình Policy Optimization bằng Optuna NSGA-II / Bayesian TPE trên CPCV 10 năm (121 Active + 4 Vault Blocks).
  * **Hàm mục tiêu chống triệt tiêu dấu âm:**
    ```python
    def compute_allocator_fitness(
        sharpe: float,
        true_roi: float,
        drawdown_penalty: float
    ) -> float:
        """Cấu trúc hàm mục tiêu KHÔNG THỂ hủy dấu giữa 2 số âm."""
        if sharpe < 0 or true_roi < 0:
            penalty = -(abs(min(sharpe, 0.0)) + abs(min(true_roi, 0.0)))
            return penalty * (1.0 - drawdown_penalty * 0.5)
        return sharpe * true_roi * (1.0 - drawdown_penalty)
    ```

#### Task 51.8: Two-Tier Soft-Gate Verification (Bootstrap Confidence Bound)
* **File:** [`src/strategy/trainers/trainer_a_allocator.py`](../../src/strategy/trainers/trainer_a_allocator.py)
* **Mục tiêu:** Tái sử dụng `compute_vault_confidence_bound()` đã xây dựng ở Sprint 49 để kiểm định Two-Tier Gate qua 1,000 Bootstrap Resamples, thay thế ngưỡng VND tĩnh.

---

### 🔹 EPIC 5: FULL-STACK INTEGRATION, LIVE INFERENCE & DASHBOARD

#### Task 51.9: Unified A_Allocator Facade & Archive v1_interim
* **File:** [`src/strategy/a_allocator.py`](../../src/strategy/a_allocator.py) **[REFACTOR]**
* **Mục tiêu:** 
  * Sao lưu an toàn bản cũ vào `src/strategy/archive/a_allocator_v1_interim_backup_20260823.py` (KHÔNG xóa).
  * Tạo Interface chuẩn duy nhất nhận dự báo từ các Base Models và trả về danh mục lệnh hoàn chỉnh cho cả 6 Targets kèm mức vốn và đòn bẩy chi tiết.

#### Task 51.10: Live Trading & Dedicated Telegram Swarm Commander Report
* **File:** [`src/scripts/run_live_trading.py`](../../src/scripts/run_live_trading.py), [`src/pipeline/allocation.py`](../../src/pipeline/allocation.py), [`src/notifications/telegram_notifier.py`](../../src/notifications/telegram_notifier.py)
* **Mục tiêu:** 
  * Tích hợp `A_Allocator 2.0` vào quy trình Phase 3 Inference hàng ngày lúc 17:30.
  * **Bắn riêng 1 bản tin Telegram chuyên biệt chuẩn Taxonomy 100% (MB, Match2, Top2, Top3, CB2, CB3, CB4)**:
    ```
    🏛️ [A_ALLOCATOR 2.0 — SWARM COMMANDER REPORT]
    📅 Date: YYYY-MM-DD | Region: MB
    📊 Market Regime: REGIME_NAME | Score: XX%
    ⚖️ Mode: SNIPER OVERDRIVE / BALANCED / NO_TRADE
    ═══════════════════════════════════════════════════════════════
    📈 MATCH2:
       • 89: 20 HĐ (460k) | [M2_CB2 ∩ M2_T2 + T3 Sniper] (P=0.612)
       • 54: 15 HĐ (345k) | [M1_CB1 ∩ M2_CB2] (P=0.584)
       • Base P95: 5 HĐ/item (115k) x [02, 17, 33, 49, 76]
       💰 Total Match2: X,XXX,000 ₫

    💎 TOP2:
       • 89: 40k | [Super Sniper: T3 ∩ T2_M1 ∩ T2_M2]
       • 54: 20k | [T3 ∩ CB2]
       • 02: 15k | [Top 1: M1_T3] (P=0.562)
       💰 Total Top2: XX,000 ₫

    ⚡ COMBO (CB2 / CB3 / CB4):
       • CB2 [89, 54]: 50k (EV: +1.84 | Ratio: 1:10)
       • CB3 [89, 54, 02]: 20k (EV: +2.15 | Ratio: 1:40)
       • CB4 [89, 54, 02, 17]: 10k (EV: +2.40 | Ratio: 1:100)
       💰 Total Combo: XX,000 ₫
    ═══════════════════════════════════════════════════════════════
    💵 TOTAL CAPITAL: X,XXX,000 ₫
    🛡️ Risk Guard: Safe (MaxDD: X.X%)
    ```

#### Task 51.11: React Dashboard Allocator Widget
* **File:** [`src/frontend_app/src/components/AllocatorWidget.jsx`](../../src/frontend_app/src/components/AllocatorWidget.jsx) **[NEW/UPDATE]**
* **Mục tiêu:** Hiển thị trực quan Ma trận đồng thuận Swarm, tỷ lệ đòn bẩy hiện tại, phân bổ 6 Targets, và biểu đồ tăng trưởng vốn True ROI.

#### Task 51.12: Quality Gate & Full Verification Suite
* **File:** `tests/unit/test_a_allocator_v2.py`, `tests/unit/test_combinatorial_engine.py`, `tests/unit/test_dynamic_leverage.py`
* **Mục tiêu:** Chạy đầy đủ bộ 6-Layer QA Pro Quality Gate: 100% tests pass, 0% leakage, 0 taxonomy violation, và Frontend build exit code 0.

---

## ⏱️ 5. TIẾN ĐỘ THỰC THI (SPRINT TIMELINE & SEQUENCE)

```
┌───────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ GIAI ĐOẠN                 │ NỘI DUNG THỰC THI CHÍNH                                                │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Bước 0: Pre-Verify        │ Chạy Task 51.0 (verify_payout_config & verify_h3_h4_validity)          │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Ngày 1: Core Tensor       │ Hoàn tất Task 51.1 & 51.2 (Swarm Harvester + M8 & 100-D Tensor)        │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Ngày 2: Combinatorial     │ Hoàn tất Task 51.3 & 51.4 (Synergy Miner & Multi-Target Solver 6 Targs)│
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Ngày 3: Leverage & Policy │ Hoàn tất Task 51.5 & 51.6 (Dynamic Leverage Policy trần 15% & Risk Gate│
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Ngày 4: WFO Retrain       │ Hoàn tất Task 51.7 & 51.8 (compute_allocator_fitness & Bootstrap Gate) │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Ngày 5: Integration & UI  │ Hoàn tất Task 51.9, 51.10, 51.11 & 51.12 (Live Trading, React UI, QA) │
└───────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## ✅ 6. ĐIỀU KIỆN HOÀN THÀNH (DEFINITION OF DONE - DoD CHUẨN HỘI ĐỒNG)

1. [ ] **Hàm Mục Tiêu Không Hủy Dấu:** `compute_allocator_fitness()` được tích hợp và vượt qua bài test `test_fitness_never_rewards_double_negative()`.
2. [ ] **M8 Consensus tích hợp rõ ràng:** M8 Consensus Stacking score được nạp làm input chính thức trong `SwarmGeneticHarvester`.
3. [ ] **Trần Exposure Cứng:** `MAX_EFFECTIVE_EXPOSURE = 0.15` được bảo đảm tuyệt đối trong `compute_final_stake_fraction()`, có log cảnh báo khi bị clip.
4. [ ] **Mục Tiêu Tương Đối Có Kiểm Định:** Đạt mức tăng trưởng vượt trội so với A_Allocator v1 trên 10-Year CPCV và vượt qua bài kiểm tra tử huyệt 120d The Vault Holdout độc lập.
5. [ ] **Bootstrap Confidence Bound:** Two-Tier Soft-Gate sử dụng `compute_vault_confidence_bound()`, không dùng ngưỡng VND cố định.
6. [ ] **An Toàn Mã Nguồn:** `a_allocator.py` v1_interim được sao lưu vào thư mục `src/strategy/archive/` có timestamp, không bị xóa mù quáng.
7. [ ] **Xác Nhận Payout:** `verify_payout_config()` chạy PASS 100% cho toàn bộ các luồng (Top2 ~70x, CB2 10x, CB3 40x, Match2 23/80).
8. [ ] **6-Target Autonomous Execution:** Tự động sinh lệnh và phân bổ vốn tối ưu cho cả 6 Targets (`Top2`, `Top3`, `Match2`, `CB2`, `CB3`, `CB4`).
9. [ ] **Dedicated Telegram Report:** Bắn riêng 1 bản tin Swarm Commander Report lúc 17:30 chuẩn Taxonomy 100%.
10. [ ] **QA Pro 6-Layer Gate & Brain Sync:** 100% Unit tests pass, 0 taxonomy violation, đồng bộ hoàn tất vào `.brain`.
