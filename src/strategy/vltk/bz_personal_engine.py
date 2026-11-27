import json
from src.strategy.vltk.bz_time_engine import ELEMENT_NUMBERS, STEM_ELEMENTS, BRANCH_ELEMENTS

# Bảng Ngũ Hành tương tác (Sinhkhac relationship)
WUXING_CYCLE = {
    "Mộc": {"SinhXuat": "Hỏa", "SinhNhap": "Thủy", "KhacXuat": "Thổ", "KhacNhap": "Kim"},
    "Hỏa": {"SinhXuat": "Thổ", "SinhNhap": "Mộc", "KhacXuat": "Kim", "KhacNhap": "Thủy"},
    "Thổ": {"SinhXuat": "Kim", "SinhNhap": "Hỏa", "KhacXuat": "Thủy", "KhacNhap": "Mộc"},
    "Kim": {"SinhXuat": "Thủy", "SinhNhap": "Thổ", "KhacXuat": "Mộc", "KhacNhap": "Hỏa"},
    "Thủy": {"SinhXuat": "Mộc", "SinhNhap": "Kim", "KhacXuat": "Hỏa", "KhacNhap": "Thổ"},
}

def _get_relation(user_el: str, target_el: str) -> str:
    """Tra bảng Ngũ Hành xác định quan hệ."""
    if user_el == target_el:
        return "BinhHoa"
    cycle = WUXING_CYCLE.get(user_el, {})
    for rel, el in cycle.items():
        if el == target_el:
            return rel
    return "Unknown"

class BaziPersonalEngine:
    """
    Engine Bát Tự Cá Nhân Hóa (BZ-Personal)
    """
    @classmethod
    def generate_signals(cls, bazi_data: dict, user_element: str) -> dict:
        signals_dict = {}  # Key=số 2 chữ số, Value=metadata dict
        
        # 1. Lấy số của Bản Mệnh User
        user_numbers = ELEMENT_NUMBERS.get(user_element, [])
        for num in user_numbers:
            signals_dict[num] = {"s": user_element, "rel": "BinhHoa"}
            
        if not bazi_data:
            return {"engine": "BZ-Personal", "variant": "DayHour", "signals": signals_dict}
            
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
            # Parse Trụ Ngày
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
                
            day_stem_element = STEM_ELEMENTS.get(day_stem)
            day_branch_element = BRANCH_ELEMENTS.get(day_branch)
            
            elements_to_process = []
            if day_stem_element:
                elements_to_process.append((day_stem_element, f"Can_Ngay_{day_stem_element}"))
            if day_branch_element:
                elements_to_process.append((day_branch_element, f"Chi_Ngay_{day_branch_element}"))
                
            for element, source_label in elements_to_process:
                relation = _get_relation(user_element, element)
                for num in ELEMENT_NUMBERS.get(element, []):
                    if num in signals_dict:
                        # Sprint 59 T-59-D2: Chỉ cập nhật rel từ Trụ Ngày nếu trước đó là Bản Mệnh (không ghi đè chéo)
                        if signals_dict[num].get("s") == user_element:
                            signals_dict[num]["rel"] = relation
                    else:
                        signals_dict[num] = {"s": source_label, "rel": relation}
                        
            # Parse Trụ Giờ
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
                
            hour_stem_element = STEM_ELEMENTS.get(hour_stem)
            hour_branch_element = BRANCH_ELEMENTS.get(hour_branch)
            
            elements_to_process_hour = []
            if hour_stem_element:
                elements_to_process_hour.append((hour_stem_element, f"Can_Gio_{hour_stem_element}"))
            if hour_branch_element:
                elements_to_process_hour.append((hour_branch_element, f"Chi_Gio_{hour_branch_element}"))
                
            for element, source_label in elements_to_process_hour:
                relation = _get_relation(user_element, element)
                for num in ELEMENT_NUMBERS.get(element, []):
                    if num not in signals_dict:
                        signals_dict[num] = {"s": source_label, "rel": relation}
                        
        except Exception as e:
            pass

        return {
            "engine": "BZ-Personal",
            "variant": "DayHour",
            "signals": signals_dict
        }
