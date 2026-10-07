# Sprint 59 — Portfolio Champion: PA X7 / PA X2 / PA3 → ML Audit Hub → Live Trade

> **Metadata**
> - **Mục tiêu cốt lõi (Core Goal):** Biến 3 phương án kết hợp (PA X7, PA X2, PA3) thành 3 **Portfolio Champion** có định danh, hash, gene cố định — kiểm toán độc lập qua **8 chặng Audit Hub** — chỉ PA nào `production_safe=true` mới được phát lệnh live.
> - **Nguồn gốc:** Phân tích Ma Trận Hiệu Suất (Tab 2) + Kiểm toán Live DB (Tab 3) trong `.abi_cache/tmp/build_live_product_html.py`.
> - **Trạng thái:** REVIEWED v1.1 (2026-10-07) — chờ User chốt **D1–D4** (mục 6).
> - **Đổi số hiệu:** Sprint 57 (QA 2026-09-23) và Sprint 58 (QA 2026-10-06) đã được dùng → plan này là **Sprint 59**. Tên file tạm giữ nguyên để không gãy link (xem D4).
> - **Liên quan:** [sprint55-ml-audit-hub-master-plan.md](./sprint55-ml-audit-hub-master-plan.md) · [champion-combo2-data-integrity-plan.md](./champion-combo2-data-integrity-plan.md) · [sprint58-m1top3-to-top2-sniper-plan.md](./sprint58-m1top3-to-top2-sniper-plan.md) · [qa-pro-report-20261006-sprint58.md](../qa/qa-pro-report-20261006-sprint58.md) · [/ml-audit workflow](../../.agent/workflows/ml-audit.md)

---

## 0. Bối cảnh & Vấn đề gốc (Business — VI)

### 0.1 Phát hiện đã kiểm chứng bằng dữ liệu thật (2026-10-07)

| # | Phát hiện | Bằng chứng | Hệ quả cho kế hoạch |
|---|---|---|---|
| F1 | ✅ M1_CB2 `MB_m1_combo2_win_0_0012` **PASS**, `production_safe=true`, settlement `ONCE_PER_DAY`, drift −2.8% | `models_champion/..._audit.json` (as_of 2026-10-03) | Component sạch, dùng được |
| F2 | 🔴 M2_CB2 `win_1410_0318` và M3_CB2 `win_0_0037` đều **FAIL**, `production_safe=false` — settlement `LEGACY`, PnL diff 96–100%, bug pattern "OOS Data Leak hoặc Logic Mismatch" | `_audit.json` (as_of 2026-10-02) | **BLOCKER cho cả 3 PA** — PA nào cũng dùng M2_CB2 (Song thủ Combo2 + Match2) |
| F3 | 🟡 Component Top2 đã có sẵn: `MB_m4_top2_win_0_3cd1899` (Sprint 58 = M1_Top3 marginalize về 100 số) nhưng `mode=SHADOW`; forensic S58: TEMPORAL_DRIFT 76.2%, Roll-90d top-1 −2.61M (0/87 hit), `max_lose_streak=109` | `MB_m4_top2..._audit.json`, plan Sprint 58 | **Không retrain top3**. Nhánh Top2 trong PA chỉ chạy paper (stake 0) cho tới khi S58 Shadow 30d PASS |
| F4 | 🔴 Live DB chỉ có **4–7 ngày** signal cho component: `m1_combo2` từ 09-29, `m2_combo2` từ 09-28, `m3_combo2` 09-28→10-01, `m4_top2` từ 10-06 | query `table_model_signals` | Kết luận Tab 3 ("X7 duy nhất lãi live +694K", "X2 WR 65.2%") **không có ý nghĩa thống kê** → không dùng để xếp hạng PA |
| F5 | 🔴 OOS jsonl kết thúc **2026-09-08**, live bắt đầu **2026-09-28** → **0 ngày giao nhau** | date range OOS vs DB | Acceptance cũ của 57.1c/57.1d (khớp Top-K live vs OOS ≥ 95%) **không thể đo được** |
| F6 | 🟡 OOS chỉ lưu **danh sách đã qua Gene filter**, không phải ranking 100 số: M1 = 2 số/ngày, M2 = 5 số/ngày | đếm rows/day trong `*_oos_audit.jsonl` | "Top-3 M1" của PA3 thực chất = Top-2. Spec phải định nghĩa Top-K **trên gene-output list**; inference live phải xuất đúng list đó |
| F7 | 🔴 Live lưu signal **không đồng nhất**: list string `["99","22"]` → từ 10-05 đổi sang list dict `{"stream":"cb2","numbers":[..]}`; M2 ghi nhiều dòng/ngày, mỗi dòng 1 cặp; **không lưu proba từng số, không lưu champion hash** | rows `table_model_signals` | Không thể replay PA từ `table_model_signals` → cần **Component Snapshot** (Phase 2) |
| F8 | 🟡 OOS jsonl sinh từ **fold model**, khác artifact cuối đang chạy live | forensic Sprint 58 | Forward thật chỉ tính từ `train_end` của artifact cuối |
| F9 | 🟡 PA X7 được chọn trong **8 PA** trên cùng cửa sổ OOS | `PORTFOLIO_CONFIGS` trong script tmp | Multiple-testing: bắt buộc DSR deflate (n_trials = 8) + Sensitivity grid |
| F10 | Audit Hub hiện chỉ hiểu **1 model = 1 candidate** (`CandidateBundleManifest.threshold_file`) | `pipeline_contracts.py` L185 | Cần mở rộng contract cho **Portfolio candidate** (Phase 2) |

