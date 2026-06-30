import logging

logger = logging.getLogger(__name__)

class AvatarEvolutionGym:
    """
    Tầng 5: Avatar Evolution Gym (Cá nhân hóa theo Bát tự)
    Dành riêng cho Vận Lý Super-App: Lọc tín hiệu giao dịch dựa trên Dụng thần (Khuyết Ngũ Hành) của user.
    """
    def __init__(self):
        # Hệ số Ngũ Hành (Hà Đồ)
        self.element_numbers = {
            "Mộc": ["3", "8"], 
            "Hỏa": ["2", "7"], 
            "Thổ": ["0", "5"],
            "Kim": ["4", "9"], 
            "Thủy": ["1", "6"]
        }
        
        # Mối quan hệ Tương Sinh (Mẹ sinh Con)
        self.born_from = {
            "Mộc": "Thủy", # Thủy sinh Mộc
            "Hỏa": "Mộc",  # Mộc sinh Hỏa
            "Thổ": "Hỏa",  # Hỏa sinh Thổ
            "Kim": "Thổ",  # Thổ sinh Kim
            "Thủy": "Kim"  # Kim sinh Thủy
        }
        
        # Phương vị địa lý theo Ngũ Hành
        # MB (Bắc) = Thủy, MT (Trung) = Thổ/Mộc, MN (Nam) = Hỏa
        self.region_elements = {
            "MB": "Thủy",
            "MT": "Thổ",
            "MN": "Hỏa"
        }
        
        # Ngũ hành Tương Khắc (Khắc ra)
        self.destroyed_by = {
            "Mộc": "Kim",
            "Hỏa": "Thủy",
            "Thổ": "Mộc",
            "Kim": "Hỏa",
            "Thủy": "Thổ"
        }

    def _get_lucky_digits_for_avatar(self, missing_element: str) -> set:
        """
        Lấy danh sách các chữ số mang năng lượng bổ khuyết cho user.
        Bao gồm: Chữ số của chính hành khuyết + Chữ số của hành sinh ra nó.
        """
        lucky = set()
        if missing_element in self.element_numbers:
            # Nạp năng lượng bản mệnh
            lucky.update(self.element_numbers[missing_element])
            # Nạp năng lượng tương sinh
            mother_elem = self.born_from.get(missing_element)
            if mother_elem:
                lucky.update(self.element_numbers[mother_elem])
        return lucky

    def filter_signals_for_user(self, signals: list, missing_element: str, daily_luck_score: float = 1.0) -> list:
        """
        Lọc và điều chỉnh khối lượng position dựa trên Bát Tự.
        :param signals: List các tín hiệu [{"stream": "de", "numbers": ["15"], "bet_amount": 10000, "region": "MB"}]
        :param missing_element: Dụng thần của user (VD: "Hỏa")
        :param daily_luck_score: Vận khí Tài lộc của ngày hôm nay (VD: 1.5 là Ngày tốt, 0.5 là Ngày xấu)
        """
        if not missing_element or missing_element == "Unknown":
            # Nếu không có Bát tự, chỉ nhân với Vận khí (nếu có)
            for sig in signals:
                sig["bet_amount"] = int(sig.get("bet_amount", 0) * daily_luck_score)
            return signals

        lucky_digits = self._get_lucky_digits_for_avatar(missing_element)
        if not lucky_digits:
            return signals
            
        personalized_signals = []
        for sig in signals:
            nums = sig.get("numbers", [])
            valid_nums = []
            
            for num_str in nums:
                # Với Match/Top 2 2 số, kiểm tra Chạm (Đầu hoặc Đuôi có chứa số may mắn không)
                # Hoặc khắt khe hơn: Bắt buộc Đầu HOẶC Đuôi phải là Dụng thần
                has_lucky = any(d in lucky_digits for d in str(num_str))
                if has_lucky:
                    valid_nums.append(num_str)
                    
            if valid_nums:
                # 1. Hệ số Chọn Lọc (Giảm vốn nếu ít số hợp mệnh hơn)
                ratio = len(valid_nums) / len(nums)
                
                # 2. Hệ số Phương Vị (Region)
                region = sig.get("region", "MB")
                region_elem = self.region_elements.get(region, "Thủy")
                regional_multiplier = 1.0
                
                if region_elem == missing_element or region_elem == self.born_from.get(missing_element):
                    regional_multiplier = 1.5 # Vùng đất hợp mệnh/Tương sinh -> Tăng 50% vốn
                elif region_elem == self.destroyed_by.get(missing_element):
                    regional_multiplier = 0.5 # Vùng đất khắc mệnh -> Giảm 50% vốn
                
                # 3. Tính toán Vốn Cuối Cùng
                base_bet = sig["bet_amount"]
                final_bet = base_bet * ratio * regional_multiplier * daily_luck_score
                
                new_sig = sig.copy()
                new_sig["numbers"] = valid_nums
                new_sig["bet_amount"] = int(final_bet)
                
                # Gắn thêm tag lý do để hiển thị cho User
                new_sig["avatar_insight"] = f"Dụng thần {missing_element} | Phương vị {region} ({region_elem}) x{regional_multiplier} | Vận ngày x{daily_luck_score}"
                
                if final_bet > 0:
                    personalized_signals.append(new_sig)
                
        return personalized_signals

if __name__ == "__main__":
    gym = AvatarEvolutionGym()
    
    # Giả lập danh mục position do MetaOptimizer trả ra (Tầng 4)
    portfolio = [
        {"stream": "de", "region": "MB", "numbers": ["15", "87"], "bet_amount": 20000}, 
        {"stream": "lo", "region": "MN", "numbers": ["24", "49"], "bet_amount": 46000}  
    ]
    
    user_missing_element = "Hỏa" # Dụng thần là Hỏa (Hợp MN, Khắc MB)
    daily_luck = 1.3 # Hôm nay là ngày Tài tinh (Vận tốt)
    
    print(f"👤 Bát tự User: Khuyết {user_missing_element} | Vận khí ngày hôm nay: Hệ số x{daily_luck}")
    print("Danh mục ban đầu (Từ Tầng 4):")
    for p in portfolio:
        print(f" - Đài {p['region']} ({p['stream'].upper()}): {p['numbers']} | position: {p['bet_amount']}")
        
    filtered = gym.filter_signals_for_user(portfolio, user_missing_element, daily_luck_score=daily_luck)
    
    print("\n✅ Danh mục sau khi Lọc qua Tầng 5 (Chỉ position số hợp mệnh + Ép Phương vị + Vận ngày):")
    for f in filtered:
        print(f" - Đài {f['region']} ({f['stream'].upper()}): {f['numbers']} | position: {f['bet_amount']:,} VND")
        print(f"   => Giải thích AI: {f['avatar_insight']}")
