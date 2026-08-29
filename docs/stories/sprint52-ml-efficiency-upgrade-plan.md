# 🚀 SPRINT 52: ML EFFICIENCY & LIVING INTELLIGENCE REGIME ENGINE
**Sprint Master Blueprint — Kiến Trúc Nâng Cấp Toàn Diện Năng Lực Học Máy (v3.0)**

---

## 📌 METADATA
- **Sprint Name:** Sprint 52 — ML Efficiency & Living Intelligence Regime Engine
- **Target Systems:** `src/pipeline/model_inference.py`, `src/pipeline/v5_nodes.py`, `src/pipeline/v5_graph_runner.py`, `src/pipeline/regime_sentinel.py` *(NEW)*, `src/strategy/swarm_consensus_matrix.py`, `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/a_allocator.py`
- **Authors:** ABI ML Council, Lead Quant AI Architect, Chief Risk Officer, Data Science Team
- **Version:** v3.0 (Updated with Daily Trade Pipeline Changes + Non-Disruptive Migration Strategy)
- **Status:** `PLANNING_APPROVED`
- **Created Date:** 2026-08-23 | **Updated:** 2026-08-24
- **Related Documents:**
  - [`docs/architecture/living-intelligence-regime-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/living-intelligence-regime-architecture.md)
  - [`docs/architecture/daily-regime-sentinel-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/daily-regime-sentinel-sop.md)
- **Primary Goals:**
  1. Cách ly 11 Champion âm vốn khỏi luồng trade live hàng ngày — **không xóa scripts huấn luyện Match3**.
  2. **Không retrain lại toàn bộ Champions** — Thêm tầng Vector Amplifier và Regime Reader lên trên Champions hiện tại (Non-Disruptive Inference-Time Enhancement).
  3. Xây dựng **Daily Regime Sentinel Agent** — tự động phân tích Market Shift / Regime Drift sau kết quả 18:35 mỗi ngày, cung cấp file `regime_state.json` cho pipeline ngày T+1.
  4. Chèn thêm **2 nodes mới** vào V5 Agentic Graph (`RegimeReadNode` + `VectorAmplifyNode`) mà **không viết lại** `FetchDataNode`, `ValidateDataNode`, `StoreResultNode`.
  5. Xây dựng nền tảng ML không rò rỉ (Purged Embargo 30d Vault, In-Fold Transformations) cho lần retrain tiếp theo.

---

## 🎯 1. BỐI CẢNH & TƯ DUY CHIẾN LƯỢC MỚI (v2.0)

### Từ "Học Máy Tĩnh" → "Trí Tuệ Sống Thích Ứng Hàng Ngày"

Vấn đề gốc rễ của hệ thống hiện tại là **mô hình học một lần rồi đóng băng** — trong khi thị trường thay đổi liên tục từng ngày. Sprint 52 giải quyết bằng 2 đột phá kiến trúc:

```
  KIẾN TRÚC CỮ (Tĩnh, Đóng Băng)           KIẾN TRÚC MỚI (Sống, Thích Ứng)
  
  [Train 1 lần] → [Gene Cứng Nhắc]         [Train + Retrain Rolling 30d]
       │                                          │
       ▼                                          ▼
  [Champion inference]                   [Daily Regime Sentinel]
  Không biết hôm nay                            │
  thị trường ra sao!                            ▼
                                    [Đọc kết quả → Tính Tensor hôm nay
                                     → Phát hiện Shift → Ghi regime_state.json]
                                                 │
                                                 ▼
                                    [Champions + A_Allocator đọc
                                     regime_state.json → Ra quyết định
                                     trade thích ứng với ngày mai]
```

---

## 🏗️ 2. KIẾN TRÚC 7 EPICS CỦA SPRINT 52 (v2.0)

