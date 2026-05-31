import json
import pandas as pd
from typing import List, Dict, Tuple
import logging
from src.data.database import SessionLocal, RegionalAstroCache, DailyDraw, DailyDrawMT, DailyDrawMN, EventFeatureCache

logger = logging.getLogger(__name__)

class FeatureEngineer:
    """
    Biến đổi dữ liệu Raw từ DB (Thống kê & Huyền học) thành Feature Matrix (X) và Label (y) cho XGBoost.
    """
    
    @staticmethod
    def get_shadow_pos(num_str: str) -> str:
        """Positive Shadow (Bóng dương)"""
        mapping = {'0': '5', '1': '6', '2': '7', '3': '8', '4': '9',
                   '5': '0', '6': '1', '7': '2', '8': '3', '9': '4'}
        if not num_str or len(num_str) != 2: return "99"
        return mapping[num_str[0]] + mapping[num_str[1]]

    @staticmethod
    def get_shadow_neg(num_str: str) -> str:
        """Negative Shadow (Bóng âm)"""
        mapping = {'1': '4', '4': '1', '2': '9', '9': '2', '3': '6', 
                   '6': '3', '5': '8', '8': '5', '0': '7', '7': '0'}
        if not num_str or len(num_str) != 2: return "99"
        return mapping[num_str[0]] + mapping[num_str[1]]

    @staticmethod
    def get_sub_100(num_str: str) -> str:
        """Subtract 100 (Số bù) = 100 - X"""
        try:
            val = 100 - int(num_str)
            if val == 100: val = 0 # Bù của 00 là 00
            return f"{val:02d}"
        except:
            return "99"

    @staticmethod
    def extract_bazi_features(bazi_data: dict) -> dict:
        """Trích xuất Can Chi Ngày từ Bát tự (One-Hot Encoding sẽ làm ở XGBoost)"""
        features = {}
        if not bazi_data:
            return features
            
        # Lấy Can Chi của Ngày (Day Pillar) từ String (VD: "癸卯")
        day_pillar = bazi_data.get("day", "")
        if isinstance(day_pillar, str) and len(day_pillar) >= 2:
            features["bazi_day_stem"] = day_pillar[0] # VD: 癸
            features["bazi_day_branch"] = day_pillar[1] # VD: 卯
        else:
            features["bazi_day_stem"] = "Unknown"
            features["bazi_day_branch"] = "Unknown"
            
        # Lấy Can Chi của Giờ (Hour Pillar) - Tương ứng với giờ xổ số 18:15
        hour_pillar = bazi_data.get("hour", "")
        if isinstance(hour_pillar, str) and len(hour_pillar) >= 2:
            features["bazi_hour_stem"] = hour_pillar[0]
            features["bazi_hour_branch"] = hour_pillar[1]
        else:
            features["bazi_hour_stem"] = "Unknown"
            features["bazi_hour_branch"] = "Unknown"
            
        features["bazi_day_element"] = "Unknown" # Vanly API mới không trả về element trực tiếp
        
        return features

    @staticmethod
    def extract_qimen_features(qimen_data: dict) -> dict:
        """Trích xuất các yếu tố Kỳ Môn Độn Giáp"""
        features = {}
        if not qimen_data:
            return features
            
        # API mới sử dụng juNumber, zhiFuXing, zhiShiMen
        features["qimen_ju"] = qimen_data.get("juNumber", 0) # Cục số
        features["qimen_duty_star"] = qimen_data.get("zhiFuXing", "Unknown") # Trực Phù
        features["qimen_duty_door"] = qimen_data.get("zhiShiMen", "Unknown") # Trực Sử
        
        return features

    @classmethod
    def build_dataset(cls, start_date: str = None, region_code: str = "MB") -> pd.DataFrame:
        """
        Gộp tất cả dữ liệu lại thành 1 DataFrame siêu khổng lồ (365 ngày * 100 số = 36,500 rows)
        Chỉ lấy data của một miền cụ thể (Mặc định MB)
        """
        db = SessionLocal()
        
        try:
            # 1. Lấy kết quả xổ số (Label Y) theo Vùng Miền
            if region_code == "MB":
                draws = db.query(DailyDraw).all()
            elif region_code == "MT":
                draws = db.query(DailyDrawMT).all()
            elif region_code == "MN":
                draws = db.query(DailyDrawMN).all()
            else:
                draws = db.query(DailyDraw).all()
                
            # Gộp các giải của các đài trong cùng 1 ngày (Đặc biệt quan trọng với MT và MN)
            draw_dict = {}
            for draw in draws:
                date = draw.date
                prizes = draw.get_all_prizes() if hasattr(draw, "get_all_prizes") else (json.loads(draw.all_prizes) if draw.all_prizes else {})
                if date not in draw_dict:
                    draw_dict[date] = prizes
                else:
                    for k, v in prizes.items():
                        if k in draw_dict[date]:
                            draw_dict[date][k].extend(v)
                        else:
                            draw_dict[date][k] = v
            
            # 2. Lấy dữ liệu Huyền học (Features X) theo Vùng Miền
            astro_caches = db.query(RegionalAstroCache).filter(RegionalAstroCache.region == region_code).all()
            astro_dict = {}
            for cache in astro_caches:
                bazi = json.loads(cache.bazi_features) if cache.bazi_features else {}
                qimen = json.loads(cache.qimen_features) if cache.qimen_features else {}
                
                features = {}
                features.update(cls.extract_bazi_features(bazi))
                features.update(cls.extract_qimen_features(qimen))
                astro_dict[cache.date] = features

            # Lấy Event News Cache
            event_caches = db.query(EventFeatureCache).all()
            event_dict = {}
            for cache in event_caches:
                try:
                    event_dict[cache.date] = json.loads(cache.extracted_numbers) if cache.extracted_numbers else {}
                except:
                    event_dict[cache.date] = {}

            # Sắp xếp ngày từ cũ đến mới để tính Toán cuốn chiếu (Rolling Window)
            sorted_dates = sorted(draw_dict.keys())
            
            # 2.5 TÍNH TOÁN DỮ LIỆU THỐNG KÊ (GAN, FREQ) CHO TỪNG NGÀY
            # Bắt buộc phải tính dữ liệu của ngày hôm nay bằng cách nhìn vào N ngày TRƯỚC ĐÓ
            stat_features_all_days = {}
            all_numbers = [f"{i:02d}" for i in range(100)]
            history_buffer = [] # Lưu các cặp số đã xổ
            max_gan_tracker = {num: 1 for num in all_numbers} # Initialize with 1 to avoid div zero
            prev_de_winner = None
            
            for current_date in sorted_dates:
                daily_stats = {num: {"gan": 0, "max_gan": 0, "gan_ratio": 0.0, "freq_30": 0, "freq_7": 0, "is_drop": 0, "head_freq_7": 0, "tail_freq_7": 0,
                                     "drop_count": 0, "is_shadow_pos_top_2": 0, "is_shadow_neg_top_2": 0, "is_sub_100_top_2": 0, 
                                     "is_repeat_top_full": 0, "is_repeat_top_head": 0, "is_repeat_top_tail": 0, "is_repeat_top_sum": 0} 
                               for num in all_numbers}
                
                if history_buffer:
                    # Tính GAN (Số ngày chưa nổ)
                    for num in all_numbers:
                        gan_val = 0
                        for past_lo in reversed(history_buffer):
                            if num in past_lo:
                                break
                            gan_val += 1
                        daily_stats[num]["gan"] = gan_val
                        
                        # Cập nhật Kỷ lục Gan (Max Gan)
                        if gan_val > max_gan_tracker[num]:
                            max_gan_tracker[num] = gan_val
                            
                        daily_stats[num]["max_gan"] = max_gan_tracker[num]
                        daily_stats[num]["gan_ratio"] = round(gan_val / max_gan_tracker[num], 3)
                    
                    # Tính Tần suất xuất hiện (Freq) 30 ngày và 7 ngày
                    past_30 = history_buffer[-30:]
                    past_7 = history_buffer[-7:]
                    
                    for past_lo in past_30:
                        for n in past_lo:
                            daily_stats[n]["freq_30"] += 1
                            
                    head_counts = {str(d): 0 for d in range(10)}
                    tail_counts = {str(d): 0 for d in range(10)}
                    
                    for past_lo in past_7:
                        for n in past_lo:
                            daily_stats[n]["freq_7"] += 1
                            head_counts[n[0]] += 1
                            tail_counts[n[1]] += 1
                            
                    for num in all_numbers:
                        daily_stats[num]["head_freq_7"] = head_counts[num[0]]
                        daily_stats[num]["tail_freq_7"] = tail_counts[num[1]]
                        
                    # Drop Check (Hôm qua nổ chưa?)
                    past_1 = history_buffer[-1]
                    for n in past_1:
                        daily_stats[n]["is_drop"] = 1
                        daily_stats[n]["drop_count"] += 1
                        
                    # Calculate 9 Taxonomy Features based on previous Top_2
                    if prev_de_winner:
                        shadow_pos = cls.get_shadow_pos(prev_de_winner)
                        shadow_neg = cls.get_shadow_neg(prev_de_winner)
                        comp = cls.get_sub_100(prev_de_winner)
                        prev_de_tong = str((int(prev_de_winner[0]) + int(prev_de_winner[1])) % 10)
                        
                        if shadow_pos in daily_stats: daily_stats[shadow_pos]["is_shadow_pos_top_2"] = 1
                        if shadow_neg in daily_stats: daily_stats[shadow_neg]["is_shadow_neg_top_2"] = 1
                        if comp in daily_stats: daily_stats[comp]["is_sub_100_top_2"] = 1
                        
                        if prev_de_winner in daily_stats: daily_stats[prev_de_winner]["is_repeat_top_full"] = 1
                        
                        for num in all_numbers:
                            if num[0] == prev_de_winner[0]:
                                daily_stats[num]["is_repeat_top_head"] = 1
                            if num[1] == prev_de_winner[1]:
                                daily_stats[num]["is_repeat_top_tail"] = 1
                                
                            num_tong = str((int(num[0]) + int(num[1])) % 10)
                            if num_tong == prev_de_tong:
                                daily_stats[num]["is_repeat_top_sum"] = 1
                
                stat_features_all_days[current_date] = daily_stats
                
                # Nạp KQXS ngày hôm nay vào Buffer để dùng cho ngày hôm sau
                prizes = draw_dict[current_date]
                daily_lo = []
                today_de = None
                for prize_name, p_list in prizes.items():
                    is_special = ('đặc' in prize_name.lower() or 'đb' in prize_name.lower())
                    for p in p_list:
                        if len(p) >= 2:
                            last_2 = p[-2:]
                            daily_lo.append(last_2)
                            if is_special:
                                today_de = last_2
                history_buffer.append(daily_lo)
                prev_de_winner = today_de

            # 3. Tạo Matrix (Mỗi số từ 00-99 là 1 dòng)
            rows = []
            for date_str in sorted_dates:
                prizes = draw_dict[date_str]
                
                daily_lo_counts = {f"{i:02d}": 0 for i in range(100)}
                khung3_lo_counts = {f"{i:02d}": 0 for i in range(100)}
                de_winner = None
                
                # Tính nháy lô của ngày HIỆN TẠI (Intraday)
                for prize_name, p_list in prizes.items():
                    is_special = ('đặc' in prize_name.lower() or 'đb' in prize_name.lower())
                    for p in p_list:
                        if len(p) >= 2:
                            last_2 = p[-2:]
                            daily_lo_counts[last_2] += 1
                            if is_special:
                                de_winner = last_2
                                
                # Tính nháy lô của 3 NGÀY TIẾP THEO (Khung 3)
                current_idx = sorted_dates.index(date_str)
                future_3_dates = sorted_dates[current_idx + 1 : current_idx + 4]
                for f_date in future_3_dates:
                    f_prizes = draw_dict[f_date]
                    for p_list in f_prizes.values():
                        for p in p_list:
                            if len(p) >= 2:
                                khung3_lo_counts[p[-2:]] += 1
                
                # Lấy Astro Features của ngày hôm đó
                day_features = astro_dict.get(date_str, {})
                if not day_features:
                    continue # Bỏ qua nếu ngày đó chưa có data Vanly
                
                # Tạo 100 dòng cho 100 số (00-99)
                for num in range(100):
                    num_str = f"{num:02d}"
                    row = {
                        "date": date_str,
                        "number": num, # Số từ 0-99
                        "head": num_str[0], # Chạm Đầu (String)
                        "tail": num_str[1], # Chạm Đuôi (String)
                        "sum_2": str((int(num_str[0]) + int(num_str[1])) % 10), # Tổng (String)
                        "is_double": 1 if num_str[0] == num_str[1] else 0, # Kép (0/1)
                        "match_2_hits": daily_lo_counts[num_str], # Số nháy lô Hôm Nay
                        "match_2_hits_next_3_days": khung3_lo_counts[num_str], # Số nháy lô Khung 3 Ngày
                        "is_top_2": 1 if num_str == de_winner else 0 # Đề
                    }
                    
                    # Cờ Báo Mộng / Tin tức Sự kiện
                    day_events = event_dict.get(date_str, {})
                    row["is_in_news"] = 1 if num_str in day_events else 0
                    
                    row.update(day_features)
                    
                    # GHÉP DỮ LIỆU THỐNG KÊ VÀO MA TRẬN 🚀
                    stat_feats = stat_features_all_days.get(date_str, {}).get(num_str, {})
                    row.update(stat_feats)
                    
                    rows.append(row)
                    
            df = pd.DataFrame(rows)
            logger.info(f"✅ Đã tạo Feature Matrix với {len(df)} dòng dữ liệu.")
            return df
            
        finally:
            db.close()

    @classmethod
    def build_cang_dataset(cls, start_date: str = None, region_code: str = "MB") -> pd.DataFrame:
        """
        Tạo Data Matrix cho Càng (Hàng trăm), gồm 10 số (0-9).
        Phục vụ cho luồng 3 Càng.
        """
        db = SessionLocal()
        
        try:
            draws = db.query(DailyDraw).all()
            draw_dict = {draw.date: draw.get_all_prizes() for draw in draws}
            
            astro_caches = db.query(RegionalAstroCache).filter(RegionalAstroCache.region == region_code).all()
            astro_dict = {}
            for cache in astro_caches:
                bazi = json.loads(cache.bazi_features) if cache.bazi_features else {}
                qimen = json.loads(cache.qimen_features) if cache.qimen_features else {}
                
                features = {}
                features.update(cls.extract_bazi_features(bazi))
                features.update(cls.extract_qimen_features(qimen))
                astro_dict[cache.date] = features

            sorted_dates = sorted(draw_dict.keys())
            rows = []
            
            for date_str in sorted_dates:
                prizes = draw_dict[date_str]
                cang_winner = None
                
                # Tìm Càng của giải Đặc Biệt
                for prize_name, p_list in prizes.items():
                    if 'đặc' in prize_name.lower() or 'đb' in prize_name.lower():
                        for p in p_list:
                            if len(p) >= 3:
                                cang_winner = p[-3] # Lấy số hàng trăm
                                
                if not cang_winner:
                    continue
                    
                day_features = astro_dict.get(date_str, {})
                if not day_features:
                    continue 
                
                for num in range(10):
                    num_str = str(num)
                    row = {
                        "date": date_str,
                        "cang_number": num,
                        "is_cang": 1 if num_str == cang_winner else 0
                    }
                    row.update(day_features)
                    rows.append(row)
                    
            df = pd.DataFrame(rows)
            logger.info(f"✅ Đã tạo Càng Feature Matrix với {len(df)} dòng dữ liệu.")
            return df
            
        finally:
            db.close()

if __name__ == "__main__":
    df = FeatureEngineer.build_dataset()
    print(df.head(10))
