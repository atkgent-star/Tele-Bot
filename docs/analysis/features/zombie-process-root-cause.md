# Root Cause Analysis: Zombie Trainer Processes & RAM Explosion
> **Phiên bản:** v1.0 | **Ngày:** 2026-07-03 | **Status:** Pending Fix

---

## 1. BỘ 3 NGUYÊN NHÂN GỐC RỄ

### 🔴 Root Cause #1 — `_enforce_cpu_limit` đã bị vô hiệu hóa hoàn toàn
**File:** `src/dinhso_engine.py` — Dòng 149–152

```python
def _enforce_cpu_limit(process, cpu_limit_pct, stop_evt):
    # Đã chuyển sang dùng Biến môi trường (OMP_NUM_THREADS, n_jobs)...
    # Bỏ cơ chế suspend() cũ...
    pass  # ← HÀM NÀY KHÔNG LÀM GÌ CẢ
```

**Hậu quả:** `cpu_limit_pct: 20` trong `autotrain_config.json` hoàn toàn vô nghĩa.
Biến môi trường `OMP_NUM_THREADS=1` chỉ giới hạn số luồng OpenMP của XGBoost (tránh CPU Thrashing),
nhưng **không giới hạn lượng RAM** mà XGBoost cần để nạp Feature Matrix.

---

### 🔴 Root Cause #2 — Shutdown dùng `terminate()` thay vì `taskkill /F /T`
**File:** `src/dinhso_engine.py` — Dòng 553–561 (lifespan cleanup)

```python
# Khi shutdown:
for p in RUNNING_PROCESSES:
    if p and p.poll() is None:
        p.terminate()  # ← CHỈ GỬI SIGNAL ĐẾN TIẾN TRÌNH GỐC
```

**Vấn Top:** `subprocess.Popen.terminate()` trên Windows chỉ gửi SIGTERM đến tiến trình *gốc* (Python launcher, PID 13388). Tiến trình gốc này nhẹ (~1.5 MB) và có thể tắt nhanh. Tuy nhiên nó đã `fork()` ra tiến trình Con nặng (python3.13.exe, PID 12256) — chứa toàn bộ bộ nhớ XGBoost 7.9 GB — và **không có cơ chế cascade kill**. Tiến trình Con trở thành Zombie (Orphan Process), tiếp tục sống dù Server đã tắt.

**Bằng chứng:** Endpoint `POST /api/pipeline/stop` đã dùng đúng `taskkill /F /T` (dòng 804), nhưng hàm `lifespan` cleanup khi tắt hệ thống lại dùng `p.terminate()` thay vì `taskkill`.

---

### 🔴 Root Cause #3 — `background_train.enabled = true` không có RAM guard
**File:** `autotrain_config.json`

```json
{
  "background_train": {
    "enabled": true,       ← Luôn bật, kể cả khi bạn bật máy lúc 11h trưa
    "cpu_limit_pct": 20,   ← Vô nghĩa (xem RC#1)
    "priority_class": "IDLE"
  }
}
```

`master_dispatcher_job` chạy mỗi phút. Khi vào ban ngày (ngoài khung Full Train 03:02–07:30), nó tự động khởi động luồng Background Train. Không có kiểm tra RAM khả dụng trước khi spawn subprocess.

---

## 2. PHƯƠNG ÁN XỬ LÝ DỨT ĐIỂM (3 patches)

### ✅ PATCH 1 — Sửa Graceful Shutdown (Priority: CRITICAL)

**File:** `src/dinhso_engine.py` | **Dòng:** 553–561

**Thay `p.terminate()` bằng `taskkill /F /T /PID` để cascade kill toàn bộ cây tiến trình con:**

```python
# TRƯỚC (BUG):
for p in RUNNING_PROCESSES:
    if p and p.poll() is None:
        p.terminate()  # Không kill được con cháu

# SAU (FIX):
for p in RUNNING_PROCESSES:
    if p and p.poll() is None:
        try:
            if os.name == 'nt':
                # /F = Force, /T = Tree (kill toàn bộ cây tiến trình con)
                subprocess.run(
                    f"taskkill /F /T /PID {p.pid}",
                    shell=True, capture_output=True, timeout=5
                )
            else:
                import signal
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except Exception as e:
            logger.warning(f"[Shutdown] Kill PID {p.pid} failed: {e}")
RUNNING_PROCESSES.clear()
```

---

### ✅ PATCH 2 — Tắt background_train mặc định (Priority: HIGH)

**File:** `autotrain_config.json`

```json
{
  "background_train": {
    "enabled": false,   ← ĐỔI từ true sang false
    "cpu_limit_pct": 20,
    "priority_class": "IDLE"
  }
}
```

**Lý do:** Background Train ban ngày không mang lại lợi ích đáng kể vì:
- Khung Full Train đêm (03:02–07:30) đã đủ thời gian cho tất cả 20 models.
- Các model Inference dùng Champion Models đã có sẵn, không cần model mới real-time.
- Rủi ro OOM ban ngày ảnh hưởng đến Web UI và luồng dự báo chính.

---

### ✅ PATCH 3 — Thêm RAM Guard trước khi spawn Subprocess (Priority: HIGH)

**File:** `src/dinhso_engine.py` | **Hàm:** `master_dispatcher_job()` (~Dòng 250)

**Thêm kiểm tra RAM khả dụng trước khi spawn tiến trình huấn luyện:**

```python
# Thêm vào đầu block "Khởi động model tiếp theo"
MIN_FREE_RAM_MB = 2048  # Yêu cầu tối thiểu 2GB RAM trống

def _get_free_ram_mb() -> float:
    return psutil.virtual_memory().available / (1024 * 1024)

# Trong master_dispatcher_job(), trước khi gọi subprocess.Popen:
free_ram = _get_free_ram_mb()
if free_ram < MIN_FREE_RAM_MB:
    logger.warning(
        f"[RAM Guard] Huỷ spawn '{model_id}': RAM khả dụng "
        f"chỉ còn {free_ram:.0f}MB < {MIN_FREE_RAM_MB}MB tối thiểu. "
        f"Đợi slot tiếp theo."
    )
    return  # Bỏ qua, không spawn — thử lại phút sau
```

---

## 3. TỔNG KẾT CÁC THAY ĐỔI

| # | File | Loại | Mô tả |
|---|------|------|-------|
| P1 | `src/dinhso_engine.py` | **Code Fix** | Thay `p.terminate()` → `taskkill /F /T` trong lifespan cleanup |
| P2 | `autotrain_config.json` | **Config** | Tắt `background_train.enabled = false` |
| P3 | `src/dinhso_engine.py` | **Code Fix** | Thêm RAM Guard (≥2GB free) trước khi spawn subprocess |

**Thời gian thực hiện ước tính:** ~30 phút
**Rủi ro:** Thấp — không thay đổi logic ML, chỉ sửa vòng đời tiến trình và config.
