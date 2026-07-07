class QimenTimeEngine:
    """
    Engine Kỳ Môn Độn Giáp (QM-Time) - Layer 1A
    Sử dụng dữ liệu Kỳ Môn (Bát Môn, Cửu Tinh) để sinh tín hiệu dựa trên Lạc Thư.
    """
    
    # Ánh xạ Bát Môn ra Cung Lạc Thư
    DOORS = {
        "Hưu": "1", "Tử": "2", "Thương": "3", "Đỗ": "4",
        "Trung": "5", "Khai": "6", "Kinh": "7", "Sinh": "8", "Cảnh": "9",
        "休": "1", "死": "2", "伤": "3", "杜": "4",
        "中": "5", "开": "6", "惊": "7", "生": "8", "景": "9"
    }
    
    # Ánh xạ Cửu Tinh ra Cung Lạc Thư
    STARS = {
        "Bồng": "1", "Nhuế": "2", "Xung": "3", "Phụ": "4",
        "Cầm": "5", "Tâm": "6", "Trụ": "7", "Nhiệm": "8", "Anh": "9",
        "蓬": "1", "芮": "2", "冲": "3", "辅": "4",
        "禽": "5", "心": "6", "柱": "7", "任": "8", "英": "9"
    }

    @classmethod
    def generate_signals(cls, qimen_data: dict) -> dict:
        """
        Input: qimen_data (Dict lấy từ Vanly JSON API)
        """
        if not qimen_data:
            return {"engine": "QM-Time", "variant": "DoorStar", "signals": [], "metadata": {}}

        signals = set()
        metadata = {}

        try:
            # Trích xuất Trực Sử (Môn)
            zhi_shi = qimen_data.get("zhiShi", "") or qimen_data.get("zhiShiMen", "")
            # Trích xuất Trực Phù (Tinh)
            zhi_fu = qimen_data.get("zhiFu", "") or qimen_data.get("zhiFuXing", "")
            
            door_num = ""
            star_num = ""
            
            # Quét tìm Môn
            for key, val in cls.DOORS.items():
                if key in zhi_shi:
                    door_num = val
                    metadata["door"] = key
                    metadata["door_num"] = val
                    break
            
            # Quét tìm Tinh
            for key, val in cls.STARS.items():
                if key in zhi_fu:
                    star_num = val
                    metadata["star"] = key
                    metadata["star_num"] = val
                    break
            
            if door_num and star_num:
                # Tổ hợp Môn - Tinh
                signals.add(f"{door_num}{star_num}")
                signals.add(f"{star_num}{door_num}")
                
                # Tổ hợp shadow Âm Dương của Lạc Thư (VD: 1 shadow 6, 2 shadow 7)
                door_shadow = str((int(door_num) + 5) % 10)
                star_shadow = str((int(star_num) + 5) % 10)
                
                signals.add(f"{door_shadow}{star_num}")
                signals.add(f"{door_num}{star_shadow}")
                signals.add(f"{door_shadow}{star_shadow}")

        except Exception as e:
            metadata["error"] = str(e)
            
        return {
            "engine": "QM-Time",
            "variant": "DoorStar",
            "signals": sorted(list(signals)),
            "metadata": metadata
        }

    @classmethod
    def generate_signals_3d(cls, qimen_data: dict) -> dict:
        """
        Sinh 3D signals từ Trực Sử (Môn) + Trực Phù (Tinh) + Shadow Môn.
        Cố ý BỎ Shadow Tinh để giữ signal coverage ~5-10% thay vì ~12%.
        ML model tự học weighted combination với các engine khác.
        """
        if not qimen_data:
            return {"engine": "QM-Time", "variant": "DoorStar_3D", "signals": [], "metadata": {}}

        signals_3d = set()
        metadata = {}

        try:
            zhi_shi = qimen_data.get("zhiShi", "") or qimen_data.get("zhiShiMen", "")
            zhi_fu = qimen_data.get("zhiFu", "") or qimen_data.get("zhiFuXing", "")
            
            door_num = ""
            star_num = ""
            
            for key, val in cls.DOORS.items():
                if key in zhi_shi:
                    door_num = val
                    break
            
            for key, val in cls.STARS.items():
                if key in zhi_fu:
                    star_num = val
                    break
            
            if door_num and star_num:
                # Chỉ dùng 3 giá trị: Door, Star, Door Shadow (bỏ Star Shadow)
                # Shadow Dương của Lạc Thư: 1↔6, 2↔7, 3↔8, 4↔9, 5↔0
                door_shadow = str((int(door_num) + 5) % 10)
                
                # 3 giá trị cốt lõi
                core_vals = [door_num, star_num, door_shadow]
                
                import itertools
                # combinations_with_replacement(3 values, 3) = C(5,3) = 10 combos
                # × set(permutations) ≈ 20-50 signals ≈ 2-5% của 1000
                for combo in itertools.combinations_with_replacement(core_vals, 3):
                    for p in set(itertools.permutations(combo)):
                        signals_3d.add("".join(p))

                metadata["door_num"] = door_num
                metadata["star_num"] = star_num
                metadata["door_shadow"] = door_shadow
                
        except Exception as e:
            metadata["error"] = str(e)
            
        return {
            "engine": "QM-Time",
            "variant": "DoorStar_3D",
            "signals": sorted(list(signals_3d)),
            "metadata": metadata
        }


