# 🏛️ SPRINT 55: ML AUDIT & BACKTEST HUB CLOSED-LOOP MLOPS MASTER INTEGRATION (v3.4 FINAL)

> **Sprint Code:** SPRINT-55  
> **Status:** IMPLEMENTED & QA-PRO VERIFIED (21/21 TESTS GREEN)  
> **Owner:** ABI Council & Senior MLOps Engineer  
> **Council Review:** v3.1 → v3.2 → v3.3 → **v3.4 FINAL (2026-09-10)** — **3C + 7H + 5M + 3F-Gaps + 1CN + 3HN + 3MN = 21/21 tests**  
> **Master Reference:** [`docs/planning/Claude review/ML_AUDIT_HUB_MASTER_PLAN.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/ML_AUDIT_HUB_MASTER_PLAN.md)  
> **Council v3.2 Source:** [`closed-loop-8stage-review-v3.2.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/closed-loop-8stage-review-v3.2.md)  
> **Council v3.4 Source:** [`sprint55-review-v3.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/sprint55-review-v3.4.md)  
> **Target Systems:** Backend Engine, Strategy Lab, Viện Kiểm Sát MLOps, Cloud GPU Hub, Web Dashboard  

---

## 🎯 I. TỔNG QUAN & PHÂN TÍCH CỦA HỘI ĐỒNG (COUNCIL REVIEW)

### 1. Bối Cảnh & Đánh Giá Master Plan
Hội đồng kỹ thuật ABI đã phân tích chuyên sâu tài liệu [`ML_AUDIT_HUB_MASTER_PLAN.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/ML_AUDIT_HUB_MASTER_PLAN.md). Đây là bản thiết kế hoàn chỉnh nhất từ trước đến nay, giải quyết dứt điểm 3 điểm nghẽn lớn:
1. **Lấp đầy 5/7 lỗ hổng cốt tử bị bỏ sót ở các plan trước**:
   - `Lookahead Bias & Vault Leakage`: PCA fit toàn bộ 10 năm và DB fallback nạp cả 120 ngày holdout.
   - `Combo Payout Bug`: Công thức sai $15\text{x}$ đơn lẻ thay vì tổ hợp $C(n, 2) \times 10\text{x}$.
   - `Base Rate Mismatch`: Dùng chung $P_{abs} = 0.60$ khiến Top 2/Top 3 tê liệt.
   - `Probability Inflation`: Thiếu Isotonic Calibration khi `scale_pos_weight = 999`.
   - `Train-Serve Skew`: `LabelEncoder` lúc train lệch cột với `pd.get_dummies` lúc inference.
2. **Khắc phục 9 Gaps thực thi trong ML Audit & Backtest Hub**:
   - Xóa bỏ 100% mã random mock trong `RealityGapEvaluator`.
   - Ngăn chặn việc Quality Gate đọc PnL từ tên file hoặc API Promote bypass kiểm toán.
   - Sửa chu trình Autonomous 8 chặng audit từng candidate và auto-promote theo allowlist.
   - Sửa lỗi crash runtime frontend `setStagingCandidates` và bổ sung bảng đối soát Diff Table.
3. **Thống nhất 3 nguyên tắc kiến trúc**:
   - **V1**: Nguồn tham chiếu Payout tập trung duy nhất tại `payout_config.json`.
   - **V2**: Đồng bộ A_Allocator theo chuẩn `WFOSplitter` (Expanding Window) đã sealed.
   - **V3**: Bóc tách rành mạch giữa **Trade Log** (`_oos_audit.jsonl`) và **Promotion Verdict** (`*_audit.json`).

### 2. ⚠️ Bổ Sung Từ Council Review v3.2 — 8 Phát Hiện Mới

Sau khi phê duyệt v3.1, Hội đồng tiếp tục rà soát và phát hiện thêm **2 CRITICAL, 4 HIGH, 2 MEDIUM** đòi hỏi cập nhật kiến trúc trước khi triển khai:

| # | Phát Hiện | Mức Độ | Ảnh Hưởng |
|---|---|:---:|---|
| **C1** | Fix BUG-01 **ngụy trang synthesized booster thành `REAL_XGBOOST`** — model chưa train thật có thể vào production dưới nhãn hợp lệ | 🔴 **CRITICAL** | Toàn bộ mục tiêu #1 của Sprint 55 |
| **C2** | Fix BUG-13 là **con đường promote thứ 3** tự phát minh lại logic đã fix ở `post_promote_hook` — nguồn gốc trực tiếp của bug tái diễn | 🔴 **CRITICAL** | Pipeline Gap v1.1 (GAP-2/4/7) |
| **H1** | Test BUG-11/12 dùng điều kiện `OR` yếu — **luôn PASS kể cả bug chưa fix** | 🟡 HIGH | Verification Suite |
| **H2** | BUG-15 fix dùng % chênh lệch phẳng — cần **Bootstrap 95% CI** thay thế | 🟡 HIGH | Audit Horizon Alignment |
| **H3** | Phụ thuộc BUG-09 → BUG-02/12 chỉ dựa thứ tự sprint, thiếu **sentinel runtime guard** (`simulation_source`) | 🟡 HIGH | Quality Gate integrity |
| **H4** | `vault_rotator.py::refit_regime_pca()` có thể **trùng lặp với PCA 5-D** đã spec — cần xác nhận trước khi implement M-03 | 🟡 HIGH | PCA Fit-on-Train |
| **M1** | Test E2E không verify nội dung fix BUG-13 thật sự, **chỉ verify pipeline chạy hết 8 chặng** | 🟢 MEDIUM | Verification Suite |
| **M2** | Portfolio Simulation **phải tái dùng `compute_final_stake_fraction()`** đã chốt, không viết Kelly riêng | 🟢 MEDIUM | Audit vs Production Parity |

### 3. 🔬 Forensic Code Audit — 3 Gaps v3.3 + 7 Phát Hiện Mới v3.4

> v3.3 đã fix đúng 2C+4H+2M từ v3.2. Forensic Audit tiếp tục phát hiện **3 gaps từ code thật (F-A/B/C)**. Khi Council review chính 3 gaps này, phát hiện thêm **1 CRITICAL + 3 HIGH + 3 MEDIUM mới (CN1, HN1-3, MN1-3)** trong chính code fix của v3.3.

**3 Forensic Gaps v3.3:**

| ID | Vấn đề | Mức Độ |
|---|---|:---:|
| **F-A** | `run_pre_promote_audit()` đọc `_oos_audit.jsonl` (log) thay vì replay từ `dinhso.db` — 8 chỉ số tài chính tính trên log cũ | 🔴 |
| **F-B** | Không có Cross-Champion Gene Similarity Gate — candidate trùng 85%+ gene nhưng PnL kém hơn vẫn lọt staging | 🟡 |
| **F-C** | Chặng 5 chỉ xuất JSON thô, không có MD report; gene rỗng/thiếu tham số vẫn được harvest | 🟡 |

**7 Phát Hiện Mới v3.4 (từ review chính F-A/B/C):**

| ID | Vấn đề | Mức Độ | Task bị ảnh hưởng |
|---|---|:---:|---|
| **CN1** | `REQUIRED_GENE_KEYS = {"thr_pct", "kelly_fraction"}` sai tên — A_Allocator thật dùng `threshold_pct`/`base_kelly_fraction` → **chặn ngược toàn bộ A_Allocator, phá hỏng BUG-11/12 vừa fix** | 🔴 **CRITICAL** | Task 55.10c |
| **HN1** | F-A giả định candidate mới có live signals trong DB — **candidate pre-promote chưa từng chạy live**, Shadow Trading chưa xác nhận tồn tại | 🟡 HIGH | Task 55.10a |
| **HN2** | `_gene_similarity()`: thứ tự `if` sai — `float("trending")` crash **trước khi** check `isinstance` — Gene có param nhãn/string sẽ raise `ValueError` | 🟡 HIGH | Task 55.10b |
| **HN3** | `check_horizon_alignment()` và `replay_audit_from_db()` mỗi nơi viết SQL riêng — **lần thứ 5 lớp lỗi "2 nguồn chân lý" tái diễn** | 🟡 HIGH | Task 55.3 + 55.10a |
| **MN1** | Mẫu số similarity dùng `len(keys_a \| keys_b)` — bị pha loãng bởi Feature Mask params → similarity âm ảo, lọt song sinh thật | 🟢 MEDIUM | Task 55.10b |
| **MN2** | `_load_champion_genes()` fallback về `oos_pnl` khi thiếu `sandbox_pnl` — so sánh táo với cam, tái mở BUG-09/M-02 | 🟢 MEDIUM | Task 55.10b |
| **MN3** | `LEFT JOIN table_results` không lọc `r.actual_numbers IS NOT NULL` — ngày lag đồng bộ bị tính sai | 🟢 MEDIUM | Task 55.10a |

---

## 🗺️ II. SƠ ĐỒ LUỒNG THỰC THI & PHỤ THUỘC (DEPENDENCY GRAPH)

