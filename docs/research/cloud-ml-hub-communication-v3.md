# Cloud ML Hub — Thiết Kế Cơ Chế Giao Tiếp (v3.0 — Expert Council Reviewed, Round 2)

> **Metadata**
> - **Mục tiêu**: Định nghĩa rõ 5 kênh giao tiếp giữa `cloud-ml-hub` và các client projects
> - **Ngày**: 2026-07-12 (v3.0 — sau 2 vòng review hội đồng chuyên gia, gồm 4 điểm bổ sung từ người dùng)
> - **Liên quan**: [cloud-gpu-hybrid-train-plan.md](cloud-gpu-hybrid-train-plan.md)
> - **Trạng thái**: Ready for implementation (Phase 1 MVP)

---

## 0. Kết Luận Hội Đồng Chuyên Gia (Expert Council Review)

Hội đồng gồm 4 vai trò: **Data Engineer**, **MLOps/Infra Engineer**, **SRE/Reliability**, **Security Engineer**. Bản thiết kế gốc đã rất chi tiết và đúng hướng (5 kênh rõ ràng, contract-based, có schema validation, auto-promotion guard). Qua 2 vòng review (vòng 1 của hội đồng + vòng 2 từ 4 điểm blind-spot người dùng bổ sung), tổng cộng **10 gap** đã được vá trực tiếp vào các mục bên dưới (đánh dấu 🔧 **[FIX]**):

**Vòng 1 — Hội đồng:**

| # | Gap | Mức độ | Vị trí sửa |
|:--|:---|:---|:---|
| G1 | Supabase free tier **tự pause sau 7 ngày** không hoạt động, cần bấm resume thủ công → job đêm tự động fail nếu nghỉ train >7 ngày | 🔴 Cao | Kênh 3A |
| G2 | Kaggle native "Schedule notebook" chỉ hỗ trợ **CPU**, không GPU — phải tự trigger qua API/cron ngoài | 🟡 Trung bình | Kênh 1 |
| G3 | Kaggle Notebook giới hạn phiên **~12 giờ**; 500 trials WFO có thể bị kill giữa chừng | 🔴 Cao | Kênh 3A, 5A |
| G4 | Thiếu **quota pre-flight check** trước khi submit job | 🟡 Trung bình | Kênh 5A |
| G5 | Thiếu **Circuit Breaker + DLQ** cho job dispatch (convention đã dùng ở DestinyQuant/Vận Lý nhưng chưa áp dụng ở Hub) | 🔴 Cao | Kênh 5 (mới) |
| G6 | Chưa nêu rõ Notebook phải bật **"Internet: On"**, và rủi ro bảo mật khi bật Internet cùng token | 🟡 Trung bình | Kênh 1, Bảo mật |

**Vòng 2 — Bổ sung từ người dùng (đã kiểm chứng, đều hợp lệ):**

| # | Gap | Mức độ | Vị trí sửa |
|:--|:---|:---|:---|
| G7 | **Xung đột OS**: `requirements.txt` Windows-local có thể chứa package compiled riêng cho Win (`pywin32`, wheels win_amd64) → Kaggle (Linux) `pip install` crash ngay bước setup | 🔴 Cao | Kênh 1 |
| G8 | **Race condition Kaggle Dataset**: `kaggle datasets version` cần 1-5 phút xử lý (status "processing"/"queued") trước khi mount được — push Kernel ngay sau khi push Dataset có thể khiến Notebook boot với data cũ | 🔴 Cao | Kênh 2 |
| G9 | **Connection exhaustion trên Neon**: Optuna đa luồng (nhiều Notebook × `n_jobs`) mở nhiều connection trực tiếp tới Postgres có thể vượt giới hạn `max_connections` (chỉ ~97 usable ở compute 0.25 CU) | 🟡 Trung bình | Kênh 3A |
| G10 | **Google Drive over-engineered**: dùng Drive Service Account làm trung gian cho Model Artifacts là dư thừa — Kaggle có sẵn Kernel Output API (`kaggle kernels output`), tải trực tiếp không cần thêm credentials | 🟢 Đơn giản hoá | Kênh 4 (viết lại) |

Các phần dưới đây là **bản gốc + toàn bộ fix**. Phần fix được đánh dấu rõ để dễ review.

---

## Tổng Quan — 5 Kênh Giao Tiếp

```
CLIENT (Dinh So / Auto-Factory)          CLOUD-ML-HUB          CLOUD EXECUTOR (Kaggle/Colab)
         │                                    │                          │
         │──── [1] CODE ──────────────────────▶│──── git clone / pip ────▶│
         │                                    │                          │
         │──── [2] DATA ──────────────────────▶│──── Kaggle Dataset ─────▶│
         │                                    │                          │
         │◀─── [3] MEMORY/STATE ─────────────▶│◀─── Optuna PostgreSQL ──▶│
         │                                    │                          │
         │◀─── [4] MODEL ARTIFACTS ───────────│◀─── Kaggle Kernel Output ┤
         │                                    │                          │
         │──── [5] CONTROL/SIGNAL ────────────▶│                          │
         │◀─── (webhook / polling) ────────────│                          │
```

---

## Kênh 1: CODE — Chia Sẻ Mã Nguồn Trainer

### Vấn Top cần giải quyết
Kaggle/Colab cần chạy đúng **cùng một Trainer code** như trên máy local. Làm sao đồng bộ?

### Các lựa chọn

