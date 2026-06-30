# Kiến trúc Đấu trường Đa Luồng (Multi-Stream Betting Architecture)

## 🎯 Mục Tiêu Cốt Lõi
Đóng băng 3 Tool (Trainer) hiện tại để bảo toàn lợi thế sinh lời (Edge). Thay vì nhồi nhét mọi thứ vào 1 mô hình, chúng ta sẽ chia để trị (Divide and Conquer) bằng cách xây dựng các luồng dự báo độc lập cho từng thể loại position. Cuối cùng, một Meta-Optimizer (Nhà Cái Của Nhà Cái) sẽ đứng trên cùng để phân bổ vốn.

## 🧠 Cấu trúc 3 Tầng (3-Layer Architecture)

### TẦNG 1: ALPHAS (Frozen Snapshots + Living Evolution)
Phân biệt 2 trạng thái của mỗi Tool:
- **Frozen Snapshot (Ảnh chụp):** Bản model `.json` đã lưu trong `models/` — KHÔNG ai được sửa code sinh ra nó.
- **Living Alpha (Đang sống):** Process `trainer_ensemble.py` VẪN chạy 24/7 ở background, tiếp tục tiến hóa để tìm ra model mới vượt trội hơn bản snapshot cũ.

1. **Tool 1 (Match Intraday):** Bắt Match rơi trong ngày. (Frozen code, Living evolution)
2. **Tool 2 (Match Khung 3):** Nuôi Match gấp thếp 3 ngày. (Frozen code, Living evolution)
3. **Tool 3 (Super Ensemble V2):** Giao thoa Vận Lý + Thống Kê. Kỷ lục hiện tại: 1.9 Triệu. (Frozen code, **Living evolution đang chạy ngay lúc này**)

> **Quy tắc "Nâng cấp Thế hệ":** Khi một Tool mới ở Tầng 2 chứng minh được PnL cao hơn Tool cũ ở Tầng 1 trong ≥ 3 tháng liên tục, nó sẽ được "Phong Thần" lên Tầng 1 và Tool cũ tương ứng bị "Hưu trí" (Archive).

### TẦNG 2: THE NEW STREAMS (Các luồng Đấu trường mới)
Mỗi luồng sẽ là một Trainer độc lập, chạy Gym độc lập với Payout riêng:

1. **Trainer Top 2 (De_Intraday):**
   - Payout offline (1 ăn 70) hoặc Online (1 ăn 99).
   - Mục tiêu: Chỉ dự báo 2 số cuối của Giải Đặc Biệt.

2. **Trainer Combo (Lo_Xien_2 & Lo_Xien_3):**
   - Payout: Combo 2 ăn 10 / Combo 3 ăn 40.
   - Vận Lý Tiến Hóa: Áp dụng **Lý thuyết Sinh Khắc**. Nếu Mô hình chọn 2 số (Ví dụ: 12 và 45), hệ thống Vận Lý sẽ kiểm tra xem Ngũ hành của 12 có XUNG KHẮC với 45 không. Nếu Xung Khắc (VD: Thủy khắc Hỏa), chúng sẽ triệt tiêu nhau và rất khó nổ cùng 1 ngày -> Loại cặp Combo này.

3. **Trainer 3 Center Digit (De_3_Cang & Lo_3_Cang):**
   - Payout: Top 2 3 Center Digit (1 ăn 400 hoặc 900) / Match 3 Center Digit (1 ăn 400).
   - Vận Lý Tiến Hóa: Để tìm ra **Hàng Trăm** (Số thứ 3), Tứ Trụ (Thiên Can - Địa Chi) là không đủ. Chúng ta phải gọi thêm **Cửu Tinh (Cửu Cung Phi Tinh)** và **Trực Phù (Qimen)** làm tham số quyết định số thứ 3.

