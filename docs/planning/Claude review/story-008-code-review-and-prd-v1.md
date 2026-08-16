---
title: "Code Review + PRD Completion: DS ↔ CGH Integration (v1.0 — Expert Council Round 4)"
status: "Blocking issues found — cần sửa trước khi ship"
created_at: "2026-07-13"
epic: "E2E Cloud ML Hub"
reviewed_artifacts:
  - "PRD: Cloud AutoTrain Manager UI (chưa code)"
  - "Code: dinhso_engine cgh_client module (đã code)"
  - "Doc: Cloud GPU Hub - Client Integration Guide v1.2.0"
supersedes: "story-008-plug-and-play-api-v2.md (kế thừa G1-G20)"
---

# 🎯 Tóm Tắt Kết Luận Hội Đồng

Hội đồng review cả 3 tài liệu cùng lúc (PRD, code thật, guide tích hợp) và phát hiện chúng **không khớp nhau** ở vài điểm kiến trúc quan trọng — nghĩa là guide đang document một hệ thống hơi khác với code thực sự chạy. Quan trọng hơn, **2 bug nghiêm trọng trong code** phá vỡ chính 2 cơ chế an toàn mà các round review trước đã thiết kế (G13 — template phải qua admin review; Auto-Promotion Guard — model phải qua Quality Gate trước khi promote). Cả hai nên coi là **blocking, sửa trước khi chạy job thật tiếp theo**, không phải nợ kỹ thuật để sau.

---

## 0. Bảng Gap Tổng Hợp (G21-G30, tiếp nối G1-G20)

| # | Gap | Mức độ | Nguồn |
|:--|:---|:---|:---|
| **G21** | `_sync_template_to_cgh()` **tự động ghi đè template trên Hub mỗi lần submit job**, không qua admin review — phá vỡ chính cơ chế G13 mà Guide v1.2.0 tuyên bố đang có ("Admin sẽ audit mã nguồn") | 🔴 Blocking | Code |
| **G22** | `download_and_promote()` **copy blind mọi `.json`/`.ubj` vào `models_champion/`, không hash-verify, không Quality Gate** (AUC/Sharpe) — model cloud-trained lách qua toàn bộ Auto-Promotion Guard đã thiết kế ở bản gốc | 🔴 Blocking | Code |
| **G23** | Auto-Sharding chạy **song song trên nhiều tài khoản Kaggle cho cùng 1 job** — hiện thực hoá đúng rủi ro ToS đã cảnh báo ở G19, giờ đã thành tính năng chính thức trong Guide | 🔴 Cao | Guide |
| **G24** | Kết quả Auto-Sharding dùng **"last-write-wins"** (cả ở Hub lẫn client) — không đảm bảo giữ lại kết quả *tốt nhất*, chỉ giữ lại kết quả *đến sau cùng* | 🟡 Trung bình | Guide + Code |
| **G25** | Kiến trúc code giả định DS/CGH **chạy cùng máy** (`local_dataset_path`, `shutil.copy2`), nhưng Guide document như hỗ trợ `<HUB_IP>` từ xa — không nhất quán, deploy khác máy sẽ lỗi âm thầm | 🔴 Cao | Code vs Guide |
| **G26** | SDK mẫu trong Guide (`client.sync_dataset` cần `KAGGLE_USERNAME`/`KAGGLE_KEY` phía client) **mâu thuẫn trực tiếp** với triết lý "DS không cần Kaggle credential" ghi ngay trong code thật | 🟡 Trung bình | Guide |
| **G27** | Guide ghi **tối đa 3 job RUNNING/project**, khác quyết định trước (G18: 1/project) — chưa thấy cập nhật lại quota pre-flight (G4) theo tốc độ tiêu quota x3 | 🟡 Trung bình | Guide |
| **G28** | `API_KEY` fallback mặc định `"hub_secure_token_xxx"` — placeholder trông như thật, quên set env sẽ âm thầm chạy với key sai thay vì fail loudly | 🟡 Trung bình | Code |
| **G29** | PRD UI chưa xử lý trạng thái `FAILED`/`DEAD_LETTER`, chưa validate `selected_models` rỗng, chưa rõ status hiển thị là của job cha hay từng shard con | 🟡 Trung bình | PRD |
| **G30** | Không có idempotency giữa webhook-push và active-poll-pull (REQ-F-006) — cả hai có thể cùng gọi `download_and_promote()` cùng lúc, tải/ghi đè trùng | 🟢 Thấp | Code + PRD |

