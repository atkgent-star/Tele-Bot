import math
from datetime import datetime
from typing import Optional

_STEM_TO_ELEMENT = {
    "甲": "Moc", "乙": "Moc", "Giáp": "Moc", "Ất": "Moc",
    "丙": "Hoa", "丁": "Hoa", "Bính": "Hoa", "Đinh": "Hoa",
    "戊": "Tho", "己": "Tho", "Mậu": "Tho", "Kỷ": "Tho",
    "庚": "Kim", "辛": "Kim", "Canh": "Kim", "Tân": "Kim",
    "壬": "Thuy", "癸": "Thuy", "Nhâm": "Thuy", "Quý": "Thuy",
}

_MONTH_BRANCH_TO_JIEQI = {
    "寅": 0, "卯": 2, "辰": 4, "巳": 6, "午": 8, "未": 10,
    "申": 12, "酉": 14, "戌": 16, "亥": 18, "子": 20, "丑": 22,
}


def _estimate_jieqi_idx_from_date(date_str: str) -> Optional[int]:
    """Ước lượng chỉ số 24 tiết khí (0..23) từ ngày dương lịch (Lập Xuân ~ 04/02)."""
    try:
        dt = datetime.strptime(str(date_str)[:10], "%Y-%m-%d")
        lichun = datetime(dt.year, 2, 4)
        days_since = (dt - lichun).days % 365
        return int(days_since * 24 // 365) % 24
    except Exception:
        return None


class BaziQimenBuilder:
    @staticmethod
    def extract_bazi_features(bazi_data: dict, date_str: Optional[str] = None) -> dict:
        """Trích xuất Can Chi Ngày, Ngũ Hành và Tiết Khí từ Bát tự"""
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

        detail_stem = (
            bazi_data.get("day_detail", {}).get("stem")
            if isinstance(bazi_data.get("day_detail"), dict)
            else None
        )
        features["bazi_day_element"] = (
            _STEM_TO_ELEMENT.get(features["bazi_day_stem"])
            or _STEM_TO_ELEMENT.get(detail_stem)
            or "Unknown"
        )
        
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
            eff_date = date_str or bazi_data.get("date")
            est_idx = _estimate_jieqi_idx_from_date(eff_date) if eff_date else None
            if est_idx is not None:
                jieqi_idx = est_idx
            else:
                month_pillar = bazi_data.get("month", "")
                month_branch = month_pillar[1] if isinstance(month_pillar, str) and len(month_pillar) >= 2 else ""
                jieqi_idx = _MONTH_BRANCH_TO_JIEQI.get(month_branch, 0)
            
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

    # Sprint 59 T-59-D2: Khai thác 12.6KB Kỳ Môn 9 cung, 14 Chính Tinh Tử Vi (majorStars) & Ngũ Hành số x Can-Chi ngày
    _HADO_DIGIT_ELEMENT = {
        "1": "Thuy", "6": "Thuy",
        "2": "Hoa",  "7": "Hoa",
        "3": "Moc",  "8": "Moc",
        "4": "Kim",  "9": "Kim",
        "5": "Tho",  "0": "Tho",
    }
    _WUXING_CYCLE_ASCII = {
        "Moc":  {"SinhXuat": "Hoa",  "SinhNhap": "Thuy", "KhacXuat": "Tho",  "KhacNhap": "Kim"},
        "Hoa":  {"SinhXuat": "Tho",  "SinhNhap": "Moc",  "KhacXuat": "Kim",  "KhacNhap": "Thuy"},
        "Tho":  {"SinhXuat": "Kim",  "SinhNhap": "Hoa",  "KhacXuat": "Thuy", "KhacNhap": "Moc"},
        "Kim":  {"SinhXuat": "Thuy", "SinhNhap": "Tho",  "KhacXuat": "Moc",  "KhacNhap": "Hoa"},
        "Thuy": {"SinhXuat": "Moc",  "SinhNhap": "Kim",  "KhacXuat": "Hoa",  "KhacNhap": "Tho"},
    }
    _ZIWEI_KEY_PALACES = {"命宫": 1.5, "财帛": 1.5, "官禄": 1.2, "迁移": 1.2, "Mệnh": 1.5, "Tài Bạch": 1.5, "Quan Lộc": 1.2}

    @classmethod
    def get_number_day_relation(cls, num_str: str, day_element: str) -> str:
        """Compute Hà Đồ element relation between number 00..99 and bazi_day_element (Quan hệ Ngũ Hành số x Ngày)."""
        if not num_str or len(num_str) < 2 or day_element not in cls._WUXING_CYCLE_ASCII:
            return "Unknown"
        num_el = cls._HADO_DIGIT_ELEMENT.get(num_str[-1], "Tho")
        if num_el == day_element:
            return "BinhHoa"
        cycle = cls._WUXING_CYCLE_ASCII[num_el]
        for rel, target_el in cycle.items():
            if target_el == day_element:
                return rel
        return "Unknown"

    @staticmethod
    def extract_qimen_palace_cues(qimen_data: dict) -> dict:
        """Extract 9-palace Qimen cues (zhiFuGong, zhiShiGong, kongWangGong, maStar) for per-number mapping."""
        cues = {"zhifu_digits": set(), "zhishi_digits": set(), "kongwang_digits": set(), "mastar_digits": set()}
        if not isinstance(qimen_data, dict) or not qimen_data:
            return cues

        def _palace_to_digits(gong) -> set:
            try:
                g = int(gong)
                if 1 <= g <= 9:
                    return {str(g), str((g + 5) % 10)}
            except Exception:
                pass
            return set()

        cues["zhifu_digits"] = _palace_to_digits(qimen_data.get("zhiFuGong"))
        cues["zhishi_digits"] = _palace_to_digits(qimen_data.get("zhiShiGong"))

        kw = qimen_data.get("kongWangGong") or []
        if isinstance(kw, (list, tuple, set)):
            for g in kw:
                cues["kongwang_digits"].update(_palace_to_digits(g))
        elif kw is not None:
            cues["kongwang_digits"].update(_palace_to_digits(kw))

        ma = qimen_data.get("maStar")
        if isinstance(ma, dict):
            cues["mastar_digits"] = _palace_to_digits(ma.get("gong"))
        elif ma is not None:
            cues["mastar_digits"] = _palace_to_digits(ma)
        return cues

    @classmethod
    def extract_ziwei_digit_scores(cls, ziwei_data: dict) -> list:
        """Extract 14 Ziwei major stars from camelCase majorStars (and major_stars fallback) into per-digit scores [0..9].
        (Sửa bug major_stars -> majorStars khôi phục 14 Chính Tinh Tử Vi thành điểm phân bổ theo chữ số 0..9.)
        """
        digit_scores = [0.0] * 10
        if not isinstance(ziwei_data, dict) or "palaces" not in ziwei_data:
            return digit_scores
        palaces = ziwei_data.get("palaces")
        if isinstance(palaces, dict):
            palace_iter = [(idx, p_name, p_data) for idx, (p_name, p_data) in enumerate(palaces.items()) if isinstance(p_data, dict)]
        elif isinstance(palaces, list):
            palace_iter = [
                (int(p.get("index", idx)), str(p.get("name", "")), p)
                for idx, p in enumerate(palaces)
                if isinstance(p, dict)
            ]
        else:
            return digit_scores

        for idx, p_name, p_data in palace_iter:
            stars = p_data.get("majorStars")
            if stars is None:
                stars = p_data.get("major_stars", [])
            if not isinstance(stars, list) or not stars:
                continue
            w = cls._ZIWEI_KEY_PALACES.get(p_name, 1.0)
            n_stars = 0
            for st in stars:
                st_name = st.get("name", "") if isinstance(st, dict) else str(st)
                if st_name:
                    n_stars += 1
            if n_stars > 0:
                d_primary = idx % 10
                d_shadow = (d_primary + 5) % 10
                digit_scores[d_primary] += w * n_stars
                digit_scores[d_shadow] += 0.5 * w * n_stars
        return digit_scores
