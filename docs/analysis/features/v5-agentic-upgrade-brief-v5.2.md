# Product Brief: V5.2 Agentic Trading Architecture & Algorithmic Upgrade
## (Bản Hoàn Thiện — Giải Quyết Mâu Thuẫn Nội Bộ V5.1-Updated)

> **Version:** V5.2 | **Ngày:** 2026-07-02
> **Thay thế:** `v5-agentic-upgrade-brief-v5_1.md` (bản cập nhật Epic 0)
> **Lý do có V5.2:** Bản cập nhật vừa upload chứa **3 phát biểu mâu thuẫn nhau** về cùng một câu hỏi (Epic 0 đã chạy chưa, kết luận là gì, Epic 3/4/7 đang ở trạng thái nào). V5.2 giải quyết mâu thuẫn này bằng một quyết định duy nhất, nhất quán xuyên suốt toàn tài liệu.

---

## ⚠️ TRƯỚC KHI ĐỌC TIẾP — MÂU THUẪN ĐÃ PHÁT HIỆN TRONG BẢN CẬP NHẬT

Bản `v5-agentic-upgrade-brief-v5_1.md` (upload) chứa **3 phát biểu loại trừ lẫn nhau** về cùng một vấn đề:

| Vị trí | Phát biểu | Ý nghĩa |
|---|---|---|
| Header (dòng 10-18) | "REVISED — CHƯA THỂ KẾT LUẬN" + "Khôi phục Epic 3,4,7" | Epic 0 **không kết luận được gì** → mở lại tất cả cho an toàn |
| Mục 6 (dòng 104-111) | "🟡 CHỜ BACKTEST", checklist chưa tick | Epic 0 **chưa chạy xong**, vẫn đang chờ |
| Mục 9 (dòng 259) | "Epic 0 → DONE. Kết quả: Random, KHÔNG có signal" + "Epic 3,4,7 PAUSED" | Epic 0 **đã chạy xong**, kết luận rõ ràng là KHÔNG có signal |
| Mục 10 (dòng 271-276) | Epic 3, 4, 7: tất cả "✅ ACTIVE", Sprint 36-37 | Epic 3/4/7 **đang chạy** |

**4 vị trí, 3 kết luận khác nhau, không thể đồng thời đúng.** Đây không phải lỗi định dạng — đây là dấu hiệu quyết định "mở lại Epic 3/4/7" được đưa ra **trước khi** phần lý luận/kết quả được viết xong, rồi các phần sau không được đồng bộ lại.

### Về lập luận thống kê ở Header — Đúng một phần, nhưng phản ứng sai

> *"Chi-squared test chỉ chứng minh phân phối biên là đều (marginal uniformity), KHÔNG chứng minh sự vắng mặt của xác suất có điều kiện (conditional probability)."*

**Đây là nhận xét đúng.** Test Chi-squared/Ljung-Box mà Epic 0 v1 Top xuất chỉ là kiểm định **marginal** (không điều kiện) — thực sự không đủ mạnh để loại trừ khả năng có **conditional dependency** (VD: "số X hay ra sau khi feature Y đạt ngưỡng Z"), và ML hoàn toàn có khả năng khai thác loại pattern này nếu nó tồn tại.

**Nhưng phản ứng đúng với "test A yếu" là nâng cấp lên test mạnh hơn — không phải bỏ luôn việc kiểm định:**

```
Sai:  "Test Chi-squared không đủ mạnh" → "Vậy bỏ Validate-Before-Build,
       khôi phục Epic 3/4/7 về trạng thái active"

Đúng: "Test Chi-squared không đủ mạnh" → "Thêm lớp kiểm định đo đúng
       thứ cần đo: conditional dependency, bằng Permutation Test +
       Mutual Information Screening"
```

Việc "khôi phục Epic 3/4/7" chỉ vì phương pháp đo có giới hạn — **trong khi chưa có bất kỳ bằng chứng tích cực nào cho thấy CÓ signal** — là vi phạm trực tiếp Nguyên tắc #1 (Validate-Before-Build) mà chính bản V5.1 đã đặt ra. "Chưa chứng minh được KHÔNG có" không tương đương "CÓ".

**V5.2 giải quyết bằng cách nâng cấp Epic 0 thay vì bỏ nó — xem Epic 0 v2 bên dưới.**

---

## 1. Tóm Tắt Điều Hành

