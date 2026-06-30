# Sprint 24 - Phase 2: Feature Engineering & Parquet Migration

**Metadata:**
- **Mục tiêu:** Xây dựng siêu đặc trưng (Meta-Features) cho XGBoost từ Metadata Huyền học, xử lý Khung 3 Ngày (Lagged Features), và tối ưu MLOps với Parquet.
- **Tiền quyết:** Phase 1 (M1, M2, M3 Metadata Output) đã hoàn thành. Tử Vi Offline Batch đã hoàn thành.

---

## 1. Bản Chất Sự Thay Đổi (Kiến Trúc)

> **Mô hình Hybrid Storage (OLTP vs OLAP):**
> - **SQLite (`dinhso.db`):** Đóng vai trò OLTP (Lưu trữ giao dịch thô). Mỗi ngày lưu đúng 1 bản ghi tín hiệu. Tuyệt đối không ghi đúp dữ liệu (Khung 3 ngày) vào SQLite để tránh rác DB.
> - **Parquet (`docs/data/*.parquet`):** Đóng vai trò OLAP (Data Warehouse cho ML). Nén toàn bộ SQLite sang định dạng columnar giúp tốc độ train XGBoost tăng 50x.

---

## 2. Nâng Cấp Feature Matrix (Siêu Đặc Trưng)

### 2.1. Tính năng Trễ (Lagged Features) cho M3 - Áp dụng "Khung 3 Ngày"
Thay vì gộp chung (Union), ta chẻ tín hiệu của 1 Engine thành 3 cột riêng biệt dựa trên độ trễ của tín hiệu gốc. Điều này giúp XGBoost phân biệt được tín hiệu mới báo (Lag 1) và tín hiệu sắp hết hạn (Lag 3).

| Cột Feature | Ý nghĩa | Trọng số (AI tự học) |
|-------------|---------|-----------------------|
| `m3_{engine}_lag1` | Có mặt trong tín hiệu phát ra từ T-1 (Ngày 1 của Khung) | Thường |
| `m3_{engine}_lag2` | Có mặt trong tín hiệu phát ra từ T-2 (Ngày 2 của Khung) | Vừa |
| `m3_{engine}_lag3` | Có mặt trong tín hiệu phát ra từ T-3 (Ngày cuối Khung) | Cao (nếu thường xuyên rơi lại) |

### 2.2. Xử lý Sinh/Khắc cho M2 (Personal Signals)
Trích xuất từ Metadata sinh ra ở Phase 1:
- `m2_personal_sinh_count`: Đếm tổng số con số có tag `SinhXuat` hoặc `SinhNhap` trong ngày.
- `m2_personal_khac_count`: Đếm tổng số con số có tag `KhacXuat` hoặc `KhacNhap` trong ngày.
- `m2_personal_hit_rate_3d`: Tần suất trúng giải của rổ cá nhân trong 3 ngày qua (Tạo quán tính tâm lý).

### 2.3. Bổ sung Tử Vi (Ziwei)
Kéo 14 Chính tinh của Tử Vi từ `regional_astro_cache` vào làm Feature (VD: `ziwei_TuVi_TienTrach: 1`).

---

## 3. Trình Tự Thực Thi (Execution Plan)

| Bước | Hành động | Chi tiết |
|------|----------|----------|
| 1 | **Refresh M3 Data** | Chạy `generate_vltk_history.py` để quét lại 10 năm dữ liệu M3, ép nó lưu định dạng mới (Dict có Metadata) thay vì List cũ. |
| 2 | **Data Export** | Tạo `src/scripts/export_to_parquet.py`. Viết hàm dump 3 bảng: `table_vltk_signals` (M3), `table_user_vltk_signals` (M2) và `regional_astro_cache` (Astro/Ziwei) sang `.parquet`. Tránh kẹt RAM bằng Pandas `read_sql`. |
| 3 | **Feature Engineer (Part 1)** | Sửa `feature_engineer.py`: Chuyển logic đọc DB sang đọc file `.parquet`. |
| 4 | **Feature Engineer (Part 2)** | Sửa `feature_engineer.py`: Code logic biến đổi Lag1, Lag2, Lag3 cho các tín hiệu M3 **VÀ CẢ M2**. **Lưu ý AI (Chống Data Leakage):** Phải shift dựa trên mảng Index của các ngày có thực (sorted dates). Riêng biến `hit_rate_3d` CẦN PHẢI DÙNG `hit_count` của T-1, T-2, T-3 (Tuyệt đối không dùng `hit_count` của ngày T vì đó là nhìn trộm tương lai). |
| 5 | **Feature Engineer (Part 3)** | Sửa `feature_engineer.py`: Bóc tách Sinh/Khắc. Đối với Tử Vi, lặp qua mảng `palaces` trong JSON, lấy tên các Chính tinh (ví dụ: Tử Vi, Thiên Cơ) và ghép với tên Cung (ví dụ: Mệnh, Tài Bạch) để tạo cột nhị phân 0/1. |
| 6 | **Verification** | Chạy thử `train_all_streams.py` để xác nhận Data Pipeline Load nhanh < 5 giây và Feature Matrix không lỗi. |

---

## 4. Rollback Plan
- Trả lại file `feature_engineer.py` cũ từ Git / file backup nếu có lỗi tương thích.
- Bỏ qua các file `.parquet` (Xóa thủ công).