| Phương án | Mô tả | Ưu | Nhược |
|:---|:---|:---|:---|
| **A. Git Clone** | Notebook clone repo từ GitHub private | Luôn mới nhất, dễ quản lý | Cần GitHub token, lộ code nếu public |
| **B. Kaggle Dataset (zip)** | Đóng gói code → upload lên Kaggle Dataset riêng tư | Không cần GitHub | Phải re-upload mỗi lần sửa code |
| **C. Pip Package (khuyến nghị)** | Đóng gói Trainers thành `pip install dinh-so-trainers` | Versioned, clean | Phức tạp hơn ban đầu |
| **D. Inline trong Notebook** | Copy-paste code thẳng vào Notebook | Đơn giản nhất | Khó maintain, dễ lệch version |

### ✅ Quyết định Top xuất: **Phương án A (Git Clone) cho Phase 1, chuyển B khi stable**

> [!WARNING]
> 🔧 **[FIX v2 — G2 + G6]**
> - Kaggle chỉ hỗ trợ **native "Schedule notebook"** cho notebook **CPU-only** (không GPU/TPU). Vì cần GPU, Hub **phải tự trigger** bằng `kaggle kernels push` qua API/cron chạy trên máy local (SER8), **không dùng** tính năng Schedule có sẵn của Kaggle.
> - Notebook bắt buộc bật **"Internet: On"** trong Kernel Settings — nếu không, `git clone` (Kênh 1) và `notify_completion()` (Kênh 5C) sẽ fail âm thầm. Vì bật Internet đồng nghĩa Notebook có thể gọi ra ngoài, **tuyệt đối không hardcode `GITHUB_TOKEN`** — chỉ nạp qua Kaggle Secrets, và dùng token có scope tối thiểu (read-only, chỉ 1 repo) để giới hạn thiệt hại nếu leak.

```python
# Trong Kaggle Notebook (cell đầu tiên)
import subprocess

# Clone code từ GitHub private repo
subprocess.run([
    "git", "clone",
    f"https://{GITHUB_TOKEN}@github.com/user/dinh-so.git",
    "/kaggle/working/dinh-so"
], check=True)

# Cài dependencies
subprocess.run(["pip", "install", "-r", 
    "/kaggle/working/dinh-so/requirements.txt"], check=True)
```

### Contract: Trainer phải "Cloud-Agnostic"

> [!WARNING]
> 🔧 **[FIX — G7]** `requirements.txt` gốc chạy trên máy local Windows (SER8) có thể chứa package compiled riêng cho Windows (`pywin32`, wheel `win_amd64`, hoặc driver hệ thống). Khi Kaggle (Ubuntu/Linux) chạy `pip install -r requirements.txt`, các package này **không có wheel Linux tương ứng** → `pip install` crash ngay bước setup, trước khi kịp train.
>
> **Giải pháp: tách riêng `requirements_cloud.txt`**, chỉ liệt kê đúng thư viện ML Core cần cho Trainer chạy trên cloud:
> ```
> # requirements_cloud.txt — dùng riêng cho Kaggle/Colab
> xgboost>=2.0
> optuna>=3.6
> pandas
> scikit-learn
> psycopg2-binary
> pyarrow          # đọc parquet
> ```
> Trong `subprocess.run(["pip", "install", "-r", ...])` ở Kênh 1, trỏ tới `requirements_cloud.txt` thay vì `requirements.txt`. Về lâu dài, tách hẳn code `Trainer` (thuần ML, không import gì từ `dinhso_engine.py` — không UI, không Windows API) ra một package con riêng, để `requirements_cloud.txt` luôn tối giản và không lệch khỏi thực tế theo thời gian.

Trainer code **không được** hardcode path local. Phải đọc từ environment variable:

```python
# ❌ WRONG — hardcode Windows path
DATA_PATH = "E:/GrowMindset/Dinh so/data/features.parquet"

# ✅ CORRECT — cloud-agnostic
import os
DATA_PATH = os.getenv("FEATURE_DATA_PATH", "data/features.parquet")
MODEL_OUT  = os.getenv("MODEL_OUTPUT_PATH", "models/")
```

---

## Kênh 2: DATA — Truyền Dữ Liệu Feature

### Vấn Top cần giải quyết
Feature Parquet Cache (~vài GB) cần lên được Kaggle để Trainer đọc. Làm sao sync hiệu quả?

### Kiến trúc Data Flow

```
[Dinh So Local]                [cloud-ml-hub]              [Kaggle Dataset]
      │                              │                             │
      │ 1. Export parquet            │                             │
      │ feature_cache/               │                             │
      │    MB_top2_features.parquet  │                             │
      │    MT_top2_features.parquet  │                             │
      │    ...                       │                             │
      │                              │                             │
      │──── 2. manifest.json ───────▶│                             │
      │     (hash + filename list)   │                             │
      │                              │                             │
      │                              │── 3. diff_check() ─────────▶│
      │                              │   (chỉ upload file MỚI)    │
      │                              │                             │
      │                              │── 4. kaggle datasets push ─▶│ (private)
      │                              │                             │
      [Kaggle Notebook] ◀────────────────── 5. mount dataset ──────│
```

### Manifest Contract (`data_manifest.json`)

