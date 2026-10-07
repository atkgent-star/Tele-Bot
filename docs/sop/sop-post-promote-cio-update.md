# SOP-MLOPS-06: Chu Trình Tự Động Hóa Thăng Hạng & Nắn Chỉnh Ngưỡng P_abs (Post-Promote Pipeline)

> **Metadata**:
> - **Mã quy trình**: `SOP-MLOPS-06`
> - **Mục tiêu cốt lõi**: Chuẩn hóa 6 chặng tự động hóa khép kín sau khi một Champion Model được thăng hạng (Promote), đảm bảo cập nhật lại ngưỡng tự tin hòa vốn ($P_{abs}$) từ dữ liệu OOS Audit, xuất định dạng tăng tốc ONNX, kiểm dịch an toàn vốn và kích hoạt suy luận Live Trade.
> - **Phiên bản**: 1.0 (Áp dụng từ DinhSo v2.13.2)
> - **Người chịu trách nhiệm**: MLOps Engineer & Quantitative Risk Officer
> - **Tài liệu liên quan**:
>   - [`docs/architecture/cio-confidence-gate-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/cio-confidence-gate-architecture.md)
>   - [`docs/sop/system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md)
>   - [`src/mlops/pipeline_state.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/pipeline_state.py)
>   - [`src/mlops/post_promote_hook.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/post_promote_hook.py)

---

## 1. BỐI CẢNH & NGUYÊN TẮC HOẠT ĐỘNG

Khi một mô hình đạt chuẩn được thăng hạng thành **Champion** (Quán quân phân hệ), hệ thống phải trải qua chu trình hậu kiểm và tái hiệu chuẩn bắt buộc để đảm bảo:
1. **Không xảy ra độ trễ ngưỡng (Threshold Lag)**: Ngưỡng tự tin $P_{abs}$ tĩnh cũ có thể chặn oan các lệnh Allocate hợp lệ của mô hình mới.
2. **Khả năng phục hồi sự cố (Resumable & Crash-safe)**: Nếu hệ thống gặp sự cố ở chặng $N$, khi khởi động lại sẽ tiếp tục từ chặng $N$ mà không chạy lại từ đầu.
3. **Tính bất biến và chống trùng lặp (Idempotent)**: Gọi song song nhiều lần chỉ kích hoạt đúng 1 chu trình duy nhất thông qua cơ chế `FileLock`.

---

## 2. QUY TRÌNH 6 CHẶNG CHUẨN (6-STAGE PIPELINE)

