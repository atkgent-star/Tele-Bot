# Sprint 58 — MB_Top2_Sniper: Chuyển Đổi M1_Top3 → Chuyên Gia Trade Top2

---

## Metadata

| Field | Value |
|---|---|
| **Sprint ID** | Sprint 58 |
| **Stream** | `top2` (MB) |
| **Người yêu cầu** | Quant Trader |
| **Hội đồng** | AI Engineer, ML Engineer, Data Scientist |
| **Ngày tạo** | 2026-10-06 |
| **Status** | REVIEWED v1.1 — chờ user chốt D1–D4 |
| **Champion nguồn** | `MB_m1_top3_win_0_3cd1899` (WFO-certified, hiện ở `retired/legacy_zombies/`) |
| **Champion đích** | `MB_m4_top2` (đề xuất — chờ chốt D1; KHÔNG dùng tên chứa `m1_top2`) |
| **Priority** | P0 – Live Trade Critical |
| **Council Review** | [sprint58-council-review.md](../analysis/features/sprint58-council-review.md) |

---

## Vấn Đề và Phát Hiện Cốt Lõi

### Phân Tích Forensic (Hội Đồng 2026-10-05)

Qua ML Audit độc lập 8 bước, phát hiện:

1. **M1_Top3 là model không gian 1000 (center × 2 số cuối) — alpha nằm ở thành phần 2 số**
   - 60 features, có `center_feat` (0–9) + feature 2 số (`gan`, `freq_30`, `is_shadow_pos_top_2`...)
   - OOS jsonl chỉ ghi `number` 0–99 (mất center) → chấm Top3 = 0 hit, chấm Top2 = có hit
   - Top-1/ngày trade Top2 (×70): WR 3.54% vs base 1%, break-even 1.43%
   - Top-3/ngày: WR 7.8% (không filter) / 8.8% (filter 0.52) vs base 3%

2. **Gene Filter là chìa khóa — nhưng ngưỡng 0.52 bị chọn sau khi nhìn OOS (data snooping)**
   - Không filter: Max DD 4.56M; Filter 0.52: Max DD 1.59M (đứng ngoài 290/734 ngày)
   - Roll 30/60/90d (filter 0.52): +160K / −350K / **−830K**
   - Gene gốc là `thr_pct = 95` (percentile/fold), không phải proba tuyệt đối

3. **⚠️ Alpha đang suy giảm (TEMPORAL_DRIFT 76.2%)**
   - WR nửa sau 1.36% < break-even 1.43%; Roll-90d top-1: −2.61M, 0/87 hit
   - OOS là của fold model; artifact cuối train tới 2026-07-30 → forward thật chỉ từ 2026-07-31

4. **Fail pattern của các Top2 cũ**: Overfitting — Center_Digit tự tin Center_Digit sai
   - M1_Top2 −248 / −1775, M2_Top2 −528, M3_Top2 +102 đều âm khi chấm lại
   - Giả thuyết: `Top2Trainer` dùng `HierarchicalStreamTrainer` với macro group giả (`num % 3`)

5. **Rủi ro tích hợp**: champion đang ở `retired/legacy_zombies/`, header `stream: top3`;
   `model_inference.py` kích hoạt model bằng substring → tên `m1_top2_sniper` kích hoạt nhầm `m1_top2`

---

## Mục Tiêu Sprint

| # | Mục tiêu | Chỉ số đo lường |
|---|---|---|
| G0 | Xác minh alpha còn sống trên forward thật | Forward Gate PASS + 30 ngày Shadow |
| G1 | Giữ không gian 1000, gộp xác suất về Top2 | `P(xy)` marginalized, stream=top2, payout ×70 |
| G2 | Tự động ra số trade khi đủ điều kiện Gene | `P(xy) >= thr` (thr chọn bằng nested WFO) |
| G3 | Tích hợp vào Live Inference Pipeline | Leaderboard hiển thị đúng, Telegram gửi signal |
| G4 | Drift Detection và Retrain Challenger | CUSUM/SPRT hit-rate vs break-even + PSI/KL |
| G5 | Không ảnh hưởng các Champion Top2 hiện tại | Regression tests 100% Green, 0 va chạm tên |

---

## Kiến Trúc Giải Pháp

