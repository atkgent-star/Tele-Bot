---
title: MLOps Closed-Loop & Inference Process Flow
description: Sơ đồ quy trình khép kín 8 tầng từ huấn luyện, kiểm toán tài chính, thăng hạng Quán quân đến dự báo thời gian thực
keywords: [process-flow, mlops-pipeline, closed-loop, data-flow, sequence-diagram]
robots: index, follow
---

# 🔄 Sơ Đồ Quy Trình Khép Kín & Dự Báo Thời Gian Thực
### (MLOps Closed-Loop Pipeline & Live Inference Sequence)

> **Mục tiêu cốt lõi**: Mô tả trực quan và chi tiết quy trình 8 tầng khép kín từ lúc thu hoạch mô hình ứng viên trên Cloud GPU Hub, kiểm toán tài chính độc lập, thăng hạng Quán quân đến phát lệnh dự báo thời gian thực và tự động chấm điểm.
> **Các thành phần tham gia**: [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py), [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py), [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py), [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py), [`src/pipeline/db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py).

---

## 1. Sơ Đồ Quy Trình Khép Kín 8 Tầng (8-Stage Closed Loop Flow)

```mermaid
graph TD
    subgraph Stage1_3 ["GIAI ĐOẠN 1-3: THU HOẠCH & KIỂM TOÁN TÀI CHÍNH"]
        A["1. Cloud GPU Hub / Optuna<br/>(Sinh Candidates)"] -->|Artifacts .json/.joblib| B["2. Candidate Harvester<br/>(models_staging/)"]
        B --> C["3. Reality Gap Evaluator<br/>(Sandbox 90d + Weights Check)"]
    end

    subgraph Stage4_5 ["GIAI ĐOẠN 4-5: ĐÁNH GIÁ THỂ CHẾ & THĂNG HẠNG"]
        C --> D{"4. Pre-Promote Financial Audit<br/>(8 Chỉ Số: PnL, WinRate, Vốn...)"}
        D -->|Fail / Gene Duplicate| D1["Cách Ly (Quarantine / Blacklist)"]
        D -->|Pass Two-Tier Soft-Gate| E["5. Promotion Atomic Engine<br/>(Thăng hạng models_champion/)"]
    end

    subgraph Stage6_8 ["GIAI ĐOẠN 6-8: PHÁT LỆNH & CHẤM ĐIỂM THỰC CHIẾN"]
        E --> F["6. Post-Promote Hook<br/>(Tái tạo Cache & Alert Telegram)"]
        F --> G["7. Model Inference & A_Allocator 2.0<br/>(Entropy + Dynamic Leverage)"]
        G --> H["8. DB Persistence & SignalDB<br/>(table_model_signals: WAITING/TRADE/NO_TRADE)"]
        H --> I["9. Grading Engine (18:35)<br/>(Chấm điểm 27 giải Combo thực tế)"]
        I -->|Feedback Vòng Lặp Mới| A
    end
```

> **Diễn giải bằng văn bản cho sơ đồ (Text Fallback for LLMs)**:
> 1. **Bước 1-2**: Kết quả huấn luyện từ Kaggle Shards được tải về và lưu vào `models_staging/` qua `candidate_harvester.py`. Các file thiếu weights hoặc nằm trong danh sách đen bị loại trừ ngay lập tức.
> 2. **Bước 3-4**: Mô hình được đưa vào môi trường Sandbox kiểm tra tính toàn vẹn 90 ngày bằng `reality_gap_evaluator.py`. Script `audit_champion_gene.py` tính toán lại độc lập 8 chỉ số tài chính (Net PnL, Max Drawdown, Vốn Thực Bỏ...).
> 3. **Bước 5-6**: Nếu vượt qua Two-Tier Soft-Gate, ứng viên được ghi đè an toàn (Atomic Write) vào `models_champion/`. File `post_promote_hook.py` tự động kích hoạt tái tạo cache bảng xếp hạng và gửi thông báo Telegram.
> 4. **Bước 7-8**: Trong phiên giao dịch, `model_inference.py` nạp Champion weights và `A_Allocator` tính toán phân bổ vốn động trên 6 targets. Kết quả được lưu an toàn vào `table_model_signals` với cờ trạng thái chuẩn mực (`TRADE`, `NO_TRADE` hoặc `WAITING`).
> 5. **Bước 9**: Sau khi có kết quả lúc 18:35, `grading_engine.py` đối soát 27 giải Combo, tính toán PnL thực chiến và phản hồi về chu trình tự học tiếp theo.

---

## 2. Trình Tự Thực Thi Phát Lệnh Live (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant Cron as Scheduler / Operator
    participant Runner as ml_inference_runner.py
    participant Inf as model_inference.py
    participant Alloc as A_Allocator 2.0
    participant DB as db_persistence.py (SQLite)
    participant Engine as dinhso_engine.py (FastAPI)
    participant UI as Leaderboard.jsx (React)

    Cron->>Runner: Kích hoạt run_inference(date="today")
    Runner->>Inf: prepare_features() & run_all_models()
    Inf->>Inf: Chống tự tham chiếu (META_MODELS Guard)
    Inf-->>Alloc: Trả về proba_dict (15 Champions)
    Alloc->>Alloc: Tính Ma Trận Đồng Thuận & Entropy
    Alloc->>Alloc: Áp trần vốn MAX_EFFECTIVE_EXPOSURE <= 15%
    Alloc-->>DB: Gửi danh mục phân bổ & targets (orders)
    DB->>DB: Ghi vào table_model_signals (Catch-all _NumpyEncoder)
    UI->>Engine: GET /api/leaderboard
    Engine->>Engine: Kiểm tra stale date (today_str) & is_allocator format
    Engine-->>UI: Trả về JSON sạch (numbers, today_status, today_reason)
    UI-->>UI: Render giao diện thẻ FinTech & Badge trạng thái
```

---

## 3. Các Điểm Kiểm Soát Trọng Yếu (Critical Control Gates)

| Mã Điểm Soát | Vị Trí Mã Nguồn | Điều Kiện Kiểm Soát | Hành Động Khi Thất Bại |
|:---|:---|:---|:---|
| **GATE-01** | [`src/mlops/hub_client.py:27-30`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py#L27-L30) | Payload Cloud Train $< 50\text{MB}$, chỉ cho phép `.json`, `.joblib`, `.pkl`. | Chặn upload, dọn dẹp staging và báo lỗi ngay. |
| **GATE-02** | [`src/strategy/reality_gap_evaluator.py:112`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py#L112) | Không dùng synthetic booster weights, bắt buộc có tệp weights thực tế trên đĩa. | Gắn cờ `has_weights=False`, khóa nút duyệt thăng hạng. |
| **GATE-03** | [`src/strategy/trainers/trainer_a_allocator.py:284`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py#L284) | Two-Tier Soft-Gate: Out-of-Sample PnL 10 năm $> 0$ và Bootstrap CI $\ge 0.0$. | Không tạo file `_threshold.json`, nạp cấu hình `_DEFAULT_ALLOCATOR_POLICY`. |
| **GATE-04** | [`src/pipeline/model_inference.py:45`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L45) | `META_MODELS` Guard: Loại trừ `a_allocator` và `m8_consensus` khỏi đầu vào phân bổ. | Ngăn ngừa vòng lặp tự tham chiếu vô tận. |
| **GATE-05** | [`src/pipeline/db_persistence.py:382`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py#L382) | Kiểm tra `a_allocator` cache tồn tại. | Ghi trạng thái `WAITING` và tiếp tục vòng lặp (continue). |

---

## 🔗 Liên Kết Tri Thức Liên Quan
- [Hồ sơ chân dung người dùng (Personas)](file:///e:/GrowMindset/Dinh%20so/docs/personas/quant-trader-persona.md)
- [Khung mục tiêu công việc cốt lõi (JTBD)](file:///e:/GrowMindset/Dinh%20so/docs/jtbd/mlops-continuous-learning.md)
- [Quy trình quản trị Quán quân A_Allocator V2](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-a-allocator-v2-governance.md)
- [Đặc tả toàn diện API FastAPI Engine](file:///e:/GrowMindset/Dinh%20so/docs/api/system-api-reference.md)
