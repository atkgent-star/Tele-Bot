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
