# Leaderboard Integrity & Reserve Hardening Plan (v2.0 — Production-Grade)

> **File:** `docs/stories/leaderboard-integrity-hardening-plan.md`  
> **Status:** Approved / Ready for Implementation  
> **Author:** ABI Architecture & QA Council  
> **Target Version:** Dinh So v2.13.4+  

---

## 🎯 1. Bối cảnh & Mục tiêu (Context & Objectives)

Khắc phục triệt để các lỗ hổng sai lệch dữ liệu (integrity gap), rò rỉ tín hiệu (signal leak) và thiếu đồng bộ giữa Bảng xếp hạng (**Leaderboard**) với tài liệu kiến trúc dự án và tầng suy luận trực tiếp (**Inference Engine**).

### Các vấn đề cốt lõi phát hiện từ Codebase:
1. **Lỗi rò rỉ tín hiệu sang mô hình dự bị (Reserve Signal Leak - Nghiêm trọng):**
   - Trong `src/dinhso_engine.py` (dòng 3242–3291), danh sách ứng viên query `ModelSignal` được gộp cả `s_key` (ví dụ `m1_match2`). Do bảng `ModelSignal` lưu tín hiệu theo `model_name = s_key`, truy vấn trả về tín hiệu của stream cho *cả Active lẫn Reserve Champion*.
   - Điều kiện chặn `if not matched_signals and not is_active_for_stream:` bị bypass (vì `matched_signals` có dữ liệu). Hậu quả: **Champion dự bị (Reserve) bị gán nhầm toàn bộ số dự báo của Active Champion**, vi phạm nguyên tắc chỉ Active Champion mới được cấp vốn và phát lệnh.
2. **Lỗi phân giải Stream (`m4_top2` bị nhận nhầm thành `m1_top2`):**
   - Hàm `_extract_stream_key` trong `dinhso_engine.py` (dòng 3178) chỉ duyệt `["m1", "m2", "m3"]`. Khi gặp model `m4_top2`, logic lọt xuống fallback legacy `if "top2" in n:` và trả về `m1_top2`!
3. **Phân mảnh chân lý (Split-Brain) giữa Leaderboard và ModelRegistry:**
   - `ModelRegistry` (trong `src/mlops/model_registry.py`) tuyển chọn Active Champion dựa trên `is_model_audit_safe` + `SANDBOX_PNL_FIRST` (từ `_audit.json`).
   - `dinhso_engine.py` lại chọn Active theo `(is_positive, prudex_score, pnl)` từ `cache/holdout_results.json` mà không qua kiểm toán an toàn audit. Model bị cách ly (Quarantined) vẫn có thể bị coi là Active trên giao diện nếu có PRUDEX cao!
4. **Rò rỉ tín hiệu cũ quá hạn (Stale Signal Leak):**
   - Backend lấy `latest_db_date = db.query(ModelSignal.date).order_by(desc).first()`. Vào đầu ngày mới khi chưa có dữ liệu hôm nay, hệ thống lấy nhầm ngày hôm trước và hiển thị như số của hôm nay thay vì trạng thái `WAITING`.
5. **Sai lệch vốn cơ sở & Drawdown (Bankroll Mismatch):**
   - Trong `src/frontend_app/src/components/Leaderboard.jsx` (dòng 136), `baseCapital` bị hardcode là `20,000,000 VND`. Trong khi chuẩn hệ thống (`src/config/gene_schema.py`) là `INITIAL_BANKROLL = 10_000.0` (tương đương `10,000,000 VND`), dẫn đến tỷ lệ Drawdown hiển thị trên UI bị chia đôi sai thực tế.
6. **Lỗi logic Sort MIN_DD phía Frontend (0 bị coi là 999999):**
   - Dòng 950 trong `Leaderboard.jsx` dùng `a.max_drawdown || 999999`. Giá trị `0` là falsy nên model có Drawdown = 0 bị đẩy xuống cuối bảng.

---

## 🏛️ 2. Kiến trúc giải pháp (Architecture & SSoT)

### 2.1. Tách Service độc lập: `src/services/leaderboard_service.py`
- Tách toàn bộ logic xử lý dữ liệu Leaderboard khỏi `src/dinhso_engine.py` (giảm >300 dòng code phức tạp trong engine chính).
- Viết dưới dạng pure service class hoặc module có thể unit test độc lập không cần boot full FastAPI server.