---

## 1. Code Review Chi Tiết

### 🔴 G21 — Template tự động ghi đè, bỏ qua admin review

```python
# HIỆN TẠI — trong submit_ml_job():
def submit_ml_job(...):
    _sync_template_to_cgh("xgboost_optuna_wfo_v1")   # ← tự copy2 mỗi lần chạy!
    export_folder = _package_dataset()
    return _submit_job(...)
```

Guide v1.2.0 nói: *"Admin sẽ audit mã nguồn, tải lên hệ thống Hub dưới dạng Template"* — nhưng code lại tự `shutil.copy2()` thẳng vào `registry/templates/{template_id}.ipynb` **mỗi lần** `submit_ml_job()` được gọi, không có bước xét duyệt nào. Nghĩa là: DS có thể tự thay đổi notebook cục bộ, chạy `submit_ml_job()`, và template trên Hub — thứ mà theo thiết kế phải được admin duyệt trước khi cho phép chạy dưới quyền tài khoản Kaggle của Hub — bị ghi đè ngay lập tức mà không ai biết.

Với 1 người vận hành (KL vừa là DS dev vừa là CGH admin) rủi ro "kẻ xấu" là thấp, nhưng rủi ro **tự làm hỏng chính mình** thì rất thật: sửa notebook có bug, quên test, chạy `submit_ml_job()` → bug đó lập tức thành template sống trên Hub, ảnh hưởng luôn cả job đang chạy dở hoặc job của tương lai — không còn "phanh" nào giữa "sửa code" và "code chạy thật trên cloud".

**Fix Top xuất:**
```python
def _sync_template_to_cgh(template_id: str = "xgboost_optuna_wfo_v1"):
    """Đẩy notebook vào hàng chờ review, KHÔNG ghi thẳng vào templates/ đang live."""
    cgh_pending_dir = os.getenv("CGH_PENDING_TEMPLATES_DIR", ...)  # registry/templates_pending/
    dest = os.path.join(cgh_pending_dir, f"{template_id}.ipynb")
    shutil.copy2(notebook_src, dest)
    logger.info(f"📋 Notebook đã vào hàng chờ review tại {dest}. "
                f"Chạy `cgh admin approve-template {template_id}` để kích hoạt.")
    # KHÔNG tự động approve — người vận hành (dù là cùng 1 người) phải bấm duyệt thủ công,
    # tạo 1 điểm dừng có chủ đích trước khi code chạy dưới quyền Hub.
```
Hub thêm 1 CLI/endpoint `POST /api/v1/admin/templates/{id}/approve` — chỉ khi gọi lệnh này, file mới được copy từ `templates_pending/` sang `templates/` (live). Đơn giản, không cần UI, nhưng buộc có 1 bước tay giữa "sửa notebook" và "notebook chạy thật".

### 🔴 G22 — Blind-promote, không có Quality Gate

```python
# HIỆN TẠI:
for root, _, files in os.walk(artifact_job_dir):
    for fname in files:
        if fname.endswith(('.json', '.ubj')) and 'artifact' not in fname.lower():
            shutil.copy2(src, dst)   # ← copy thẳng vào models_champion/, không check gì cả
```