```
[Feature Space: FeatureEngineer.build_3digit_dataset()]
     ↓ (1000 rows/ngày = center × 2 số, target is_top_3)
[BaseStreamTrainer phẳng — KHÔNG Hierarchical]
     ↓
[Top2Marginalizer: P(xy) = 1 − Π_c (1 − p(c,xy))]
     ↓ (100 số/ngày)
[Nested WFO Gene Search — objective = Top2 PnL ×70]
     ↓ (thr chọn trên fold train, chấm trên fold sau)
[Forward Gate + 30d Shadow]
     ↓ PASS
[CIOConfidenceAdvisor — P_abs recalibration]
     ↓
[db_persistence → model_signals table]
     ↓
[Telegram notification → Live Trade]

[Drift Sentinel — 20:15 hằng ngày (sau job 20:00)]
     ↓ (CUSUM/SPRT hit-rate, PSI proba, B3 KL)
[Retrain Challenger → thay thế CHỈ KHI thắng Incumbent 90d]
```

---

## Epic 0 — Forward Validation Gate (Ngày 0, BẮT BUỘC trước mọi Epic)

### S58-0a: Resurrect có kiểm soát + Reproduce OOS

- Copy `MB_m1_top3_win_0_3cd1899.*` từ `retired/legacy_zombies/` vào `.abi_cache/tmp/s58_sandbox/` (KHÔNG vào root `models_champion/`)
- Chạy lại inference artifact trên features hiện tại → so khớp với OOS jsonl (feature parity `v2.5_wfo`)
- Ghi lại `center` + `number3` cho mỗi dòng (vá lỗ hổng mất center digit)

### S58-0b: Forward Test thật (2026-07-31 → hôm nay)

- Chấm artifact cuối (không phải fold model) theo Top2 ×70, top-1 và top-3, có/không gene filter
- So sánh 2 cách gộp: `1 − Π(1 − p)` vs `max_c`

**Gate (PASS mới sang Epic 1)**:
- [ ] Reproduce OOS lệch < 1% số dòng
- [ ] Forward hit-rate không thấp hơn break-even 1.43% có ý nghĩa thống kê (one-sided binomial, p < 0.10)
- [ ] Nếu FAIL → chuyển thẳng sang Epic 1 Track B (retrain) và giữ Shadow, KHÔNG trade thật

---

## Epic 1 — Trainer Migration (Ngày 1)

### S58-1: Tạo TrainerTop2Sniper kế thừa từ TrainerTop3 (không gian 1000)

**File tạo mới**: `src/strategy/trainers/trainer_top2_sniper.py`
**File tạo mới**: `src/strategy/top2_marginalizer.py`

Đặc điểm thiết kế (v1.1):
- Kế thừa `TrainerTop3` → dùng `build_3digit_dataset()`, target `is_top_3` (giữ nguồn alpha)
- `STREAM_NAME = "top2"` cho metadata/payout; module = `m4` (chờ D1)
- Override hàm chấm điểm gene: marginalize → chấm theo Top2 ×70 (KHÔNG chấm Top3)
- Gene search thêm `marg_method ∈ {noisy_or, max}` và `k_numbers ∈ {1, 3}`
- `get_min_pnl_to_promote() = 0.0`
- Threshold chọn bằng nested WFO, lưu dạng **percentile của P(xy)** + giá trị tuyệt đối tham chiếu

**3 Track huấn luyện (Champion/Challenger)**:
| Track | Cấu hình | Vai trò |
|---|---|---|
| A | Artifact 3cd1899 + marginalizer (không retrain) | Baseline / Incumbent |
| B | TrainerTop3 phẳng retrain dữ liệu tới hôm nay + marginalizer | Challenger chính |
| C | BaseStreamTrainer phẳng trên `is_top_2` (100 số) | Control — kiểm chứng giả thuyết Hierarchical |

**DoD**:
- [ ] trainer_top2_sniper.py + top2_marginalizer.py tạo thành công
- [ ] Metadata: `stream=top2`, `train_space=1000`, `train_target=is_top_3`, `eval_target=top2`
- [ ] Unit test marginalizer: tổng hợp đúng 1000 → 100, P(xy) ∈ [0, 1]
- [ ] Unit test: test_trainer_top2_sniper_init() pass

---

### S58-2: Đăng ký trainer_top2_sniper vào hệ thống autotrain

**Files cần sửa** (điểm tích hợp đã kiểm chứng trong code):

