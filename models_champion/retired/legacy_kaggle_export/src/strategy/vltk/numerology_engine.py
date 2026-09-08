class NumerologyEngine:
    """
    Engine Thần Số Học (NUM-FB)
    Trích xuất Con số Chủ Đạo (Core Number) từ Tín hiệu Top 5 số.
    """
    
    @staticmethod
    def get_core_number(seed_5d: str) -> int:
        if not seed_5d or len(seed_5d) != 5:
            return 0
        
        # Tính tổng lặp cho đến khi còn 1 chữ số
        total = sum(int(d) for d in seed_5d)
        while total > 9:
            total = sum(int(d) for d in str(total))
        return total
        
    @classmethod
    def generate_signals(cls, seed_5d: str) -> dict:
        core_num = cls.get_core_number(seed_5d)
        if core_num == 0:
            return {"engine": "NUM", "variant": "5digit", "signals": {}, "metadata": {}}
            
        # Ánh xạ Core Number ra các cặp số (00-99) có tổng rút gọn bằng chính nó
        # VD: Core 6 -> 06, 60, 15, 51, 24, 42, 33, 78, 87, 69, 96...
        signals_dict = {}
        for i in range(100):
            s_tong = sum(int(d) for d in f"{i:02d}")
            while s_tong > 9:
                s_tong = sum(int(d) for d in str(s_tong))
            if s_tong == core_num:
                signals_dict[f"{i:02d}"] = {"s": "Core_Num"}
                
        return {
            "engine": "NUM",
            "variant": "5digit",
            "signals": signals_dict,
            "metadata": {"core_number": core_num}
        }

    @classmethod
    def generate_signals_3d(cls, seed_5d: str) -> dict:
        core_num = cls.get_core_number(seed_5d)
        if core_num == 0:
            return {"engine": "NUM", "variant": "5digit_3D", "signals": {}, "metadata": {}}
            
        signals_dict = {}
        for i in range(1000):
            s_tong = sum(int(d) for d in f"{i:03d}")
            while s_tong > 9:
                s_tong = sum(int(d) for d in str(s_tong))
            if s_tong == core_num:
                signals_dict[f"{i:03d}"] = {"s": "Core_Num_3D"}
                
        return {
            "engine": "NUM",
            "variant": "5digit_3D",
            "signals": signals_dict,
            "metadata": {"core_number": core_num}
        }

