# Sprint: A_Allocator Hotfix + Leaderboard/Hub Bugfix — Council Review v1.1
**ABI Council Deep Review — 2026-09-13**

---

## Tóm tắt đánh giá bản gốc

Root Cause Summary rất tốt — bảng "Tuyên bố trong docs vs Thực tế trong code" đúng kỷ luật đã thiết lập xuyên suốt các review trước (không tin comment/docs, verify code thật). 4 fix ở Phase 0 (NumpyEncoder, fallthrough, self-loop, zfill) đều đúng hướng và cần thiết để dừng chảy máu ngay lập tức.

Council phát hiện **3 CRITICAL** — quan trọng nhất là: sau khi toàn bộ sprint này hoàn thành, **A_Allocator vẫn sẽ chạy trên Policy mặc định, không phải Gene đã train thật**, vì không có task nào thực sự kích hoạt lại training và xác nhận Gene pass Two-Tier Gate. Các fix trong sprint làm hệ thống *trung thực hơn* về việc đang chạy fallback (log rõ ràng thay vì âm thầm), nhưng không giải quyết *tại sao* nó phải chạy fallback.

---

## I. 🔴 3 Phát Hiện CRITICAL

### CRITICAL-1: GENE-1 (`two_tier_passed=False` → `champion_gene={}`) chỉ được LOG cảnh báo, không được FIX — sau sprint này A_Allocator vẫn chạy Default Policy

Task 1b thêm log warning khi Gene chưa pass Two-Tier Soft-Gate — đúng, cần thiết cho minh bạch. Nhưng **không có task nào trong toàn bộ 4 Phase** thực sự:
1. Kích hoạt lại `trainer_a_allocator.py` để train Gene mới (sau khi Task 1a đã sửa NaN features).
2. Xác nhận Gene mới **thực sự pass** `verify_two_tier_soft_gate()` (đã spec ở review Match2/Allocator v1.4 §3).

Nghĩa là: sau khi merge toàn bộ sprint, cache sẽ được ghi đúng (Task 0a), DB không còn fallthrough (Task 0b), self-loop bị chặn (Task 0c) — nhưng A_Allocator **vẫn đang chạy Policy mặc định** (`divergence_gate=0.35, threshold_pct=77` hardcode), chỉ khác là giờ có log rõ ràng về việc đó. DoD hiện tại không có mục nào xác nhận "đã train lại và có Gene thật pass gate" — sprint này dừng lại ở "trung thực về việc đang chạy giả", chưa đạt tới "chạy thật".

**Fix — thêm Phase 1.5 và DoD tương ứng**:
```powershell
# Sau Task 1a (đã sửa NaN), BẮT BUỘC chạy lại training:
python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --loops 100

# Xác nhận Gene mới pass Two-Tier Gate trước khi coi sprint hoàn thành:
python -c "
import json
data = json.load(open('models_champion/MB_a_allocator_v2_threshold.json'))
assert data.get('two_tier_passed') == True, \
    'CRITICAL: Sau retrain, Gene vẫn chưa pass Two-Tier Gate — A_Allocator vẫn chạy Default Policy'
print('✅ Gene mới đã pass Two-Tier Gate')
"
```
Nếu retrain vẫn không pass được gate (có thể do vấn đề sâu hơn — dữ liệu, hyperparameter space, hoặc chính DSR/Survival Gate quá chặt), đó là phát hiện quan trọng cần điều tra riêng, không thể để sprint "đóng" trong khi A_Allocator vẫn chạy default policy vô thời hạn mà không ai theo dõi tiến độ khắc phục.

### CRITICAL-2: Task 1a xoá cột M8 khỏi Feature Set — cần vô hiệu hoá Champion cũ để tránh Train-Serve Skew tái diễn

Việc xoá `m8_*` khỏi `get_features()` thay đổi schema feature của model. Nếu có bất kỳ Champion nào (kể cả bản đang default/chưa pass gate) được train với schema CŨ (bao gồm cột M8 toàn NaN→0), model đó **không còn khớp** với pipeline feature-building MỚI (đã xoá cột) — đây chính xác là **Train-Serve Skew** mà Sprint 55 (Task 55.14) đã dồn công sửa cho luồng khác. Sprint này không có bước nào invalidate/quarantine Champion cũ trước khi cho phép training mới ghi đè.

**Fix**: thêm bước dọn dẹp trước khi retrain:
```python
# Trước khi chạy lại trainer, di dời model cũ (schema cũ) ra khỏi đường dẫn active
import shutil, os
old_path = "models_champion/MB_a_allocator_v2_threshold.json"
if os.path.exists(old_path):
    shutil.move(old_path, f"models_champion_archive/MB_a_allocator_v2_threshold_pre_task1a_{datetime.now():%Y%m%d}.json")
    logger.warning("[Task 1a] Đã archive Champion cũ (schema có M8 NaN) trước khi retrain với schema mới")
```

