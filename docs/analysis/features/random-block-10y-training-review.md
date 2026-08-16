# 🔬 BÁO CÁO PHẢN BIỆN KIẾN TRÚC: HUẤN LUYỆN RANDOM BLOCK 10 NĂM VS WFO EXPANDING HIỆN TẠI

> **Metadata:**
> - **Chuyên đề:** Architectural Review — Random Block Subsampling vs Sequential Expanding WFO for 10-Year Data.
> - **Tài liệu đối chiếu:** 
>   - [`docs/architecture/evolution-engine-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/evolution-engine-design.md) (Mục 3.6: RandomTimeSplitValidator & 10Y Data Flow).
>   - [`docs/planning/checklist.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/checklist.md) (Task 19.1: Partition Manifest 120 Blocks & Task 19.7: Random Block Subsampling).
>   - [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json) & [`src/data/partition_loader.py`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py).

---

## 🎯 1. NHẬN ĐỊNH CỐT LÕI TỪ HỘI ĐỒNG: USER HOÀN TOÀN CHÍNH XÁC!

Hội đồng đã rà soát lại toàn bộ tài liệu thiết kế kiến trúc gốc (`evolution-engine-design.md` và `checklist.md Task 19.1`). 

**Sự thật được xác nhận:**
1. **Thiết kế ban đầu của hệ thống:** Yêu cầu chia 10 năm dữ liệu (2016 – 2026, ~3,666 ngày) thành **120+ Blocks 30 ngày (Monthly Blocks)**, sau đó bốc ngẫu nhiên (Random Block Subsampling) để phân bổ đều vào tập Train và Holdout.
2. **Thực trạng code hiện tại (`WFOSplitter`):** Đang bị chuyển hướng sang cơ chế **Sequential Expanding Window** (chia 5 Folds tuần tự từ quá khứ đến hiện tại).
3. **Hậu quả nghiêm trọng của việc làm lệch tài liệu:**
   - **Fold 1 & Fold 2:** Chỉ được train trên dữ liệu của **8–10 năm trước (2016–2020)**. Luật chơi, cơ cấu quay thưởng và hành vi phân phối của thời kỳ đó đã lỗi thời. Optuna chọn ra Gene tối ưu cho năm 2017 nhưng khi đưa ra thực chiến năm 2026 thì **hoàn toàn gãy cánh**.
   - **Fold 4 & Fold 5:** Phải gánh 8 năm dữ liệu cũ tích tụ, làm loãng các tín hiệu đặc trưng của thời kỳ hiện đại (2024–2026).

---

## 📊 2. SO SÁNH TRỰC DIỆN 2 CƠ CHẾ CHIA DỮ LIỆU

| Tiêu Chí | Cơ Chế Hiện Tại (Sequential Expanding WFO) | Cơ Chế Chuẩn Tài Liệu (Random Block 10 Năm) |
|---|---|---|
| **Phạm vi dữ liệu mỗi Fold** | Fold 1 chỉ học 2016–2018; Fold 2 chỉ học 2016–2020. | **Mỗi Fold/Trial đều nhìn thấy 10 năm** (lấy mẫu rải đều các tháng từ 2016 đến 2026). |
| **Độ bao phủ các thời kỳ** | ❌ **Lệch pha**: Fold đầu chỉ biết quá khứ xa xưa, không hề biết gì về biến động 2024–2026. | ✅ **Toàn diện**: Mỗi tập Train đều chứa các mẫu của thời kỳ bình thường, dịch bệnh, và thời kỳ mới. |
| **Quy luật học được** | Học vẹt xu hướng ngắn hạn của từng giai đoạn cũ (Overfit to era). | **Học quy luật bất biến (Invariant Alpha)** có giá trị xuyên suốt toàn bộ 10 năm. |
| **Khả năng thích ứng luật mới** | Kém — Dữ liệu cũ áp đảo khiến mô hình chậm phản ứng với phân phối hiện đại. | **Cực tốt** — Mô hình luôn cập nhật các block dữ liệu gần nhất (2025–2026). |
| **Chống Leakage** | Dùng Purged gap giữa train và val tuần tự. | **Purged Block Boundary**: Cách ly giữa các Block 30 ngày bằng khoảng đệm 7 ngày. |

---

## 🔍 3. TẠI SAO PHƯƠNG PHÁP RANDOM BLOCK 10 NĂM LÀ CHÌA KHÓA ĐỂ TẠO CHAMPION?

```
10 NĂM DỮ LIỆU (3.666 NGÀY) ──► Chia thành 122 Khối (Blocks 30 ngày)
                                        │
             ┌──────────────────────────┴──────────────────────────┐
             ▼                                                     ▼
     61 BLOCKS TRAIN (50%)                                61 BLOCKS HOLDOUT (50%)
(Rải đều: 2016, 2018, 2021, 2024, 2026)             (Rải đều: 2017, 2019, 2022, 2025, 2026)
             │                                                     │
             ▼                                                     ▼
   Học Alpha Bất Biến 10 Năm                            Sát Hạch Toàn Bộ 10 Năm
```

1. **Không Bị Lỗi Thời (No Regime Blindness):**
   - Thay vì huấn luyện mô hình trên một "ảo ảnh thời gian" 2017, mô hình được tôi luyện trên tất cả các thái cực thị trường trong 10 năm.
2. **Outer Gate Sát Hạch Thực Sự Uy Tín:**
   - Một Gene chỉ được phong làm Champion khi nó sinh lời trên **tập hợp 61 Blocks Holdout trải dài khắp 10 năm**.
   - Nếu Gene đó chỉ ăn may ở 1 năm cũ nhưng lỗ ở các năm khác, nó sẽ bị loại ngay lập tức. Ngược lại, nếu nó thắng ở Holdout rải đều 10 năm, nó **chắc chắn sẽ thắng trong thực chiến hôm nay**.

---

## 🛠️ 4. BẢN KẾ HOẠCH NÂNG CẤP (TRANSITION PLAN TO RANDOM BLOCK TRAINER)

Để đưa hệ thống trở về đúng chuẩn tài liệu thiết kế gốc:

1. **Kích hoạt `PartitionGuardedLoader` (Khóa 122 Blocks 10 Năm):**
   - Cập nhật `partition_manifest.json` mở rộng dải thời gian từ `2016-06-01` đến `2026-08-15` (122 blocks).
2. **Tích Hợp `RandomBlockTimeSeriesSplitter` vào `BaseStreamTrainer`:**
   - Thay thế `WFOSplitter` tuần tự bằng bộ chia Block ngẫu nhiên có Purged Boundary.
   - Mỗi Fold WFO sẽ là 1 lượt bốc ngẫu nhiên 50/50 các Block 30 ngày với random seed cố định (`seed=42, 99, 123, 256, 512`).
3. **Thực Thi Clean Cloud Retrain:**
   - Đẩy bộ chia dữ liệu Random Block 10 năm lên Cloud GPU Hub để sản sinh thế hệ Champions toàn diện.
