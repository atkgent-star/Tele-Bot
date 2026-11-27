class MeihuaEngine:
    """
    Engine Mai Hoa Dịch Số (MH-FB)
    Gieo quẻ Kinh Dịch từ 5 chữ số Giải ĐB.
    Quy tắc gieo quẻ theo Tượng Số Mai Hoa:
    - Quái Thượng (Upper): Tổng 2 số đầu % 8 (0->8)
    - Quái Hạ (Lower): Tổng 3 số cuối % 8 (0->8)
    - Hào Động (Moving Line): Tổng 5 số % 6 (0->6)
    """
    
    # Tiên Thiên Bát Quái: Càn=1(Kim), Đoài=2(Kim), Ly=3(Hỏa), Chấn=4(Mộc), Tốn=5(Mộc), Khảm=6(Thủy), Cấn=7(Thổ), Khôn=8(Thổ)
    # Sprint 59 T-59-D1: Khớp đúng Ngũ Hành Bát Quái + phân tách rõ theo Quái (tránh trùng lặp chéo)
    TRIGRAM_NUMBERS = {
        1: ['01', '10', '49', '94'],  # Càn (Kim — Dương Kim 4-9)
        2: ['02', '20', '44', '99'],  # Đoài (Kim — Âm Kim 4-9)
        3: ['03', '30', '27', '72'],  # Ly (Hỏa — Hà Đồ 2-7)
        4: ['04', '40', '38', '83'],  # Chấn (Mộc — Dương Mộc 3-8)
        5: ['05', '50', '33', '88'],  # Tốn (Mộc — Âm Mộc 3-8)
        6: ['06', '60', '16', '61'],  # Khảm (Thủy — Hà Đồ 1-6)
        7: ['07', '70', '00', '55'],  # Cấn (Thổ — Dương Thổ 0-5)
        8: ['08', '80', '15', '51'],  # Khôn (Thổ — Âm Thổ 5)
    }

    # Mã nhị phân 3 hào (từ dưới lên trên: hào 1, hào 2, hào 3) chuẩn Tiên Thiên Bát Quái
    TRIGRAM_BITS = {
        1: (1, 1, 1),  # Càn
        2: (1, 1, 0),  # Đoài
        3: (1, 0, 1),  # Ly
        4: (1, 0, 0),  # Chấn
        5: (0, 1, 1),  # Tốn
        6: (0, 1, 0),  # Khảm
        7: (0, 0, 1),  # Cấn
        8: (0, 0, 0),  # Khôn
    }
    BITS_TO_TRIGRAM = {v: k for k, v in TRIGRAM_BITS.items()}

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

        # Sprint 59 T-59-D1: Lập Quẻ Biến (lật đúng hào động) & Quẻ Hỗ (hào 2-3-4 và 3-4-5)
        lines_6 = list(cls.TRIGRAM_BITS[lower_trigram]) + list(cls.TRIGRAM_BITS[upper_trigram])
        # Quẻ Biến (Transformed Hexagram)
        bien_lines = list(lines_6)
        bien_lines[moving_line - 1] = 1 - bien_lines[moving_line - 1]
        bien_lower = cls.BITS_TO_TRIGRAM[tuple(bien_lines[:3])]
        bien_upper = cls.BITS_TO_TRIGRAM[tuple(bien_lines[3:])]
        for b_pair in (f"{bien_upper}{bien_lower}", f"{bien_lower}{bien_upper}"):
            if b_pair not in signals_dict:
                signals_dict[b_pair] = {"s": "Que_Bien"}

        # Quẻ Hỗ (Mutual Hexagram: hạ hỗ = hào 2,3,4; thượng hỗ = hào 3,4,5)
        ho_lower = cls.BITS_TO_TRIGRAM[tuple(lines_6[1:4])]
        ho_upper = cls.BITS_TO_TRIGRAM[tuple(lines_6[2:5])]
        for h_pair in (f"{ho_upper}{ho_lower}", f"{ho_lower}{ho_upper}"):
            if h_pair not in signals_dict:
                signals_dict[h_pair] = {"s": "Que_Ho"}

        return {
            "engine": "MH",
            "variant": "TienThien",
            "signals": signals_dict,
            "metadata": {
                "upper_trigram": upper_trigram,
                "lower_trigram": lower_trigram,
                "moving_line": moving_line,
                "hexagram_id": f"{upper_trigram}-{lower_trigram}",
                "transformed_hexagram_id": f"{bien_upper}-{bien_lower}",
                "mutual_hexagram_id": f"{ho_upper}-{ho_lower}",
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