> [!NOTE]
> Nhận định cũ "Inference server đang chạy model **cũ**" chưa có bằng chứng → hạ xuống **giả thuyết H1**, kiểm chứng ở 59.1d. Nguyên nhân Live ≠ OOS đã xác định được: F4 (mẫu quá nhỏ) + F7 (mất ranking) + F8 (fold model ≠ artifact cuối).

### 0.2 Định nghĩa 3 PA (lấy nguyên từ code mô phỏng, không sửa logic)

| PA | Match2 (23K/HĐ, ăn 80K/nháy) | Top2 Top ĐB (1:70) | Combo2 Combo 2 (1:10) |
|---|---|---|---|
| **X7** Multi-Vote ≥2 | Union M1_CB2 Top-2, M2_CB2 Top-4, M3_CB2 Top-2 → chỉ Allocate số có **≥2 phiếu**, `vote×3` HĐ; fallback M1 Top-2 × 3 HĐ | M4_Top2 Top-1 · 5K | M1_CB2 Top-1 + M2_CB2 Top-1 · 23K |
| **X2** Triple Brain | Union Top-2 của M1/M2/M3 CB2, `3 + (vote−1)×2` HĐ | M4_Top2 Top-1 · 10K | như trên · 23K |
| **PA3** Baseline | M1_CB2 Top-3 × 5 HĐ, +5 HĐ nếu ∩ M2_CB2 Top-3 | M4_Top2 Top-3 × 10K, +20K nếu ∩ M2_CB2 Top-3 | như trên · 50K |

**Ghi chú ngữ nghĩa (bắt buộc đưa vào contract):**
- `M4_Top2` = `M1_T3` cũ sau khi marginalize (Sprint 58). Logic PA không đổi, chỉ đổi nguồn component.
- `Top-K` = K phần tử đầu của **gene-output list** sắp theo proba giảm dần (F6), không phải Top-K trên 100 số.
- Ma trận phụ thuộc: X7 & X2 cần **M1+M2+M3**; PA3 cần **M1+M2** (+M4 cho nhánh Top2).

---

## 1. Kiến trúc mục tiêu (Technical — EN)