Đây là bug nghiêm trọng nhất tìm được: hàm này copy **bất kỳ** file `.json`/`.ubj` nào (trừ tên chứa "artifact") thẳng vào `models_champion/` — không hash-verify, không so AUC/Sharpe với champion hiện tại, không gọi lại Quality Gate mà pipeline local đang dùng (nhắc lại: chính KL từng debug case Quality Gate reject toàn bộ champion vì lỗi Kelly compounding — nghĩa là Quality Gate local rất nghiêm ngặt và có lý do để nghiêm ngặt). Model train trên Cloud đang **lách qua** toàn bộ cơ chế đó chỉ vì đi qua đường Hub.

**Fix Top xuất:** tái sử dụng đúng logic Quality Gate hiện có, không viết lại:
```python
def download_and_promote(job_id: str) -> str:
    artifact_dir = _download_and_extract(job_id)   # tách riêng phần tải/giải nén, giữ nguyên

    # 🔧 BẮT BUỘC: đi qua đúng Quality Gate đang dùng cho model train local
    from src.quality_gate import evaluate_champion_candidate  # dùng lại, không viết gate riêng

    candidate = _load_candidate_artifact(artifact_dir)
    verdict = evaluate_champion_candidate(candidate, current_champion=_load_current_champion())

    if not verdict.passed:
        logger.warning(f"🚫 Model từ job {job_id} KHÔNG qua Quality Gate: {verdict.reason}")
        _archive_rejected(artifact_dir, job_id, verdict.reason)  # giữ lại để debug, không xoá
        return artifact_dir   # không promote

    _promote_verified(candidate, artifact_dir)
    logger.info(f"🏆 Promoted (đã qua Quality Gate): {verdict.summary}")
    return artifact_dir
```
Nguyên tắc: **model Cloud và model Local phải đi qua cùng 1 cổng kiểm định**, không có "làn riêng" nào bỏ qua gate chỉ vì nguồn gốc khác nhau.

### 🟡 G28 — API key fallback nguy hiểm

```python
# HIỆN TẠI:
API_KEY = os.getenv("CGH_API_KEY", "hub_secure_token_xxx")   # ← fallback im lặng
```
**Fix:**
```python
API_KEY = os.getenv("CGH_API_KEY")
if not API_KEY:
    raise RuntimeError("CGH_API_KEY chưa được set — không cho phép chạy với key mặc định.")
```

### 🟢 G30 — Idempotency giữa webhook và active-poll

Cả webhook handler và backend polling (`REQ-F-006`) đều có thể trigger `download_and_promote(job_id)`. Thêm guard đơn giản:
```python
_PROCESSED_JOBS = set()  # hoặc bảng SQLite nếu cần bền qua restart

def download_and_promote(job_id: str) -> str:
    if job_id in _PROCESSED_JOBS:
        logger.info(f"Job {job_id} đã xử lý rồi, bỏ qua.")
        return
    _PROCESSED_JOBS.add(job_id)
    ...
```

---

## 2. Kiến Trúc Cần Thống Nhất Lại (Guide vs Code)

### G25 — "Cùng máy" hay "khác máy"?

Code hiện tại **chỉ hoạt động đúng khi DS và CGH chạy chung 1 máy** (SER8):
- `local_dataset_path` là đường dẫn filesystem cục bộ — nếu Hub chạy máy khác, path này vô nghĩa, Hub sẽ lỗi khi cố mở file không tồn tại trên máy nó.
- `_sync_template_to_cgh()` dùng `shutil.copy2()` — chỉ hoạt động cùng máy, đã tự warn khi khác máy nhưng **không có phương án thay thế** (không tự động upload qua HTTP).

Guide v1.2.0 lại document tổng quát như hỗ trợ triển khai từ xa (`http://<HUB_IP>:8090`, biến `<YOUR_IP>` cho webhook). Đây là 2 kỳ vọng khác nhau về deployment.

**Quyết định Top xuất (Phase 1): chốt rõ ràng "same-machine only".** Ghi thẳng vào đầu Guide: *"Phiên bản 1.2.0 hiện chỉ hỗ trợ DS và CGH chạy chung 1 máy (dùng chung filesystem). Hỗ trợ multi-machine sẽ cần thêm multipart upload cho dataset + template — nằm ở backlog Phase 2, chưa làm."* Việc này không tốn công sửa gì, chỉ cần **nói đúng sự thật** trong tài liệu để tránh ai đó (kể cả tương lai chính KL) mang CGH ra máy khác rồi debug nhầm hướng.

