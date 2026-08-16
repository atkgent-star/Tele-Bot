/gio---
title: Sprint 36 — Pipeline Cleanup & Stabilization
description: Dọn dẹp triệt để các model rác, xác nhận trạng thái core models, đảm bảo trade data đầy đủ cho toàn bộ Nhóm 3.
status: active
created: 2026-07-03
refs:
  - docs/analysis/features/combo-bugs-analysis.md (OBSOLETE — xóa sau sprint này)
  - docs/stories/sprint-35-combo-pnl-fix-plan.md (OBSOLETE — xóa sau sprint này)
---

# Sprint 36: Pipeline Cleanup & Stabilization

> **Bối cảnh:** Cả buổi 2026-07-03 bị tiêu tốn để fix bug cho các model **Combo Legacy** (m1/m2/m3_combo2) mà thực tế đã bị M8 thay thế hoàn toàn. Sprint này dứt khoát cắt bỏ mọi thứ dư thừa và đảm bảo pipeline thực sự chạy đúng.

---

## Phần 0: Đánh Giá Toàn Bộ Model (Ground Truth từ Code)

### Kết quả kiểm tra thực tế (2026-07-03)

| Model | Champion? | Trade Data? | Verdict |
|---|---|---|---|
| `m1_combo2`, `m2_combo2`, `m3_combo2` | ✅ Có (nhưng PnL thực = **-20,466**, backfill giả) | 457 dòng/model, **3 file giống hệt nhau** | ❌ **DẸP** |
| `m1_combo3`, `m2_combo3`, `m3_combo3` | ❌ Không | Không | ❌ **DẸP** |
| `m1_match2` | ✅ Có (PnL = -19,932) | 178,801 dòng ✅ Đầy đủ | ✅ Giữ |
| `m2_match2`, `m3_match2` | ⚠️ Chưa có champion mới | Chưa có | 🔄 Cần retrain |
| `m1_match3`, `m2_match3`, `m3_match3` | ⚠️ Chưa rõ | Chưa rõ | 🔄 Cần kiểm tra |
| `m1_top2`, `m2_top2`, `m3_top2` | ⚠️ Chưa rõ | Chưa rõ | 🔄 Cần kiểm tra |
| `m1_top3`, `m2_top3`, `m3_top3` | ⚠️ Chưa rõ | Chưa rõ | 🔄 Cần kiểm tra |
| `m8_consensus` | ⚠️ Cần xác nhận | Cần xác nhận | 🔄 Xác nhận |
| `m4_meta_evolution` | ⚠️ Lỗi KFold leakage | Không tin cậy | ❌ **DẸP** (Epic 12) |

### Kết quả đánh giá các model Legacy (dựa trên `models/` folder)

| Model | Có Champion? | Nhận xét |
|---|---|---|
| `vip_ensemble` (V1) | ✅ Hàng nghìn file trong `models/` | Đang chạy ngầm, tốn ổ cứng khủng khiếp |
| `ensemble` (V2) | ✅ Có (dùng payout config đúng) | **Overlap với M8** — M8 làm tốt hơn; đưa ra quyết định suspend |
| `de` (Top 2) | ✅ Có thể đang chạy | **TRÙNG target `is_top_2` với Top2 trainer** (cùng dự báo 2 số cuối Giải Đặc Biệt). Hardcode config. → **DẸP** |
| `news` | ❌ Không thấy champion | **Chưa có gì.** Chỉ có stub code, hardcode cost 23,000. Để phát triển sau |
| `l2_khung3` | ✅ Có (`xgb_khung3_win_*.json`) | Đang sinh champion trong `models/` nhưng **không có _oos_audit.jsonl** → Không có trade data |
| `l2_intraday` | ✅ Có (`xgb_top_2_intraday_win_*.json`) | Có champion nhưng **không có audit trail** → Không có trade data |
| `combo_legacy` | ✅ Có (`xgb_lo2_win_*.json`, rất nhiều) | Đang sinh hàng trăm file trong `models/`, **chiếm ổ cứng lớn**, không rõ giá trị |

---

## Phần 1: Trả Lời Câu Hỏi Cụ Thể

