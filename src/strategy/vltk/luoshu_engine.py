class LuoshuEngine:
    """
    Engine Lạc Thư Cửu Cung (LS-FB)
    Ánh xạ 5 chữ số của giải ĐB lên Ma phương 3x3 Lạc Thư và lấy số đối xung.
    
    Lạc Thư Ma Phương:
    4 9 2
    3 5 7
    8 1 6
    (Các cặp đối xung qua Tâm 5 có tổng = 10: 1-9, 2-8, 3-7, 4-6)
    Số 0 và số 5 sẽ đối xung với nhau (Quy ước riêng của Match Top 2).
    """
    
    OPPOSITES = {
        '1': '9', '9': '1',
        '2': '8', '8': '2',
        '3': '7', '7': '3',
        '4': '6', '6': '4',
        '5': '0', '0': '5'
    }
    
    @classmethod
    def generate_signals(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "LS", "variant": "DoiXung", "signals": {}, "metadata": {}}
            
        # 1. Dịch mã 5 chữ số sang dạng Đối Xung Lạc Thư
        ls_translated = "".join(cls.OPPOSITES[d] for d in seed_5d)
        
        # 2. Tạo các cặp số từ chuỗi đã dịch
        signals_dict = {}
        
        # Ghép 2 số liền kề (Bao Match)
        for i in range(len(ls_translated) - 1):
            pair = ls_translated[i:i+2]
            signals_dict[pair] = {"s": "Lien_Ke"}
            signals_dict[pair[::-1]] = {"s": "Lien_Ke_Lon"}
            
        # Ghép Số đầu và Số cuối
        head_tail = ls_translated[0] + ls_translated[-1]
        if head_tail not in signals_dict: signals_dict[head_tail] = {"s": "Dau_Cuoi"}
        if head_tail[::-1] not in signals_dict: signals_dict[head_tail[::-1]] = {"s": "Dau_Cuoi_Lon"}
        
        # Ghép với Tâm (Số thứ 3)
        center = ls_translated[2]
        for idx in [0, 1, 3, 4]:
            pair = ls_translated[idx] + center
            if pair not in signals_dict: signals_dict[pair] = {"s": "Ghep_Tam"}
            if pair[::-1] not in signals_dict: signals_dict[pair[::-1]] = {"s": "Ghep_Tam_Lon"}
        
        return {
            "engine": "LS",
            "variant": "DoiXung",
            "signals": signals_dict,
            "metadata": {
                "original": seed_5d,
                "luoshu_translated": ls_translated
            }
        }

    @classmethod
    def generate_signals_3d(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "LS", "variant": "DoiXung_3D", "signals": {}, "metadata": {}}
            
        # 1. Dịch mã 5 chữ số sang dạng Đối Xung Lạc Thư
        ls_translated = "".join(cls.OPPOSITES[d] for d in seed_5d)
        
        signals_3d = {}
        
        # Ghép 3 số liền kề
        for i in range(len(ls_translated) - 2):
            trio = ls_translated[i:i+3]
            signals_3d[trio] = {"s": "Lien_Ke_3D"}
            signals_3d[trio[::-1]] = {"s": "Lien_Ke_Lon_3D"}
            
        # Tổ hợp với Tâm (Tâm là số giữa ls_translated[2])
        center = ls_translated[2]
        # Đầu + Tâm + Cuối
        sig1 = f"{ls_translated[0]}{center}{ls_translated[4]}"
        signals_3d[sig1] = {"s": "Dau_Tam_Cuoi_3D"}
        signals_3d[sig1[::-1]] = {"s": "Dau_Tam_Cuoi_Lon_3D"}
        
        # Các số còn lại
        sig2 = f"{ls_translated[1]}{center}{ls_translated[3]}"
        signals_3d[sig2] = {"s": "Cac_So_Con_Lai_3D"}
        signals_3d[sig2[::-1]] = {"s": "Cac_So_Con_Lai_Lon_3D"}
        
        return {
            "engine": "LS",
            "variant": "DoiXung_3D",
            "signals": signals_3d,
            "metadata": {
                "original": seed_5d,
                "luoshu_translated": ls_translated
            }
        }

