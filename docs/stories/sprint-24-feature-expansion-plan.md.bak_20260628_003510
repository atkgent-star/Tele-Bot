# Sprint 24: Feature Expansion & Traceability (M1, M2, M3)

**Mục tiêu cốt lõi:** Nâng cấp toàn diện lõi kiến trúc M1, M2, M3 để giải quyết vấn đề đồng nhất dữ liệu 5 User. 
**Nguyên tắc:** Lấy tất cả, không lược bỏ, dữ liệu trung thực, gắn Metadata truy vết nguồn gốc.
**Backup:** `backup_sprint24_before_feature_expansion.zip` (đã tạo).

---

## 1. Bản Chất Sự Thay Đổi (Kiến Trúc)

> **KHÔNG** sinh thêm Module M8 mới. Ta tiến hành **NÂNG CẤP LÕI (Core Upgrade)** cho M1, M2, M3 và Pipeline.
> - **M2:** Cấy thêm 2 Engine con `BZ-Personal` và `QM-Personal` bên cạnh `BZ-Time` và `QM-Time` hiện tại.
> - **M1, M3:** Nâng cấp "cổ họng" để nhả ra Metadata (Lý do chọn số) thay vì mảng số vô tri.

---

## 2. Thay Đổi Cấu Trúc Dữ Liệu

### 2.1. Hybrid Storage (SQLite SSOT + Parquet Export)
- SQLite (`dinhso.db`) **VẪN LÀ** nguồn sự thật duy nhất (Single Source of Truth) cho LIVE Inference.
- Sau mỗi lần Backfill, chạy thêm 1 hàm `export_to_parquet()` dump toàn bộ bảng `table_user_vltk_signals` và `table_vltk_signals` ra file `.parquet` vào thư mục `docs/data/`.
- XGBoost và Backtester sẽ đọc từ Parquet (nhanh gấp 50x).

### 2.2. Ẩn danh (Anonymization)
- Hệ thống đã dùng `user_id_hash` (VD: `071f337bdebd6ee8`). Giữ nguyên.
- **TUYỆT ĐỐI CẤM** dùng tên thật (Kien, Linh, L) trong bất kỳ biến, cột, hoặc báo cáo nào. Chỉ dùng hash hoặc `Avatar_{hash[:6]}`.

### 2.3. Traceability Metadata (Schema Mới cho signal_list)
- **Định dạng cũ (172,680 records hiện tại):** `["01", "10", "34"]` (List[str])
- **Định dạng mới (Records sẽ thêm):** 
```json
{
  "01": {"s": "Thuy", "rel": "BinhHoa"},
  "34": {"s": "Can_Ngay_Moc", "rel": "SinhXuat"},
  "88": {"s": "Chi_Ngay_Moc", "rel": "SinhXuat"}
}
```
- **5 loại Quan Hệ Ngũ Hành (Wuxing Relationship Tag):**

| Tag | Ý nghĩa | VD (User=Thủy, Ngày=Mộc) |
|-----|---------|---------------------------|
| `SinhXuat` | Mình sinh ra Ngày (Thủy sinh Mộc) | Số của Mộc |
| `SinhNhap` | Ngày sinh ra Mình (Mộc sinh Hỏa → nếu User=Hỏa) | Số của Mộc |
| `KhacXuat` | Mình khắc Ngày (Thủy khắc Hỏa → nếu Ngày=Hỏa) | Số của Hỏa |
| `KhacNhap` | Ngày khắc Mình (Thổ khắc Thủy → nếu Ngày=Thổ) | Số của Thổ |
| `BinhHoa` | Cùng hành (Thủy-Thủy) | Số của Thủy |

### 2.4. Backward Compatibility (Tương thích ngược)
- Hàm `build_dataset()` tại dòng 245-248 file `feature_engineer.py` hiện đang dùng: `signals = json.loads(cache.signal_list)` rồi kiểm tra `num_str in signals`.
- Khi `signal_list` là **List** (dữ liệu cũ): `"01" in ["01", "10"]` → True ✅
- Khi `signal_list` là **Dict** (dữ liệu mới): `"01" in {"01": {...}, "10": {...}}` → True ✅ (Python Dict kiểm tra key)
- **KẾT LUẬN: KHÔNG CẦN MIGRATION dữ liệu cũ.** Logic `num_str in signals` tự động tương thích cả 2 format. Chỉ cần đảm bảo agent KHÔNG gọi `signals_str = [str(x).zfill(2) for x in signals]` trên Dict.

---

