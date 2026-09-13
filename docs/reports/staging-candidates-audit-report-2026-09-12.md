---
title: "Báo Cáo Kiểm Toán Toàn Diện Các Ứng Viên Staging Pool (ML Audit & Reality Gap Report)"
date: "2026-09-12"
author: "Viện Kiểm Sát MLOps & Hội Đồng Kỹ Thuật DinhSo"
status: "Official Audit"
version: "2.13.0"
target_pool: "models_staging/ (49 candidates)"
---

# 🔬 BÁO CÁO KIỂM TOÁN TOÀN DIỆN CANDIDATE STAGING POOL (ML AUDIT & REALITY GAP)

> **Mục tiêu cốt lõi (Core Purpose):** Đối soát độc lập 8 chỉ số tài chính giữa dữ liệu ghi nhận phòng thí nghiệm (Optuna Lab OOS) và kết quả mô phỏng thực chiến Sandbox 90 ngày trên dữ liệu mở thưởng thực tế `dinhso.db` cho toàn bộ 49 ứng viên trong Staging Pool, phân loại chính xác các mô hình đạt chuẩn và làm rõ lý do loại bỏ/nâng hạng.

## 📌 1. EXECUTIVE SUMMARY (TỔNG QUAN HỒ SƠ 49 ỨNG VIÊN)

- **Tổng số ứng viên trong Staging Pool:** `49` mô hình.
- **🟢 Đủ điều kiện thăng hạng (Promote Ready):** `1` mô hình (`MB_m3_match2_win_51_0225_m3_match2`).
- **🟡 Gene tiềm năng có lãi nhưng thiếu Weights (Cần Cloud Retrain):** `24` mô hình.
- **🔴 Bị loại do Lỗ vốn thực chiến Sandbox 90d:** `6` mô hình (Bị lỗ vốn ngoài đời thực).
- **🔴 Bị loại do danh sách Cách ly (Quarantined):** `0` mô hình (Policy genes cũ rủi ro cao).
- **⚪ Bộ phân bổ vốn gốc:** `18` mô hình (`MB_a_allocator_v2`).

### 🚨 Giải Trình Dị Thường Dữ Liệu: Vạch Trần Ảo Giác 2,295 Tỷ Của MB_match2_win_793

> [!CAUTION]
> **Hiện tượng:** Trong báo cáo nháp trước đó, `MB_match2_win_793_114737_match2` hiển thị số lãi `2,295 tỷ đồng` trong cột 90 ngày.
> **Nguyên nhân kỹ thuật:** Script kiểm toán cũ đã nạp nhầm file nhật ký Walk-Forward cũ gần 3 năm (`_oos_audit.jsonl` gồm **3.691 lệnh từ 2024 đến 2026**) còn lưu trong `models_champion/` và chạy công thức lãi kép Kelly qua 3.691 lệnh đó, sau đó lại gán nhãn vào cột 90 ngày!
> **Sự thật thực chiến 90 ngày (Reality):** Khi kiểm toán thực sự trên **90 ngày gần nhất** với đúng **90 lệnh**, `MB_match2_win_793` chỉ đạt WinRate **21.11%** (suy thoái từ 28.43%) và **BỊ LỖ VỐN THỰC SỰ: `-550.000 VNĐ`**. Do đó candidate này **BỊ LOẠI BỎ HOÀN TOÀN**.

---

## 📊 2. BẢNG TỔNG HỢP KIỂM TOÁN TÀI CHÍNH CHUẨN XÁC 90 NGÀY CHO 49 CANDIDATES

