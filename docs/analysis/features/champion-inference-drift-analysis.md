# Phân Tích Chuyên Sâu: Cơ Sở Lựa Chọn Champion & Nguyên Nhân Lệch Số Giữa Hai Lần Chạy Inference

> **Metadata**  
> - **Chủ đề**: Điều tra cơ chế nạp Champion và nguyên nhân tạo ra 2 bộ số khác nhau (18h49 tối 23/09 vs 06h49 sáng 24/09)  
> - **Ngày phân tích**: 2026-09-24  
> - **Trạng thái**: Hoàn tất điều tra nguyên nhân gốc rễ (Root Cause Identified)  
> - **Liên kết hệ thống**: [ModelRegistry](file:///e:/GrowMindset/Dinh%20so/src/mlops/model_registry.py), [HubClient](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py), [PostPromoteHook](file:///e:/GrowMindset/Dinh%20so/src/mlops/post_promote_hook.py), [FeatureBuilding](file:///e:/GrowMindset/Dinh%20so/src/pipeline/feature_building.py)

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

- **Câu hỏi 1: Có phải Cloud Train đã tìm ra Champion tốt hơn nên sinh ra bộ số mới vào sáng nay?**  
  👉 **HOÀN TOÀN KHÔNG.** Không có bất kỳ Champion mới nào được thăng hạng (promoted) từ Cloud. Bản thân `AutonomousPipeline` khi kiểm định Shard 5 từ Cloud đã xác nhận `promoted_count == 0`. Con số "Promoted: 35" trong log của `hub_client.py` thực chất là các file cấu hình `a_allocator_YYYYMMDD.json` (từ cache local bị đóng gói nhầm lên Cloud rồi tải ngược về).
- **Câu hỏi 2: Hệ thống chạy inference trên những Champion nào?**  
  👉 Cả hai lần chạy (18h49 tối qua và 06h49 sáng nay) đều sử dụng **chính xác cùng một bộ 6 Champion Models** (đã được phong hiệu từ ngày 05/09/2026 và vượt qua kiểm định an toàn của Viện Kiểm Sát).
- **Câu hỏi 3: Vậy tại sao cùng Champion lại cho ra 2 bộ số khác nhau?**  
  👉 **Do Trôi Cửa Sổ Tính Đặc Trưng (Temporal Rolling Window Drift)** trong `build_inference_features()` khi bước qua ranh giới nửa đêm (00:00) và việc tiến trình nền `post_promote_hook` tính lại ngưỡng `P_abs` lúc 06:48 sáng, làm thay đổi 92/264 cột ma trận đặc trưng đầu vào của mô hình.

---

## 2. Bảng Đối Soát Champion Models Đang Vận Hành (Production Inventory)

Hệ thống quản trị mô hình qua `ModelRegistry.load_latest_model()` kết hợp cổng an toàn `_is_audit_safe()`. Danh sách Champion thực tế được nạp vào RAM cho cả 2 thời điểm:

| Phân hệ (Stream) | Tên file Champion thực tế (.json) | Ngày sinh | Trạng thái Viện Kiểm Sát (Audit Gate) |
| :--- | :--- | :--- | :--- |
| **m1_match2** | `MB_m1_match2_win_337_0392_m1_match2.json` | 2026-09-05 | ✅ `production_safe: True` *(Bản win_588 và win_538 bị loại bỏ do tạch Audit)* |
| **m2_match2** | `MB_m2_match2_win_15_0129_m2_match2.json` | 2026-09-05 | ✅ `production_safe: True` |
| **m3_match2** | `MB_m3_match2_win_51_0225_m3_match2.json` | 2026-09-05 | ✅ `production_safe: True` *(Bản win_104 và win_207 bị loại bỏ do tạch Audit)* |
| **m1_combo2** | `MB_m1_combo2_win_0_0012_m1_combo2.json` | 2026-09-05 | ✅ `production_safe: True` |
| **m2_combo2** | `MB_m2_combo2_win_1410_0318_m2_combo2.json` | 2026-09-05 | ✅ `production_safe: True` |
| **m3_combo2** | `MB_m3_combo2_win_0_0037_m3_combo2.json` | 2026-09-05 | ✅ `production_safe: True` |
| **a_allocator** | `MB_a_allocator_v2_threshold.json` | Huấn luyện định kỳ | ✅ Quản trị rủi ro phân bổ vốn |

> **Khẳng định**: Trọng số mô hình (weights) và cây quyết định của 6 Champion trên **hoàn toàn cố định 100%** giữa hai lần chạy.

---

## 3. Điều Tra Thực Nghiệm: Tái Hiện Kết Quả Hai Lần Chạy

Bằng cách truy xuất trực tiếp 2 file bộ nhớ đệm ma trận đặc trưng (Feature Cache Parquet) được lưu trong `cache/features/`:

### Lần 1: Chạy lúc 18h47 tối 23/09 (Cache: `d35a4017f4f865e1fcdcb677fb09634d`)
Nạp file cache này vào 6 Champion Models, kết quả đầu ra:
- **m1_match2**: **29** (52.87%), **96** (52.59%), **22** (52.53%), **76** (52.34%)  
  ➔ Khớp chính xác danh sách Telegram: `M1: 29, 96, 22, 76` (Top Pick: 29)
- **m1_combo2**: **10** (54.27%), **85** (53.66%)  
  ➔ Khớp chính xác cặp Sniper: `[10-85]`
- **m2_match2**: **46** (50.58%), **66** (50.54%)  
  ➔ Khớp chính xác danh sách Telegram: `M2: 46, 66`
- **m2_combo2**: **99, 90, 94, 85, 72**  
  ➔ Ghép tổ hợp $C(5, 2) = 10$ cặp: `[99-90], [99-94], [99-85], [99-72], [90-94], [90-85], [90-72], [94-85], [94-72], [85-72]`
- **m3_match2**: **92** (53.43%), **75** (53.12%)  
  ➔ Khớp chính xác danh sách Telegram: `M3: 92, 75`

### Lần 2: Chạy lúc 06h48 sáng 24/09 (Cache: `cef70b3459bb6365ee8fef6ad08b34d3`)
Nạp file cache này vào cùng 6 Champion Models, kết quả đầu ra:
- **m1_match2**: **31** (51.75%), **12** (51.75%), **49** (51.56%) ➔ Top Pick nhảy sang 31
- **m1_combo2**: **86** (58.65%), **10** (57.51%) ➔ Cặp Sniper `[86-10]`
- **m2_match2**: **64** (50.61%), **46** (50.58%)
- **m2_combo2**: **04, 95, 09, 85, 77** (10 cặp)
- **m3_match2**: **83** (54.47%), **86** (54.14%)
- **m3_combo2**: **78** (51.90%), **26** (51.15%)

---

## 4. Nguyên Nhân Gốc Rễ Khiến Dữ Liệu Đầu Vào Bị Lệch (Root Cause)

So sánh giữa hai file ma trận đặc trưng cho thấy **92 trên tổng số 264 cột đặc trưng** có giá trị bị thay đổi:

```
Tên cột đặc trưng biến động:
- m2_071f337bdebd6ee8_BZ-Time_lag1
- m2_071f337bdebd6ee8_BZ-Time_lag2
- m2_071f337bdebd6ee8_BZ-Time_lag3
- m2_23f6e16e2ec119c5_BZ-Personal_sinh_count / khac_count
...
```

### Cơ chế gây lỗi:
1. **Lỗi trôi ngày động (`datetime.now()` Rolling Drift)**:
   Trong file `src/pipeline/feature_building.py` (dòng 17):
   ```python
   start_date_infer = (dt.datetime.now() - dt.timedelta(days=30)).strftime('%Y-%m-%d')
   ```
   - Khi chạy lúc **18h47 tối 23/09**: `datetime.now()` là ngày 23/09 ➔ Cửa sổ 30 ngày lấy từ `2026-08-24`.
   - Khi chạy lúc **06h48 sáng 24/09**: Đồng hồ hệ thống đã bước qua 00:00 sang ngày 24/09 ➔ Cửa sổ 30 ngày bị tịnh tiến lên `2026-08-25`.
   Việc trượt mốc bắt đầu thêm 1 ngày đã làm dịch chuyển toàn bộ các biến trễ (Lag 1, 2, 3) và tần suất tương tác ngũ hành sinh/khắc của ngày dự báo, biến ma trận đặc trưng thành một tập dữ liệu khác.
2. **Kích hoạt ngầm không kiểm soát từ `post_promote_hook`**:
   Tiến trình Cloud Polling tải Shard 5 về, dù không có Champion mới nhưng `hub_client.py` vẫn gọi `run_post_promote_hook`. Hook này chạy qua stage `cio_update` tính lại ngưỡng `P_abs` và stage `inference` tự động kích hoạt `ml_inference_runner`, làm phát sinh lượt chạy đè ngoài ý muốn.

---

## 5. Kết Luận & Khuyến Nghị

1. **Về mặt nghiệp vụ**:
   Bộ số được tạo lúc **18h49 PM ngày 23/09 (Top Pick 29)** là **bộ số chuẩn xác duy nhất** để thực hiện Allocate cho ngày 24/09. Nó được tính toán ngay sau khi nạp đầy đủ kết quả quay thưởng ngày 23/09, bảo toàn đúng cửa sổ ngữ cảnh lịch sử liền kề.

2. **Về mặt kỹ thuật**:
   - Cần bổ sung điều kiện chặn trong `hub_client.py`: Chỉ khi nào `promoted_count > 0` và model thực sự thuộc danh mục Stream Models thì mới cho phép kích hoạt `post_promote_hook`.
   - Chặn tuyệt đối việc gửi Telegram và ghi đè database trong các lượt chạy phụ/ngầm buổi sáng nếu ngày hôm đó đã có tín hiệu chốt từ chu trình 18h40.
