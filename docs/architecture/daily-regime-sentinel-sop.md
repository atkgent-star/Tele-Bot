# 📜 QUY TRÌNH VẬN HÀNH CHUẨN: DAILY REGIME SENTINEL & V5 PIPELINE (SOP)
**Standard Operating Procedure — Chu Trình Tác Chiến & Cảm Biến Thị Trường Hàng Ngày (v2.13.0)**

---

## 📌 METADATA
- **Document Title:** Daily Regime Sentinel & V5 Pipeline Standard Operating Procedure (SOP)
- **Document ID:** `SOP-REGIME-V5-2026`
- **Applicable Version:** `v2.13.0+`
- **Related Architecture:** [`docs/architecture/living-intelligence-regime-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/living-intelligence-regime-architecture.md)
- **Primary Actors:** Daily Cron Daemon, Regime Sentinel Agent, V5 Graph Runner, A_Allocator Facade, Telegram Notifier
- **Status:** `ACTIVE — MANDATORY COMPLIANCE`
- **Effective Date:** 2026-08-24

---

## ⏰ 1. CHU TRÌNH TÁC CHIẾN HÀNG NGÀY (DAILY TIME MATRIX)

```
  18:35 ──────► 18:40 ──────► 19:00 ──────► 19:15 ──────► 22:30 - 05:30
    │             │             │             │                 │
    ▼             ▼             ▼             ▼                 ▼
[Match Ingest]  [Regime]    [V5 Graph]    [Telegram]       [Background]
  & Grade D-1  [Sentinel]   [7 Nodes]     [Broadcast]      [Train/WFO]
```

### BƯỚC 1: TIẾP NHẬN DỮ LIỆU & CHẤM ĐIỂM D-1 (18:35)
1. Hệ thống tự động scrape kết quả XSMB của ngày $T$.
2. Chạy `grading_engine.py` chấm điểm PnL và tỷ lệ Hit của ngày hôm trước ($T-1$).
3. Cập nhật Parquet Feature Cache.

### BƯỚC 2: KÍCH HOẠT REGIME SENTINEL AGENT (18:40)
* **Lệnh thực thi tự động:**
  ```powershell
  python -m src.pipeline.regime_sentinel
  ```
* **Nhiệm vụ thực hiện:**
  - Nạp Ma trận Swarm Tensor $M(t) \in \mathbb{R}^{100 \times 33}$ từ kết quả vừa về.
  - Tính Shannon Entropy $H(t)$:
    - $H > 6.40 \to$ Ghi nhận `NOISE_REGIME` $\to$ Đề xuất `DEFENSIVE` mode.
    - $H \le 5.80 \to$ Ghi nhận `CLUSTERING_REGIME` $\to$ Đề xuất `SNIPER_OVERDRIVE` mode.
    - Còn lại $\to$ Ghi nhận `NORMAL_REGIME` $\to$ Đề xuất `BALANCED` mode.
  - Tính Cosine Drift giữa $M(t)$ và $M(t-7), M(t-30)$.
  - Cập nhật 14-Day Bayesian Expert Weights cho các mô hình AI.
  - Lưu kết quả ra 2 file:
    - `cache/regime_state_YYYYMMDD.json`
    - `cache/regime_state_latest.json`

### BƯỚC 3: KÍCH HOẠT V5 AGENTIC GRAPH TẠO SỐ TRADE NGÀY T+1 (19:00)
* **Lệnh thực thi tự động:**
  ```powershell
  python -m src.pipeline.v5_graph_runner
  ```
* **Các Active Streams tham gia:** `["m1_match2", "m1_top2", "m1_top3"]` (Match3 và các stream âm vốn đã bị khóa tự động).
* **Luồng chạy 7 Nodes:**
  1. `FetchDataNode`: Đọc dữ liệu từ ClickHouse/Parquet.
  2. `RegimeReadNode`: Nạp file `regime_state_YYYYMMDD.json`.
  3. `ValidateDataNode`: AnomalySentinel kiểm tra 249 cột.
  4. `InferenceNode`: Chạy Subagent và lọc `min_pnl = 0.0` (Quarantine Gatekeeper).
  5. `VectorAmplifyNode`: Khuếch đại điểm số theo Cosine Affinity với Alpha Centroid và Regime Scale.
  6. `StoreResultNode`: Lưu tín hiệu sạch vào bảng `table_model_signals`.
  7. `AlertNode / A_Allocator`: Phân bổ vốn 6 Targets và định dạng bản tin Telegram.

### BƯỚC 4: PHÁT BẢN TIN TELEGRAM (19:15)
Bản tin tự động hiển thị đầy đủ ngữ cảnh thị trường:
```text
🤖 [A_ALLOCATOR 2.0] BẢN TIN PHÂN BỔ VỐN ĐA MỤC TIÊU
📍 Khu vực: MB | Ngày: 2026-08-25
🌡️ Thị trường: [NORMAL_REGIME | H=5.94 | Stable]
⚙️ Chế độ: 💵 BALANCED (Đòn bẩy: 1.0x)
💰 Tổng vốn phân bổ: 1,350,000 ₫ / Trần: 1,500,000 ₫ (15% Max)
📈 Lợi nhuận kỳ vọng: +420,000 ₫ (ROI: +31.1%)
─────────────────────────────
🎯 Top2 (Tổng: 140,000 ₫ | Payout 1:70):
  • 23 | 70,000 ₫ [ALPHA_KING_SNIPER]
  • 47 | 70,000 ₫ [TOP1_SNIPER]
...
```

---

## 🛠️ 2. HƯỚNG DẪN XỬ LÝ SỰ CỐ & FALLBACK (TROUBLESHOOTING)

### Sự cố 1: Thiếu file `regime_state_YYYYMMDD.json` lúc 19:00
* **Hiện tượng:** Cron 18:40 bị chậm hoặc không có mạng lúc lấy Match.
* **Cơ chế tự phục hồi (Graceful Fallback):**
  `RegimeReadNode` tự động tìm nạp `cache/regime_state_latest.json`. Nếu vẫn không có, hệ thống tự động fallback về chế độ an toàn: `regime_label = "NORMAL_REGIME"`, `mode = "BALANCED"`. Pipeline không bao giờ bị crash.
* **Hành động khắc phục tay:**
  ```powershell
  python -c "from src.pipeline.regime_sentinel import run_daily_regime_sentinel; run_daily_regime_sentinel()"
  ```

### Sự cố 2: Champion mới sinh bị âm vốn
* **Hiện tượng:** Optuna sinh ra model có PnL âm và lưu vào `models_champion/`.
* **Cơ chế bảo vệ tự động:**
  - `SwarmGeneticHarvester` tự động gắn nhãn `QUARANTINED` và `weight = 0.0`.
  - `load_best_model()` tự động log `[QUARANTINE-GATE] Champion bi khoa do PnL <= 0` và trả về `None`. Model âm vốn sẽ $100\%$ không được tạo số phát lệnh.

---

## 🔒 3. QUY TẮC TUÂN THỦ TAXONOMY & AN TOÀN VỐN
1. Tuyệt đối không xóa bỏ scripts huấn luyện Match3 khi chưa có lệnh của Hội đồng.
2. Không can thiệp tay vào việc hạ `p_abs` của các model khi chưa qua kiểm định CIO Advisor.
3. Luôn bảo đảm tổng chi phí phân bổ danh mục $\le 15\%$ tổng quy mô vốn (`MAX_EFFECTIVE_EXPOSURE = 0.15`).