Dự án Định Số bước vào V5 với mục tiêu chuyển trọng tâm từ System Ops sang **Thuật toán Trading và Hiệu suất Sinh lời**. V5.2 giữ nguyên 4 nguyên tắc thiết kế của V5.1, và bổ sung bài học từ vòng review Epic 0 v1:

> **Khi một phương pháp kiểm định bị chỉ ra là chưa đủ mạnh, phản ứng đúng là nâng cấp phương pháp — không phải hạ tiêu chuẩn kiểm định.**

---

## 2. Nguyên Tắc Thiết Kế V5.2

Giữ nguyên 4 nguyên tắc V5.1, bổ sung nguyên tắc thứ 5:

1. **Validate-Before-Build:** Mọi giả định thống kê phải được kiểm định trước khi Epic phụ thuộc vào nó được triển khai.
2. **Baseline-Before-Target:** Mọi metric cải thiện (%) phải đi kèm baseline đo được.
3. **Weight-by-Evidence:** Trọng số kết hợp tín hiệu dựa trên hiệu suất đã kiểm chứng qua OOS.
4. **Governance-is-Permanent:** Cơ chế duyệt người phân theo rủi ro là vĩnh viễn.
5. **[MỚI] Strengthen-Don't-Skip:** Khi một test/gate bị chứng minh là chưa đủ mạnh, bước tiếp theo bắt buộc là thiết kế test mạnh hơn đo đúng câu hỏi cần trả lời — không được dùng "test cũ chưa đủ mạnh" làm lý do bỏ qua gate.

---

## 3. EPIC 0 v2 — Predictability Validation (Nâng Cấp Từ Marginal → Conditional)

### 3.1 — Vấn Top Với Epic 0 v1

Epic 0 v1 chỉ chạy 2 test **marginal/unconditional**:
- Chi-squared uniformity test (phân phối biên có đều không)
- Ljung-Box autocorrelation (số hôm nay có liên hệ tuyến tính với hôm qua không)

Cả 2 đều **không kiểm tra được** liệu 1 tổ hợp feature cụ thể (gan × freq_7, bazi_energy...) có mang thông tin dự báo hay không. Đây là khoảng trống hợp lý mà bản cập nhật đã chỉ ra.

### 3.2 — Epic 0 v2: Thêm 2 Lớp Kiểm Định Conditional (Code-Ready)

**Lớp 2 — Mutual Information Screening (rẻ, ~30 phút, không cần train model):**

```python
# src/scripts/epic0_mi_screening.py
"""
Đo Mutual Information giữa từng feature ứng viên và target.
Phát hiện conditional dependency mà Chi-squared bỏ sót.
Không cần train model — chỉ cần feature matrix đã build sẵn.
"""
import pandas as pd
import numpy as np
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression


def run_mi_screening(df: pd.DataFrame, target_col: str, feature_cols: list) -> pd.DataFrame:
    """
    Returns: DataFrame [feature, mi_score, mi_score_shuffled_p95]
    Một feature được coi là "candidate signal" nếu mi_score > mi_score_shuffled_p95
    (tức là vượt ngưỡng nhiễu kỳ vọng nếu target hoàn toàn ngẫu nhiên).
    """
    X = df[feature_cols].astype(float).fillna(0)
    y = df[target_col]

    is_binary = y.nunique() <= 2
    mi_func = mutual_info_classif if is_binary else mutual_info_regression

    # MI thật
    real_mi = mi_func(X, y, random_state=42)

    # MI trên target bị xáo trộn — baseline nhiễu kỳ vọng (100 lần)
    shuffled_mi_runs = []
    rng = np.random.RandomState(42)
    for _ in range(100):
        y_shuffled = rng.permutation(y.values)
        shuffled_mi_runs.append(mi_func(X, y_shuffled, random_state=42))
    shuffled_mi_runs = np.array(shuffled_mi_runs)   # shape (100, n_features)
    p95_noise_floor = np.percentile(shuffled_mi_runs, 95, axis=0)

    result = pd.DataFrame({
        "feature": feature_cols,
        "mi_score": real_mi,
        "noise_floor_p95": p95_noise_floor,
        "above_noise_floor": real_mi > p95_noise_floor,
    }).sort_values("mi_score", ascending=False)

    return result


# Acceptance: In ra danh sách feature vượt noise floor
# Nếu 0 features vượt → không có bằng chứng conditional signal ở tầng feature đơn lẻ
# (vẫn cần Lớp 3 vì signal có thể chỉ xuất hiện ở TỔ HỢP feature, không phải từng cái riêng)
```

