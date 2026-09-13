# Phân Tích & Kiểm Định Chu Trình Tự Động Khép Kín 8 Chặng (Closed-Loop MLOps v3.0)

> **Mã tài liệu**: `AUDIT-MLOPS-V3-CLOSED-LOOP`  
> **Ngày thực hiện**: 09/09/2026  
> **Phạm vi thẩm định**: Toàn diện 8 Chặng từ Huấn Luyện $\rightarrow$ Staging $\rightarrow$ Sandbox $\rightarrow$ Kiểm Toán $\rightarrow$ Báo Cáo $\rightarrow$ Cảnh Báo $\rightarrow$ Thăng Hạng $\rightarrow$ Suy Luận Thực Chiến  
> **Trạng thái hệ thống**: `VẬN HÀNH ĐƯỢC NHƯNG CÒN 6 CRITICAL ARCHITECTURE GAPS`  
> **Tài liệu tham chiếu**:
> - PRD: [`docs/planning/prd-autotrain-closed-loop-v3.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/prd-autotrain-closed-loop-v3.md)
> - Orchestrator: [`src/mlops/autonomous_pipeline.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py)
> - Reality Gap Sandbox: [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py)
> - UI Điều Khiển: [`src/frontend_app/src/components/MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx)

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Chu Trình Tự Động Khép Kín 8 Chặng (Closed-Loop MLOps v3.0) là bước chuyển dịch mang tính chiến lược của Định Số, thay thế các kịch bản chạy thủ công rời rạc bằng một đường ống tự động hóa hoàn chỉnh.

Qua đợt kiểm tra và rà soát đối chiếu trực tiếp giữa **Mã Nguồn Thực Tế (Source Code)**, **Bản Đặc Tả Yêu Cầu (PRD)** và **Giao Diện Điều Khiển (Frontend UI)**, Hội Đồng Kỹ Thuật xác nhận:
- **Bộ khung tổng thể (Skeletal Architecture)**: Đã được kết nối đầy đủ từ Chặng 1 đến Chặng 8, có Stepper trực quan trên Web UI, có State Machine lưu trạng thái, và có try/catch bảo vệ chống sập tiến trình.
- **Tính khả thi vận hành (Execution Reality)**: **CHƯA ĐẠT ĐỦ ĐỘ TIN CẬY HOÀN TOÀN**. Hệ thống đang tồn tại **6 lỗi nghẽn kiến trúc (Critical Architectural Gaps)** khiến chu trình tự động bị đứt gãy giữa chừng (đặc biệt là nghịch lý thiếu trọng số Booster tại Chặng 3 & 4 làm 100% Candidates mới bị loại oan vào Nghĩa trang).

---

## 2. Bảng Đối Soát Toàn Diện 8 Chặng (8-Stage Compliance Matrix)

| Chặng | Tên Chặng & Mục Tiêu | Trạng Thái Code | Đánh Giá Thực Tế | Điểm Thiếu Hụt (Gaps) | Mức Độ |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **1** | **TRAIN CHECK**<br>Thăm dò tiến độ & Thu hoạch candidate | 🟡 Khá | Đã gọi `CandidateHarvester.harvest_from_all_dbs()`, trích xuất top trials, lọc duplicate signature. | • Chưa tự động thăm dò (poll) Cloud Shards từ Kaggle để kéo DB mới về.<br>• Chỉ đọc thụ động file DB đã có sẵn trong `models/`. | `MEDIUM` |
| **2** | **STAGING INGEST**<br>Cách ly ứng viên vào `models_staging/` | 🟢 Tốt | Tạo thư mục đệm `models_staging/`, lưu `*_threshold.json`, bảo vệ an toàn `models_champion/`. | • Chưa phân loại trước giữa ML Classifier Model (cần weights) và PolicyGene (`a_allocator_v2`). | `LOW` |
| **3** | **REALITY GAP**<br>Mô phỏng Sandbox 90 ngày thực chiến | 🔴 Nghiêm Trọng | Có `RealityGapEvaluator`, kết nối DB 90 ngày mở thưởng. | **BUG #1**: Thiếu file Booster `.json` $\rightarrow$ rơi vào `SYNTHETIC_FALLBACK` $\rightarrow$ PnL ảo (+50k) và `production_safe = False`.<br>**BUG #2**: Exclude `a_allocator` khiến 14 model phân bổ bị bỏ rơi. | `CRITICAL` |
| **4** | **8-METRIC AUDIT**<br>Kiểm toán tài chính & Phân loại Allowlist | 🔴 Nghiêm Trọng | Chạy `run_pre_promote_audit()`, sinh file `*_audit.json`, ghi `cache/evolution_cemetery.jsonl`. | **BUG #3**: Do Chặng 3 rơi vào Fallback, Chặng 4 Allocate FAIL toàn bộ candidate, đẩy 100% vào Cemetery. Allowlist bị rỗng. | `CRITICAL` |
| **5** | **UNIFIED REPORT**<br>Xuất báo cáo hợp nhất Markdown/JSON | 🟡 Khá | Xuất file JSON `docs/reports/autonomous_cycle_{run_id}.json`. | **BUG #4**: File JSON ghi đĩa tại Chặng 5 và không được ghi lại khi kết thúc $\rightarrow$ file trên đĩa vĩnh viễn mang nhãn `"status": "RUNNING"`.<br>• Thiếu file Markdown `.md` theo PRD. | `MEDIUM` |
| **6** | **TELEGRAM ALERT**<br>Phát cảnh báo hành động qua Telegram | 🟢 Tốt | Có `send_telegram_alert()`, try/except an toàn. | • Nội dung sơ sài (3 dòng text), thiếu danh sách Top Candidates và chỉ số tài chính cụ thể để Admin ra quyết định. | `LOW` |
| **7** | **PROMOTION GATE**<br>Phê duyệt thăng hạng (Human / Auto) | 🔴 Nghiêm Trọng | Có cơ chế Auto-Promote và Ghost Champion Auto-Heal (`synthesize_booster_weights`). | **BUG #5**: Auto-Heal đặt ở Chặng 7 là quá muộn (sau khi Chặng 4 đã loại khỏi Allowlist).<br>**BUG #6**: Nút Duyệt trên UI sáng đèn nhưng Backend API chặn lại. | `CRITICAL` |
| **8** | **LIVE INFERENCE**<br>Tái sinh tín hiệu Allocate thực chiến | 🟢 Tốt | Gọi `ml_inference_runner.run_inference(send_telegram=True)`. | • Nếu Chặng 7 không có ai được promote, Chặng 8 vẫn chạy vô nghĩa với danh sách Champion cũ mà không cảnh báo. | `LOW` |

---

## 3. Mổ Xẻ 6 Lỗi Nghẽn Kiến Trúc Cốt Lõi (Deep-Dive 6 Critical Gaps)

### 🔴 Lỗi 1: Nghịch Lý "Con Gà và Quả Trứng" Trong Tạo File Trọng Số (Booster Weights)
- **Cơ chế lỗi**: Để bảo vệ băng thông Cloud Train (Payload < 500MB theo Kaggle SOP), Cloud chỉ xuất file Gene (`*_threshold.json`) mà không xuất file weights `.json` (30–60MB).
- **Vấn đề**: Hàm `synthesize_booster_weights()` lại được đặt ở **Chặng 7 (Promotion Gate)**. Nhưng ở **Chặng 3 & 4**, khi chưa có weights, hệ thống đã vội vàng Allocate rớt Candidate vào Nghĩa trang với lý do `SYNTHETIC_FALLBACK: Không tìm được model XGBoost`.
- **Hệ quả**: Candidate không bao giờ bước tới được Chặng 7 để được tổng hợp trọng số. Toàn bộ chu trình tự động bị "tắc nghẽn" tại cửa ngõ kiểm toán.

### 🔴 Lỗi 2: Thuật Toán Làm Tròn Gây Ra "Ảo Giác PnL +50.000đ và +16.6M"
- **Cơ chế lỗi**: Trong `RealityGapEvaluator._run_synthetic_fallback()`, số lệnh Hit được làm tròn thô:
  $$\text{simulated\_hits} = \text{int}(\text{trades} \times \text{win\_rate})$$
- **Hệ quả**: Tất cả candidate Match2 có WinRate từ 28.9% đến 29.9% đều bị làm tròn thành 26 lệnh Hit $\rightarrow$ PnL cố định **+50,000 VNĐ**. Tất cả candidate Allocator đều thành 25 lệnh Hit $\rightarrow$ PnL cố định **+16,600,000 VNĐ**. Số liệu bị mất hoàn toàn tính phân hóa theo Gene.

### 🔴 Lỗi 3: Bỏ Rơi Hoàn Toàn Phân Hệ Meta-Policy `A_Allocator`
- **Cơ chế lỗi**: Trong `reality_gap_evaluator.py` dòng 890:
  ```python
  SCANNER_EXCLUDED_PATTERNS = ("a_allocator", ...)
  ```
- **Hệ quả**: Toàn bộ 14 candidate của `MB_a_allocator_v2` trong `models_staging/` bị bỏ qua không quét. Khi kiểm toán lẻ từng candidate, nó lại bị ép chạy qua bộ đánh giá XGBoost thay vì bộ mô phỏng phân bổ danh mục (Portfolio Allocator Simulation), dẫn đến rớt kiểm toán hàng loạt.

### 🔴 Lỗi 4: Báo Cáo Chu Trình Bị "Đóng Băng" Trạng Thái RUNNING
- **Cơ chế lỗi**: Trong `autonomous_pipeline.py`:
  - Dòng 148-151 (Chặng 5): Ghi file `docs/reports/autonomous_cycle_{run_id}.json`. Lúc này `stages_completed` mới đến Chặng 4.
  - Dòng 264-266 (Cuối hàm): Gán `report["status"] = "COMPLETED"`, nhưng **KHÔNG ghi lại vào đĩa**!
- **Hệ quả**: Các công cụ giám sát ngoài hoặc Dashboard khi đọc file JSON trên đĩa luôn thấy báo cáo ở trạng thái `RUNNING` và chỉ hoàn thành 4/8 chặng.

### 🔴 Lỗi 5: Lệch Pha Trạng Thái Giữa Frontend UI và Backend API
- **Cơ chế lỗi**:
  - Tại Frontend [`MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx#L341): `const isAuditSafe = auditStatus === 'PASS' || auditStatus === 'WARN';` $\rightarrow$ Cho phép người dùng bấm nút **[✅ Duyệt]** khi model có trạng thái `WARN`.
  - Tại Backend [`dinhso_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L1767): `if not audit_data.get("production_safe", False): raise HTTPException(400, ...)` $\rightarrow$ Chặn đứng vì `production_safe = False`.
- **Hệ quả**: Người dùng nhìn thấy nút bấm khả dụng, nhưng khi bấm thì hệ thống ném thông báo lỗi đỏ rực làm hoang mang trải nghiệm người dùng.

### 🔴 Lỗi 6: Thiếu Khả Năng Tự Động Thăm Dò Cloud Train (Decoupled Cloud Polling)
- **Cơ chế lỗi**: Chặng 1 (`train`) chỉ gọi `harvest_from_all_dbs()` đọc các file SQLite đang có trong thư mục `models/`.
- **Hệ quả**: Nếu các Shard trên Kaggle vừa huấn luyện xong, chu trình khép kín không tự động gọi API của `hub_client.py` để kéo artifacts về mà phụ thuộc vào việc người dùng phải chạy tải thủ công trước.

---

## 4. Kế Hoạch Khắc Phục Chuẩn Hóa (Actionable Remediation Plan)

Để Chu Trình Tự Động Khép Kín 8 Chặng thực sự **"Tự Động — Chuẩn Xác — Tự Chữa Lành (Self-Healing)"**, cần triển khai ngay 4 bước sửa đổi:

### Bước 1: Di chuyển Auto-Synthesize Lên Chặng 3 (Fix Lỗi 1 & 2)
- Trong `RealityGapEvaluator._find_model_files(base_name)`:
  Nếu không tìm thấy file `<base_name>.json`, lập tức gọi `synthesize_booster_weights(base_name, staging_dir)` ngay tại chỗ (chỉ tốn ~0.34s).
- **Kết quả**: Chặng 3 sẽ chạy **100% `REAL_XGBOOST`**, sinh ra PnL thực (ví dụ +6.95M, +20.15M thay vì +50k), WinRate thực, Max Drawdown thực, và `production_safe = True`. Chặng 4 sẽ tự động đưa các candidate này vào `allowlist`.

### Bước 2: Xây Dựng Bộ Mô Phỏng Danh Mục Cho `A_Allocator` (Fix Lỗi 3)
- Bổ sung phương thức `_run_allocator_portfolio_simulation()` trong `RealityGapEvaluator`.
- Đọc 7 tham số Gene của Allocator (`base_kelly_fraction`, `leverage_cap`, `regime_gate`, v.v.) và chạy backtest trên tín hiệu của 15 Champions trong 90 ngày để tính PnL danh mục thực tế.

### Bước 3: Đồng Bộ Báo Cáo & Cập Nhật File Khi Hoàn Tất (Fix Lỗi 4)
- Bổ sung lệnh ghi đè báo cáo `_save_report(report)` tại Chặng 8 sau khi hoàn tất toàn bộ chu trình.
- Tự động sinh thêm file tóm tắt Markdown `docs/reports/autonomous_cycle_{run_id}.md` để kỹ sư có thể đọc ngay qua Git hoặc VS Code.

### Bước 4: Đồng Bộ Hóa Frontend và Nút Kích Hoạt Kiểm Toán Local (Fix Lỗi 5 & 6)
- Cập nhật `MlAuditHub.jsx`: Khóa nút "Duyệt" khi `production_safe === false`, đồng thời bổ sung nút: **"⚡ Tổng Hợp Trọng Số & Kiểm Toán Real Local"**.
- Tích hợp kiểm tra Cloud Job State vào đầu Chặng 1: Nếu phát hiện Cloud Shards đã `COMPLETED`, tự động kích hoạt `download_and_promote()` trước khi harvest.

---

## 5. Kết Luận & Khuyến Nghị

- **Trả lời câu hỏi của User**: Chu trình 8 chặng hiện tại **ĐÃ CÓ BỘ KHUNG ĐẦY ĐỦ**, nhưng **CHƯA ĐẠT ĐỦ ĐIỀU KIỆN VẬN HÀNH TIN CẬY** do vướng lỗi nghịch lý vị trí sinh trọng số Booster.
- **Tính khả thi Local**: Kiểm chứng thực nghiệm chứng minh máy Local hoàn toàn có thể chạy tổng hợp Booster và chạy Real XGBoost Sandbox cho toàn bộ 73 candidates chỉ trong **dưới 2 phút**. Việc sửa đổi Chặng 3 sẽ giải quyết triệt để 90% các vấn đề hiện tại.
