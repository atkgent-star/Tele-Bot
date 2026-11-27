class IchingEngine:
    """
    Engine Kinh Dịch 6 Hào (IC-FB)
    Lấy cảm hứng từ Gieo Quẻ Đồng Xu, dùng 5 chữ số để định hình 5 Hào,
    Hào thứ 6 được tính bằng Tổng 5 chữ số.
    Âm (Yin) = 0 (Số chẵn)
    Dương (Yang) = 1 (Số lẻ)
    """
    
    @classmethod
    def generate_signals(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "IC", "variant": "6Hao", "signals": {}, "metadata": {}}
            
        # 1. Xác định 6 Hào (0: Âm, 1: Dương)
        lines = []
        total_sum = 0
        for d in seed_5d:
            val = int(d)
            total_sum += val
            lines.append(val % 2) # Chẵn = 0, Lẻ = 1
            
        # Hào 6 (Hào trên cùng)
        lines.append(total_sum % 2)
        
        # lines có dạng [1, 0, 1, 1, 0, 0] từ Dưới lên Trên
        # Tuy nhiên ta ánh xạ ra Nhị phân để quy ra một con số Hệ 10
        binary_str = "".join(str(bit) for bit in lines)
        hexagram_decimal = int(binary_str, 2) # Giá trị từ 0 đến 63
        
        # Map giá trị hệ 10 ra tập số
        # VD: Quẻ 63 -> Allocate 63, 36, 09 (tổng 9)
        signals_dict = {}
        
        hex_str = f"{hexagram_decimal:02d}"
        signals_dict[hex_str] = {"s": "Que_Chinh"}
        
        # Số lộn
        reversed_str = str(hexagram_decimal).zfill(2)[::-1]
        if reversed_str not in signals_dict:
            signals_dict[reversed_str] = {"s": "So_Lon_Chinh"}
        
        # Số shadow mờ (Bitwise NOT của 6 bit)
        inverse_decimal = hexagram_decimal ^ 63 # Xor 63 lật bit
        inv_str = f"{inverse_decimal:02d}"
        if inv_str not in signals_dict:
            signals_dict[inv_str] = {"s": "Bong_Mo"}
            
        inv_rev_str = str(inverse_decimal).zfill(2)[::-1]
        if inv_rev_str not in signals_dict:
            signals_dict[inv_rev_str] = {"s": "So_Lon_Bong"}

        # Sprint 59 T-59-D1: Ánh xạ phủ đều toàn dải 00..99 (xóa điểm mù 16 số 66..69, 76..79, 86..89, 96..99)
        # Dùng phần dư kết hợp tổng 5 chữ số và giá trị quẻ để phủ đồng đều toàn không gian 00..99
        full_val = (hexagram_decimal * 37 + total_sum * 13) % 100
        full_str = f"{full_val:02d}"
        if full_str not in signals_dict:
            signals_dict[full_str] = {"s": "Que_Full"}
        comp_str = f"{(99 - full_val):02d}"
        if comp_str not in signals_dict:
            signals_dict[comp_str] = {"s": "Que_Full_Comp"}
        
        return {
            "engine": "IC",
            "variant": "6Hao",
            "signals": signals_dict,
            "metadata": {
                "binary_lines": binary_str,
                "hexagram_decimal": hexagram_decimal,
                "inverse_decimal": inverse_decimal
            }
        }

    @classmethod
    def generate_signals_3d(cls, seed_5d: str) -> dict:
        if not seed_5d or len(seed_5d) != 5:
            return {"engine": "IC", "variant": "6Hao_3D", "signals": {}, "metadata": {}}
            
        # 1. Xác định 6 Hào (0: Âm, 1: Dương)
        lines = []
        total_sum = 0
        for d in seed_5d:
            val = int(d)
            total_sum += val
            lines.append(val % 2) # Chẵn = 0, Lẻ = 1
            
        # Hào 6 (Hào trên cùng)
        lines.append(total_sum % 2)
        
        binary_str = "".join(str(bit) for bit in lines)
        hexagram_decimal = int(binary_str, 2) # Giá trị từ 0 đến 63
        inverse_decimal = hexagram_decimal ^ 63 # Xor 63 lật bit
        
        signals_3d = {}
        
        # Tổ hợp 3D từ hexagram và inverse
        # Lấy hexagram (00-63) + inverse (00-63) + Hào Động (0-6)
        hao_dong = total_sum % 6
        hao_dong = 6 if hao_dong == 0 else hao_dong
        
        hex_str = f"{hexagram_decimal:02d}"
        inv_str = f"{inverse_decimal:02d}"
        
        signals_3d[f"{hex_str}{hao_dong}"] = {"s": "Que_Chinh_3D"}
        signals_3d[f"{hao_dong}{hex_str}"] = {"s": "Que_Chinh_3D"}
        
        signals_3d[f"{inv_str}{hao_dong}"] = {"s": "Bong_Mo_3D"}
        signals_3d[f"{hao_dong}{inv_str}"] = {"s": "Bong_Mo_3D"}
        
        # Số lộn
        hex_rev = hex_str[::-1]
        inv_rev = inv_str[::-1]
        
        signals_3d[f"{hex_rev}{hao_dong}"] = {"s": "So_Lon_Chinh_3D"}
        signals_3d[f"{hao_dong}{hex_rev}"] = {"s": "So_Lon_Chinh_3D"}
        
        signals_3d[f"{inv_rev}{hao_dong}"] = {"s": "So_Lon_Bong_3D"}
        signals_3d[f"{hao_dong}{inv_rev}"] = {"s": "So_Lon_Bong_3D"}
        
        return {
            "engine": "IC",
            "variant": "6Hao_3D",
            "signals": signals_3d,
            "metadata": {
                "binary_lines": binary_str,
                "hexagram_decimal": hexagram_decimal,
                "inverse_decimal": inverse_decimal,
                "moving_line": hao_dong
            }
        }