```json
{
  "version": "2026-07-11T22:00:00",
  "schema_version": "v3.2",
  "files": [
    {
      "name": "MB_top2_features.parquet",
      "hash_sha256": "a1b2c3d4...",
      "size_bytes": 52428800,
      "rows": 36500,
      "date_range": ["2015-01-01", "2026-07-10"]
    },
    {
      "name": "MT_top2_features.parquet",
      "hash_sha256": "e5f6g7h8...",
      "size_bytes": 38400000,
      "rows": 28000,
      "date_range": ["2015-01-01", "2026-07-10"]
    }
  ],
  "feature_schema": {
    "target_cols": ["match_2_hits", "is_top_2"],
    "feature_cols": ["lag1_*", "lag2_*", "lag3_*", "horoscope_*"],
    "categorical_cols": ["can_chi", "ngu_hanh"],
    "encode_map_path": "_encode_maps.json"
  }
}
```

### Schema Contract — Chống Feature Drift

> [!WARNING]
> Đây là rủi ro nghiêm trọng nhất: Code local thêm feature mới nhưng Kaggle Dataset chưa cập nhật → Trainer crash với `KeyError`.

**Giải pháp — Schema Versioning:**
```python
# sync/schema_validator.py
def validate_schema(parquet_path: str, manifest_path: str) -> bool:
    """
    Kiểm tra feature schema của data file khớp với manifest.
    Fail-fast nếu lệch → không cho phép train.
    """
    import pandas as pd, json
    
    df = pd.read_parquet(parquet_path, nrows=1)
    manifest = json.load(open(manifest_path))
    
    expected_cols = set(manifest["feature_schema"]["feature_cols_exact"])
    actual_cols   = set(df.columns)
    
    missing = expected_cols - actual_cols
    extra   = actual_cols - expected_cols
    
    if missing:
        raise SchemaError(f"MISSING FEATURES: {missing}")
    if extra:
        logger.warning(f"Extra features ignored: {extra}")
    
    return True
```

### Incremental Sync (chỉ upload file đã thay đổi)

```python
# sync/data_sync.py
def sync_to_kaggle(local_dir: str, dataset_name: str):
    manifest_old = load_remote_manifest(dataset_name)
    manifest_new = build_local_manifest(local_dir)
    
    to_upload = [
        f for f in manifest_new["files"]
        if f["hash_sha256"] != manifest_old.get(f["name"], {}).get("hash_sha256")
    ]
    
    if not to_upload:
        logger.info("No changes. Skip upload.")
        return
    
    for file in to_upload:
        kaggle.upload_file(file["name"], dataset_name)
    
    update_remote_manifest(manifest_new, dataset_name)
    
    # 🔧 [FIX — G8] Bắt buộc chờ Dataset xử lý xong trước khi cho phép dispatch Kernel
    wait_for_dataset_ready(dataset_name)


def wait_for_dataset_ready(dataset_name: str, timeout_seconds: int = 300, poll_interval: int = 10):
    """
    Kaggle cần 1-5 phút để xử lý (status: queued/running/complete) sau
    `kaggle datasets version`. Nếu dispatcher.py push Kernel ngay sau khi
    push Dataset mà không đợi, Notebook có thể mount phải bản Dataset CŨ
    (race condition) → train sai data mà không hề biết.
    """
    import time
    deadline = time.time() + timeout_seconds

    while time.time() < deadline:
        status = kaggle.api.dataset_status(dataset_name)  # "queued" | "running" | "complete" | "error"
        if status == "complete":
            logger.info(f"Dataset {dataset_name} sẵn sàng để mount.")
            return
        if status == "error":
            raise DatasetProcessingError(f"Dataset {dataset_name} xử lý lỗi trên Kaggle.")
        logger.info(f"Dataset {dataset_name} đang xử lý ({status})... chờ {poll_interval}s")
        time.sleep(poll_interval)

    raise TimeoutError(f"Dataset {dataset_name} không sẵn sàng sau {timeout_seconds}s")
```

> **Vị trí gọi trong luồng:** `dispatcher.py` phải gọi `sync_to_kaggle()` (bao gồm `wait_for_dataset_ready()` bên trong) và **chỉ được** gọi `kaggle kernels push` sau khi hàm này return thành công. Không được tách 2 bước này ra chạy song song hoặc fire-and-forget.

---

## Kênh 3: MEMORY / STATE — Chia Sẻ Trạng Thái

Đây là kênh phức tạp nhất. Bao gồm 2 loại state riêng biệt:

### 3A. Optuna Distributed Study (Training Memory)

**Vấn Top**: Khi nhiều Kaggle Notebook chạy song song, mỗi cái tự tối ưu riêng → lãng phí. Nếu dùng shared Optuna Study, chúng **học chung** từ nhau → tốt hơn rất nhiều.

```
Kaggle Notebook 1 (MB_top2)  ─┐
Kaggle Notebook 2 (MT_top2)  ─┤──▶ Optuna Study "dinh_so_top2" ──▶ PostgreSQL
Kaggle Notebook 3 (MN_top2)  ─┘         (Neon free tier — xem FIX v2 bên dưới)
```

> [!WARNING]
> 🔧 **[FIX v2 — G1]** Top xuất ban đầu dùng **Supabase** free tier, nhưng Supabase **tự động pause project sau 7 ngày không hoạt động** và cần **bấm nút resume thủ công trên dashboard** — không có cách nào tự động hoá bước resume này. Với job chạy đêm tự động (22:00 hằng ngày) thì rủi ro thấp vì tần suất connect dày, nhưng nếu có tuần nghỉ train (>7 ngày) thì job đầu tiên sau đó sẽ **fail cứng** khi connect DB.
> **Khuyến nghị: dùng Neon thay Supabase làm mặc định.** Neon cũng free tier PostgreSQL nhưng cơ chế "autosuspend" chỉ tạm ngưng compute và **tự động wake khi có kết nối mới** (không cần thao tác tay), phù hợp hơn cho automation không người trực. Giữ Supabase làm phương án dự phòng nếu Neon đổi chính sách.

