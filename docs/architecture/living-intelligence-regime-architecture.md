# 🏛️ LIVING INTELLIGENCE REGIME ARCHITECTURE (v2.13.0)
**Kiến Trúc Trí Tuệ Sống Thích Ứng Chế Độ Thị Trường & V5 Agentic Pipeline 7 Nodes**

---

## 📌 METADATA
- **Document Title:** Living Intelligence Regime Architecture & 7-Node Agentic Pipeline
- **System Version:** `v2.13.0` (Sprint 52 Release)
- **Target Modules:**
  - [`src/pipeline/regime_sentinel.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/regime_sentinel.py)
  - [`src/strategy/vector_gene_encoder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vector_gene_encoder.py)
  - [`src/strategy/swarm_consensus_matrix.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py)
  - [`src/pipeline/v5_nodes.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/v5_nodes.py)
  - [`src/pipeline/v5_graph_runner.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/v5_graph_runner.py)
  - [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py)
- **Author:** ABI Quantitative Council & Senior Quant AI Architect
- **Status:** `ACTIVE — PRODUCTION CERTIFIED`
- **Created Date:** 2026-08-24

---

## 🎯 1. TỔNG QUAN KIẾN TRÚC (EXECUTIVE SUMMARY)

Kiến trúc **Living Intelligence Regime Engine** chuyển đổi hệ thống dự báo từ mô hình "Học máy tĩnh — Đóng băng sau khi huấn luyện" sang mô hình "Trí tuệ sống thích ứng liên tục với nhịp đập thị trường hàng ngày".

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                LIVING INTELLIGENCE ENGINE DUAL LOOP                                    │
└────────────────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                                 │
       ┌─────────────────────────────────────────┴─────────────────────────────────────────┐
       ▼                                                                                   ▼
┌──────────────────────────────────────────────────┐                ┌──────────────────────────────────────────────────┐
│             OFFLINE / RETRAIN LOOP               │                │             DAILY INFERENCE LOOP                 │
│         (Huấn Luyện Sạch Zero-Leakage)           │                │         (Tác Chiến Thích Ứng Hàng Ngày)          │
├──────────────────────────────────────────────────┤                ├──────────────────────────────────────────────────┤
│ • CPCV Block Splitter: Vault 30d, Embargo 5d     │                │ • 18:35: Tiếp nhận kết quả XSMB                  │
│ • In-Fold Transformations & Encoders             │                │ • 18:40: Regime Sentinel Agent chạy tự động      │
│ • Exponential Time-Decay Weights w_t = e^(λt)    │                │ • Tính Swarm Tensor M(t) ∈ ℝ^(100×33)            │
│ • Drawdown & Streak Penalized Fitness Metric     │                │ • Shannon Entropy H(t) & Cosine Drift Detection │
│ • Quarantine Gate: 100% Khóa model âm vốn        │                │ • 19:00: V5 Graph 7 Nodes tạo số tác chiến      │
│ • Output: models_champion/*.json                 │                │ • Output: Bản tin Telegram & SignalDB            │
└──────────────────────────────────────────────────┘                └──────────────────────────────────────────────────┘
```

---

## 🔬 2. BA TRỤ CỘT ĐỘT PHÁ CỦA SPRINT 52

### 2.1 TRỤ CỘT 1: QUARANTINE GATEKEEPER (CÁCH LY RỦI RO ÂM VỐN)
* **Vấn đề cũ:** Các Champion cũ của Match3 (lỗ $-118\text{k}$) và Match2 âm vốn tiếp tục được tải và phát lệnh tự động mỗi ngày, gây bào mòn vốn $-85.7\text{M}$ trong 60 ngày qua.
* **Giải pháp:**
  - Nâng cấp [`SwarmGeneticHarvester`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py) với `active_only=True`, `min_pnl=0.0`. Gán nhãn `QUARANTINED` và trọng số `weight = 0.0` cho toàn bộ model thua lỗ.
  - Nâng cấp `load_best_model(prefix, min_pnl=0.0)` trong [`model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) để chặn tải Booster nếu PnL $\le 0$.
  - **Bảo tồn mã nguồn:** Không xóa bỏ scripts huấn luyện Match3, sẵn sàng cho đợt mở rộng khi có compute.

### 2.2 TRỤ CỘT 2: DAILY REGIME SENTINEL AGENT (CẢM BIẾN THỊ TRƯỜNG THỜI GIAN THỰC)
Agent hoạt động độc lập tại [`src/pipeline/regime_sentinel.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/regime_sentinel.py), tự động kích hoạt sau khi có kết quả lúc 18:40:
1. **Tính Shannon Entropy:**
   $$H(P) = -\sum_{i=0}^{99} p_i \log_2(p_i)$$
   - $H > 6.40$: `NOISE_REGIME` (Thị trường ngẫu nhiên cao $\to$ Co size, phòng thủ).
   - $H \le 5.80$: `CLUSTERING_REGIME` (Thị trường có sóng tụ $\to$ Tối ưu hóa tấn công).
   - Còn lại: `NORMAL_REGIME` (Cân bằng).
2. **Đo lường Concept Drift:** Khoảng cách Cosine giữa $M(t)$ và $M(t-7), M(t-30)$.
3. **Cập nhật Bayesian Expert Weights:**
   $$W_m(t) = W_m(t-1) \times \exp(\eta \times \text{PnL}_m(t))$$
4. **Xuất bản tin:** `cache/regime_state_YYYYMMDD.json` và `cache/regime_state_latest.json`.

### 2.3 TRỤ CỘT 3: INFERENCE-TIME VECTOR AMPLIFIER (KHUẾCH ĐẠI VECTOR KHÔNG GÂY GIÁN ĐOẠN)
Được triển khai tại [`src/strategy/vector_gene_encoder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vector_gene_encoder.py):
* Không cần retrain toàn bộ 15 Champions ngay lập tức.
* Sau khi XGBoost xuất `raw_scores`, `VectorAmplifyNode` tính Cosine Similarity giữa vector đặc trưng $\vec{v}_i$ của từng số với Centroid của nhóm Alpha Leader:
  $$\text{score\_final}[s] = \text{raw}[s] \times \left( (1 - 0.15) + 0.30 \times \text{affinity}[s] \right) \times \text{regime\_scale}$$
* Tích hợp `filter_combos_by_cosine_similarity` vào [`CombinatorialPortfolioEngine`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py) để loại bỏ các cặp Combo CB2/CB3 không có sự tương quan vector.

---

## ⚡ 3. SƠ ĐỒ V5 AGENTIC GRAPH 7 NODES CHI TIẾT

```
  [Node 0: FetchDataNode]
     │ • Nạp kết quả lịch sử từ ClickHouse (primary) hoặc Parquet Cache
     ▼
  [Node 1: RegimeReadNode] 🆕 (Sprint 52)
     │ • Đọc cache/regime_state_YYYYMMDD.json
     │ • Nạp regime_label, recommended_mode, expert_weights, pca_cluster_leaders
     ▼
  [Node 2: ValidateDataNode]
     │ • AnomalySentinel kiểm tra tính toàn vẹn 249 cột đặc trưng
     │ • Nếu Anomaly $\to$ Chuyển sang AlertNode
     ▼
  [Node 3: InferenceNode] ✏️ (Quarantine Guard)
     │ • load_best_model(prefix, min_pnl=0.0) chặn models âm vốn
     │ • Chạy SubagentContextManager xuất raw_scores{00..99}
     ▼
  [Node 4: VectorAmplifyNode] 🆕 (Sprint 52)
     │ • Đọc M(t) và nạp Alpha Centroid
     │ • Khuếch đại điểm số theo Cosine Affinity & Regime Scaling
     ▼
  [Node 5: StoreResultNode]
     │ • Persist proba_dict sạch vào Database (table_model_signals)
     ▼
  [Node 6: AlertNode / End / A_Allocator]
     │ • A_Allocator 2.0 Facade giải danh mục 6 Targets
     │ • Gửi bản tin Telegram kèm dòng [REGIME: ... | H=... | Drift=...]
```

---

## 🛡️ 4. ANTI-LEAKAGE ENGINE SPECIFICATIONS (CHO RETRAIN)

| Tham Số | Giá Trị Cũ | Giá Trị Sprint 52 (Mới) | Ý Nghĩa Kỹ Thuật |
| :--- | :---: | :---: | :--- |
| **The Vault Days** | 120 / 180 ngày | **30 ngày** | Tối ưu độ tươi của dữ liệu, giảm độ trễ thích nghi |
| **Purged Embargo** | 7 / 16 ngày | **5 ngày** | Khoảng đệm chống rò rỉ dữ liệu chuỗi thời gian |
| **Sample Weighting** | Uniform | **$w_t = e^{-0.0005 \times (T_{\max} - t)}$** | Tăng trọng phạt lỗi cho các mẫu gần nhất (2026) |
| **Fitness Metric** | PnL đơn thuần | **Sharpe $\times \sqrt{\text{ROI}} \times (1 - \text{DD}) - \text{StreakPenalty}$** | Triệt tiêu các gene thắng ăn may nhưng Drawdown sâu |