1. `autotrain_config.json` — thêm `m4_top2` vào selected_models và models list
2. `src/scripts/runtime_coordinator.py` — ánh xạ `m4_top2` → TrainerTop2Sniper
3. `src/pipeline/model_inference.py` — thêm `m4` vào vòng `for mod in [...]` (L91, L115); load marginalizer cho `m4_top2`
4. `src/mlops/model_registry.py` — xác nhận glob `*_{module}_{stream}_win_*` (L321) nhận `m4_top2`

**DoD**:
- [ ] autotrain_config.json có m4_top2
- [ ] Trainer class được ánh xạ đúng trong coordinator
- [ ] Test chống va chạm: `m4_top2` KHÔNG kích hoạt `m1_top2/m2_top2/m3_top2` và ngược lại
- [ ] py_compile 4 files không lỗi

---

## Epic 2 — Train và Promote Champion (Ngày 1-2)

### S58-3: Chạy Local Train đầu tiên

**Lệnh train**:
```
python -m src.strategy.trainers.trainer_top2_sniper --module m4 --budget 7200 --loops 3
```

**Tiêu chí Gate (Two-Tier, chấm theo Top2 ×70)**:
- Tier 1 (Inner nested WFO): PnL > 0 ở >= 7/10 validation blocks
- Tier 2 (Vault Holdout 180d gần nhất, không dùng để chọn thr): hit-rate > 1.43% và PnL > 0
- Tier 3 (Recency): Roll-90d PnL >= 0 — chặn model đã mất alpha

**Warm-Start**: Load gene từ 3cd1899 (`max_depth=6, lr≈0.089, ...`) làm seed Optuna (nếu `is_warm_start_safe()` = True)

**DoD**:
- [ ] Champion mới: MB_m4_top2_win_*.json + *.joblib
- [ ] Metadata: `stream=top2`, `train_space=1000`
- [ ] Threshold được chọn bằng nested WFO (có log fold-by-fold)
- [ ] oos_pnl > 0 trong *_threshold.json (tính theo ×70)
- [ ] audit_champion_gene.py → PASS

---

### S58-4: ML Audit 8 bước độc lập trước khi promote

| # | Chỉ số | Ngưỡng pass |
|---|---|---|
| 1 | Net PnL (OOS, ×70) | > 0 VND |
| 2 | Hit-rate (Gene-filtered) | > break-even 1/70 = 1.43% (top-1) hoặc 4.29% (top-3) |
| 3 | Max Drawdown VND | < 2,000,000 VND (stake 30K/số) |
| 4 | Vốn thực bỏ (100 ngày) | < 9,000,000 VND |
| 5 | Vốn luân chuyển | > 0 |
| 6 | ROI (OOS) | > 0% |
| 7 | ROE | > 0% |
| 8 | DSR (Deflated Sharpe, tính số trial Optuna) | >= 0.95 |
| 9 | Temporal drift (WR nửa sau vs nửa đầu) | giảm < 50% |

**DoD**:
- [ ] audit_source: "oos_jsonl" — không dùng synthetic
- [ ] Tất cả 8 chỉ số PASS
- [ ] status: "PASS" trong _audit.json
- [ ] Không có flag SYNTHESIZED_PLACEHOLDER

---

### S58-5: Promote vào models_champion/ và đăng ký Trade

Sau khi audit PASS:
1. Copy artifacts vào models_champion/ (ghi `lineage.resurrected_from` nếu là Track A)
2. Cập nhật config/trade_champions.json (`enabled: true`, `stream: "top2"`, `mode: "SHADOW"`)
3. Cập nhật cache/holdout_results.json
4. Trigger CIO recalibration: P_abs tự động tính lại từ OOS (`_infer_breakeven` = 1/70)
5. **Shadow 30 ngày (hoặc đủ 20 lệnh)** → chuyển `mode: "LIVE"` chỉ khi Shadow PnL >= 0 (chờ chốt D3)

**DoD**:
- [ ] Champion xuất hiện trên Leaderboard với nhãn SHADOW/LIVE
- [ ] today_status = TRADE hoặc NO_TRADE (không phải WAITING)
- [ ] p_abs được gán từ CIOConfidenceAdvisor (không hardcode)
- [ ] Shadow ghi DB nhưng KHÔNG tính vào vốn thật

---

## Epic 3 — Live Inference Integration (Ngày 2)

### S58-6: Cập nhật model_inference.py nhận diện top2_sniper

**File sửa**: `src/pipeline/model_inference.py`