**Lớp 3 — Permutation Test Với Baseline Model (mạnh nhất, ~20 phút, KHÔNG cần Optuna/CMA-ES/WFO đầy đủ):**

```python
# src/scripts/epic0_permutation_test.py
"""
Câu hỏi cần trả lời: "Model train trên label THẬT có tốt hơn model train
trên label BỊ XÁO TRỘN một cách có ý nghĩa thống kê không?"

Đây là cách duy nhất trả lời ĐÚNG câu hỏi "ML có tìm ra được conditional
pattern không" — thay vì chỉ suy đoán khả năng lý thuyết.
"""
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import average_precision_score
from sklearn.model_selection import TimeSeriesSplit


def run_permutation_test(
    df: pd.DataFrame,
    target_col: str,
    feature_cols: list,
    n_permutations: int = 200,
    n_splits: int = 3,
) -> dict:
    """
    Returns:
        {
            "real_pr_auc": float,
            "shuffled_pr_auc_distribution": list,
            "p_value": float,
            "verdict": "SIGNAL_DETECTED" | "NO_SIGNAL" | "INCONCLUSIVE",
        }
    """
    X = df[feature_cols].astype(float).fillna(0)
    y = df[target_col].astype(int)
    tss = TimeSeriesSplit(n_splits=n_splits)

    def _train_eval(X, y) -> float:
        """Train baseline XGB nhỏ, trả về mean PR-AUC qua các folds."""
        scores = []
        for tr_idx, val_idx in tss.split(X):
            model = xgb.XGBClassifier(
                max_depth=3, n_estimators=100, learning_rate=0.1,
                scale_pos_weight=(y.iloc[tr_idx] == 0).sum() / max((y.iloc[tr_idx] == 1).sum(), 1),
                verbosity=0, random_state=42,
            )
            model.fit(X.iloc[tr_idx], y.iloc[tr_idx])
            preds = model.predict_proba(X.iloc[val_idx])[:, 1]
            scores.append(average_precision_score(y.iloc[val_idx], preds))
        return float(np.mean(scores))

    # Real label performance
    real_pr_auc = _train_eval(X, y)

    # Null distribution: train trên label bị xáo trộn N lần
    rng = np.random.RandomState(42)
    shuffled_scores = []
    for i in range(n_permutations):
        y_shuffled = pd.Series(rng.permutation(y.values), index=y.index)
        shuffled_scores.append(_train_eval(X, y_shuffled))

    shuffled_scores = np.array(shuffled_scores)
    p_value = float((shuffled_scores >= real_pr_auc).mean())

    if p_value < 0.05:
        verdict = "SIGNAL_DETECTED"
    elif p_value < 0.15:
        verdict = "INCONCLUSIVE"     # Đáng thử lại với feature set khác/lớn hơn
    else:
        verdict = "NO_SIGNAL"

    return {
        "real_pr_auc": real_pr_auc,
        "shuffled_pr_auc_mean": float(shuffled_scores.mean()),
        "shuffled_pr_auc_p95": float(np.percentile(shuffled_scores, 95)),
        "p_value": p_value,
        "n_permutations": n_permutations,
        "verdict": verdict,
    }
```

### 3.3 — Ma Trận Quyết Định Epic 0 v2 (Thay Thế Toàn Bộ Logic Cũ)

```
┌─────────────────────────────────────────────────────────────────┐
│  BƯỚC 1: Chi-squared + Ljung-Box (marginal)                     │
│     → Chỉ dùng để phát hiện bias THÔ, KHÔNG dùng để kết luận    │
│       "không có signal" (đã sửa theo góp ý — đúng)               │
│                                                                   │
│  BƯỚC 2: MI Screening (conditional, per-feature)                │
│     → Liệt kê feature vượt noise floor, để tham khảo            │
│                                                                   │
│  BƯỚC 3: Permutation Test (conditional, model-level) ★ QUYẾT ĐỊNH │
│     → p_value < 0.05  → SIGNAL_DETECTED → Mở Epic 3, 4, 7        │
│     → p_value 0.05-0.15 → INCONCLUSIVE → Mở Epic 7 (feature      │
│         engineering) trước để tạo thêm ứng viên feature, test lại │
│         permutation sau khi Epic 7 xong (không mở thẳng Epic 3/4)│
│     → p_value >= 0.15 → NO_SIGNAL → Epic 3, 4 giữ nguyên PAUSED, │
│         Epic 7 (Sentinel/Interaction Feature) vẫn được phép chạy  │
│         vì mục đích của nó là TẠO ỨNG VIÊN feature mới, không    │
│         giả định đã có signal                                    │
└─────────────────────────────────────────────────────────────────┘
```