### 2.2. Bộ phân giải Stream chuẩn hóa: `src/utils/stream_parser.py`
- Thứ tự ưu tiên giải mã:
  1. **Metadata-First:** Đọc `threshold_meta.stream` hoặc `champ.stream_type` nếu hợp lệ.
  2. **Regex Module Stream:** Khớp mẫu chuẩn `r'^(?:[A-Z]{2}_)?(m\d+)_([a-z0-9]+)'` (hỗ trợ `m1` tới `mN`, bao gồm `m4_top2`, `m1_combo2`, `m2_match2`, v.v.).
  3. **Specialized Engines:** `a_allocator` / `allocator`, `m8_consensus` / `consensus`.
  4. **Unknown Stream:** Giữ nguyên nhãn chuẩn hoặc gán `other`/`unknown`, **tuyệt đối không bao giờ fallback mù quáng về `m1_top2`**.

### 2.3. Hợp nhất nguồn chân lý (SSoT) với `ModelRegistry`
- Leaderboard phải import và dùng chung hàm `is_model_audit_safe` và `resolve_sandbox_pnl` từ `src.mlops.model_registry`.
- Tách bạch rõ 2 khái niệm:
  - `execution_active`: Champion được `ModelRegistry` lựa chọn thi đấu thực tế (đạt chuẩn Audit Safe, Sandbox PnL cao nhất trong stream).
  - `canonical_rank`: Thứ hạng hiển thị tổng thể trên Bảng xếp hạng (sắp xếp theo điểm PRUDEX Compass giảm dần).
- **Quy tắc bất biến:** Trong mỗi stream, **chỉ duy nhất 1 Champion đạt `execution_active`** được phép gán `is_active_stream_champion = True`. Toàn bộ model còn lại trong stream đó đều là **Reserve**.

### 2.4. Khóa bảo vệ tín hiệu (Signal Guard & Freshness)
- Xác định ngày hiện tại theo timezone `Asia/Ho_Chi_Minh` (`UTC+7`): `today_str = datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")`.
- **Reserve Champion:**
  - Bắt buộc: `numbers = []`, `today_status = "RESERVE"`, `today_reason = "Mô hình dự bị (Chỉ Active Champion được phân bổ vốn hôm nay)"`, `signal_fresh = False`.
  - Không thực hiện bất kỳ truy vấn tìm số nào cho Reserve.
- **Active Champion:**
  - Chỉ truy vấn bản ghi `ModelSignal` có `date == today_str`.
  - Nếu không có bản ghi ngày hôm nay: `numbers = []`, `today_status = "WAITING"`, `today_reason = "Đang chờ tín hiệu hôm nay"`, `signal_fresh = False`.
  - Nếu có bản ghi `NO_TRADE`: `numbers = []`, `today_status = "NO_TRADE"`, `today_reason = latest_signal.reason`, `signal_fresh = True`.
  - Nếu có bản ghi `PENDING`: bóc tách số dự đoán, gán `today_status = "TRADE"`, `signal_fresh = True`.

### 2.5. Xử lý gộp cặp/vé đa tầng (Combo2 & Combo3)
- Chỉ thực hiện gộp cặp/vé cho Active Champion.
- Combo2: Chuẩn hóa định dạng `["XX-YY", ...]`.
- Combo3: Chuẩn hóa định dạng `["XX-YY-ZZ", ...]`.
- Hỗ trợ cả trường hợp DB lưu danh sách chuỗi cặp hoặc danh sách mảng số nguyên.

### 2.6. Chuẩn hóa Vốn & Payout Contract
- Vốn cơ sở: `INITIAL_BANKROLL_VND = 10_000_000` (10 triệu VNĐ, đồng bộ `src/config/gene_schema.py`).
- Backend tự động tính và trả về `max_drawdown_pct = round((max_drawdown_vnd / INITIAL_BANKROLL_VND) * 100.0, 2)`.
- Payout Resolver: Đọc từ `payout_config.json` theo region (`MB`, `MT`, `MN`).
- **Contract Test bắt buộc:** Stream `m4_top2` (và toàn bộ top2 tại MB) có `payout_multiplier == 70.0`.

---

## 📡 3. Đặc tả API Contract (`GET /api/leaderboard`)