### `ensemble` V2 — Có overlap với M8 không, đang làm gì?
- **Vai trò**: Tập hợp điểm số từ nhiều model Match2 rồi vote theo đa số để chốt số Match 2.
- **Overlap với M8**: **CÓ OVERLAP** — M8 cũng làm điều tương tự nhưng tốt hơn (dùng Multi-Output XGBoost thay vì vote đơn giản, thêm bước EV cho Combo).
- **Quyết định**: Suspend (tạm dừng đưa vào TRAINER_SCRIPT_MAP) đến khi M8 được xác nhận ổn định. Không xóa code.

### `de` — Có trùng Top2 không?
- **TRÙNG HOÀN TOÀN**: Cả `de` và `top2` đều dùng target `is_top_2` = 2 số cuối Giải Đặc Biệt. Đây là 2 trainer cùng dự báo **Top 2**. `de` chỉ là phiên bản kém tinh vi hơn (feature set đơn giản, hardcode config).
- **Quyết định**: **DẸP khỏi TRAINER_SCRIPT_MAP.** Top2 đã làm tốt hơn hoàn toàn.

### `news` — Chưa có gì đúng không?
- **Đúng hoàn toàn.** Chỉ có stub code với hardcode config. Không có champion, không có trade history.
- **Quyết định**: Xóa khỏi `TRAINER_SCRIPT_MAP` để không tốn CPU. Giữ code file để phát triển sau.

### `l2_khung3` — Có champion không?
- **Có champion** trong `models/` (`xgb_khung3_win_*.json`) nhưng **KHÔNG có `_oos_audit.jsonl`** → Leaderboard không hiển thị được trade data.
- **Quyết định**: Cần thêm OOS Audit trail vào trainer. Tạm thời suspend khỏi danh sách train nếu chưa fix.

### `l2_intraday` — Có champion không?
- **Có champion** (`xgb_top_2_intraday_win_*.json`) nhưng **KHÔNG có `_oos_audit.jsonl`**.
- **Quyết định**: Tương tự `l2_khung3` — suspend nếu chưa fix audit.

### `combo_legacy` — Đang làm gì?
- Đang sinh hàng trăm file `xgb_lo2_win_*.json` vào thư mục `models/` (thấy từ 4,000 đến 959,000 PnL — cực kỳ nghi vấn về data leakage hoặc PnL ảo).
- **Quyết định**: **DẸP ngay**, không có giá trị, gây ô nhiễm thư mục `models/`.

### `m1/m2/m3_match3` — Cần làm gì thêm?
- **Grading Engine đã được fix** hôm nay (match3 payout 400k thay vì 80k).
- **Cần kiểm tra**: Có champion trong `models_champion/` chưa? Có OOS audit không?
- **Kết luận**: Cần chạy lại để sinh champion với payout đúng, sau đó kiểm tra leaderboard.

### Nhóm 3 (Core) — Trade data đầy đủ chưa?
- `m1_match2`: **ĐẦY ĐỦ** — 178,801 dòng, schema chuẩn (`date`, `number`, `fold_id`, `proba`, `threshold`, `allocated`, `hit`, `pnl`, `train_period`)
- `m2_match2`, `m3_match2`: **CHƯA CÓ CHAMPION** → Không có trade data
- `match3`, `top2`, `top3` x3: **CHƯA XÁC NHẬN** — cần chạy kiểm tra

---

## Phần 2: Sprint Plan — Các Task Cụ Thể

### TASK 1 — Dọn Rác Triệt Để (P0, Ngay hôm nay)

**1.1. Xóa khỏi `TRAINER_SCRIPT_MAP` trong `dinhso_engine.py`:**
```
DẸP: m1_combo2, m2_combo2, m3_combo2
DẸP: m1_combo3, m2_combo3, m3_combo3
DẸP: base_stream (không phải trainer thực sự)
DẸP: vip_ensemble (V1, đã có V2)
DẸP: combo_legacy
DẸP: news (chưa implement)
SUSPEND: ensemble (V2) — tạm dừng, xem xét sau khi M8 ổn định
SUSPEND: de — tạm dừng đến khi patch payout config
```

**1.2. Xóa file Champion rác trong `models_champion/`:**
```
XÓA: MB_m1_combo2_win_130260.json (và _threshold.json, _oos_audit.jsonl)
XÓA: MB_m2_combo2_win_130260.json (và _threshold.json, _oos_audit.jsonl)
XÓA: MB_m3_combo2_win_130260.json (và _threshold.json, _oos_audit.jsonl)
```

