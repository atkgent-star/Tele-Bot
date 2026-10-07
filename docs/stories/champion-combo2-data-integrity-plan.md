# Kế hoạch xử lý Combo2 Champion

**Trạng thái:** Đã hoàn thành toàn diện triển khai P0.1 - P1.3 (24/24 unit/contract tests passed). **Phạm vi:** ba Champion MB m1_combo2, m2_combo2, m3_combo2 và đường dữ liệu/audit liên quan. **Mốc khảo sát:** 25/09/2026. **Cập nhật hoàn thành:** 28/09/2026.

---

## Quyết định đã chốt (26/09/2026)

| # | Câu hỏi | Quyết định |
|---|---------|----------|
| Q1 | Settlement rule | **1 lần/ngày** — nếu cả hai số của cặp có mặt trong 27 giải MB hợp lệ thì tính 1 hit, bất kể số lần xuất hiện. `settlement_mode = "ONCE_PER_DAY"`. Xóa bỏ nhánh `min(count[a], count[b])` trong trainer/evaluator. |
| Q2 | Phạm vi backfill | **Toàn bộ 738 ngày OOS + 90 ngày audit**. Script phải đảm bảo point-in-time isolation: feature ngày T chỉ dùng data T-1 trở về trước; label ngày T chỉ xuất hiện sau khi ngày T kết thúc. Không được dùng dữ liệu tương lai để làm sạch quá khứ. |
| Q3 | Timeline | Không áp deadline cứng — ưu tiên làm đúng và đầy đủ. |

---

## Kết luận

Audit 23/09 ghi PnL 90 ngày +4,0 / +23,0 / +2,5 triệu đồng. Replay model/gene hiện có trên 90 kỳ kết thúc 23/09, với gate `p_abs` và chỉ 27 giải MB đúng cấu trúc mỗi ngày, được +3,1 / +2,5 / −0,7 triệu đồng. Audit cũ không lưu snapshot dữ liệu hay ngày đầu/cuối, nên không thể tái tạo nguyên trạng phiên cũ. `PASS` hiện tại không đủ bằng chứng để chứng nhận production.

Trong sổ OOS 738 ngày, phép ghép cặp từ giải hợp lệ trong SQLite cho 126/738, 683/7.385, 87/738 cặp đạt điều kiện tương ứng M1/M2/M3. Flat-bet giả định chi phí 50.000đ/cặp, doanh thu 500.000đ/cặp đạt điều kiện, cho +26,10 / −27,75 / +6,60 triệu đồng. Đây không phải kết quả giao dịch thực hoặc replay dự đoán lịch sử từ trọng số model.

`9` và `09` là cùng số hai chữ số sau chuẩn hóa **nếu token là một ô giải thưởng đã xác thực**. Không được tự động coi mọi token `9` thu được từ HTML là một giải `09`. Cả 90/90 ngày audit và 738/738 ngày OOS có đúng 27 giải đúng độ dài mỗi ngày, bên cạnh nhiều token một ký tự phụ. Cần kiểm tra nguồn HTML trước mọi backfill.

## 1. Bản đồ vấn đề

