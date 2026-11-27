from src.strategy.vltk.qm_time_engine import QimenTimeEngine
from src.strategy.vltk.bz_time_engine import ELEMENT_NUMBERS
from src.strategy.vltk.bz_personal_engine import _get_relation

# Bảng ánh xạ Cung Lạc Thư → Ngũ Hành (Sprint 59 T-59-D2: thêm '0' = Thổ tương ứng Trung Cung 5)
PALACE_ELEMENTS = {
    "0": "Thổ", "1": "Thủy", "2": "Thổ", "3": "Mộc", "4": "Mộc",
    "5": "Thổ", "6": "Kim", "7": "Kim", "8": "Thổ", "9": "Hỏa"
}

class QimenPersonalEngine:
    """
    Engine Kỳ Môn Cá Nhân Hóa (QM-Personal)
    """
    @classmethod
    def generate_signals(cls, qimen_data: dict, user_element: str) -> dict:
        base_result = QimenTimeEngine.generate_signals(qimen_data)
        base_signals = base_result.get("signals", [])
        base_metadata = base_result.get("metadata", {})
        
        signals_dict = {}
        
        door_num = base_metadata.get("door_num", "")
        star_num = base_metadata.get("star_num", "")
        
        for num in base_signals:
            first_digit = num[0]
            palace_element = PALACE_ELEMENTS.get(first_digit, "Thổ")
            relation = _get_relation(user_element, palace_element)
            door_name = base_metadata.get('door', '')
            signals_dict[num] = {"s": f"QM_{door_name}", "rel": relation}
            
        user_numbers = ELEMENT_NUMBERS.get(user_element, [])
        for num in user_numbers:
            if num not in signals_dict:
                signals_dict[num] = {"s": user_element, "rel": "BinhHoa"}
                
        return {
            "engine": "QM-Personal",
            "variant": "DoorStar",
            "signals": signals_dict
        }
