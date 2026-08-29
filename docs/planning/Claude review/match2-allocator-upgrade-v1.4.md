# Kế hoạch Nâng Cấp Kỹ Thuật v1.4: Match 2 (5-D PCA Fit-on-Train) & A_Allocator (Risk-Governed WFO)
**ABI Council Deep Review Round 2 — 2026-08-26**

---

## ⚠️ Lưu ý thẳng thắn trước khi vào chi tiết kỹ thuật

Bản v1.3 xử lý tốt 3 lỗ hổng leakage/exposure đã nêu — đó là kỷ luật kỹ thuật đúng. Nhưng có một điểm cần nói rõ, không phải để phủ nhận công sức, mà vì nó ảnh hưởng trực tiếp đến cách đọc kết quả backtest:

**KQXS là quy trình quay số ngẫu nhiên thật (không phải thị trường tài chính có cấu trúc vi mô, thanh khoản, hay thông tin bất đối xứng).** Không có pipeline PCA, WFO, hay Risk Governor nào tạo ra "edge" thật từ một chuỗi độc lập, đồng phân phối (i.i.d.) đúng nghĩa — nếu quy trình quay số vận hành đúng thiết kế. Hệ quả kỹ thuật cụ thể:

- Với đủ vòng lặp Optuna (100 loops × nhiều streams), xác suất tìm ra một bộ tham số "trông có vẻ" sinh Sharpe dương trên dữ liệu lịch sử **chỉ do multiple-testing / data snooping**, không phải do có edge thật, là rất cao. Đây gọi là **Probability of Backtest Overfitting (PBO)** — càng search nhiều, càng dễ dính.
- Risk Governor (trần 15%) làm đúng việc của nó: giới hạn thiệt hại **nếu** model sai. Nhưng nó không làm cho model "đúng hơn" — nó chỉ giảm tốc độ cháy tài khoản khi model sai.
- Nếu hệ thống này đang hoặc sẽ đem tiền thật ra đặt cược dựa trên output, phần rủi ro tài chính thực sự nằm ở **khoảng cách giữa Sharpe backtest và Sharpe live** — phần này thường sụp rất nhanh khi không có edge thật.

Phần review dưới đây vẫn xử lý đầy đủ yêu cầu kỹ thuật của bạn — leakage, exposure cap, kiến trúc — vì đó là kỷ luật đúng bất kể model có edge thật hay không. Nhưng mình có bổ sung 2 mục mới (§5, §6) chuyên trị đúng vấn đề overfitting-do-search và giám sát live-vs-backtest, vì đây mới là lỗ hổng lớn nhất còn sót lại trong toàn bộ kiến trúc.

---

## 🛡️ Tóm Tắt 3 Khắc Phục Gốc (giữ nguyên từ v1.3, đã đạt chuẩn)

| Lỗ hổng | Giải pháp v1.3 | Đánh giá Council |
|---|---|---|
| Exposure rủi ro 80% | Trần cứng `MAX_EFFECTIVE_EXPOSURE = 0.15`, thu hẹp Optuna space | ✅ Đạt. Xem thêm §5.2 (circuit breaker động). |
| PCA 5-D lookahead leakage | Fit-on-Train per fold, cache raw matrix | ✅ Đúng nguyên lý. Cần bổ sung §2 (embargo + versioning). |
| DB Fallback nuốt Vault | Lọc `vault_cutoff_date` trước khi query | ✅ Đúng hướng. Cần bổ sung §3 (single-source-of-truth). |

---

## 📐 Bổ Sung Kiến Trúc v1.4

### 1. Phân Hệ Match 2: Hoàn thiện Fit-on-Train

Giữ nguyên toàn bộ thiết kế v1.3. Council bổ sung:

- **Embargo period giữa Train/Val**: Nếu feature engineering có dùng rolling window (moving average, lag features) bắc qua ranh giới fold, dữ liệu Val vẫn có thể "nhìn thấy" một phần thông tin từ cuối Train qua cửa sổ trượt. Thêm khoảng đệm (embargo) bằng đúng độ dài window lớn nhất trước khi bắt đầu Val.
  ```python
  embargo_days = max_rolling_window_size  # ví dụ 30 nếu có MA30
  val_start = train_end + embargo_days
  ```