Luồng inference `m4_top2`:
1. Dự đoán 1000 dòng (`build_3digit_dataset` của ngày mai)
2. `Top2Marginalizer` gộp về 100 số → `P(xy)`
3. Lấy top-k (k theo gene) và so ngưỡng

Logic trade Gene-filtered:
- `P(xy) >= thr`: ghi PENDING (hoặc SHADOW nếu mode=SHADOW)
- `P(xy) < thr`: ghi NO_TRADE + reason `"proba_below_gene_threshold"`
- Payout: Top2 **×70** (stake 1 → nhận 70)

**DoD**:
- [ ] model_inference.py xử lý đúng `m4_top2` + marginalizer
- [ ] NO_TRADE được ghi với reason cụ thể
- [ ] Payout = 70 (assert trong test)
- [ ] Unit test test_top2_sniper_inference() pass

---

### S58-7: Cập nhật Telegram Notification

Format tin nhắn:
```
Tin nhắn TRADE:
🎯 MB_Top2_Sniper Signal
Số: {number} | Xác suất: {proba:.1%}
Gene Threshold: {thr_pct:.1%}
Chế độ: SNIPER (chỉ trade khi đủ điều kiện)

NO_TRADE: KHÔNG gửi tin riêng — gom 1 dòng vào bản tin tổng hằng ngày:
🛡️ Top2 Sniper: Đứng ngoài ({proba:.1%} < {thr:.1%})
```

**DoD**:
- [ ] Telegram gửi đúng format khi TRADE (gắn nhãn [SHADOW] nếu chưa LIVE)
- [ ] NO_TRADE chỉ xuất hiện trong bản tin tổng, không spam
- [ ] Taxonomy 0 vi phạm

---

## Epic 4 — Drift Detection và Auto-Retrain (Ngày 3)

### S58-8: Top2SniperDriftSentinel — Giám sát Data Shift

**File tạo mới**: `src/strategy/top2_sniper_drift_sentinel.py`

4 chỉ số Drift (v1.1 — có cơ sở thống kê, vì 30 lệnh × p≈3.5% chỉ ≈ 1 hit):

| Chỉ số | Cơ chế đo | Ngưỡng kích hoạt |
|---|---|---|
| Hit-rate CUSUM | CUSUM/SPRT: H0 p = baseline OOS vs H1 p = 1.43% (break-even) | Vượt ngưỡng SPRT → RETRAIN |
| Rolling Binomial 120d | Binomial test hit-rate 120d vs break-even | p < 0.10 kém hơn break-even → AUTO-PAUSE (về SHADOW) |
| Proba Distribution Shift | PSI của `P(xy)` top-k 30d vs OOS | PSI > 0.25 → WARNING |
| Feature Distribution Shift | KL-divergence (tái dùng `B3_CircuitBreaker._compute_kl_divergence`) | KL-div > 0.15 → ALERT |

**Schedule**: 20:15 hằng ngày (sau job `daily_ingestion_and_inference_2` 20:00) — kết quả áp dụng cho phiên kế tiếp
**Cooldown**: 7 ngày giữa các lần auto-retrain
**Retrain = Challenger**: model mới chỉ thay thế khi thắng Incumbent trên forward 90 ngày (PnL và DSR); nếu thua → giữ Incumbent, ghi log
**Retrain window**: rolling 5 năm + sample weight theo độ mới (half-life ~ 365 ngày, đưa vào gene search)

**DoD**:
- [ ] check_all() trả về report đúng format JSON
- [ ] SPRT/CUSUM có unit test với chuỗi giả lập (alpha sống / alpha chết)
- [ ] AUTO-PAUSE chuyển mode về SHADOW đúng
- [ ] trigger_cloud_retrain() gọi được Cloud Train API (tuân thủ Payload Guard 50MB)
- [ ] Challenger gate: không thay thế khi thua Incumbent
- [ ] Cooldown 7 ngày hoạt động đúng

---

### S58-9: Tích hợp Sentinel vào dinhso_engine.py scheduler

**File sửa**: `src/dinhso_engine.py`

Thêm scheduled job id="top2_sniper_drift_check", cron hour=20, minute=15.
Alert Telegram khi trigger retrain hoặc AUTO-PAUSE.

**DoD**:
- [ ] Scheduler job đăng ký đúng (không trùng ID với jobs khác)
- [ ] Job chạy đúng 20:15 mỗi ngày (sau job inference 20:00)
- [ ] Alert Telegram khi trigger retrain
- [ ] Không duplicate job

