from datetime import datetime
from src.astro.meihua_oracle import MeihuaOracle

class MeihuaTimeEngine:
    """
    Engine Mai Hoa Dịch Số (MH-Time) - Layer 1A
    Gieo quẻ dựa trên mốc thời gian chuẩn của từng Miền để sinh dãy số.
    Sử dụng chỉ số Tiên Thiên Bát Quái (1-8).
    """
    
    # Giờ chốt số chuẩn
    REGIONS = {
        "MB": {"hour": 18, "minute": 15},
        "MT": {"hour": 17, "minute": 15},
        "MN": {"hour": 16, "minute": 15}
    }

    @classmethod
    def get_changed_trigram_idx(cls, original_idx: int, line_to_flip: int) -> int:
        """Lật 1 hào (1,2,3) trong quẻ đơn (trigram) để tìm quẻ mới."""
        from src.astro.meihua_oracle import TRIGRAM_TO_BIN
        # Binary của Tiên Thiên: '000' đến '111'
        bin_str = list(TRIGRAM_TO_BIN[original_idx])
        # Hào 1 ở dưới cùng (index 2 trong chuỗi), hào 3 ở trên cùng (index 0)
        str_idx = 3 - line_to_flip
        bin_str[str_idx] = "0" if bin_str[str_idx] == "1" else "1"
        new_bin = "".join(bin_str)
        # Tìm lại index
        return TRIGRAM_TO_BIN.index(new_bin)

    @classmethod
    def generate_signals(cls, date_str: str, region: str) -> dict:
        """
        Input: date_str (YYYY-MM-DD), region (MB/MT/MN)
        """
        if region not in cls.REGIONS:
            return {"engine": "MH-Time", "variant": "GiaoDich", "signals": [], "metadata": {}}

        signals = set()
        metadata = {}

        try:
            time_info = cls.REGIONS[region]
            dt = datetime.strptime(f"{date_str} {time_info['hour']}:{time_info['minute']}", "%Y-%m-%d %H:%M")
            
            # Gieo quẻ
            result = MeihuaOracle.cast_by_time(dt)
            upper_idx = result["upper_trigram_idx"]
            lower_idx = result["lower_trigram_idx"]
            changing_line = result["changing_line"]
            
            # 1. Số từ Quẻ Chủ (Tiên Thiên)
            signals.add(f"{upper_idx}{lower_idx}")
            signals.add(f"{lower_idx}{upper_idx}")
            
            # 2. Số từ Quẻ Biến
            changed_upper_idx = upper_idx
            changed_lower_idx = lower_idx
            
            if changing_line <= 3:
                # Động Hạ Quái
                changed_lower_idx = cls.get_changed_trigram_idx(lower_idx, changing_line)
            else:
                # Động Thượng Quái
                changed_upper_idx = cls.get_changed_trigram_idx(upper_idx, changing_line - 3)
                
            signals.add(f"{changed_upper_idx}{changed_lower_idx}")
            signals.add(f"{changed_lower_idx}{changed_upper_idx}")

            # 3. Phân tích Thể Dụng (Lấy ngũ hành)
            analysis = MeihuaOracle.analyze(result)
            ti_element = analysis["ti"]["element"]
            yong_element = analysis["yong"]["element"]
            
            metadata["ti_element"] = ti_element
            metadata["yong_element"] = yong_element
            metadata["changing_line"] = changing_line

        except Exception as e:
            metadata["error"] = str(e)
            
        return {
            "engine": "MH-Time",
            "variant": "TiênThiên",
            "signals": sorted(list(signals)),
            "metadata": metadata
        }

    @classmethod
    def generate_signals_3d(cls, date_str: str, region: str) -> dict:
        if region not in cls.REGIONS:
            return {"engine": "MH-Time", "variant": "TiênThiên_3D", "signals": [], "metadata": {}}

        signals_3d = set()
        metadata = {}

        try:
            time_info = cls.REGIONS[region]
            dt = datetime.strptime(f"{date_str} {time_info['hour']}:{time_info['minute']}", "%Y-%m-%d %H:%M")
            
            result = MeihuaOracle.cast_by_time(dt)
            upper_idx = result["upper_trigram_idx"]
            lower_idx = result["lower_trigram_idx"]
            changing_line = result["changing_line"]
            
            # Tổ hợp 3D Quẻ Chủ
            signals_3d.add(f"{upper_idx}{lower_idx}{changing_line}")
            signals_3d.add(f"{lower_idx}{upper_idx}{changing_line}")
            signals_3d.add(f"{changing_line}{upper_idx}{lower_idx}")
            signals_3d.add(f"{upper_idx}{changing_line}{lower_idx}")
            
            # Quẻ Biến
            changed_upper_idx = upper_idx
            changed_lower_idx = lower_idx
            
            if changing_line <= 3:
                changed_lower_idx = cls.get_changed_trigram_idx(lower_idx, changing_line)
            else:
                changed_upper_idx = cls.get_changed_trigram_idx(upper_idx, changing_line - 3)
                
            signals_3d.add(f"{changed_upper_idx}{changed_lower_idx}{changing_line}")
            signals_3d.add(f"{changed_lower_idx}{changed_upper_idx}{changing_line}")
            signals_3d.add(f"{changing_line}{changed_upper_idx}{changed_lower_idx}")

            metadata["upper_idx"] = upper_idx
            metadata["lower_idx"] = lower_idx
            metadata["changing_line"] = changing_line

        except Exception as e:
            metadata["error"] = str(e)
            
        return {
            "engine": "MH-Time",
            "variant": "TiênThiên_3D",
            "signals": sorted(list(signals_3d)),
            "metadata": metadata
        }

