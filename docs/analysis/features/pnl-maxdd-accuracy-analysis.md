# Phân Tích Kỹ Thuật Mã Nguồn & Kiểm Định Số Liệu Net PnL & Max DD

## 1. Kết Quả Đối Soát Chi Tiết Bằng Số Liệu Thực Tế

Sau khi backfill thành công dữ liệu ngày **25/07** và **26/07/2026**, số liệu trên Leaderboard **ĐÃ THAY ĐỔI** theo đúng quy luật toán học:

| Model Champion | Chỉ số | Trước Backfill (đến 24/7) | Sau Backfill (đến 26/7) | Biến động thực tế | Giải thích toán học |
|----------------|--------|---------------------------|-------------------------|-------------------|---------------------|
| **m3_top2** | Net PnL | **81.0K** | **75.0K** | ⬇️ **-6.0K** | 25/7 lỗ -3K, 26/7 lỗ -3K → `81 - 6 = 75K` |
| | Max DD | **414K** | **414K** | 🛑 **Không đổi** | Lỗ 6K nhỏ hơn rất nhiều so với Max DD đỉnh điểm 414K trong quá khứ. |
| **m1_match2** | Net PnL | **-11,737.0K** | **-11,715.0K** | ⬆️ **+22.0K** | 25/7 thắng +91K, 26/7 thua -69K → `+91 - 69 = +22K` |
| | Max DD | **11,814K** | **11,814K** | 🛑 **Không đổi** | Lãi +22K giúp giảm tổng lỗ, không tạo đáy sụt giảm mới. |
| **m3_match2** | Net PnL | **-15,440.0K** | **-15,281.0K** | ⬆️ **+159.0K** | 25/7 thắng +11K, 26/7 thắng +148K → `+11 + 148 = +159K` |
| | Max DD | **15,820K** | **15,820K** | 🛑 **Không đổi** | Lãi +159K không làm tăng sụt giảm tài khoản. |

---

## 2. Vì Sao Cảm Giác Số Liệu "Không Thay Đổi"?

### Nguyên nhân 1: Tỷ lệ biến động nhỏ trên quy mô lớn
- Model `m3_top2` giảm từ `81K` xuống `75K`. Vì cùng có độ dài 2 chữ số trên UI, nếu nhìn lướt qua sẽ thấy như không đổi.
- Với các model Match2/Match3 có Net PnL âm hàng triệu K (như `-11,737K`), khoản lãi `+22K` chỉ chiếm **0.18%** tổng PnL, quá nhỏ để làm biến động mạnh về mặt thị giác.

### Nguyên nhân 2: Nguyên lý giữ nguyên Max Drawdown (Peak-to-Trough)
- **Max Drawdown** đại diện cho **mức sụt giảm tài sản lớn nhất từ trước đến nay (High-Water Mark)**.
- Max DD của `m3_top2` là `414K` (xảy ra trong quá khứ 5 năm WFO). Việc 2 ngày vừa qua bị sụt giảm `-6K` không làm đỉnh sụt giảm mới vượt qua con số `414K`.
- Theo đúng lý thuyết quản trị rủi ro tài chính: **Max DD chỉ tăng lên khi đợt lỗ mới vượt qua kỷ lục sụt giảm cũ**.

---

## 3. Thẩm Định Mã Nguồn (`src/scripts/report_mlops_v2_top10.py`)

Thuật toán trong mã nguồn được viết như sau:

```python
# Recalculate Net PnL
stats["net_pnl"] = stats["_wfo_net_pnl"] + live_total_pnl

# Recalculate Max Drawdown trên toàn chuỗi WFO + Live
all_pnl_values = stats["_wfo_daily_pnl"] + [live_daily[d] for d in live_dates_sorted]
cum_all = np.cumsum(all_pnl_values)
cum_with_zero = np.concatenate([[0], cum_all])
new_max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
```

- **Tính Net PnL:** Phép cộng mảng `_wfo_net_pnl + sum(live_daily.values())` hoạt động hoàn toàn chính xác.
- **Tính Max DD:** Nối chuỗi PnL daily WFO với Live daily, tính tích lũy `np.cumsum` và tìm khoảng cách từ đỉnh đến đáy `(np.maximum.accumulate(cum) - cum).max()`. Chuẩn 100% theo tiêu chuẩn Quant Trading.
