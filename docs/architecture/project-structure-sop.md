# Tiêu Chuẩn Cấu Trúc Thư Mục & Phân Luồng (Project Structure SOP)

## 1. Nguyên Tắc Cốt Lõi (Core Principles)
- **Tách Biệt Lõi & Công Cụ:** Các luồng Trainer (Huấn luyện) phải nằm tách biệt với các luồng Runner (Thực thi).
- **Tự Động Khám Phá (Auto-Discovery):** Các Script Runner như `train_all_streams.py` sẽ tự động quét thư mục để nạp luồng mới, cấm hard-code danh sách luồng.
- **Artifacts Độc Lập:** Mô hình (`.json`), cấu hình (`_config.json`) phải được cô lập ở thư mục `/models/`.
- **Global Rule 4 (Chống Xả Rác):** Tuyệt đối không tạo file log, nháp, cache ở thư mục gốc. Mọi thứ phải đưa vào `.abi_cache/tmp/`.

## 2. Bản Đồ Thư Mục Chuẩn (Directory Map)

```text
/
├── src/
│   ├── data/                 # Data Layer (Database, Scrapers, Caching)
│   │   ├── database.py       # Lõi Schema DB (Dữ liệu lottery draw & Vận lý)
│   │   └── crawler/          # Chứa các script cào draw_result
│   ├── astro/                # Metaphysical Layer (Vận Lý, Kỳ Môn)
│   │   └── vanly_client.py   # API gọi Vanly & Xử lý Năng lượng
│   ├── strategy/             # Core Engine (Tính Toán & ML)
│   │   ├── feature_engineer.py # [QUAN TRỌNG] Nhào nặn dữ liệu (Thống kê + shadow + Rơi) -> Ma trận XGBoost
│   │   └── trainers/         # [QUAN TRỌNG] Chứa TẤT CẢ các luồng AI Model Training
│   │       ├── trainer_de.py
│   │       ├── trainer_top3_legacy.py
│   │       └── ...
│   ├── scripts/              # Command-line Tools & Automation Scripts
│   │   ├── prefetch_user_astro.py   # Cào dữ liệu Vận lý/Bát tự đưa vào DB
│   │   ├── train_all_streams.py     # Tool 2: Đội quân Tiến hóa (Quét folder `trainers/` và chạy ngầm)
│   │   └── ml_inference_runner.py   # Tool 1: Runner Phân tích 5 năm (Nạp Model JSON + Fallback PA1)
│   └── dinhso_engine.py      # Master Orchestrator (APScheduler - Lịch trình tự động 24/7)
│
├── models/                   # [ARTIFACTS] Nơi lưu trữ bộ não AI (Sinh ra tự động từ các trainer)
│   ├── xgb_de_intraday_win_*.json
│   ├── xgb_ensemble_v2_win_*.json
│   └── ...
│
├── reports/                  # [OUTPUT] Nơi lưu các báo cáo Backtest và PnL (Tạo tự động)
│   ├── backtest_5y_2026.md
│   └── ...
│
├── docs/                     # [KNOWLEDGE BASE]
│   ├── architecture/         # Bản vẽ thiết kế (SOP, System Design)
│   ├── brainstorm/           # Thảo luận & Ý tưởng (Ideas, Feature Briefs)
│   └── stories/              # User Stories & Planning
│
├── .abi_cache/tmp/           # [CACHE] Thư mục chứa log, file nháp tạm thời (Theo Rule 4)
├── .brain                    # [MASTER CONTEXT] Bộ nhớ vĩnh cửu của AI (JSON)
└── dinhso.db                 # [DATABASE] Cơ sở dữ liệu SQLite
```

## 3. Luồng Hoạt Động Toàn Diện (Full Lifecycle Workflow)

1. **Thu Thập Dữ Liệu (Ingestion):** Chạy các script cào draw_result và `prefetch_user_astro.py` để nạp đầy `dinhso.db` (các bảng `DailyDraw`, `RegionalAstroCache`).
2. **Nhào Nặn Dữ Liệu (Feature Engineering):** `feature_engineer.py` đọc DB, kết hợp Toán học (shadow, Rơi, Bù) và Huyền học (Ngũ Hành) tạo thành Ma trận XGBoost.
3. **Thêm Luồng AI Mới:** Lập trình viên tạo 1 file `trainer_[name].py` ném vào `src/strategy/trainers/`.
4. **Khởi Động Train:** Chạy `python -m src.scripts.train_all_streams`. Sinh ra file `.json` vào `/models/`.
5. **Suy Luận & Đánh Giá (Inference/Backtest):** Chạy `python -m src.scripts.ml_inference_runner`. File này đọc thư mục `/models/` tìm JSON. Nếu luồng nào chưa có JSON, tự động bật cơ chế Fallback (PA1). Kết quả báo cáo có thể xuất ra file MD lưu vào thư mục `/reports/`.