> [!WARNING]
> 🔧 **[FIX v2/v3 — G3, G10]** Kaggle giới hạn phiên chạy notebook GPU khoảng **12 giờ liên tục**. Với `n_trials=500` cho WFO + Optuna, cần ước lượng thời gian/trial trước và đặt `time_budget_seconds` hoặc `n_trials` hợp lý theo executor. Vì đã bỏ Drive (G10), **không còn checkpoint model lên Drive giữa chừng** — thay vào đó, mỗi trial của Optuna đã tự ghi thẳng vào Neon DB ngay khi hoàn tất (đây vốn là hành vi mặc định của `RDBStorage`), nên nếu Notebook bị kill giữa chừng thì **không mất lịch sử trial**. Job mới chỉ cần resume Study (`load_if_exists=True`) và refit nhanh model cuối từ `best_params` để lấy Kernel Output — không cần chạy lại từ đầu.

**Setup:**

> [!WARNING]
> 🔧 **[FIX — G9]** Neon giới hạn **direct connection** khá thấp ở compute size nhỏ (~97 connection usable ở 0.25 CU). Nếu nhiều Kaggle Notebook chạy song song, mỗi cái tự `n_jobs>1` (Optuna chạy đa luồng nội bộ), tổng số connection có thể vượt giới hạn → Neon từ chối connection mới (`too many connections`).
> **2 lớp phòng thủ, làm cả 2:**
> 1. Luôn dùng **pooled connection string** của Neon (có hậu tố `-pooler` trong hostname) — chạy qua PgBouncer, chịu được tới 10.000 client connection thay vì giới hạn `max_connections` trực tiếp.
> 2. Vẫn giới hạn `pool_size`/`max_overflow` phía SQLAlchemy để mỗi Notebook process không mở quá nhiều connection cùng lúc, tránh 1 Notebook chiếm hết pool của các Notebook khác đang chạy song song.

```python
# Trong Kaggle Notebook — kết nối Distributed Optuna
import optuna

# PostgreSQL serverless (Neon — free tier, autosuspend + auto-wake, khuyến nghị)
# 🔧 [FIX — G9] Dùng pooled connection string (hostname có "-pooler")
DB_URL = os.getenv("OPTUNA_DB_URL")  # vd: postgresql://...@ep-xxx-pooler.../db — Từ Kaggle Secret

study = optuna.load_study(
    study_name=f"dinh_so_{stream_name}_{date_tag}",
    storage=optuna.storages.RDBStorage(
        url=DB_URL,
        engine_kwargs={"pool_size": 2, "max_overflow": 3},  # 🔧 giới hạn connection/Notebook
    ),
)
# Cách gộp cả 2 (khuyến nghị) — tạo nếu chưa có, resume nếu đã có:
study = optuna.create_study(
    study_name=f"dinh_so_{stream_name}",
    storage=optuna.storages.RDBStorage(
        url=DB_URL,
        engine_kwargs={"pool_size": 2, "max_overflow": 3},
    ),
    direction="maximize",
    load_if_exists=True  # ← Key: resume nếu bị interrupt
)
```

**Lợi ích của Distributed Optuna:**
- Notebook 1 chạy 100 trials → Notebook 2 thừa kế knowledge, không waste thời gian khám phá lại
- Nếu Notebook bị kill giữa chừng → `load_if_exists=True` resume từ điểm dừng
- Có thể xem lịch sử trial từ máy local qua `optuna-dashboard`

### 3B. Job State Machine (Hub Memory)

Trạng thái của từng training job được lưu trong `hub_state.json`:

```json
{
  "jobs": {
    "job_20260711_MB_top2": {
      "status": "RUNNING",        // PENDING | RUNNING | DONE | FAILED | CANCELLED
      "stream": "MB_top2",
      "executor": "kaggle",
      "kernel_id": "user/dinh-so-trainer-20260711",
      "submitted_at": "2026-07-11T22:05:00Z",
      "started_at":   "2026-07-11T22:07:32Z",
      "completed_at": null,
      "n_trials_completed": 47,
      "best_pnl": 1150000,
      "best_params": {"max_depth": 6, "n_estimators": 400},
      "artifact_path": null,
      "error": null
    },
    "job_20260711_MT_top2": {
      "status": "DONE",
      "stream": "MT_top2",
      "artifact_path": "gdrive://models/MT_top2_champion_20260711.json",
      "best_pnl": 820000,
      "completed_at": "2026-07-11T23:15:00Z"
    }
  },
  "last_updated": "2026-07-11T23:30:00Z",
  "quota_used": {
    "kaggle_gpu_hours_week": 12.5,
    "kaggle_gpu_hours_limit": 30
  }
}
```

**State Transitions:**
```
PENDING ──[dispatch]──▶ RUNNING ──[success]──▶ DONE
                            │
                            └──[error/timeout]──▶ FAILED ──[retry]──▶ PENDING
                            └──[user cancel]────▶ CANCELLED
```

---

## Kênh 4: MODEL ARTIFACTS — Kéo Kết Quả Về

### Flow Đầy Đủ

