# Sprint 37 — M2/M3 3D Signal Upgrade

---

## Metadata

| Field | Value |
|---|---|
| **Sprint** | 37 |
| **Mục tiêu cốt lõi** | Nâng cấp pipeline sinh tín hiệu M2/M3 từ không gian 2D (00-99) lên 3D (000-999) để các model `m2_top3`, `m3_top3`, `m2_match3`, `m3_match3` được train trên dữ liệu thực sự khác biệt |
| **Root Cause** | Engines hiện tại chỉ sinh signal 2D → join vào 3D dataset theo `last2_int` → 10 số 3D cùng đuôi share cùng M2/M3 features → M1/M2/M3 train ra model giống hệt nhau |
| **Tài liệu liên quan** | [vltk-mlops-architecture.md](../stories/vltk-mlops-architecture.md) · [vltk-meta-learner-architecture.md](../architecture/vltk-meta-learner-architecture.md) |
| **Ưu tiên** | High |
| **Ước tính** | 4-5 ngày |

---

## Phạm vi thay đổi (Scope)

### In-Scope ✅
- Nâng cấp 5 Base Engines (M3): NUM, WX, MH, IC, LS → thêm output 3D
- Nâng cấp 3 Time Engines (M2): BZ-Time, QM-Time, MH-Time → thêm output 3D
- Tạo bảng DB mới hoặc thêm cột phân biệt 2D/3D
- Backfill 10 năm lịch sử với 3D signals
- Cập nhật `build_3digit_dataset()` để join theo `number_3d` thay vì `last2_int`
- Xóa cache 3D cũ, retrain m2/m3 top3/match3

### Out-of-Scope ❌
- Không thay đổi logic 2D hiện tại (match2, top2 tiếp tục dùng signal 2D)
- Không thay đổi bảng DB hiện tại (chỉ thêm, không xóa)
- Không sửa engines để thay đổi thuật toán tâm linh/huyền học (chỉ mở rộng output)

---

## Kiến trúc mục tiêu

```
Engines (BZ-Time, QM-Time, MH-Time, NUM, WX, MH, IC, LS)
    → sinh SONG SONG 2D signals (00-99)   → table_user_vltk_signals [hiện tại]
    → sinh SONG SONG 3D signals (000-999) → table_user_vltk_signals_3d [MỚI]

build_dataset() (2D)          → join theo number (00-99)   → train match2, top2
build_3digit_dataset() (3D)   → join theo number_3d (000-999) → train match3, top3
```

---

## Task Breakdown

### Task 37.1 — DB Schema: Thêm bảng 3D (✅ DONE)
**File:** `src/data/database.py`

Tạo 2 bảng mới:
```python
class VLTKSignal3D(Base):
    __tablename__ = "table_vltk_signals_3d"
    id = Column(Integer, primary_key=True)
    date = Column(String(10), index=True)
    engine = Column(String(10), index=True)
    variant = Column(String(15))
    signal_list = Column(String)   # JSON: ["012", "345", "678"]
    hit_count = Column(Integer, default=-1)
    __table_args__ = (UniqueConstraint('date', 'engine', 'variant'),)

class UserVLTKSignal3D(Base):
    __tablename__ = "table_user_vltk_signals_3d"
    id = Column(Integer, primary_key=True)
    user_id_hash = Column(String, index=True)
    date = Column(String(10), index=True)
    region = Column(String(2), index=True)
    engine = Column(String(10), index=True)
    variant = Column(String(15))
    signal_list = Column(String)   # JSON: ["012", "345"]
    hit_count = Column(Integer, default=-1)
    __table_args__ = (UniqueConstraint('user_id_hash','date','region','engine','variant'),)
```

**Acceptance:** `init_db()` tạo được 2 bảng mới, không ảnh hưởng bảng cũ.

---

### Task 37.2 — Nâng cấp Base Engines sinh 3D signals (M3) (✅ DONE)
**Files:** `src/strategy/vltk/meihua_engine.py`, `numerology_engine.py`, `wuxing_engine.py`, `iching_engine.py`, `luoshu_engine.py`

**Logic chung cho mỗi engine:**
- Giữ nguyên output 2D hiện tại (backward compatible)
- Thêm method `generate_signals_3d(seed_5d)` → trả về list số 3 chữ số