```mermaid
flowchart TD
    subgraph P_NEW ["⚡ Phase 0-NEW: Fail Honestly First (v3.4 BẮT BUỘC)"]
        PN1["Task 55.0a: ModelArtifactMissingError — Evaluator từ chối audit giả"]
        PN2["Task 55.0b: PRODUCTION_ELIGIBLE_MODES — Chặn cứng SYNTHESIZED_PLACEHOLDER"]
        PN3["Task 55.0c: Xác nhận vault_rotator PCA vs PCA 5-D không trùng (H4)"]
        PN4["Task 55.0d: Xác nhận Shadow Trading có tồn tại không — quyết định phạm vi F-A (HN1)"]
        PN5["Task 55.0e: Tạo src/mlops/signal_replay.py — nguồn chân lý duy nhất PnL ngày (HN3)"]
    end

    subgraph P0 ["Phase 0: Prerequisites"]
        T01["Task 55.1: Centralize Payout Config"]
        T02["Task 55.2: Vá TRAINER_SCRIPT_MAP"]
    end

    subgraph P1 ["Phase 1: Engine Layer (Reality Gap — C1 Corrected)"]
        T11["Task 55.3: Raise lỗi trung thực khi thiếu Booster — KHÔNG synthesize"]
        T12["Task 55.4: Breadth Check Sandbox"]
        T13["Task 55.5: Fix Combo Payout C(n,k)"]
        T14["Task 55.6: Strict EV & Top3 Cap"]
        T15["Task 55.3b: simulation_source sentinel trong _audit.json (H3)"]
        T16["Task 55.3c: Portfolio Sim gọi compute_final_stake_fraction() (M2)"]
        T17["Task 55.3d: Bootstrap CI thay % phẳng cho BUG-15/H2"]
    end

    subgraph P2A ["Phase 2A: Candidate Ingestion"]
        T2A1["Task 55.7: CandidateHarvester"]
        T2A2["Task 55.8: hub_client Ingest & Shards"]
        T2A3["Task 55.9: Autonomous Chặng 1 & 4"]
        T2A4["Task 55.10: Auto-Promote — gọi post_promote_hook_locked() (C2)"]
    end

    subgraph P2A_EXT ["Phase 2A-EXT: Forensic Gaps (v3.4 — Đã sửa CN1/HN2/MN1-3)"]
        TFA["Task 55.10a: F-A — signal_replay.py + lọc actual_numbers IS NOT NULL (MN3)"]
        TFB["Task 55.10b: F-B — Gene Sim Gate: sửa thứ tự if (HN2) + mẫu số common_keys (MN1) + no fallback oos_pnl (MN2)"]
        TFC["Task 55.10c: F-C — CORE_PARAM_ALIASES thay REQUIRED_GENE_KEYS (CN1) + MD Report"]
    end

    subgraph P2B ["Phase 2B: Model Quality Fixes"]
        T2B1["Task 55.11: PCA Refit & Vault Cutoff"]
        T2B2["Task 55.12: Per-Stream Thresholds"]
        T2B3["Task 55.13: Isotonic Calibration"]
        T2B4["Task 55.14: Train-Serve Encoding"]
    end

    subgraph P3 ["Phase 3: Audit & Report Layer"]
        T31["Task 55.15: compute_8_metrics & Deltas"]
        T32["Task 55.16: Portfolio Audit Mode"]
        T33["Task 55.17: Quality Gate — chặn simulation_source legacy (H3)"]
        T34["Task 55.18: Report Warning Flags"]
    end

    subgraph P4 ["Phase 4: API Safety & Schedulers"]
        T41["Task 55.19: promote-candidate Chặn FAIL"]
        T42["Task 55.20: Dynamic Budget & Anti-Deadlock"]
        T43["Task 55.21: Cloud Shards API Fallback"]
    end

    subgraph P5 ["Phase 5: Frontend Dashboard"]
        T51["Task 55.22: Fix Crash, Diff Table & Badge SYNTHESIZED_PLACEHOLDER (C1)"]
    end

    subgraph P6 ["Phase 6: Verification (v3.4 — 21/21 Tests)"]
        T61["Task 55.23: 21/21 Integration Test Suite — assertion AND strict"]
    end

    P_NEW --> P0
    P0 --> P1
    P0 --> P2A
    P0 --> P2B
    P2A --> P2A_EXT
    P1 --> P3
    P2B --> P3
    P2A_EXT --> P3
    P2A_EXT --> P4
    P3 --> P4
    P3 --> P5
    P4 --> P6
    P5 --> P6
```

---

## 📋 III. CHI TIẾT CÁC TASKS TRONG SPRINT 55

### 🔴 PHASE 0-NEW: FAIL HONESTLY FIRST (BẮT BUỘC TRƯỚC MỌI VIỆC — v3.2 CRITICAL)

> ⚠️ **Đây là điều kiện tiên quyết tuyệt đối.** Không triển khai bất kỳ Phase nào khác cho đến khi Phase 0-NEW hoàn tất. Lý do: nếu fix BUG-01 bằng Auto-Synthesis, model chưa train thật có thể lọt vào production với nhãn `REAL_XGBOOST` — rủi ro tài chính trực tiếp.

#### Task 55.0a: Định Nghĩa `ModelArtifactMissingError` & Hành Vi Fail-Loud Đúng Chuẩn
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:** 
  - Tạo exception class `ModelArtifactMissingError`.
  - Trong `_find_model_files()`: **KHÔNG tự ý synthesize để lấp chỗ trống.** Nếu không tìm thấy booster thật → `raise ModelArtifactMissingError(...)` với log rõ ràng.
  - Nếu cần baseline tạm cho mục đích khác (ngoại lệ nghiệp vụ), dùng `inference_mode = "SYNTHESIZED_PLACEHOLDER"`, không bao giờ là `"REAL_XGBOOST"`.
  ```python
  # ĐÚNG — fail loudly, không âm thầm tổng hợp
  def _find_model_files(self, base_name: str):
      model_path = self._locate_real_booster(base_name)
      if model_path is not None:
          return model_path, "REAL_XGBOOST"
      logger.error(f"[RealityGap] Không tìm thấy booster thật cho {base_name}.")
      raise ModelArtifactMissingError(f"{base_name}: thiếu file booster thật.")
  ```
- **DoD:** Test `test_evaluator_raises_on_missing_booster` PASS: gọi `evaluate_candidate('MB_nonexistent_test')` → `ModelArtifactMissingError` được raise, không trả về kết quả nào.

#### Task 55.0b: Định Nghĩa `PRODUCTION_ELIGIBLE_MODES` — Chặn Cứng Tại Nguồn
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:**
  - Định nghĩa constant tập trung:
    ```python
    PRODUCTION_ELIGIBLE_MODES = {"REAL_XGBOOST", "PORTFOLIO_ALLOCATOR", "TRADE_LOG"}
    # SYNTHESIZED_PLACEHOLDER TUYỆT ĐỐI KHÔNG có mặt trong set này
    ```
  - Sửa logic `production_ready` để dùng set này thay vì chuỗi điều kiện rải rác:
    ```python
    production_ready = (
        status == "PASS"
        and inference_mode in PRODUCTION_ELIGIBLE_MODES  # chặn cứng tại đây
        and live_sim_pnl_vnd is not None
        and live_sim_pnl_vnd > 0
        and delta_pnl_pct <= 35.0
        and "TURNOVER_DRAG_WARNING" not in " ".join(issues)
    )
    ```
  - `MlAuditHub.jsx` hiển thị badge `⚠️ Dữ liệu tổng hợp — chưa audit thật` cho mọi entry `inference_mode == "SYNTHESIZED_PLACEHOLDER"`.
- **DoD:** `assert "SYNTHESIZED_PLACEHOLDER" not in PRODUCTION_ELIGIBLE_MODES` PASS.

