import logging
import httpx
from datetime import datetime
from typing import Dict, Any, Optional

from src.astro.meihua_oracle import MeihuaOracle

logger = logging.getLogger(__name__)

# Bảng quy đổi Ngũ Hành ra Số Hà Đồ
ELEMENT_NUMBERS = {
    "Thủy": [1, 6],
    "Hỏa":  [2, 7],
    "Mộc":  [3, 8],
    "Kim":  [4, 9],
    "Thổ":  [0, 5]
}

# Sinh Khắc
SHENG = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
KE = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}
# Nghịch Sinh Khắc (Để tìm ai sinh ra mình, ai khắc mình)
PARENT_OF = {v: k for k, v in SHENG.items()}
ENEMY_OF = {v: k for k, v in KE.items()}

class AstroSynthesisLite:
    """
    TẦNG 2: BỘ LỌC HUYỀN HỌC (MVP)
    Sử dụng Mai Hoa Dịch Số (và Vanly nếu có) để xác định Ngũ Hành Vượng,
    từ đó sinh ra Boost Map để cộng điểm cho các số ở Tầng 1.
    """

    @classmethod
    async def get_vanly_qimen(cls, dt: datetime) -> Optional[Dict]:
        """Gọi API Vanly để lấy năng lượng Kỳ Môn."""
        try:
            # API endpoint của Vanly Engine
            url = "http://localhost:5173/api/metaphysics/qimen"
            # Payload gửi cho Vanly Qimen Engine
            payload = {
                "year": dt.year,
                "month": dt.month,
                "day": dt.day,
                "hour": dt.hour,
                "minute": dt.minute
            }
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.warning(f"[AstroLite] Không thể kết nối Vanly API: {e}")
        return None

    # Caching in-memory dictionary
    _cache = None

    @classmethod
    def load_cache(cls):
        import json, os
        if cls._cache is None:
            if os.path.exists("astro_cache.json"):
                with open("astro_cache.json", "r", encoding="utf-8") as f:
                    try:
                        cls._cache = json.load(f)
                    except:
                        cls._cache = {}
            else:
                cls._cache = {}

    @classmethod
    async def calculate(cls, timestamp: Optional[datetime] = None) -> Dict[str, Any]:
        if timestamp is None:
            timestamp = datetime.now()

        date_str = timestamp.strftime("%Y-%m-%d")
        cls.load_cache()

        # Kiểm tra cache trước
        if date_str in cls._cache:
            cache_entry = cls._cache[date_str]
            dominant_element = cache_entry["dominant_element"]
            ti_element = cache_entry["meihua_ti"]
            yong_element = cache_entry["meihua_yong"]
            meihua_score = 50 # Default if from cache
            vanly_data = True
        else:
            # 1. Gieo quẻ Mai Hoa
            try:
                meihua_raw = MeihuaOracle.cast_by_time(timestamp)
                meihua_analysis = MeihuaOracle.analyze(meihua_raw)
                ti_element = meihua_analysis["ti"]["element"]
                yong_element = meihua_analysis["yong"]["element"]
                meihua_score = meihua_analysis["relationship"]["score"]
            except Exception as e:
                logger.error(f"[AstroLite] Lỗi gieo quẻ Mai Hoa: {e}")
                ti_element = "Kim" # Fallback
                yong_element = "Thủy"
                meihua_score = 50

            # 2. Gọi Vanly API
            vanly_data = await cls.get_vanly_qimen(timestamp)
            
            # 3. Xác định Ngũ Hành Vượng
            dominant_element = ti_element
            if vanly_data and vanly_data.get("dominant_element"):
                dominant_element = vanly_data["dominant_element"]

        # 4. Tính Boost Map (Hyperparameters có thể cấu hình)
        BOOST_STRONG = 20   # Trùng Hành Vượng
        BOOST_SUPPORT = 10  # Trùng Hành Sinh (Thổ sinh Kim)
        PENALTY_CLASH = -10 # Trùng Hành Khắc (Hỏa khắc Kim)

        boost_map = {}
        parent_element = PARENT_OF.get(dominant_element, "")
        enemy_element = ENEMY_OF.get(dominant_element, "")

        for element, numbers in ELEMENT_NUMBERS.items():
            if element == dominant_element:
                score = BOOST_STRONG
            elif element == parent_element:
                score = BOOST_SUPPORT
            elif element == enemy_element:
                score = PENALTY_CLASH
            else:
                score = 0

            for num in numbers:
                boost_map[num] = score

        return {
            "dominant_element": dominant_element,
            "meihua_ti": ti_element,
            "meihua_yong": yong_element,
            "meihua_score": meihua_score,
            "vanly_connected": bool(vanly_data),
            "boost_map": boost_map,
            "timestamp": timestamp.isoformat()
        }