- **Versioning cho `pca_encoder`**: Không dùng chung 1 encoder cho toàn bộ các fold trong 1 WFO run. Mỗi fold phải lưu encoder riêng, gắn `fold_id` vào tên artifact (`pca_encoder_fold_{n}.pkl`), để tránh tình huống encoder của fold cuối bị dùng nhầm cho inference của fold đầu.
- **Sanity check explained variance**: Log `explained_variance_ratio_` của 5 component sau mỗi lần fit. Nếu tổng < 30-40%, 5-D có thể không đủ biểu diễn cấu trúc — cần cảnh báo tự động thay vì âm thầm chấp nhận.

### 2. Phân Hệ A_Allocator: Single-Source-of-Truth cho Vault Cutoff

v1.3 tính `vault_cutoff_date` bằng hàm `get_vault_start_date(vault_days=120)` độc lập với `partition_manifest.json`. Rủi ro: 2 nguồn tính ra 2 ngày khác nhau nếu logic lệch (off-by-one, timezone, ngày nghỉ lễ không có draw).

**Sửa**: Bắt buộc đọc trực tiếp từ `partition_manifest.json`, không tính lại bằng công thức riêng:

```python
import json

def get_vault_cutoff():
    with open("partition_manifest.json") as f:
        manifest = json.load(f)
    return manifest["vault_start_date"]  # nguồn chân lý duy nhất

vault_cutoff_date = get_vault_cutoff()
draws = db.query(DailyDraw).filter(DailyDraw.date < vault_cutoff_date).all()

# Assertion bắt buộc — fail loudly nếu lệch
assert max(d.date for d in draws) < vault_cutoff_date, \
    "VAULT BREACH: Active Pool chứa dữ liệu Vault — dừng training ngay"
```

### 3. Risk Governor: Circuit Breaker Động (mới)

Trần 15% tĩnh xử lý rủi ro **trong 1 ngày**. Nó không xử lý rủi ro **chuỗi ngày thua liên tiếp** — đây là nơi tài khoản thực sự cháy trong thực tế, kể cả khi mỗi ngày đều dưới trần.

Thêm cơ chế giảm exposure động theo drawdown thực tế:

```python
def compute_final_stake_fraction(base_kelly, leverage, stance, recent_drawdown_pct):
    raw_exposure = base_kelly * leverage * stance
    capped = min(raw_exposure, MAX_EFFECTIVE_EXPOSURE)

    # Circuit breaker: giảm dần exposure khi drawdown thực tế tăng
    if recent_drawdown_pct >= 0.30:
        return 0.0  # NO_TRADE — dừng hẳn, cần review thủ công
    elif recent_drawdown_pct >= 0.20:
        return capped * 0.25
    elif recent_drawdown_pct >= 0.10:
        return capped * 0.5

    return capped
```

- `recent_drawdown_pct` tính trên rolling window thực tế (ví dụ 20 ngày live gần nhất), không phải backtest.
- Ngưỡng 10/20/30% là điểm khởi đầu — nên tune riêng, không dùng chung Optuna space với các tham số chiến lược khác (tránh circuit breaker bị "học" để vô hiệu hoá chính nó).

### 4. Audit Log cho Vault Breach & Circuit Breaker Trigger

Mọi lần assertion ở §2 fail hoặc circuit breaker ở §3 kích hoạt phải ghi log riêng (`audit_log/vault_breach.jsonl`, `audit_log/circuit_breaker_events.jsonl`), tuân thủ nguyên tắc READ_ONLY_AUDIT_LOG đã có trong hệ thống — để về sau review được tần suất và nguyên nhân kích hoạt, không chỉ biết là "có xảy ra".

### 5. Kiểm Soát Overfitting-do-Search (mới — quan trọng nhất)

Với 100 loops Optuna × nhiều streams (`match2`, `a_allocator`, `unified_v2`...), nguy cơ lớn nhất không phải leakage kỹ thuật (đã vá) mà là **chọn nhầm bộ tham số chỉ tốt vì may mắn trên tập lịch sử cụ thể**.