### CRITICAL-3: Status mới `"WAITING"` (Task 0b) chưa được loại trừ khỏi filter SQL của `replay_audit_from_db()` (Sprint 55) — có thể làm nhiễu 8 chỉ số tài chính

Sprint 55 (Task 55.10a, F-A) định nghĩa:
```sql
WHERE s.model_name = ? AND s.draw_date >= ? AND s.status != 'NO_TRADE'
```
Task 0b của sprint này thêm 1 status mới — `"WAITING"` — cho các ngày cache invalid/missing (`predicted_numbers=[], confidence_score=0.0`). Filter cũ **không loại trừ `"WAITING"`**, chỉ loại `"NO_TRADE"`. Nếu `replay_audit_from_db()` chạy sau khi Sprint này merge, các ngày `WAITING` (không có lệnh thật, PnL=0 giả) sẽ bị tính vào 8 chỉ số tài chính như thể là 1 ngày giao dịch thật với kết quả 0đ — làm sai lệch WinRate/PnL trung bình/MaxDD.

**Fix**: cập nhật filter dùng chung (đã đề xuất `src/mlops/signal_replay.py` ở review Sprint 55 v3.4):
```sql
WHERE s.model_name = ? AND s.draw_date >= ?
  AND s.status NOT IN ('NO_TRADE', 'WAITING')
  AND r.actual_numbers IS NOT NULL
```
Đây cũng là dịp tốt để xác nhận `get_daily_pnl_series()` (module dùng chung đã đề xuất) áp dụng đúng danh sách status cần loại trừ ở MỘT nơi duy nhất, không rải rác từng nơi tự liệt kê status string.

---

## II. 🟡 3 Phát Hiện HIGH

### HIGH-1: `_NumpyEncoder` thiếu xử lý `np.bool_` — cùng lớp lỗi có thể tái phát với field boolean

```python
class _NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer): return int(obj)
        if isinstance(obj, np.floating): return float(obj)
        if isinstance(obj, np.ndarray): return obj.tolist()
        return super().default(obj)
```
`np.bool_` **không** kế thừa từ `np.integer` hay `np.floating` (là subtype riêng của `np.generic`) — nếu `export_payload` có bất kỳ field boolean tính từ so sánh numpy (`arr > 0`, rất phổ biến trong code tính toán), encoder này vẫn crash y hệt bug gốc.

**Fix** — dùng catch-all thay vì liệt kê từng kiểu, tránh phải nhớ update danh sách mỗi khi numpy thêm kiểu mới:
```python
class _NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if hasattr(obj, "item"):  # bắt mọi numpy scalar: int, float, bool_, ...
            return obj.item()
        return super().default(obj)
```

### HIGH-2: `try/except` bọc quanh `json.dump` gốc vẫn còn "nuốt lỗi im lặng" — chính cơ chế này đã che giấu bug suốt thời gian A_Allocator chạy fallback

Root cause ghi rõ: "TypeError → bị catch im lặng → file không được ghi." Fix đề xuất chỉ thêm `_NumpyEncoder`, nhưng nếu still có `try/except: pass` (hoặc chỉ `print` dễ bị bỏ lỡ trong log) bao quanh `json.dump`, một lỗi serialization KHÁC trong tương lai (datetime object, custom class, circular reference...) sẽ tiếp tục bị nuốt âm thầm y hệt lần này — và A_Allocator có thể lại chạy fallback hàng tuần trước khi ai đó phát hiện.

**Fix** — không nuốt exception silent, luôn alert khi ghi cache thất bại:
```python
try:
    with open("cache/a_allocator_latest.json", "w", encoding="utf-8") as f:
        json.dump(export_payload, f, indent=2, ensure_ascii=False, cls=_NumpyEncoder)
except Exception as e:
    logger.error(f"[A_ALLOCATOR] KHÔNG THỂ ghi cache: {e}", exc_info=True)
    try:
        from src.notifications.telegram_notifier import send_telegram_alert
        send_telegram_alert(f"🔴 [A_ALLOCATOR] Cache write FAILED: {e} — đang chạy fallback!")
    except Exception:
        pass
    raise  # không nuốt — để lỗi này KHÔNG lặp lại âm thầm như lần trước
```

### HIGH-3: Task 0c chỉ lọc bỏ triệu chứng (self-loop), chưa xác định vì sao `a_allocator` lọt vào `proba_dict` làm input cho chính nó — nên audit thêm các meta-model khác (M8 Consensus)