### 3.1. Query Parameters
| Tham số | Kiểu | Mặc định | Ý nghĩa |
|---|---|---|---|
| `include_reserve` | `bool` | `false` | `false`: Chỉ trả về Active Champions (an toàn mặc định). `true`: Trả về cả Active và Reserve Champions (cho trang quản trị/Selector). |

### 3.2. Cấu trúc Response JSON
```json
{
  "success": true,
  "date": "2026-10-07 10:00:00",
  "timezone": "Asia/Ho_Chi_Minh",
  "summary": {
    "total_models": 25,
    "active_count": 8,
    "reserve_count": 17,
    "certified_count": 12,
    "quarantined_count": 2,
    "bankroll_base_vnd": 10000000
  },
  "champions": [
    {
      "name": "MB_m3_match2_win_51_0225_m3_match2",
      "model_name": "MB_m3_match2_win_51_0225_m3_match2",
      "stream_key": "m3_match2",
      "stream_type": "match2",
      "rank": 1,
      "ranking_basis": "PRUDEX_DESC",
      "is_active_stream_champion": true,
      "today_status": "TRADE",
      "today_reason": "Đã chốt số dự báo",
      "signal_fresh": true,
      "numbers": ["04", "34"],
      "prudex_score": 78.45,
      "net_pnl": 17810000.0,
      "pnl_vnd": 17810000.0,
      "win_rate": 34.47,
      "win_rate_ratio": 0.3447,
      "max_drawdown_vnd": 920000.0,
      "max_drawdown_pct": 9.2,
      "bankroll_base_vnd": 10000000,
      "payout_multiplier": 70.0,
      "audit": {
        "status": "PASS",
        "production_safe": true,
        "pnl_diff_pct": 0.0
      }
    }
  ]
}
```

### 3.3. Bảo toàn tương thích ngược (Backward Compatibility)
- Giữ nguyên các trường legacy: `wfo_holdout_pnl`, `total_hits`, `total_trades`, `stream`, `threshold_meta`, `daily_pnl_series`.
- Bổ sung các alias theo chuẩn báo cáo: `pnl_vnd`, `max_dd_vnd`, `prudex`, `win_rate_ratio`.

---

## 💻 4. Kế hoạch triển khai Frontend

### 4.1. File `src/frontend_app/src/services/api.js`
- Cập nhật hàm `getLeaderboard`:
  ```javascript
  export const getLeaderboard = (includeReserve = false) => 
    api.get('/leaderboard', { params: { include_reserve: includeReserve } });
  ```

### 4.2. File `src/frontend_app/src/components/Leaderboard.jsx`
1. **Gọi API:** Truyền `getLeaderboard(true)` để hiển thị đầy đủ danh sách gồm cả Reserve nhưng phân tách trực quan.
2. **Khóa hiển thị số:** 
   - Chỉ render danh sách số khi `champ.is_active_stream_champion === true` VÀ `champ.signal_fresh === true` VÀ `champ.today_status === 'TRADE'`.
   - Nếu là Reserve (`champ.is_active_stream_champion === false` hoặc `champ.today_status === 'RESERVE'`): luôn hiển thị badge **"Dự bị (Reserve)"**, tuyệt đối không hiển thị Shadow số.
3. **Cập nhật Vốn & Drawdown:**
   - Xóa bỏ `const baseCapital = 20000000;`.
   - Dùng trực tiếp `champ.max_drawdown_pct` từ backend. Nếu cần tính fallback: `(maxDdVal / (champ.bankroll_base_vnd || 10000000)) * 100.0`.
4. **Sửa lỗi Sort MIN_DD:**
   ```javascript
   if (sortBy === 'MIN_DD') {
     const aDd = (a.max_drawdown !== undefined && a.max_drawdown !== null && !isNaN(a.max_drawdown)) ? a.max_drawdown : Number.MAX_VALUE;
     const bDd = (b.max_drawdown !== undefined && b.max_drawdown !== null && !isNaN(b.max_drawdown)) ? b.max_drawdown : Number.MAX_VALUE;
     return aDd - bDd;
   }
   ```
5. **Sửa KPI Quán Quân Dẫn Đầu:**
   - Đổi `const topChamp = allChampions[0];` thành `const topChamp = processedChampions[0] || null;` để phản ánh đúng sau bộ lọc stream/status và sort.