## 3. Các Hạng Mục Thi Công Chi Tiết

### Phase 1: Tạo mới 2 Engine M2 Cá Nhân Hóa

#### [NEW] `src/strategy/vltk/bz_personal_engine.py`
**Mục đích:** Sinh rổ số (16-24 số) dựa trên Ngũ Hành User + Can Chi Ngày, có gắn Metadata.

**Pseudocode:**
```python
from bz_time_engine import ELEMENT_NUMBERS, STEM_ELEMENTS, BRANCH_ELEMENTS

# Bảng Ngũ Hành tương tác (Sinhkhac relationship)
WUXING_CYCLE = {
    "Mộc": {"SinhXuat": "Hỏa", "SinhNhap": "Thủy", "KhacXuat": "Thổ", "KhacNhap": "Kim"},
    "Hỏa": {"SinhXuat": "Thổ", "SinhNhap": "Mộc", "KhacXuat": "Kim", "KhacNhap": "Thủy"},
    "Thổ": {"SinhXuat": "Kim", "SinhNhap": "Hỏa", "KhacXuat": "Thủy", "KhacNhap": "Mộc"},
    "Kim": {"SinhXuat": "Thủy", "SinhNhap": "Thổ", "KhacXuat": "Mộc", "KhacNhap": "Hỏa"},
    "Thủy": {"SinhXuat": "Mộc", "SinhNhap": "Kim", "KhacXuat": "Hỏa", "KhacNhap": "Thổ"},
}

class BaziPersonalEngine:
    @classmethod
    def generate_signals(cls, bazi_data: dict, user_element: str) -> dict:
        """
        Input: 
          - bazi_data: {"day": "癸卯", "hour": "甲辰"} (Từ regional_astro_cache)
          - user_element: "Thủy" (Từ SimulatedUser.element)
        Output:
          - {"engine": "BZ-Personal", "variant": "DayHour", "signals": {...Traceable Dict...}}
        """
        signals_dict = {}  # Key=số 2 chữ số, Value=metadata dict
        
        # 1. Lấy số của Bản Mệnh User (Luôn luôn có)
        user_numbers = ELEMENT_NUMBERS.get(user_element, [])
        for num in user_numbers:
            signals_dict[num] = {"s": user_element, "rel": "BinhHoa"}
        
        # 2. Parse Can Ngày → Xác định Ngũ Hành Can Ngày
        # (Dùng lại logic parse từ bz_time_engine.py dòng 63-74)
        day_stem_element = _parse_stem_element(bazi_data)
        day_branch_element = _parse_branch_element(bazi_data)
        
        # 3. Gán Tag quan hệ cho số của Can Ngày
        for element in [day_stem_element, day_branch_element]:
            if not element: continue
            relation = _get_relation(user_element, element)  # Tra bảng WUXING_CYCLE
            source_label = f"Can_Ngay_{element}" hoặc f"Chi_Ngay_{element}"
            for num in ELEMENT_NUMBERS.get(element, []):
                if num in signals_dict:
                    # Nếu trùng số (VD: cùng hành), ưu tiên tag có ý nghĩa cao nhất
                    signals_dict[num]["rel"] = relation  # Ghi đè (hoặc append)
                else:
                    signals_dict[num] = {"s": source_label, "rel": relation}
        
        # 4. (Tương tự cho Trụ Giờ nếu cần)
        
        return {
            "engine": "BZ-Personal",
            "variant": "DayHour",
            "signals": signals_dict  # Dict[str, Dict] thay vì List[str]
        }

def _get_relation(user_el: str, target_el: str) -> str:
    """Tra bảng Ngũ Hành xác định quan hệ."""
    if user_el == target_el:
        return "BinhHoa"
    cycle = WUXING_CYCLE.get(user_el, {})
    for rel, el in cycle.items():
        if el == target_el:
            return rel
    return "Unknown"
```

**Lưu ý cho agent:**
- Import `ELEMENT_NUMBERS`, `STEM_ELEMENTS`, `BRANCH_ELEMENTS`, `CHINESE_STEMS`, `CHINESE_BRANCHES` trực tiếp từ `bz_time_engine.py`. **KHÔNG COPY lại các dict này.**
- Hàm `_parse_stem_element()` và `_parse_branch_element()` phải xử lý cả 2 format: Dict `{"stem": "Đinh"}` và String `"丁亥"` (chữ Hán). Tham khảo dòng 63-94 của `bz_time_engine.py`.