4. **Trainer Sự Kiện (Event_Driven_News):**
   - Bám sát PRD gốc, luồng này mô phỏng tâm lý "Bắt số theo sự kiện" (Sổ mơ, tai nạn, tin tức lớn trong ngày).
   - Cơ chế: Sử dụng LLM Crawler quét tin tức nổi bật trong 24h qua (hoặc nhận Input từ Admin). LLM sẽ dùng `Ontology Mapping` để dịch Sự Kiện (ví dụ: "biển số xe", "tuổi người nổi tiếng") ra các con số. Luồng này hoàn toàn bỏ qua Thống Kê và chỉ dựa vào Xung lực Sự Kiện.

### TẦNG 3: CENTRALIZED SIGNAL DATABASE (Kho Dữ Liệu Trung Tâm)
- Mọi kết quả dự báo, độ tự tin (probability), và PnL thực tế hàng ngày của Tầng 1 và Tầng 2 sẽ **không bị vứt đi**, mà được ghi toàn bộ vào một bảng Database mới: `table_model_signals`.
- Điều này biến SQLite thành kho Big Data của riêng chúng ta. Từ đó, AI có thể tự bới móc lịch sử để tìm ra xem: "Vào ngày thứ 6, Tool Top 2 hay Tool Match hoạt động hiệu quả hơn?".

### TẦNG 4: THE META-OPTIMIZER (Nhà Quản Trị Vốn Tối Cao)
- **Công cụ:** `meta_rl_gym.py`
- **Cơ chế:** Nhận Input từ `table_model_signals` (Tầng 3). Áp dụng Kelly Criterion để quyết định phân bổ vốn hàng ngày giữa các luồng.

### TẦNG 5: USER'S DESTINY OVERLAY & MULTI-AVATAR BACKTESTING (Bát Tự Người Chơi - Cá Nhân Hóa)
Đây là tầng tạo ra sự khác biệt độc tôn của dự án. Cùng một con số, cùng một ngày, người này Allocate Hit nhưng người khác Allocate trượt.
- **Cơ chế Inference (Dự báo):** Lấy `Dụng Thần` (Năng lượng thiếu hụt) hoặc `Tài Tinh` (Sao Tài lộc) từ Bát tự của User để khớp với con số mà AI dự báo.
- **Cơ chế Backtest & Tiến Hóa (Đột phá cốt lõi):** Chúng ta sẽ KHÔNG áp dụng máy móc một cách cảm tính. Hệ thống sẽ tạo ra một Database chứa **"Các Avatar Người Chơi Giả Lập"** (Ví dụ: Avatar A khuyết Hỏa, Avatar B khuyết Thủy). 
- Đấu trường RL Gym sẽ chạy Backtest 5 năm lịch sử cho **TỪNG AVATAR**. 
- **Optuna sẽ tự tiến hóa để trả lời câu hỏi:** *"Khi con số Xung Khắc với Bát tự người chơi, nên giảm bao nhiêu % vốn (50% hay bỏ hẳn 100%) thì PnL cuối cùng mới là cao nhất?"*. Hệ thống sẽ dùng Toán học để CHỨNG MINH sự tồn tại của Nhân Hòa, thay vì chỉ nói suông.

---

## 🔄 TẦNG 6: CONTINUOUS LEARNING LOOP (Vòng Đời Vận Hành & Tự Tiến Hóa)

Đây là "Hệ tuần hoàn" của toàn bộ cơ thể. Không có tầng này, tất cả các tầng trên chỉ là bộ xương vô hồn.

