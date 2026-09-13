---
title: SOP - Huấn Luyện, Sát Hạch Soft-Gate & Phân Bổ Vốn A_Allocator V2
description: Quy trình chuẩn huấn luyện mô hình phân bổ vốn A_Allocator V2, sát hạch Two-Tier Soft-Gate, quản trị thư mục cách ly staging và thực thi phân bổ live hàng ngày
keywords: [sop, a-allocator-v2, soft-gate, staging-quarantine, live-allocation, bankroll-config]
robots: index, follow
---

# 🛡️ SOP: Huấn Luyện, Sát Hạch Soft-Gate & Vận Hành A_Allocator V2
### (Standard Operating Procedure: A_Allocator V2 Governance & Capital Management)

> **Mã Quy Trình**: `SOP-QUANT-05`  
> **Phiên Bản**: 2.13.2 (INF-2 Fixed & Soft-Gate Certified Edition)  
> **Đối Tượng Thực Hiện**: Quant Researcher, MLOps Engineer & Automated Orchestrator  
> **Thời Gian Thực Hiện**: Định kỳ huấn luyện hàng tuần hoặc khi thị trường chuyển pha

---

## ⚡ 1. Tóm Tắt Nhanh (Quick Reference)

::: tip 💡 MỤC TIÊU CỐT LÕI
Đảm bảo chu trình huấn luyện mô hình phân bổ vốn của A_Allocator V2 sử dụng hoàn toàn dữ liệu dự báo thực tế và 27 giải thưởng thực, tuân thủ nghiêm ngặt Two-Tier Soft-Gate, triệt tiêu nguy cơ ghi đè hỏng kho Champion qua cơ chế cách ly `staging/gate_fail/`, và vận hành nạp vốn động an toàn.
*(Phiên bản 2.13.2: Chuẩn hóa tên tệp Champion thành `MB_a_allocator_v2_threshold.json` và nạp gene qua Single Source of Truth `_DEFAULT_ALLOCATOR_POLICY`).*
:::

---

## 📋 2. Quy Trình Vận Hành Từng Bước (Step-by-Step Procedure)

```mermaid
sequenceDiagram
    autonumber
    actor Quant as Quant / Orchestrator
    participant Tr as AAllocatorTrainer
    participant Harv as run_allocator()
    participant Gate as Two-Tier Soft-Gate
    participant Champ as models_champion/
    participant Quar as staging/gate_fail/
    participant Alloc as A_Allocator Live

    Quant->>Tr: python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2
    Tr->>Harv: Nạp Champion Models & 27 Giải Thực
    Harv-->>Tr: Trả về Cache Dự Báo Thực Tế
    Tr->>Gate: Đánh giá PolicyGene (Sharpe, MaxDD, WinRate, PnL, DSR)
    alt Vượt Qua Soft-Gate (PASS)
        Gate->>Champ: Lưu MB_a_allocator_v2_threshold.json
    else Không Đạt Tiêu Chuẩn (FAIL)
        Gate->>Quar: Cách ly failed_gene_<timestamp>.json
    end
    Quant->>Alloc: Kích hoạt phân bổ vốn Live (16:45)
    Alloc->>Champ: Nạp Champion PolicyGene & config/bankroll.json
    Alloc-->>Quant: Xuất bản báo cáo phân bổ danh mục ra Telegram
```

---

### Bước 1: Kiểm Tra Điều Kiện Tiên Quyết (Prerequisites)
Trước khi khởi động quy trình huấn luyện Module A V2, bắt buộc kiểm tra:
1. Thư mục `models_champion/` đã có ít nhất một trong các Champion models của luồng cơ sở (`match2`, `top2`, `combo2`).
2. Bảng `daily_draws` trong `dinhso.db` đã cập nhật kết quả 27 giải thưởng đến ngày giao dịch gần nhất:
   ```powershell
   python -c "from src.data.database import sessionmaker, create_engine, DailyDraw; from src.config import DATABASE_URI; session = sessionmaker(bind=create_engine(DATABASE_URI))(); print('Tổng số ngày mở thưởng:', session.query(DailyDraw).count())"
   ```

---