```
> [!WARNING]
> 🔧 **[FIX — G10, thay đổi kiến trúc]** Bản gốc dùng Google Drive làm trung gian, yêu cầu Notebook authenticate bằng Service Account (`credentials.json` phải nhét vào Kaggle Secrets — rườm rà, thêm 1 bề mặt rò rỉ credential). Kaggle đã có sẵn cơ chế **Kernel Output**: mọi file Notebook lưu vào `/kaggle/working/` sẽ tự động gắn với version của Kernel đó, và Hub chỉ cần gọi `kaggle kernels output <user>/<kernel-slug> -p ./registry/` để tải toàn bộ về — không cần thêm credential, không cần thêm service nào khác.
> **Quyết định: bỏ hoàn toàn Google Drive khỏi Kênh 4.** Đơn giản hơn, nhanh hơn, ít bề mặt tấn công hơn.
> **Trade-off cần biết:** Kernel Output chỉ có khi Notebook **hoàn tất/commit thành công**; nếu kernel bị kill giữa chừng (vd. hết 12h — xem G3) thì sẽ **không có output nào để tải**. Vì vậy thiết kế này **phụ thuộc vào Kênh 3A (Optuna DB trên Neon) làm nguồn sự thật cho trial history** — nếu kernel chết giữa chừng, không mất công tối ưu (đã lưu ở Neon), chỉ cần dispatch job mới để **refit nhanh model cuối cùng từ best_params đã tìm được** (vài phút, không cần chạy lại 500 trials) rồi commit lại để lấy Output.

```
[Kaggle Notebook]                                          [Dinh So Local / Hub]
      │                                                              │
      │ 1. Training xong                                            │
      │    → save 4 files vào /kaggle/working/                      │
      │      (champion.json, champion_meta.json,                    │
      │       _encode_maps.json, _wfo_report.jsonl)                 │
      │    → Notebook commit (kết thúc kernel run)                  │
      │                                                              │
      │◀─────────────── 2. hub polls kernel status ─────────────────│
      │                  (`kaggle kernels status`, mỗi 5 phút)      │
      │                                                              │
      │─────────────── 3. status == "complete" ──────────────────▶ │
      │                                                              │
      │◀─────── 4. kaggle kernels output <slug> -p ./registry/ ─────│
      │              (tải trực tiếp, không qua trung gian nào)      │
      │                                                              │
      │                                        5. validate hash      │
      │                                           promote_if_better()│
      │                                           → models_champion/ │
```

### Artifact Bundle Contract

Mỗi lần train xong phải trả về **đủ 4 files**:

```
models_champion/
└── MB_top2/
    ├── champion.json              ← XGBoost model (native format)
    ├── champion_meta.json         ← Metadata: params, AUC, PnL, date
    ├── _encode_maps.json          ← Label encoding map (cho Inference)
    └── _wfo_report.jsonl          ← Walk-Forward Optimization log
```

**champion_meta.json:**
```json
{
  "stream": "MB_top2",
  "trained_at": "2026-07-11T22:45:00Z",
  "executor": "kaggle_t4_gpu",
  "training_duration_minutes": 38,
  "n_trials": 500,
  "best_params": {
    "max_depth": 6,
    "n_estimators": 450,
    "learning_rate": 0.05,
    "subsample": 0.8
  },
  "metrics": {
    "val_auc": 0.5821,
    "holdout_auc": 0.5634,
    "oos_pnl_simulated": 1250000,
    "oos_sharpe": 1.42,
    "max_drawdown_pct": 18.5
  },
  "schema_version": "v3.2",
  "feature_hash": "a1b2c3d4",
  "promoted": false
}
```

### Artifact Retrieval — Kernel Output (thay cho push_to_drive)

```python
# sync/artifact_retriever.py
def pull_artifact_from_kernel(kernel_slug: str, stream: str) -> str:
    """
    Tải trực tiếp output của Kernel đã complete, không qua Drive.
    kernel_slug ví dụ: "user/dinh-so-trainer-mb-top2-20260711"
    """
    import subprocess
    out_dir = f"./registry_incoming/{stream}"
    subprocess.run(
        ["kaggle", "kernels", "output", kernel_slug, "-p", out_dir],
        check=True
    )
    return out_dir  # chứa đủ 4 file: champion.json, champion_meta.json, _encode_maps.json, _wfo_report.jsonl
```



### Auto-Promotion Logic

```python
# sync/model_promoter.py
def promote_if_better(new_meta: dict, stream: str) -> bool:
    """
    Tự động promote model mới nếu vượt Champion cũ.
    Không tự động promote nếu metrics lệch bất thường.
    """
    current_meta = load_current_champion_meta(stream)
    
    # Guard 1: Schema phải khớp
    if new_meta["schema_version"] != current_meta["schema_version"]:
        raise PromotionError("Schema version mismatch. Manual review required.")
    
    # Guard 2: Holdout AUC phải đủ tốt
    if new_meta["metrics"]["holdout_auc"] < 0.52:
        logger.warning(f"Holdout AUC too low: {new_meta['metrics']['holdout_auc']}")
        return False
    
    # Guard 3: Sharpe phải tốt hơn current
    if new_meta["metrics"]["oos_sharpe"] <= current_meta["metrics"]["oos_sharpe"]:
        logger.info("New model not better. Keep current champion.")
        return False
    
    # Promote
    copy_to_champion(stream)
    new_meta["promoted"] = True
    save_meta(new_meta)
    send_telegram_alert(f"✅ New champion promoted: {stream} — Sharpe {new_meta['metrics']['oos_sharpe']:.2f}")
    return True