6. **Mở rộng Stream Filter & Badge:**
   - Bổ sung đầy đủ badge cho `Combo 3` (`m1_combo3`, `m2_combo3`, `m3_combo3`, `cb3`).
   - Bổ sung tùy chọn lọc `COMBO3` trong filter menu.

### 4.3. Các component liên quan (`ChampionContext.jsx`, `ChampionSelector.jsx`)
- `ChampionContext.jsx`: Gọi `getLeaderboard(true)`.
- `ChampionSelector.jsx`: Gọi `getLeaderboard(true)` để quản trị viên có thể quản lý bật/tắt toàn bộ cả Active lẫn Reserve.

---

## 🧪 5. Kế hoạch kiểm thử (Test Matrix)

### 5.1. Unit Tests (`tests/test_leaderboard_service.py`)
1. **Test Stream Parser:**
   - `MB_m4_top2_win_70...` -> giải mã chính xác `m4_top2` (không fallback về `m1_top2`).
   - `m1_combo3`, `m2_match2`, `a_allocator`, `m8_consensus` -> giải mã chính xác stream key.
   - Stream lạ không khớp -> trả về `unknown`, log cảnh báo.
2. **Test Active Selection Alignment:**
   - Cho 2 model cùng stream `m1_match2`: Model A đạt Audit Pass, Model B bị Quarantine. Kết quả: Model A là `is_active_stream_champion = True`, Model B là Reserve.
   - Khi cả 2 model đạt Audit: Model có Sandbox PnL cao nhất được chọn làm Active.
3. **Test Reserve Signal Isolation (Chống rò rỉ):**
   - Tạo DB giả lập có signal cho `m1_match2`.
   - Kết quả: Active Champion nhận số `TRADE`, Reserve Champion nhận `numbers = []`, status `RESERVE`.
4. **Test Signal Freshness:**
   - Signal có date cũ (hôm qua) -> Active nhận `WAITING`, `signal_fresh = False`.
   - Signal có date hôm nay -> Active nhận `TRADE`, `signal_fresh = True`.
5. **Test Drawdown & Payout Contract:**
   - Kiểm tra `bankroll_base_vnd == 10000000`.
   - Kiểm tra `payout_multiplier == 70.0` cho `top2` tại miền MB.
6. **Test Query Param `include_reserve`:**
   - `include_reserve=false` chỉ trả về đúng danh sách Active Champions.
   - `include_reserve=true` trả về đầy đủ.

### 5.2. Frontend Tests & Build Gate
- Chạy `npm run test` (nếu có Vitest/Jest) hoặc xác thực qua Playwright E2E.
- Chạy `npm run build` trong `src/frontend_app` bảo đảm 0 lỗi biên dịch Vite.

---

## 🚀 6. Kế hoạch thực hiện từng bước (Step-by-Step Execution)

- [x] **Bước 1:** Tạo module `src/utils/stream_parser.py` chuẩn hóa phân giải stream.
- [x] **Bước 2:** Xây dựng `src/services/leaderboard_service.py` đóng gói toàn bộ nghiệp vụ leaderboard, bảo đảm an toàn audit và cô lập tín hiệu reserve.
- [x] **Bước 3:** Cập nhật endpoint `/api/leaderboard` trong `src/dinhso_engine.py` gọi sang service mới.
- [x] **Bước 4:** Cập nhật frontend `api.js`, `Leaderboard.jsx`, `ChampionContext.jsx`, `ChampionSelector.jsx`.
- [x] **Bước 5:** Viết bộ test suite `tests/test_leaderboard_service.py` và chạy xác nhận qua `pytest`/`unittest` (10/10 tests PASSED).
- [x] **Bước 6:** Chạy build frontend xác nhận không có lỗi cú pháp/gói bundle (Vite build exit code 0).

---

## 🏁 7. Tiêu chí hoàn thành (Definition of Done - DoD)