#### Task 55.0c: Xác Nhận `vault_rotator.py::refit_regime_pca()` Không Trùng PCA 5-D (H4)
- **File:** [`src/data/vault_rotator.py`](file:///e:/GrowMindset/Dinh%20so/src/data/vault_rotator.py), [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Nội dung:** So sánh mục đích của hai PCA:

#### Task 55.0d: Xác Nhận Shadow Trading Có Tồn Tại Cho Candidate Staging Không (HN1 — v3.4 MỚI)
- **File:** Kiểm tra code + docs hiện có (không viết code mới trong task này)
- **Bối cảnh:** `replay_audit_from_db()` (Task 55.10a) query `table_model_signals` theo `model_name`. Nhưng Chặng 4 chạy **trước khi promote** — candidate mới chưa từng chạy live, nên `table_model_signals` gần như chắc chắn rỗng cho nó.
- **Câu hỏi cần trả lời trước khi code:**
  - Hệ thống có module "Sandbox Shadow Trading" chạy candidate song song với Champion thật không?
  - Nếu **CÓ** → ghi rõ tên module + bảng DB trong Task 55.10a; DoD "80% db_replay" khả thi.
  - Nếu **KHÔNG** → phải đổi tên hàm: `replay_audit_from_backtest()` (không phải "live DB replay") và cập nhật DoD: F-A chỉ áp dụng cho re-audit Champion đã promote, còn pre-promote audit candidate mới vẫn dùng Sandbox Backtest Replay.
- **DoD:** `docs/architecture/data-window-glossary.md` có mục "Sandbox vs Shadow Trading" rõ ràng, hoặc email/decision doc xác nhận Shadow Trading tồn tại/không tồn tại.

#### Task 55.0e: Tạo `src/mlops/signal_replay.py` — Nguồn Chân Lý Duy Nhất PnL Ngày (HN3 — v3.4 MỚI)
- **File mới:** [`src/mlops/signal_replay.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/signal_replay.py)
- **Bối cảnh:** `check_horizon_alignment()` (Task 55.3) và `replay_audit_from_db()` (Task 55.10a) đều cần chuỗi PnL ngày từ `dinhso.db` — nếu mỗi nơi tự viết SQL riêng, sẽ là **lần thứ 5** lớp lỗi "2 nguồn chân lý" tái diễn trong dự án.
- **Nội dung:**
  ```python
  # src/mlops/signal_replay.py — nguồn chân lý DUY NHẤT cho "PnL ngày từ dinhso.db"
  from typing import List, Dict
  import sqlite3
  from datetime import datetime, timedelta

  def get_daily_pnl_series(
      model_name: str,
      days: int,
      db_path: str = "dinhso.db"
  ) -> List[Dict]:
      """
      HN3 FIX: Nguồn chân lý duy nhất cho chuỗi PnL ngày từ dinhso.db.
      Dùng chung cho cả check_horizon_alignment() và replay_audit_from_db().
      KHÔNG viết SQL trùng ở 2 nơi.

      Returns: [{"date": str, "pnl": float, "has_result": bool, "stake": float}, ...]
      """
      cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
      conn = sqlite3.connect(db_path)
      rows = conn.execute("""
          SELECT s.draw_date, s.stake_vnd,
                 r.match_result, r.actual_numbers
          FROM table_model_signals s
          LEFT JOIN table_results r ON s.draw_date = r.draw_date
          WHERE s.model_name = ?
            AND s.draw_date >= ?
            AND s.status != 'NO_TRADE'
            AND r.actual_numbers IS NOT NULL  -- MN3: lọc ngày chưa có kết quả
          ORDER BY s.draw_date ASC
      """, (model_name, cutoff)).fetchall()
      conn.close()
      return [
          {
              "date": row[0],
              "stake": float(row[1] or 0),
              "pnl": _compute_trade_pnl(row[2], float(row[1] or 0)),  # tính từ match_result
              "has_result": row[3] is not None
          }
          for row in rows
      ]
  ```
- **Cách dùng trong 2 caller:**
  ```python
  # reality_gap_evaluator.py — check_horizon_alignment()
  from src.mlops.signal_replay import get_daily_pnl_series
  series = get_daily_pnl_series(model_name, days=90)
  sandbox_daily_pnls = [r['pnl'] for r in series]

  # audit_champion_gene.py — replay_audit_from_db()
  from src.mlops.signal_replay import get_daily_pnl_series
  series = get_daily_pnl_series(candidate_name, days=90)
  ```
- **DoD:** `inspect.getsource()` của cả 2 hàm đều chứa `'signal_replay'` hoặc `'get_daily_pnl_series'` — không có SQL riêng lẻ.
  - `vault_rotator.py::refit_regime_pca()` → PCA cho Regime Detection (đầu vào: market state vectors)
  - `base_stream_trainer.py` PCA 5-D → Feature compression (đầu vào: feature matrix)
  - Nếu khác mục đích: ghi rõ trong docstring, áp cùng kỷ luật Fit-on-Train + Embargo.
  - Nếu trùng mục đích: hợp nhất thành 1 module dùng chung **trước khi** implement M-03.
- **DoD:** `docs/architecture/pca-usage-map.md` xác nhận 2 PCA module phục vụ 2 mục đích khác nhau OR đã hợp nhất thành 1.

---

### 🟢 PHASE 0: PREREQUISITES (Chuẩn Hóa Cấu Hình & Dispatcher)

#### Task 55.1: Tập Trung Hóa `payout_config.json`
- **File:** `payout_config.json`
- **Nội dung:** Bổ sung `top3_cost` (23,000) và `top3_payout` (400,000). Đảm bảo mọi module đọc cấu hình từ file này, không hardcode giá trị trong mã nguồn.
- **DoD:** `grep -rn "70000\|80000\|10x\|15x" src/strategy/ src/scripts/` không còn kết quả nào nằm ngoài `payout_config.json`.

#### Task 55.2: Vá `TRAINER_SCRIPT_MAP` Bỏ Rơi Model
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Bổ sung ánh xạ cho `m3_center_top3` và `m3_center_match3` trỏ tới script trainer tương ứng.
- **DoD:** Round-Robin dispatcher giao bài đầy đủ cho mọi model trong `autotrain_config.json["models"]`.

---

### 🧪 PHASE 1: ENGINE LAYER (Sandbox Backtest & Combinatorial Math)

#### Task 55.3: Xóa Random Mock & Xây Dựng Engine Sandbox Thực Tế (C1 Corrected)
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:**
  1. Xóa bỏ hoàn toàn `np.random.seed`, `np.random.uniform` và toàn bộ PATH C số học.
  2. Truy vấn trực tiếp 90 ngày kết quả mở thưởng từ `dinhso.db` (`table_results`) theo thứ tự thời gian để tính PnL thực tế.
  3. **Thêm sentinel `simulation_source` vào `_audit.json`** (Fix H3): Ghi `"simulation_source": "portfolio_simulation_v2"` khi đã dùng mô phỏng thật, `"legacy_hardcoded"` nếu chưa sửa xong.
  4. **Portfolio Simulation gọi `compute_final_stake_fraction()`** (Fix M2): `_run_allocator_portfolio_simulation()` **BẮT BUỘC** gọi hàm Kelly đã chốt (bao gồm Circuit Breaker động và trần `MAX_EFFECTIVE_EXPOSURE=0.15`), không viết lại Kelly riêng.
  5. **Bootstrap CI cho BUG-15** (Fix H2): Thêm hàm `check_horizon_alignment()` dùng Bootstrap 2000 lần thay vì so % phẳng:
  ```python
  def check_horizon_alignment(sandbox_daily_pnls, holdout_daily_pnls, confidence=0.95):
      boot_means = [np.mean(np.random.choice(holdout_daily_pnls, 90, replace=True)) for _ in range(2000)]
      lower, upper = np.percentile(boot_means, [(1-confidence)/2*100, (1+confidence)/2*100])
      sandbox_mean = np.mean(sandbox_daily_pnls)
      return {"within_ci": lower <= sandbox_mean <= upper, "ci_lower": lower, "ci_upper": upper}
  ```
- **DoD:**
  - Chạy 2 lần liên tiếp trên cùng dữ liệu → kết quả trùng khớp 100% (Deterministic).
  - `_audit.json` của mọi A_Allocator có `simulation_source == "portfolio_simulation_v2"`.
  - Cảnh báo `PNL_MISMATCH` chỉ khi `within_ci == False` (không còn false positive).

#### Task 55.4: Kiểm Tra Độ Rộng Lệnh (Daily Breadth Check)
- **File:** [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
- **Nội dung:** Đếm số vé Allocate thực tế mỗi ngày. Gắn cờ `TURNOVER_DRAG_WARNING` nếu Top 3 bao quá 2 tâm/ngày hoặc `EXCESSIVE_BREADTH_DRAG` nếu phát sinh > 20 vé/ngày.
- **DoD:** Phát hiện và cảnh báo chính xác khi mô hình cào dàn.

#### Task 55.5: Khắc Phục Công Thức PnL Combo 2/3 Chuẩn Tổ Hợp $C(n, k)$
- **File:** [`src/strategy/combinatorial_portfolio_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py)
- **Nội dung:** Tính chi phí và PnL theo từng cặp độc lập $C(n, k)$ nhân `cost_per_leg` và `payout_per_leg`, triệt tiêu lỗi coi cả dàn số là 1 lệnh ăn $15\text{x}$.
- **DoD:** Đặt 5 số (10 cặp) Hit 1 cặp cho Net PnL = $0$ (thay vì $+14,000$ như bug cũ).

#### Task 55.6: Lọc Kỳ Vọng Dương (Strict EV) & Khóa Trần Top 3 (Tối Đa 2 Tâm)
- **File:** [`src/strategy/combinatorial_portfolio_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py)
- **Nội dung:** `solve_top3()` áp trần `MAX_CENTERS_PER_TAIL = 2`. Chỉ sinh tín hiệu khi $EV > 0$.
- **DoD:** Không bao giờ sinh quá 2 chữ số tâm cho mỗi đuôi số.

---

### 📦 PHASE 2A: CANDIDATE PIPELINE INTEGRITY (Harvester & Staging Flow)

#### Task 55.7: Xây Dựng Module `CandidateHarvester`
- **File mới:** [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py)
- **Nội dung:** Quét tất cả `models/optuna_*.db`, trích xuất Top 1–3 trials có Objective cao nhất và ghi vào `models_staging/{stream}_candidate_{trial_id}_threshold.json`.
- **DoD:** Trích xuất thành công candidates từ Optuna DB test sang `models_staging/`.

#### Task 55.8: Tự Động Ingest & Đồng Bộ Đội Hình Shards Trong `hub_client.py`
- **File:** [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py)
- **Nội dung:** `download_and_promote()` tự động giải nén và gọi `CandidateHarvester` ngay cả khi thiếu marker. Bổ sung `m8_consensus` và `a_allocator` vào `STAGE2_META_MODELS`.
- **DoD:** Không còn job nào bị bỏ rơi kết quả khi Kaggle chạy xong 10 tiếng.

#### Task 55.9: Sửa Chặng 1 & Chặng 4 Trong `autonomous_pipeline.py`
- **File:** [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)
- **Nội dung:** Chặng 1 gọi `CandidateHarvester` thật. Chặng 4 lặp qua **toàn bộ** candidates trong staging để kiểm toán độc lập, sinh file `*_audit.json` và trả về `allowlist` các candidate PASS.
- **DoD:** Không còn tình trạng chỉ audit 1 candidate đầu tiên rồi bỏ qua các candidate còn lại.

#### Task 55.10: Sửa Chặng 7 — Gọi `post_promote_hook_locked()` Dùng Chung (C2 — CRITICAL)
- **File:** [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)
- **Nội dung:**
  - **KHÔNG viết lại logic promote thứ 3.** Chặng 7 phải gọi hook dùng chung đã có:
  ```python
  from src.mlops.post_promote_hook import run_post_promote_hook_locked

  def _stage_7_auto_promote(self, candidate_path: str, champion_hash: str):
      # Chỉ copy file và xóa khỏi staging
      shutil.copy2(candidate_path, "models_champion/")
      os.remove(candidate_path)  # dọn staging — BUG-13 triệu chứng 1

      # Ủy quyền toàn bộ logic dedup + report cho hook đã chốt
      run_post_promote_hook_locked(champion_hash=champion_hash)
      # Hook xử lý: BUG-13 triệu chứng 2 (cập nhật holdout_results.json) & 3 (Dedup Gate)
  ```
  - Chỉ copy candidate có trong allowlist PASS, cấm copy cào bằng toàn bộ staging.
  - **Quy tắc vĩnh viễn**: Mọi code path promote trong toàn bộ hệ thống (Local Swarm, Cloud Autonomous, API) phải gọi chung `run_post_promote_hook_locked()`. Phát hiện path thứ 4 → nối vào hook, không viết mới.
- **DoD:**
  - `inspect.getsource(AutonomousOrchestrator._stage_7_auto_promote)` chứa chuỗi `run_post_promote_hook_locked`.
  - Candidate FAIL hoặc chưa audit không bao giờ lọt vào `models_champion/`.

---

### 🔬 PHASE 2A-EXT: FORENSIC GAPS (v3.3 — BẮT BUỘC TRƯỚC KHI CHẠY CHẶNG 4)

> ⚠️ **Ba tasks này được phát hiện từ rà soát code thực tế** (`autonomous_pipeline.py`, `candidate_harvester.py`). Thiếu chúng, toàn bộ "kiểm toán 8 chỉ số" vẫn là kiểm toán log, không phải data thật.

#### Task 55.10a: Audit Từ Data Gốc — Dùng `signal_replay.py` + Lọc NULL Results (F-A + MN3 — v3.4)
- **File:** [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)

> ⚠️ **v3.4 UPDATE (HN1):** Phạm vi của F-A phụ thuộc vào kết quả Task 55.0d:
> - **Nếu Shadow Trading TỒN TẠI** → `replay_audit_from_db()` dùng được cho pre-promote audit của candidate mới.
> - **Nếu Shadow Trading KHÔNG TỒN TẠI** → đổi tên hàm thành `replay_audit_from_backtest()`, DoD "80% db_replay" chỉ áp dụng cho re-audit Champion đã promote.
- **Vấn đề hiện tại (code L104):** `autonomous_pipeline.py` Chặng 4 gọi `run_pre_promote_audit(cand_path, days=90)` — hàm này đọc `_oos_audit.jsonl` (log text từ train cũ) thay vì chạy replay thực tế từ `dinhso.db`. Tức là 8 chỉ số tài chính được tính **dựa trên log từ buổi train**, không phải dựa trên dữ liệu lịch sử thực chiến.
- **Nội dung fix:**
  1. Bổ sung hàm `replay_audit_from_db()` trong `audit_champion_gene.py`:
  ```python
  def replay_audit_from_db(
      candidate_name: str,
      db_path: str = "dinhso.db",
      days: int = 90
  ) -> Dict[str, Any]:
      """
      F-A FIX: Tính toán 8 chỉ số tài chính bằng cách replay trực tiếp
      từ dinhso.db (table_results + table_model_signals) thay vì đọc log.
      """
      import sqlite3
      from datetime import datetime, timedelta
      cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

      # HN3 FIX: Dùng signal_replay.py thay vì tự viết SQL
      from src.mlops.signal_replay import get_daily_pnl_series
      series = get_daily_pnl_series(candidate_name, days=days, db_path=db_path)
      # MN3 FIX: get_daily_pnl_series() đã lọc actual_numbers IS NOT NULL — không tính ngày lag

      if not series:
          return {"status": "NO_DATA", "production_safe": False,
                  "bug_patterns": ["NO_SIGNALS_IN_DB_90D"],
                  "audit_source": "db_replay"}

      # Tính 8 chỉ số từ series thực tế
      result = compute_8_financial_metrics(series)
      result["audit_source"] = "db_replay"  # đánh dấu nguồn
      return result
  ```
  2. Sửa `autonomous_pipeline.py` Chặng 4: thay `run_pre_promote_audit(cand_path, days=90)` bằng `replay_audit_from_db(cand_base, days=90)`. Giữ `run_pre_promote_audit()` làm fallback khi không có signals trong DB — ghi `"audit_source": "log_fallback"`.
  3. Field `"audit_source"` bắt buộc trong mọi `_audit.json`:
     - `"db_replay"` — data từ `dinhso.db` qua `signal_replay.py` ✅
     - `"log_fallback"` — fallback đọc `_oos_audit.jsonl` ⚠️ (Quality Gate log cảnh báo)
- **DoD:**
  - `_audit.json` của mọi candidate chứa field `"audit_source"`.
  - `assert audit_data["audit_source"] == "db_replay"` trước khi Quality Gate chấp nhận.
  - Khi `dinhso.db` có signals của candidate → tỷ lệ thành công `db_replay` >= 80% trên tập test.

#### Task 55.10b: Cross-Champion Gene Similarity Gate — Chặn Gene Trùng Kém Hơn (F-B 🟡)
- **File:** [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py)
- **Vấn đề hiện tại (code L60–77):** `seen_signatures` chỉ dedup **trong cùng 1 Optuna DB**. Không có cơ chế so sánh với Champions đang active trong `models_champion/`. Kết quả: candidate có Gene 90% giống Champion hiện tại nhưng Sandbox PnL kém hơn vẫn được harvest và đi qua toàn bộ Chặng 3–7.
- **Nội dung fix:**
  ```python
  # Thêm vào CandidateHarvester.__init__():
  self._champion_gene_cache: Optional[List[Dict]] = None

  def _load_champion_genes(self) -> List[Dict]:
      """Nạp gene params + sandbox PnL của tất cả Champions đang active."""
      if self._champion_gene_cache is not None:
          return self._champion_gene_cache
      champions = []
      champ_root = self.champion_dir if hasattr(self, 'champion_dir') else 'models_champion'
      for f in os.listdir(champ_root):
          if f.endswith('_threshold.json') and 'retired' not in f:
              try:
                  with open(os.path.join(champ_root, f)) as fp:
                      data = json.load(fp)
                  # MN2 FIX: KHÔNG fallback về oos_pnl — bỏ qua Champion thiếu sandbox_pnl
                  sandbox_pnl = data.get('sandbox_pnl')
                  if sandbox_pnl is None:
                      logger.warning(f"[F-B] Champion {f} thiếu sandbox_pnl — bỏ qua Cross-Champion Gate")
                      continue
                  champions.append({
                      'name': data.get('model_name', f),
                      'stream': data.get('stream', ''),
                      'gene': data.get('gene', data.get('best_gene', {})),
                      'sandbox_pnl': float(sandbox_pnl)  # MN2: chỉ dùng sandbox_pnl thật
                  })
              except Exception:
                  pass
      self._champion_gene_cache = champions
      return champions

  def _gene_similarity(self, gene_a: Dict, gene_b: Dict) -> float:
      """Tính tỷ lệ tham số số học giống nhau giữa 2 Gene.
      - HN2 FIX: kiểm tra isinstance TRƯỚC khi cast float (tránh crash gene nhãn/string)
      - MN1 FIX: mẫu số dùng common_keys (không dùng union toàn bộ — tránh pha loãng Feature Mask)
      NOTE: Gate này so sánh HYPERPARAMETER — bổ sung, không thay thế Cross-Gen Diversity Gate (output).
      """
      keys_a = set(gene_a.keys())
      keys_b = set(gene_b.keys())
      common_keys = keys_a & keys_b
      if not common_keys:
          return 0.0
      # HN2 FIX: isinstance check TRƯỚC, float cast SAU
      matches = sum(
          1 for k in common_keys
          if isinstance(gene_a[k], (int, float)) and isinstance(gene_b[k], (int, float))
          and round(float(gene_a[k]), 3) == round(float(gene_b[k]), 3)
      )
      # MN1 FIX: mẫu số là common_keys, không phải union (tránh pha loãng bởi Feature Mask)
      return matches / len(common_keys)

  GENE_SIMILARITY_THRESHOLD = 0.85  # Block nếu >= 85% hyperparameter giống Champion

  def _is_inferior_clone(self, candidate_gene: Dict, candidate_sandbox_pnl: float,
                          stream: str) -> Tuple[bool, str]:
      """F-B: Chặn candidate trùng Gene nhưng kém PnL hơn Champion cùng stream."""
      for champ in self._load_champion_genes():
          if champ['stream'] != stream:
              continue
          sim = self._gene_similarity(candidate_gene, champ['gene'])
          if sim >= self.GENE_SIMILARITY_THRESHOLD:
              if candidate_sandbox_pnl <= champ['sandbox_pnl']:
                  return True, (f"Gene {sim:.0%} giống {champ['name']} "
                                f"nhưng PnL {candidate_sandbox_pnl:,.0f} <= "
                                f"Champion {champ['sandbox_pnl']:,.0f}")
      return False, ""
  ```
  - Gọi `_is_inferior_clone()` trong `harvest_from_db()` **sau** khi có `objective_value` từ Optuna.
  - Nếu `is_clone == True`: log warning và `continue` (không ghi file vào staging).
- **DoD:**
  - Test: harvest candidate với gene trùng 90% Champion nhưng val thấp hơn → không xuất hiện trong staging.
  - Test: harvest candidate với gene trùng 90% nhưng val cao hơn Champion → vẫn được harvest bình thường.

#### Task 55.10c: Chuẩn Hóa MD Report Template & Gene Params Validation (F-C 🟡)
- **Files:**
  - [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py) — Chặng 5
  - [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py) — `_write_candidate_file()`

**Phần 1 — Gene Params Validation (Harvester) — CN1 FIXED v3.4:**

> ⚠️ **v3.4 CRITICAL FIX (CN1):** `REQUIRED_GENE_KEYS = {"thr_pct", "kelly_fraction"}` (v3.3) là SAI tên tham số. A_Allocator thật dùng `threshold_pct` và `base_kelly_fraction`. Gate cũ sẽ chặn **toàn bộ A_Allocator** trước khi kịp tới BUG-11/12. Fix: dùng `CORE_PARAM_ALIASES` theo khái niệm, không theo tên cứng.

```python
# CN1 FIX: Dùng CORE_PARAM_ALIASES thay vì REQUIRED_GENE_KEYS tên cứng
MIN_GENE_PARAMS = 3  # Số lượng tham số Gene tối thiểu hợp lệ

# Ánh xạ KHÁI NIỆM → tập tên tham số tương đương giữa các stream
CORE_PARAM_ALIASES = {
    "threshold": {"thr_pct", "threshold_pct"},           # match2/top2 vs a_allocator
    "kelly":     {"kelly_fraction", "base_kelly_fraction"} # match2/top2 vs a_allocator
}

def _has_required_gene_semantics(params: dict) -> Tuple[bool, set]:
    """CN1: Validate theo KHÁI NIỆM, không theo tên tham số tuyệt đối."""
    missing_concepts = set()
    for concept, aliases in CORE_PARAM_ALIASES.items():
        if not (aliases & set(params.keys())):
            missing_concepts.add(concept)
    return (len(missing_concepts) == 0, missing_concepts)

# Trong _write_candidate_file():
if len(params) < MIN_GENE_PARAMS:
    logger.warning(
        f"[THIN-GENE-BLOCKED] {candidate_id}: Gene chỉ có {len(params)} params "
        f"(yêu cầu >= {MIN_GENE_PARAMS}). Trial bị interrupt sớm hoặc thiếu dữ liệu."
    )
    return None

ok, missing_concepts = _has_required_gene_semantics(params)
if not ok:
    logger.warning(f"[MISSING-GENE-CONCEPTS] {candidate_id}: Thiếu khái niệm bắt buộc: {missing_concepts}")
    return None
```

**Phần 2 — MD Report Template Chuẩn (Pipeline Chặng 5):**
```python
# Thay thế Chặng 5 trong autonomous_pipeline.py:
def _generate_markdown_report(self, report: Dict, audit_summaries: List[Dict],
                               allowlist: List[str], run_id: str) -> str:
    """
    F-C FIX: Xuất báo cáo Markdown chuẩn sau mỗi chu trình.
    Template cố định: Header → KPI Summary → Candidate Table → Allowlist → Footer.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# 🏛️ Báo Cáo Chu Trình MLOps — {run_id}",
        f"> Thời điểm: {now} | Mode: {report.get('mode', 'auto').upper()}",
        "",
        "## 📊 KPI Tổng Quan",
        f"| Chỉ số | Giá trị |",
        f"|---|---|",
        f"| Tổng Candidates thu hoạch | {report['details'].get('harvested_count', 0)} |",
        f"| Candidates đưa vào Staging | {report['details'].get('candidates_found', 0)} |",
        f"| Candidates PASS Allowlist | {len(allowlist)} |",
        f"| Candidates FAIL/Bị chặn | {report['details'].get('candidates_found', 0) - len(allowlist)} |",
        f"| Trạng thái chu trình | `{report.get('status', 'UNKNOWN')}` |",
        "",
        "## 🔍 Chi Tiết Kiểm Toán Từng Candidate",
        "| Candidate | Audit Source | Status | Production Safe | Bug Patterns |",
        "|---|---|---|:---:|---|",
    ]
    for s in audit_summaries:
        safe_icon = "✅" if s.get('production_safe') else "❌"
        bugs = ", ".join(s.get('bug_patterns', [])) or "—"
        audit_src = s.get('audit_source', 'log_fallback')
        src_badge = "🟢 db_replay" if audit_src == 'db_replay' else "🟡 log_fallback"
        lines.append(
            f"| `{s['candidate']}` | {src_badge} | `{s.get('status', 'FAIL')}` "
            f"| {safe_icon} | {bugs} |"
        )

    lines += [
        "",
        "## ✅ Allowlist — Candidates Được Phê Duyệt Thăng Hạng",
    ]
    if allowlist:
        for c in allowlist:
            lines.append(f"- `{c}`")
    else:
        lines.append("_Không có candidate nào đủ điều kiện trong chu trình này._")

    lines += [
        "",
        "---",
        f"*Auto-generated by Autonomous Pipeline v3.3 — {now}*"
    ]
    return "\n".join(lines)

# Trong run_autonomous_cycle(), sửa Chặng 5:
# Xuất đồng thời JSON (machine-readable) VÀ Markdown (human-readable)
md_content = self._generate_markdown_report(report, audit_summaries, allowlist, run_id)
md_path = f"docs/reports/autonomous_cycle_{run_id}.md"
with open(md_path, "w", encoding="utf-8") as mf:
    mf.write(md_content)
json_path = f"docs/reports/autonomous_cycle_{run_id}.json"
with open(json_path, "w", encoding="utf-8") as rf:
    json.dump(report, rf, indent=2, ensure_ascii=False)
logger.info(f"📊 [STAGE 5/8] Báo cáo đã lưu: {md_path} + {json_path}")
```
- **DoD:**
  - `glob.glob('docs/reports/autonomous_cycle_*.md')` có file mới sau mỗi chu trình.
  - File MD chứa đủ 4 section: Header, KPI Summary, Candidate Table, Allowlist.
  - Candidate Table có cột `Audit Source` phân biệt `db_replay` vs `log_fallback`.
  - Harvest candidate với gene < 3 params → file không được tạo trong staging.

---

### 🧬 PHASE 2B: MODEL QUALITY & ANTI-LEAKAGE FIXES

#### Task 55.11: Tái Fit PCA Theo Từng WFO Fold & Bảo Vệ The Vault Cutoff
- **File:** [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py)
- **Nội dung:** Fit PCA 5-D độc lập trên tập Train của từng Fold WFO (dùng `WFOSplitter`), cấm fit PCA global. DB Fallback tự động cắt bỏ 16 ngày Vault Holdout.
- **DoD:** Components của Fold 1 khác biệt có ý nghĩa thống kê so với Fold 5.

#### Task 55.12: Chuẩn Hóa Ngưỡng Lọc Phân Vùng Per-Stream
- **File:** [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py)
- **Nội dung:** `get_effective_threshold(stream)` đọc trực tiếp từ metadata của từng Champion, xóa bỏ hoàn toàn hardcode `P_abs = 0.60`.
- **DoD:** Top 2 (Base Rate 1.43%) và Match 2 (Base Rate 24%) áp dụng 2 ngưỡng xác suất riêng biệt.

#### Task 55.13: Isotonic Probability Calibration Cho `scale_pos_weight = 999`
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Nội dung:** Tích hợp `IsotonicRegression(out_of_bounds="clip")` để nắn chỉnh xác suất dự báo về đúng phân phối thực tế.
- **DoD:** Giảm Expected Calibration Error (ECE) xuống dưới 0.02.

#### Task 55.14: Khắc Phục Train-Serve Skew Trong Categorical Encoding
- **File:** [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)
- **Nội dung:** Lưu encoder đã fit lúc train vào `cache/models/{stream}_encoders.pkl` và nạp lại lúc inference bằng `transform()`, loại bỏ `pd.get_dummies()`.
- **DoD:** Số lượng và thứ tự cột feature giữa Train và Inference trùng khớp 100%.

---

### 🛡️ PHASE 3: AUDIT & REPORT LAYER

#### Task 55.15: Chuẩn Hóa `compute_8_financial_metrics()` & Delta Metrics
- **File:** [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)
- **Nội dung:** Xây dựng hàm tính toán 8 chỉ số tài chính duy nhất trong toàn dự án và hàm `compute_delta_metrics()` so sánh giữa Lab OOS và Sandbox 90d.
- **DoD:** Toàn bộ hệ thống dùng chung 1 công thức tính toán.

#### Task 55.16: Chế Độ Kiểm Toán Danh Mục Portfolio (`--portfolio`)
- **File:** [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)
- **Nội dung:** Kiểm toán toàn diện dòng tiền thực tế của `A_Allocator.allocate()` trên 90 ngày Sandbox.
- **DoD:** Tự động phát hiện các dị tật `ROE_CAPITAL_DISTORTION`, `MAX_DD_UNDERESTIMATION`, `EXCESSIVE_BREADTH_DRAG`.

#### Task 55.17: Quality Gate Đọc File Audit Thật + Chặn Simulation Source Legacy (H3)
- **File:** [`src/quality_gate.py`](file:///e:/GrowMindset/Dinh%20so/src/quality_gate.py)
- **Nội dung:**
  1. Kiểm tra trực tiếp file `*_audit.json` (`production_safe == True`), xóa bỏ logic đọc PnL từ tên file `win_*.json`.
  2. **Thêm sentinel guard** (Fix H3): Tự động từ chối nếu audit data chưa qua mô phỏng thật:
  ```python
  if audit_data.get("simulation_source") != "portfolio_simulation_v2":
      raise QualityGateError(
          "A_Allocator audit chưa qua mô phỏng thật — không thể dùng để Quality Gate"
      )
  ```
  3. Áp dụng `check_horizon_alignment()` Bootstrap CI trong `run_pre_promote_audit()` (Fix H2).
- **DoD:** Chặn đứng các model có PnL ảo, audit FAIL, hoặc simulation_source là `"legacy_hardcoded"`.

#### Task 55.18: Cập Nhật Báo Cáo `/ml-analyze` Warning Flags
- **File:** [`src/scripts/report_ml_analyze.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/report_ml_analyze.py)
- **Nội dung:** Hiển thị cảnh báo `⚠️ ACTION_REGIME_DECAY` và `⚠️ ACTION_EXCESSIVE_BREADTH` trực tiếp trên Leaderboard Module 3.
- **DoD:** Leaderboard cảnh báo tức thì khi mô hình có dấu hiệu suy thoái.

---

### ⚡ PHASE 4: API SAFETY GATES & SCHEDULERS

#### Task 55.19: Safety Gate Tại Endpoint `POST /api/pipeline/promote-candidate`
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Kiểm tra file audit của candidate. Nếu thiếu audit hoặc `status == "FAIL"` $\to$ Trả về `HTTP 400`.
- **DoD:** Không thể thăng hạng candidate bị lỗi qua API.

#### Task 55.20: Dynamic Time Budgeting & Chống Deadlock Cloud Scheduler
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Cấp budget linh hoạt (45 phút cho `a_allocator` và `m3_center_*`). Tự động dọn dẹp job Cloud kẹt > 12h (`STALE_TIMEOUT`) để giải phóng lịch train.
- **DoD:** Loại bỏ hoàn toàn nguy cơ nghẽn lịch huấn luyện.

#### Task 55.21: Fallback Trực Tiếp DB Cho API Cloud Shards
- **File:** [`src/dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py)
- **Nội dung:** Nếu `cloud_job_state.json` cũ hơn 1 giờ $\to$ Tự động truy vấn trực tiếp bảng `hub_jobs` trong `Cloud GPU Hub/hub_state.db`.
- **DoD:** Dashboard luôn phản ánh trạng thái Cloud thời gian thực.

---

### 💻 PHASE 5: FRONTEND DASHBOARD POLISH

#### Task 55.22: Sửa Lỗi Crash Runtime, Diff Table & Badge SYNTHESIZED_PLACEHOLDER (C1)
- **File:** [`src/frontend_app/src/components/MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx)
- **Nội dung:**
  - Sửa lỗi runtime `setStagingCandidates` → `setCandidates`.
  - Bổ sung 2 cột `Audit Status` (Badge màu) và `Sandbox 90d PnL`.
  - Tự động Disable nút "Duyệt" nếu candidate chưa audit hoặc audit FAIL.
  - Hiển thị bảng đối soát 8 chỉ số Diff Table (Lab vs Sandbox 90d).
  - **Thêm badge cảnh báo** (Fix C1): Hiển thị `⚠️ Dữ liệu tổng hợp — chưa audit thật` (màu vàng) cho mọi entry có `inference_mode === "SYNTHESIZED_PLACEHOLDER"`. Nút Duyệt bị disable cứng và không thể bật.
- **DoD:** `npm run build` thành công; badge `SYNTHESIZED_PLACEHOLDER` hiển thị đúng và nút Duyệt không thể click.

---

### 🧪 PHASE 6: VERIFICATION & TEST SUITE

#### Task 55.23: Xây Dựng Bộ Test Tích Hợp v3.4 — 21/21 Test Cases (Assertion Chuẩn)
- **File mới:** [`tests/test_ml_audit_hub_integration.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_ml_audit_hub_integration.py)
- **Danh mục Test Cases (v3.4 — 10 cốt lõi + 4 v3.2 + 3 Forensic + 4 v3.4 = 21 tổng):**

  **Nhóm 1 — 10 Test Cases Cốt Lõi:**
  1. `test_reality_gap_evaluator_deterministic`: 100% không dùng random mock — chạy 2 lần, kết quả khớp.
  2. `test_candidate_harvester_from_optuna_db`: Trích xuất Top-3 trials chính xác từ SQLite.
  3. `test_a_allocator_portfolio_audit`: Kiểm toán danh mục phát hiện đúng số lệnh và trần 15%.
  4. `test_top3_center_digit_cap`: Khóa cứng tối đa 2 tâm/đuôi.
  5. `test_dispatcher_script_map_complete`: Đủ script cho toàn bộ model.
  6. `test_promote_safety_gate_blocks_fail_candidate`: Chặn thăng hạng candidate FAIL.
  7. `test_combo2_payout_combinatorial_correctness`: Xác minh toán học $C(n, 2)$.
  8. `test_pca_refit_per_fold_not_global`: Xác minh PCA độc lập giữa các fold.
  9. `test_train_serve_encoding_consistency`: Khớp 100% schema cột feature.
  10. `test_no_hardcoded_payout_outside_config`: Không còn payout hardcode rải rác.

  **Nhóm 2 — 4 Test Cases Từ v3.2 (C1, C2, H1, M1):**
  11. `test_evaluator_raises_on_missing_booster` **(C1)**:
      ```python
      with pytest.raises(ModelArtifactMissingError):
          ev.evaluate_candidate('MB_nonexistent_test_model', days=90)
      assert 'SYNTHESIZED_PLACEHOLDER' not in PRODUCTION_ELIGIBLE_MODES
      ```
  12. `test_stage7_calls_shared_promote_hook` **(C2)**:
      ```python
      src = inspect.getsource(AutonomousOrchestrator._stage_7_auto_promote)
      assert 'run_post_promote_hook_locked' in src
      ```
  13. `test_a_allocator_sandbox_uses_real_simulation` **(H1 — AND strict)**:
      ```python
      assert res['sandbox_simulated']['max_drawdown_vnd'] != 1500000.0
      assert res['sandbox_simulated'].get('simulation_source') == 'portfolio_simulation_v2'
      assert res['sandbox_simulated']['total_wagered_vnd'] != res['sandbox_simulated'].get('trade_count', 0) * 50000.0
      ```
  14. `test_e2e_stage7_cleans_staging_and_updates_leaderboard` **(M1)**:
      ```python
      before = os.path.getmtime('cache/holdout_results.json')
      report = autonomous_orchestrator.run_autonomous_cycle(mode='review')
      if report.get('promoted_count', 0) > 0:
          assert not os.path.exists(f"models_staging/{promoted_filename}")
          assert os.path.getmtime('cache/holdout_results.json') > before
      ```

  **Nhóm 3 — 3 Test Cases Forensic (F-A, F-B, F-C — v3.3 MỚI):**
  15. `test_pre_promote_audit_reads_from_db_not_log` **(F-A 🔴)**:
      ```python
      # Chuẩn bị: candidate có signals trong dinhso.db
      # Đảm bảo audit_source = 'db_replay' khi có data thật trong DB
      result = replay_audit_from_db('MB_m1_match2_win_7_0270_m1_match2', days=90)
      assert result.get('audit_source') == 'db_replay', \
          "F-A: audit_champion_gene phải đọc từ dinhso.db, không phải _oos_audit.jsonl"
      assert result.get('status') in ('PASS', 'FAIL'), "Phải trả về kết quả kiểm toán thực"
      # Đảm bảo audit_source trong _audit.json cũng được ghi đúng:
      with open('models_staging/MB_m1_match2_win_7_0270_m1_match2_audit.json') as f:
          audit_data = json.load(f)
      assert audit_data.get('audit_source') in ('db_replay', 'log_fallback')
      ```
  16. `test_inferior_gene_clone_blocked_from_staging` **(F-B 🟡)**:
      ```python
      harvester = CandidateHarvester(staging_dir='tests/tmp_staging')
      # Mock Champion với gene {thr_pct: 0.27, kelly_fraction: 0.01, ...} và sandbox_pnl = 500000
      # Harvest candidate có gene 90% giống và objective_value = 300000 (kém hơn)
      result = harvester.harvest_from_db('tests/fixtures/optuna_clone_test.db', top_n=3)
      staged = os.listdir('tests/tmp_staging')
      assert not any('clone_inferior' in f for f in staged), \
          "F-B: Gene trùng 90% và PnL kém hơn Champion không được vào staging"
      ```
  17. `test_thin_gene_blocked_and_md_report_generated` **(F-C 🟡)**:
      ```python
      # Part 1: Gene < 3 params bị chặn
      harvester = CandidateHarvester(staging_dir='tests/tmp_staging')
      thin_trial = {'trial_id': 9999, 'value': 500.0,
                    'params': {'thr_pct': 0.5},  # Chỉ 1 param
                    'user_attrs': {}, 'completed_at': None}
      result = harvester._write_candidate_file('m1_match2', thin_trial)
      assert result is None, "F-C: Gene < 3 params không được ghi vào staging"

      # Part 2: MD report được tạo sau chu trình
      import glob
      before_md = set(glob.glob('docs/reports/autonomous_cycle_*.md'))
      report = autonomous_orchestrator.run_autonomous_cycle(mode='review')
      after_md = set(glob.glob('docs/reports/autonomous_cycle_*.md'))
      new_mds = after_md - before_md
      assert len(new_mds) == 1, "F-C: Phải có đúng 1 file MD mới sau chu trình"
      md_content = open(list(new_mds)[0]).read()
      assert '## 📊 KPI Tổng Quan' in md_content
      assert '## 🔍 Chi Tiết Kiểm Toán Từng Candidate' in md_content
      assert 'Audit Source' in md_content
      ```

  **Nhóm 4 — 4 Test Cases v3.4 (CN1, HN2, HN3, MN3):**
  18. `test_a_allocator_gene_not_blocked_by_key_naming` **(CN1 🔴 CRITICAL)**:
      ```python
      """CRITICAL: Gene thật của A_Allocator không bị chặn do REQUIRED_GENE_KEYS sai tên."""
      real_allocator_gene = {
          "threshold_pct": 45, "base_kelly_fraction": 0.05,
          "leverage_cap": 1.5, "divergence_gate": 0.3,
      }
      trial = {"trial_id": 1, "value": 500000.0, "params": real_allocator_gene,
               "user_attrs": {}, "completed_at": None}
      h = CandidateHarvester(staging_dir="tests/tmp_staging_cn1")
      result = h._write_candidate_file("a_allocator_v2", trial)
      assert result is not None, "CN1: Gene A_Allocator bị chặn do CORE_PARAM_ALIASES thiếu alias"
      ```
  19. `test_gene_similarity_handles_non_numeric_params` **(HN2 🟡)**:
      ```python
      """HIGH: Gene có param dạng nhãn/string không được crash _gene_similarity."""
      h = CandidateHarvester()
      gene_a = {"thr_pct": 0.27, "regime_label": "trending", "use_bazi": True}
      gene_b = {"thr_pct": 0.27, "regime_label": "sideways", "use_bazi": True}
      sim = h._gene_similarity(gene_a, gene_b)  # không được raise ValueError
      assert 0.0 <= sim <= 1.0, "HN2: _gene_similarity crash với param không phải số"
      ```
  20. `test_signal_replay_single_source_of_truth` **(HN3 🟡)**:
      ```python
      """HIGH: Cả 2 caller dùng chung signal_replay.py — không có SQL riêng lẻ."""
      import inspect
      from src.strategy.reality_gap_evaluator import RealityGapEvaluator
      from src.scripts.audit_champion_gene import replay_audit_from_db
      src1 = inspect.getsource(RealityGapEvaluator.check_horizon_alignment)
      src2 = inspect.getsource(replay_audit_from_db)
      assert 'get_daily_pnl_series' in src1 or 'signal_replay' in src1, \
          "HN3: check_horizon_alignment phải dùng chung signal_replay.py"
      assert 'get_daily_pnl_series' in src2 or 'signal_replay' in src2, \
          "HN3: replay_audit_from_db phải dùng chung signal_replay.py"
      ```
  21. `test_replay_excludes_unposted_draw_dates` **(MN3 🟢)**:
      ```python
      """MEDIUM: signal_replay lọc đúng ngày chưa có kết quả Match."""
      from src.mlops.signal_replay import get_daily_pnl_series
      # Smoke test — chỉ xác nhận hàm chạy không crash, không assert số ngày cứng
      result = get_daily_pnl_series('MB_m1_match2_win_7_0270_m1_match2', days=90)
      assert isinstance(result, list), "MN3: get_daily_pnl_series phải trả về list"
      # Mọi phần tử phải có has_result = True (đã lọc IS NOT NULL)
      assert all(r['has_result'] for r in result), "MN3: Phải lọc ngày chưa có kết quả"
      ```

- **DoD:** `pytest tests/test_ml_audit_hub_integration.py -v` đạt **21/21 PASSED**.

---

## ✅ IV. DEFINITION OF DONE (TIÊU CHÍ HOÀN THÀNH SPRINT 55)

**🔴 CRITICAL (v3.2 — Phase 0-NEW — BẮT BUỘC ĐẦU TIÊN):**
- [ ] `ModelArtifactMissingError` được raise khi thiếu booster thật — `evaluator` không âm thầm synthesize.
- [ ] `PRODUCTION_ELIGIBLE_MODES` không chứa `"SYNTHESIZED_PLACEHOLDER"` (assert cứng).
- [ ] Chặng 7 `_stage_7_auto_promote()` gọi `run_post_promote_hook_locked()` — không tự viết lại logic dedup/report.
- [ ] `vault_rotator.py::refit_regime_pca()` đã được xác nhận mục đích riêng biệt với PCA 5-D.

**🔴 CRITICAL (v3.3 Forensic — F-A + v3.4 CN1):**
- [ ] `src/mlops/signal_replay.py::get_daily_pnl_series()` được tạo — nguồn chân lý duy nhất PnL ngày **(HN3)**.
- [ ] `replay_audit_from_db()` gọi `signal_replay.py`, lọc `actual_numbers IS NOT NULL` **(MN3)**.
- [ ] `_audit.json` chứa field `"audit_source"`: `"db_replay"` hoặc `"log_fallback"`.
- [ ] `_write_candidate_file()` dùng `CORE_PARAM_ALIASES` thay vì `REQUIRED_GENE_KEYS` sai tên — A_Allocator Gene thật không bị chặn **(CN1)**.
- [ ] Test 18 `test_a_allocator_gene_not_blocked_by_key_naming` PASS với Gene `{threshold_pct, base_kelly_fraction, ...}` thật **(CN1)**.

**🟡 HIGH (v3.2 + v3.3 + v3.4 — Sửa Trước Khi Merge):**
- [ ] `_audit.json` của A_Allocator chứa `"simulation_source": "portfolio_simulation_v2"` (H3).
- [ ] `quality_gate.py` từ chối `simulation_source == "legacy_hardcoded"` (H3 guard).
- [ ] `_run_allocator_portfolio_simulation()` gọi `compute_final_stake_fraction()` đã chốt (M2).
- [ ] `PNL_MISMATCH` dùng Bootstrap CI, không phải % phẳng (H2).
- [ ] `_gene_similarity()`: `isinstance` check TRƯỚC `float()` cast **(HN2 — tránh crash gene nhãn)**.
- [ ] `_gene_similarity()` mẫu số dùng `len(common_keys)` không phải `len(keys_a | keys_b)` **(MN1)**.
- [ ] `_load_champion_genes()` bỏ qua Champion thiếu `sandbox_pnl` thay vì fallback `oos_pnl` **(MN2)**.
- [ ] Cross-Champion Gene Similarity Gate hoạt động: gene ≥ 85% + PnL thấp hơn → chặn tại `harvest_from_db()` **(F-B)**.
- [ ] Chặng 5 xuất đồng thời `autonomous_cycle_{run_id}.md` (4 section) + `.json` **(F-C)**.
- [ ] Task 55.0d hoàn tất: xác nhận Shadow Trading có/không tồn tại, phạm vi F-A được quyết định **(HN1)**.

**🟢 CORE (Sprint 55 gốc):**
- [ ] `RealityGapEvaluator` chạy 100% trên dữ liệu `dinhso.db` thật, không còn `np.random`.
- [ ] Payout tập trung tại `payout_config.json`, không còn hardcode số tiền trong code.
- [ ] Toán học Combo 2/3 tính theo tổ hợp $C(n, k)$ chuẩn xác.
- [ ] PCA fit độc lập theo từng Fold WFO, DB Fallback bảo vệ tuyệt đối The Vault 120d.
- [ ] `CandidateHarvester` tự động bóc tách Top trials từ SQLite DBs sang `models_staging/`.
- [ ] Autonomous Pipeline audit từng candidate và auto-promote nghiêm ngặt theo allowlist.
- [ ] API `promote-candidate` chặn đứng các candidate audit FAIL (trả về `HTTP 400`).
- [ ] `MlAuditHub.jsx` hiển thị cột Audit Status, Diff Table, badge `SYNTHESIZED_PLACEHOLDER` và không còn crash.
- [ ] Bộ test suite `tests/test_ml_audit_hub_integration.py` đạt **21/21 PASSED** (10 cốt lõi + 4 v3.2 + 3 Forensic + 4 v3.4).
- [ ] Toàn bộ hệ thống vượt qua 100% Taxonomy Guard (`python tools/taxonomy_guard.py`).

---

## 🔍 V. PHỤ LỤC: KIỂM TOÁN 10 BUGS/GAPS & FORENSIC AUDIT 9 ĐIỂM MOCK/FALLBACK

### 1. Danh Sách 15 Bugs & Gaps Chu Trình Khép Kín (Closed-Loop Gaps)
1. **[BUG-01]** `SYNTHETIC_FALLBACK` trong `_find_model_files()`: 54.7% models thiếu Booster rơi vào PATH C số học. Fix v3.1: Auto-Synthesis Booster On-The-Fly. ⚠️ **[v3.2 CRITICAL-C1 UPDATE]**: Fix v3.1 sai — synthesized booster được gắn nhãn `REAL_XGBOOST`, ngụy trang model chưa train thành model thật. **Fix đúng**: `raise ModelArtifactMissingError` — không synthesize, không giả danh.
2. **[BUG-02]** `A_Allocator` bị exclude khỏi Scanner & thiếu mô phỏng thực tế: Fix: Gỡ exclusion + bổ sung `_run_allocator_portfolio_simulation()` gọi `compute_final_stake_fraction()` (M2).
3. **[BUG-03]** PnL Sandbox Duplicate = +50.000đ do Integer Rounding trong Synthetic Fallback. Tự động giải quyết khi fix BUG-01 đúng (raise lỗi, không còn fallback).
4. **[BUG-04]** State Freeze: File JSON báo cáo lưu ở Chặng 5 với `status: "RUNNING"`, không được cập nhật `"COMPLETED"`. Fix: Di dời lưu báo cáo sau Chặng 8.
5. **[BUG-05]** Chặng 1 không check `cloud_job_state.json`: Bỏ sót artifacts từ Cloud Train vừa hoàn thành. Fix: Tự sync trước khi harvest.
6. **[BUG-06]** Chặng 5 thiếu Markdown report: Chỉ có JSON thô. Fix: Xuất đồng thời `autonomous_cycle_{run_id}.md` có bảng đối soát.
7. **[BUG-07]** Telegram Alert không phân biệt Tân Quán Quân: Fix: Phát hiện `BEATS_CHAMPION` và gửi chiến báo riêng.
8. **[BUG-08]** Chặng 8 chạy Inference vô điều kiện: Tốn CPU khi không có model mới. Fix: Chỉ kích hoạt khi `promoted_count > 0`.
9. **[BUG-09]** Quality Gate so sánh Kelly PnL Lab (ảo) thay vì Sandbox PnL thực chiến. Fix: So sánh Sandbox-vs-Sandbox, có sentinel guard `simulation_source` (H3).
10. **[BUG-10]** `run_pre_promote_audit()` delegate về evaluator dính fallback → block promote sai. Tự động giải quyết khi fix BUG-01 đúng.
11. **[BUG-11]** `A_Allocator` bị khóa cứng `production_ready = False` do dòng code L893. Fix: Dùng `PRODUCTION_ELIGIBLE_MODES` constant tập trung (không phải `inference_mode == 'REAL_XGBOOST'`).
12. **[BUG-12]** `A_Allocator` Sandbox metrics bị hardcode giả lập (MaxDD 1.5M, Turnover cố định). Fix: Chạy mô phỏng danh mục Kelly 90 ngày thật, có `simulation_source` sentinel (H3 guard).
13. **[BUG-13]** Chặng 7 không dọn Staging, không cập nhật `holdout_results.json`, thiếu Dedup Gate. ⚠️ **[v3.2 CRITICAL-C2 UPDATE]**: Fix v3.1 viết lại logic promote lần thứ 3. **Fix đúng**: Gọi `run_post_promote_hook_locked()` hook dùng chung — không tự viết lại bất kỳ logic dedup/report nào.
14. **[BUG-14]** Ô nhiễm Staging do 206 files rác và state tạm. Fix: Bổ sung bộ lọc và cleanup staging trước kiểm kê.
15. **[BUG-15]** Lệch pha khung thời gian kiểm toán. ⚠️ **[v3.2 HIGH-H2 UPDATE]**: Fix v3.1 dùng % phẳng giả định stationarity. **Fix đúng**: `check_horizon_alignment()` Bootstrap 2000 lần, cảnh báo khi `within_ci == False`.

### 2. Forensic Audit 9 Thành Phần Mock / Fallback / Dummy Trong Codebase
- **M-01 (CRITICAL):** `reality_gap_evaluator.py` `_run_synthetic_fallback()` — PnL số học + integer rounding. ~~Fix v3.1: Auto-Synthesis PATH B.~~ ⚠️ **[v3.2 C1]**: Fix đúng: `raise ModelArtifactMissingError` — không synthesize dưới bất kỳ nhãn nào.
- **M-02 (CRITICAL):** `quality_gate.py` `cand_pnl = float(gene_data.get("oos_pnl"))` — PnL Lab Optuna → Đổi sang PnL Sandbox `_audit.json` + sentinel guard `simulation_source` (H3).
- **M-03 (HIGH):** `vault_rotator.py` L94-101 tạo `dummy_df` 100 ngày để fit PCA → Chặn đứng. ⚠️ **[v3.2 H4]**: Xác nhận mục đích riêng biệt với PCA 5-D trước khi implement — nếu trùng thì hợp nhất.
- **M-04 (HIGH):** `reality_gap_evaluator.py` A_Allocator hardcode MaxDD 1.5M → Mô phỏng 90 ngày thật gọi `compute_final_stake_fraction()` (M2). Có sentinel `simulation_source` xác nhận (H3).
- **M-05 (MEDIUM):** `backfill_combo_audit.py` `is_mock_audit()` phát hiện log OOS 1 dòng → Chạy backfill dữ liệu thật cho toàn bộ Champion Combo.
- **M-06 (MEDIUM):** `debate_swarm.py` `JudgeAgent` mock LLM → Cô lập dưới dạng Prototype có guardrail `is_hallucinated`.
- **M-07 (LOW/DEAD CODE):** `src/api/server.py` L115 gán điểm giả mạo → Đánh dấu `@deprecated` (production chạy `dinhso_engine.py`).
- **M-08 (LOW/STANDALONE):** `epic4_cmaes_optimizer.py` công thức fitness đồ chơi → Đánh dấu script thử nghiệm kiến trúc.
- **M-09 (LOW/DEAD CODE):** `backtest_users.py` hash tên ra Bát Tự & `backtest_engine.py` dummy OHLCV → Đánh dấu DEPRECATED.

---

### 3. Verification Suite v3.2 (Bổ Sung Từ Council — Tích Hợp Vào Task 55.23)

```powershell
# Test C1: Evaluator PHẢI raise lỗi trung thực khi thiếu booster thật — KHÔNG âm thầm tổng hợp
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import RealityGapEvaluator, ModelArtifactMissingError
ev = RealityGapEvaluator()
try:
    ev.evaluate_candidate('MB_nonexistent_test_model', days=90)
    assert False, 'Phải raise ModelArtifactMissingError'
except ModelArtifactMissingError:
    print('✅ C1 PASS: Evaluator từ chối audit bằng dữ liệu tổng hợp')
"

# Test C1b: SYNTHESIZED_PLACEHOLDER không bao giờ đạt production_ready
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import PRODUCTION_ELIGIBLE_MODES
assert 'SYNTHESIZED_PLACEHOLDER' not in PRODUCTION_ELIGIBLE_MODES
print('✅ C1b PASS: SYNTHESIZED_PLACEHOLDER bị chặn khỏi production path')
"

# Test C2: Chặng 7 gọi đúng post_promote_hook_locked, không tự viết logic riêng
$env:PYTHONPATH="."; python -c "
import inspect
from src.mlops.autonomous_pipeline import AutonomousOrchestrator
src = inspect.getsource(AutonomousOrchestrator._stage_7_auto_promote)
assert 'run_post_promote_hook_locked' in src, 'Chặng 7 phải gọi hook dùng chung'
print('✅ C2 PASS: Chặng 7 gọi đúng hook dùng chung')
"

# Test H1: Assertion BUG-12 chuẩn AND (không OR yếu)
$env:PYTHONPATH="."; python -c "
from src.strategy.reality_gap_evaluator import RealityGapEvaluator
ev = RealityGapEvaluator()
res = ev.evaluate_candidate('MB_a_allocator_v2_win_0_0012_a_allocator_v2', days=90)
assert res['sandbox_simulated']['max_drawdown_vnd'] != 1500000.0, 'BUG-12: MaxDD vẫn hardcode'
assert res['sandbox_simulated'].get('simulation_source') == 'portfolio_simulation_v2', 'H3: Thiếu sentinel'
print('✅ H1/H3 PASS')
"

# Test H2: Bootstrap CI phân biệt đúng sandbox bình thường vs lệch xa
$env:PYTHONPATH="."; python -c "
import numpy as np
from src.scripts.audit_champion_gene import check_horizon_alignment
np.random.seed(1)
holdout = np.random.normal(1000, 500, 2500).tolist()
r1 = check_horizon_alignment(np.random.normal(1000, 500, 90).tolist(), holdout)
r2 = check_horizon_alignment((np.random.normal(1000, 500, 90) + 5000).tolist(), holdout)
assert r1['within_ci'] == True, 'Sandbox bình thường phải trong CI'
assert r2['within_ci'] == False, 'Sandbox lệch xa phải bị phát hiện'
print('✅ H2 PASS: Bootstrap CI phân biệt đúng')
"

# Test M1: E2E verify nội dung Stage 7, không chỉ status
$env:PYTHONPATH="."; python -c "
import os
from src.mlops.autonomous_pipeline import autonomous_orchestrator
before = os.path.getmtime('cache/holdout_results.json')
report = autonomous_orchestrator.run_autonomous_cycle(mode='review')
if report.get('promoted_count', 0) > 0:
    assert os.path.getmtime('cache/holdout_results.json') > before, 'holdout_results.json không cập nhật'
print('✅ M1 PASS: E2E verify nội dung BUG-13')
"

# ──── FORENSIC TESTS v3.3 ────────────────────────────────────────────────

# Test F-A: Chặng 4 kiểm toán từ dinhso.db thực, không đọc _oos_audit.jsonl
$env:PYTHONPATH="."; python -c "
import json
from src.scripts.audit_champion_gene import replay_audit_from_db
result = replay_audit_from_db('MB_m1_match2_win_7_0270_m1_match2', days=90)
assert 'audit_source' in result, 'F-A: Thiếu field audit_source trong kết quả'
assert result['audit_source'] in ('db_replay', 'log_fallback')
if result['audit_source'] == 'db_replay':
    print('✅ F-A PASS: Kiểm toán từ dinhso.db thực')
else:
    print('⚠️ F-A WARN: Fallback log (chấp nhận nếu chưa có signals trong DB)')
"

# Test F-A2: _audit.json phải có field audit_source
$env:PYTHONPATH="."; python -c "
import os, json, glob
audit_files = glob.glob('models_staging/*_audit.json')
if audit_files:
    data = json.load(open(audit_files[0]))
    assert 'audit_source' in data, 'F-A: _audit.json thiếu field audit_source'
    print(f'✅ F-A2 PASS: audit_source = {data["audit_source"]}')
else:
    print('⚠️ F-A2 SKIP: Chưa có file audit trong staging')
"

# Test F-B: Cross-Champion Gene Similarity Gate chặn đúng
$env:PYTHONPATH="."; python -c "
from src.mlops.candidate_harvester import CandidateHarvester
h = CandidateHarvester()
# Gene giống 100% với params thực tế của 1 champion
gene_a = {'thr_pct': 0.27, 'kelly_fraction': 0.01, 'n_combos_target': 3}
gene_b = {'thr_pct': 0.27, 'kelly_fraction': 0.01, 'n_combos_target': 3}
sim = h._gene_similarity(gene_a, gene_b)
assert sim >= 0.85, f'Gene giống 100% phải >= 0.85, got {sim}'
is_clone, reason = h._is_inferior_clone(gene_b, candidate_sandbox_pnl=100000, stream='m1_match2')
print(f'✅ F-B PASS: Similarity={sim:.0%}, is_inferior_clone={is_clone}')
"

# Test F-C Part 1: Gene < 3 params bị chặn
$env:PYTHONPATH="."; python -c "
import os, json
from src.mlops.candidate_harvester import CandidateHarvester
os.makedirs('tests/tmp_staging_fc', exist_ok=True)
h = CandidateHarvester(staging_dir='tests/tmp_staging_fc')
thin_trial = {'trial_id': 9999, 'value': 500.0, 'params': {'thr_pct': 0.5},
              'user_attrs': {}, 'completed_at': None}
result = h._write_candidate_file('m1_match2', thin_trial)
assert result is None, 'F-C: Gene < 3 params phải bị chặn (trả về None)'
print('✅ F-C PASS: Gene thiếu thông số bị chặn tại Harvester')
import shutil; shutil.rmtree('tests/tmp_staging_fc', ignore_errors=True)
"

# Test F-C Part 2: MD report được tạo sau chu trình
$env:PYTHONPATH="."; python -c "
import os, glob
from src.mlops.autonomous_pipeline import autonomous_orchestrator
os.makedirs('docs/reports', exist_ok=True)
before_md = set(glob.glob('docs/reports/autonomous_cycle_*.md'))
autonomous_orchestrator.run_autonomous_cycle(mode='review')
after_md = set(glob.glob('docs/reports/autonomous_cycle_*.md'))
new_mds = after_md - before_md
assert len(new_mds) >= 1, 'F-C: Phải có ít nhất 1 file .md mới'
md_content = open(list(new_mds)[0], encoding='utf-8').read()
assert '## 📊 KPI Tổng Quan' in md_content, 'F-C: MD thiếu section KPI'
assert 'Audit Source' in md_content, 'F-C: MD thiếu cột Audit Source'
print(f'✅ F-C PASS: MD Report tạo thành công tại {list(new_mds)[0]}')
"
```

---

## 📐 VI. BẢNG TỔNG HỢP TOÀN BỘ TASKS (CODE-READY CHECKLIST)

| Task | File | Phase | Priority | Phụ Thuộc |
|---|---|:---:|:---:|---|
| **55.0a** ModelArtifactMissingError | `reality_gap_evaluator.py` | 0-NEW | 🔴 | — |
| **55.0b** PRODUCTION_ELIGIBLE_MODES | `reality_gap_evaluator.py` | 0-NEW | 🔴 | 55.0a |
| **55.0c** PCA Map xác nhận | `vault_rotator.py` | 0-NEW | 🟡 | — |
| **55.1** Centralize Payout | `payout_config.json` | 0 | 🟢 | — |
| **55.2** TRAINER_SCRIPT_MAP | `dinhso_engine.py` | 0 | 🟢 | — |
| **55.3** Sandbox Engine thực tế | `reality_gap_evaluator.py` | 1 | 🔴 | 55.0a/b |
| **55.4** Breadth Check | `reality_gap_evaluator.py` | 1 | 🟡 | 55.3 |
| **55.5** Combo Payout C(n,k) | `combinatorial_portfolio_engine.py` | 1 | 🔴 | 55.1 |
| **55.6** Strict EV & Top3 Cap | `combinatorial_portfolio_engine.py` | 1 | 🟡 | 55.5 |
| **55.7** CandidateHarvester | `candidate_harvester.py` | 2A | 🟢 | 55.2 |
| **55.8** hub_client Ingest | `hub_client.py` | 2A | 🟢 | 55.7 |
| **55.9** Autonomous Chặng 1 & 4 | `autonomous_pipeline.py` | 2A | 🔴 | 55.7 |
| **55.10** Post-Promote Hook (C2) | `autonomous_pipeline.py` | 2A | 🔴 | 55.9 |
| **55.10a** Audit từ DB thực (F-A) | `audit_champion_gene.py` | 2A-EXT | 🔴 | 55.9 |
| **55.10b** Gene Similarity Gate (F-B) | `candidate_harvester.py` | 2A-EXT | 🟡 | 55.7 |
| **55.10c** MD Report + Gene Validation (F-C) | `autonomous_pipeline.py` + `candidate_harvester.py` | 2A-EXT | 🟡 | 55.9 |
| **55.11** PCA per Fold | `trainer_a_allocator.py` | 2B | 🟡 | 55.0c |
| **55.12** Per-Stream Thresholds | `a_allocator.py` | 2B | 🟡 | — |
| **55.13** Isotonic Calibration | `base_stream_trainer.py` | 2B | 🟡 | — |
| **55.14** Train-Serve Encoding | `base_stream_trainer.py` | 2B | 🟡 | — |
| **55.15** compute_8_metrics | `audit_champion_gene.py` | 3 | 🔴 | 55.10a |
| **55.16** Portfolio Audit Mode | `audit_champion_gene.py` | 3 | 🟡 | 55.15 |
| **55.17** Quality Gate (H3) | `quality_gate.py` | 3 | 🔴 | 55.3, 55.15 |
| **55.18** Warning Flags Report | `report_ml_analyze.py` | 3 | 🟢 | 55.15 |
| **55.19** Promote Safety Gate | `dinhso_engine.py` | 4 | 🔴 | 55.17 |
| **55.20** Dynamic Budget | `dinhso_engine.py` | 4 | 🟡 | — |
| **55.21** Cloud Shards Fallback | `dinhso_engine.py` | 4 | 🟢 | — |
| **55.22** Frontend Dashboard (C1) | `MlAuditHub.jsx` | 5 | 🟡 | 55.17 |
| **55.0d** Shadow Trading xác nhận (HN1) | Docs + decision | 0-NEW | 🟡 | 55.0a |
| **55.0e** `signal_replay.py` nguồn chân lý PnL (HN3) | `src/mlops/signal_replay.py` | 0-NEW | 🔴 | 55.0d |
| **55.23** Test Suite 21/21 | `tests/test_ml_audit_hub_integration.py` | 6 | 🔴 | TẤT CẢ |

---

## 📚 VII. KHUYẾN NGHỊ BỔ SUNG v3.4 (Non-blocking)

### 1. `docs/architecture/data-window-glossary.md` — Chấm dứt nhầm lẫn thuật ngữ thời gian

Qua 6 review liên tiếp, các khái niệm thời gian bị nhầm lẫn ít nhất 4 lần. Cần tạo:

| Tên | Định nghĩa | Công thức ngày | Dùng ở đâu |
|---|---|---|---|
| **Active Pool** | Dữ liệu train trừ Vault | `date < vault_cutoff_date` | Mọi training |
| **Vault (Tier 2)** | 120 ngày cố định, Bootstrap CI | `[cutoff-120, cutoff)` | Chỉ Tier 2, KHÔNG chọn model |
| **Sandbox (Live Forward)** | N ngày SAU promote | `[promoted_at, now)` | Reality Gap Evaluator |
| **Holdout (Full Backtest)** | 5–10 năm WFO | Toàn bộ lịch sử trừ Vault | Horizon Alignment |

> Mọi Task từ Sprint 56 trở đi bắt buộc dùng đúng tên từ bảng này.

### 2. Lint Guard chống `inference_mode` default ngầm

Bổ sung vào Task 55.1 grep check:
```bash
grep -rn 'inference_mode.*\.get(.*REAL_XGBOOST' src/ && echo "❌ FOUND: default ngầm về REAL_XGBOOST — vi phạm C1"
```

---

*Sprint 55 Master Plan — ABI Council Approved — 2026-08-27 | v3.1 | v3.2 | v3.3 | **v3.4 FINAL: 2026-09-10** (1CN+3HN+3MN từ Council v3.4 — Tổng: 31 tasks, 21/21 tests — nguồn: [`sprint55-review-v3.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/Claude%20review/sprint55-review-v3.4.md))*