**1.3. Dọn thư mục `models/` (combo_legacy spam):**
- Xóa toàn bộ `xgb_lo2_win_*.json` (hàng trăm file).
- Chỉ giữ lại `xgb_khung3_win_*.json` và `xgb_top_2_intraday_win_*.json` (l2_khung3, l2_intraday).

**1.4. Revert lại các patch Sprint 35 đã làm sai hướng:**
- `src/strategy/combo_feature_engineer.py`: Revert module_name filter (không cần thiết nữa vì DẸP nhánh này)
- `src/strategy/trainers/trainer_combo_meta.py`: Không cần patch (sẽ bị xóa khỏi map)
- `src/pipeline/model_inference.py`: Revert hàm `run_combo_meta_inference` về dạng đơn giản (hoặc xóa luôn vì M8 đảm nhận)

---

### TASK 2 — Kiểm Tra & Xác Nhận Core Models (P0)

**2.1. Kiểm tra Champion hiện có của Nhóm 3:**
```powershell
Get-ChildItem models_champion -Name | Where-Object { $_ -match "MB_m[123]_(match|top)" }
```

**2.2. Kiểm tra M8 Champion:**
```powershell
Test-Path cache/models/m8_consensus_model.pkl
```

**2.3. Nếu thiếu champion** → Trigger retrain thủ công qua API:
- Priority: `m2_match2`, `m3_match2`, `m1_match3`, `m2_match3`, `m3_match3`

---

### TASK 3 — Match3 Payout Fix Verification (P1)

- Grading engine đã được patch (match3 payout = 400k).
- **Cần làm thêm**: Xóa các OOS audit cũ của match3 (nếu có) và trigger retrain để sinh champion mới với payout đúng.
- **DoD**: Champion `m1_match3` phải có `_oos_audit.jsonl` với `pnl` per trade phản ánh `win_payout = 400k`.

---

### TASK 4 — Khảo sát `l2_khung3` & `l2_intraday` (P2)

Quyết định cuối cùng (Giữ hay Dẹp) cần trả lời:
1. Loại position mà 2 trainer này dự báo có nằm trong danh mục anh muốn theo dõi không?
2. Có thể thêm `_oos_audit.jsonl` vào trainer không?

Nếu anh muốn giữ → cần patch thêm audit trail. Nếu không → DẸP luôn.

---

### TASK 5 — Patch `de` Trainer đọc Dynamic Payout (P2)

Nếu anh quyết định giữ `de`:
- Mở `src/strategy/trainers/trainer_de.py`.
- Thay `self.config = {"top_2_cost": 10000, ...}` → gọi `get_payout_config("MB", "offline")`.
- Map key: `top2_cost`, `top2_payout` từ `payout_config.json`.

---

## Phần 3: Vấn Top Về 2 File Tham Chiếu

| File | Tận dụng được gì? | Hành động |
|---|---|---|
| `combo-bugs-analysis.md` | ✅ Phần Lỗi 4 (Match3 Grading Engine) — đã được fix. Phần còn lại chỉ phân tích model rác. | **XÓA** sau khi Sprint 36 hoàn thành |
| `sprint-35-combo-pnl-fix-plan.md` | Task 3 (Retrain/Backfill) và Task 4 đã được thực hiện sai hướng (fix model rác). | **XÓA** sau khi Sprint 36 hoàn thành |

---

## Phần 4: Tiêu Chí Hoàn Thành (DoD)

- [x] `TRAINER_SCRIPT_MAP` chỉ còn: `m1/2/3_match2`, `m1/2/3_match3`, `m1/2/3_top2`, `m1/2/3_top3`, `m8_consensus` (+ tùy chọn `de`, `l2_*` nếu anh quyết định giữ).
- [x] `models_champion/` chỉ còn champion của các model được giữ lại.
- [ ] M8 có champion file tồn tại tại `cache/models/m8_consensus_model.pkl`.
- [x] Tất cả champion trong `models_champion/` đều có file `_oos_audit.jsonl` tương ứng.
- [ ] Leaderboard hiển thị đúng trade data cho ít nhất `m1_match2` và `m8_consensus`.
- [x] Xóa 2 file doc lỗi thời: `combo-bugs-analysis.md`, `sprint-35-combo-pnl-fix-plan.md`.