**Deflated Sharpe Ratio (DSR)** — điều chỉnh Sharpe theo số lượng trials đã thử:
```python
from scipy.stats import norm

def deflated_sharpe_ratio(sharpe_observed, n_trials, skew, kurtosis, n_obs):
    # Xấp xỉ theo Bailey & López de Prado (2014)
    sr_std = ((1 - skew * sharpe_observed + (kurtosis - 1) / 4 * sharpe_observed**2) / (n_obs - 1)) ** 0.5
    expected_max_sr = sr_std * ((1 - 0.5772) * norm.ppf(1 - 1/n_trials) +
                                  0.5772 * norm.ppf(1 - 1/(n_trials * 2.71828)))
    dsr = norm.cdf((sharpe_observed - expected_max_sr) / sr_std)
    return dsr  # > 0.95 mới coi là có tín hiệu, không phải nhiễu
```

- Tính DSR cho Champion sau mỗi lần chọn ra từ 100 loops. Nếu DSR < 0.95, **không promote lên Champion** dù Sharpe raw có cao.
- Log số lượng trials thực tế đã chạy (kể cả các stream khác trong cùng ngày) vào metadata của Champion, vì DSR phụ thuộc `n_trials` — tính thiếu sẽ đánh giá quá lạc quan.

### 6. Giám Sát Phân Kỳ Live-vs-Backtest (mới)

```python
def check_live_backtest_divergence(live_sharpe_20d, backtest_sharpe, threshold=0.5):
    """
    Nếu Sharpe live rơi quá xa so với backtest kỳ vọng,
    đó là dấu hiệu backtest đã overfit — không phải live 'đang xui'.
    """
    if live_sharpe_20d < backtest_sharpe * threshold:
        trigger_leverage_zero()
        alert("Live Sharpe divergence — model có thể không có edge thật")
```

- Chạy hàng ngày, độc lập với quá trình training.
- Ngưỡng `threshold=0.5` là điểm khởi đầu bảo thủ — Sharpe live dưới 50% kỳ vọng backtest trong 20 ngày là tín hiệu mạnh cần dừng, không phải nhiễu ngắn hạn.

---

## 🧪 Verification Plan v1.4 (bổ sung trên nền v1.3)

### Automated Tests (giữ nguyên 4 test của v1.3, thêm 3 test mới)

5. **Kiểm tra Embargo Period**: Xác nhận không có hàng nào trong $X_{\text{val}}$ mà rolling window của nó chạm vào vùng $X_{\text{train}}$ sau khi trừ embargo.
6. **Kiểm tra Single-Source Vault Cutoff**: So khớp `vault_cutoff_date` đọc từ `partition_manifest.json` với giá trị hardcode kỳ vọng (`2026-04-18`) — fail nếu lệch, bắt buộc review manifest trước khi merge.
7. **Kiểm tra Deflated Sharpe Ratio**: Với dữ liệu giả lập có Sharpe cao nhưng biết trước là nhiễu ngẫu nhiên (permutation test data), xác nhận DSR trả về < 0.95 — tức là hệ thống đúng khi từ chối promote.

### Manual Verification
- Payload đóng gói không vượt quá 50MB (giữ từ v1.3).
- Review thủ công `audit_log/circuit_breaker_events.jsonl` sau mỗi 20 ngày live, không chỉ khi có sự cố.

---

## 📍 Next Steps

1. Vá §2 (embargo + encoder versioning) và §3 (single-source vault cutoff) — mức độ ưu tiên tương đương 3 lỗ hổng gốc, vì cùng nhóm leakage/isolation.
2. Triển khai Circuit Breaker động §3 song song với Risk Governor tĩnh đã có.
3. Bắt buộc tính DSR (§5) trước khi bất kỳ Champion nào được promote — đây là gate cứng, không phải khuyến nghị.
4. Dựng job giám sát Live-vs-Backtest Divergence (§6) chạy độc lập, cắt leverage tự động — đây là lớp bảo vệ cuối cùng nếu §5 vẫn lọt qua một model overfit.
