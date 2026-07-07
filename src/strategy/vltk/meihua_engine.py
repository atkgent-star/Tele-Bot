class MeihuaEngine:
    """
    Engine Mai Hoa Dịch Số (MH-FB)
    Gieo quẻ Kinh Dịch từ 5 chữ số Giải ĐB.
    Quy tắc gieo quẻ theo Tượng Số Mai Hoa:
    - Quái Thượng (Upper): Tổng 2 số đầu % 8 (0->8)
    - Quái Hạ (Lower): Tổng 3 số cuối % 8 (0->8)
    - Hào Động (Moving Line): Tổng 5 số % 6 (0->6)
    """
    
    # Tiên Thiên Bát Quái: Càn=1, Đoài=2, Ly=3, Chấn=4, Tốn=5, Khảm=6, Cấn=7, Khôn=8
    # Quy ước số theo Tiên Thiên:
    TRIGRAM_NUMBERS = {
        1: ['01', '10', '16', '61'], # Càn (Kim)
        2: ['02', '20', '27', '72'], # Đoài (Kim)
        3: ['03', '30', '27', '72'], # Ly (Hỏa)
        4: ['04', '40', '38', '83'], # Chấn (Mộc)
        5: ['05', '50', '38', '83'], # Tốn (Mộc)
        6: ['06', '60', '16', '61'], # Khảm (Thủy)
        7: ['07', '70', '50', '05'], # Cấn (Thổ)
        8: ['08', '80', '50', '05']  # Khôn (Thổ)
    }

    @classmethod
    def get_trigram(cls, sum_val: int) -> int:
        rem = sum_val % 8
        return 8 if rem == 0 else rem
        
    @classmethod
    def get_moving_line(cls, sum_val: int) -> int:
        rem = sum_val % 6
        return 6 if rem == 0 else rem

    @classmethod
    def generate_signals(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "MH", "variant": "TienThien", "signals": {}, "metadata": {}}
            
        sum_upper = int(seed_5d[0]) + int(seed_5d[1])
        sum_lower = int(seed_5d[2]) + int(seed_5d[3]) + int(seed_5d[4])
        sum_total = sum_upper + sum_lower
        
        upper_trigram = cls.get_trigram(sum_upper)
        lower_trigram = cls.get_trigram(sum_lower)
        moving_line = cls.get_moving_line(sum_total)
        
        # Lấy cặp số của Quái Thượng và Quái Hạ (Quẻ Chủ)
        signals_dict = {}
        for num in cls.TRIGRAM_NUMBERS[upper_trigram]:
            signals_dict[num] = {"s": "Thuong_Que"}
        for num in cls.TRIGRAM_NUMBERS[lower_trigram]:
            if num not in signals_dict:
                signals_dict[num] = {"s": "Ha_Que"}
        
        # Ghép 2 Quái tạo thành số có 2 chữ số (VD Thượng 2, Hạ 8 -> 28, 82)
        pair1 = f"{upper_trigram}{lower_trigram}"
        pair2 = f"{lower_trigram}{upper_trigram}"
        if pair1 not in signals_dict: signals_dict[pair1] = {"s": "Ghep_Que"}
        if pair2 not in signals_dict: signals_dict[pair2] = {"s": "Ghep_Que_Lon"}
        
        # Số Hào Động
        mov_str = f"0{moving_line}"
        if mov_str not in signals_dict: signals_dict[mov_str] = {"s": "Hao_Dong"}
        
        return {
            "engine": "MH",
            "variant": "TienThien",
            "signals": signals_dict,
            "metadata": {
                "upper_trigram": upper_trigram,
                "lower_trigram": lower_trigram,
                "moving_line": moving_line,
                "hexagram_id": f"{upper_trigram}-{lower_trigram}"
            }
        }

    @classmethod
    def generate_signals_3d(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "MH", "variant": "TienThien_3D", "signals": {}, "metadata": {}}
            
        sum_upper = int(seed_5d[0]) + int(seed_5d[1])
        sum_lower = int(seed_5d[2]) + int(seed_5d[3]) + int(seed_5d[4])
        sum_total = sum_upper + sum_lower
        
        upper_trigram = cls.get_trigram(sum_upper)
        lower_trigram = cls.get_trigram(sum_lower)
        moving_line = cls.get_moving_line(sum_total)
        
        signals_3d = {}
        
        # Combo 3 chiều: Upper + Lower + Moving
        combo1 = f"{upper_trigram}{lower_trigram}{moving_line}"
        combo2 = f"{lower_trigram}{upper_trigram}{moving_line}"
        combo3 = f"{moving_line}{upper_trigram}{lower_trigram}"
        combo4 = f"{upper_trigram}{moving_line}{lower_trigram}"
        
        for c in [combo1, combo2, combo3, combo4]:
            if len(c) == 3 and c.isdigit():
                signals_3d[c.zfill(3)] = {"s": "Trigram3D"}
                
        # Lấy cặp 2 chữ số (của 2D) ghép với số còn lại
        for num in cls.TRIGRAM_NUMBERS[upper_trigram]:
            signals_3d[f"{moving_line}{num}"] = {"s": "Thuong_Dong_3D"}
            signals_3d[f"{num}{moving_line}"] = {"s": "Thuong_Dong_3D"}
        for num in cls.TRIGRAM_NUMBERS[lower_trigram]:
            signals_3d[f"{moving_line}{num}"] = {"s": "Ha_Dong_3D"}
            signals_3d[f"{num}{moving_line}"] = {"s": "Ha_Dong_3D"}
            
        return {
            "engine": "MH",
            "variant": "TienThien_3D",
            "signals": signals_3d,
            "metadata": {
                "upper_trigram": upper_trigram,
                "lower_trigram": lower_trigram,
                "moving_line": moving_line,
                "hexagram_id": f"{upper_trigram}-{lower_trigram}"
            }
        }