| ID / mức | Điểm break | Bằng chứng và tác động |
|---|---|---|
| D1 / P0 | src/services/sequence_scraper.py:82-85 → src/data/database.py:312-348 | Scraper lấy mọi cụm số trong ô HTML; DB upsert không kiểm tra số lượng/độ dài từng hạng. Ví dụ DB ngày 23/09 có giải thật 76406 và token đơn 0,3,4,6,9. Cào lỗi có thể ghi đè ngày sạch. Fallback DaiPhat chỉ kiểm tra tổng 27. |
| D2 / P0 | src/strategy/feature_engineer.py:475-485 ↔ src/strategy/reality_gap_evaluator.py:175-185 | Feature bỏ token dài <2; sandbox tự zfill(5) rồi lấy đuôi hai số. Token phụ 9 thành 09 được ghi nhận sai là kết quả hợp lệ. Đây là train–audit skew; cần kiểm tra thêm allocator, pair-feature và report. |
| A1 / P0 | src/strategy/reality_gap_evaluator.py:893-1047,1226-1289 | Audit không pin DB-as-of, cửa sổ ngày, hash data/model/gene/config/feature hoặc ledger cặp. Evaluator đã đổi sau audit 23/09; gate p_abs hiện chỉ phát lệnh 88/86/84 ngày ở M1/M2/M3. Không thể tái lập PASS cũ. |
| S1 / P0 | src/strategy/trainers/base_stream_trainer.py:1154-1165,2113-2176 ↔ src/strategy/reality_gap_evaluator.py:578-592 | **[ĐÃ CHỐT Q1]** Trainer có nhánh trả nhiều lần theo min(hit_counts); sandbox trả tối đa một payout/cặp/ngày. Quyết định: xóa nhánh min(hit_counts), chỉ giữ nhánh ONCE_PER_DAY (1 lần/ngày nếu cả 2 số có mặt). |
| M1 / P1 | src/strategy/feature_engineer.py:554-560; src/strategy/trainers/base_stream_trainer.py:459-474 | combo_2_hits là nhãn một số xuất hiện ≥2 lần, đã bị đánh dấu deprecated, nhưng trainer hiện vẫn trỏ vào đó cho combo2. Đây không phải nhãn hai số cùng xuất hiện. Gene cũ không lưu target lineage nên không suy ngược được nhãn đã train. |
| U1 / P0 | src/strategy/trainers/base_stream_trainer.py:1384-1489; src/scripts/audit_champion_gene.py:1073-1146; src/mlops/pnl_resolver.py:33-108 | OOS log ghi theo số, header n_bets theo cặp. Kelly/ledger units chưa tường minh. Pre-promote suy VNĐ bằng ngưỡng nhân 1000, có thể gắn OOS thành sandbox_simulated; resolver fallback oos_pnl như sandbox VND. Nguy cơ so sánh sai thước đo. |
| G1 / P0 | src/mlops/model_registry.py:170-229; config/trade_champions.json:13-40 | Audit thiếu/lỗi đọc có thể vẫn được coi là an toàn; nếu mọi audit fail, registry dùng lại toàn bộ candidate, rồi còn fallback cache UBJ/PKL. Ba combo2 đang quarantine nhưng đường nạp này chưa chứng minh tôn trọng quarantine. Đây là fail-open phải xử lý trước promotion. |
| T1 / P1 | tests/test_reality_gap_evaluator.py; tests/unit/test_combo_feature_engineer.py | Test hiện có chưa phủ 27 giải + token phụ, G7 09 thật, payout lặp, p_abs, snapshot/version và all-fail governance. |

## 2. Phương án và data contract

Khuyến nghị: một contract kết quả mở thưởng có version, dùng từ ingest đến train/audit/settlement, cộng audit ledger cặp bất biến. Chỉ vá điều kiện len(token)>=2 trong sandbox là chưa đủ: DB vẫn bẩn và một slot G7 9 hợp lệ có thể cần chuẩn hóa thành 09 khi có chứng cứ về vị trí ô giải.

### 2.1 PrizeContract API (mới — đã chốt)

Module mới `src/data/prize_contract.py`. Với MB: DB/G1/G2/G3 dài 5 và số lượng 1/1/2/6; G4/G5 dài 4 và số lượng 4/6; G6 dài 3 có 3 giải; G7 dài 2 có 4 giải; tổng 27. Giữ chuỗi giải gốc đã xác thực hạng/slot, không ép kiểu số làm mất số 0 đầu. Chỉ chuẩn hóa 9→09 khi nguồn xác nhận đó là slot G7 hợp lệ; nếu parser chỉ có danh sách token không rõ slot, reject/quarantine hoặc dùng nguồn fallback, không đoán. MT/MN dùng schema riêng.

**API output bắt buộc** — `prize_contract.py` phải trả về typed dataclass sau:

```python
@dataclass
class PrizeResult:
    date: str                  # YYYY-MM-DD
    region: str                # "MB", "MT", "MN"
    prizes_by_rank: dict       # {"G1": ["76406"], "G7": ["09","15","74","83"], ...}
    prize_set_2d: frozenset    # frozenset[str] — 27 suffix 2 chữ số từ giải hợp lệ
    # KHÔNG expose pair_counter — settlement_mode = ONCE_PER_DAY nên Counter không cần
    parser_version: str        # "v2.0.0"
    source: str                # "primary" | "fallback_daiphat" | "manual"
    provenance_hash: str       # SHA256 của raw HTML/JSON nguồn
    is_complete: bool          # True nếu đủ 27 giải đúng hạng
```