### Bước 2: Khởi Động Huấn Luyện Bayes WFO
Chạy trình huấn luyện chính sách tối ưu Bayes với luồng `unified_v2`:
```powershell
python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --n_trials 50
```
* Bộ thu hoạch `_build_real_preds_cache()` sẽ tự động quét và tải ma trận dự báo thực tế.
* Hàm mô phỏng `simulate_single_day()` sẽ đối soát chi tiết từng ngày theo 27 giải mở thưởng.

---

### Bước 3: Đánh Giá Tiêu Chuẩn Sát Hạch Two-Tier Soft-Gate
Bộ sát hạch tự động kiểm định kết quả backtest của bộ gen ứng viên theo bảng tiêu chí:

| Chỉ Số | Ngưỡng Tiêu Chuẩn | Xử Lý Khi Vi Phạm |
|:---|:---:|:---|
| **Sharpe Ratio** | $\ge 0.70$ | Đánh dấu trượt Tier 1 |
| **Max Drawdown** | $\le 0.35$ | Đánh dấu trượt Tier 1 |
| **Win Rate** | $\ge 0.40$ | Đánh dấu trượt Tier 1 |
| **Total Net PnL** | $> 0$ VNĐ | Đánh dấu trượt Tier 1 |
| **Deflated Sharpe (DSR)** | $\ge 0.85$ | Đánh dấu trượt Tier 2 (P-hacking risk) |

---

### Bước 4: Kiểm Tra Hậu Sát Hạch & Thư Mục Cách Ly
* **Trường hợp ĐẠT CHUẨN**:
  - Tệp `models_champion/a_allocator_champion.json` được cập nhật.
  - Kiểm tra tính hợp lệ của tệp JSON:
    ```powershell
    Get-Content models_champion/a_allocator_champion.json | ConvertFrom-Json | Select-Object -ExpandProperty metrics
    ```
* **Trường hợp KHÔNG ĐẠT CHUẨN (FAIL)**:
  - Hệ thống tự động ghi nhận tệp tại `models_champion/staging/gate_fail/failed_gene_<timestamp>.json`.
  - Tệp chứa đầy đủ nguyên nhân vi phạm gate để Quant phân tích nguyên nhân thoái hóa thị trường.
  - ::: danger 🛑 CẤM TUYỆT ĐỐI
    Nghiêm cấm sao chép hoặc đổi tên thủ công các tệp trong `staging/gate_fail/` vào thư mục gốc `models_champion/`.
    :::

---

### Bước 5: Cấu Hình Nguồn Vốn Động (Dynamic Bankroll)
Trước phiên phân bổ hàng ngày, cập nhật quy mô tài khoản thực tế tại [`config/bankroll.json`](file:///e:/GrowMindset/Dinh%20so/config/bankroll.json):
```json
{
  "total_bankroll": 120000000.0,
  "currency": "VND",
  "max_exposure_cap": 0.15,
  "updated_at": "2026-09-04T16:00:00"
}
```

---

### Bước 6: Phân Bổ Danh Mục Trực Tiếp Hàng Ngày (Live Execution)
Vào lúc **16h45** hàng ngày (trước giờ mở thưởng):
```powershell
python -m src.orchestrator --mode allocate_v2 --date today
```
Hệ thống sẽ tự động:
1. Đọc `config/bankroll.json` và `models_champion/a_allocator_champion.json`.
2. Tính Shannon Entropy và độ phân kỳ nội sinh.
3. Kích hoạt `DynamicLeveragePolicy` và trần an toàn Dynamic Circuit Breaker.
4. Phát thông báo danh mục phân bổ cuối cùng qua Telegram Bot.

---

## 🔗 3. Liên Kết Tài Liệu
1. [`a-allocator-v2-system-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/a-allocator-v2-system-design.md) — Tài liệu thiết kế kiến trúc toán học và hệ thống Module A V2.
2. [`trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) — Tài liệu API `AAllocatorTrainer` và `A_Allocator`.
3. [`sop-live-inference-risk.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-live-inference-risk.md) — Quy trình chuẩn vận hành dự báo Live & Quản trị rủi ro.