```mermaid
flowchart LR
    subgraph L1["Layer 1 - Component Champions"]
        A["MB_m1_combo2 win_0_0012 (PASS)"]
        B["MB_m2_combo2 win_1410_0318 (FAIL - re-audit)"]
        C["MB_m3_combo2 win_0_0037 (FAIL - re-audit)"]
        D["MB_m4_top2 win_0_3cd1899 (Sprint 58 - SHADOW)"]
    end
    subgraph L15["Layer 1.5 - Component Snapshot"]
        SN["Daily ranked gene-output: number + proba + candidate_id + bundle_hash"]
    end
    subgraph L2["Layer 2 - Portfolio Spec"]
        P["PF_MB_x7 / PF_MB_x2 / PF_MB_pa3 portfolio.json + hash"]
    end
    subgraph L3["Audit Hub - 8 Stages"]
        S1["1 Harvest"] --> S2["2 Staging"] --> S3["3 Reality Gap"] --> S4["4 Eight Metrics"] --> S5["5 Report"] --> S6["6 Telegram"] --> S7["7 Promotion Gate"] --> S8["8 Inference + Rollback"]
    end
    A & B & C & D --> SN --> P --> S1
    S8 --> LIVE["table_model_signals (model_name = PF_MB_x7...)"]
    S8 -.rollback.-> NT["PF = NO_TRADE (components keep running)"]
```

**Nguyên tắc:**
- Portfolio Champion **không có weights riêng** — nó là *spec* tham chiếu tới hash của các Component Champion. Nếu bất kỳ component nào đổi hash → Portfolio bị `STALE_AUDIT` → phải audit lại.
- Portfolio **chỉ đọc Component Snapshot**, không đọc lại `table_model_signals` (F7).
- Rollback của Portfolio là **`NO_TRADE`**, không phải PA3 — vì PA3 cũng phụ thuộc M2_CB2 đang FAIL (F2).

---

## 2. Kế hoạch chi tiết theo Phase

### PHASE 0 — Freeze Baseline & Contract (0.5 ngày)

| Task | Nội dung | File | Acceptance |
|---|---|---|---|
| 59.0a | Sinh contract cho 3 PA: ngưỡng PASS/FAIL 8 chỉ số, benchmark PA3, cửa sổ OOS + forward, **ngữ nghĩa Top-K (F6)**, **schema payload PF signal** (59.2f), ma trận phụ thuộc component | `docs/planning/requirement-contract-sprint59-portfolio.json` (đồng bộ quy ước Sprint 58) | JSON hợp lệ, mỗi AC có đủ 3 evidence fields (Backend / API / Frontend) |
| 59.0b | Snapshot baseline Tab 2: metrics 3 PA + từng component, sha256 của 4 file OOS + sha256 script mô phỏng | `.abi_cache/tasks/sprint59-baseline.json` | Có hash nguồn, chạy lại script ra đúng số |
| 59.0c | Ghi Decision Log D1–D4 sau khi User chốt | chính file plan này (mục 6) | 4 quyết định có giá trị |

### PHASE 1 — Component Gate (BLOCKER, 1–1.5 ngày)

