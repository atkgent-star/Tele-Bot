import json

# Ánh xạ Ngũ Hành sang số Hà Đồ
ELEMENT_NUMBERS = {
    "Mộc": ["03", "30", "08", "80", "38", "83", "33", "88"],
    "Hỏa": ["02", "20", "07", "70", "27", "72", "22", "77"],
    "Thổ": ["00", "05", "50", "55"],
    "Kim": ["04", "40", "09", "90", "49", "94", "44", "99"],
    "Thủy": ["01", "10", "06", "60", "16", "61", "11", "66"]
}

# Thiên Can
STEM_ELEMENTS = {
    "Giáp": "Mộc", "Ất": "Mộc",
    "Bính": "Hỏa", "Đinh": "Hỏa",
    "Mậu": "Thổ", "Kỷ": "Thổ",
    "Canh": "Kim", "Tân": "Kim",
    "Nhâm": "Thủy", "Quý": "Thủy"
}

# Địa Chi
BRANCH_ELEMENTS = {
    "Dần": "Mộc", "Mão": "Mộc",
    "Tỵ": "Hỏa", "Ngọ": "Hỏa",
    "Thân": "Kim", "Dậu": "Kim",
    "Hợi": "Thủy", "Tý": "Thủy",
    "Thìn": "Thổ", "Tuất": "Thổ", "Sửu": "Thổ", "Mùi": "Thổ"
}

class BaziTimeEngine:
    """
    Engine Bát Tự (BZ-Time) - Layer 1A
    Sử dụng dữ liệu Bát Tự (Can Chi Ngày/Giờ) để sinh tín hiệu theo số Hà Đồ.
    """
    
    @classmethod
    def extract_element_numbers(cls, element_name: str) -> list:
        return ELEMENT_NUMBERS.get(element_name, [])

    @classmethod
    def generate_signals(cls, bazi_data: dict) -> dict:
        """
        Input: bazi_data = {"day": {"stem": "Đinh", "branch": "Hợi"}, "hour": {"stem": "Bính", "branch": "Ngọ"}, ...}
               Hoặc bazi_data = {"day": "癸卯", "hour": "甲辰"} (từ Vanly API gốc)
        """
        if not bazi_data:
            return {"engine": "BZ-Time", "variant": "DayHour", "signals": [], "metadata": {}}

        signals = set()
        metadata = {}

        # Mappings chuyển chữ Hán sang tiếng Việt để engine nhận dạng
        CHINESE_STEMS = {
            "甲": "Giáp", "乙": "Ất", "丙": "Bính", "丁": "Đinh", "戊": "Mậu",
            "己": "Kỷ", "庚": "Canh", "辛": "Tân", "壬": "Nhâm", "癸": "Quý"
        }
        CHINESE_BRANCHES = {
            "子": "Tý", "丑": "Sửu", "寅": "Dần", "卯": "Mão", "辰": "Thìn",
            "巳": "Tỵ", "午": "Ngọ", "未": "Mùi", "申": "Thân", "酉": "Dậu",
            "戌": "Tuất", "亥": "Hợi"
        }

        try:
            # 1. Parse Trụ Ngày (Day Pillar)
            day_detail = bazi_data.get("day_detail") or bazi_data.get("day")
            if isinstance(day_detail, dict):
                day_stem = day_detail.get("stem", "")
                day_branch = day_detail.get("branch", "")
            elif isinstance(day_detail, str) and len(day_detail) >= 2:
                day_stem = CHINESE_STEMS.get(day_detail[0], day_detail[0])
                day_branch = CHINESE_BRANCHES.get(day_detail[1], day_detail[1])
            else:
                day_stem = ""
                day_branch = ""

            if day_stem in STEM_ELEMENTS:
                metadata["day_stem_element"] = STEM_ELEMENTS[day_stem]
                signals.update(cls.extract_element_numbers(STEM_ELEMENTS[day_stem]))
                
            if day_branch in BRANCH_ELEMENTS:
                metadata["day_branch_element"] = BRANCH_ELEMENTS[day_branch]
                signals.update(cls.extract_element_numbers(BRANCH_ELEMENTS[day_branch]))

            # 2. Parse Trụ Giờ (Hour Pillar)
            hour_detail = bazi_data.get("hour_detail") or bazi_data.get("hour")
            if isinstance(hour_detail, dict):
                hour_stem = hour_detail.get("stem", "")
                hour_branch = hour_detail.get("branch", "")
            elif isinstance(hour_detail, str) and len(hour_detail) >= 2:
                hour_stem = CHINESE_STEMS.get(hour_detail[0], hour_detail[0])
                hour_branch = CHINESE_BRANCHES.get(hour_detail[1], hour_detail[1])
            else:
                hour_stem = ""
                hour_branch = ""
            
            if hour_stem in STEM_ELEMENTS:
                metadata["hour_stem_element"] = STEM_ELEMENTS[hour_stem]
                signals.update(cls.extract_element_numbers(STEM_ELEMENTS[hour_stem]))
                
            if hour_branch in BRANCH_ELEMENTS:
                metadata["hour_branch_element"] = BRANCH_ELEMENTS[hour_branch]
                signals.update(cls.extract_element_numbers(BRANCH_ELEMENTS[hour_branch]))
                
        except Exception as e:
            metadata["error"] = str(e)
            
        return {
            "engine": "BZ-Time",
            "variant": "DayHour",
            "signals": sorted(list(signals)),
            "metadata": metadata
        }

    @classmethod
    def generate_signals_3d(cls, bazi_data: dict) -> dict:
        """
        Sinh 3D signals từ 2 trụ quan trọng nhất: Day Stem + Hour Stem.
        Cố ý BỎ Branch để giảm signal coverage xuống ~5-8% thay vì 72%.
        ML model sẽ tự học weighted combination của engine này với các engine khác.
        """
        result = cls.generate_signals(bazi_data)
        md = result["metadata"]
        
        base_nums = {
            "Mộc": ["3", "8"],
            "Hỏa": ["2", "7"],
            "Thổ": ["5", "0"],
            "Kim": ["4", "9"],
            "Thủy": ["1", "6"]
        }
        
        # Chỉ lấy 2 Can (Stem) chính — bỏ Chi (Branch)
        key_elems = [
            md.get("day_stem_element"),   # Thiên Can Ngày — quan trọng nhất
            md.get("hour_stem_element"),  # Thiên Can Giờ — quan trọng thứ 2
        ]
        valid_elems = [e for e in key_elems if e]
        
        if not valid_elems:
            return {"engine": "BZ-Time", "variant": "DayHour_3D", "signals": [], "metadata": md}
        
        available_digits = []
        for e in valid_elems:
            available_digits.extend(base_nums[e])
        # Dedupe nhưng giữ thứ tự (Day Stem ưu tiên hơn)
        seen = set()
        unique_digits = []
        for d in available_digits:
            if d not in seen:
                seen.add(d)
                unique_digits.append(d)
        
        signals_3d = set()
        import itertools
        # combinations_with_replacement(max 4 digits, 3)
        # Nếu 2 phần tử khác → 4 digits → ~20 combos × avg 3.5 perms ≈ 40-60 signals (~5%)
        # Nếu 2 phần tử giống → 2 digits → 4 combos × avg 2 perms ≈ 8 signals (<1%)
        for combo in itertools.combinations_with_replacement(unique_digits, 3):
            for p in set(itertools.permutations(combo)):
                signals_3d.add("".join(p))
                        
        return {
            "engine": "BZ-Time",
            "variant": "DayHour_3D",
            "signals": sorted(list(signals_3d)),
            "metadata": md
        }