Việc filter `if m_name == "a_allocator": continue` là lớp phòng thủ đúng và cần thiết ngay lập tức. Nhưng plan chưa giải thích **`proba_dict` lấy key "a_allocator" từ đâu** — nếu đây là do `proba_dict` không được khởi tạo mới hoàn toàn giữa các lần chạy (state rò rỉ giữa các cycle), thì M8 Consensus (một meta-model khác, đã spec ở Sprint 55 Phase 10 Caruana Stacking) có thể dính đúng lớp bug tương tự mà chưa ai phát hiện, vì nó cũng là model tiêu thụ output của các model khác.

**Khuyến nghị**: thêm 1 task nhỏ audit toàn bộ nơi `proba_dict` được xây dựng/merge, xác nhận không có meta-model nào (hiện tại hoặc tương lai) vô tình đọc lại chính output của nó:
```python
META_MODELS = {"a_allocator", "m8_consensus"}  # mọi model tiêu thụ output của model khác

model_preds = {
    m_name: p_map for m_name, p_map in proba_dict.items()
    if m_name not in META_MODELS and isinstance(p_map, dict)
}
```

---

## III. 🟢 3 Phát Hiện MEDIUM

### MEDIUM-1: Task 0b chỉ xử lý case "chưa có signal hôm nay" — không sửa signal SAI đã lỡ ghi trong cùng ngày nếu inference chạy lại

```python
if not existing:
    db.add(ModelSignal(..., status="WAITING", ...))
```
Nếu `existing` đã có (ví dụ từ 1 lần chạy trước đó trong ngày, trước khi apply fix này, đã lỡ ghi `["00", "01"]`), code hiện tại **bỏ qua**, không sửa lại thành WAITING. Nên thêm nhánh update khi phát hiện `existing.predicted_numbers` là dấu hiệu của bug cũ:
```python
elif existing and json.loads(existing.predicted_numbers or "[]") == ["00", "01"]:
    existing.status = "WAITING"
    existing.predicted_numbers = json.dumps([])
    logger.warning(f"[A_ALLOCATOR] Đã sửa lại signal SAI (00/01) của {infer_date} thành WAITING")
```

### MEDIUM-2: Task 1b hardcode giá trị default trong log message — có thể trôi dạt khỏi giá trị thật trong code theo thời gian

```python
"Đang dùng Policy MẶC ĐỊNH (divergence_gate=0.35, threshold_pct=77)."
```
Đây là chuỗi string cố định, tách rời khỏi nơi thực sự định nghĩa default policy — nếu sau này ai đó đổi giá trị default trong code mà quên sửa log message, log sẽ nói sai. Trớ trêu vì chính sprint này được sinh ra từ việc "tài liệu nói 1 đằng, code làm 1 nẻo."

**Fix**:
```python
default_policy = get_default_allocator_policy()  # 1 nguồn duy nhất, log đọc từ đây
logger.warning(f"...Đang dùng Policy MẶC ĐỊNH ({default_policy})...")
```

### MEDIUM-3: Task 2a (bỏ `*1000`) thiếu giá trị kỳ vọng cụ thể để verify — DoD hiện tại là "xoá phép nhân", không phải "kết quả đúng"

Nên thêm ví dụ cụ thể trước/sau vào DoD để việc verify không chỉ là "code trông đúng":
```
DoD cụ thể: với 1 Champion mẫu có max_dd audit = 1,500,000 VNĐ,
holdout_results.json phải hiển thị đúng 1,500,000 (không phải 1,500,000,000).
```

---

## IV. Bảng Tổng Hợp Phát Hiện

| # | Phát hiện | Mức độ | Task |
|---|---|---|---|
| C1 | GENE-1 chỉ được log, chưa được fix — A_Allocator vẫn chạy Default Policy sau sprint | 🔴 CRITICAL | 1b |
| C2 | Xoá M8 feature (Task 1a) cần invalidate Champion cũ, tránh Train-Serve Skew | 🔴 CRITICAL | 1a |
| C3 | Status "WAITING" mới chưa loại trừ khỏi filter SQL của replay_audit_from_db (Sprint 55) | 🔴 CRITICAL | 0b |
| H1 | `_NumpyEncoder` thiếu `np.bool_` — cùng lớp lỗi có thể tái phát | 🟡 HIGH | 0a |
| H2 | try/except quanh json.dump vẫn có thể nuốt lỗi khác trong tương lai | 🟡 HIGH | 0a |
| H3 | Chưa rõ vì sao a_allocator tự lọt vào input của chính nó — nên audit M8 Consensus tương tự | 🟡 HIGH | 0c |
| M1 | Task 0b không sửa signal sai đã lỡ ghi cùng ngày trước khi fix | 🟢 MEDIUM | 0b |
| M2 | Default policy hardcode trong log message, tách rời code thật | 🟢 MEDIUM | 1b |
| M3 | Task 2a thiếu giá trị kỳ vọng cụ thể để verify | 🟢 MEDIUM | 2a |