1. **Khớp chân lý 100%:** Champion được đánh dấu Active trên Leaderboard trùng khớp hoàn toàn với Champion được `ModelRegistry` nạp vào phục vụ Live Inference.
2. **Triệt tiêu rò rỉ:** Reserve Champion có `numbers: []` 100% thời gian, hiển thị nhãn "Dự bị (Reserve)", không bao giờ hiển thị Shadow số của Active.
3. **Phân giải stream chuẩn:** Model `m4_top2` được định danh đúng stream `m4_top2`, payout multiplier = 70.
4. **Không tín hiệu rác/cũ:** Khi đầu ngày chưa có dự báo mới, hệ thống báo `WAITING`, không hiển thị số của ngày hôm trước.
5. **Vốn & Drawdown chính xác:** Toàn bộ công thức Drawdown hiển thị trên UI ăn khớp với vốn chuẩn 10,000,000 VNĐ. Sort `MIN_DD` không bị lỗi giá trị 0.
6. **Chất lượng kiểm thử:** Tất cả unit test mới đều pass 100%, frontend build thành công.

---

## 🔎 8. Phụ lục v2.1 — Gap còn thiếu sau rà soát lần 2 (Gap Closure Addendum)

> Kết quả rà soát lại v2.0 với code: v2.0 xử lý được 6 bug gốc nhưng còn **12 gap** dưới đây. Các mục **P0** bắt buộc đưa vào scope trước khi implement.

### 8.1. Bảng gap & cách đóng