### G26 — SDK `sync_dataset()` mâu thuẫn với code thật

`client.sync_dataset(...)` trong Guide yêu cầu DS có `KAGGLE_USERNAME`/`KAGGLE_KEY` và tự đẩy dataset lên Kaggle — đi ngược hoàn toàn nguyên tắc trong code thật ("DS KHÔNG cần Kaggle credential — Kaggle là việc của CGH"). Kèm ghi chú *"Offline Mode - qua mặt lỗi 401 của Kaggle API"* — cụm "qua mặt lỗi 401" nghe như một workaround tạm cho lỗi auth chưa rõ nguyên nhân gốc, không nên đưa vào tài liệu hướng dẫn chính thức khi chưa hiểu rõ vì sao lỗi 401 xảy ra.

**Top xuất:** xoá hẳn "Cách 1: `cgh_sdk.py`" khỏi Guide cho tới khi `cgh_sdk.py` thực sự được viết khớp với code `_submit_job`/`local_dataset_path` đã có (tức SDK chỉ nên wrap đúng luồng: package ZIP → POST `local_dataset_path` → Hub tự lo Kaggle). Nếu lỗi 401 vẫn đang xảy ra ở đâu đó, cần điều tra riêng (có thể là `kaggle.json` hết hạn, hoặc gọi nhầm API khi chưa cùng máy) trước khi viết hướng dẫn dựa trên 1 workaround chưa hiểu rõ.

### G23 + G24 — Auto-Sharding: cần quyết định rõ, không chỉ "cảnh báo cân nhắc" nữa

Ở round review trước (G19), hội đồng mới chỉ *cảnh báo* rủi ro dùng nhiều tài khoản Kaggle. Guide v1.2.0 giờ đã biến nó thành **tính năng chính thức** (chia job thành 3 phần, chạy song song trên nhiều account). Hội đồng Top nghị dừng lại quyết định dứt khoát ở 1 trong 2 hướng, thay vì để nó tự lớn dần thành kiến trúc mặc định:

- **Hướng A (an toàn hơn, khuyến nghị):** bỏ chạy song song nhiều account. Nếu cần xử lý job lớn (`n_trials` cao / `timeout` dài), chia theo **thời gian** (chạy tuần tự, mỗi account 1 phần, nối tiếp nhau khi account trước hết quota) thay vì chạy đồng thời. Chậm hơn nhưng không đụng tới vùng xám ToS.
- **Hướng B (giữ song song, chấp nhận rủi ro có kiểm soát):** nếu vẫn muốn giữ auto-sharding song song, tối thiểu phải: (1) tự viết rõ trong tài liệu nội bộ đây là quyết định có cân nhắc rủi ro, không phải mặc định vô tình; (2) giới hạn số account dùng song song ở mức nhỏ (2, không phải 3) để giảm bề mặt; (3) tự theo dõi nếu có account nào bị Kaggle cảnh cáo/khoá để dừng ngay pattern này.

Dù chọn hướng nào, **phải sửa luôn G24** (last-write-wins): Hub, khi tổng hợp kết quả các shard, phải so sánh metric (AUC/Sharpe) và chỉ coi job cha là `COMPLETED` khi đã chọn ra shard tốt nhất — gửi đúng 1 webhook cuối cùng kèm cờ `is_final: true` và artifact của shard thắng, thay vì để mỗi shard tự bắn webhook riêng và client đoán mò bằng cách ghi đè file.

### G27 — Thống nhất concurrency limit

Chốt lại 1 con số duy nhất giữa các tài liệu: nếu giữ Auto-Sharding ở mức tối đa 3 phần chạy song song cho 1 job logic, thì `MAX_CONCURRENT_JOBS_PER_PROJECT` (G18) nên hiểu là **3 job vật lý = 1 job logic**, không phải 3 job logic riêng biệt cùng lúc. Đồng thời quota pre-flight check (G4) phải nhân theo số shard thực tế đang chạy, không tính theo 1 job như cũ.