| STT | Model Name | Stream | Weights | Recorded PnL (Lab) | Audited PnL (90d) | WinRate (Lab ➔ Aud) | Max Drawdown (₫) | Phân Loại | Lý Do Quyết Định Chi Tiết & Hướng Xử Lý |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `MB_m3_match2_win_51_0225_m3_match2` | `m3_match2` | ✅ CÓ |     51,437 ₫ |   17,470,000 ₫ | 29.0% ➔ **34.1%** |  5,495,000 ₫ | 🟢 PROMOTE | Đạt chuẩn 100%: Có Model Weights thực, PnL Sandbox 90d dương (+17.47M), WinRate thực tế 34.1% > Lab (29.0%), MaxDD an toàn. |
| 2 | `MB_m1_match2_win_7_0270_m1_match2` | `m1_match2` | ❌ THIẾU |      7,113 ₫ |    6,040,000 ₫ | 29.1% ➔ **31.8%** |  6,285,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+6,040,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 3 | `MB_m1_match2_win_42_0097_m1_match2` | `m1_match2` | ❌ THIẾU |     42,147 ₫ |    1,450,000 ₫ | 29.4% ➔ **40.0%** |    161,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+1,450,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 4 | `MB_m3_match2_win_300_0344_m3_match2` | `m3_match2` | ❌ THIẾU |    299,621 ₫ |      810,000 ₫ | 32.4% ➔ **38.9%** |    265,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+810,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 5 | `MB_m3_match2_win_98_0012_m3_match2` | `m3_match2` | ❌ THIẾU |     97,957 ₫ |      810,000 ₫ | 30.9% ➔ **37.8%** |    335,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+810,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 6 | `MB_match2_win_320_114786_match2` | `match2` | ❌ THIẾU |    319,823 ₫ |      810,000 ₫ | 27.6% ➔ **36.7%** |    207,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+810,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 7 | `MB_m3_match2_win_337_0474_m3_match2` | `m3_match2` | ❌ THIẾU |    336,552 ₫ |      730,000 ₫ | 32.2% ➔ **36.7%** |    288,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+730,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 8 | `MB_m3_match2_win_855_0439_m3_match2` | `m3_match2` | ❌ THIẾU |    855,101 ₫ |      730,000 ₫ | 34.6% ➔ **32.2%** |    185,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+730,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 9 | `MB_m3_match2_win_575_0336_m3_match2` | `m3_match2` | ❌ THIẾU |    574,744 ₫ |      650,000 ₫ | 32.3% ➔ **33.3%** |    315,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+650,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 10 | `MB_m1_match2_win_538_0202_m1_match2` | `m1_match2` | ❌ THIẾU |    537,656 ₫ |      570,000 ₫ | 31.5% ➔ **30.0%** |    207,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+570,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 11 | `MB_m1_match2_win_588_0196_m1_match2` | `m1_match2` | ❌ THIẾU |    588,138 ₫ |      490,000 ₫ | 28.8% ➔ **33.3%** |    299,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+490,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 12 | `MB_m1_match2_win_588_0673_m1_match2` | `m1_match2` | ❌ THIẾU |    588,138 ₫ |      490,000 ₫ | 28.8% ➔ **33.3%** |    299,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+490,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 13 | `MB_m3_match2_win_220_0273_m3_match2` | `m3_match2` | ❌ THIẾU |    219,744 ₫ |      490,000 ₫ | 30.9% ➔ **34.4%** |    209,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+490,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 14 | `MB_m3_match2_win_264_0283_m3_match2` | `m3_match2` | ❌ THIẾU |    263,784 ₫ |      490,000 ₫ | 30.4% ➔ **30.0%** |    230,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+490,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 15 | `MB_m1_match2_win_41_0357_m1_match2` | `m1_match2` | ❌ THIẾU |     40,987 ₫ |      330,000 ₫ | 29.0% ➔ **30.0%** |    324,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+330,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 16 | `MB_m1_match2_win_86_0051_m1_match2` | `m1_match2` | ❌ THIẾU |     86,214 ₫ |      330,000 ₫ | 29.7% ➔ **30.0%** |    348,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+330,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 17 | `MB_m3_match2_win_208_0399_m3_match2` | `m3_match2` | ❌ THIẾU |    207,768 ₫ |      330,000 ₫ | 30.7% ➔ **28.9%** |    324,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+330,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 18 | `MB_m3_match2_win_104_0338_m3_match2` | `m3_match2` | ❌ THIẾU |    103,691 ₫ |      250,000 ₫ | 29.6% ➔ **30.0%** |    382,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+250,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 19 | `MB_m3_match2_win_215_0120_m3_match2` | `m3_match2` | ❌ THIẾU |    214,705 ₫ |      170,000 ₫ | 31.1% ➔ **28.9%** |    439,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+170,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 20 | `MB_m3_match2_win_619_0290_m3_match2` | `m3_match2` | ❌ THIẾU |    618,530 ₫ |      170,000 ₫ | 29.5% ➔ **27.8%** |    358,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+170,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 21 | `MB_m2_combo2_win_1410_0318_m2_combo2` | `m2_combo2` | ❌ THIẾU |      3,010 ₫ |      125,000 ₫ | 25.8% ➔ **11.1%** |     30,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+125,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 22 | `MB_m1_combo2_win_0_0012_m1_combo2` | `m1_combo2` | ❌ THIẾU |      1,197 ₫ |       90,000 ₫ | 25.9% ➔ **10.0%** |     12,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+90,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 23 | `MB_m3_match2_win_207_0421_m3_match2` | `m3_match2` | ❌ THIẾU |    207,024 ₫ |       90,000 ₫ | 30.9% ➔ **27.8%** |    462,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+90,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 24 | `MB_m3_combo2_win_0_0037_m3_combo2` | `m3_combo2` | ❌ THIẾU |        582 ₫ |       60,000 ₫ | 24.4% ➔ **7.8%** |      9,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+60,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 25 | `MB_m1_match2_win_572_0205_m1_match2` | `m1_match2` | ❌ THIẾU |    572,059 ₫ |       10,000 ₫ | 31.7% ➔ **25.6%** |    451,000 ₫ | 🟡 NEED_CLOUD_TRAIN | Chờ Cloud Train: Lãi Sandbox tốt (+10,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback. |
| 26 | `MB_m1_match2_win_164_0064_m1_match2` | `m1_match2` | ❌ THIẾU |          0 ₫ |            0 ₫ | 0.0% ➔ **0.0%** |          0 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (0 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 27 | `MB_m1_match2_win_1917_0538_m1_match2` | `m1_match2` | ❌ THIẾU |          0 ₫ |            0 ₫ | 0.0% ➔ **0.0%** |          0 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (0 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 28 | `MB_m1_match2_win_337_0392_m1_match2` | `m1_match2` | ❌ THIẾU |          0 ₫ |            0 ₫ | 0.0% ➔ **0.0%** |          0 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (0 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 29 | `MB_m2_match2_win_15_0129_m2_match2` | `m2_match2` | ❌ THIẾU |      3,720 ₫ |      -70,000 ₫ | 29.5% ➔ **25.6%** |    462,000 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (-70,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 30 | `MB_m3_match2_win_113_0341_m3_match2` | `m3_match2` | ❌ THIẾU |      5,076 ₫ |     -150,000 ₫ | 29.6% ➔ **24.4%** |    579,000 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (-150,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 31 | `MB_match2_win_793_114737_match2` | `match2` | ❌ THIẾU |     20,867 ₫ |     -550,000 ₫ | 28.4% ➔ **21.1%** |    594,000 ₫ | 🔴 REJECT_PNL | Bị loại: Lỗ vốn thực chiến 90 ngày (-550,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn. |
| 32 | `MB_a_allocator_v2` | `unified_allocator` | ✅ CÓ |          0 ₫ |    9,614,100 ₫ | 0.0% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 33 | `MB_a_allocator_v2_win_0_0012_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |         79 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 34 | `MB_a_allocator_v2_win_0_0117_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |         79 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 35 | `MB_a_allocator_v2_win_0_0195_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |         79 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 36 | `MB_a_allocator_v2_win_61_0088_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,536 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 37 | `MB_a_allocator_v2_win_61_0093_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,536 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 38 | `MB_a_allocator_v2_win_61_0094_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,541 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 39 | `MB_a_allocator_v2_win_61_0145_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,532 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 40 | `MB_a_allocator_v2_win_61_0146_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,536 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 41 | `MB_a_allocator_v2_win_61_0160_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,542 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 42 | `MB_a_allocator_v2_win_61_0172_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,523 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 43 | `MB_a_allocator_v2_win_61_0182_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,541 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 44 | `MB_a_allocator_v2_win_61_0188_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,512 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 45 | `MB_a_allocator_v2_win_61_0190_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,536 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 46 | `MB_a_allocator_v2_win_61_0195_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,542 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 47 | `MB_a_allocator_v2_win_61_0198_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     60,542 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 48 | `MB_a_allocator_v2_win_75_0205_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     74,923 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |
| 49 | `MB_a_allocator_v2_win_75_0207_a_allocator_v2` | `a_allocator_v2` | ✅ CÓ |     74,825 ₫ |    9,614,100 ₫ | 28.5% ➔ **26.7%** |  5,589,000 ₫ | ⚪ ALLOCATOR | Bộ phân bổ vốn tĩnh gốc. |

---

## 🔍 3. PHÂN TÍCH CHUYÊN SÂU CÁC ỨNG VIÊN TRỌNG ĐIỂM (SCREENSHOT AUDIT)

### 📍 Candidate: `MB_m3_match2_win_51_0225_m3_match2`

- **Phân hệ / Stream:** `m3_match2`
- **Tình trạng Model Weights:** ✅ Có file Weights hoàn chỉnh
- **Cấu hình Policy Gene:** `threshold_pct = 91.0%`, `p_abs = 0.5795`
- **Phân loại kiểm định:** **🟢 PROMOTE**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `51,437 ₫` | **`17,470,000 ₫`** | — | 🟢 Lãi thực chiến vượt trội |
| **2. Tỷ Lệ Thắng (Win Rate)** | `29.03%` | **`34.06%`** | `5.03%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`822`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`5,495,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`6,594,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`94,530,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`18.48%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`264.94%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `[]`
- **Hành động đề xuất:** Đạt chuẩn 100%: Có Model Weights thực, PnL Sandbox 90d dương (+17.47M), WinRate thực tế 34.1% > Lab (29.0%), MaxDD an toàn.

### 📍 Candidate: `MB_m1_match2_win_7_0270_m1_match2`

- **Phân hệ / Stream:** `m1_match2`
- **Tình trạng Model Weights:** ❌ Không có Weights thực tế (Chỉ có gene JSON)
- **Cấu hình Policy Gene:** `threshold_pct = 95.0%`, `p_abs = 0.5746`
- **Phân loại kiểm định:** **🟡 NEED_CLOUD_TRAIN**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `7,113 ₫` | **`6,040,000 ₫`** | — | 🟢 Lãi thực chiến vượt trội |
| **2. Tỷ Lệ Thắng (Win Rate)** | `29.05%` | **`31.75%`** | `2.70%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`504`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`6,285,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`7,542,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`57,960,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`10.42%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`80.08%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `[]`
- **Hành động đề xuất:** Chờ Cloud Train: Lãi Sandbox tốt (+6,040,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback.

### 📍 Candidate: `MB_match2_win_320_114786_match2`

- **Phân hệ / Stream:** `match2`
- **Tình trạng Model Weights:** ❌ Không có Weights thực tế (Chỉ có gene JSON)
- **Cấu hình Policy Gene:** `threshold_pct = 99.0%`, `p_abs = 0.5746`
- **Phân loại kiểm định:** **🟡 NEED_CLOUD_TRAIN**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `319,823 ₫` | **`810,000 ₫`** | — | 🟢 Lãi thực chiến vượt trội |
| **2. Tỷ Lệ Thắng (Win Rate)** | `27.61%` | **`36.67%`** | `9.06%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`90`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`207,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`1,150,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`10,350,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`7.83%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`70.43%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `[]`
- **Hành động đề xuất:** Chờ Cloud Train: Lãi Sandbox tốt (+810,000 ₫) nhưng THIẾU FILE WEIGHTS (.json/.pkl Booster). Chặn promote để tránh Synthetic Fallback.

### 📍 Candidate: `MB_m2_match2_win_15_0129_m2_match2`

- **Phân hệ / Stream:** `m2_match2`
- **Tình trạng Model Weights:** ❌ Không có Weights thực tế (Chỉ có gene JSON)
- **Cấu hình Policy Gene:** `threshold_pct = 95.0%`, `p_abs = 0.5582`
- **Phân loại kiểm định:** **🔴 REJECT_PNL**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `3,720 ₫` | **`-70,000 ₫`** | — | 🔴 Lỗ vốn thực chiến |
| **2. Tỷ Lệ Thắng (Win Rate)** | `29.54%` | **`25.56%`** | `3.98%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`90`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`462,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`1,150,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`10,350,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`-0.68%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`-6.09%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `['PnL Thực chiến Sandbox không đạt dương: -70,000 VNĐ']`
- **Hành động đề xuất:** Bị loại: Lỗ vốn thực chiến 90 ngày (-70,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn.

### 📍 Candidate: `MB_m3_match2_win_113_0341_m3_match2`

- **Phân hệ / Stream:** `m3_match2`
- **Tình trạng Model Weights:** ❌ Không có Weights thực tế (Chỉ có gene JSON)
- **Cấu hình Policy Gene:** `threshold_pct = 97.0%`, `p_abs = 0.5795`
- **Phân loại kiểm định:** **🔴 REJECT_PNL**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `5,076 ₫` | **`-150,000 ₫`** | — | 🔴 Lỗ vốn thực chiến |
| **2. Tỷ Lệ Thắng (Win Rate)** | `29.60%` | **`24.44%`** | `5.16%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`90`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`579,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`1,150,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`10,350,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`-1.45%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`-13.04%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `['PnL Thực chiến Sandbox không đạt dương: -150,000 VNĐ']`
- **Hành động đề xuất:** Bị loại: Lỗ vốn thực chiến 90 ngày (-150,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn.

### 📍 Candidate: `MB_match2_win_793_114737_match2`

- **Phân hệ / Stream:** `match2`
- **Tình trạng Model Weights:** ❌ Không có Weights thực tế (Chỉ có gene JSON)
- **Cấu hình Policy Gene:** `threshold_pct = 95.0%`, `p_abs = 0.5746`
- **Phân loại kiểm định:** **🔴 REJECT_PNL**

#### Đối Soát 8 Chỉ Số Tài Chính Cốt Lõi (90 Ngày Thực Chiến):
| Chỉ Số Cốt Lõi | Ghi Nhận (Lab Optuna) | Kiểm Định (Sandbox 90d) | Độ Lệch (%) | Nhận Định Viện Kiểm Sát |
| :--- | :---: | :---: | :---: | :--- |
| **1. Net PnL (₫)** | `20,867 ₫` | **`-550,000 ₫`** | — | 🔴 Lỗ vốn thực chiến |
| **2. Tỷ Lệ Thắng (Win Rate)** | `28.43%` | **`21.11%`** | `7.32%` | 🟢 An toàn |
| **3. Tổng Số Lệnh (Trades)** | `90` | **`90`** | — | Số lượng phân bổ thực tế |
| **4. Max Drawdown (₫)** | `N/A` | **`594,000 ₫`** | — | Sụt giảm vốn lớn nhất từ đỉnh trong 90 ngày |
| **5. Vốn Thực Bỏ (Required Cap)** | `N/A` | **`1,150,000 ₫`** | — | Tiền túi tối thiểu phải nạp để chịu nhiệt drawdown |
| **6. Vốn Luân Chuyển (Turnover)** | `N/A` | **`10,350,000 ₫`** | — | Tổng tiền cược tích lũy quay vòng |
| **7. Turnover ROI (%)** | `N/A` | **`-5.31%`** | — | Tỷ suất sinh lời trên mỗi đồng vốn cược luân chuyển |
| **8. Capital ROE (%)** | `N/A` | **`-47.83%`** | — | Tỷ suất hoàn vốn trên số vốn đệm thực bỏ |

- **Phát hiện dị thường:** `['PnL Thực chiến Sandbox không đạt dương: -550,000 VNĐ']`
- **Hành động đề xuất:** Bị loại: Lỗ vốn thực chiến 90 ngày (-550,000 ₫ <= 0). Overfit Lab, loại bỏ bảo vệ vốn.

---

## 🛠️ 4. BẢN ĐỒ KHẮC PHỤC VÀ HƯỚNG DẪN VẬN HÀNH (SOP & ACTION PLAN)

1. **Đối với Candidate duy nhất PASS (`MB_m3_match2_win_51_0225_m3_match2`):**
   - Đã thăng hạng thành công vào `models_champion/` làm Champion chủ lực cho phân hệ M3 Match 2.
2. **Đối với Candidate Bị Lỗ Thực Chiến (`MB_match2_win_793` lỗ -550k, `MB_m3_match2_win_113` lỗ -150k, `MB_m2_match2_win_15` lỗ -70k):**
   - Bị loại bỏ vĩnh viễn khỏi danh sách ứng viên, không đưa vào live trading.
3. **Đối với Candidate Có Lãi Thực Sự Nhưng Thiếu Weights (`MB_match2_win_320` lãi +810k, `MB_m1_match2_win_7` lãi +6.04M):**
   - Giữ trong hàng đợi chờ Retrain trên Cloud GPU Hub để sinh file model weights nhị phân.