### Vòng lặp hàng ngày (Daily Cycle — chạy tự động):
```
[06:00] DATA INGEST (Nạp nhiên liệu)
   │  ├─ Crawler cào draw_result ngày hôm qua → insert vào DailyDraw
   │  ├─ Astro Aggregator gọi API Vanly → insert Bazi/Qimen cho ngày hôm nay
   │  └─ News Crawler quét tin hot → insert EventFeatureCache
   ▼
[06:30] SCORE & LEARN (Chấm điểm & Học hỏi)
   │  ├─ So sánh tín hiệu dự báo NGÀY HÔM QUA (từ SignalDB) với draw_result thực tế
   │  ├─ Tính PnL thực tế cho từng Tool → update `actual_pnl` trong SignalDB
   │  └─ Ghi nhận: Tool nào Hit? Tool nào xịt? Luồng nào đang có Edge?
   ▼
[07:00] EVOLVE (Tiến hóa liên tục — chạy nền 24/7)
   │  ├─ Mỗi Trainer (Match, Top 2, Combo, 3C) chạy Optuna loop liên tục
   │  ├─ Khi tìm được model mới PnL > model cũ → lưu snapshot mới vào models/
   │  └─ Model cũ KHÔNG bị xóa (giữ lại để so sánh dọc thời gian)
   ▼
[16:00] INFERENCE (Xuất chiến — Dự báo cho ngày hôm nay)
   │  ├─ inference_bot.py chọn model tốt nhất từ models/
   │  ├─ Chạy dự báo trên dữ liệu Vận Lý + Thống Kê ngày hôm nay
   │  ├─ Meta-Optimizer (Tầng 4) phân bổ vốn cho từng luồng
   │  ├─ Avatar Filter (Tầng 5) cá nhân hóa theo Bát tự người chơi
   │  └─ Ghi toàn bộ tín hiệu dự báo vào SignalDB (status = "PENDING")
   ▼
[16:30] DEPLOY (Phân phối tín hiệu)
   │  ├─ Telegram Bot push "Top 5 Match / Top 3 Top 2 / Top 2 Combo" đến User
   │  └─ Dashboard Vanly cập nhật real-time
   ▼
[18:15] draw_result THỰC TẾ (Kết quả lottery draw công bố)
   │  └─ Hệ thống chờ → Quay lại bước SCORE & LEARN ngày hôm sau
   ▼
   🔁 LẶP LẠI MÃI MÃI
```

### Vòng lặp Tuần/Tháng (Weekly/Monthly Review — bán tự động):
```
[MỖI TUẦN]
   ├─ Walk-Forward Validator quét PnL 7 ngày gần nhất của MỌI Tool
   ├─ Tool nào thua lỗ liên tục 7 ngày → Tự động giảm trọng số ở Meta-Optimizer
   └─ Tool nào lãi ≥ 5/7 ngày → Tự động tăng trọng số

[MỖI THÁNG]
   ├─ "Đấu Trường Sinh Tử" (Champion Challenge):
   │    Tầng 2 thách đấu Tầng 1 bằng PnL tích lũy 30 ngày.
   │    Nếu Tool Tầng 2 > Tool Tầng 1 trong 3 tháng liên tiếp → Phong Thần.
   ├─ Full Retrain: Nạp thêm 30 ngày data mới vào FeatureEngineer → Train lại toàn bộ.
   └─ Drift Detection: So sánh phân phối Feature (Gan/Freq) tháng này vs tháng trước.
       Nếu KL-Divergence > ngưỡng → Cảnh báo "Cấu trúc thị trường đã thay đổi!"
```

---

## ⚙️ TẦNG 7: PRODUCTION RUNTIME (Cơ Chế Vận Hành Sản Xuất)

Hiện tại chúng ta đang chạy mỗi Tool bằng 1 terminal riêng (thủ công, dễ quên, dễ chết). Trong Production, toàn bộ hệ thống phải được điều phối bởi **MỘT LỆNH DUY NHẤT**.

### Kiến trúc vận hành: `dinhso_engine.py` (Trái Tim)
```
$ python dinhso_engine.py start
```
Một lệnh này sẽ khởi chạy TẤT CẢ. Bên trong nó là một Process Manager tự động sinh ra và quản lý các Worker:

