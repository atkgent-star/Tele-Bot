---
title: Project Taxonomy & Naming Convention
description: Bộ từ điển chuẩn hóa ngôn ngữ trong code để đảm bảo an toàn pháp lý (Legal Scrub) và tính trực quan.
tags: [architecture, sop, taxonomy, convention]
---

# 📚 Bộ Từ Điển Thuật Ngữ (Project Taxonomy)

> **Mục tiêu:** Nhằm tránh các rủi ro pháp lý liên quan đến thuật ngữ xác suất truyền thống (cờ bạc), dự án áp dụng hệ thống Naming Convention hoàn toàn bằng tiếng Anh. Tuy nhiên, để lập trình viên và AI dễ dàng bảo trì code, các thuật ngữ này phải mang tính trực quan cao, ánh xạ trực tiếp 1-1 với luật chơi thực tế.

TUYỆT ĐỐI KHÔNG dùng các từ tiếng Việt như: `lo`, `de`, `cang`, `xien`, `bong`, `bet`, `roi`, `danh`, `trung` trong tên biến, hàm, cơ sở dữ liệu.

## 1. Nhóm Dữ Liệu Cốt Lõi (Core Entities)

| Thuật ngữ gốc (VN) | Mã Code (Eng) | Giải thích Logic |
| :--- | :--- | :--- |
| **Đề** (2 số cuối ĐB) | `Top_2` | Giải cao nhất (Top), lấy 2 số cuối. |
| **3 Càng** (3 số cuối ĐB) | `Top_3` | Giải cao nhất (Top), lấy 3 số cuối. |
| **Lô 2 Số** (2 số mọi giải) | `Match_2` | Khớp (Match) 2 số ở bất kỳ giải nào. |
| **Lô 3 Số** (3 số mọi giải) | `Match_3` | Khớp (Match) 3 số ở các giải có từ 3 chữ số trở lên. |
| **Xiên 2 / Xiên 3** | `Combo_2` / `Combo_3` | Tổ hợp (Combo) ghép các số lại với nhau. |

## 2. Nhóm Tính Năng Toán Học (Feature Engineering)

| Thuật ngữ gốc (VN) | Mã Code (Eng) | Giải thích Logic |
| :--- | :--- | :--- |
| **Nháy** | `Hit_Count` | Số lần xuất hiện / khớp lệnh trong một ngày. |
| **Bóng Dương / Âm** | `Shadow_Pos` / `Shadow_Neg` | Dùng "Shadow" (Bóng) để thể hiện sự ánh xạ. `Pos` (Dương: 0-5, 1-6), `Neg` (Âm: 1-4, 2-9). |
| **Lô Rơi** | `Drop_Count` | "Drop" (Rơi) từ hôm qua xuống hôm nay. |
| **Bệt Đề** | `Repeat_Top` | Lặp lại (Repeat) dữ liệu của giải Đặc biệt (`Top_2`) hôm trước. Các biến thể: `Repeat_Top_Full`, `Repeat_Top_Head`, `Repeat_Top_Tail`, `Repeat_Top_Sum`. |
| **Số Bù** | `Sub_100` | Lấy 100 trừ đi số đó (Subtract 100). Đọc vào là hiểu ngay công thức toán. |
| **Gan** | `Gan` / `Max_Gan` | (Giữ nguyên hoặc dùng `Dormant` / `Idle_Days`, hiện tại đang dùng `Gan`). |

## 3. Nhóm Hành Động & Tài Chính (Actions & Finance)

| Thuật ngữ gốc (VN) | Mã Code (Eng) | Giải thích Logic |
| :--- | :--- | :--- |
| **Đánh / Vào lệnh** | `Order` / `Allocate` | Đặt lệnh / Phân bổ vốn đầu tư. |
| **Trúng / Ăn** | `Hit` / `Win` | Khớp lệnh thành công và sinh lời. |
| **Phế / Tiền Xác** | `Cost` / `Fee` | Chi phí gốc để vận hành lệnh. |
| **Thưởng** | `Payout` / `Reward` | Tổng tiền thu về khi Hit. |

---
**Quy tắc Cập nhật:** Nếu phát sinh luật chơi mới (ví dụ: Chạm, Tổng, Khung), phải thảo luận để chốt từ vựng tiếng Anh trực quan và bổ sung vào bảng này trước khi code.
