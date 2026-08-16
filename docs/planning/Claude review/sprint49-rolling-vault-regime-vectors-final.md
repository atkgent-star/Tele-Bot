# Sprint 49: Rolling 120-Day Vault & Regime Vectors — Bản Hoàn Thiện
*Hội đồng chuyên gia: Chief Quant ML Scientist · AI Systems Architect · Anti-Leakage Data Engineer*
*Đánh giá: Sprint 49 Master Blueprint gốc*
*Version: 2.0 — Final polish trước khi triển khai*

---

## Verdict hội đồng

Sprint 49 tiếp nối đúng mạch tư duy khoa học đã xây dựng qua các sprint trước — đặc biệt việc dùng công thức sai số chuẩn `σ = √(p(1-p)/N)` để chọn kích thước Vault là một bước tiến định lượng rất tốt so với các quyết định "cảm tính" trước đây. Tuy nhiên, khi đối chiếu **Task S49-2 (Soft-Gate)** với chính công thức thống kê mà tài liệu tự đưa ra ở Section 2, hội đồng phát hiện **một mâu thuẫn nội tại nghiêm trọng** — đúng loại rủi ro mà Sprint 42 (Dilution Math), Sprint 43, và Sprint 48 (Two-Tier Gate) đã dày công thiết lập để ngăn chặn.

| # | Vấn đề | Mức độ |
|---|---|---|
| 1 | Soft-Gate Tier 2 dùng ngưỡng tuyệt đối (-100,000đ) không liên hệ với σ đã tính | **Blocking** |
| 2 | Số block "121 Active + 4 Vault = 125" không khớp tổng số ngày thực tế (~122 block) | Quan trọng |
| 3 | PCA (và các thành phần "fit" khác trong Regime Vector) cần refit theo nhịp Vault Rotator | Quan trọng |
| 4 | Thiếu task kiểm định Training-Serving Consistency dù được ghi rõ là trách nhiệm AI Architect | Quan trọng |
| 5 | Monthly Vault Rotator chưa nối rõ với chuỗi retrain-order đã thiết lập (M1/2/3→M8→A→CIO) | Quan trọng |
| 6 | Cửa sổ FFT 30 ngày có thể quá ngắn để phân giải tần số có ý nghĩa (Phân Lớp 3) | Nhẹ |

---

## Mục lục