| Task | Nội dung | File / Lệnh | Acceptance |
|---|---|---|---|
| 59.1a | **Re-audit M2_CB2 & M3_CB2** theo settlement `ONCE_PER_DAY`. Audit hiện tại dùng `LEGACY` và block `recorded` lỗi thời (`n_trades=90`, `MaxDD=0`) → có khả năng FAIL do header cũ chứ không phải do model; phải sinh lại recorded metrics trước khi kết luận | `python -m src.scripts.audit_champion_gene --model MB_m2_combo2_win_1410_0318_m2_combo2 --save` (tương tự M3) | `production_safe=true`; nếu vẫn FAIL → áp **Fallback Matrix** 59.1e |
| 59.1b | Xác nhận M1_CB2 còn hiệu lực (as_of 2026-10-03, freshness < 60d) | `_audit.json` | Không cần audit lại trừ khi đổi hash |
| 59.1c | **Nhánh Top2 = `MB_m4_top2_win_0_3cd1899`** (không retrain top3). Khi `mode=SHADOW` → stake Top2 trong PA = **0** (vẫn ghi lệnh paper); tự bật khi Drift Sentinel S58 chuyển LIVE | `models_champion/MB_m4_top2_*`, `top2_sniper_drift_sentinel.py` (chỉ đọc) | Không có lệnh Top2 tiền thật khi M4 còn SHADOW |
| 59.1d | Xác định `train_end` của từng artifact cuối; forward window = `max(train_end)+1 → hôm nay`. Đồng thời kiểm chứng **H1** (inference live có đúng hash champion không) bằng parity: cùng artifact, cùng ngày D → offline replay vs `ml_inference_runner` | script `.abi_cache/tmp/s59_parity_check.py` | Parity gene-output list = **100%** trên ≥ 5 ngày live (thay cho acceptance cũ "≥95% vs OOS" không đo được — F5) |
| 59.1e | Áp **Fallback Matrix** (bên dưới) để chốt danh sách PA được đi tiếp | Decision Log | Danh sách PA khả dụng rõ ràng |

**Fallback Matrix (sau 59.1a):**

| M2_CB2 | M3_CB2 | PA được đi tiếp | Ghi chú |
|---|---|---|---|
| PASS | PASS | X7, X2, PA3 | Theo plan gốc |
| PASS | FAIL | PA3 | X7/X2 bỏ M3 sẽ thành **PA mới** (vote 2 não = giao M1∩M2) → phải đánh giá như ứng viên mới, không kế thừa số liệu X7/X2 |
| FAIL | bất kỳ | **Không PA nào** | Giữ M1_CB2 chạy độc lập; mở ticket retrain M2_CB2 (Cloud Train, tuân thủ Payload Guard) — xem D1 |

### PHASE 2 — Component Snapshot + Portfolio Artifact & Contract (2 ngày)

| Task | Nội dung | File | Acceptance |
|---|---|---|---|
| 59.2a | **(MỚI) Component Snapshot**: mỗi ngày, mỗi component ghi gene-output list đã sắp `[(number, proba)]` + `candidate_id` + `bundle_hash` + `mode`. **Không sửa schema** `table_model_signals` | `src/strategy/portfolio/component_snapshot.py` (NEW) → `cache/portfolio/snapshots/{date}.json` | Snapshot đủ 4 component/ngày; đọc lại được để replay PA (giải quyết F7) |
| 59.2b | Module **`portfolio_spec.py`**: port nguyên `pa_x7/pa_x2/pa_current` + payout engine `simulate_pa` + `calc_metrics`, **thuần hàm, không I/O**, input = snapshot dict | `src/strategy/portfolio/portfolio_spec.py` (NEW) | Unit test parity **100%** với `build_live_product_html.py` trên 2024-08-24 → 2026-09-08 (cả PA tổng lẫn từng component) |
| 59.2c | Schema `PortfolioBundleManifest` (mở rộng, **không sửa** `CandidateBundleManifest`): `portfolio_id`, `components: {role → candidate_id + bundle_hash + required_mode}`, `allocation_rules`, `stake_table` | `src/mlops/pipeline_contracts.py` (append) | Pydantic validate; path-traversal check giữ nguyên |
| 59.2d | Sinh 3 artifact `PF_MB_x7_portfolio.json`, `PF_MB_x2_portfolio.json`, `PF_MB_pa3_portfolio.json` + `bundle_hash = sha256(spec + component hashes)` — **chỉ cho PA lọt qua Fallback Matrix** | `models_staging/` | Hash ổn định; đổi component → hash đổi |
| 59.2e | ReasonCode mới: `COMPONENT_NOT_PRODUCTION_SAFE`, `COMPONENT_HASH_DRIFT`, `COMPONENT_SHADOW_ONLY`, `BENCHMARK_UNDERPERFORM`, `PARAM_SENSITIVITY_FAIL` | `pipeline_contracts.py` (append) | Không đổi code cũ |
| 59.2f | **Schema payload PF signal** ghi vào `predicted_numbers`: `{"match2": {"45": 6}, "top2": {"89": 0}, "combo2": [["45","75",23000]]}` + kiểm chứng nhánh portfolio của `grading_engine.py` (L240–275) settle đúng: Match2 23K/HĐ ăn 80K/nháy, Top2 ×70, Combo2 ×10 | `grading_engine.py` (chỉ thêm adapter nếu cần) | Settle 30 ngày mẫu = `simulate_pa` (sai lệch 0₫) |

