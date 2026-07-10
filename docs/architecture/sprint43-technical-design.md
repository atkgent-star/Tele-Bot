# Technical Design: Sprint 43 (Operational Harvest)

## 1. High-Level Architecture Overview
Sprint 43 tập trung vào việc tự động hóa quá trình huấn luyện (Orchestration), nâng cấp Data Pipeline (Arrow), và xây dựng công cụ giám sát trực quan (HTML Dashboard).

### System Components Cập Nhật
```mermaid
graph TD
    subgraph Data Layer
        A[Unified Parquet Data] -->|Apache Arrow| B(Arrow Feeder)
        A -->|gan_score| C(Sample Weight Calculator)
    end
    
    subgraph Execution Layer
        B --> D[Base Stream Trainer]
        C --> D
        E[orchestrate_retrain.py] -->|Trigger| D
        D -->|Save JSONL| F[models_champion/oos_audit.jsonl]
    end
    
    subgraph Meta Layer
        F --> G[M8 Trainer]
        F --> H[A_Allocator Trainer]
    end
    
    subgraph Presentation Layer
        F -->|Parse| I[generate_survival_dashboard.py]
        I -->|Render| J[survival_dashboard.html]
    end
```

---

## 2. Component Design Details

### 2.1. Orchestrate Retrain (`src/scripts/orchestrate_retrain.py`)
**Mục tiêu**: Tự động chạy WFO cho 18 streams, có khả năng resume nếu bị ngắt.

**Luồng hoạt động (Control Flow)**:
1. Gọi `check_audit_completeness()` để quét thư mục `models_champion`.
2. Lọc ra danh sách các stream có số ngày giao dịch `< 1000` (dưới 3 năm).
3. Vòng lặp: Đối với mỗi stream chưa hoàn thành:
   - Print thông báo bắt đầu.
   - Inject cấu hình `INITIAL_BANKROLL` từ `gene_schema.py`.
   - Chạy hàm `run_infinite_loop(stream_name, time_budget=3600)`.
   - Nếu xảy ra lỗi (OOM, Crash), catch Exception, log lại và bỏ qua (continue) sang stream tiếp theo.
4. Exit với mã 0 nếu tất cả hoàn thành.

**Fault Tolerance (Chống đứt gãy)**:
- Dùng `try...except` bọc lấy `run_infinite_loop`.
- Không lưu state ra file phụ vì trạng thái hoàn thành đã được thể hiện qua độ dài của `oos_audit.jsonl`.

### 2.2. HTML Survival Dashboard (`src/scripts/generate_survival_dashboard.py`)
**Mục tiêu**: Render biểu đồ Bankroll và Heatmap trạng thái tĩnh (Static HTML).

**Tech Stack**:
- Trích xuất dữ liệu: `json` và `pandas`.
- Rendering engine: `plotly.graph_objects` (offline/CDN mode).
- Template: HTML chuỗi tĩnh (tạo template đơn giản, không cần Flask/Jinja2 để giữ nhẹ).

**Thiết kế Dữ Liệu**:
- Đọc từng file `*_oos_audit.jsonl`.
- Tạo Dataframe chứa: `date`, `bankroll`, `drawdown`, `streak`.
- Vẽ subplot:
  - Row 1: Line chart cho Bankroll Equity Curve.
  - Row 2: Bar chart (âm) cho Drawdown.

### 2.3. Arrow-based Feature Pipeline (`src/data/arrow_feeder.py`)
**Mục tiêu**: Tăng tốc I/O và tối ưu RAM khi đọc file Parquet > 500MB.

**Kiến trúc (Adapter Pattern)**:
- Thay vì dùng `pd.read_parquet(..., engine='fastparquet')`, đổi sang dùng `pyarrow.parquet.read_table()`.
- Chuyển table sang Pandas (với `strings_to_categorical=True`) hoặc chuyển trực tiếp thành `xgboost.DMatrix`.
- Áp dụng Filter Pushdown (chỉ đọc các cột Feature cần thiết, bỏ qua cột rác).