```

---

## Kênh 5: CONTROL / SIGNAL — Điều Khiển Và Phản Hồi

### 5A. Job Submission (Local → Hub)

```python
# hub_client.py (chạy trên Dinh So local)

class HubClient:
    def submit_training_job(
        self,
        stream: str,            # "MB_top2"
        n_trials: int = 500,
        priority: str = "normal",  # "high" | "normal" | "low"
        executor: str = "auto"  # "kaggle" | "colab" | "local"
    ) -> str:
        """Gửi job training, trả về job_id."""
        
        # 🔧 [FIX v2 — G4] Quota pre-flight check — chặn submit nếu gần hết quota tuần
        quota = self._get_quota_status(executor)
        if quota["used_hours"] >= quota["limit_hours"] * 0.9:
            raise QuotaExceededError(
                f"{executor} GPU quota gần cạn: "
                f"{quota['used_hours']}/{quota['limit_hours']}h. "
                f"Chuyển priority='low' hoặc đợi tuần sau."
            )
        
        job = {
            "job_id": f"job_{datetime.now():%Y%m%d_%H%M}_{stream}",
            "stream": stream,
            "n_trials": n_trials,
            "priority": priority,
            "executor": executor,
            "data_manifest_version": self._get_local_manifest_version(),
            "submitted_at": datetime.utcnow().isoformat()
        }
        
        # Phase 1: Ghi vào hub_state.json (file-based, không cần API server)
        self._append_job_to_state(job)
        
        # Trigger Hub để bắt đầu dispatch
        subprocess.Popen(["python", "hub/dispatcher.py", "--job-id", job["job_id"]])
        
        return job["job_id"]
```

### 5B. Status Polling (Local check Hub)

```python
    def get_job_status(self, job_id: str) -> dict:
        state = json.load(open("hub_state.json"))
        return state["jobs"].get(job_id, {"status": "NOT_FOUND"})
    
    def wait_for_completion(self, job_id: str, timeout_minutes: int = 120):
        """Block và poll cho đến khi job xong hoặc timeout."""
        deadline = datetime.now() + timedelta(minutes=timeout_minutes)
        
        while datetime.now() < deadline:
            status = self.get_job_status(job_id)
            
            if status["status"] == "DONE":
                logger.info(f"Job {job_id} completed! PnL: {status['best_pnl']}")
                return status
            
            if status["status"] == "FAILED":
                raise TrainingError(f"Job {job_id} failed: {status['error']}")
            
            logger.info(f"Job {job_id}: {status['status']} — {status.get('n_trials_completed', 0)} trials")
            time.sleep(300)  # Poll mỗi 5 phút
        
        raise TimeoutError(f"Job {job_id} timed out after {timeout_minutes} minutes")
