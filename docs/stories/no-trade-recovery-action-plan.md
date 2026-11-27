# Action Plan — Khôi Phục Tạo Số Trade Có Hiệu Quả (No-Trade Recovery)

## Metadata
- **Mục tiêu cốt lõi (Core goal):** Hệ thống phát lại số trade hằng ngày **chỉ từ model có edge được kiểm chứng**, không mở lại model lỗ, không phá kỷ luật Fail-Closed.
- **Ngày lập:** 2026-11-21 · **Trạng thái:** COMPLETED (Option 1 đã triển khai & xác minh 39/39 tests + Taxonomy Guard PASS)
- **Tài liệu liên quan:** [ml-e2e-recovery-certification.md](../reports/ml-e2e-recovery-certification.md) · [RELEASE_NOTES_v2.17.0.md](../releases/RELEASE_NOTES_v2.17.0.md) · [trade_champions.json](../../config/trade_champions.json)
- **Quy tắc:** Không ghi đè file Master; mọi sửa `.brain`/config theo Smart Diff; backup trước khi đổi config.

---

## 1. Phán quyết hội đồng (Council Review)

### 1.1 Xác nhận (đã kiểm chứng bằng dữ liệu)
| # | Phát hiện | Bằng chứng |
|---|---|---|
| F1 | `p_abs` trong `_threshold.json` (0.5746 / 0.5582 / 0.5795) **cao hơn `p_max` thực** của model (0.51–0.55) → Sandbox 90d ra 0 lệnh → bị FAIL + quarantine hàng loạt | `*_audit.json` của win_7_0270, win_337_0392, win_15_0129: `trades=0, pnl=0` |
| F2 | `CIOConfidenceAdvisor` bỏ OOS của model `FAIL` → `n_trades=0` → `p_abs=1.0` (khóa vĩnh viễn, tự củng cố) | `cache/cio_confidence_thresholds.json` |
| F3 | `resolve_p_abs()` có `floor_safe = cio ≥ 0.95×champion_p_abs` → kể cả CIO tính lại đúng vẫn bị ép về giá trị cũ | `model_inference.py` ~L773 |
| F4 | 3 Portfolio ghim cứng `candidate_id` combo2 đã bị quarantine → `COMPONENT_HEALTH_FAIL` | `PF_MB_*_portfolio.json`, `portfolio_executor.py` |
| F5 | `hub_client` báo `Candidate staging collision: a_allocator_latest.json`; ~63 ZIP retry trùng (~6 GB); 3 shard cloud đều `NO_CANDIDATE` | `cloud_job_state.json`, `models/cloud_artifacts/` |
| F6 | `notifications.py` đếm "Swarm Active" bằng glob thô, bỏ qua quarantine | báo cáo ghi 5/7 trong khi thực tế 0 |

### 1.2 Phản biện hội đồng — CẢNH BÁO QUAN TRỌNG (chưa được coi là kết luận)
Phân tích trước đã đề xuất "phục hồi nhóm Champion lãi trên 74 ngày OOS". Hội đồng **không chấp nhận nguyên trạng** vì:

1. **Data-snooping / winner's curse:** chọn top ~5 trong 22 model **trên chính cùng cửa sổ 74 ngày** → lãi `+0.6M…+0.86M` có thể chỉ là may mắn. Với xác suất ngẫu nhiên, trong 22 model luôn có vài model "lãi". Cùng lúc, chứng nhận Wave 5 (120d holdout, forward WFO sạch) kết luận **ap_lift ≈ +0.001, không có alpha**. Hai kết quả mâu thuẫn → phải giải quyết bằng bằng chứng, không bằng niềm tin.
2. **Mức lãi nhỏ so với nhiễu:** 74 lệnh, hit-rate 40–43% vs hòa vốn 28.75%. Độ lệch chuẩn của hit-rate với n=74 ≈ 5.7% → cần kiểm định khoảng tin cậy, không đủ để kết luận edge.
3. **PnL Portfolio Live (+1.9M…+5.0M)** bị chi phối bởi vài ngày thắng lớn (08–11/11: ~+4.1M). 30 ngày gần nhất `pa3` chỉ +1.79M, `x7` +0.3M, và chuỗi 12–18/11 thua liên tiếp. Chưa chứng minh bền vững.
4. **Live 30d của lớp model đơn:** `m1_match2` PnL âm, `m3_match2` WR 22.7% → không hỗ trợ việc "mở lại" m1/m3 vô điều kiện.
5. **Không nới lỏng gate để "có số":** mục tiêu là *số có hiệu quả*, không phải *có số*. Ngày NO_TRADE là kết quả hợp lệ nếu không có edge.

**Kết luận hội đồng:** Nguyên nhân "không ra số" là **lỗi hạ tầng gate (F1–F4)** — cần sửa. Nhưng việc **mở lại model nào** chỉ được quyết định sau khi qua **Cổng kiểm chứng độc lập (Phase 1)**. Chấp nhận kết cục "chỉ 0–2 model được mở" hoặc "vẫn NO_TRADE" nếu dữ liệu không đủ.

---

## 2. Action Plan theo Phase

