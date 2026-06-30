# SOP: DestinyQuant Evolution Engine v2
**Mục tiêu cốt lõi**: Chuẩn hóa quy trình vận hành hệ thống Machine Learning tự tiến hóa (Evolution Engine), đảm bảo loại bỏ Selection Bias, giảm thiểu rác lưu trữ (Disk Space), và liên tục tìm ra các Champion Models để Allocate Live.

> **[CẬP NHẬT 2026-05-31]** Kiến trúc tự động hóa toàn bộ 5 bước SOP (Phase C): [phase-c-orchestrator-design.md](phase-c-orchestrator-design.md)

---

## 🔄 Luồng Vận Hành Chuẩn (The Evolution Loop)

Mọi quá trình đào tạo và kiểm định Model phải tuân thủ nghiêm ngặt **5 Bước Tiến Hóa** sau đây.

### Bước 1: Thu thập Dữ liệu Lớn (Data Scale-up)
*Chạy định kỳ (hàng tuần hoặc hàng tháng) để cào dữ liệu mới nhất làm Data Labeling.*

1. **Cào Kết quả lottery draw (10-15 năm)**:
   ```bash
   python -m src.scripts.bulk_scrape --days 3650 --region ALL
   ```
2. **Cào Đặc trưng Bát tự / Kỳ môn (10-15 năm)**:
   ```bash
   python -m src.scripts.astro_aggregator --days 3650
   ```

### Bước 2: Huấn luyện Thể lực (Evolutionary Gym)
*AI sẽ tự động tìm kiếm siêu tham số và sinh ra hàng ngàn phiên bản (Models).*
```bash
# VD: Chạy luồng VIP Ensemble cho Miền Trung
python -m src.strategy.trainers.trainer_vip_ensemble --region MT
```
*(Kết quả thô sẽ được lưu tạm ở thư mục `models/` - Tại đây 99% sẽ là rác / ăn may)*

### Bước 3: Đấu Trường Sinh Tử (Holdout Validation)
*Bước CHỐNG CHỈ ĐỊNH LƯA ĐẢO (Selection Bias). Các model phải chứng minh PnL thực dương trên tập Holdout (dữ liệu bí mật 15% cuối cùng).*
```bash
python -m src.strategy.holdout_validator --region MB --top 150
python -m src.strategy.holdout_validator --region MT --top 150
python -m src.strategy.holdout_validator --region MN --top 150
```
*(Các Model vượt qua bài test mù này sẽ được phong là ứng viên Champion và copy sang `models_champion/`)*

### Bước 4: Chấm Điểm & Dọn Rác (Evaluate & Cleanup)
*Phân hạng 5-Tier (Champion, Contender, Prospect, Zombie, Eliminated) và dọn sạch hàng nghìn file rác nặng hàng GB.*
```bash
# Script tự động gọi Evaluator để chấm Rank, sau đó nén DNA của model rớt đài thành file 500 bytes (Archive) và xóa binary.
python scripts\cleanup_models.py
```
*(Thư mục `models_archive/` sẽ chứa các metadata nhỏ gọn để AI học lại sai lầm trong tương lai)*

### Bước 5: Bảng Phong Thần (Model Leaderboard)
*Xem danh sách các Tướng (Champion) đang giữ phong độ tốt nhất để đem đi Allocate tiền thật.*
```bash
python -m src.optimizer.model_leaderboard --top 30
```

### Bước 6: Chấm Điểm Thực Tế & Vòng Lặp Phản Hồi (Real-World Grading Loop)
*Hàng ngày, hệ thống sẽ tự động dùng Top N Champion Models để đoán số. Vào 18:30 khi có kết quả thực tế, hệ thống sẽ chấm điểm và tính PnL thực tế.*
1. Lưu số dự đoán (Predicted Numbers) vào CSDL lúc 16:00.
2. Cào draw_result lúc 18:30.
3. Đối chiếu và dán nhãn (HIT/MISS) kèm tiền lời/lỗ thực tế (Real PnL).
4. Phản hồi kết quả này vào kho dữ liệu Champion để hệ thống biết được model nào đang *thực sự kiếm ra tiền* thay vì chỉ giỏi trên lý thuyết (Holdout).

---

## 🛠️ Cấu Hình Nâng Cao (Settings)

Nếu cần đổi tiêu chuẩn đánh giá Model (Ví dụ: Yêu cầu Win Rate cao hơn, hoặc Drawdown thấp hơn), hãy sửa file:
📂 `config/evolution_settings.json`

```json
"adaptive_criteria": {
    "Champion": {
        "min_pnl": 1500000,
        "min_win_rate": 20.0,
        "max_drawdown": 25.0,
        "min_bets": 50
    }
}
```

## 🛡️ Nguyên Tắc Không Thỏa Hiệp (Zero-Trust Model)
1. **Tuyệt đối không dùng model ở `models/` để trade thực tế.** Mọi lệnh trade thật (Live Trading) chỉ được phép load model từ `models_champion/`.
2. Model nào lỗ ở tập Holdout (Holdout PnL < 0) => **Loại ngay lập tức (Eliminated)**, dù Test PnL có là +10 triệu.
3. Không bao giờ chạy `cleanup_models.py` khi Trainer (Bước 2) chưa kết thúc và chưa chạy Holdout (Bước 3). Làm sai sẽ bay mất các model vừa train.
4. **BẢO VỆ KIẾN TRÚC TOURNAMENT (Bài học sương máu từ Sprint 19):** Mọi bản nâng cấp thuật toán hay MLOps tuyệt đối **KHÔNG ĐƯỢC PHÉP** loại bỏ cơ chế "Swarm Ensemble". AI luôn luôn phải dùng Optuna để sinh ra hàng ngàn Agents/Chuyên gia đa dạng, ném chúng vào Đấu trường mù (Forward-test) để tranh danh hiệu Champion. Việc rút gọn hệ thống thành quy trình train 1 model tĩnh đo AUC là hành vi TỰ SÁT, tước bỏ hoàn toàn năng lực "Evolution" (Tự tiến hóa) của dự án.