```

### 5C. Webhook Callback (Hub → Local) — Phase 2

Khi Kaggle Notebook train xong, nó gọi về Hub. Hub push notification về Local:

```python
# executors/kaggle_executor.py — trong Notebook (cuối cùng)
def notify_completion(job_id: str, artifact_path: str, metrics: dict):
    """
    Gọi về Hub khi train xong.
    Dùng urllib (không dùng requests để tránh conflict với XGBoost).
    """
    import urllib.request, json
    
    payload = json.dumps({
        "job_id": job_id,
        "status": "DONE",
        "artifact_path": artifact_path,
        "metrics": metrics
    }).encode()
    
    req = urllib.request.Request(
        url=os.getenv("HUB_CALLBACK_URL"),  # Ngrok / Cloudflare Tunnel
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    urllib.request.urlopen(req, timeout=10)
```

> [!NOTE]
> **Phase 1**: Không cần webhook. Hub chỉ cần **poll Kaggle API** mỗi 5 phút để check kernel status. Đơn giản và đủ dùng.
>
> **Phase 2**: Khi cần real-time notification, dùng **Cloudflare Tunnel** để expose port local tạm thời (miễn phí, không cần public IP).

### 5D. Circuit Breaker + Dead Letter Queue 🔧 [FIX v2 — G5]

> Convention đã áp dụng ở DestinyQuant và Vận Lý (circuit breaker + Telegram escalation, DLQ) nhưng thiếu trong bản gốc của Hub này. Không có cơ chế này, một job có thể kẹt mãi ở `RUNNING` nếu Kaggle kernel crash mà không gọi được `notify_completion()`, hoặc nếu Kaggle API down khi Hub cố poll status.

**Circuit Breaker cho Kaggle API polling:**
```python
# hub/circuit_breaker.py
class KaggleCircuitBreaker:
    """
    Mở circuit sau N lần poll lỗi liên tiếp → tạm dừng poll, alert Telegram,
    tránh spam API khi Kaggle down hoặc rate-limited.
    """
    def __init__(self, failure_threshold: int = 3, cooldown_minutes: int = 30):
        self.failure_threshold = failure_threshold
        self.cooldown_minutes = cooldown_minutes
        self.consecutive_failures = 0
        self.opened_at = None

    def call(self, poll_fn, *args, **kwargs):
        if self.is_open():
            raise CircuitOpenError("Kaggle API circuit OPEN — đang cooldown")
        try:
            result = poll_fn(*args, **kwargs)
            self.consecutive_failures = 0  # reset khi thành công
            return result
        except Exception as e:
            self.consecutive_failures += 1
            if self.consecutive_failures >= self.failure_threshold:
                self.opened_at = datetime.now()
                send_telegram_alert(
                    f"⚠️ Kaggle circuit OPEN sau {self.consecutive_failures} lỗi liên tiếp: {e}"
                )
            raise

    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        elapsed = (datetime.now() - self.opened_at).total_seconds() / 60
        return elapsed < self.cooldown_minutes
```

**Dead Letter Queue cho job kẹt (stale RUNNING):**
```python
# hub/dlq_reaper.py
def reap_stale_jobs(state_path: str, stale_after_minutes: int = 180):
    """
    Chạy định kỳ (vd. mỗi 15 phút). Job ở RUNNING quá lâu mà không có
    n_trials_completed tăng lên → coi là crash, chuyển vào DLQ để review thủ công
    thay vì để timeout âm thầm ở wait_for_completion().
    """
    state = json.load(open(state_path))
    now = datetime.now()

    for job_id, job in state["jobs"].items():
        if job["status"] != "RUNNING":
            continue
        started = datetime.fromisoformat(job["started_at"])
        stale_minutes = (now - started).total_seconds() / 60

        if stale_minutes > stale_after_minutes and not _has_recent_progress(job):
            job["status"] = "DEAD_LETTER"
            job["error"] = f"No progress after {stale_minutes:.0f} min — moved to DLQ"
            send_telegram_alert(f"💀 Job {job_id} → DLQ. Cần review thủ công (kernel có thể đã crash).")

    save_state(state, state_path)
```

**Nguyên tắc:** DLQ job **không tự động retry** — vì nguyên nhân crash (OOM, lỗi schema, lỗi code) thường lặp lại nếu retry mù quáng. Cần Telegram alert + review thủ công trước khi resubmit, giống nguyên tắc DLQ đã dùng ở Vận Lý.

---

## Tổng Hợp: Ma Trận Lựa Chọn

| Kênh | Phase 1 (MVP) | Phase 2 (Mature) | Ghi chú |
|:---|:---|:---|:---|
| **CODE** | Git clone (GitHub private) | Pip package `hub-trainers` | Token lưu trong Kaggle Secret |
| **DATA** | Manual upload Parquet → Kaggle Dataset | Auto-sync qua manifest diff | Bắt buộc: Private dataset |
| **MEMORY (Optuna)** | Mỗi Notebook tự tối ưu | Shared Study qua Neon PostgreSQL 🔧v2 | Free tier: autosuspend + auto-wake, không cần resume tay |
| **JOB STATE** | `hub_state.json` (file local) | PostgreSQL / SQLite | File-based đủ cho Phase 1 |
| **MODEL ARTIFACTS** | Kaggle Kernel Output → Local 🔧v3 | Kaggle Kernel Output (giữ nguyên) | Hash verify bắt buộc; không cần Drive/credentials.json |
| **CONTROL** | Subprocess call + file polling | REST API + webhook callback | Ngrok/Cloudflare cho webhook |

---

## Sơ Đồ Luồng Hoàn Chỉnh (End-to-End)

```
22:00 — Dinh So Nightly Scheduler
    │
    ▼
hub_client.submit_job("MB_top2", n_trials=500)
    │
    ├─── 1. Check data manifest → nếu stale → sync Parquet lên Kaggle Dataset
    │        └─ wait_for_dataset_ready() 🔧G8 — chờ Kaggle xử lý xong dataset
    │
    ├─── 2. Quota pre-flight check 🔧G4 (chặn nếu gần hết quota tuần)
    │
    ├─── 3. Push Kaggle Notebook kernel (include: job config, git token — Internet:On 🔧G6)
    │
    └─── 4. Write PENDING → hub_state.json

22:05 — Kaggle Notebook khởi động (Linux + T4 GPU)
    │
    ├─── git clone dinh-so repo (dùng requirements_cloud.txt 🔧G7)
    ├─── validate schema (manifest ↔ parquet)
    ├─── load/create Optuna Study qua Neon pooled connection 🔧G9 (resume nếu đã có)
    ├─── train XGBoost với device='cuda' ← 10-50x nhanh hơn!
    │       (mỗi trial tự ghi vào Neon DB ngay — không cần checkpoint riêng)
    └─── khi xong → save 4 files vào /kaggle/working/ → commit kernel

23:30 — Hub Poller (local, mỗi 5 phút, qua Circuit Breaker 🔧G5)
    │
    ├─── detect Kaggle kernel status = "complete"
    ├─── kaggle kernels output <slug> -p ./registry/ 🔧G10 (thay vì tải từ Drive)
    ├─── validate hash SHA256
    ├─── promote_if_better()
    │       ├─ holdout AUC ≥ 0.52? ✓
    │       ├─ Sharpe tốt hơn current? ✓
    │       └─ copy → models_champion/MB_top2/
    │
    └─── send Telegram: "✅ MB_top2 champion promoted — Sharpe 1.42"

06:00 — Dinh So Live Inference (dùng model mới đã được promote)
```

---

## Bảo Mật & Secrets Management

> [!CAUTION]
> Không được để lộ API keys trong code hay notebook!

| Secret | Lưu ở đâu | Cách truy cập |
|:---|:---|:---|
| `KAGGLE_API_KEY` | Máy local: `~/.kaggle/kaggle.json` | `kaggle.api.authenticate()` |
| `GITHUB_TOKEN` | Kaggle Notebook Secret (encrypted) | `os.getenv("GITHUB_TOKEN")` — 🔧v2: scope tối thiểu, read-only, chỉ 1 repo (Notebook có Internet:On) |
| `OPTUNA_DB_URL` | Kaggle Notebook Secret | `os.getenv("OPTUNA_DB_URL")` — 🔧v2: Neon **pooled** connection string (`-pooler`), không phải Supabase |
| ~~`GDRIVE_SERVICE_ACCOUNT`~~ | 🔧v3: **Đã loại bỏ** — không còn dùng Google Drive (xem G10, Kênh 4) | — |
| `HUB_CALLBACK_URL` | Kaggle Notebook Secret | `os.getenv("HUB_CALLBACK_URL")` |

---

---

## Repo Tham Khảo (Reference Repos)

Không có sẵn một repo open-source nào làm đúng y hệt "hub" này (local ↔ Kaggle/Colab ↔ Optuna ↔ Drive cho quant/lottery). Nhưng có thể mượn từng mảnh từ các repo sau — đọc để lấy pattern, không cần fork nguyên khối:

| Repo | Dùng để tham khảo cho kênh nào | Ghi chú |
|:---|:---|:---|
| [`Kaggle/kaggle-cli`](https://github.com/Kaggle/kaggle-cli) | Kênh 1, 5 (submit/poll kernel) | CLI chính thức, dùng làm nền cho `hub_client.py` gọi `kernels push` / `kernels status` |
| [`JovianHQ/kernel-run`](https://github.com/JovianHQ/kernel-run) | Kênh 1 | Ví dụ gọn về cách push 1 notebook lên Kaggle kernel bằng Python, tham khảo cấu trúc `kernel-metadata.json` |
| [`optuna/optuna-dashboard`](https://github.com/optuna/optuna-dashboard) | Kênh 3A | Dashboard xem trial history real-time từ máy local, trỏ thẳng vào Neon/Postgres URL — đúng như plan mô tả `optuna-dashboard` |
| [`optuna/optuna-examples`](https://github.com/optuna/optuna-examples) | Kênh 3A | Ví dụ chính thức distributed optimization + resume (`load_if_exists=True`) |
| [`iterative/dvc`](https://github.com/iterative/dvc) (nay dưới treeverse) | Kênh 2 | Thay vì tự viết `data_sync.py` với manifest hash thủ công, có thể cân nhắc dùng DVC (`dvc add` + remote Google Drive) — đã có sẵn hash-based incremental sync, dedup, và `.dvc` pointer file. Trade-off: thêm 1 dependency + học cú pháp DVC, nhưng đỡ phải tự maintain `schema_validator.py` + `data_sync.py` từ đầu. Nếu muốn giữ tự viết (kiểm soát tối đa, không phụ thuộc), giữ nguyên thiết kế Kênh 2 hiện tại — đây chỉ là lựa chọn thay thế, không bắt buộc đổi. |
| Kaggle Notebooks: *"Running pipeline of notebooks with Kaggle API"* (kaggle.com/code/svendaj) | Kênh 5 | Ví dụ thực tế chain nhiều kernel bằng Kaggle API, gần với luồng dispatcher → executor trong plan |

**Kết luận:** không có repo "hub" sẵn để lấy nguyên — hợp lý nhất là build custom `hub/` module dùng `kaggle-cli` (hoặc `kagglesdk` — thư viện Python chính thức mới hơn) làm lớp giao tiếp Kaggle, `optuna` + `optuna-dashboard` cho Kênh 3A, và tự viết Kênh 2/4/5 theo đúng thiết kế trong file này (vì logic nghiệp vụ — schema versioning, auto-promotion, DLQ — gắn chặt với Dinh So, khó tái dùng từ ngoài).

---

## Definition of Done — Phase 1 MVP

- [ ] `requirements_cloud.txt` tách riêng, test `pip install` sạch trên môi trường Linux/Kaggle (G7)
- [ ] `hub_client.py`: `submit_training_job()` có quota pre-flight check (G4)
- [ ] Kaggle Notebook template: Internet:On + Secrets (`GITHUB_TOKEN` scope tối thiểu, `OPTUNA_DB_URL` pooled, `HUB_CALLBACK_URL`) (G6)
- [ ] `sync/schema_validator.py` + `sync/data_sync.py` chạy được end-to-end với manifest diff thật
- [ ] `wait_for_dataset_ready()` test thật: đo thời gian xử lý Dataset trên Kaggle, xác nhận không có race condition (G8)
- [ ] Optuna Study kết nối qua **Neon pooled connection string**, test resume sau khi kernel bị kill giữa chừng (G1, G3, G9)
- [ ] Test 2 Notebook chạy song song cùng lúc, xác nhận không vượt connection limit của Neon (G9)
- [ ] `sync/artifact_retriever.py`: test `kaggle kernels output` tải đủ 4 file, không phụ thuộc Drive/credentials.json (G10)
- [ ] `hub/circuit_breaker.py` + `hub/dlq_reaper.py` chạy cron, có Telegram alert (G5)
- [ ] `model_promoter.py`: test cả 3 guard (schema mismatch, AUC thấp, Sharpe không tốt hơn)
- [ ] Chạy thử end-to-end 1 lần thật với `MB_top2`, verify toàn bộ luồng 22:00 → 23:30 như sơ đồ

---

*Ref: [cloud-gpu-hybrid-train-plan.md](cloud-gpu-hybrid-train-plan.md) | Dinh So v2.5.0 | Reviewed by Expert Council 2026-07-12 — v3.0 (10 gaps fixed)*
