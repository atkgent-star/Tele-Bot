# PHÂN TÍCH CHUYÊN SÂU HỘI ĐỒNG KIẾN TRÚC: NGUYÊN NHÂN GỐC RỄ "PNL 50Đ" & CƠ CHẾ TÍNH TOÁN SANDBOX

> **Mã tài liệu:** `reality-gap-pnl-unit-and-inference-rca.md`  
> **Chế độ:** `/abi` Forensic Deep `/analyze`  
> **Ngày thực hiện:** 06/09/2026  
> **Trạng thái:** 🔴 **XÁC NHẬN PHÁT HIỆN 2 GAPS KIẾN TRÚC CỐT LÕI**  

---

## 1. TÓM TẮT ĐIỀU HÀNH (EXECUTIVE SUMMARY)

Phát hiện của Người Dùng:
> *"nếu tính thực tế thật thì làm gì có pnl 50đ????"*

Hội đồng Kiến trúc ABI đã vào cuộc mổ xẻ trực tiếp mã nguồn của [`src/strategy/reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) và phát hiện **Người Dùng đã chỉ ra hoàn toàn chính xác 100% hai lỗ hổng kiến trúc nghiêm trọng**:

1. **Lỗ hổng 1 — Lệch chuẩn đơn vị tiền tệ (Unit Scale Mismatch):**
   - Trong toàn bộ hệ thống MLOps và [`payout_config.json`](file:///e:/GrowMindset/Dinh%20so/payout_config.json), đơn vị tính quy ước là **k VND (Nghìn đồng)**.
   - Chi phí 1 điểm Allocate Match 2 (5 điểm Combo) = `115.0` (tức **115,000 VNĐ**).
   - Thưởng khi Hit Match 2 = `400.0` (tức **400,000 VNĐ**).
   - Chi phí 1 vé Combo 2 = `50.0` (tức **50,000 VNĐ**).
   - PnL tính toán ra con số `50.0` thực chất là **50 nghìn đồng (+50,000 VNĐ)**.
   - Nhưng các script báo cáo và format chuỗi lại in trực tiếp: `+50 đ` thay vì quy đổi ra VNĐ (`x1000` thành `+50,000 đ`), gây hiểu nhầm tai hại rằng hệ thống đang Allocate với số tiền 50 đồng lẻ.

2. **Lỗ hổng 2 — Ảo giác tính lại độc lập (Synthetic Fallback / Mock Inference):**
   - Module `RealityGapEvaluator` được thiết kế để đọc file `_oos_audit.jsonl` (chứa từng lệnh Allocate OOS thực tế).
   - Tuy nhiên, file `_oos_audit.jsonl` đã bị hệ thống MLOps xóa bỏ để chống phình to Payload Cloud Train (> 2.5GB).
   - Khi không tìm thấy file log này, hàm `evaluate_candidate` đã rơi vào **nhánh Fallback (dòng 221-240)**.
   - Trong nhánh Fallback này, code **CHƯA HỀ nạp mô hình XGBoost thực tế (`model.predict()`) để chạy dự đoán trên 90 ngày của database**, mà **LẤY TRỰC TIẾP `lab_win_rate` TỪ GENE** (`simulated_win_rate = lab_win_rate`) rồi nhân với 90 ngày để ước tính số lượt thắng!

---

## 2. MỔ XẺ MÃ NGUỒN (SOURCE CODE FORENSIC)

### Đoạn mã Fallback trong `src/strategy/reality_gap_evaluator.py`:

```python
# [VẤN ĐỀ 1]: Không tìm thấy trade_log_file vì file .jsonl đã bị xóa
if simulated_trades == 0:
    n_days_active = len(recent_draws) if recent_draws else days
    simulated_trades = max(int(lab_trades * (n_days_active / max(days, 1))), 1) if lab_trades > 0 else n_days_active
    
    # [VẤN ĐỀ 2 - LẤY TỪ GENE]: Lấy lab_win_rate từ file threshold của Gene
    simulated_win_rate = lab_win_rate if lab_win_rate > 0 else 24.0
    simulated_hits = int(simulated_trades * (simulated_win_rate / 100.0))
    
    # [VẤN ĐỀ 3 - ĐƠN VỊ K VND]: cost = 115.0 (k VND), payout = 400.0 (k VND)
    total_wagered = simulated_trades * cost        # 90 * 115.0 = 10,350.0 (nghìn đồng)
    total_payout = simulated_hits * payout          # 26 * 400.0 = 10,400.0 (nghìn đồng)
    simulated_pnl = round(total_payout - total_wagered, 2)  # 10,400 - 10,350 = 50.0 (k VND)
```

### Tại sao lại ra con số `50.0`?
- Với stream `match2`:
  - Trong 90 ngày, mô hình có `lab_win_rate = 28.89%`.
  - Số trận thắng ước tính: $\lfloor 90 \times 28.89\% \rfloor = 26$ lần Hit.
  - Tiền Allocate (Turnover): $90 \times 115\text{k} = 10,350\text{k}$ (10.35 triệu đồng).
  - Tiền Hit: $26 \times 400\text{k} = 10,400\text{k}$ (10.4 triệu đồng).
  - Lợi nhuận ròng: $10,400\text{k} - 10,350\text{k} = \mathbf{50.0\text{k}}$ (**50 nghìn đồng**).
- Nhưng formatter in ra màn hình chuỗi:
  `f"+{r['pnl']:,.0f} đ"` $\to$ biến thành **`+50 đ`**!

---

## 3. HẬU QUẢ VÀ RỦI RO KỸ THUẬT

1. **Gây ảo tưởng về kiểm định độc lập:** Người dùng và hệ thống tưởng rằng mô hình đã được kiểm tra chéo (backtested) bằng việc sinh số thực tế trên dữ liệu lịch sử của `dinhso.db`, nhưng thực tế chỉ là một **phép tính nhẩm số học** lấy WinRate của Gene nhân ngược lại chi phí và payout!
2. **Không phát hiện được suy thoái mô hình (Model Degradation):** Nếu trong 90 ngày gần nhất quy luật số học thay đổi khiến mô hình thực tế trượt liên tục (WinRate thực giảm về 10%), phép tính Fallback này vẫn lấy `lab_win_rate = 28.89%` từ Gene để báo "PnL dương +50k" và cho `PASS`!
3. **Mất uy tín hiển thị số liệu:** Số liệu `+50 đ` hay `+7,000 đ` (thay vì 50,000 đ và 7,000,000 đ) gây mất niềm tin về tính thực chiến của nền tảng.

---

## 4. KẾ HOẠCH HÀNH ĐỘNG KHẮC PHỤC TRIỆT ĐỂ (ACTION PLAN)

### Bước 1: Chuẩn hóa đơn vị hiển thị (Unit Formatting Patch)
- Trong toàn bộ báo cáo, frontend và engine:
  Mọi giá trị tiền tệ trong Sandbox phải được nhân quy chuẩn: `pnl_vnd = pnl_k * 1000` (hoặc hiển thị rõ nhãn `50,000 VNĐ` / `7,000,000 VNĐ`).

### Bước 2: Nâng cấp `RealityGapEvaluator` sang Real Inference Backtest (P0)
- Thay thế hoàn toàn nhánh Fallback số học thụ động bằng **quy trình Inference thực tế**:
  1. Tải trọng số mô hình XGBoost thực tế (`model.json` hoặc `.joblib`).
  2. Nạp feature matrix của 90 ngày gần nhất từ `cache/features/` hoặc `FeatureEngineer.build_dataset()`.
  3. Chạy `model.predict_proba(X_90d)` thực tế để sinh ra xác suất của từng số cho từng ngày.
  4. Lọc các số có $P \ge P_{abs}$ (ngưỡng tự vệ vốn của Gene).
  5. So khớp với kết quả mở thưởng của ngày hôm đó trong `dinhso.db` để đếm Hit/Miss thực tế.
  6. Tính PnL thực chiến thật 100% dựa trên các số thực sự được phát lệnh!