| # | Mức | Gap | Bằng chứng trong code | Cách đóng (bắt buộc đưa vào plan) |
|---|-----|-----|----------------------|-----------------------------------|
| G1 | **P0** | **Lệch PnL basis giữa Leaderboard và Registry.** Leaderboard sort/dedup bằng `vault_6m_pnl or sandbox_pnl or net_pnl or pnl`; `ModelRegistry._load_holdout_pnl_map` ưu tiên `net_pnl`, còn `_sandbox_pnl_score` ưu tiên `resolve_sandbox_pnl` (audit). Dữ liệu thật: champion `MB_m3_match2_win_51_0225` có `net_pnl=+17.81M` nhưng `vault_6m_pnl=-920K`. `or` còn coi PnL `0` là falsy. | `dinhso_engine.py` L3146, L3170; `model_registry.py` L405-416, L425-455; `cache/holdout_results.json` | Định nghĩa **một** hàm `resolve_pnl_basis(champ)` dùng chung (audit sandbox → holdout `net_pnl`), trả kèm `pnl_basis` (`SANDBOX_90D`/`HOLDOUT_10Y`/`VAULT_6M`). Cấm dùng `or` cho số (dùng `is None`). UI gắn nhãn rõ cột nào là PnL nào. |
| G2 | **P0** | **Bỏ qua `selected_models`** (tick/untick) của `config/trade_champions.json`. Inference chỉ nạp stream có trong `selected_models`; Leaderboard không đọc → stream bị untick vẫn có "Active". | `model_inference.py` L432-440; `trade_champions.json` | `execution_active=True` chỉ khi stream ∈ `selected_models` **và** Registry chọn được model. Stream không được tick → toàn bộ model là Reserve, `no_active_reason="STREAM_UNSELECTED"`. |
| G3 | **P0** | **Stream không có Active (NO_SAFE_MODEL)** chưa có state. Thực tế `MB_m4_top2_win_0_3cd1899` vừa bị quarantine (`daily_audit_fail`) → `m4_top2` có thể không còn model an toàn. | `trade_champions.json` L33-37; `model_registry.py` L363-366 | Thêm `summary.streams[]` với `{stream_key, active_name|null, no_active_reason: NO_SAFE_MODEL/STREAM_UNSELECTED/NO_CANDIDATE}`. Không "tự thăng" model có PRUDEX cao nhất lên Active. UI hiển thị banner "Stream chưa có Active". |
| G4 | **P0** | **Dedup/lọc làm rơi mất Active của Registry.** STEP 2-3.5 (dedup theo tên, dedup `gene_hash` giữ PnL cao nhất, allocator chỉ giữ 1 theo `oos_win_rate`) chạy **trước** khi xác định active → có thể loại đúng model Registry đã chọn. | `dinhso_engine.py` L3127-3165 | Thứ tự mới: (1) resolve active theo Registry → (2) gắn cờ → (3) dedup **nhưng pin** mọi active, (4) allocator chọn theo Registry, không theo `oos_win_rate`. Test: active bị trùng `gene_hash` vẫn còn. |
| G5 | **P0** | **Quarantined bị xoá khỏi list** (STEP 1) nhưng UI có filter/badge Quarantined → code chết, admin không thấy model bị cách ly. Ngoài ra Quarantine hiện chỉ khớp theo tên đầy đủ. | `dinhso_engine.py` L3121-3125; `Leaderboard.jsx` L920-925 | Trả model quarantined với `lifecycle_state="QUARANTINED"`, `numbers=[]`, **không bao giờ active**; chỉ xuất hiện khi `include_reserve=true` (hoặc thêm `include_quarantined`). Khớp quarantine theo `model` và `stream`. |
| G6 | **P0** | **Không thể tái dùng `load_latest_model` để chọn active:** hàm này *load XGBoost Booster* (nặng, log, side-effect, `allow_shadow`). | `model_registry.py` L304-391 | Refactor **không đổi hành vi**: tách `select_champion_path(module, stream, allow_shadow=False)` (thuần, không load) và `load`. Inference gọi lại cùng hàm. Thêm regression test: path chọn bởi `select_*` == `model.champion_path`. Leaderboard luôn dùng `allow_shadow=False`. |
| G7 | **P1** | **Mapping tên holdout ↔ file champion & VIP Ensemble Fallback.** Registry chọn theo basename file; Leaderboard dùng `champ["name"]`. Gene `m1_match2` có fallback legacy `xgb_vip_ensemble` trong `model_inference.py`. | `model_registry.py` L320-351; `model_inference.py` L447-451; `dinhso_engine.py` L3258 | **Quyết định: Phân tích kỹ & Để xử lý sau (Deferred & Isolated).** Khảo sát thực tế: hiện có 0 file `vip_ensemble` trong `models/` và `models_champion/`, `holdout_results.json` có 0 model VIP. `m1_match2` luôn được nạp từ WFO champion chính quy. Nhánh fallback VIP là dead-code cũ, không cho phép bypass Audit Gate của Leaderboard. Leaderboard chuẩn hoá khoá join theo `basename(champion_path)`; fallback VIP giữ nguyên ở inference như legacy, không can thiệp Leaderboard. |
| G8 | **P0** | **Mở rộng hỗ trợ toàn diện Combo 3 (Full Stack Combo3 Support).** Trước đây `STREAMS` trong inference chỉ có `combo2`, thiếu `combo3`. | `model_inference.py` L430, L955-1238; `dinhso_engine.py` L92, L3266 | **Quyết định: Mở rộng hỗ trợ Combo 3.** (1) Thêm `"combo3"` vào `STREAMS` trong `model_inference.py`. (2) Mở rộng `run_combo_meta_inference()` nạp và suy luận cả `*_{module}_combo3_win_*.json` sinh ticket triplet 3 số `["XX-YY-ZZ"]`. (3) `ModelRegistry` hỗ trợ pattern `combo3`. (4) `LeaderboardService` & `stream_parser` hỗ trợ đầy đủ `m1_combo3`, `m2_combo3`, `m3_combo3`. (5) Payout contract: cost 50k / payout 2000k (tỷ lệ 40.0 offline). (6) UI bổ sung Tab Filter Combo 3 và render vé triplet. |
| G9 | **P1** | **Payout resolver mơ hồ (offline/online, đơn vị).** `payout_config.json` có `offline` (`top2_payout=700`, cost 10 → ×70) và `online` (990 → ×99); `ConfigManager.jsx` dùng đơn vị khác (`70`). v2.0 chỉ nói "==70". | `payout_config.json` L2-6, L91-95; `ConfigManager.jsx` L17 | Định nghĩa `payout_multiplier = payout/cost` theo **mode đang chạy** (ghi `payout_mode` trong response). Contract test: offline MB `m4_top2` = 70; online = 99; test fail nếu config thiếu key (không fallback ngầm). |
| G10 | **P1** | **Nguồn Max Drawdown không thống nhất.** UI dùng `threshold_meta.max_dd` (tỷ lệ) trước, rồi `max_drawdown_vnd`; dữ liệu có thêm `cpcv_max_dd=5.495M` vs `max_drawdown_vnd=920K`. | `Leaderboard.jsx` L133-142; `holdout_results.json` | Quy định **1 nguồn**: `max_drawdown_vnd` (cùng basis với PnL ở G1) → backend tính `%`; các DD khác hiển thị riêng nhãn (`cpcv_max_dd_vnd`). Frontend bỏ nhánh `threshold_meta.max_dd`. |
| G11 | **P1** | **Hiệu năng/N+1 & đọc file mỗi request.** Mỗi champion 1–2 query `ModelSignal`; đọc `holdout_results.json` (~260KB) + audit/threshold + `trade_champions.json` mỗi lần; frontend refresh theo `dashboard_refresh`. | `dinhso_engine.py` L3212-3376 | Batch 1 query lấy tất cả signal ngày hôm nay theo `model_name IN (...)`; cache theo `mtime` các file nguồn; mục tiêu p95 < 300ms với dữ liệu hiện tại (test benchmark nhẹ). |
| G12 | **P1** | **Đọc file đang bị ghi (partial JSON) & staleness của holdout.** `holdout_results.json` do `report_mlops_v2_top10.py` ghi; endpoint hiện trả `success:false` khi lỗi parse; `date` holdout có thể cũ (ví dụ 2026-10-05). | `report_mlops_v2_top10.py`; `dinhso_engine.py` L3383-3385 | Giữ bản parse tốt gần nhất + `data_freshness{holdout_generated_at, age_hours, stale:bool}`; writer phải ghi atomic (`tmp` + `os.replace`) — kiểm tra/sửa writer. |