### Phase 0 — Chuẩn bị an toàn (không đổi hành vi live)
| Task | Nội dung | Done khi |
|---|---|---|
| 0.1 | Backup `config/trade_champions.json`, `cache/cio_confidence_thresholds.json`, `PF_MB_*_portfolio.json`, `models_champion/quarantine/` manifest vào `.abi_cache/tmp/backup-no-trade-recovery/` | file backup tồn tại + hash |
| 0.2 | Ghi nhận baseline: số ngày NO_TRADE, PnL theo stream (đã có trong báo cáo) | snapshot JSON |
| 0.3 | Viết test hồi quy trước khi sửa (xem §4) | test đỏ đúng bug F1–F6 |

### Phase 1 — Cổng kiểm chứng độc lập (QUYẾT ĐỊNH model nào được sống)
Mục đích: loại bỏ ảo giác chọn-lọc ở §1.2.
| Task | Nội dung | Tiêu chí |
|---|---|---|
| 1.1 | **Split-sample:** chọn model trên nửa đầu OOS (07/09→13/10), đo **chỉ** trên nửa sau (14/10→19/11) và ngược lại (2-fold). Dùng top-k theo `thr_pct` của Gene, **không** dùng p_abs hỏng | model phải dương **cả 2 nửa** |
| 1.2 | **Kiểm định thống kê:** hit-rate/bet vs 28.75% (binomial one-sided), hiệu chỉnh đa so sánh (Bonferroni/BH trên 22 model); bootstrap theo khối ngày cho PnL | p-hiệu chỉnh ≤ 0.10 **hoặc** lower-bound 90% PnL > 0 |
| 1.3 | **Forward shadow 14 ngày** (paper, stake 0) cho model qua 1.1–1.2, ghi vào DB tag `[SHADOW-RECOVERY]` | PnL shadow > 0 và hit-rate ≥ 33% sau ≥ 14 ngày |
| 1.4 | Chạy lại cùng quy trình cho 3 Portfolio với đầu vào match2 (thay combo2 cũ), tách PnL trừ 3 ngày thắng lớn để kiểm tra độ bền | PnL dương khi loại top-3 ngày |
| 1.5 | Quarantine bổ sung `MB_match2_win_793_114737` (−910k) và `MB_match2_win_320_114786` (−502k) đang “UNQUAR+SAFE” dù lỗ trên OOS | không còn model lỗ ở trạng thái sống |

**Quyết định:** chỉ model qua 1.1+1.2 được vào Phase 3 ở chế độ **SHADOW**; chỉ qua 1.3 mới lên LIVE. Nếu 0 model qua → giữ NO_TRADE, chuyển sang R&D (Phase 5).

### Phase 2 — Sửa lỗi hạ tầng gate (làm được độc lập với Phase 1)
| Task | File | Thay đổi | Test |
|---|---|---|---|
| 2.1 | threshold/tính `p_abs` | Tính `p_abs_oos_p10` **từ phân phối dự đoán thật của chính model** trên OOS; cấm copy giữa model; validator: `p_abs ≤ p99(p_pred)` nếu không → cảnh báo, không dùng | model có `p_abs > p_max` bị từ chối nạp |
| 2.2 | `reality_gap_evaluator.py` | Sandbox mà `trades==0` do p_abs → trạng thái `INCONCLUSIVE` (không FAIL, không auto-quarantine); re-run không p_abs hoặc p_abs đã hiệu chỉnh | audit không giết model vì 0 lệnh |
| 2.3 | `daily_champion_auditor.py` / `audit_champion_gene.py` | So `recorded` vs `audited` trên **cùng cửa sổ/ n_trades**; chênh cửa sổ → WARN. Chỉ FAIL khi `audited.pnl ≤ 0` hoặc DSR không đạt | model `audited>0` không bị auto-quarantine |
| 2.4 | `cio_confidence_advisor.py` | Khi thiếu mẫu: **không ghi đè** sang 1.0 nếu đã có p_abs hợp lệ; giữ giá trị cũ + gắn `stale`; chỉ block khi không có nguồn nào | không còn deadlock tự củng cố |
| 2.5 | `model_inference.resolve_p_abs` | Bỏ/chỉnh `floor_safe 0.95×` khi champion_p_abs đã bị validator 2.1 xác nhận là sai; log rõ nguồn | test 2 kịch bản |
| 2.6 | `portfolio_executor` / `PF_*_portfolio.json` | Component resolve qua `ModelRegistry` (SSoT) thay vì ghim `candidate_id`; component thiếu → **degrade từng nhánh** (bỏ nhánh combo, giữ match2), không tắt cả PA | PA vẫn chạy khi 1 component không an toàn |
| 2.7 | `hub_client.py` | Thêm `a_allocator_latest.json` vào `NON_CANDIDATE_NAMES`; dedupe ZIP retry; dọn ~6 GB artifact trùng sau khi xác nhận (xóa cần user OK) | job thoát `ARTIFACT_PENDING` |
| 2.8 | `notifications.py` | Đếm Swarm Active qua `ModelRegistry`; hiển thị lý do NO_TRADE theo stream (quarantine / p_abs / EV âm) | báo cáo khớp thực tế |
| 2.9 | `trade_champions.json` | Chỉ thêm `m2_match2` vào `selected_models` **nếu** qua Phase 1 | — |