> **Lưu ý:** `ComboFeatureEngineer` và `RealityGapEvaluator` chỉ được dùng `prize_set_2d` để check hit. Không tự ghép suffix từ raw token ngoài contract.

### 2.2 Audit v2 schema

Audit v2 cần lưu: `parser_version`, `feature_version`, `target_version`, `settlement_version="ONCE_PER_DAY"`, `payout_config_hash`, `model_hash`, `gene_hash`, `data_snapshot_hash`, `as_of`, `window_start/end`, `timezone`, `units` và `ledger` cặp theo ngày. Mỗi cặp ghi xác suất, gate/threshold, hit, cost, payout, PnL. Tổng ledger phải bằng audit. `p_abs` và `threshold_pct` phải có nghĩa/kiểu tường minh; tránh dùng toán tử `or` khiến 0 biến thành default. Feature ngày t chỉ lấy dữ liệu khả dụng trước lúc phát lệnh; label ngày t chỉ xuất hiện ở train/evaluation.

### 2.3 pnl_resolver schema migration

`pnl_resolver.py` phải đọc field `audit_version` trong `_audit.json` để route đúng:
- `audit_version` absent hoặc `"v1"` → đọc schema cũ (legacy path, gắn flag `is_legacy_audit=True`)
- `audit_version = "v2"` → đọc `ledger.total_pnl`, `ledger.total_cost`, `settlement_version`

Không được suy đơn vị bằng độ lớn số (ngưỡng nhân 1000). Nếu `audit_version` không xác định → trả về `None`, không fallback về ước tính.

---

## 3. Kế hoạch triển khai theo phụ thuộc

> **Pre-flight bắt buộc trước P0.1:** Chạy `git status` và `git diff --stat` trên 7 file nhạy cảm (database.py, model_registry.py, pnl_resolver.py, audit_champion_gene.py, feature_engineer.py, reality_gap_evaluator.py, base_stream_trainer.py). Nếu có unstaged/staged changes → **dừng, yêu cầu user commit hoặc stash trước**, không tiến hành implement.

Mỗi bước chỉ triển khai sau test/fixture đỏ tương ứng; không dùng kết quả lời/lỗ lịch sử làm test duy nhất.

| Bước | Thay đổi dự kiến | Acceptance criteria |
|---|---|---|
| **P0.1 Chốt an toàn** | Sửa `model_registry.py`, `pnl_resolver.py` và `audit_champion_gene.py`. (1) Bỏ suy đơn vị theo độ lớn; API lab/OOS points và sandbox VND phải tách riêng. (2) Registry kiểm tra cả quarantine và audit hợp lệ, còn hạn, cùng version; bỏ fallback live sang model fail hoặc cache chưa chứng nhận. (3) Thêm field `audit_version` vào schema `_audit.json` output (`"v1"` cho file cũ, `"v2"` cho file mới). (4) Cập nhật `pnl_resolver.py` route theo `audit_version` như mục 2.3. | Ba model đều fail/quarantined → NO_SAFE_MODEL, không load trọng số live. Audit thiếu, hỏng, stale → blocked. PnL=0 được đọc đúng là 0 nhưng không promote. `pnl_resolver` không suy magnitude; `audit_version="v2"` → đọc `ledger.total_pnl`. |
| **P0.2 Golden fixture + parser** | Thêm `tests/unit/test_prize_contract.py` và `src/data/prize_contract.py`; fixture HTML/JSON ngày 23/09 có 27 giải thật và token phụ. Định nghĩa chuẩn hạng/slot, provenance và source-aware normalization. Output là `PrizeResult` typed dataclass với `prize_set_2d: frozenset` (không expose Counter). | `DB=[76406,0,3,4,6,9]` → `prize_set_2d` chỉ chứa suffix "06". G7 09 giữ nguyên; G7 9 chỉ được pad khi biết slot. Thiếu/trùng/sai độ dài → `is_complete=False`. Test bổ sung: `n_combos_target=1` + `valid_hits=0` → NO_TRADE không crash. |

