# Sprint 48: 10-Year CPCV Architecture — Bản Hoàn Thiện
*Hội đồng chuyên gia: Chief Quant ML Scientist · AI Systems Architect · Data Engineer · Anti-Leakage QA*
*Đánh giá: Sprint 48 Master Blueprint gốc*
*Version: 2.0 — Final polish trước khi triển khai*

---

## Verdict hội đồng

Kiến trúc CPCV (Combinatorial Purged Cross-Validation, tham chiếu López de Prado) là hướng đi **đúng đắn về mặt triết lý** — 3 Pain Point (Mù phân phối hiện đại, Pha loãng tín hiệu, Không học được Alpha bất biến) đều là chẩn đoán chính xác và có bằng chứng thực tế (13,800+ trials audit). Tuy nhiên, khi hội đồng tính toán chi tiết cơ chế phân khối ngẫu nhiên đề xuất, phát hiện **1 vấn đề thống kê nghiêm trọng** làm suy yếu chính lợi ích mà kiến trúc này hướng tới, cùng **4 điểm cần bổ sung** trước khi triển khai.

| # | Vấn đề | Mức độ |
|---|---|---|
| 1 | Chia block-level ngẫu nhiên mịn (30 ngày) tạo ra quá nhiều điểm giáp ranh → purge ăn mất ~20%+ dữ liệu không đều | **Blocking** |
| 2 | Two-Tier Gate pseudocode chỉ check `max_dd`, bỏ sót `max_lose_streak` đã thiết lập ở Sprint 42/43 | **Blocking** |
| 3 | Warm-start (cơ chế sẵn có) xung đột với Fit-on-Train Encoder Isolation mới | Quan trọng |
| 4 | P_abs/CIO Advisor từ champion WFO cũ sẽ stale sau khi retrain CPCV — chưa có gate xác nhận | Quan trọng |
| 5 | 5 fold dùng `seed+i` độc lập là combinatorial yếu hơn true CPCV — một số block có thể không bao giờ vào tập Train | Cần cải thiện |

---

## Mục lục