#### [NEW] `src/strategy/vltk/qm_personal_engine.py`
**Mục đích:** Sinh rổ số từ Kỳ Môn + Ngũ Hành User.

**Pseudocode:**
```python
from qm_time_engine import QimenTimeEngine

# Bảng ánh xạ Cung Lạc Thư → Ngũ Hành
PALACE_ELEMENTS = {
    "1": "Thủy", "2": "Thổ", "3": "Mộc", "4": "Mộc",
    "5": "Thổ", "6": "Kim", "7": "Kim", "8": "Thổ", "9": "Hỏa"
}

class QimenPersonalEngine:
    @classmethod
    def generate_signals(cls, qimen_data: dict, user_element: str) -> dict:
        """
        Input:
          - qimen_data: {"zhiShiMen": "休门", "zhiFuXing": "天蓬星"} 
          - user_element: "Thủy"
        Output:
          - {"engine": "QM-Personal", "variant": "DoorStar", "signals": {...}}
        """
        # 1. Gọi QimenTimeEngine.generate_signals() để lấy door_num, star_num
        base_result = QimenTimeEngine.generate_signals(qimen_data)
        base_signals = base_result.get("signals", [])
        base_metadata = base_result.get("metadata", {})
        
        signals_dict = {}
        
        # 2. Gán Tag cho các số từ Kỳ Môn (dựa trên Cung Lạc Thư → Ngũ Hành)
        door_num = base_metadata.get("door_num", "")
        star_num = base_metadata.get("star_num", "")
        
        for num in base_signals:
            # Xác định Ngũ Hành của Cung chứa số này
            first_digit = num[0]
            palace_element = PALACE_ELEMENTS.get(first_digit, "Thổ")
            relation = _get_relation(user_element, palace_element)
            signals_dict[num] = {"s": f"QM_{base_metadata.get('door','')}", "rel": relation}
        
        # 3. Bổ sung số của Bản Mệnh User (Giống BZ-Personal)
        user_numbers = ELEMENT_NUMBERS.get(user_element, [])
        for num in user_numbers:
            if num not in signals_dict:
                signals_dict[num] = {"s": user_element, "rel": "BinhHoa"}
        
        return {
            "engine": "QM-Personal",
            "variant": "DoorStar",
            "signals": signals_dict
        }
```

**Lưu ý cho agent:**
- `QimenTimeEngine.generate_signals()` hiện trả về `metadata` có key `"door"` và `"star"` (tên Cửa/Sao bằng tiếng Việt), nhưng KHÔNG có `"door_num"` và `"star_num"` (số Cung). Agent cần sửa nhẹ `qm_time_engine.py` để thêm 2 key này vào metadata hoặc tự parse lại.

---

### Phase 2: Nâng cấp M1 & M3 (Metadata Output)

#### [MODIFY] 5 file Engine M3 (Chỉ sửa hàm `generate_signals` return type)
**Files:** `iching_engine.py`, `luoshu_engine.py`, `wuxing_engine.py`, `meihua_engine.py`, `numerology_engine.py`

**Thay đổi:** Thay vì trả về `signal_list` dạng `List[str]`, trả về `Dict[str, Dict]`.
```python
# CŨ:
return {"signals": ["55", "00", "27"], "engine": "IC", ...}

# MỚI:
return {"signals": {"55": {"s": "Que_Ho"}, "00": {"s": "Thuong_Que"}, "27": {"s": "Ha_Que"}}, ...}
```

**Lưu ý cho agent:**
- Tham khảo code cũ của từng engine để biết `source` label phù hợp.
- Giữ nguyên toàn bộ logic tính toán bên trong. Chỉ thay đổi cách đóng gói kết quả đầu ra.

#### [MODIFY] M1 Thống kê — Không cần sửa file riêng
- M1 (`m1_gan_only`, `m1_freq_only`) được tạo động trong `advanced_isolated_backtest.py` (dòng 31-32). Metadata cho M1 sẽ được bổ sung ở Phase 4 khi nâng cấp Backtester.

---

### Phase 3: Cập nhật Backfill Script

#### [MODIFY] `src/scripts/backfill_vltk_signals.py`