### 2.1 TỔNG QUAN SƠ ĐỒ LUỒNG DỮ LIỆU

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────────┐
│  LUỒNG 1: TRAIN-TIME (OFFLINE — Không rò rỉ dữ liệu)                                                  │
│                                                                                                      │
│  raw_data (2016→T-30) → Purged WFO Splits → In-Fold Transforms → Time-Decay Weights →                │
│  → XGBoost/LGB Gene → Champion + Vector Gene → models_champion/*.json                               │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────────────────────────────────────┐
│  LUỒNG 2: DAILY INFERENCE (ONLINE — Sau kết quả 18:35 hàng ngày)                                     │
│                                                                                                      │
│  Kết quả ngày T                                                                                      │
│       │                                                                                              │
│       ▼                                                                                              │
│  [REGIME SENTINEL AGENT]                                                                             │
│   • Tính Swarm Tensor M(t) ∈ ℝ^(100×33) từ kết quả ngày T                                          │
│   • Tính Shannon Entropy H(P_t) của phân phối 100 số                                                │
│   • So sánh M(t) vs M(t-7), M(t-30) bằng Cosine Distance                                           │
│   • Chạy ADWIN Drift Test → Phát hiện Concept Drift                                                 │
│   • Cập nhật 14-Day Bayesian Expert Weights                                                         │
│   • Ghi → cache/regime_state_YYYYMMDD.json                                                          │
│       │                                                                                              │
│       ▼                                                                                              │
│  [A_ALLOCATOR 2.0 + CHAMPIONS] đọc regime_state_YYYYMMDD.json                                       │
│   • Điều chỉnh TradingMode: NO_TRADE / DEFENSIVE / BALANCED / SNIPER_OVERDRIVE                     │
│   • Điều chỉnh threshold_pct: Cao hơn nếu thị trường nhiễu, thấp hơn nếu trend rõ                 │
│   • Điều chỉnh Expert Weights: Ưu tiên model có phong độ tốt 14 ngày gần nhất                      │
│   → Phát tín hiệu + Phân bổ vốn thông minh cho ngày T+1                                            │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 📋 3. CHI TIẾT 7 EPICS & 14 TASKS

---

### 🛡️ EPIC 1: CHAMPION QUARANTINE GATEKEEPER (Cách Ly Champion Âm Vốn)
> **Mục tiêu khẩn cấp**: Ngừng tất cả tín hiệu từ 11 Champion thua lỗ — **hiệu lực ngay lập tức**.

**Task 52.1** — Nâng cấp `SwarmGeneticHarvester` với bộ lọc `active_only`
- **File:** [`src/strategy/swarm_consensus_matrix.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py)
- **Thay đổi:** Thêm tham số `active_only: bool = True`, `min_pnl: float = 0.0`.
- **Quy tắc:** Champion có `oos_pnl <= 0` → Gán `weight = 0.0`, đánh dấu `status = "QUARANTINED"`.
- **Không thay đổi gì khác** trong code scripts huấn luyện Match3.
- **AC:** 0 tín hiệu Match3 âm vốn xuất hiện trong bản tin Telegram khi `active_only=True`.

**Task 52.2** — Đồng bộ Facade A_Allocator đọc Active-Only Champions
- **File:** [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py)
- **AC:** `total_active_champions` được in trong log; không xuất hiện ID của 11 Champion âm vốn.

---

### 🧱 EPIC 2: ANTI-LEAKAGE DATA ENGINE (Nền Tảng Học Máy Không Rò Rỉ)
> **Mục tiêu**: Zero Data Leakage trong mọi quá trình huấn luyện mô hình.

**Task 52.3** — Purged Embargo Buffer 5 ngày & The Fresh Vault **30 Ngày** (Updated từ 60d)
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Thiết kế:**
  ```
  Timeline: [──────── TRAIN (2016 → T-35) ──────────] [─5d EMBARGO─] [── VAULT 30d ──]
  ```
  - `EMBARGO = 5 ngày` (khử tự tương quan Lags/Gan).
  - `VAULT = 30 ngày` gần nhất (↓ từ 60d để tối đa hóa dữ liệu train năm 2026).
- **AC:** Unit test xác nhận 0 mẫu từ vùng embargo hoặc vault bị đưa vào tập train.

**Task 52.4** — In-Fold Transformations & Exponential Time-Decay Weights ($w_t = e^{\lambda t}$)
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Toán học:**
  $$w_t = e^{0.0005 \times (t - T_{\max})} \qquad \Rightarrow \quad \text{mẫu 2026 có trọng số } \times 2.5 \text{ so với 2020}$$
- **Bộ nắn chỉnh** $B_2\_Calibrator$, Scaler, Encoder chỉ được `fit()` trên In-Fold Train Data.
- **AC:** Không gọi bất kỳ `fit()` nào trên Validation/Test data.

---

### 🧬 EPIC 3: VECTOR GENE INTEGRATION — ĐƯA MA TRẬN VÀO GEN QUYẾT ĐỊNH
> **Đột phá mới**: Mỗi mô hình XGBoost/LGB không chỉ học từ dữ liệu lịch sử thống kê mà còn được **"thấy" bức ảnh vector không gian của ngày hôm đó** trước khi ra quyết định.

**Task 52.5** — Xây dựng `VectorGeneEncoder`: Tích hợp Tensor vào Feature Space khi Train
- **File:** `src/strategy/vector_gene_encoder.py` *(NEW)*
- **Thiết kế:**
  ```python
  # Với mỗi mẫu train (ngày t, số candidate s):
  # Feature vector = [stat_features(28 dims)] + [pca_vector(5 dims)] + [cosine_rank(1)]
  #
  # pca_vector: 5 Principal Components từ M(t)[s, :] — chiếu con số s vào không gian
  #             đồng thuận bầy đàn của ngày t
  # cosine_rank: Xếp hạng Cosine Similarity của s so với trung tâm Alpha Cluster
  ```
  - Áp dụng **PCA 5 chiều** từ Ma trận $M(t) \in \mathbb{R}^{100 \times 33}$ → Tạo vector contextual 5-D cho từng con số trong ngày.
  - Ghép thêm `cosine_rank` (thứ hạng tương quan hình học trong không gian) → Tổng Feature = $28 + 5 + 1 = 34$ chiều.
- **Tác động:** Mô hình ML biết "hôm nay con số 47 đang nằm ở đâu trong không gian bầy đàn tư duy của 90 Chuyên gia AI" → Ra quyết định đúng hơn, ngay cả khi lịch sử thống kê chưa từng thấy tình huống này.
- **AC:** Unit test so sánh accuracy của model `without_vector` vs `with_vector` trên Holdout 30d → Model với vector phải có Lift $\ge 5\%$.

**Task 52.6** — `CosineSimilarityPortfolioSolver`: Ghép số CB2/CB3/CB4 bằng Không Gian Vector
- **File:** [`src/strategy/combinatorial_portfolio_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py)
- **Thiết kế:**
  ```
  Thuật toán cũ: Duyệt tổ hợp C(N,2), C(N,3) → Hàng nghìn cặp rác
  Thuật toán mới:
    1. Lấy Top-K số từ Swarm Matrix
    2. Tính ma trận Cosine Similarity S(i,j) = v_i · v_j / (||v_i|| ||v_j||)
    3. Chỉ ghép các cặp (i,j) có S(i,j) > 0.85 → "Cùng hệ tư duy, xác suất đồng xuất hiện cao"
    4. Kiểm tra EV > 0 → Phát lệnh CB2/CB3/CB4
  ```
- **Tác động:** Giảm $80\%$ số vé Combo rác, chỉ Allocate vào các cặp số thực sự có Alpha Vector.
- **AC:** `solve_combo()` sử dụng Cosine gate trước khi xét EV; unit test xác nhận số vé giảm và precision tăng.

---

### 🌡️ EPIC 4: DAILY REGIME SENTINEL AGENT — BỘ CẢM BIẾN THỊ TRƯỜNG SỐNG
> **Đây là tính năng chiến lược nhất của Sprint 52.** Hệ thống tự học từ chính mình mỗi ngày, không cần retrain mô hình, nhưng vẫn thích ứng được với Market Shifts tức thì.

**Kiến trúc hoạt động hàng ngày (sau kết quả 18:35):**

```
  18:35: XSMB KQ ngày T được nạp vào DB
      │
      ▼ (Pipeline tự động chạy sau 5 phút)
  [REGIME SENTINEL AGENT — src/pipeline/regime_sentinel.py]
      │
      ├── BƯỚC 1: Tính Swarm Tensor M(t) từ kết quả ngày T
      │       SwarmConsensusMatrix.build_matrix(date=T)
      │
      ├── BƯỚC 2: Đo Entropy Thị Trường
      │       H(t) = -∑ p_i * log₂(p_i)  [p_i = xác suất xuất hiện số i trong 30 ngày]
      │       • H > 6.40 → NOISE_REGIME (Thị trường hỗn loạn, ngẫu nhiên cao)
      │       • 5.80 < H ≤ 6.40 → NORMAL_REGIME (Trung tính)
      │       • H ≤ 5.80 → CLUSTERING_REGIME (Sóng tụ, AI đọc được quy luật)
      │
      ├── BƯỚC 3: Phát hiện Concept Drift bằng ADWIN Test
      │       drift_score = CosineDist(M(t), M(t-7)) - CosineDist(M(t-7), M(t-30))
      │       • drift_score > 0.15 → MARKET_SHIFTED: Cảnh báo chế độ mới xuất hiện
      │
      ├── BƯỚC 4: Cập nhật 14-Day Bayesian Expert Weights
      │       W_m(t) = W_m(t-1) * exp(η * PnL_m(t))  [η = 0.001]
      │       Normalize: ∑ W_m = 1.0
      │
      └── BƯỚC 5: Ghi Regime State
              → cache/regime_state_YYYYMMDD.json
              {
                "date": "2026-08-24",
                "entropy_score": 6.12,
                "regime_label": "NORMAL_REGIME",
                "drift_score": 0.08,
                "drift_detected": false,
                "recommended_mode": "BALANCED",
                "expert_weights": {"m1": 0.35, "m2": 0.28, "m3": 0.22, "m8": 0.15},
                "pca_cluster_leaders": [23, 47, 61, 85],
                "cosine_top_pairs_cb2": [[23,47], [61,85]],
                "alpha_synergy_top3": [23, 47, 61]
              }
```

**Task 52.7** — Xây dựng `RegimeSentinelAgent` — Bộ Cảm Biến Thị Trường Sống
- **File:** `src/pipeline/regime_sentinel.py` *(NEW)*
- **Các hàm chính:**
  - `compute_entropy(date)` → Shannon Entropy của phân phối 30 ngày
  - `detect_concept_drift(date)` → ADWIN Cosine Distance Test
  - `update_bayesian_weights(date)` → Cập nhật 14-Day Expert Weights
  - `generate_regime_state(date)` → Tạo file `regime_state_YYYYMMDD.json`
- **AC:** Tự động chạy sau 18:40 mỗi ngày; file `regime_state` được tạo trong $< 30$ giây.

**Task 52.8** — Tích hợp Regime State vào A_Allocator 2.0: Đọc + Ra Quyết Định Thích Ứng
- **File:** [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py)
- **Thay đổi:**
  - Trước khi phát tín hiệu: đọc `cache/regime_state_{date}.json`
  - Ánh xạ `regime_label` → `TradingMode`:
    ```
    NOISE_REGIME (H > 6.40)      → NO_TRADE hoặc DEFENSIVE
    NORMAL_REGIME                → BALANCED
    CLUSTERING_REGIME (H ≤ 5.80) → SNIPER_OVERDRIVE
    MARKET_SHIFTED = True        → Giảm size 50%, tăng threshold_pct +5
    ```
  - Nạp `expert_weights` từ Regime State thay thế trọng số cố định
  - Dùng `pca_cluster_leaders` và `cosine_top_pairs_cb2` làm danh sách ưu tiên
- **AC:** Bản tin Telegram chứa dòng `[REGIME: NORMAL_REGIME H=6.12 Drift=No Mode=BALANCED]`.

---

### 🧪 EPIC 5: ROBUST FITNESS & WARM-START RETRAIN
> **Mục tiêu**: Hàm mục tiêu phạt nặng sụt giảm, cơ chế huấn luyện tăng tốc.

**Task 52.9** — Nâng cấp `compute_allocator_fitness()` với Drawdown + Lose Streak Penalty
- **File:** [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py)
- **Toán học:**
  $$\text{Fitness} = \text{Sharpe}_{\text{CPCV}} \times \sqrt{\max(0, \text{ROI})} \times (1 - \text{DD\_Penalty}) - 2.0 \times \frac{\text{MaxLoseStreak}}{30}$$
- **AC:** Khi MaxLoseStreak $> 15$ ngày → Fitness tự động âm sâu → Optuna loại bỏ ngay.

**Task 52.10** — Warm-Start Rolling Retrain (Kế thừa trọng số từ Champion cũ)
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Tác động:** Giảm $70\%$ thời gian huấn luyện nhờ không bắt đầu từ cây trống.
- **AC:** Thời gian retrain 1 luồng $< 45$ phút (so với 3+ giờ Cold-Start).

---

### 📊 EPIC 6: SANDBOX BACKTEST — ĐO LƯỜNG HIỆU QUẢ CẢI TIẾN
> **Mục tiêu**: Chứng minh bằng số liệu rõ ràng rằng kiến trúc mới vượt trội kiến trúc cũ.

**Task 52.11** — Sandbox Backtest: Kịch bản A (Cũ) vs Kịch bản B (Có Regime Sentinel)
- **File:** `tests/unit/test_regime_sentinel_backtest.py` *(NEW)*
- **Thử nghiệm:**
  - **Kịch bản A**: Hệ thống cũ (11 Champion âm vốn + Không có Regime Filter).
  - **Kịch bản B**: Hệ thống mới (Active-Only + Regime Sentinel + Vector Gene).
- **AC:** Kịch bản B giảm $\ge 90\%$ mức lỗ tích lũy $-85.7\text{M}$ trong 60 ngày qua.

**Task 52.12** — Sandbox: So Sánh Độ Chính Xác Combo CB2/CB3 Trước vs Sau Vector Cosine
- **File:** `tests/unit/test_vector_cosine_portfolio.py` *(NEW)*
- **AC:** Số vé CB2/CB3 giảm $\ge 60\%$; Hit Rate trên 30d Holdout tăng $\ge 10\%$.

---

### 🏆 EPIC 7: QA PRO CERTIFICATION & PHÁT HÀNH
**Task 52.13** — 6-Layer QA Pro Full Gate (Taxonomy + Tests + Build)
- **AC:** Toàn bộ $\ge 40$ unit tests Green, Taxonomy Shield 100% sạch, Vite build $0$ lỗi.

**Task 52.14** — Mental Merge & `.brain` Sync lên v2.13.0
- **AC:** Brain cập nhật đầy đủ các module mới, phase = `sprint-52-completed`.

---

## 🧮 4. MA TRẬN THAY ĐỔI KỸ THUẬT THEO 3 LUỒNG

| LUỒNG | KHI TRAIN (OFFLINE) | KHI PHÁN ĐOÁN (DAILY INFERENCE) | TẦM ẢNH HƯỞNG |
| :--- | :--- | :--- | :--- |
| **Champion Lifecycle** | Giữ nguyên code train | Gatekeeper lọc OOS\_PnL > 0 trong `load_best_model()` | 🔴 **Ngăn $-82.3\text{M}$ lỗ ngay** |
| **Anti-Leakage** | Purged Embargo 5d + Vault 30d | N/A | 🟡 Nền tảng train sạch |
| **Vector Gene** | PCA(5D) + Cosine\_Rank tích hợp vào Feature (cho lần retrain sau) | `VectorAmplifyNode` đọc M(t) khuếch đại score real-time | 🟡 Tăng accuracy $\ge 5\%$ |
| **Regime Sentinel** | N/A | Chạy sau 18:35 → Cập nhật daily regime | 🔴 **Phát hiện Shift ngay ngày đó** |
| **Bayesian Weights** | N/A | 14-Day rolling update mỗi ngày | 🟠 Ưu tiên Expert đang hot |
| **Fitness Penalty** | Drawdown + LoseStreak trong Optuna | N/A | 🟡 Tránh Gene kém bền |
| **Warm-Start** | Kế thừa trọng số cũ → Tăng tốc $2.5\text{x}$ | N/A | 🟢 Tiết kiệm GPU/CPU |

---

## 📐 5. CHUỖI THỰC THI CHUẨN (EXECUTION SEQUENCE)

```
/implement --auto ep1   (Champion Quarantine — Hiệu lực ngay)
/implement --auto ep2   (Anti-Leakage Engine)
/implement --auto ep3   (Vector Gene Integration)
/implement --auto ep4   (Daily Regime Sentinel Agent)
/implement --auto ep5   (Robust Fitness & Warm-Start)
/implement --auto ep6   (Sandbox Backtest)
/implement --auto ep7   (QA Pro & Release)
```

---

## 🏁 6. ĐỊNH NGHĨA HOÀN THÀNH (DoD)

1. ✅ **Quarantine hoạt động**: 11 Champion âm vốn bị khóa $100\%$, bản tin Telegram không có tín hiệu Match3 thua lỗ.
2. ✅ **Zero Data Leakage**: Embargo 5d + Vault 30d được xác thực bằng unit tests.
3. ✅ **Vector Gene Live**: `VectorAmplifyNode` khuếch đại score theo Cosine Affinity từ M(t) ngày hiện tại.
4. ✅ **Regime Sentinel chạy tự động**: `regime_state_YYYYMMDD.json` được sinh ra sau 18:40 mỗi ngày.
5. ✅ **A_Allocator đọc Regime**: TradingMode và Expert Weights thay đổi động theo entropy và drift score.
6. ✅ **Sandbox chứng minh**: Kịch bản B giảm $\ge 90\%$ lỗ so với Kịch bản A.
7. ✅ **QA Pro 6-Layer**: $\ge 40$ tests Green, Taxonomy 100% sạch, Vite Build OK.
8. ✅ **Brain Sync v2.13.0**: Đồng bộ hóa đầy đủ bộ nhớ hệ thống.

---

## 🔧 7. THAY ĐỔI CHI TIẾT PIPELINE TẠO SỐ TRADE HÀNG NGÀY (V5 GRAPH)

> **Nguyên tắc bất biến**: Không viết lại pipeline — chỉ chèn thêm 2 nodes mới, sửa tối thiểu trong `load_best_model()` và `v5_graph_runner.py`.

### 7.1 Sơ đồ V5 Graph trước và sau thay đổi

```
PIPELINE CŨ (Hiện tại):                    PIPELINE MỚI (Sprint 52):

  [FetchDataNode]                             [FetchDataNode]
        │                                           │
  [ValidateDataNode]                         [ValidateDataNode]
        │                                           │
  [InferenceNode]               ══► 🆕    [RegimeReadNode]        ← Node 0 MỚI
   • load_best_model()                             │ Đọc regime_state_YYYYMMDD.json
     Glob tất cả champions                         │ Nạp: regime_label, expert_weights,
     → Không lọc âm vốn!                          │ pca_cluster_leaders, cosine_top_pairs
                                                   │
  [StoreResultNode]              ══► 🆕    [InferenceNode]         ← Thêm 15 dòng lọc
        │                                  • load_best_model() + kiểm tra _threshold.json
  [AlertNode]                               oos_pnl > 0 trước khi load model
                                            • XGBoost.predict() → raw_scores{00..99}
                                                   │
                                        🆕 [VectorAmplifyNode]    ← Node 4 MỚI
                                            • Đọc regime M(t) từ InferenceState
                                            • score_final[s] = raw[s] × blend_factor[s]
                                            • NOISE: ×0.5 | NORMAL: ×1.0 | CLUSTER: ×1.3
                                                   │
                                           [StoreResultNode]      ← Giữ nguyên
                                                   │
                                           [AlertNode]            ← Giữ nguyên
```

### 7.2 Bảng chi tiết từng file cần sửa

| File | Loại Thay Đổi | Nội Dung Sửa | Số Dòng |
| :--- | :---: | :--- | :---: |
| [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) | ✏️ Sửa nhỏ | Hàm `load_best_model()`: Đọc `_threshold.json`, kiểm tra `oos_pnl > 0`, bỏ qua Champion âm vốn | ~15 dòng |
| [`src/pipeline/v5_nodes.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/v5_nodes.py) | ➕ Thêm mới | Thêm 2 class: `RegimeReadNode` (Node 0) và `VectorAmplifyNode` (Node 4) | ~80 dòng |
| [`src/pipeline/v5_graph_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/v5_graph_runner.py) | ✏️ Sửa nhỏ | Đăng ký 2 nodes mới vào Graph; bỏ `m1_match3` khỏi `streams[]` mặc định | ~10 dòng |
| `src/pipeline/regime_sentinel.py` | 🆕 File mới | `RegimeSentinelAgent` với đầy đủ 5 bước (Tensor → Entropy → Drift → Bayes → JSON) | ~200 dòng |
| [`src/pipeline/notifications.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/notifications.py) | ✏️ Sửa nhỏ | Thêm dòng Regime Status vào bản tin Telegram: `[REGIME: X H=Y Drift=Z Mode=W]` | ~5 dòng |
| [`src/strategy/swarm_consensus_matrix.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py) | ✏️ Sửa nhỏ | Thêm `active_only=True` filter trong `harvest_all_genes()` | ~20 dòng |
| [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py) | ✏️ Sửa nhỏ | Đọc `regime_state.json` trước khi khởi tạo, ánh xạ `regime_label → TradingMode` | ~30 dòng |

**Tổng cộng: 2 files mới + 5 files sửa nhỏ. Không đụng vào** `FetchDataNode`, `ValidateDataNode`, `StoreResultNode`, `db_persistence.py`, `feature_building.py`.

### 7.3 Chu trình hoạt động hàng ngày hoàn chỉnh

```
═══════════════════════════════════════════════════════════════
  18:35 — KẾT QUẢ XSMB NGÀY T ĐƯỢC CÔNG BỐ
═══════════════════════════════════════════════════════════════
  18:40 — [regime_sentinel.py] tự động chạy:
     BƯỚC 1: Tính Swarm Tensor M(t) ∈ ℝ^(100×33) từ KQ ngày T
     BƯỚC 2: H(t) = -∑pᵢ·log₂(pᵢ) → NOISE / NORMAL / CLUSTERING
     BƯỚC 3: drift_score = CosineDist(M(t), M(t-7)) - CosineDist(M(t-7), M(t-30))
     BƯỚC 4: Wₘ(t) = Wₘ(t-1) × exp(η × PnLₘ(t)) → normalize
     BƯỚC 5: Ghi → cache/regime_state_20260824.json
              {entropy, regime_label, drift_detected, recommended_mode,
               expert_weights, pca_cluster_leaders, cosine_top_pairs_cb2}

═══════════════════════════════════════════════════════════════
  19:00 — V5 PIPELINE TẠO SỐ TRADE NGÀY T+1 KHỞI ĐỘNG
═══════════════════════════════════════════════════════════════
  Node 0 [RegimeReadNode]:
    → Đọc cache/regime_state_20260824.json
    → Gắn vào InferenceState (các node sau dùng)

  Node 1 [FetchDataNode]: GIỮ NGUYÊN

  Node 2 [ValidateDataNode]: GIỮ NGUYÊN

  Node 3 [InferenceNode] (thêm 15 dòng):
    → load_best_model(prefix):
        + Kiểm tra _threshold.json → oos_pnl > 0 → PASS
        + oos_pnl ≤ 0 → SKIP Champion này, log QUARANTINED
    → XGBoost.predict(features_28D) → raw_scores{00..99}

  Node 4 [VectorAmplifyNode] (MỚI):
    → cosine_affinity[s] = M(t)[s, :] · alpha_centroid / (‖·‖ × ‖·‖)
    → blend: score_final[s] = raw[s] × (0.7 + 0.3 × cosine[s])
    → NOISE_REGIME: score_final[s] ×= 0.5 (thu nhỏ size trade)
    → CLUSTERING_REGIME: score_final[s] ×= 1.3 (phóng to size trade)
    → MARKET_SHIFTED: tăng p_abs threshold +5 (thận trọng hơn)

  Node 5 [StoreResultNode]: GIỮ NGUYÊN
  Node 6 [AlertNode / A_Allocator]: THÊM dòng [REGIME: ...] vào Telegram
```

---

## 🧩 8. CHIẾN LƯỢC MIGRATION KHÔNG GÁ ĐOẠN (NON-DISRUPTIVE)

### Câu hỏi: Có cần retrain lại tất cả Champions không?

**Câu trả lời: KHÔNG cần retrain ngay** — Sprint 52 dùng kiến trúc 2 tầng:

```
TẦNG 1 (Champions hiện tại — KHÔNG SỬA):
  XGBoost/LGB models được train với 28 features cũ
  → Vẫn hoạt động bình thường, output raw_scores{00..99}

TẦNG 2 (Vector Amplifier — THÊM MỚI ở Inference-Time):
  raw_scores → VectorAmplifyNode → score_final
  Không cần model biết về vector khi train
  Vector intelligence được inject sau khi model đã predict!

TƯƠNG LAI (Khi có lịch GPU — không gấp):
  Retrain tự nhiên dần dần với 34-dim feature space (28 + 5 PCA + 1 Cosine)
  Champions mới sẽ baked-in vector context từ lúc training
  → Hệ thống tự nâng cấp dần qua từng vòng Optuna, không cần can thiệp thủ công
```

### Lộ trình 3 giai đoạn không gây gián đoạn:

| Giai Đoạn | Thời Gian | Việc Cần Làm | Retrain? |
| :---: | :--- | :--- | :---: |
| **Giai Đoạn 1** (Sprint 52) | Ngay bây giờ | Champion Quarantine + Regime Sentinel + VectorAmplifier | ❌ Không |
| **Giai Đoạn 2** (Khi có GPU) | Theo lịch | Retrain Top2, CB2 với 34-dim feature mới | 🔄 Tùy chọn |
| **Giai Đoạn 3** (Tự nhiên) | Dần dần | Mỗi Champion mới tự có Vector Gene baked-in | ✅ Tự động |
