# Kiến Trúc Kỹ Thuật: Epic 1 - Agentic Core (Pydantic Graph Migration)

## 1. Tổng Quan Kiến Trúc (High-Level Architecture)
Chúng ta sẽ chuyển đổi kiến trúc pipeline dự đoán từ dạng script tuyến tính (`ml_inference_runner.py`) sang dạng **State Machine** (Máy trạng thái) điều khiển bằng `pydantic_graph`.

**Lợi ích cốt lõi:**
- **Durable Execution:** Lỗi ở một node (ví dụ mất kết nối DB chốc lát) không làm crash toàn bộ tiến trình. Hỗ trợ retry tại điểm chết.
- **Strict Typing:** Dữ liệu luân chuyển giữa các node bị ép kiểu 100% qua Pydantic Data Contracts. Nếu dữ liệu bẩn, báo lỗi ngay tại Node đầu, không cho lọt vào Model.
- **RAM Isolation:** Tách riêng tiến trình chạy thuật toán nặng (Optuna/XGBoost) sang một Process độc lập bằng Subagent Context Manager, ngăn chặn Memory Leak làm sập toàn bộ hệ thống.

## 2. Thiết Kế Graph (Pydantic Graph Flow)

```mermaid
stateDiagram-v2
    [*] --> FetchDataNode: Graph.run(InitialState)
    
    FetchDataNode --> ValidateDataNode: yield State(RawData)
    ValidateDataNode --> InferenceNode: yield State(ValidatedData)
    ValidateDataNode --> AlertNode: yield State(Error) [Invalid/Missing]
    
    InferenceNode --> SubagentContextManager: spawn isolated process
    SubagentContextManager --> InferenceNode: return Predictions
    InferenceNode --> StoreResultNode: yield State(Predictions)
    
    AlertNode --> [*]: yield State(Failed)
    StoreResultNode --> [*]: yield State(Success)
```

## 3. Tech Stack & Libraries
- **Core Framework:** `pydantic-graph==0.4.4` — đã thêm vào `requirements.txt` (2026-07-02, Council Fix #1).
- **Data Validation:** `pydantic==2.13.4` (đã có sẵn trong môi trường).
- **Process Isolation:** `multiprocessing` stdlib — không cần cài thêm.
- **ML Engine:** `xgboost==3.2.0`, `optuna==4.8.0` (Chạy bên trong Subagent).

## 4. Thiết Kế Data Contracts (State Schema)

> **[Council Fix #2 — 2026-07-02]** Schema đã được mở rộng để chứa đủ 6 output của `FetchDataNode` (khớp với API thực tế của `feature_building.py`). Không dùng raw DataFrame trong State để tránh bloat IPC — chỉ lưu đường dẫn/metadata, dữ liệu thực sẽ được Subagent tự load lại.

```python
# src/pipeline/v5_state.py
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import date

class FetchResult(BaseModel):
    """
    Ánh xạ chính xác 6 giá trị trả về từ feature_building.build_inference_features().
    Không lưu DataFrame trực tiếp — lưu infer_date và để Subagent tự load lại.
    """
    infer_date: str = Field(description="Ngày suy luận, format YYYY-MM-DD")
    row_count: int = Field(default=0, description="Số dòng trong feature matrix")
    row_count_3d: int = Field(default=0, description="Số dòng trong 3D feature matrix")
    feature_columns: List[str] = Field(default_factory=list, description="Tên các cột feature")
    feature_columns_3d: List[str] = Field(default_factory=list, description="Tên các cột 3D feature")
    has_3d_data: bool = Field(default=False, description="True nếu df_infer_3d không rỗng")

class InferenceState(BaseModel):
    """State Machine Contract — dữ liệu luân chuyển giữa tất cả các Node."""

    # --- Phase 0: Identity ---
    target_date: date
    stream_name: str  # e.g. "match2", "top2"
    region: str = "MB"

    # --- Phase 1: Fetch ---
    fetch_result: Optional[FetchResult] = None

    # --- Phase 2: Validation ---
    is_valid: bool = False
    validation_errors: List[str] = Field(default_factory=list)

    # --- Phase 3: Inference ---
    predicted_numbers: List[str] = Field(
        default_factory=list,
        description="Top N predicted numbers, e.g. ['07', '42', '13']"
    )
    confidence_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Mapping number -> probability, e.g. {'07': 0.23}"
    )

    # --- Phase 4: OS Telemetry ---
    ram_usage_mb: Optional[float] = None
    subagent_pid: Optional[int] = None
    subagent_exit_code: Optional[int] = None  # [Council Fix] kiểm tra Zombie Process
```

## 5. Thiết Kế Subagent Context Manager (Chống OOM + Zombie Process)

> **[Council Fix #3 — 2026-07-02]** Thêm `p.join(timeout=10)` và kiểm tra `exitcode` để phát hiện Zombie Process (tiến trình con bị terminate nhưng vẫn chưa thu hồi xong).

```python
# src/pipeline/subagent.py
import multiprocessing
import queue as queue_module

def _isolated_ml_run(config: dict, result_queue: multiprocessing.Queue):
    """
    Chạy hoàn toàn trên OS Process độc lập.
    Khi Process chết, RAM C++ của XGBoost được HĐH thu hồi ngay lập tức.
    QUAN TRỌNG: Tự load data từ DB bên trong hàm này — không nhận DataFrame qua Queue.
    """
    try:
        # Tự load data và chạy XGBoost
        result = _run_xgboost_internal(config)
        result_queue.put({"status": "success", "data": result})
    except Exception as e:
        result_queue.put({"status": "error", "error": str(e)})

class SubagentContextManager:
    def run_with_isolation(self, config: dict, timeout_sec: int = 300) -> dict:
        # Dùng Manager Queue để tránh Windows Queue size limit
        ctx = multiprocessing.get_context("spawn")
        q = ctx.Queue()
        p = ctx.Process(target=_isolated_ml_run, args=(config, q))
        p.start()

        try:
            result = q.get(timeout=timeout_sec)
        except queue_module.Empty:
            p.terminate()
            # [Council Fix] join có timeout — không block vô hạn nếu có child process
            p.join(timeout=10)
            if p.is_alive():
                p.kill()  # SIGKILL nếu terminate chưa đủ
            raise TimeoutError(
                f"Subagent hang/OOM after {timeout_sec}s — Killed (PID={p.pid})"
            )

        # [Council Fix] join có timeout để phát hiện Zombie
        p.join(timeout=10)
        exit_code = p.exitcode  # None = still alive, 0 = success, -N = signal
        return {**result, "subagent_pid": p.pid, "subagent_exit_code": exit_code}
```

## 6. Đánh Giá Rủi Ro Kỹ Thuật (Risk Assessment)

| Rủi Ro | Mức Độ | Phương Án Giảm Thiểu (Mitigation) |
|---|---|---|
| **Inter-Process Comm (IPC) chậm** | Medium | Tránh truyền ma trận Pandas nguyên bản qua Queue. Chỉ truyền `config` (dict) vào và nhận `predictions` (dict) nhỏ gọn ra. Việc query `X`, `y` phải được thực hiện *bên trong* `_isolated_ml_run`. |
| **Pydantic Graph Overhead** | Low | Quá trình chạy state-machine có overhead nhỏ (~10-50ms), nhưng so với bài toán End-of-Day chạy mất vài phút thì không đáng kể. |
| **Treo Database do SQLite Lock** | High | Tách riêng tiến trình đọc (FetchData Node) và tiến trình ghi (StoreResult Node). Bật chế độ `WAL` (Write-Ahead Logging) cho SQLite. |