**Điểm mấu chốt:** Verdict duy nhất, từ MỘT số liệu (`p_value`), ghi vào MỘT chỗ (`epic0_validation_report.json`), mọi phần khác của tài liệu **tham chiếu** về số liệu này thay vì tự diễn giải lại — đây chính là cơ chế ngăn tái diễn mâu thuẫn 4-way đã xảy ra ở bản trước.

### 3.4 — Epic 0 v2 Task List

- [ ] Chạy `epic0_mi_screening.py` trên feature matrix hiện có (không cần models_champion, không cần WFO)
- [ ] Chạy `epic0_permutation_test.py` trên toàn bộ streams đang có label (Match2, Top2 trước — data nhiều nhất)
- [ ] Ghi kết quả vào `epic0_validation_report.json` với schema cố định:
  ```json
  {
    "run_at": "2026-07-02T10:00:00",
    "streams_tested": ["match2", "top2"],
    "results": {
      "match2": {"p_value": 0.23, "verdict": "NO_SIGNAL", "real_pr_auc": 0.011, ...},
      "top2":   {"p_value": 0.07, "verdict": "INCONCLUSIVE", ...}
    },
    "overall_verdict": "NO_SIGNAL | INCONCLUSIVE | SIGNAL_DETECTED",
    "epics_unlocked": ["1", "6", "7", "11"],
    "epics_paused": ["3", "4"],
    "epics_conditional": ["2", "5", "8", "9", "10"]
  }
  ```
- [ ] **Mọi Mục khác trong tài liệu này (Mục 6, Mục 9, Mục 10) đọc trạng thái Epic từ file JSON này — không tự ghi trạng thái riêng.**
- [ ] Song song: Chạy Backtest WFO cơ bản (Task đã có ở Epic 0 v1) để có Baseline Scorecard cho Mục 5 — độc lập với quyết định Signal/No-Signal, vì Baseline vẫn cần thiết để đo Epic 1/6/11 (System Metrics không phụ thuộc "có alpha hay không").

---

## 4. TRẠNG THÁI ROADMAP — NGUỒN SỰ THẬT DUY NHẤT

> **Trạng thái dưới đây phản ánh: Epic 0 v2 CHƯA CHẠY.** Đây là điểm khởi đầu trung thực — không suy đoán kết quả trước khi có `epic0_validation_report.json` thật.

| Epic | Tên | Trạng thái | Điều kiện mở khóa |
|---|---|:---:|---|
| **0** | Predictability Validation v2 | 🔴 **TO RUN — BLOCKING** | — (đây là gate) |
| 1 | Agentic Core (Pydantic Graph) | 🟢 UNLOCKED | Không phụ thuộc Epic 0 — hạ tầng thuần túy |
| 6 | Autonomous Lifecycle + Data Contracts | 🟢 UNLOCKED | Không phụ thuộc Epic 0 |
| 11 | Unified Report Schema (READ_ONLY) | 🟢 UNLOCKED | Không phụ thuộc Epic 0 |
| 7 | Feature Intelligence & Sentinel | 🟢 UNLOCKED (một phần) | Interaction Feature + Anomaly Sentinel không cần Epic 0; **Adaptive Lookback trong CMA-ES Gym (Epic 4) thì cần** |
| 3 | Hierarchical 2-Stage | 🔒 LOCKED | Chờ `epic0_validation_report.json`: `verdict == SIGNAL_DETECTED` cho stream áp dụng |
| 4 | CMA-ES Evolutionary Gym | 🔒 LOCKED | Chờ `epic0_validation_report.json`: `verdict == SIGNAL_DETECTED` |
| 2 | Divergence Scanner | 🔒 LOCKED | Chờ Epic 0 + cần model đã qua validation riêng |
| 5 | Debate Swarm & XAI | 🔒 LOCKED | Chờ Epic 0 + Epic 2 |
| 8 | ClickHouse | 🟡 CONDITIONAL | Không phụ thuộc Epic 0, nhưng chờ benchmark Parquet trước (đã quy định ở V5.1) |
| 9 | Cross-Stream Portfolio | 🔒 LOCKED | Chờ Epic 0 (cần signal ở nhiều stream để portfolio có ý nghĩa) |
| 10 | CIO Strategic Brain | 🔒 LOCKED | Chờ Epic 0 + đủ dữ liệu vận hành từ Epic 1/6/11 |