```
dinhso_engine.py (Master Process)
│
├── 🌐 FastAPI Server (Port 8000)
│      ├─ /predict     → Inference Bot (Tầng 1-5)
│      ├─ /signals     → Query SignalDB (Tầng 3)
│      └─ /health      → Health Check (Tầng 7)
│
├── ⏰ APScheduler (Bộ Lập Lịch Trung Tâm)
│      ├─ 06:00 → job_ingest_data()      [Cào draw_result + Vanly Astro + News]
│      ├─ 06:30 → job_score_and_learn()   [Chấm điểm hôm qua]
│      ├─ 16:00 → job_inference()         [Dự báo hôm nay]
│      ├─ 16:30 → job_deploy_signals()    [Push Telegram + Dashboard]
│      └─ 00:00 Chủ Nhật → job_weekly_review()  [Walk-Forward hàng tuần]
│
├── 🏋️ Worker Pool (Đội Quân Tiến Hóa — chạy nền 24/7)
│      ├─ Worker 1: trainer_ensemble.py   [Match Ensemble V2 — Living Alpha]
│      ├─ Worker 2: trainer_de.py         [Top 2 — Living Alpha]
│      ├─ Worker 3: trainer_combo_legacy.py       [Combo 2/3 — Living Alpha]
│      ├─ Worker 4: trainer_top3_legacy.py     [3 Center Digit — Living Alpha]
│      └─ (Mỗi Worker = 1 subprocess, tự restart nếu crash)
│
└── 🛡️ Health Monitor (Bác Sĩ Trực)
       ├─ Kiểm tra heartbeat từng Worker mỗi 5 phút
       ├─ Nếu Worker chết → tự restart + ghi log
       ├─ Nếu RAM/CPU vượt ngưỡng → tạm dừng Worker ít ưu tiên
       └─ Gửi cảnh báo Telegram cho Admin nếu có sự cố nghiêm trọng
```

### Triển khai trên máy thực (Deployment Options):

| Phương án | Mô tả | Phù hợp khi |
|-----------|-------|-------------|
| **A. Windows Service** | Đăng ký `dinhso_engine.py` làm Windows Service (NSSM). Tự bật khi máy khởi động, chạy nền vĩnh viễn. | Chạy trên PC/Mini PC cá nhân |
| **B. Docker Compose** | Mỗi Worker = 1 container. Compose file quản lý toàn bộ. | Chạy trên VPS/Cloud |
| **C. PM2 (Node Process Manager)** | `pm2 start dinhso_engine.py --interpreter python`. Auto-restart, log rotate, monitoring dashboard. | Cần deploy nhanh, đã quen PM2 |

### Ví dụ lệnh vận hành Production:
```powershell
# Khởi chạy toàn bộ hệ thống (1 lệnh duy nhất)
python dinhso_engine.py start

# Xem trạng thái tất cả Worker
python dinhso_engine.py status

# Dừng toàn bộ an toàn
python dinhso_engine.py stop

# Chỉ restart Worker Top 2 (không ảnh hưởng Worker khác)
python dinhso_engine.py restart --worker trainer_de
```

---

## 🚀 Lộ trình triển khai (Next Steps)

### Sprint 11A — Nền Móng (Database + Top 2)
1. [ ] Thiết kế Database Schema `SignalDB` và `UserAvatarDB`.
2. [ ] Khởi tạo `trainer_de.py` (Luồng Top 2 2 số).

### Sprint 11B — Mở Rộng Luồng (Combo + 3 Center Digit)
3. [ ] Nâng cấp Astro-Features (Cửu Tinh) + Khởi tạo `trainer_top3_legacy.py`.
4. [ ] Khởi tạo `trainer_combo_legacy.py` (Combo 2, Combo 3 + Sinh Khắc).
5. [ ] Khởi tạo `trainer_news.py` (NLP Ontology tin tức/sổ mơ).

### Sprint 11C — Bộ Não & Cá Nhân Hóa
6. [ ] Xây dựng `meta_optimizer_gym.py` (Phân bổ vốn Tầng 4).
7. [ ] Xây dựng `avatar_evolution_gym.py` (Backtest Bát tự Tầng 5).

### Sprint 11D — Production Runtime
8. [ ] Xây dựng `dinhso_engine.py` (Master Process Manager Tầng 7).
9. [ ] Tích hợp APScheduler cho Daily Cycle (Tầng 6).
10. [ ] Xây dựng `drift_detector.py` (Phát hiện Drift hàng tháng).
11. [ ] Đóng gói Windows Service hoặc Docker Compose cho Production.