**Ví dụ MeihuaEngine:**
```python
@classmethod
def generate_signals_3d(cls, seed_5d: str) -> dict:
    # Dùng lại trigram đã tính
    upper = cls.get_trigram(int(seed_5d[0]) + int(seed_5d[1]))
    lower = cls.get_trigram(int(seed_5d[2]) + int(seed_5d[3]) + int(seed_5d[4]))
    moving = cls.get_moving_line(sum(int(c) for c in seed_5d))
    
    signals_3d = {}
    # Ghép 3 chiều: Upper(1) + Lower(1) + Moving(1) → 3 chữ số
    combo1 = f"{upper}{lower}{moving}"
    combo2 = f"{lower}{upper}{moving}"
    combo3 = f"{moving}{upper}{lower}"
    combo4 = f"{upper}{moving}{lower}"
    for c in [combo1, combo2, combo3, combo4]:
        if len(c) == 3 and c.isdigit():
            signals_3d[c.zfill(3)] = {"s": "Trigram3D"}
    return signals_3d
```

**Acceptance:** Mỗi engine gọi `generate_signals_3d()` trả về dict với key là string 3 chữ số (000-999).

---

### Task 37.3 — Nâng cấp Time Engines sinh 3D signals (M2) (✅ DONE)
**Files:** `src/strategy/vltk/bz_time_engine.py`, `qm_time_engine.py`, `mh_time_engine.py`

**Logic:** Tương tự Task 37.2 — các Time Engines nhận `bazi_data`/`qimen_data`/`date_str` và thêm output 3D bằng cách kết hợp thêm Hào Động hoặc Can/Chi tháng.

**Acceptance:** `BaziTimeEngine.generate_signals_3d(bazi_data)` trả về dict 3D.

---

### Task 37.4 — Backfill 3D signals lịch sử (✅ DONE CODE)
**File:** `src/scripts/backfill_vltk_signals_3d.py` (tạo mới)

Clone `backfill_vltk_signals.py`, sửa:
1. Gọi `generate_signals_3d()` thay vì `generate_signals()`
2. Lưu vào `VLTKSignal3D` / `UserVLTKSignal3D`
3. Tính `hit_count` dựa trên 3 chữ số cuối của Giải ĐB


```python
def parse_draw_results_3d(prizes_dict):
    """Trích xuất mảng số 3 chữ số cuối từ kết quả lottery."""
    actual_3d = []
    for numbers in prizes_dict.values():
        for num in numbers:
            if len(num) >= 3:
                actual_3d.append(num[-3:])
    return actual_3d
```

**Acceptance:** Sau khi chạy xong, `table_vltk_signals_3d` và `table_user_vltk_signals_3d` có dữ liệu 10 năm.

---

### Task 37.5 — Export Parquet 3D (✅ DONE CODE)
**File:** `src/scripts/backfill_vltk_signals_3d.py` (thêm hàm `export_to_parquet_3d()`)

```python
def export_to_parquet_3d():
    # Export table_user_vltk_signals_3d -> docs/data/table_user_vltk_signals.parquet (GPPE 3D)
    # Export table_vltk_signals_3d      -> docs/data/table_vltk_signals.parquet (GPPT 3D)
    # Ghi đè file parquet hiện tại SAU khi backfill 3D thành công
```

> ⚠️ **Quan trọng:** Chỉ ghi đè Parquet sau khi đã verify 3D backfill thành công. Giữ backup Parquet 2D cũ.

**Acceptance:** File `docs/data/table_user_vltk_signals.parquet` chứa signal dạng 3 chữ số.

---

### Task 37.6 — Cập nhật `build_3digit_dataset()` join 3D (✅ DONE CODE)
**File:** `src/strategy/feature_engineer.py`

**Thay đổi tại dòng 635:**
```python
# TRƯỚC (join theo last2 — sai với 3D)
last2_features = base_features.get(date_str, {}).get(last2_int, {})

# SAU (join trực tiếp theo number_3d — đúng)
# base_df 3D sẽ có M2/M3 features theo từng con số 000-999
last2_features = base_features.get(date_str, {}).get(num_str, {})
```

Và cập nhật cách build `base_features` để index theo `number_3d` (string 000-999) thay vì `number` (int 0-99).