1. [Vấn đề 1 — Bùng nổ điểm giáp ranh do chia block mịn](#1-vấn-đề-1)
2. [Vấn đề 2 — Two-Tier Gate thiếu max_lose_streak](#2-vấn-đề-2)
3. [Vấn đề 3 — Warm-start xung đột Encoder Isolation](#3-vấn-đề-3)
4. [Vấn đề 4 — P_abs stale sau khi retrain CPCV](#4-vấn-đề-4)
5. [Vấn đề 5 — Combinatorial coverage chưa đảm bảo](#5-vấn-đề-5)
6. [Điểm cần làm rõ nhỏ](#6-điểm-cần-làm-rõ)
7. [Lộ trình Sprint 48 hoàn chỉnh](#7-lộ-trình-hoàn-chỉnh)
8. [Checklist DoD cuối cùng](#8-checklist-dod)

---

## 1. Vấn đề 1 — Bùng nổ điểm giáp ranh do chia block mịn (Blocking)

### Phát hiện

Thiết kế hiện tại: 116 block Active Pool (30 ngày/block), chia ngẫu nhiên 50/50 (Bernoulli độc lập từng block) thành Train/Val. Với chuỗi nhị phân ngẫu nhiên độ dài 116, số lượng vị trí "đổi loại" giữa 2 block liền kề kỳ vọng:

```
E[số điểm giáp ranh] = (116-1) × P(2 block liền kề khác loại)
                      = 115 × 0.5 ≈ 57.5 điểm giáp ranh
```

So sánh với WFO tuần tự cũ: **chỉ 1 điểm giáp ranh/fold** (5 fold = 5 điểm giáp ranh tổng cộng). Thiết kế CPCV mới tạo ra **~57 điểm giáp ranh mỗi fold** — gấp hơn 10 lần.

Mỗi điểm giáp ranh cần Purge 7 ngày **cả hai phía** (Luật 2). Với block chỉ dài 30 ngày:
- Block có **1 phía** giáp khác loại (~50% số block): mất `7/30 ≈ 23%` nội dung.
- Block có **cả 2 phía** giáp khác loại (~25% số block, vì `P(trái khác) × P(phải khác) = 0.5×0.5`): mất `14/30 ≈ 47%` nội dung.
- Chỉ block nằm giữa 2 block **cùng loại** (~25% số block) mới giữ nguyên 100%.

**Ước tính tổng thiệt hại:** với ~57 điểm giáp ranh, mỗi điểm ăn 7 ngày từ 2 phía, thiệt hại gộp có thể lên đến **~20-23% Active Pool** — một con số không hề nhỏ, và quan trọng hơn, **phân bố không đều**: một số block Validation gần như bị purge sạch (chỉ còn ~16/30 ngày hoặc ít hơn), khiến kích thước hiệu dụng của tập Val dao động mạnh và khó kiểm soát giữa các fold.

### Giải pháp — Chia theo NHÓM lớn, không chia theo từng block đơn lẻ

Đây chính xác là cách các paper CPCV gốc (López de Prado, "Advances in Financial Machine Learning") thực hiện: dùng **nhóm tổ hợp (combinatorial groups)**, không phải Bernoulli độc lập từng đơn vị nhỏ nhất.

```python
# src/strategy/cpcv_block_splitter.py — SỬA thiết kế phân bổ

GROUP_SIZE_BLOCKS = 10   # Mỗi nhóm ~10 block × 30 ngày = ~300 ngày (10 tháng)
# Với 116 block Active Pool → ~11-12 nhóm lớn

def build_contiguous_groups(all_blocks: list, group_size: int = GROUP_SIZE_BLOCKS) -> list:
    """
    Gom các block 30-ngày liên tiếp thành nhóm lớn TRƯỚC khi phân bổ ngẫu nhiên.
    Giảm số điểm giáp ranh từ ~57 xuống ~10-12 — giảm purge overhead ~5 lần,
    trong khi vẫn giữ nguyên lợi ích cốt lõi của CPCV: mỗi fold vẫn phủ đều
    khắp thập kỷ vì các NHÓM (không phải block đơn lẻ) được rải ngẫu nhiên.
    """
    groups = []
    for i in range(0, len(all_blocks), group_size):
        groups.append(all_blocks[i:i + group_size])
    return groups


def assign_groups_to_train_val(groups: list, seed: int) -> tuple:
    """
    Random 50/50 Bernoulli ở CẤP ĐỘ NHÓM, không phải cấp độ block.
    Với ~11-12 nhóm, số điểm giáp ranh kỳ vọng chỉ còn ~5-6, thay vì ~57.
    """
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(len(groups))
    n_train_groups = len(groups) // 2

    train_groups = [groups[i] for i in shuffled[:n_train_groups]]
    val_groups = [groups[i] for i in shuffled[n_train_groups:]]
    return train_groups, val_groups
```

**Đánh đổi cần lưu ý:** nhóm lớn hơn (~300 ngày/nhóm) làm giảm độ "mịn" của phân bố ngẫu nhiên trong mỗi fold (mỗi fold giờ có ~11-12 đơn vị thay vì 116), nhưng đây là đánh đổi **hoàn toàn hợp lý** — lợi ích cốt lõi của CPCV (rải đều khắp thập kỷ, tránh mù giai đoạn) vẫn được giữ nguyên vì các nhóm được chọn ngẫu nhiên từ khắp 10 năm, trong khi chi phí purge giảm mạnh.

### Bổ sung Test bắt buộc

```python
# tests/unit/test_cpcv_block_splitter.py — thêm test này
def test_purge_overhead_within_acceptable_range():
    """
    Xác nhận tổng số ngày bị purge không vượt quá 10% Active Pool.
    Nếu vượt, thiết kế nhóm (GROUP_SIZE_BLOCKS) cần điều chỉnh lớn hơn.
    """
    splitter = CombinatorialPurgedBlockSplitter(n_folds=5)
    for fold in splitter.split(df_10y_mock):
        total_purged_days = (
            fold.n_train_blocks + fold.n_val_blocks) * 30 - len(fold.train_indices) - len(fold.val_indices)
        purge_pct = total_purged_days / (fold.n_train_blocks + fold.n_val_blocks) / 30
        assert purge_pct < 0.10, (
            f"Fold {fold.fold_id}: purge overhead {purge_pct:.1%} vượt ngưỡng 10%. "
            f"Cần tăng GROUP_SIZE_BLOCKS."
        )
```

**DoD Vấn đề 1:**
- [ ] Thay Bernoulli block-level bằng phân bổ theo NHÓM (`GROUP_SIZE_BLOCKS ≈ 10`)
- [ ] Test `test_purge_overhead_within_acceptable_range()` PASS, purge < 10% Active Pool
- [ ] Log rõ ràng số điểm giáp ranh thực tế mỗi fold, so sánh trước/sau thay đổi thiết kế

---

## 2. Vấn đề 2 — Two-Tier Gate thiếu max_lose_streak (Blocking)

### Phát hiện

Pseudocode Task S48-3:
```python
if pnl_10y > 0 and pnl_vault > 0 and max_dd_10y <= gene.get("max_dd_limit", 1.0):
    # PROMOTED TO CHAMPION!
```

Chỉ kiểm tra `max_dd_10y`. Sprint 42/43 đã thiết lập rất kỹ lưỡng rằng **Outer Gate phải kiểm tra CẢ drawdown lẫn max_lose_streak** — một chiến lược có thể có drawdown chấp nhận được nhưng chuỗi thua liên tiếp cực dài (rủi ro tâm lý/vận hành thực tế), hoặc ngược lại. Nếu Sprint 48 chỉ mang theo `max_dd`, đây là một **thoái lui (regression)** so với thành quả đã đạt được.

### Giải pháp — Mang theo đầy đủ cả hai tiêu chí, Vault dùng ngưỡng nghiêm ngặt hơn

```python
# Two-Tier Gate — phiên bản đầy đủ, không bỏ sót check nào từ Sprint 42/43

gate_eval_10y = self._evaluate_gene_on_daily_results(
    cand["daily_results_eval"], gene, win_payout, cost
)
pnl_10y      = gate_eval_10y["kelly_pnl"]
max_dd_10y   = gate_eval_10y["max_dd"]
streak_10y   = gate_eval_10y["max_lose_streak"]

vault_eval   = self._evaluate_gene_on_daily_results(
    cand["vault_results_eval"], gene, win_payout, cost
)
pnl_vault    = vault_eval["kelly_pnl"]
max_dd_vault = vault_eval["max_dd"]
streak_vault = vault_eval["max_lose_streak"]

dd_limit     = gene.get("max_dd_limit", 0.50)
streak_limit = gene.get("max_l_streak_limit", 30)

# Vault là bài kiểm tra CUỐI CÙNG, mô phỏng gần nhất với live thực tế
# → áp ngưỡng nghiêm ngặt hơn Tier 1 (vd 80% của limit gốc)
VAULT_STRICTNESS_FACTOR = 0.80
vault_dd_limit     = dd_limit * VAULT_STRICTNESS_FACTOR
vault_streak_limit = int(streak_limit * VAULT_STRICTNESS_FACTOR)

if (
    pnl_10y > 0 and pnl_vault > 0
    and max_dd_10y <= dd_limit
    and streak_10y <= streak_limit
    and max_dd_vault <= vault_dd_limit
    and streak_vault <= vault_streak_limit
):
    # PROMOTED TO CHAMPION!
    pass
else:
    fail_reasons = []
    if pnl_10y <= 0: fail_reasons.append("pnl_10y<=0")
    if pnl_vault <= 0: fail_reasons.append("pnl_vault<=0")
    if max_dd_10y > dd_limit: fail_reasons.append(f"dd_10y({max_dd_10y:.1%})>limit({dd_limit:.1%})")
    if streak_10y > streak_limit: fail_reasons.append(f"streak_10y({streak_10y})>limit({streak_limit})")
    if max_dd_vault > vault_dd_limit: fail_reasons.append(f"dd_vault({max_dd_vault:.1%})>vault_limit({vault_dd_limit:.1%})")
    if streak_vault > vault_streak_limit: fail_reasons.append(f"streak_vault({streak_vault})>vault_limit({vault_streak_limit})")
    logger.error(f"[TWO-TIER GATE FAILED] {fail_reasons}")
    # Ghi Cemetery như Sprint 42 đã thiết lập
```

**DoD Vấn đề 2:**
- [ ] Cả `max_dd` VÀ `max_lose_streak` đều được kiểm tra ở CẢ Tier 1 và Tier 2
- [ ] Vault (Tier 2) dùng ngưỡng nghiêm ngặt hơn Tier 1 (`VAULT_STRICTNESS_FACTOR`)
- [ ] Log rõ ràng lý do fail cụ thể (không chỉ "FAILED" chung chung) — tiếp nối pattern đã có ở Sprint 42/43
- [ ] Gene fail vẫn được ghi vào Cemetery (giữ nguyên cơ chế đã có)

---

## 3. Vấn đề 3 — Warm-start xung đột Encoder Isolation (Quan trọng)

### Phát hiện

`base_stream_trainer.py` có sẵn cơ chế Warm Start (`xgb_model=existing_model.get_booster()`), tiếp tục học từ checkpoint cũ. Task S48-4 yêu cầu `encode_maps` **cô lập hoàn toàn theo từng Fold** (fit-on-train-only, "Hoàn trả nguyên trạng encode_maps sau khi kết thúc Fold").

Nếu checkpoint cũ được train dưới một phiên bản `encode_maps` khác (từ Fold trước, hoặc từ kiến trúc WFO cũ), warm-start từ checkpoint đó vào một Fold mới với `encode_maps` **mới, khác ánh xạ** sẽ khiến model hiểu sai ý nghĩa của các giá trị categorical đã encode — cùng một số nguyên (vd `5`) có thể đại diện cho hai giá trị Can Chi hoàn toàn khác nhau giữa hai `encode_maps`. Đây là lỗi âm thầm, khó phát hiện qua log thông thường.

### Giải pháp — Vô hiệu hóa Warm Start khi chuyển sang CPCV, hoặc validate schema trước khi dùng

```python
# Trong train(), TRƯỚC khi dùng warm start:

def is_warm_start_safe(existing_model, current_encode_maps: dict) -> bool:
    """
    Warm start chỉ an toàn nếu encode_maps của checkpoint cũ
    HOÀN TOÀN GIỐNG encode_maps hiện tại (cùng schema, cùng ánh xạ).
    Với CPCV Fit-on-Train Isolation, mỗi Fold có encode_maps riêng
    → warm-start giữa các Fold CPCV mặc định KHÔNG AN TOÀN.
    """
    checkpoint_meta_path = "cache/models/.last_encode_maps_snapshot.json"
    if not os.path.exists(checkpoint_meta_path):
        return False  # Không có snapshot để so sánh → an toàn nhất là không warm-start

    with open(checkpoint_meta_path) as f:
        old_maps = json.load(f)

    return old_maps == current_encode_maps  # So sánh CHÍNH XÁC, không chỉ số lượng keys


# Trong train():
if existing_model is not None and hasattr(existing_model, "get_booster"):
    if is_warm_start_safe(existing_model, self.encode_maps):
        fit_params['xgb_model'] = existing_model.get_booster()
        logger.info("🧠 Warm Start: encode_maps khớp — an toàn để tiếp tục.")
    else:
        logger.warning(
            "⚠️ Warm Start BỊ VÔ HIỆU HÓA: encode_maps không khớp checkpoint cũ "
            "(CPCV Fit-on-Train Isolation). Train từ đầu để tránh corrupt feature semantics."
        )
```

**DoD Vấn đề 3:**
- [ ] `is_warm_start_safe()` được thêm vào trước mọi lần dùng warm start trong `train()`
- [ ] Log rõ ràng khi warm-start bị vô hiệu hóa và lý do
- [ ] Chấp nhận trade-off: CPCV Fold đầu tiên của mỗi stream sẽ train chậm hơn (không warm-start) — đây là cái giá hợp lý để đảm bảo đúng đắn

---

## 4. Vấn đề 4 — P_abs stale sau khi retrain CPCV (Quan trọng)

### Phát hiện

Ma trận ảnh hưởng (Section 7 gốc) ghi: *"Mô hình CPCV mới xuất xưởng đúng định dạng file chuẩn nên `model_inference.py` và `dinhso_engine.py` nhận diện và chạy ngay lập tức mà **không cần sửa một dòng code nào**."* Điều này đúng về mặt **tương thích schema file**, nhưng bỏ sót một điểm quan trọng: `p_abs_oos_p10` và `cache/cio_confidence_thresholds.json` (Sprint 47) được tính từ `_oos_audit.jsonl` — log này sẽ **hoàn toàn khác** dưới chế độ CPCV (phân phối ngày khác, phạm vi thời gian khác) so với dưới WFO cũ. Dùng lại giá trị P_abs cũ (tính từ audit log WFO) cho model mới (train theo CPCV) là **không tương thích về mặt thống kê**, dù tương thích về mặt schema file.

### Giải pháp — Gate xác nhận bắt buộc, nối tiếp pattern đã thiết lập

```python
# scripts/verify_post_cpcv_retrain.py
"""
Xác nhận P_abs được TÍNH LẠI sau khi retrain CPCV, không dùng giá trị cũ
tính từ audit log WFO (kiến trúc cũ).
"""
CPCV_DEPLOY_TIMESTAMP = "2026-08-16T00:00:00"  # Điền đúng thời điểm S48 deploy

def verify_p_abs_recomputed_post_cpcv():
    errors = []
    for f in glob.glob("cache/cio_confidence_thresholds.json"):
        data = json.loads(Path(f).read_text())
        for stream, info in data.items():
            computed_at = info.get("computed_at", "")
            if computed_at < CPCV_DEPLOY_TIMESTAMP:
                errors.append(
                    f"{stream}: P_abs tính lúc {computed_at} — TRƯỚC KHI CPCV deploy. "
                    f"Giá trị này dựa trên OOS audit log kiến trúc WFO cũ, "
                    f"KHÔNG đáng tin cậy cho model CPCV mới. Cần chạy lại CIOConfidenceAdvisor."
                )
    return errors
```

**DoD Vấn đề 4:**
- [ ] `verify_p_abs_recomputed_post_cpcv()` chạy PASS trước khi cho phép Live Inference dùng model CPCV mới
- [ ] `CIOConfidenceAdvisor.run_full_advisory()` (Sprint 47) được gọi lại SAU KHI toàn bộ 18 stream retrain CPCV xong
- [ ] Thêm dòng này vào Section 7 (Ma trận ảnh hưởng) của tài liệu gốc — hiện đang bị bỏ sót hoàn toàn

---

## 5. Vấn đề 5 — Combinatorial coverage chưa đảm bảo (Cần cải thiện)

### Phát hiện

Mỗi fold dùng `seed + i` để random 50/50 độc lập. Với 5 lần Bernoulli(0.5) độc lập trên cùng 116 block, xác suất một block cụ thể **không bao giờ** rơi vào tập Train ở CẢ 5 fold: `0.5^5 ≈ 3.1%` → kỳ vọng **~3.6 block** (tương đương ~4 tháng dữ liệu) hoàn toàn không bao giờ được học, hoàn toàn do may rủi của seed. Đây là điểm yếu so với "combinatorial" thực sự trong tên gọi CPCV — cách làm hiện tại gần với "random resampling độc lập nhiều lần" hơn là "phân hoạch tổ hợp có hệ thống".

### Giải pháp — Thêm QA check bắt buộc + cân nhắc nâng cấp lên true combinatorial

```python
# Thêm vào validate_zero_leakage() hoặc một hàm riêng
def validate_block_coverage_balance(all_folds: list, all_blocks: list) -> dict:
    """
    Xác nhận không có block nào bị bỏ rơi hoàn toàn (không bao giờ vào Train)
    hoặc bị lạm dụng hoàn toàn (không bao giờ vào Val) qua toàn bộ các fold.
    """
    train_appearance = {b: 0 for b in range(len(all_blocks))}
    val_appearance   = {b: 0 for b in range(len(all_blocks))}

    for fold in all_folds:
        for b in fold.train_block_ids:
            train_appearance[b] += 1
        for b in fold.val_block_ids:
            val_appearance[b] += 1

    never_trained = [b for b, cnt in train_appearance.items() if cnt == 0]
    never_validated = [b for b, cnt in val_appearance.items() if cnt == 0]

    if never_trained or never_validated:
        logger.warning(
            f"[CPCV COVERAGE] {len(never_trained)} block chưa bao giờ vào Train, "
            f"{len(never_validated)} block chưa bao giờ vào Val qua {len(all_folds)} fold. "
            f"Cân nhắc tăng n_folds hoặc chuyển sang true combinatorial (itertools.combinations)."
        )

    return {"never_trained": never_trained, "never_validated": never_validated}
```

**Khuyến nghị nâng cấp (không bắt buộc ngay, có thể để Sprint sau):** thay `seed+i` bằng `itertools.combinations` chọn tổ hợp nhóm một cách có hệ thống, đảm bảo mỗi nhóm xuất hiện ở cả vai trò Train và Val qua toàn bộ các fold — đúng tinh thần "Combinatorial" trong tên CPCV.

**DoD Vấn đề 5:**
- [ ] `validate_block_coverage_balance()` chạy sau khi sinh đủ 5 fold, log rõ số block bị bỏ sót
- [ ] Nếu số block bị bỏ sót > 5% tổng số → cân nhắc tăng `n_folds` hoặc đổi seed
- [ ] Ghi chú trong docs: nâng cấp lên true combinatorial (`itertools.combinations`) là cải tiến khuyến nghị cho Sprint sau, không phải blocking cho Sprint 48

---

## 6. Điểm cần làm rõ nhỏ

**Số lượng block 116 vs 122:** Section 3 nói "116 KHỐI THÁNG" cho Active Pool, nhưng Task S48-1 và bảng nghiệm thu nói "122 blocks". Hai con số **đều đúng** — 122 = 116 (Active Pool) + 6 (Vault, 180/30=6) — nhưng tài liệu chưa có câu giải thích rõ ràng nối hai con số này lại. Đề xuất thêm 1 dòng: *"Tổng 122 block = 116 block Active Pool + 6 block Vault Holdout (180 ngày ÷ 30 = 6 block)."*

**Seed dùng chung 42:** Toàn hệ thống đã dùng `seed=42` cho nhiều mục đích khác (XGBoost random_state, WFOSplitter cũ). Đề xuất dùng hằng số riêng `CPCV_SPLIT_SEED = 4208` cho việc phân bổ block, tránh nhầm lẫn khi debug dù không có xung đột kỹ thuật thực sự.

**Tiêu chí "≥60 tests":** số lượng test không phải thước đo chất lượng. Đề xuất thay bằng danh sách kịch bản test bắt buộc cụ thể (đã liệt kê khá đủ trong từng Task) thay vì con số đếm tùy ý.

---

## 7. Lộ trình Sprint 48 hoàn chỉnh

```
Phase 0 (đã xong) — Backup

S48-1: Nâng cấp Manifest
    └── [LÀM RÕ] 122 = 116 Active Pool + 6 Vault, thêm câu giải thích

S48-2: CombinatorialPurgedBlockSplitter
    ├── [SỬA] Chia theo NHÓM (~10 block/nhóm), không chia Bernoulli từng block (Vấn đề 1)
    ├── [THÊM] test_purge_overhead_within_acceptable_range()
    └── [THÊM] validate_block_coverage_balance() (Vấn đề 5)

S48-3: Tích hợp CPCV & Two-Tier Gate
    ├── [SỬA] Two-Tier Gate check ĐẦY ĐỦ max_dd + max_lose_streak (Vấn đề 2)
    ├── [THÊM] Vault dùng ngưỡng nghiêm ngặt hơn Tier 1 (VAULT_STRICTNESS_FACTOR)
    └── [THÊM] is_warm_start_safe() trước khi dùng warm-start (Vấn đề 3)

S48-4: Encoder Isolation
    └── [XÁC NHẬN] Warm-start bị vô hiệu hóa đúng khi encode_maps không khớp

[MỚI] RETRAIN TOÀN BỘ 18 STREAM với CPCV
    └── verify_p_abs_recomputed_post_cpcv() PASS (Vấn đề 4)
    └── CIOConfidenceAdvisor.run_full_advisory() chạy lại

S48-5: Cloud Packaging & QA Pro 6 tầng
    └── Giữ nguyên, không có thay đổi thêm
```

---

## 8. Checklist DoD cuối cùng

```
□ CombinatorialPurgedBlockSplitter dùng phân bổ theo NHÓM, không phải Bernoulli từng block
□ test_purge_overhead_within_acceptable_range() PASS, purge < 10% Active Pool
□ Two-Tier Gate check cả max_dd VÀ max_lose_streak, cả Tier 1 và Tier 2
□ Vault (Tier 2) dùng ngưỡng nghiêm ngặt hơn Tier 1
□ is_warm_start_safe() vô hiệu hóa warm-start khi encode_maps không khớp
□ validate_block_coverage_balance() không có block nào bị bỏ rơi hoàn toàn (>5%)
□ Toàn bộ 18 stream retrain CPCV, verify_p_abs_recomputed_post_cpcv() PASS
□ CIOConfidenceAdvisor chạy lại SAU KHI retrain CPCV xong
□ Manifest có câu giải thích rõ 122 = 116 + 6
□ Cemetery ghi nhận gene fail Two-Tier Gate, tiếp nối cơ chế Sprint 42/43
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI dựa trên Sprint 48 Master Blueprint gốc*
*Version: 2.0 | Liên kết: sprint47-vanguard-integrity-final.md · dilution-math-diagnosis-sprint43.md*