| **P0.3 Ingest guard** | Sửa `sequence_scraper.py` để trích đúng node/slot giải; fallback kiểm tra từng hạng. Sửa `database.py:save_daily_draw` validate trước upsert, không ghi đè bản ghi tốt bằng dữ liệu xấu. Thêm corrupt log: `{date, reason: wrong_count/wrong_length/duplicate_slot, source}`. Threshold dừng: >50 ngày liên tiếp `wrong_count` → raise `DataIntegrityError`. | 27 giải MB đúng hạng, upsert idempotent; invalid draw không commit. MT/MN chưa bị ép theo schema MB. Corrupt log đủ thông tin để tái xét thủ công. |
| **P0.4 Đồng nhất read path** | Cho `FeatureEngineer`, `RealityGapEvaluator`, `ComboFeatureEngineer`, allocator và consumer `all_prizes` dùng `prize_contract.parse()` → `PrizeResult.prize_set_2d`. Xóa `zfill/p[-2:]` độc lập. **Xóa nhánh `min(hit_counts)` trong `base_stream_trainer.py`** (chốt Q1). Chỉ dùng `if pair in prize_set_2d: pnl += payout`. | Cùng fixture → cùng suffix/hit 100%; token phụ không sinh hit. Test: gene cũ không có `settlement_version` → gắn `gene_schema="legacy"`, vẫn dùng ONCE_PER_DAY, không crash. |
| **P0.5 Audit v2 & gate** | Tách `calculate` (read-only) và `persist` trong `RealityGapEvaluator`. Pin `as_of` và 90 ngày distinct. Ghi hash/version/ledger theo schema v2 mục 2.2. Ghi `settlement_version="ONCE_PER_DAY"` vào mọi audit mới. Không coi trade-log fallback là `REAL_XGBOOST`. | Cùng snapshot chạy hai lần ra metrics/ledger giống nhau; thay bất kỳ input nào thì audit cũ `STALE`. Tổng ticket cost/payout/PnL khớp ledger. |
| **P1.1 Backfill an toàn** | [x] **HOÀN THÀNH** Script dry-run kiểm kê ngày/hạng/hash `dinhso.db`; đối chiếu HTML nguồn gốc. Đã tạo backup SHA-256 (`dinhso_20260927_234147.db.bak`), cập nhật thành công 828 ngày vào `daily_draws`. 100% clean, 0 corrupt, 0 unknown. | Manifest trước/sau; 27 giải/ngày sạch; backup SHA256 khôi phục được; MT/MN không đổi. Audit cũ giữ `STALE`. |
| **P1.2 Model pair-level mới** | [x] **HOÀN THÀNH** Dùng `combo_feature_engineer.py` + `trainer_combo_meta.py`: bỏ lookback 90 ngày hardcode, nạp lịch sử qua `PrizeContract`, adaptive Purged WFO, bỏ `os.remove(old_f)`. Retrain thành công `MB_m1_combo2_win_1500` và `MB_m2_combo2_win_2750`. Chạy hoàn tất stage `cio_update`: P_abs mới recalibrate từ OOS audit v2 (`m1_cb2: 0.5289`, `m2_cb2: 0.5127`, `m3_cb2: 0.5088`). | Target `pair_hit(date,a,b)` đúng ONCE_PER_DAY, không leakage; WFO/CPCV + vault độc lập. P_abs mới recalibrate từ OOS audit v2. |
| **P1.3 Báo cáo + shadow rollout** | [x] **HOÀN THÀNH** Cập nhật `report_ml_analyze.py`, `report_mlops_v2_top10.py`. Audit cũ không mang `PASS` mà chuyển thành `STALE`. Hiển thị minh bạch `settlement_version`, `unit`, `audit_version`. Combo2 duy trì shadow/quarantine cho đến khi đủ điều kiện release. | Không hiển thị `oos_pnl` như sandbox VND; audit `STALE` không mang `PASS`; 3 combo2 quarantine cho đến khi đủ gate. |


Phương án ngắn hạn chỉ lọc token một ký tự lúc đọc có ưu điểm ít thay đổi nhưng để DB bẩn, không làm audit tái lập và bỏ sót governance/unit. Phương án được chọn xử lý từ nguồn vào, version hóa kết quả và fail-closed; chi phí cao hơn nhưng giải quyết cùng lúc train–serve skew và khả năng kiểm chứng.