**Interface API**:
```python
def load_features_fast(parquet_path: str, columns: list = None) -> pd.DataFrame:
    import pyarrow.parquet as pq
    table = pq.read_table(parquet_path, columns=columns)
    return table.to_pandas(split_blocks=True, self_destruct=True)
```
*(Lưu ý: `self_destruct=True` giúp giải phóng RAM từ Arrow table ngay khi chuyển sang Pandas DataFrame)*.

### 2.4. GAN Sample Weighting (`base_stream_trainer.py`)
**Mục tiêu**: Phạt (giảm trọng số) hoặc Thưởng (tăng trọng số) các dòng dữ liệu dựa trên `gan_score`.

**Công thức Toán Học (Mathematical Mapping)**:
Giả định `gan_score` là giá trị đánh giá độ tin cậy của data point (0.0 đến 1.0).
- Nếu dữ liệu không có `gan_score`, default weight = 1.0.
- Công thức hàm tuyến tính: `weight = 0.5 + gan_score` (Biên độ từ 0.5x đến 1.5x trọng số chuẩn).
Hoặc dùng Exponential Weighting nếu muốn nhấn mạnh dữ liệu tốt:
`weight = np.exp(gan_score - 0.5)`

**Implementation trong XGBoost**:
```python
if "gan_score" in df.columns:
    weights = 0.5 + df["gan_score"].values
else:
    weights = np.ones(len(df))

dtrain = xgb.DMatrix(X_train, label=y_train, weight=weights_train)
```

---

## 3. Data Integrity Constraints (Quy tắc Toàn vẹn Dữ liệu)
1. **Zero Leakage**: Việc áp dụng GAN weight chỉ được lấy từ dữ liệu `gan_score` sinh ra trong quá khứ (Train Set), tuyệt đối KHÔNG apply trọng số GAN lên tập Validation/OOS khi tính PnL.
2. **Bankroll Singleton**: Khai báo Bankroll phải import thẳng từ `src.config.gene_schema.INITIAL_BANKROLL`, tuyệt đối cấm hardcode số `10000.0` trong script Orchestrator hay Dashboard.

---

## 4. API Endpoints / CLI Commands (Giao diện dòng lệnh)

Hệ thống Sprint 43 chạy hoàn toàn bằng CLI, không có HTTP API.
**CLI Contracts**:
1. `python src/scripts/orchestrate_retrain.py --dry-run` (Chỉ in ra các stream cần chạy, không chạy thật).
2. `python src/scripts/generate_survival_dashboard.py --output reports/survival.html`

---

## 5. Technical Risks & Mitigation

| Risk | Impact | Likelihood | Mitigation Strategy |
|------|--------|------------|---------------------|
| **OOM (Out of Memory) khi chạy 18 streams liên tục** | High | High | Sử dụng `gc.collect()` và xóa model khỏi RAM sau mỗi vòng lặp `run_infinite_loop`. Dùng `self_destruct=True` cho PyArrow. |
| **Arrow Feeder làm lỗi kiểu dữ liệu (Dtype mismatch)** | High | Medium | Ép kiểu (cast) Schema cứng trong pyarrow trước khi chuyển sang pandas. XGBoost chỉ nhận float/int. |
| **Dashboard quá nặng, giật lag trình duyệt** | Medium | Medium | Resample data (lấy mẫu theo tuần thay vì theo ngày) nếu số lượng trade của 18 streams > 500,000 dòng. |

## 6. Lộ trình triển khai (Execution Path)
1. Code `orchestrate_retrain.py` -> Kiểm tra `--dry-run`.
2. Kích hoạt chạy thật trên VPS/Server.
3. Trong lúc Server đang chạy Retrain (mất 1-2 ngày), Dev tiến hành code `generate_survival_dashboard.py` và `arrow_feeder.py`.
4. Sau khi có Data, kiểm tra Dashboard.