**Thay đổi cụ thể (Pseudocode):**
```python
# THÊM import ở đầu file (dòng 20-22):
from src.strategy.vltk.bz_personal_engine import BaziPersonalEngine
from src.strategy.vltk.qm_personal_engine import QimenPersonalEngine

# TRONG vòng lặp `for user in users:` (dòng 139):
# THÊM đoạn sau (SAU block MH-Time, TRƯỚC dòng 192):

    uid = user.user_id_hash
    user_element = user.element  # "Thủy", "Kim", "Mộc"...
    
    # BZ-Personal (Cá nhân hóa Bát Tự)
    bz_personal_key = (uid, date_str, region, "BZ-Personal", "DayHour")
    if bz_personal_key not in existing_keys:
        bz_p_res = BaziPersonalEngine.generate_signals(bazi_data, user_element)
        sig_dict = bz_p_res.get("signals", {})
        if sig_dict:
            sig_list_keys = sorted(sig_dict.keys())  # Lấy danh sách số (Keys)
            hit_count = sum(actual_2d.count(num) for num in sig_list_keys) if actual_2d else -1
            new_signals.append(UserVLTKSignal(
                user_id_hash=uid,
                date=date_str,
                region=region,
                engine="BZ-Personal",
                variant="DayHour",
                signal_list=json.dumps(sig_dict),  # Lưu DICT, không phải LIST
                hit_count=hit_count
            ))
    
    # QM-Personal (Cá nhân hóa Kỳ Môn)
    qm_personal_key = (uid, date_str, region, "QM-Personal", "DoorStar")
    if qm_personal_key not in existing_keys:
        qm_p_res = QimenPersonalEngine.generate_signals(qimen_data, user_element)
        sig_dict = qm_p_res.get("signals", {})
        if sig_dict:
            sig_list_keys = sorted(sig_dict.keys())
            hit_count = sum(actual_2d.count(num) for num in sig_list_keys) if actual_2d else -1
            new_signals.append(UserVLTKSignal(
                user_id_hash=uid,
                date=date_str,
                region=region,
                engine="QM-Personal",
                variant="DoorStar",
                signal_list=json.dumps(sig_dict),
                hit_count=hit_count
            ))
```

**Lưu ý cho agent:**
- **KHÔNG XÓA** các block BZ-Time, QM-Time, MH-Time hiện tại. Chỉ THÊM block mới bên dưới.
- Cột `engine` trong DB có `Column(String(10))`. Chuỗi `"BZ-Personal"` dài 11 ký tự → **PHẢI SỬA cột `engine` trong `database.py` thành `String(15)`** trước khi chạy Backfill.

---

### Phase 4: Cập nhật Feature Engineer

#### [MODIFY] `src/strategy/feature_engineer.py` — Dòng 238-248

**Thay đổi cụ thể:**
```python
# CŨ (dòng 241-248):
for cache in user_vltk_caches:
    date = cache.date
    if date not in user_vltk_dict:
        user_vltk_dict[date] = {}
    signals = json.loads(cache.signal_list) if cache.signal_list else []
    signals_str = [str(x).zfill(2) for x in signals]
    user_vltk_dict[date][f"m2_{cache.user_id_hash}_{cache.engine}"] = signals_str

# MỚI (Backward Compatible):
for cache in user_vltk_caches:
    date = cache.date
    if date not in user_vltk_dict:
        user_vltk_dict[date] = {}
    raw = json.loads(cache.signal_list) if cache.signal_list else []
    # Backward Compatible: Nếu là List (cũ) → giữ nguyên. Nếu là Dict (mới) → lấy keys.
    if isinstance(raw, dict):
        signals_str = sorted(raw.keys())
    else:
        signals_str = [str(x).zfill(2) for x in raw]
    user_vltk_dict[date][f"m2_{cache.user_id_hash}_{cache.engine}"] = signals_str
```

**Giải thích:** Logic `num_str in signals_str` ở dòng 445 sẽ hoạt động bình thường vì `signals_str` luôn là `List[str]` bất kể format cũ hay mới.

#### [MODIFY] Logic tương tự cho M3 — Dòng 250-259
Áp dụng cùng pattern `isinstance(raw, dict)` check cho `vltk_dict`.

---

### Phase 5: Parquet Export

#### [NEW] Thêm hàm `export_to_parquet()` vào cuối `backfill_vltk_signals.py`
```python
def export_to_parquet():
    """Dump toàn bộ Signals từ SQLite ra Parquet cho ML."""
    import pandas as pd
    db = SessionLocal()
    
    # M2 Signals
    m2_records = db.query(UserVLTKSignal).all()
    m2_data = [{
        "user_id_hash": r.user_id_hash,
        "date": r.date,
        "region": r.region,
        "engine": r.engine,
        "variant": r.variant,
        "signal_list": r.signal_list,
        "hit_count": r.hit_count
    } for r in m2_records]
    pd.DataFrame(m2_data).to_parquet("docs/data/m2_signals.parquet", index=False)
    
    # M3 Signals (tương tự)
    m3_records = db.query(VLTKSignal).all()
    m3_data = [...]
    pd.DataFrame(m3_data).to_parquet("docs/data/m3_signals.parquet", index=False)
    
    db.close()
    logger.info("✅ Đã export Parquet thành công.")
```

