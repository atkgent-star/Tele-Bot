import math

class BaziQimenBuilder:
    @staticmethod
    def extract_bazi_features(bazi_data: dict) -> dict:
        """Trích xuất Can Chi Ngày từ Bát tự"""
        features = {}
        if not bazi_data:
            return features
            
        day_pillar = bazi_data.get("day", "")
        if isinstance(day_pillar, str) and len(day_pillar) >= 2:
            features["bazi_day_stem"] = day_pillar[0]
            features["bazi_day_branch"] = day_pillar[1]
        else:
            features["bazi_day_stem"] = "Unknown"
            features["bazi_day_branch"] = "Unknown"
            
        hour_pillar = bazi_data.get("hour", "")
        if isinstance(hour_pillar, str) and len(hour_pillar) >= 2:
            features["bazi_hour_stem"] = hour_pillar[0]
            features["bazi_hour_branch"] = hour_pillar[1]
        else:
            features["bazi_hour_stem"] = "Unknown"
            features["bazi_hour_branch"] = "Unknown"
            
        features["bazi_day_element"] = "Unknown"
        
        jieqi_name = bazi_data.get("jieqi", "")
        if not jieqi_name:
            jieqi_name = bazi_data.get("solar_term", "")
            
        JIEQI_LIST = [
            "Lập Xuân", "Vũ Thủy", "Kinh Trập", "Xuân Phân", "Thanh Minh", "Cốc Vũ",
            "Lập Hạ", "Tiểu Mãn", "Mang Chủng", "Hạ Chí", "Tiểu Thử", "Đại Thử",
            "Lập Thu", "Xử Thử", "Bạch Lộ", "Thu Phân", "Hàn Lộ", "Sương Giáng",
            "Lập Đông", "Tiểu Tuyết", "Đại Tuyết", "Đông Chí", "Tiểu Hàn", "Đại Hàn"
        ]
        
        try:
            jieqi_idx = JIEQI_LIST.index(jieqi_name)
        except ValueError:
            jieqi_idx = 0
            
        features["tiet_khi_sin"] = math.sin(2 * math.pi * jieqi_idx / 24)
        features["tiet_khi_cos"] = math.cos(2 * math.pi * jieqi_idx / 24)
        
        return features

    @staticmethod
    def extract_qimen_features(qimen_data: dict) -> dict:
        """Trích xuất các yếu tố Kỳ Môn Độn Giáp"""
        features = {}
        if not qimen_data:
            return features
            
        features["qimen_ju"] = qimen_data.get("juNumber", 0)
        features["qimen_duty_star"] = qimen_data.get("zhiFuXing", "Unknown")
        features["qimen_duty_door"] = qimen_data.get("zhiShiMen", "Unknown")
        
        return features
