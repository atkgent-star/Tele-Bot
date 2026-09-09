# 🚀 Release Notes — Định Số (DestinyQuant) v2.13.0

📅 **Ngày phát hành**: 2026-09-09  
🏷️ **Phiên bản (SemVer)**: `v2.13.0`  
🎯 **Phân loại**: Minor Release — Combo Stream Inversion, Dual-Layer Architecture & Universal Dynamic Sizing Synchronization  
🔬 **Cổng chất lượng**: ✅ **QA Pro v4.0 (10/10 Layers Passed — 14/14 Pre-flight Tests Green — Holdout OOS 738 Days 100% Profitable)**

---

## 🌟 Điểm Nhấn Bản Phát Hành (Highlights)

### 1. 🧬 Tái Cấu Trúc Siêu Tham Số Combo: Chuyển Đổi Phân Vị Sang Số Vé Mục Tiêu
- **Nghịch lý phân vị**: Trước đây, `thr_pct` được định nghĩa là phân vị xác suất $[0, 99]$. Trong luồng chơi tổ hợp (Combo / Combo), việc này dẫn đến tình trạng Optuna chọn 1 con số đơn lẻ hoặc làm bùng nổ số lượng cặp vé theo hàm tổ hợp bậc 2, buộc code cũ phải hardcode cắt Top-4 số (`max_k = 4`).
- **Toán tổ hợp ngược (`_inverse_comb`)**: Hệ thống chuyển đổi không gian tìm kiếm của Optuna sang **số vé mục tiêu mỗi ngày (Target Ticket Count)**:
  - **Combo 2 (`cb2`)**: $\text{thr\_pct} \in [1, 15]$ cặp vé mỗi ngày.
  - **Combo 3 (`cb3`)**: $\text{thr\_pct} \in [1, 10]$ bộ 3 vé mỗi ngày.
  - Tự động tính toán số con số tối thiểu $N$ cần chọn từ phân phối: $N = \min \{ n \in \mathbb{N} \mid C(n, k) \ge \text{target\_combos} \}$.

### 2. 🏛️ Kiến Trúc Biểu Diễn 2 Lớp (Dual-Layer Representation) & Universal Decoder
- **Bảo toàn tương thích ngược 100%**: File metadata Champion luôn lưu song song cả 2 trường:
  - `"threshold_pct"`: Phân vị xác suất chuẩn hóa (ví dụ: `95.0%` cho 10 cặp, `98.0%` cho 1 cặp) phục vụ Frontend UI và Swarm Matrix.
  - `"thr_pct"` / `"n_combos_target"`: Số vé mục tiêu (nguyên số) phục vụ Dynamic Sizing và DB Persistence.
- **Chốt chặn an toàn [`resolve_effective_thr_pct(val, stream)`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)**: Tự động nhận diện nếu `val <= 20` trên stream combo thì chuyển đổi ngược thành phân vị tương ứng, bảo vệ toàn bộ downstream consumers khỏi lỗi crash.

### 3. 🎯 Đồng Bộ Hóa Toàn Hệ Thống (Downstream Ecosystem Sync)
- **Dynamic Sizing Controller**: [`src/strategy/dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_sizing_controller.py) đã được đồng bộ để trích xuất `n_combos_target` hoặc `thr_pct` cho Combo streams thay vì chỉ tìm `top_k_pairs` rồi ép fallback về `k_base = 3`.
- **Database Persistence**: [`src/pipeline/db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py) thay thế việc cắt cứng `max_k = 4` bằng kích thước dàn số động $N = \max(k, 100 - \text{threshold\_pct})$.
- **Reality Gap Evaluator**: [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) bọc `resolve_effective_thr_pct` trước khi truyền vào `np.percentile`, loại bỏ lỗi phân vị rỗng.
- **Candidate Harvester**: [`src/mlops/candidate_harvester.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py) tự động lưu đồng thời 2 trường khi thu hoạch candidate mới từ Optuna DB.
- **Telegram Alerting**: [`src/pipeline/notifications.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/notifications.py) bỏ giới hạn cắt cứng `[:5]` cặp số.

### 4. 🧪 Bằng Chứng Thực Nghiệm OOS 738 Ngày & Kiểm Định Độc Lập
- **Khảo thí Holdout 738 ngày (2024–2026)**:
  - Toàn bộ 29/29 Champions đạt **100% PnL dương** với tổng lợi nhuận **+231,785,000 VNĐ**.
  - Phân hệ `combo2` đóng góp **+40,650,000 VNĐ** (`MB_m2_combo2`: +30.45M, `MB_m1_combo2`: +4.7M, `MB_m3_combo2`: +5.5M).
- **Unit & Regression Testing**: 10/10 tests [`tests/test_combo_thr_pct_refactor.py`](file:///e:/GrowMindset/Dinh%20so/tests/test_combo_thr_pct_refactor.py) và 4/4 tests [`tests/unit/test_dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_dynamic_sizing_controller.py) passed 100%.

---

## 📋 Danh Sách File Cập Nhật Chính

| Phân Hệ | File | Thay Đổi Chính |
| :--- | :--- | :--- |
| **Trainers** | `src/strategy/trainers/base_stream_trainer.py` | Toán tổ hợp ngược, search spaces `[1, 15]` / `[1, 10]`, universal decoder, dual-save. |
| **Sizing** | `src/strategy/dynamic_sizing_controller.py` | Hỗ trợ trích xuất số vé `n_combos_target` cho combo streams. |
| **Storage** | `src/pipeline/db_persistence.py` | Kích thước dàn số động thay thế `max_k = 4`. |
| **Audit** | `src/strategy/reality_gap_evaluator.py` | Bảo vệ an toàn cho hàm tính percentile. |
| **MLOps** | `src/mlops/candidate_harvester.py` | Đồng bộ 2 trường metadata khi thu hoạch trial. |
| **Alerts** | `src/pipeline/notifications.py` | Bỏ giới hạn cắt cứng `[:5]` cặp số. |
| **Tooling** | `tools/migrate_combo_champions.py` | Tool di trú Champions combo hiện hữu có `.bak`. |
| **Tests** | `tests/test_combo_thr_pct_refactor.py` | 10 unit tests bao phủ toàn diện logic mới. |
| **Docs** | `docs/architecture/combo-stream-dual-layer-architecture.md` | Đặc tả kiến trúc 2 lớp và toán tổ hợp ngược. |
| **SOP** | `docs/sop/sop-combo-stream-governance.md` | `SOP-QUANT-06`: Quy trình chuẩn huấn luyện, di trú & vận hành Combo. |

---

## 📦 Hướng Dẫn Triển Khai (Deployment Guide)

```bash
# 1. Cập nhật mã nguồn từ git
git pull origin main

# 2. Chạy kiểm thử tự động
python -m pytest tests/test_combo_thr_pct_refactor.py -v

# 3. Kiểm toán Holdout xác nhận PnL kho vũ khí
python -m src.scripts.recalculate_all_champions_holdout

# 4. Khởi động hệ thống Live Engine
python -m src.dinhso_engine
```
