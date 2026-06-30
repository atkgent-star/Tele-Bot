class WuxingEngine:
    """
    Engine Ngũ Hành (WX-FB)
    Trích xuất Dominant Element và sinh tín hiệu shadow Dương Ngũ Hành.
    """
    # Hệ quy chiếu Ngũ Hành của các chữ số
    ELEMENT_MAP = {
        '1': 'Mộc', '2': 'Mộc',
        '3': 'Hỏa', '4': 'Hỏa',
        '5': 'Thổ', '6': 'Thổ',
        '7': 'Kim', '8': 'Kim',
        '9': 'Thủy', '0': 'Thủy'
    }
    
    # shadow Dương Ngũ Hành chuẩn
    # 1-6(Thủy), 2-7(Hỏa), 3-8(Mộc), 4-9(Kim), 5-0(Thổ)
    BONG_DUONG = {
        '1': '6', '6': '1',
        '2': '7', '7': '2',
        '3': '8', '8': '3',
        '4': '9', '9': '4',
        '5': '0', '0': '5'
    }
    
    @classmethod
    def generate_signals(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "WX", "variant": "BongDuong", "signals": {}, "metadata": {}}
            
        # 1. Tìm Dominant Element của 5 số
        counts = {'Mộc': 0, 'Hỏa': 0, 'Thổ': 0, 'Kim': 0, 'Thủy': 0}
        for d in seed_5d:
            counts[cls.ELEMENT_MAP[d]] += 1
            
        dominant_element = max(counts, key=counts.get)
        
        # 2. Lấy 2 số cuối (De) để sinh Tín hiệu shadow Ngũ Hành
        last_2 = seed_5d[-2:]
        bong_duong_sig = cls.BONG_DUONG[last_2[0]] + cls.BONG_DUONG[last_2[1]]
        bong_duong_rev = bong_duong_sig[::-1]
        
        # 3. Sinh thêm tập hợp shadow của Dominant Element
        # VD: Nếu Thổ (5,0) là Dominant, ta sinh ra cặp 05, 50, 55, 00
        dom_nums = [k for k, v in cls.ELEMENT_MAP.items() if v == dominant_element]
        dom_signals = [dom_nums[0]+dom_nums[1], dom_nums[1]+dom_nums[0], dom_nums[0]*2, dom_nums[1]*2]
        signals_dict = {}
        signals_dict[bong_duong_sig] = {"s": "Bong_Duong"}
        signals_dict[bong_duong_rev] = {"s": "Bong_Duong_Lon"}
        
        for sig in dom_signals:
            if sig not in signals_dict:
                signals_dict[sig] = {"s": "Bong_Dominant"}
        
        return {
            "engine": "WX",
            "variant": "BongDuong",
            "signals": signals_dict,
            "metadata": {
                "dominant_element": dominant_element,
                "element_counts": counts
            }
        }