---

### S58-10: API Endpoint /api/top2-sniper/drift-report

**File sửa**: `src/dinhso_engine.py`

Response format:
```json
{
    "model": "MB_m4_top2",
    "mode": "SHADOW",
    "last_checked": "2026-10-06T20:15:00",
    "hitrate_120d": 0.035,
    "hitrate_oos_baseline": 0.0354,
    "breakeven_hitrate": 0.0143,
    "sprt_llr": -0.42,
    "binom_p_value": 0.61,
    "psi_proba_30d": 0.08,
    "b3_kl_div": 0.08,
    "drift_status": "STABLE",
    "retrain_triggered": false,
    "cooldown_days_remaining": 0
}
```

drift_status in ["STABLE", "WARNING", "AUTO_PAUSED", "RETRAIN_TRIGGERED"]

**DoD**:
- [ ] Endpoint trả HTTP 200 với đúng format
- [ ] drift_status in 3 trạng thái hợp lệ
- [ ] Frontend có thể poll endpoint

---

## Epic 5 — Frontend Dashboard (Ngày 3-4)

### S58-11: Badge SNIPER MODE trên Leaderboard.jsx

**File sửa**: `src/frontend_app/src/components/Leaderboard.jsx`

- Hiển thị badge "🎯 SNIPER" cho model có "sniper" trong tên
- Badge drift: STABLE=xanh, WARNING=vàng, RETRAIN_TRIGGERED=đỏ
- Tooltip: "Chỉ trade khi đủ điều kiện Gene"

**DoD**:
- [ ] Badge hiển thị đúng cho model sniper
- [ ] Drift status badge đúng màu
- [ ] Vite build exit 0

---

### S58-12: Panel Drift Monitor trong MlAuditHub.jsx

**File sửa**: `src/frontend_app/src/components/MlAuditHub.jsx`

Nội dung panel:
- WinRate chart (30d rolling vs OOS baseline)
- KL Divergence gauge
- Last retrain timestamp
- "Manual Retrain" button → POST /api/cloud-train/trigger

**DoD**:
- [ ] Panel render không lỗi
- [ ] Chart hiển thị dữ liệu từ /api/top2-sniper/drift-report
- [ ] Manual Retrain button trigger đúng API

---

## Testing Matrix

| Test file | Cases | Mục tiêu |
|---|---|---|
| tests/test_sprint58_top2_sniper.py | 12 | TrainerTop2Sniper init, train, promote, chống va chạm tên m4 vs m1/m2/m3 |
| tests/test_top2_marginalizer.py | 5 | 1000→100, noisy_or vs max, biên [0,1], thiếu center |
| tests/test_drift_sentinel.py | 8 | SPRT/CUSUM, Binomial 120d, PSI, cooldown, Challenger gate |
| tests/test_top2_sniper_inference.py | 6 | Inference + marginalizer, NO_TRADE, SHADOW, payout ×70 |

**E2E Scenarios**:
- Epic 0: Forward test artifact 3cd1899 (2026-07-31 → hôm nay) ra báo cáo GO/NO-GO
- Train + Promote: MB_m4_top2_win_*.json xuất hiện trong models_champion/, mode=SHADOW
- Daily inference P(xy) >= thr: Signal PENDING/SHADOW ghi vào DB
- Daily inference P(xy) < thr: NO_TRADE ghi với reason
- Chuỗi giả lập "alpha chết": SPRT trigger retrain + AUTO-PAUSE về SHADOW
- Challenger thua Incumbent: KHÔNG thay thế

---

## Requirement Contract

Xem file: `docs/planning/requirement-contract-sprint58-top2-sniper.json`

| AC | Backend Evidence | API Evidence | Frontend Evidence |
|---|---|---|---|
| AC-1: stream=top2, train_space=1000 | trainer_top2_sniper.py metadata | GET /api/leaderboard → stream=top2 | Leaderboard hiển thị "top2" |
| AC-2: Gene-filtered trade | model_inference.py: `P(xy) >= thr` sau marginalizer | GET /api/champion/{id} → thr | NO_TRADE badge khi không đủ điều kiện |
| AC-3: Drift → Retrain Challenger | DriftSentinel SPRT/CUSUM | GET /api/top2-sniper/drift-report → retrain_triggered | Dashboard drift panel |

---