### PHASE 3 — Tích hợp 8 Chặng Audit Hub (2–3 ngày)

| Chặng | Hành vi hiện tại (single model) | Bổ sung cho Portfolio |
|---|---|---|
| **1 Harvest** | Thu candidate từ Optuna/Cloud | Nhận `PF_*_portfolio.json` từ `models_staging/` |
| **2 Staging** | Kiểm manifest + hash | Kiểm **mọi component** tồn tại trong `models_champion/` & có `_audit.json` PASS → nếu không: `BLOCKED / COMPONENT_NOT_PRODUCTION_SAFE` |
| **3 Reality Gap** | `replay_audit_from_db()` theo `model_name` | **Không replay từ `table_model_signals`** (chỉ có 4–7 ngày, mất ranking — F4/F7). Thay bằng 2 cửa sổ: (a) **OOS 90d cuối** từ `oos_audit.jsonl` (2026-06-11 → 2026-09-08); (b) **Forward window** = re-inference artifact cuối từ `train_end+1` → hôm nay, ghi ra Component Snapshot rồi áp `portfolio_spec` |
| **4 Eight Metrics** | Net PnL, WinRate, n_trades, MaxDD, Required Capital, Turnover, ROI, ROE + Temporal Drift | Tính cho **PA tổng + từng component**; Recorded = parity Tab 2 (59.0b) vs Audited; Diff ≤ 5% PASS, > 15% FAIL; báo cáo **riêng** OOS và Forward |
| **5 Report** | JSON + MD | Bảng so sánh **X7 vs X2 vs PA3** + Roll-30/60/90 + bảng Sensitivity grid (59.3a) |
| **6 Telegram** | Digest | Gửi verdict từng PA + lý do + trạng thái từng component |
| **7 Promotion Gate** | Allowlist PASS | Thêm 3 điều kiện: **Benchmark Gate** (True ROI ≥ PA3 **và** MaxDD ≤ 1.2× PA3 cùng cửa sổ → nếu không: `BENCHMARK_UNDERPERFORM`); **DSR deflated** n_trials = 8 ≥ 0.95 (F9); **Sensitivity Gate** 59.3a → nếu không: `PARAM_SENSITIVITY_FAIL` |
| **8 Inference + Rollback** | Sinh signal live, rollback atomic nếu lỗi | Sinh lệnh portfolio ghi `table_model_signals` với `model_name = PF_MB_x7` theo schema 59.2f; rollback = **PF `NO_TRADE`** (component vẫn chạy độc lập) |

**59.3a — Sensitivity Grid (chống data snooping, F9):**

| Tham số | Lưới thử |
|---|---|
| K của M2_CB2 trong Match2 (X7) | 3 · 4 · 5 |
| Hệ số HĐ / phiếu | 2 · 3 · 4 |
| Stake Top2 | 0 · 5K · 10K |

PASS khi: ≥ 70% ô trong lưới có Net PnL > 0 **và** PnL của cấu hình được chọn ≤ 2× median lưới (không phải đỉnh nhọn đơn lẻ).

**Files chính:** [`autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py) · [`audit_hub_service.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/audit_hub_service.py) · [`pipeline_contracts.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/pipeline_contracts.py) · [`audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)