Quy trình được điều phối bởi State Machine trong [`pipeline_state.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/pipeline_state.py):

```mermaid
graph TD
    S1["Chặng 1: holdout_refresh<br/>(Cập nhật ma trận kiểm định 5 năm)"] --> S2["Chặng 2: audit<br/>(Kiểm toán độc lập 8 chỉ số tài chính)"]
    S2 --> S3["Chặng 3: onnx_export<br/>(Xuất mô hình ONNX INT8 siêu tốc)"]
    S3 --> S4["Chặng 4: cio_update<br/>(Recalibrate P_abs từ OOS Audit)"]
    S4 --> S5["Chặng 5: quarantine_check<br/>(Kiểm tra an toàn & cách ly nếu thua lỗ)"]
    S5 --> S6["Chặng 6: inference<br/>(Suy luận phát lệnh Live Trading thực tế)"]
```

### Chi Tiết Từng Chặng:

| Thứ Tự | Tên Chặng (Stage) | File Điều Phối | Mục Đích & Điều Kiện Hoàn Thành |
| :---: | :--- | :--- | :--- |
| **1** | `holdout_refresh` | `recalculate_all_champions_holdout.py` | Tính toán lại Net PnL, WinRate, Sharpe trên tập dữ liệu Holdout 5 năm cho toàn bộ Champions. |
| **2** | `audit` | `audit_champion_gene.py` | Viện kiểm sát độc lập đối soát 8 chỉ số tài chính (Net PnL, MaxDD, Vốn thực bỏ, ROI, ROE) và sinh tệp `_audit.json`. |
| **3** | `onnx_export` | `onnx_exporter.py` | Biên dịch mô hình XGBoost sang định dạng ONNX INT8 (`models_champion/{model_name}.onnx`) phục vụ suy luận độ trễ thấp (< 5ms). Không block pipeline nếu lỗi. |
| **4** | `cio_update` | `cio_confidence_advisor.py` | **(MỚI - BUG-CIO-001)** Quét toàn bộ tệp `_oos_audit.jsonl` thực tế, tính toán lại điểm hòa vốn Breakeven và cập nhật ngưỡng tự tin $P_{abs}$ vào `cache/cio_confidence_thresholds.json`. |
| **5** | `quarantine_check` | `post_promote_hook.py` | Đọc kết quả từ Chặng 2. Nếu mô hình bị kiểm toán vi phạm lỗ vốn (`status == 'FAIL'`), lập tức kích hoạt cách ly vào danh sách đen `quarantined` trong `config/trade_champions.json`. |
| **6** | `inference` | `ml_inference_runner.py` | Kích hoạt chu trình suy luận ngày mới, nạp gene mới nhất, lọc qua Confidence Gate ($P_{max} \ge P_{abs}$) và lưu tín hiệu vào `table_model_signals`. |

---

## 3. CƠ CHẾ NẮN CHỈNH NGƯỠNG P_ABS (CHẶNG 4: CIO_UPDATE)

### 3.1. Thuật Toán Breakeven Win Rate Scan
Ngưỡng $P_{abs}$ cho từng luồng được tính toán tự động thông qua lớp [`CIOConfidenceAdvisor`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cio_confidence_advisor.py):

$$\text{Breakeven Win Rate} = \frac{\text{Vốn Allocate 1 Lệnh}}{\text{Lợi Nhuận Thu Về Khi Thắng}}$$

- **Match 2**: Payout Offline 23:80 $\rightarrow \text{Breakeven} \approx 25.85\%$
- **Combo 2**: Payout Offline 1:10 $\rightarrow \text{Breakeven} \approx 6.67\%$ đến $20.0\%$ (tùy số vé Allocate)

### 3.2. Chuỗi Cứu Hộ 4 Tầng (Fallback Chain) Khi Suy Luận
Hàm `resolve_p_abs(stream_name, model_dir, champion_name)` trong [`model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) thực thi giải quyết ngưỡng theo thứ tự ưu tiên:
1. **Tầng 1 (Env Override)**: `DINHSO_CONFIDENCE_THRESHOLD_{STREAM}` (Ưu tiên cao nhất khi debug khẩn cấp).
2. **Tầng 2 (CIO Central Cache)**: Đọc từ `cache/cio_confidence_thresholds.json` do Chặng 4 sinh ra.
3. **Tầng 3 (Gene Metadata Fallback)**: Đọc trường `p_abs_oos_p10` trong tệp `{champion_name}_threshold.json`.
4. **Tầng 4 (Default Safe)**: Trả về `0.0` (Mở hoàn toàn nếu không tìm thấy cấu hình).

---

## 4. XỬ LÝ SỰ CỐ & GIÁM SÁT (TROUBLESHOOTING)

### 4.1. Lỗi Pipeline Bị Dừng (Crash-Recovery)
- Trạng thái các chặng được ghi nhận an toàn (Atomic Write) tại:
  `.abi_cache/tmp/pipeline_states/{champion_hash}.json`
- Khi chạy lại lệnh thăng hạng hoặc `run_post_promote_hook(champion_hash)`, hệ thống tự động nhận diện các chặng có trạng thái `"DONE"` và chỉ thực thi các chặng `"PENDING"`.

### 4.2. Kiểm Tra Ngưỡng P_abs Bằng Lệnh
Để kiểm tra trạng thái ngưỡng hiện tại:
```powershell
python -m src.strategy.cio_confidence_advisor
```

### 4.3. Kiểm Tra Trạng Thái Tín Hiệu Live Trade
Truy vấn bảng tín hiệu để xác nhận các mô hình không bị `NO_TRADE` oan:
```powershell
python -c "import sqlite3; conn = sqlite3.connect('dinhso.db'); c = conn.cursor(); c.execute('SELECT date, model_name, confidence_score, status FROM table_model_signals ORDER BY id DESC LIMIT 10'); print('\n'.join(str(r) for r in c.fetchall()))"
```
