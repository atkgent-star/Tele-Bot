import os
import sys
import json
from datetime import date
from collections import Counter

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.data.database import SessionLocal, DailyDraw

def main():
    db = SessionLocal()
    try:
        # Lấy toàn bộ kết quả lottery draw MB sắp xếp theo ngày giảm dần
        draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).all()
        if not draws:
            print("❌ Lỗi: Không có dữ liệu kết quả lottery draw trong database.")
            return

        print(f"📊 Đã tải {len(draws)} ngày draw_result Miền Bắc.")
        
        # Lấy danh sách kết quả lottery draw phẳng (flat list of 2-digit strings) cho mỗi ngày
        daily_numbers = []
        dates = []
        for d in draws:
            prizes = d.get_all_prizes() if hasattr(d, 'get_all_prizes') else (json.loads(d.all_prizes) if d.all_prizes else {})
            flat_today = []
            for prize_list in prizes.values():
                for p in prize_list:
                    if len(p) >= 2:
                        flat_today.append(p[-2:])
            if flat_today:
                daily_numbers.append(flat_today)
                dates.append(d.date)

        # Tính toán thống kê cho ngày tiếp theo (ngày hôm nay)
        # 1. Tần suất 30 ngày (Freq 30)
        past_30 = daily_numbers[:30]
        freq_30 = Counter([num for day in past_30 for num in day])
        
        # 2. Tần suất 7 ngày (Freq 7)
        past_7 = daily_numbers[:7]
        freq_7 = Counter([num for day in past_7 for num in day])
        
        # 3. Tính Gan (số ngày chưa nổ)
        gan = {f"{i:02d}": 0 for i in range(100)}
        for num in gan.keys():
            days_count = 0
            found = False
            for day in daily_numbers:
                if num in day:
                    found = True
                    break
                days_count += 1
            if found:
                gan[num] = days_count
            else:
                gan[num] = len(daily_numbers) # Max possible

        # 4. Tính toán Chỉ số Xác suất Thống kê Tích hợp (Statistical Probability Index - SPI)
        # Chỉ số này kết hợp Tần suất ngắn hạn (Freq 7), dài hạn (Freq 30) và Chu kỳ Gan để tính toán
        # Các số có tần suất nổ đều đặn và không bị gan quá lâu sẽ có xác suất nổ cao hơn.
        # Ngược lại, các số có gan cực cao cũng có cơ hội nổ (hồi cực).
        spi = {}
        for i in range(100):
            num_str = f"{i:02d}"
            f30 = freq_30.get(num_str, 0)
            f7 = freq_7.get(num_str, 0)
            g = gan.get(num_str, 0)
            
            # Công thức xác suất thống kê:
            # - Điểm cộng cho tần suất cao (đang vào form/hot): +f30 * 1.5 + f7 * 3.5
            # - Điểm trừ nếu gan quá lâu hoặc điểm cộng nếu gan đạt chu kỳ chín muồi (gan từ 5 - 15 ngày):
            gan_factor = 0
            if 5 <= g <= 15:
                gan_factor = 10 - abs(10 - g) # Cao nhất tại ngày thứ 10
            elif g > 15:
                gan_factor = - (g - 15) * 0.5 # Giảm điểm nếu gan quá lì
                
            score = (f30 * 1.5) + (f7 * 3.5) + gan_factor
            
            # Quy đổi điểm số thành xác suất phần trăm ước lượng (normalization)
            spi[num_str] = {
                "score": score,
                "freq_30": f30,
                "freq_7": f7,
                "gan": g
            }

        # Sắp xếp và lấy top 10 theo SPI
        sorted_spi = sorted(spi.items(), key=lambda x: x[1]["score"], reverse=True)[:10]

        # In báo cáo markdown
        print("\nRESULTS_START")
        print(f"## 📊 BÁO CÁO THỐNG KÊ XÁC SUẤT 10 CON SỐ CHO NGÀY HÔM NAY ({date.today().isoformat()})")
        print("\n| Hạng | Số | Điểm SPI | Tần suất 30 ngày (Nháy) | Tần suất 7 ngày (Nháy) | Số ngày chưa nổ (Gan) | Đánh giá |")
        print("|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")
        for idx, (num, val) in enumerate(sorted_spi):
            # Tính phần trăm xác suất tương đối
            eval_str = "🟢 Cực Hot (Mạch nổ mạnh)"
            if val["freq_7"] >= 3:
                eval_str = "🟢 Cực Hot (Mạch nổ mạnh)"
            elif val["gan"] >= 10:
                eval_str = "🟡 Số Gan Chín Muồi"
            elif val["freq_30"] >= 10:
                eval_str = "🟢 Tần suất đều"
            else:
                eval_str = "⚪ Trung bình"
                
            print(f"| {idx+1} | **{num}** | {val['score']:.1f} | {val['freq_30']} | {val['freq_7']} | {val['gan']} ngày | {eval_str} |")
        print("RESULTS_END")

    finally:
        db.close()

if __name__ == "__main__":
    main()