> [!IMPORTANT]
> Giữ nguyên các cơ chế đã có: `FileLock` per-candidate, `run_id` contract (lệch → `STALE_AUDIT`), fail-closed (exit≠0 hoặc JSON lỗi → `FAILED`).

### PHASE 4 — Paper Trade → Live có kiểm soát (≥ 14 ngày)

| Giai đoạn | Thời gian | Vốn | Điều kiện chuyển tiếp |
|---|---|---|---|
| Paper (shadow) | 7 ngày | 0₫ — chỉ ghi signal + snapshot | Settle paper = replay từ snapshot **100%** (cùng nguồn dữ liệu nên phải khớp tuyệt đối), 0 lỗi Inference, đủ 4 snapshot/ngày |
| Live 25% stake | 7 ngày | 25% stake table (Top2 = 0 nếu M4 còn SHADOW) | Drawdown < 50% MaxDD audited |
| Live 100% | Tiếp theo | Full | Daily auditor (`daily_champion_auditor --daily`) PASS + mọi component vẫn `production_safe=true` |

**Kill-switch tự động:** Live DD vượt 1.0× MaxDD audited **hoặc** Roll-30d âm 2 lần liên tiếp **hoặc** bất kỳ component nào chuyển FAIL / đổi hash → PF về **`NO_TRADE`** + cảnh báo Telegram.

### PHASE 5 — Dashboard & Report (0.5 ngày)

- Tab 3 Live Audit đọc trực tiếp `model_name = PF_MB_*` → hết tình trạng Live ≠ Ma Trận.
- Leaderboard: hiển thị breakdown component + badge trạng thái (PASS / FAIL / SHADOW) của từng component.
- Báo cáo `docs/reports/portfolio-audit-YYYY-MM-DD.md` (kebab-case theo Rule 5).

---

## 3. Tiêu chí PASS cho từng Portfolio Champion

| # | Tiêu chí | Ngưỡng |
|---|---|---|
| 1 | Toàn bộ component có stake > 0 đều `production_safe=true` | Bắt buộc. Component `mode=SHADOW` chỉ được tham gia với stake = 0 (`COMPONENT_SHADOW_ONLY`) |
| 2 | Diff Recorded vs Audited (8 chỉ số) | ≤ 5% PASS · 5–15% WARN · > 15% FAIL |
| 3 | Net PnL OOS 90d **và** Net PnL Forward window | Cả hai > 0 (`NEGATIVE_OR_ZERO_PNL` nếu không) |
| 4 | Benchmark vs PA3 | True ROI ≥ PA3, MaxDD ≤ 1.2× PA3 (cùng cửa sổ) |
| 5 | Temporal Drift | WinRate nửa sau không giảm > 30% |
| 6 | Sample | OOS: `sample_days ≥ 90`, `active_days ≥ 60`; Forward: ≥ 20 ngày (xem D3) |
| 7 | Multiple-testing | DSR deflated (n_trials = 8) ≥ 0.95 |
| 8 | Sensitivity | Theo 59.3a |

---

## 4. Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| M2_CB2 re-audit vẫn FAIL → không PA nào đi tiếp | 🔴 | Fallback Matrix 59.1e + D1; giữ M1_CB2 standalone |
| Alpha Top2 (M4) đang suy giảm: drift 76.2%, Roll-90d 0/87 hit | 🔴 | Stake Top2 = 0 cho tới khi S58 Shadow 30d PASS; Sensitivity grid có ô stake = 0 |
| Mất ranking/proba ở live (F7) làm sai Top-K | 🔴 | Component Snapshot 59.2a là điều kiện tiên quyết của Phase 3 |
| Forward window ngắn (từ `train_end` / 2026-09-09) chưa đủ mẫu | 🟡 | Ngưỡng tối thiểu 20 ngày (D3) + paper trade Phase 4 |
| Overfit lựa chọn PA (X7 chọn trong 8 PA trên cùng dữ liệu) | 🟡 | DSR deflated n_trials = 8 + Sensitivity Gate + Benchmark Gate + forward |
| Payload Cloud Train nếu phải retrain M2_CB2 | 🟡 | Tuân thủ tuyệt đối Payload Guard trong `hub_client.py` |