### 8.2. Bổ sung phạm vi & vận hành

1. **Inventory consumer khác** (chưa có trong v2.0): rà `cache/ml_leaderboard.html`, `report_mlops_v2_top10.py`, `orchestrator.py` (BƯỚC 4.7), `src/telegram_bot/*`, `src/frontend/index.html`, `ChampionContext.jsx`. Mỗi consumer ghi: có đọc `numbers`/`rank`/`is_active_stream_champion` không → quyết định sửa hay giữ legacy.
2. **Test cô lập path:** endpoint dùng đường dẫn tương đối (`cache/holdout_results.json`, `config/trade_champions.json`) phụ thuộc cwd → service nhận `Paths`/`Settings` inject để test dùng `tmp_path`.
3. **Rollout an toàn:** feature flag `LEADERBOARD_V2=1` (mặc định bật sau QA); thứ tự deploy: backend (giữ legacy fields) → frontend truyền `include_reserve=true`. Frontend cũ + backend mới chỉ mất Reserve (an toàn). Rollback = tắt flag.
4. **Kiểm toán hậu triển khai (smoke test dữ liệu thật):** script đối chiếu 100% stream: `leaderboard.active == ModelRegistry.select_champion_path` (kể cả `m4_top2` và `combo3`), reserve không có `numbers`, mọi `today_status=TRADE` có `signal_date == today(VN)`.
5. **Tuân thủ quy ước dự án:** cập nhật API reference/SOP bằng Smart Diff (không ghi đè master); file tài liệu `kebab-case`; log không in nội dung model; liên kết plan này vào master bằng một dòng append.

### 8.3. Test bổ sung (ngoài 5.1)
- G1: champion `net_pnl>0` nhưng `vault_6m_pnl<0` → `pnl_basis` đúng, sort không đổi theo `or`-falsy; PnL = 0 không bị thay bằng field khác.
- G2/G3: stream bị untick hoặc `NO_SAFE_MODEL` → không có active, UI/summary báo đúng, không tự thăng hạng.
- G4: active trùng `gene_hash`/allocator dự phòng vẫn được giữ.
- G5: quarantined hiện ở `include_reserve=true` với `lifecycle_state=QUARANTINED`, `numbers=[]`.
- G6: `select_champion_path` == `load_latest_model().champion_path` (parametrize mọi stream × module).
- G8: combo3 stream parsing, signal triplet formatting `["04-34-64"]`, and payout contract.
- G9: payout offline/online, thiếu config → lỗi rõ ràng.
- G11/G12: 1 query signal/request; file holdout bị cắt dở → trả bản cache + `stale=true`.

### 8.4. Cập nhật DoD
7. Mọi stream có đúng 0 hoặc 1 Active; 0 Active phải kèm `no_active_reason`.
8. Active của Leaderboard == Active của Registry cho 100% stream ở smoke test dữ liệu thật (bao gồm `m4_top2` và `combo3`).
9. Không còn `or`-fallback số học cho PnL; mọi PnL hiển thị có `pnl_basis`.
10. Các consumer ở 8.2.1 đã được kiểm kê và xử lý/ghi nhận.
11. Hỗ trợ Combo 3 thông suốt từ Stream Parser -> Inference Runner -> DB Signal -> Leaderboard Service -> Frontend UI.


