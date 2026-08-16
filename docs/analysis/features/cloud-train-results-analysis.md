# Phân Tích Kết Quả Cloud Training (WFO v1 Shards)

## 1. Tóm Tắt Kịch Bản (Executive Summary)
Tiến trình Cloud Training được chia thành 3 Shards (cụm máy chủ) chạy song song bằng Kaggle/Google Colab, chuyên giải quyết bài toán WFO (Walk-Forward Optimization) cho nhiều luồng (stream) khác nhau. 

- **Tổng số lượt lai tạo (Trials)**: ~7,882 trials.
- **Gene bị đào thải**: > 23,400 genes (lưu trong Cemetery).
- **Thành quả**: Shard 3 đã bẻ khóa thành công và tìm ra **1 Champion Mới** cho hệ thống: `MB_m1_combo2` với mức lợi nhuận (Win PnL) là +337.

## 2. Chi Tiết Các Shard (Shard Analysis)

### 2.1. Shard 1 (74d1) - Thất bại
- **Nhiệm vụ**: Phụ trách các luồng `match2` và `top2` (Module 1 & 2).
- **Khối lượng**:
  - `m1_match2`: 971 trials
  - `m1_top2`: 873 trials
  - `m2_match2`: 811 trials
  - `m2_top2`: 920 trials
- **Kết quả**: Đào thải 8,175 genes. Không tìm thấy Champion nào vượt qua Outer Gate. Lý do đào thải chủ yếu vì không thỏa mãn Drawdown.

### 2.2. Shard 2 (79dc) - Thất bại
- **Nhiệm vụ**: Phụ trách các luồng cực khó: `top3` (Module 1 & 2).
- **Khối lượng**:
  - `m1_top3`: 228 trials
  - `m2_top3`: 229 trials
- **Kết quả**: Đào thải 6,788 genes. Bài toán dự đoán Top 3 có không gian tìm kiếm (Search Space) quá khó, tỷ lệ Hit thấp nên Optuna không thể tìm ra gene nào có lãi trong ngân sách thời gian cho phép.

### 2.3. Shard 3 (f11a) - Thành Công Đột Phá!
- **Nhiệm vụ**: Phụ trách luồng `combo2` (Combo 2) (Module 1 & 2).
- **Khối lượng**:
  - `m1_combo2`: 1,898 trials
  - `m2_combo2`: 1,873 trials
- **Kết quả**: 
  - Đào thải 8,480 genes.
  - **Sản sinh 1 Champion**: `MB_m1_combo2_win_337_6605ecfa11e7.json`
  - Đã đóng gói đầy đủ các meta-data đi kèm:
    - File Calibration
    - File Encode Maps
    - File Equity Curve (Đường cong tài sản)
    - XAI Importance (Tầm quan trọng của tính năng)
    - Ngưỡng tối ưu (Threshold)

## 3. Chẩn Đoán & Insight (Diagnostics)

1. **Hiệu năng của Optuna Database**: Việc chia nhỏ SQLite ra thành các database theo stream (`optuna_wfo_m1_match2.db`, `optuna_wfo_m1_combo2.db`) đã hoạt động cực kỳ hoàn hảo. Không xảy ra Database Lock (SQLite concurrency issues) trên Cloud.
2. **Khó khăn của bài toán Top 3**: Shard 2 chạy quá chậm (chỉ đạt ~200 trials mỗi model so với ~1800 trials của Shard 3). Điều này cho thấy tài nguyên bị kẹt ở khâu tính toán Combo/Top3.
3. **Thành tựu Combo 2**: Việc `m1_combo2` (Ensemble Thống Kê cơ bản) vượt trội hơn `m2_combo2` (Cá nhân hóa VLTK) cho thấy: Trong dự báo Combo 2, quy luật thống kê thị trường (Macro) mạnh mẽ hơn các yếu tố cá nhân hóa ngũ hành (Micro).

## 4. Bước Tiếp Theo (Action Items)
- [ ] Move/Promote Champion `MB_m1_combo2_win_337_6605ecfa11e7.json` từ thư mục `models/cloud_artifacts/.../models_champion` ra thư mục `models_champion` chính của hệ thống.
- [ ] Merge các database Optuna từ 3 Shard về máy Local (nếu muốn học tiếp Memory).
- [ ] Áp dụng Bug Fix (Bug 1 - Kelly PnL) vừa sửa xong vào code chạy Cloud để các lần huấn luyện tiếp theo trên Kaggle/Colab không bị chém nhầm gene.