1. [Vấn đề 1 — Soft-Gate mâu thuẫn với chính thống kê của tài liệu](#1-vấn-đề-1)
2. [Vấn đề 2 — Số block không khớp tổng số ngày](#2-vấn-đề-2)
3. [Vấn đề 3 — PCA cần refit theo nhịp rolling](#3-vấn-đề-3)
4. [Vấn đề 4 — Thiếu test Training-Serving Consistency](#4-vấn-đề-4)
5. [Vấn đề 5 — Vault Rotator cần nối đúng thứ tự retrain](#5-vấn-đề-5)
6. [Vấn đề 6 — Cửa sổ FFT có thể quá ngắn](#6-vấn-đề-6)
7. [Lộ trình Sprint 49 hoàn chỉnh](#7-lộ-trình-hoàn-chỉnh)
8. [Checklist DoD cuối cùng](#8-checklist-dod)

---

## 1. Vấn đề 1 — Soft-Gate mâu thuẫn với chính thống kê của tài liệu (Blocking)

### Phát hiện

Section 2 của chính tài liệu này tính toán rất nghiêm túc: với `N≈120` phiên, sai số chuẩn `σ ≈ ±0.81%` — dùng con số này để lựa chọn kích thước Vault. Đây là bước tiến định lượng tốt.

Nhưng Task S49-2's Soft-Gate lại viết:
```python
tier2_pass = (pnl_vault >= -100_000.0) and (max_dd_vault <= 0.25) and (streak_vault <= int(limit_streak * 0.8))
```

Ngưỡng `-100_000.0` VND là **số tuyệt đối cố định**, hoàn toàn không liên hệ gì với `σ` vừa được tính toán công phu ở Section 2. Đây là một bước lùi về phương pháp luận: tài liệu vừa chứng minh rằng N=120 tạo ra nhiễu mẫu **đo lường được** (`±0.81%`), rồi lại dùng một số tùy ý không dựa trên nhiễu mẫu đó để quyết định promote/reject.

### Vì sao đây là vấn đề nghiêm trọng, không chỉ là "thiếu chặt chẽ"

Câu chuyện minh họa trong "Điểm nghẽn 2" (Siêu Gene m2_combo2 bị loại vì Vault âm nhẹ -0.12%) đúng là một hiện tượng thống kê có thật — **Type II Error (từ chối oan) do nhiễu mẫu nhỏ**. Động cơ nới lỏng Tier 2 là hợp lý. Nhưng **cách thực hiện sai** — dùng ngưỡng tuyệt đối thay vì ngưỡng dựa trên độ tin cậy thống kê — sẽ vô tình **mở lại đúng cánh cửa** mà Sprint 43 (Dilution Math) đã chứng minh rất kỹ: **một edge âm nhỏ, khi Kelly compounding kéo dài đủ lâu, sẽ sụp đổ hình học** — không cần edge âm lớn, chỉ cần âm và kéo dài.

Việc `-100,000đ` là "nhỏ" so với bankroll không có nghĩa là an toàn — vấn đề không phải độ lớn tuyệt đối của con số, mà là **liệu nó có phản ánh edge thật sự âm hay chỉ là nhiễu mẫu**. Một ngưỡng cố định không phân biệt được hai trường hợp này; một ngưỡng dựa trên σ thì có thể.

### Giải pháp — Ngưỡng dựa trên độ tin cậy thống kê, tái sử dụng chính hạ tầng Bootstrap đã có (Task S49-5)

```python
# base_stream_trainer.py — Soft-Gate phiên bản đã sửa

def compute_vault_confidence_bound(
    daily_pnls_vault: list,
    z_score: float = 1.0,   # z=1.0 ≈ 84% one-sided confidence
    n_bootstrap: int = 1000,
) -> dict:
    """
    Thay vì ngưỡng tuyệt đối, dùng Bootstrap Resampling (đã có sẵn cho
    Task S49-5) để tính cận dưới tin cậy của true PnL edge.

    Ý tưởng: nếu ngay cả CẬN DƯỚI (bi quan nhất trong khoảng tin cậy)
    vẫn không quá âm, xem như edge có khả năng thật sự không âm —
    khác với việc PnL điểm (point estimate) chỉ ngẫu nhiên âm nhẹ do mẫu nhỏ.
    """
    import numpy as np
    daily_pnls = np.array(daily_pnls_vault)
    n = len(daily_pnls)

    bootstrap_means = []
    rng = np.random.default_rng(seed=42)
    for _ in range(n_bootstrap):
        sample = rng.choice(daily_pnls, size=n, replace=True)
        bootstrap_means.append(sample.sum())

    bootstrap_means = np.array(bootstrap_means)
    point_estimate = daily_pnls.sum()
    sigma_bootstrap = bootstrap_means.std()

    lower_bound = point_estimate - z_score * sigma_bootstrap

    return {
        "point_estimate":  float(point_estimate),
        "sigma_bootstrap": float(sigma_bootstrap),
        "lower_bound":     float(lower_bound),
        "n_days":          n,
    }


# Trong Two-Tier Gate:
vault_confidence = compute_vault_confidence_bound(daily_pnls_vault)

SOFT_GATE_Z_SCORE = 1.0  # Có thể tune, nhưng phải LÀ Z-SCORE, không phải VND

tier2_pass = (
    vault_confidence["lower_bound"] >= -abs(vault_confidence["sigma_bootstrap"] * 0.5)
    # Cho phép cận dưới âm nhẹ (nửa độ lệch chuẩn), nhưng point estimate
    # càng âm nhiều so với sigma càng khó pass — tự động scale theo nhiễu mẫu thực tế
    and max_dd_vault <= 0.25
    and streak_vault <= int(limit_streak * 0.8)
)

logger.info(
    f"[SOFT-GATE] point_estimate={vault_confidence['point_estimate']:,.0f}, "
    f"sigma={vault_confidence['sigma_bootstrap']:,.0f}, "
    f"lower_bound={vault_confidence['lower_bound']:,.0f} → "
    f"{'PASS' if tier2_pass else 'FAIL'}"
)
```

**Lợi ích của cách tiếp cận này:** với stream có Vault dài hơn/ít nhiễu hơn (σ nhỏ), ngưỡng chấp nhận sẽ tự động khắt khe hơn (gần 0). Với stream có Vault ngắn/nhiễu nhiều (σ lớn — đúng trường hợp N=120), ngưỡng chấp nhận nới rộng hơn một cách **có cơ sở**, không phải vì "-100,000đ nghe có vẻ nhỏ".

**DoD Vấn đề 1:**
- [ ] Soft-Gate dùng `compute_vault_confidence_bound()`, không dùng ngưỡng VND cố định
- [ ] `SOFT_GATE_Z_SCORE` là hằng số có thể tune và có tài liệu giải thích ý nghĩa thống kê
- [ ] Test: với 2 chuỗi PnL có cùng tổng nhưng độ biến thiên khác nhau, xác nhận ngưỡng chấp nhận thay đổi tương ứng theo σ
- [ ] Re-test ví dụ minh họa "Siêu Gene m2_combo2" với cơ chế mới, xác nhận nó pass được

---

## 2. Vấn đề 2 — Số block không khớp tổng số ngày (Quan trọng)

### Phát hiện

Tài liệu tuyên bố: `121 Active Blocks + 4 Vault Blocks = 125 blocks`. Nhưng `125 × 30 = 3,750 ngày`.

Tổng thời gian thực tế (kế thừa từ Sprint 48): `2016-06-01 → 2026-08-15 ≈ 3,666 ngày`. Với block 30 ngày: `3,666 / 30 ≈ 122 blocks` — **khớp với con số Sprint 48 đã dùng (116 Active + 6 Vault = 122)**.

Sprint 49 giảm Vault từ 6→4 block (180→120 ngày). Nếu tổng số block không đổi (122), Active Pool đáng lẽ phải **tăng lên 118 block** (122-4), không phải 121. Chênh lệch **~3 block (~84-90 ngày)** không có lời giải thích trong tài liệu.

### Giải pháp — Test tự động đối chiếu, tránh lỗi số học tái diễn

```python
# tests/unit/test_partition_manifest_consistency.py

TOTAL_CALENDAR_DAYS = (
    datetime.fromisoformat("2026-08-15") - datetime.fromisoformat("2016-06-01")
).days  # ≈ 3666

def test_block_count_consistency():
    """
    Xác nhận Active Blocks + Vault Blocks luôn khớp với tổng số ngày thực tế.
    Đây là loại lỗi số học đã xảy ra ở Sprint 48 (116 vs 122 gây nhầm lẫn)
    và tái diễn ở Sprint 49 (121+4=125 vs thực tế ~122) — cần chốt bằng
    test tự động thay vì chỉ kiểm tra bằng tay mỗi lần.
    """
    manifest = json.loads(Path("src/data/partition_manifest.json").read_text())
    n_active = len(manifest["train_blocks"]) + len(manifest.get("holdout_blocks", []))
    n_vault  = len(manifest["vault_holdout_blocks"])
    expected_total = TOTAL_CALENDAR_DAYS // manifest["block_size_days"]

    assert abs((n_active + n_vault) - expected_total) <= 1, (
        f"Tổng block ({n_active + n_vault}) không khớp tổng ngày thực tế "
        f"({expected_total} block kỳ vọng). Chênh lệch: "
        f"{(n_active + n_vault) - expected_total} block. Kiểm tra lại "
        f"start_date/end_date/block_size_days trong generate_manifest()."
    )
```

**DoD Vấn đề 2:**
- [ ] Xác minh lại con số 121 — nếu là lỗi đánh máy, sửa thành 118 (hoặc điều chỉnh `end_date`/`start_date` nếu có lý do thực sự khác)
- [ ] `test_block_count_consistency()` chạy PASS, và được thêm vào CI để tự động bắt lỗi số học tương tự trong các Sprint tương lai

---

## 3. Vấn đề 3 — PCA cần refit theo nhịp rolling (Quan trọng)

### Phát hiện

`MarketRegimeVectorBuilder.fit_pca()` fit một lần trên `train_history_df`. Nhưng Task S49-3 giới thiệu **Monthly Vault Rotator** — Train window trượt mỗi tháng. Nếu PCA chỉ fit một lần (tại thời điểm triển khai Sprint 49) và không bao giờ refit theo nhịp rolling hàng tháng, chính tính năng Regime Vector — vốn được thiết kế để **phát hiện Regime Shift** — sẽ dần trở nên **chính nó cũng bị stale**, đúng vấn đề "Điểm Nghẽn 1" mà toàn bộ Sprint 49 ra đời để giải quyết. Đây là một nghịch lý cần tránh.

### Giải pháp

```python
# monthly_vault_rotator.py — thêm bước refit PCA vào chu trình

def run_monthly_rotation():
    # ... các bước dịch chuyển block, cập nhật manifest như đã mô tả ...

    from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder

    new_train_df = load_new_active_pool_data()
    builder = MarketRegimeVectorBuilder(window_size=30)
    builder.fit_pca(new_train_df)
    builder.save_pca_snapshot(f"cache/regime_pca/pca_{datetime.now().strftime('%Y%m')}.pkl")

    logger.info(f"[VAULT ROTATOR] PCA refit hoàn tất cho chu kỳ {datetime.now().strftime('%Y-%m')}")
```

**DoD Vấn đề 3:**
- [ ] `run_monthly_rotation()` gọi `fit_pca()` mỗi lần trượt cửa sổ, không phải chỉ 1 lần duy nhất khi triển khai
- [ ] PCA snapshot được versioning theo tháng, có thể truy vết lịch sử thay đổi cấu trúc phương sai

---

## 4. Vấn đề 4 — Thiếu test Training-Serving Consistency (Quan trọng)

### Phát hiện

Metadata của tài liệu ghi rõ trách nhiệm của **Principal AI Systems Architect** bao gồm *"Training-Serving Consistency"*. Nhưng rà soát toàn bộ 6 Task, **không có task nào kiểm định** rằng `compute_daily_regime_vector()` cho ra kết quả **giống hệt nhau** khi được gọi ở chế độ batch (lúc train, lặp qua hàng loạt dòng lịch sử) so với chế độ inference (lúc live, gọi 1 lần cho "hôm nay"). Đây là rủi ro production kinh điển — training-serving skew — có thể âm thầm làm hỏng mọi lợi ích của Regime Vector nếu 2 code path lệch nhau dù chỉ một chút.

### Giải pháp

```python
# tests/unit/test_regime_vector_training_serving_consistency.py

def test_batch_vs_live_regime_vector_identical():
    """
    Lấy một ngày T bất kỳ trong lịch sử. Tính regime vector 2 cách:
    1. Batch mode: trong vòng lặp xử lý toàn bộ historical dataframe
    2. Live/inference mode: gọi riêng lẻ compute_daily_regime_vector()
       chỉ với cửa sổ 30 ngày [T-30, T-1] như lúc chạy live thực tế

    Hai kết quả PHẢI giống hệt nhau (trong sai số float).
    """
    builder = MarketRegimeVectorBuilder(window_size=30)
    builder.fit_pca(historical_train_df)

    test_date = "2025-06-15"

    batch_vectors = builder.compute_batch(historical_train_df)
    batch_result = batch_vectors.loc[batch_vectors["date"] == test_date]

    sub_df_30d = historical_train_df[
        (historical_train_df["date"] < test_date)
    ].tail(30)
    live_result = builder.compute_daily_regime_vector(sub_df_30d)

    for dim in range(16):
        assert abs(batch_result[f"regime_dim_{dim}"].values[0] - live_result[f"z_{dim}"]) < 1e-6, (
            f"Lệch giữa batch và live tại dim {dim} — Training-Serving Skew phát hiện!"
        )
```

**DoD Vấn đề 4:**
- [ ] Thêm Task S49-4b (hoặc mở rộng S49-4): Test Training-Serving Consistency
- [ ] Test chạy trên ít nhất 5 ngày ngẫu nhiên khác nhau trong lịch sử, không chỉ 1 ngày

---

## 5. Vấn đề 5 — Vault Rotator cần nối đúng thứ tự retrain (Quan trọng)

### Phát hiện

Task S49-3 mô tả khá chung chung: *"Cập nhật `partition_manifest.json` và kích hoạt `AutoTrainManager`."* Không nhắc đến chuỗi phụ thuộc retrain đã thiết lập rất công phu qua các sprint trước: M1/M2/M3 phải retrain và verify xong trước M8, M8 xong trước A_Allocator, và CIO Advisor phải chạy lại sau cùng để cập nhật P_abs. Với chu kỳ **hàng tháng** (tần suất cao hơn nhiều so với các lần retrain thủ công trước đây), bất kỳ sai sót nào trong thứ tự sẽ **lặp lại đều đặn mỗi tháng** thay vì là sự cố một lần.

### Giải pháp

```python
# monthly_vault_rotator.py — chuỗi thực thi tường minh

def run_monthly_rotation():
    update_manifest_and_shift_window()
    refit_regime_pca()  # Vấn đề 3

    retrain_all_m1_m2_m3_streams()
    assert run_script("scripts/verify_retrain_order_sprint42.py") == 0, \
        "M1/M2/M3 chưa retrain đúng — dừng chuỗi rotation tháng này."

    retrain_m8_consensus()
    retrain_a_allocator()

    assert run_script("scripts/verify_p_abs_recomputed_post_cpcv.py") == 0, \
        "P_abs stale — dừng trước khi promote bất kỳ champion mới nào."

    CIOConfidenceAdvisor().run_full_advisory(all_streams)

    logger.info(f"[VAULT ROTATOR] Chu kỳ tháng {datetime.now().strftime('%Y-%m')} hoàn tất, đúng thứ tự.")
```

**DoD Vấn đề 5:**
- [ ] `run_monthly_rotation()` gọi tường minh từng bước theo đúng thứ tự đã thiết lập, không phải "kích hoạt AutoTrainManager" mơ hồ
- [ ] Mỗi bước có `assert`/gate rõ ràng — dừng chu trình nếu bước trước fail, không âm thầm tiếp tục
- [ ] Log rõ ràng mỗi lần rotation chạy để dễ audit về sau (đặc biệt hữu ích khi chạy hàng tháng, tự động)

---

## 6. Vấn đề 6 — Cửa sổ FFT có thể quá ngắn (Nhẹ, khuyến nghị)

### Phát hiện

Phân Lớp 3 (Spectral FFT) dùng chung cửa sổ 30 ngày với các phân lớp khác. Với FFT trên chuỗi 30 điểm, độ phân giải tần số bị giới hạn nghiêm trọng (chỉ ~15 bin tần số khả dụng theo Nyquist), khiến việc phân biệt "chu kỳ dài" với "nhiễu trắng" — đúng mục tiêu của phân lớp này — trở nên khó khăn về mặt toán học tín hiệu.

### Giải pháp — Không bắt buộc, nhưng nên cân nhắc

```python
class MarketRegimeVectorBuilder:
    def __init__(self, window_size: int = 30, spectral_window_size: int = 90):
        self.window_size = window_size
        self.spectral_window_size = spectral_window_size  # Riêng cho Phân Lớp 3
        # Cửa sổ dài hơn không gây leakage (vẫn tuân thủ ranh giới T-1),
        # chỉ đánh đổi độ phân giải tần số với độ "mới" của dữ liệu.
```

**DoD Vấn đề 6 (không blocking):**
- [ ] Cân nhắc tách `spectral_window_size` riêng, dài hơn `window_size` chung, nếu A/B Ablation (Task S49-5) cho thấy Phân Lớp 3 không đóng góp Feature Importance đáng kể với cửa sổ 30 ngày

---

## 7. Lộ trình Sprint 49 hoàn chỉnh

```
S49-1: Manifest 121+4
    └── [XÁC MINH] Số block khớp tổng ngày thực tế (Vấn đề 2)
        └── test_block_count_consistency() thêm vào CI

S49-2: Two-Tier Soft Gate
    └── [SỬA] Dùng Bootstrap Confidence Bound thay ngưỡng VND cố định (Vấn đề 1)
        └── Re-validate với ví dụ "Siêu Gene m2_combo2" gốc

S49-3: Monthly Vault Rotator
    ├── [BỔ SUNG] Refit PCA mỗi chu kỳ (Vấn đề 3)
    └── [BỔ SUNG] Chuỗi retrain tường minh, tái dùng verify scripts đã có (Vấn đề 5)

S49-4: MarketRegimeVectorBuilder
    ├── [XÂY DỰNG] 4 phân lớp như đặc tả gốc
    ├── [CÂN NHẮC] spectral_window_size riêng dài hơn (Vấn đề 6)
    └── [BỔ SUNG] Test Training-Serving Consistency (Vấn đề 4)

S49-5: A/B Ablation Benchmark
    └── Giữ nguyên, tái sử dụng bootstrap machinery cho cả Vấn đề 1

S49-6: QA Pro 6-Layer
    └── Giữ nguyên
```

---

## 8. Checklist DoD cuối cùng

```
□ Soft-Gate dùng compute_vault_confidence_bound(), không dùng -100,000đ cố định
□ Re-test "Siêu Gene m2_combo2" pass được dưới cơ chế mới
□ test_block_count_consistency() PASS, thêm vào CI pipeline
□ Số 121 Active Blocks đã được xác minh/sửa lại đúng
□ fit_pca() được gọi lại mỗi chu kỳ Monthly Vault Rotator
□ run_monthly_rotation() có chuỗi assert tường minh: M1/2/3 → verify → M8 → A → CIO
□ test_regime_vector_training_serving_consistency() PASS trên ≥5 ngày mẫu
□ Feature Importance của Phân Lớp 3 (Spectral) được xem xét, cân nhắc window riêng nếu cần
□ Go/No-Go Decision Matrix áp dụng nhất quán: quyết định per-stream hay toàn hệ thống
    cần làm rõ trước khi chạy A/B Ablation
```

---

*Bản hoàn thiện được xây dựng bởi Hội đồng chuyên gia AI dựa trên Sprint 49 Master Blueprint gốc*
*Version: 2.0 | Liên kết: sprint48-cpcv-architecture-final.md · dilution-math-diagnosis-sprint43.md*