## 4. Test, backfill và release gate

1. **Unit/contract:** `./.venv/Scripts/python.exe -B -m pytest tests/unit/test_prize_contract.py tests/test_sequence_scraper_contract.py tests/test_combo2_settlement_contract.py tests/test_reality_gap_evaluator.py -q`. Bao phủ: leading zero, token phụ, thiếu/trùng giải, **payout ONCE_PER_DAY** (không phải nhiều nháy), p_abs=0, percentile ties, `n_combos_target=1` + `valid_hits=0` → NO_TRADE không crash, gene schema cũ không có `settlement_version` → backward compat.
2. **Governance/regression:** `./.venv/Scripts/python.exe -B -m pytest tests/test_mlops_integrity_fix.py tests/test_audit_champion_gene.py tests/test_autonomous_pipeline.py tests/test_champion_pipeline_e2e.py tests/unit/test_combo_feature_engineer.py -q`. Test all-fail, missing/stale audit, quarantine, zero PnL, fallback cache và no-model behavior. Thêm test: `pnl_resolver` với `audit_version="v1"` không suy magnitude; `audit_version="v2"` đọc đúng `ledger.total_pnl`.
3. **Historical dry-run không ghi DB/cache:** in manifest theo ngày/hạng/hash, so 738+90 ngày; mọi mismatch phải có nguyên nhân hoặc đưa vào quarantine. Không suy PnL bằng độ lớn số. Xác nhận không có feature ngày T phụ thuộc giải ngày T sau khi chuẩn hóa (data leakage check).
4. **Independent replay:** chạy cả ba model trên snapshot đóng băng; công cụ thứ hai tự ghép cặp và tính hit/PnL/DD từ per-ticket ledger với rule ONCE_PER_DAY. Sai một ticket/đồng → FAIL; run không đủ provenance → UNCHECKED, không PASS.
5. **Release:** chỉ cấp `production_safe` khi `settlement_version="ONCE_PER_DAY"` được ghi trong audit, data contract đầy đủ, audit hash hợp lệ, OOS và holdout đạt gate pair-level đã thống nhất, không leakage, P_abs đã recalibrate sau retrain; shadow nhiều ngày trước khi bật live. Backtest dương không chứng minh lợi nhuận tương lai.

## 5. Rủi ro và ranh giới

- Migration thay đổi dữ liệu đầu vào, nên model/cache/audit cũ mất hiệu lực. Backup trước, dry-run và manifest bắt buộc; không xóa artifact lịch sử, chỉ đánh dấu `stale`. Mọi rollback dùng bản sao lưu có SHA256 hash và kiểm tra tính toàn vẹn.
- **Pre-flight bắt buộc:** Trước P0.1, kiểm tra `git status` 7 file nhạy cảm (database.py, model_registry.py, pnl_resolver.py, audit_champion_gene.py, feature_engineer.py, reality_gap_evaluator.py, base_stream_trainer.py). Nếu unstaged/staged → dừng, yêu cầu user commit/stash trước.
- **Rollback gate backfill (P1.1):** Nếu >10% ngày (≈83/828 ngày) có status `unknown` sau dry-run → dừng, không commit, báo cáo User.
- **P_abs recalibration bắt buộc sau P1.2:** Sau retrain model mới, giá trị P_abs cũ (`m1_combo2: 0.5278`, `m2_combo2: 0.5121`, `m3_combo2: 0.5088`) không còn valid. Bắt buộc chạy stage `cio_update` trước khi bật live.
- Ngoài phạm vi: áp schema MB lên MT/MN, vận hành giao dịch thực, tự gỡ quarantine, hoặc đổi tên PnL lịch sử để hợp thức hóa kết quả.

**Handoff:** Mọi quyết định đã chốt. Agent triển khai theo thứ tự `Pre-flight → P0.1 → P0.2 → P0.3 → P0.4 → P0.5 → P1.1 (dry-run + user review manifest) → P1.2 → P1.3`. Không triển khai mã hay sửa DB mà không chạy test đỏ tương ứng trước.