---

### Phase 6: Sửa Schema DB

#### [MODIFY] `src/data/database.py` — Dòng 180
```python
# CŨ:
engine = Column(String(10), index=True)

# MỚI:
engine = Column(String(15), index=True)
```
Áp dụng cho cả `UserVLTKSignal` (dòng 180) và `VLTKSignal` (dòng 158).

---

## 4. Feature Schema (Các cột XGBoost sẽ nhận được)

Sau khi hoàn thành, Feature Matrix của XGBoost sẽ có các cột MỚI sau (bên cạnh các cột cũ vẫn giữ nguyên):

| Cột mới | Kiểu | Mô tả |
|---------|------|-------|
| `m2_{hash}_BZ-Personal` | 0/1 | Số này có trong rổ cá nhân hóa Bát Tự của User không? |
| `m2_{hash}_QM-Personal` | 0/1 | Số này có trong rổ cá nhân hóa Kỳ Môn của User không? |

**Giai đoạn 2 (Sau khi có dữ liệu chạy):** Bổ sung thêm các cột tổng hợp:
- `m2_{hash}_personal_sinh_count` (int): Tổng số con số thuộc nhóm Sinh Trợ/Sinh Nhập.
- `m2_{hash}_personal_khac_count` (int): Tổng số con số thuộc nhóm Khắc Xuất/Khắc Nhập.
- `m2_{hash}_personal_hit_rate_3d` (float): Tần suất trúng giải của rổ cá nhân trong 3 ngày qua.

---

## 5. Verification Plan

### Automated Tests
1. Chạy `python src/scripts/backfill_vltk_signals.py` — Kiểm tra không lỗi.
2. Query DB kiểm tra:
   ```sql
   SELECT user_id_hash, engine, signal_list 
   FROM table_user_vltk_signals 
   WHERE engine = 'BZ-Personal' 
   LIMIT 5;
   ```
   → 5 dòng phải có `signal_list` dạng Dict JSON, và các User khác nhau phải có Keys khác nhau.
3. Chạy `python src/scripts/advanced_isolated_backtest.py` — PnL của `m2_{hash}_BZ-Personal` phải **KHÁC NHAU** giữa các User.

### Manual Verification
- So sánh cột `m2_071f33_BZ-Personal` vs `m2_134a4c_BZ-Personal` trên cùng 1 ngày. Nếu giá trị khác nhau → **THÀNH CÔNG**.

---

## 6. Rollback Plan
- Nếu có bất kỳ lỗi nào sau khi Backfill:
  1. Xóa các records mới: `DELETE FROM table_user_vltk_signals WHERE engine IN ('BZ-Personal', 'QM-Personal');`
  2. Revert code: Giải nén `backup_sprint24_before_feature_expansion.zip` ghi đè thư mục `src/`.
  3. Khôi phục DB nếu cần: Copy `dinhso.db` từ file backup.

---

## 7. Thứ Tự Thực Thi Bắt Buộc

| Bước | Hành động | Ước tính |
|------|----------|----------|
| 1 | Sửa `database.py` (Column String(15)) | 1 phút |
| 2 | Tạo `bz_personal_engine.py` | 10 phút |
| 3 | Tạo `qm_personal_engine.py` | 10 phút |
| 4 | Sửa `backfill_vltk_signals.py` (Thêm block BZ/QM-Personal) | 5 phút |
| 5 | Sửa `feature_engineer.py` (Backward Compatible isinstance check) | 3 phút |
| 6 | Chạy Backfill offline | 1-2 phút |
| 7 | Chạy Backtest kiểm tra PnL phân kỳ | 30 giây |
| 8 | Export Parquet | 1 phút |

---

## 8. Giai đoạn 2: Feature Engineering & Parquet Migration
Chi tiết kế hoạch nâng cấp các Feature nâng cao (Khung 3 ngày bằng Lagged Features, đếm Sinh/Khắc, bóc tách Tử Vi) và di chuyển dữ liệu sang mô hình Hybrid (Parquet) được định nghĩa tại file con:
👉 [Sprint 24 - Phase 2: Feature Engineering](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint-24-phase2-feature-engineering-plan.md)