**Acceptance:** Khi build 3D dataset, mỗi trong 1000 số nhận đúng bộ M2/M3 features của chính nó, không share với số cùng đuôi.

---

### Task 37.7 — Xóa cache 3D cũ, retrain
**Commands:**
```powershell
# Xóa cache 3D cũ (build khi M2/M3 bị exclude)
Remove-Item "cache\features\3digit_MB_train*" -Force
Remove-Item "cache\features\3digit_MB_inference*" -Force

# Retrain m2/m3 top3/match3
python -m src.strategy.trainers.trainer_top3 --module m2
python -m src.strategy.trainers.trainer_top3 --module m3
python -m src.strategy.trainers.trainer_match3 --module m2
python -m src.strategy.trainers.trainer_match3 --module m3
```

**Acceptance:** Champion m2_top3, m3_top3, m2_match3, m3_match3 có PnL **khác nhau** so với m1 tương ứng.

---

## Acceptance Criteria (Definition of Done)

- [ ] Bảng `table_vltk_signals_3d` và `table_user_vltk_signals_3d` tồn tại trong DB
- [ ] Tất cả 8 engines có `generate_signals_3d()` trả về dict với key 3 chữ số (000-999)
- [ ] `backfill_vltk_signals_3d.py` chạy thành công trên 10 năm lịch sử
- [ ] `build_3digit_dataset()` join M2/M3 theo `number_3d`, không theo `last2_int`
- [ ] PnL của `m2_top3` ≠ `m1_top3` (có sự khác biệt thực sự, chứng minh M2 signal có tác dụng)
- [ ] PnL của `m3_top3` ≠ `m1_top3` (tương tự với M3)
- [ ] Cache 2D (match2, top2) không bị ảnh hưởng
- [ ] `astro_aggregator.py` chạy hàng ngày vẫn cập nhật đủ cả 2D lẫn 3D signals

---

## Rủi ro & Biện pháp

| Rủi ro | Mức độ | Biện pháp |
|---|---|---|
| Engines 3D sinh ít signal (< 5 số/ngày) | Trung bình | Test xem mật độ signal 3D có đủ không trước khi backfill toàn bộ |
| Backfill 10 năm tốn nhiều giờ | Thấp | Chạy overnight, thêm progress log mỗi 1000 records |
| Feature matrix 3D tăng thêm cột M2/M3 → tăng memory | Thấp | M2/M3 vẫn chỉ là boolean sparse, < 50 cột thêm |
| Ghi đè Parquet cũ làm mất 2D pipeline | Cao | Backup Parquet 2D trước khi ghi đè |

---

## Thứ tự thực hiện

```
    → Task 37.1 (DB Schema)
        → Task 37.2 + 37.3 (Engines — có thể song song)
            → Task 37.4 (Backfill 3D — chạy overnight)
                → Task 37.5 (Export Parquet 3D)
                    → Task 37.6 (Cập nhật join logic)
                        → Task 37.7 (Xóa cache + Retrain)
```

---

## Review & Tối ưu (Sau Code Review)

Trong quá trình implement, đã phát hiện và xử lý 3 vấn đề kiến trúc:

1. **Bug Missing M3 Base Signals**: Fix script `backfill_vltk_signals_3d.py` để duyệt qua `draws_lookup_5d` (Miền Bắc) và backfill toàn bộ M3 Base Signals dựa trên Giải ĐB của ngày T-1.
2. **QimenTimeEngine 3D Coverage**: Thay vì dùng 4 yếu tố (sinh ra ~12% tập 3D), chỉ dùng 3 yếu tố cốt lõi là (Môn, Tinh, shadow Môn). Điều này giảm signal coverage xuống còn 2-5% để XGBoost dễ hội tụ weight hơn.
3. **BaziTimeEngine 3D Coverage**: Bỏ qua Địa Chi (Branch), chỉ dùng Thiên Can Ngày và Thiên Can Giờ (Stem). Điều này cắt giảm số tổ hợp từ ~720 số (72% độ phủ) xuống còn ~40-80 số (5-8% độ phủ).

> **Kiến trúc ML:** Agent ML (XGBoost) kết hợp cùng thuật toán Kelly Allocator sẽ quyết định trade top bao nhiêu con số 3D (VD: Top 5), sau khi nhận input từ các Engine Huyền học (với độ phủ đã được nén đặc).