## Rủi Ro và Biện Pháp

| Rủi ro | Mức độ | Biện pháp |
|---|---|---|
| Alpha đã chết (Roll-90d −2.61M, drift 76%) | **CRITICAL** | Epic 0 Forward Gate + 30 ngày Shadow trước LIVE |
| Data snooping ngưỡng 0.52 | HIGH | Nested WFO, holdout 180d không dùng để chọn thr |
| Champion mới kém hơn artifact gốc | MEDIUM | Champion/Challenger 3 Track (A/B/C) |
| is_warm_start_safe() fail → train từ đầu chậm | LOW | Cho phép cold start, budget 7200s |
| Va chạm tên kích hoạt nhầm `m1_top2` | HIGH | Module `m4`, test chống va chạm substring |
| Drift sentinel false-positive → retrain vô nghĩa | MEDIUM | SPRT/CUSUM thay WR 30d + Cooldown 7 ngày |
| Payout nhầm | HIGH | Unit test assert payout Top2 = 70 |
| OOS jsonl mất center digit → không audit được | MEDIUM | Writer OOS ghi thêm `center`, `number3` |

---

## Files Sẽ Được Tạo/Sửa

### Tạo mới
- src/strategy/trainers/trainer_top2_sniper.py
- src/strategy/top2_marginalizer.py
- src/strategy/top2_sniper_drift_sentinel.py
- tests/test_sprint58_top2_sniper.py
- tests/test_top2_marginalizer.py
- tests/test_drift_sentinel.py
- tests/test_top2_sniper_inference.py
- docs/planning/requirement-contract-sprint58-top2-sniper.json

### Sửa đổi
- autotrain_config.json — thêm m4_top2
- src/scripts/runtime_coordinator.py — ánh xạ m4_top2
- src/mlops/model_registry.py — xác nhận glob m4_top2
- src/pipeline/model_inference.py — thêm module m4 + marginalizer
- src/dinhso_engine.py — scheduler job + API endpoint
- src/notifications/telegram_notifier.py — format SNIPER
- src/frontend_app/src/components/Leaderboard.jsx — SNIPER badge
- src/frontend_app/src/components/MlAuditHub.jsx — Drift Monitor panel
- config/trade_champions.json — thêm champion mới sau promote

---

## Lộ Trình Thực Hiện

Ngày 0 (S58-0a, S58-0b): Forward Validation Gate — quyết định GO/NO-GO

Ngày 1 (S58-1 đến S58-5): Foundation + Train + Promote (vào SHADOW)
  Sáng: Tạo TrainerTop2Sniper, đăng ký autotrain
  Chiều: Local Train (budget 2h), Audit 8 bước
  Tối: Promote champion, kiểm tra Leaderboard

Ngày 2 (S58-6 đến S58-7): Live Inference Integration
  Sáng: Patch model_inference.py, test NO_TRADE logic
  Chiều: Telegram format, E2E inference test

Ngày 3 (S58-8 đến S58-10): Drift Sentinel
  Sáng: DriftSentinel class + unit tests
  Chiều: scheduler job, API endpoint

Ngày 4 (S58-11 đến S58-12): Frontend + QA Pro
  Sáng: Leaderboard badge, MlAuditHub drift panel
  Chiều: QA Pro 10-Layer, Release

---

## Definition of Done (DoD)

- [ ] D0: Epic 0 Forward Gate có báo cáo GO/NO-GO
- [ ] D1: MB_m4_top2_win_*.json tồn tại trong models_champion/ với stream=top2, train_space=1000
- [ ] D2: Daily inference chỉ ra số khi P(xy) >= thr (thr từ nested WFO)
- [ ] D3: DriftSentinel chạy 20:15 không crash
- [ ] D4: QA Pro 10 Tầng — tất cả layers GREEN
- [ ] D5: Unit tests >= 30 passed (thêm marginalizer + chống va chạm tên)
- [ ] D6: Vite build exit 0, 0 Taxonomy violations
- [ ] D7: Telegram nhận tín hiệu [SHADOW] ngày đầu tiên
- [ ] D8: SPRT/CUSUM trigger retrain + AUTO-PAUSE hoạt động; Challenger gate chặn model kém
- [ ] D9: Payout Top2 = ×70 ở mọi tầng (backend, API, frontend)

---

*Sprint 58 Master Blueprint — Hội Đồng AI/ML/DS — 2026-10-06*