---

## V. Thứ Tự Thực Hiện Đã Sửa

```
Phase 0 (~30 phút) — giữ nguyên thứ tự gốc, bổ sung:
  [0a] NumpyEncoder — dùng hasattr(obj,"item") catch-all (H1), không nuốt exception silent (H2)
  [0b] Fallthrough fix — filter status NOT IN ('NO_TRADE','WAITING') cho mọi nơi đọc lại signal (C3),
       thêm nhánh sửa signal sai đã lỡ ghi cùng ngày (M1)
  [0c] Self-loop fix — dùng META_MODELS set thay vì check riêng "a_allocator" (H3)
  [0d] zfill fix — giữ nguyên

Phase 1 (~20 phút) — mở rộng:
  [1a] Xoá M8 NaN features + ARCHIVE Champion cũ trước khi cho phép training mới ghi đè (C2)
  [1b] Log warning — đọc default policy từ 1 nguồn, không hardcode string (M2)

Phase 1.5 (MỚI, bắt buộc trước khi coi sprint hoàn thành):
  [1.5a] Chạy lại trainer_a_allocator.py với feature set đã sửa
  [1.5b] Xác nhận Gene mới two_tier_passed == True (C1) — nếu vẫn fail, escalate thành vấn đề riêng,
         không đóng sprint trong khi A_Allocator vẫn chạy default vô thời hạn

Phase 2 (~45 phút) — giữ nguyên, bổ sung:
  [2a] Capital scale fix — thêm giá trị kỳ vọng cụ thể vào DoD (M3)

Phase 3 (~15 phút) — giữ nguyên, bổ sung:
  [3a] Sau khi Phase 1.5 xong, verify Leaderboard hiển thị Gene THẬT, không phải default
```

---

## VI. Verification Plan Bổ Sung

```powershell
# Test C1: Gene phải pass Two-Tier Gate sau retrain — không được đóng sprint nếu vẫn False
$env:PYTHONPATH="."; python -c "
import json
data = json.load(open('models_champion/MB_a_allocator_v2_threshold.json'))
assert data.get('two_tier_passed') == True, 'CRITICAL: A_Allocator vẫn chạy Default Policy sau sprint'
print('✅ C1 PASS: Gene thật đã pass Two-Tier Gate')
"

# Test C3: WAITING status không được tính vào 8 chỉ số tài chính
$env:PYTHONPATH="."; python -c "
import inspect
from src.scripts.audit_champion_gene import replay_audit_from_db
src = inspect.getsource(replay_audit_from_db)
assert \"'WAITING'\" in src, 'C3: replay_audit_from_db chưa loại trừ status WAITING mới'
print('✅ C3 PASS')
"

# Test H1: NumpyEncoder xử lý được np.bool_
$env:PYTHONPATH="."; python -c "
import json, numpy as np
from src.strategy.a_allocator import _NumpyEncoder
payload = {'flag': np.bool_(True), 'val': np.float32(1.5)}
result = json.dumps(payload, cls=_NumpyEncoder)
print(f'✅ H1 PASS: {result}')
"

# Test H3: Không meta-model nào tự đọc lại output của chính nó
$env:PYTHONPATH="."; python -c "
import inspect
from src.pipeline.model_inference import META_MODELS
assert 'a_allocator' in META_MODELS and 'm8_consensus' in META_MODELS, \
    'H3: META_MODELS phải bao gồm mọi model tiêu thụ output của model khác'
print('✅ H3 PASS')
"
```

---

## VII. Next Steps

1. **CRITICAL-1 là ưu tiên tuyệt đối** — sprint này dễ bị coi là "xong" khi merge hết Phase 0-2, nhưng nếu không thêm Phase 1.5 và chạy retrain thật, A_Allocator sẽ tiếp tục chạy Default Policy vô thời hạn, chỉ khác là giờ minh bạch hơn về việc đó. Ghi rõ trong DoD: "sprint chưa hoàn thành cho tới khi có Gene thật pass Two-Tier Gate."
2. Archive Champion cũ (C2) trước khi retrain — không để model schema cũ tồn tại song song gây nhầm lẫn debug sau này.
3. Cập nhật filter status ở `replay_audit_from_db()` ngay khi merge Task 0b (C3) — nếu 2 PR này merge không cùng lúc, sẽ có một khoảng thời gian dữ liệu WAITING bị tính sai vào audit.
4. Sau khi sprint hoàn thành đúng nghĩa (Gene thật pass gate), cập nhật lại 2 tài liệu đã liệt kê ở "Gap: Tài Liệu vs Code" — bao gồm cả việc SOP nói "Bắt buộc có Champion models trước khi train" nhưng thực tế đã chứng minh điều này không được enforce ở đâu cả.
