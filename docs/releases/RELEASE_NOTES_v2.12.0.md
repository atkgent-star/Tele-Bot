# Release Notes - Định Số v2.12.0

**Ngày phát hành:** 2026-09-04  
**Tên phiên bản:** *ML Evolution Stage 2 & 3, Closed-Loop MLOps v3.1 & Council Bug Hardening*  
**Phân loại:** Minor Release (`v2.11.0` → `v2.12.0`)

---

## 🌟 Điểm Nhấn Phiên Bản (Highlights)

Phiên bản **v2.12.0** đánh dấu bước hoàn thiện toàn diện của chu kỳ **ML Evolution Engine (Stage 2 & 3)** kết hợp cùng quy trình **Closed-Loop MLOps v3.1 (Gene Deduplication)** và đợt rà soát lỗi toàn diện từ **Hội Đồng ABI (Council Bug Audit)**:
- **100% Quality Gate Green:** 298/298 Unit Tests Passed, Frontend Vite Build Exit Code 0, 0 vi phạm Taxonomy.
- **Khôi phục hoàn toàn Partitioning & Vault Rotation:** Vá lỗi chí mạng `generate_manifest()` thiếu `return` gây tê liệt trượt phân vùng The Vault.
- **Thanh lọc toàn diện Models Champion:** Loại bỏ hoàn toàn các Gene trùng lặp, cách ly Champion âm vốn, và chuẩn hóa đồng bộ thang xác suất Sniper (`p_abs`).

---

## 🛠️ Chi Tiết Các Thay Đổi (Changelog Detail)

### 1. Closed-Loop MLOps v3.1 & Gene Deduplication
- **`tools/champion_dedup.py`:** Công cụ tự động quét ma trận Gene, phát hiện các mô hình trùng lặp hoặc sao chép trọng số (cosine similarity $\ge 0.95$).
- **Retirement Quarantine:** Di dời an toàn các model mồ côi, duplicate và âm vốn vào `models_champion/retired/`, chỉ giữ lại các Champion tinh hoa có EV dương.
- **Bổ sung `m3_combo2` vào CIO Advisor:** Thiết lập `p_abs = 0.2000` (ngưỡng 3.5x ngẫu nhiên) đồng bộ với `m1_combo2` và `m2_combo2`.

### 2. Sửa Lỗi Toàn Diện (Hội Đồng ABI Bug Audit)
- **BUG-C1 (Critical):** Thêm `return manifest` vào `PartitionGuardedLoader.generate_manifest()` trong [`src/data/partition_loader.py`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py), giải quyết lỗi `TypeError: 'NoneType' object is not subscriptable` trong `MonthlyVaultRotator`.
- **BUG-M1:** Tích hợp bộ lọc chuẩn hóa đơn vị `p_abs > 1.0` (tự động chia 100 nếu bị ghi nhầm dạng phần trăm 0–100) trong [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py), loại bỏ nguy cơ "mãi mãi không phát lệnh".
- **BUG-M3:** Chuẩn hóa tên luồng M3 On-The-Fly (`top_2` → `top2`, `match_2` → `match2`) tại nguồn lưu Database trong [`src/pipeline/db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py), chấm dứt hiện tượng lệch tên `m3_top_2`.
- **BUG-H1 & H2:** Cập nhật 2 bài kiểm thử trong `tests/unit/test_gene_sniper_compliance.py` để hỗ trợ dải phân vị `[97, 98, 99]` và nạp override biến môi trường cho kiểm định tất định.
- **BUG-H3:** Đồng bộ test case `test_solve_top3_center_digit_expansion` theo đúng thiết kế Sniper (chọn lọc tối đa 2 tâm Center_Digit xuất sắc nhất, không bao dàn 10 tâm để bảo toàn ROI).
- **BUG-H4:** Đồng bộ toàn bộ các test kiểm tra tỷ lệ Payout (`test_audit_champion_gene.py`, `test_ml_audit_hub_integration.py`, `test_pre_sprint51_verification.py`) khớp 100% với đơn vị K VND của `payout_config.json`.

### 3. Đóng Gói Cloud GPU Hub & Bảo Vệ Payload
- Đóng gói dữ liệu huấn luyện `dinhso_core.zip` với dung lượng **46.59 MB** (đáp ứng trần an toàn < 500 MB).
- Tự động dọn dẹp và VACUUM cơ sở dữ liệu trước khi nén.
- Xác nhận kết nối API thông suốt tới server Cloud GPU Hub (`127.0.0.1:8090`).

---

## 📋 Bảng Đối Soát Trạng Thái Kiểm Định

| Tiêu chí | Trạng thái | Đạt được |
|---|---|---|
| **Unit Test Suite** | 🟢 PASSED | 298 Passed / 1 Skipped / 0 Failed (23.7s) |
| **Frontend Production Build** | 🟢 PASSED | 2,370 modules transformed, exit code 0 (3.54s) |
| **Taxonomy Guard** | 🟢 PASSED | 0 từ ngữ nhạy cảm vi phạm quy chuẩn pháp lý |
| **Cloud Train Payload Guard** | 🟢 PASSED | 46.59 MB $\ll$ 500 MB trần cứng |
| **Database Integrity** | 🟢 PASSED | Chuẩn hóa 11 model signals cho phiên 2026-09-04 |

---

## 🚀 Hướng Dẫn Triển Khai (Deployment Guide)

1. **Khởi động Backend:**
   ```powershell
   python src/dinhso_engine.py
   ```
2. **Khởi động Frontend Dashboard:**
   ```powershell
   npm --prefix src/frontend_app run dev
   ```
3. **Chạy suy luận định kỳ (nếu cần thủ công):**
   ```powershell
   python src/scripts/ml_inference_runner.py
   ```