---

## 3. PRD Completion — Cloud AutoTrain Manager UI

Bổ sung các mục sau vào PRD gốc trước khi bắt tay code Frontend:

### REQ-F-007 (mới): Xử lý trạng thái lỗi
UI phải hiển thị rõ 2 trạng thái chưa có trong PRD gốc: `FAILED` (lỗi thường, có thể thử lại) và `DEAD_LETTER` (job kẹt, cần xem log trước khi resubmit — theo nguyên tắc DLQ không tự động retry đã thống nhất). Nút "Push to Cloud GPU" chỉ enable lại sau khi job ở 1 trong các trạng thái cuối: `COMPLETED`, `FAILED`, `DEAD_LETTER`.

### REQ-F-008 (mới): Validate selected_models rỗng
Nếu `selected_models` rỗng, disable nút Push + hiển thị "Chọn ít nhất 1 model để train."

### REQ-F-009 (mới): Rõ ràng job cha/con khi có Auto-Sharding
`GET /api/pipeline/cloud_status` phải trả về status đã **tổng hợp** (aggregate) của job cha, không phải của 1 shard con — UI chỉ hiển thị 1 trạng thái duy nhất cho người dùng, không cần biết có sharding phía sau hay không. Backend (`/api/pipeline/cloud_status`) chịu trách nhiệm gọi Hub và tự tổng hợp nếu Hub trả nhiều shard.

### REQ-F-010 (mới): Bảo mật — API key không lộ ra frontend
Ghi rõ thành yêu cầu (không chỉ là điều "ngầm hiểu" trong code): `CGH_API_KEY` chỉ tồn tại ở backend (biến môi trường), **không bao giờ** truyền xuống React component hay xuất hiện trong network request từ browser. Frontend chỉ gọi `/api/pipeline/train_cloud` và `/api/pipeline/cloud_status` — 2 route nội bộ của chính DS, không gọi thẳng Hub.

### Cập nhật NFR
- **NFR-P02** (mới): Backend `/api/pipeline/cloud_status` nên cache kết quả gọi Hub trong ~5 giây, tránh trường hợp nhiều tab UI cùng mở poll làm tăng số lần gọi Hub không cần thiết.

---

## 4. Definition of Done — Round 4

- [ ] `_sync_template_to_cgh()` không còn ghi thẳng vào `templates/` live — phải qua `templates_pending/` + bước approve thủ công (G21)
- [ ] `download_and_promote()` gọi lại đúng Quality Gate hiện có của pipeline local, không tự viết gate riêng (G22)
- [ ] `API_KEY` không còn fallback mặc định, raise lỗi rõ ràng nếu thiếu env (G28)
- [ ] Guide v1.2.0 chốt rõ "same-machine only" ở Phase 1, xoá phần SDK mâu thuẫn hoặc viết lại khớp code thật (G25, G26)
- [ ] Auto-Sharding: chọn dứt khoát Hướng A hoặc B, ghi lại quyết định + lý do (G23)
- [ ] Nếu giữ sharding song song: Hub tổng hợp kết quả theo metric tốt nhất, chỉ gửi 1 webhook `is_final` (G24)
- [ ] Concurrency limit thống nhất giữa Guide và code, quota pre-flight tính đúng theo số shard (G27)
- [ ] `download_and_promote()` có idempotency theo `job_id` (G30)
- [ ] PRD cập nhật đủ REQ-F-007 → REQ-F-010 trước khi code Frontend (mục 3)
- [ ] Test case riêng: job cố tình cho model kém hơn champion hiện tại → xác nhận **không** bị promote (test trực tiếp fix G22)

---
*Kế thừa: [story-008-plug-and-play-api-v2.md](story-008-plug-and-play-api-v2.md) (G1-G20) | Round 4 — Reviewed by Expert Council 2026-07-13*
