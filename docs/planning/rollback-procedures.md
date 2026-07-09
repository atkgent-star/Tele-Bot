---
title: Vanguard Architecture Rollback Procedures
description: Quy trình phục hồi (Rollback) cho các module Vanguard (A_Allocator, B1, B2, B3)
tags: [devops, operations, rollback]
---

# Rollback Procedures: Vanguard Architecture

Tài liệu này hướng dẫn cách khôi phục hệ thống về trạng thái an toàn (Fallback/Legacy) nếu các thành phần mới trong kiến trúc Vanguard (Epic 12) gặp sự cố nghiêm trọng trên môi trường Production.

## 1. Mức Độ Sự Cố (Severity Levels)

*   **SEV-1 (Critical)**: `orchestrator.py` sụp đổ, hệ thống không thể sinh ra tín hiệu (No Inference). Pipeline gián đoạn hoàn toàn.
*   **SEV-2 (High)**: ML PnL âm quá 3 ngày liên tiếp do A_Allocator phân bổ sai.
*   **SEV-3 (Medium)**: B3 Circuit Breaker kích hoạt sai (False Positive) liên tục, chặn luồng Inference.
*   **SEV-4 (Low)**: B1/B2 tính toán sai nhưng không gây crash hệ thống, chỉ làm sai lệch metrics nội bộ.

---

## 2. Quy trình Rollback theo Module

### 2.1 B3 Circuit Breaker (Cầu dao tổng)
*Triệu chứng*: Hệ thống liên tục bị ngắt tự động (HARD STOP) dù thị trường hoàn toàn bình thường (KL/IF tính toán sai/Data drift).

**Cách Rollback (SEV-3)**:
1. Mở file `src/scripts/run_b3_circuit_breaker.py`.
2. Sửa dòng cuối của logic `sys.exit(3)` thành `sys.exit(0)` hoặc comment lệnh `sys.exit(3)`.
   ```python
   if should_halt:
       logger.error("🛑 B3 CẦU DAO KÍCH HOẠT! (ROLLBACK MODE: Bỏ qua ngắt)")
       # sys.exit(3) 
   ```
3. Chạy lệnh Manual Reset:
   ```bash
   python -c "from src.strategy.b3_circuit_breaker import B3_CircuitBreaker; B3_CircuitBreaker().manual_reset('SEV-3 False Positive', 'Admin')"
   ```
4. Tiếp tục cho phép `orchestrator.py` chạy qua bước 5.

### 2.2 A_Allocator (Vanguard Meta-Learner)
*Triệu chứng*: A_Allocator dồn toàn bộ vốn (100% allocation) vào 1 luồng thua lỗ (SEV-2).

**Cách Rollback (SEV-2)**:
1. Quay trở lại sử dụng chiến lược **Equal-Weight Allocation** truyền thống.
2. Mở file `src/scripts/train_a_allocator.py` và tạm thời ngưng cron job của script này.
3. Trong module Inference, sửa đoạn đọc trọng số từ `A_Allocator` thành `weight = 1.0 / n_streams` hoặc khôi phục bản build cũ (M4_Meta).
4. Xóa các cache model A_Allocator bị hỏng trong thư mục `models/meta/`.

### 2.3 B1 Regime Radar
*Triệu chứng*: Thư viện `hmmlearn` bị lỗi C++ trên máy chủ, hoặc dự đoán Regime 100% sai lệch (SEV-4).

**Cách Rollback (SEV-4)**:
1. Mở `src/scripts/run_b1_radar.py`.
2. Bỏ qua luồng chạy thực tế, thay bằng block ghi đè trạng thái mặc định (Trending) vào file `system_state.json`.
3. Sửa `b1_data["current"]["state"]` thành `"Trending"` cứng trong `dinhso_engine.py` (L1330).

### 2.4 Khôi phục Cấp độ SEV-1 (Pipeline Crash)
*Triệu chứng*: `orchestrator.py` bị sập hoàn toàn ở Phase 4 (Vanguard).

**Cách Rollback (SEV-1)**:
1. Chạy lệnh Git checkout về commit trước khi deploy Epic 12 (ví dụ: tag `v4.9.0-legacy`).
   ```bash
   git checkout tags/v4.9.0-legacy -b hotfix-vanguard-crash
   ```
2. Khôi phục lại DB file `dinhso.db` từ bản backup rạng sáng (nếu DB schema bị hỏng do B2/B3).
3. Chạy tay `ml_inference_runner.py` trực tiếp không thông qua Vanguard Guard (Tạm thời bỏ qua B1, B2, B3).

---

## 3. Post-Mortem (Sau khi Rollback)
Sau khi Rollback thành công, Engineer bắt buộc:
1. Đặt status trên bảng điều khiển thành "Degraded Performance".
2. Tải toàn bộ log từ `.abi_cache/logs/` về máy cục bộ.
3. Tạo file `docs/analysis/features/incident-report-YYYYMMDD.md` phân tích nguyên nhân gốc rễ (Root Cause Analysis).
4. Yêu cầu Council (các agent `/qa`, `/security`) review trước khi redeploy bản fix.