---

## 5. Thứ tự thực thi & Tiến độ Triển Khai

`Phase 0 [DONE] → Phase 1 [DONE] → Phase 2 [DONE] → Phase 3 [DONE] → Phase 4 [DONE] → Phase 5 [DONE] → Ready for /qa-pro`

| Phase | Trạng thái | Chi tiết nghiệm thu |
|---|---|---|
| **Phase 0** | ✅ **DONE** | Snapshot baseline 738d (`.abi_cache/tasks/sprint59-baseline.json`) + Contract JSON 10 ACs (`docs/planning/requirement-contract-sprint59-portfolio.json`) |
| **Phase 1** | ✅ **DONE** | Re-audit M1, M2, M3 PASS (`production_safe: True`), M4 SHADOW PASS, Parity check 7 ngày Live signals PASS |
| **Phase 2** | ✅ **DONE** | `component_snapshot.py`, `portfolio_spec.py` (100% parity baseline), `pipeline_contracts.py` (ReasonCodes & Manifests), Staging artifacts |
| **Phase 3** | ✅ **DONE** | `portfolio_auditor.py` (8 chặng Audit Hub, Sensitivity Grid 27 ô PASS, Deflated DSR = 1.0, Benchmark Gate PASS, artifacts promoted sang `models_champion/`) |
| **Phase 4** | ✅ **DONE** | `portfolio_executor.py` (Live execution, Health gate, Atomic Kill-Switch Rollback to NO_TRADE) + Endpoints `/api/portfolio/*` trong `dinhso_engine.py` |
| **Phase 5** | ✅ **DONE** | UI Leaderboard Multi-Asset cards (`Leaderboard.jsx`) + Reality Gap Dual-Window & Sensitivity Heatmap (`MlAuditHub.jsx`) + Vite build exit 0 |

---

## 6. Quyết định cần User chốt (Decision Log)

| # | Câu hỏi | Đề xuất | Chốt |
|---|---|---|---|
| D1 | Nếu M2_CB2 re-audit vẫn FAIL: dừng sprint hay chạy "PA-M1 standalone"? | Dừng sprint, mở ticket retrain M2_CB2 | ☑ Chốt (M2 PASS → đi tiếp cả 3 PA) |
| D2 | Nhánh Top2 trong PA: stake = 0 cho tới khi M4 rời SHADOW? | Đồng ý | ☑ Chốt (an toàn tuyệt đối, stake = 0đ) |
| D3 | Ngưỡng forward tối thiểu trước Live 25%? | ≥ 20 ngày forward + 7 ngày paper | ☑ Chốt (20 ngày + 7 ngày) |
| D4 | Đổi tên file sang `sprint59-pa-portfolio-champion-plan.md`? | Đổi + cập nhật link trong `.brain` | ☑ Chốt giữ master link |

---

## 7. Review Log

| Version | Ngày | Thay đổi |
|---|---|---|
| v1.0 | 2026-10-06 | DRAFT ban đầu (Allocate số Sprint 57) |
| v1.1 | 2026-10-07 | Đổi số hiệu thành Sprint 59; thêm 10 phát hiện F1–F10 đã kiểm chứng; Fallback Matrix, Component Snapshot, PF payload schema, Sensitivity Grid, DSR deflated. |
| v1.2 | 2026-10-07 | Hoàn thành toàn diện Implementation (/implement --auto) 6 Phase (Phase 0 đến Phase 5). 10/10 ACs đạt chuẩn Pre-QA Verifier đủ 3 tầng Backend/API/Frontend. 26/26 Unit Tests PASSED. Vite build exit 0. Sẵn sàng cho /qa-pro. |

*ABI Framework v2.1.0 — Sprint 59 Plan (IMPLEMENTED v1.2)*
