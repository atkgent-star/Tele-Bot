import sqlite3
import json

def get_stats():
    conn = sqlite3.connect("dinhso.db")
    cur = conn.cursor()
    
    cur.execute("SELECT date, all_prizes FROM daily_draws ORDER BY date DESC LIMIT 100")
    rows = cur.fetchall()
    
    if not rows: return
    
    max_date = rows[0][0]
    
    freq_30 = {f"{i:02d}": 0 for i in range(100)}
    gan = {f"{i:02d}": 0 for i in range(100)}
    
    for i in range(min(30, len(rows))):
        prizes = json.loads(rows[i][1])
        for p_list in prizes.values():
            for p in p_list:
                if len(p) >= 2:
                    freq_30[p[-2:]] += 1
                    
    for num in gan.keys():
        days_not_seen = 0
        for i in range(len(rows)):
            prizes = json.loads(rows[i][1])
            found = False
            for p_list in prizes.values():
                for p in p_list:
                    if len(p) >= 2 and p[-2:] == num:
                        found = True
                        break
                if found: break
            if found:
                break
            days_not_seen += 1
        gan[num] = days_not_seen

    hot = sorted(freq_30.items(), key=lambda x: x[1], reverse=True)[:10]
    gan_sorted = sorted(gan.items(), key=lambda x: x[1], reverse=True)[:10]
    
    with open(".abi_cache/tmp/top10_stats.txt", "w", encoding="utf-8") as f:
        f.write(f"Ngày thống kê: {max_date}\n\n")
        f.write("🔥 TOP 10 MÃ TÀI SẢN NÓNG (TẦN SUẤT 30 NGÀY):\n")
        for num, freq in hot:
            f.write(f"- Mã: {num} | Tần suất (30 ngày): {freq} lần | Nhịp Gan: {gan[num]} ngày\n")
            
        f.write("\n🧊 TOP 10 MÃ TÀI SẢN GAN (LÂU CHƯA KHỚP NHẤT):\n")
        for num, g in gan_sorted:
            f.write(f"- Mã: {num} | Nhịp Gan: {g} ngày | Tần suất (30 ngày): {freq_30[num]} lần\n")

if __name__ == "__main__":
    get_stats()
