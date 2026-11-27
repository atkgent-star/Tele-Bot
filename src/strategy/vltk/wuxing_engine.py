class WuxingEngine:
    """
    Engine Ngũ Hành (WX-FB)
    Trích xuất Dominant Element và sinh tín hiệu shadow Dương Ngũ Hành.
    """
    # Hệ quy chiếu Ngũ Hành Hà Đồ chuẩn (Sprint 59 T-59-D1 — thống nhất với BaziTimeEngine)
    # 1-6(Thủy), 2-7(Hỏa), 3-8(Mộc), 4-9(Kim), 5-0(Thổ)
    ELEMENT_MAP = {
        '1': 'Thủy', '6': 'Thủy',
        '2': 'Hỏa',  '7': 'Hỏa',
        '3': 'Mộc',  '8': 'Mộc',
        '4': 'Kim',  '9': 'Kim',
        '5': 'Thổ',  '0': 'Thổ',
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

    @classmethod
    def generate_signals_3d(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "WX", "variant": "BongDuong_3D", "signals": {}, "metadata": {}}
            
        # 1. Tìm Dominant Element của 5 số
        counts = {'Mộc': 0, 'Hỏa': 0, 'Thổ': 0, 'Kim': 0, 'Thủy': 0}
        for d in seed_5d:
            counts[cls.ELEMENT_MAP[d]] += 1
            
        dominant_element = max(counts, key=counts.get)
        
        # 2. Lấy 3 số cuối để sinh Shadow Dương 3D
        last_3 = seed_5d[-3:]
        bong_duong_sig = cls.BONG_DUONG[last_3[0]] + cls.BONG_DUONG[last_3[1]] + cls.BONG_DUONG[last_3[2]]
        
        signals_dict = {}
        signals_dict[bong_duong_sig] = {"s": "Bong_Duong_3D"}
        
        # Sinh permutations của Shadow dương 3D
        import itertools
        perms = ["".join(p) for p in itertools.permutations(bong_duong_sig)]
        for p in perms:
            if p not in signals_dict:
                signals_dict[p] = {"s": "Bong_Duong_3D_Perm"}
        
        # 3. Kết hợp Dominant Element (3D)
        dom_nums = [k for k, v in cls.ELEMENT_MAP.items() if v == dominant_element]
        # Tạo tổ hợp 3 số từ 2 số dominant (VD: 0, 5 -> 000, 005, 050, 055, 500, 505, 550, 555)
        for i in dom_nums:
            for j in dom_nums:
                for k in dom_nums:
                    sig = i + j + k
                    if sig not in signals_dict:
                        signals_dict[sig] = {"s": "Bong_Dominant_3D"}
                        
        return {
            "engine": "WX",
            "variant": "BongDuong_3D",
            "signals": signals_dict,
            "metadata": {
                "dominant_element": dominant_element,
                "element_counts": counts
            }
        }