**Quy tắc cập nhật bảng này:** Sau khi Epic 0 v2 chạy xong, thay `🔴 TO RUN` bằng verdict thật, và tick lại cột Trạng thái cho Epic 3/4/2/5/9/10 dựa **trực tiếp** vào `epics_unlocked`/`epics_paused`/`epics_conditional` trong file JSON — không diễn giải lại bằng lời.

---

## 5. Các Phần Không Đổi So Với V5.1

Toàn bộ nội dung sau giữ nguyên từ V5.1 (đã qua review, không có vấn đề mới phát sinh) — tham chiếu tài liệu gốc `v5-agentic-upgrade-brief-v5.1.md` cho chi tiết đầy đủ:

- Mục 3: Phân tích Hiện trạng vs Tương lai (Kiến trúc hệ thống, Thuật toán AI)
- Mục 4: Đối tượng người dùng
- Mục 5: Mục tiêu & Metrics (giữ nguyên bảng Baseline-Before-Target)
- Nội dung chi tiết từng Epic 1-11 (task list kỹ thuật) — chỉ có **trạng thái khóa/mở** thay đổi theo Mục 4 ở trên, nội dung công việc bên trong mỗi Epic không đổi
- Mục 7: Rủi ro & Mitigation
- Mục 8: Mô hình Tham chiếu Quant

**Riêng Epic 6** bổ sung 1 dòng mới:
- [ ] **[MỚI V5.2]** Data Contracts (Epic 6) phải validate output của `epic0_mi_screening.py` và `epic0_permutation_test.py` trước khi ghi vào `epic0_validation_report.json` — áp dụng chính nguyên tắc Data Contract cho pipeline validation, không chỉ cho scrape data.

---

## 6. Bước Tiếp Theo (Thay Thế Hoàn Toàn Mục 9 Của Bản Trước)

```
BƯỚC 1 (Ngay bây giờ):
  [ ] Chạy epic0_mi_screening.py
  [ ] Chạy epic0_permutation_test.py trên match2, top2 (nhiều data nhất)
  [ ] Sinh epic0_validation_report.json

BƯỚC 2 (Song song với Bước 1, không phụ thuộc):
  [ ] Bắt đầu Epic 1 (Pydantic Graph) — hạ tầng, an toàn để làm ngay
  [ ] Bắt đầu Epic 6 (Data Contracts, Shadow Mode) — an toàn để làm ngay
  [ ] Bắt đầu Epic 11 (Unified Report, kế thừa READ_ONLY_AUDIT_LOG)
  [ ] Bắt đầu Epic 7 phần Interaction Features + Anomaly Sentinel

BƯỚC 3 (Sau khi có epic0_validation_report.json):
  [ ] Cập nhật Mục 4 bảng trạng thái — đọc trực tiếp từ JSON, không diễn giải
  [ ] Nếu SIGNAL_DETECTED: mở khóa Epic 3, 4 → chạy /plan cho 2 Epic này
  [ ] Nếu INCONCLUSIVE: ưu tiên hoàn thiện Epic 7 (tạo thêm feature), test lại
       permutation sau khi có feature mới, KHÔNG mở Epic 3/4 trong lúc chờ
  [ ] Nếu NO_SIGNAL: giữ Epic 3/4/2/5/9/10 khóa, tập trung toàn lực vào
       Epic 1/6/7/11/8 — một hệ thống ops tốt vẫn có giá trị dù không có alpha
       để khai thác thêm

BƯỚC 4: Chạy /architect cho Epic 1 (Pydantic Graph Migration) — có thể làm ngay,
   không cần chờ Bước 3
```

---
*Product Brief V5.2 — Giải quyết mâu thuẫn nội bộ từ bản cập nhật Epic 0 — Hội Đồng Đa Ngành — 2026-07-02*