> Giữ nguyên Cloud Train Payload Guard (`<50MB/file`, `<500MB`, cấm `.jsonl/.db`) theo `.agents/AGENTS.md`.

### Phase 3 — Phục hồi có kiểm soát
1. Re-audit v2 (`as_of` = ngày chạy, `REAL_XGBOOST`, `ONCE_PER_DAY`) cho model qua Phase 1 → ghi `_audit.json` hợp lệ.
2. Chuyển từ `quarantine/` về `models_champion/` **theo từng model**, qua `PromotionGate` (không copy tay), kèm `_preprocessing.json`/`_activation.json` nếu thiếu.
3. Chế độ **SHADOW** (stake 0) ≥ 14 ngày → LIVE với stake nhỏ (1 HĐ), tăng dần theo Kelly cap hiện có.
4. B2 Calibrator: kiểm tra prior `w=3.17` không ép EV dương thành âm cho model đã qua kiểm chứng (so sánh calibrated vs hit-rate thực).

### Phase 4 — Bảo vệ hiệu quả dài hạn (Guardrails)
| Cơ chế | Quy tắc |
|---|---|
| Kill-switch hiệu quả | Live rolling 20 ngày: PnL < −X hoặc hit-rate < 25% → tự về SHADOW |
| Kiểm tra gate lành mạnh | Job hằng ngày cảnh báo nếu `p_abs > p99(p_pred)` hoặc CIO `n_trades` rơi về 0 |
| Cảnh báo "ngày không số" | Nếu ≥ 3 ngày liên tiếp NO_TRADE toàn hệ thống → báo SYS_LOG kèm nguyên nhân từng stream |
| Chống chọn-lọc | Mọi promotion bắt buộc có split-sample + hiệu chỉnh đa so sánh (đưa Phase 1.1–1.2 vào `PromotionGate`) |

### Phase 5 — Nếu 0 model qua Phase 1 (nhánh R&D)
Giữ Fail-Closed. Mở sprint Feature Space mới theo khuyến nghị của certification (Fourier/GARCH/regime vectors), train lại forward WFO; Cloud Train hiện tại (3 shard `NO_CANDIDATE`) đã xác nhận cần đổi feature chứ không phải thêm trial.

---

## 3. Thứ tự & phụ thuộc

```mermaid
flowchart LR
  P0[Phase 0 Backup + test đỏ] --> P2[Phase 2 Sửa gate hạ tầng]
  P0 --> P1[Phase 1 Cổng kiểm chứng]
  P2 --> P3[Phase 3 Phục hồi SHADOW]
  P1 -->|qua cổng| P3
  P1 -->|0 model qua| P5[Phase 5 R&D]
  P3 --> P4[Phase 4 Guardrails]
```

Phase 1 và Phase 2 chạy song song; Phase 3 cần cả hai.

## 4. Tiêu chí nghiệm thu (Definition of Done)
- [ ] Không còn model nào có `p_abs > p99(p_pred)` được nạp live.
- [ ] Audit không còn auto-quarantine do `trades==0` hoặc lệch cửa sổ.
- [ ] CIO không tự khóa `p_abs=1.0` khi từng có giá trị hợp lệ.
- [ ] 3 PA chạy được khi thiếu component (degrade từng nhánh).
- [ ] `cloud_job_state` thoát `ARTIFACT_PENDING`; không còn ZIP trùng.
- [ ] Telegram: Swarm Active khớp registry; có lý do NO_TRADE theo stream.
- [ ] Model LIVE: dương trên cả 2 nửa split-sample **và** ≥ 14 ngày shadow dương.
- [ ] Test hồi quy mới xanh + suite hiện có không hồi quy (418 pass) + Taxonomy Guard 0 vi phạm + Payload Guard nguyên vẹn.
- [ ] Dry-run `ml_inference_runner.py --force --no-telegram` ngày kế tiếp: mỗi stream có trạng thái + lý do rõ ràng.

## 5. Rủi ro còn lại
| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Edge không có thật (khớp kết luận Wave 5) | Cao | Cổng Phase 1; chấp nhận NO_TRADE |
| Overfit khi hiệu chỉnh p_abs trên cùng OOS | TB | Tính p_abs trên tập tách riêng, không dùng tập chấm điểm |
| PnL Portfolio phụ thuộc vài ngày thắng lớn | TB | Kiểm tra loại top-3 ngày (1.4), stake nhỏ |
| Sửa gate làm lộ model lỗi khác | TB | Shadow-first, kill-switch |

## 6. Cần user quyết định
1. Duyệt chạy **Phase 0 + 1 + 2** (không đổi hành vi live cho đến khi có kết quả Phase 1)?
2. Đồng ý xóa ~6 GB ZIP artifact trùng (task 2.7)?
3. Chế độ ban đầu cho model qua cổng: SHADOW 14 ngày (khuyến nghị) hay LIVE stake nhỏ ngay?
