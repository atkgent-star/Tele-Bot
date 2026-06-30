import httpx
from bs4 import BeautifulSoup
from datetime import date
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class SequenceScraper:
    """
    Crawler lấy Kết Quả lottery draw 3 Miền theo ngày.
    Nguồn thu thập: xskt.com.vn (HTML table parsing).
    """
    BASE_URL = "https://xskt.com.vn/{region}/ngay-{day}-{month}-{year}"

    @classmethod
    async def fetch_results(cls, target_date: date, region_code: str = "MB") -> Dict[str, Any]:
        """
        Thu thập dữ liệu XS của một ngày cụ thể (MB, MT, MN).
        """
        region_map = {"MB": "xsmb", "MT": "xsmt", "MN": "xsmn"}
        url = cls.BASE_URL.format(
            region=region_map.get(region_code, "xsmb"),
            day=f"{target_date.day:02d}",
            month=f"{target_date.month:02d}",
            year=target_date.year
        )
        logger.info(f"[Crawler] Fetching {region_code} data from: {url}")

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }

        try:
            async with httpx.AsyncClient(follow_redirects=True) as client:
                response = await client.get(url, headers=headers, timeout=10.0)
                response.raise_for_status()
                
            return cls._parse_html(response.text, target_date, region_code)
            
        except Exception as e:
            logger.warning(f"[Crawler] Error fetching from XSKT {target_date}: {e}. Try fallback to DaiPhat...")
            
        # Fallback to DaiPhat (Only MB supported for fallback right now)
        if region_code == "MB":
            return await cls._fetch_daiphat(target_date)
        return {"success": False, "date": target_date.isoformat(), "message": "Scrape failed, no fallback for MT/MN"}

    @classmethod
    def _parse_html(cls, html_content: str, target_date: date, region_code: str) -> Dict[str, Any]:
        """
        Bóc tách HTML để lấy các signal.
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        
        table_id = 'MB0'
        if region_code == 'MT': table_id = 'MT0'
        elif region_code == 'MN': table_id = 'MN0'
        
        table = soup.find('table', id=table_id)
        if not table:
            logger.warning(f"[Crawler] Không tìm thấy bảng kết quả {region_code} (có thể chưa quay).")
            return {"success": False, "date": target_date.isoformat(), "message": "No data found"}

        results: Dict[str, List[str]] = {
            "DB": [], "G1": [], "G2": [], "G3": [], 
            "G4": [], "G5": [], "G6": [], "G7": [], "G8": []
        }
        
        import re
        rows = table.find_all('tr')
        for row in rows:
            # Tìm tiêu đề giải (nằm ở th hoặc td đầu tiên)
            title_tag = row.find('th') or row.find('td', title=True)
            if not title_tag:
                continue
                
            title = (title_tag.get('title', '') + " " + title_tag.text).strip().upper()
            
            # Rút trích tất cả số trong hàng (bỏ qua cột tiêu đề)
            nums = []
            for td in row.find_all('td'):
                if td == title_tag or td.get('title') == title_tag.get('title'):
                    continue
                nums.extend(re.findall(r'\d+', td.get_text(" ")))
                
            if not nums:
                continue
            
            if "ĐB" in title or "ĐẶC BIỆT" in title or "ALPHA" in title:
                results["DB"].extend(nums)
            elif "G1" in title or "NHẤT" in title:
                results["G1"].extend(nums)
            elif "G2" in title or "HAI" in title:
                results["G2"].extend(nums)
            elif "G3" in title or "BA" in title:
                results["G3"].extend(nums)
            elif "G4" in title or "TƯ" in title:
                results["G4"].extend(nums)
            elif "G5" in title or "NĂM" in title:
                results["G5"].extend(nums)
            elif "G6" in title or "SÁU" in title:
                results["G6"].extend(nums)
            elif "G7" in title or "BẢY" in title:
                results["G7"].extend(nums)
            elif "G8" in title or "TÁM" in title:
                results["G8"].extend(nums)

        return {
            "success": True,
            "date": target_date.isoformat(),
            "results": results
        }

    @classmethod
    async def _fetch_daiphat(cls, target_date: date) -> Dict[str, Any]:
        """Fallback Scraper từ xosodaiphat.com"""
        url = f"https://xosodaiphat.com/xsmb-{target_date.strftime('%d-%m-%Y')}.html"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        
        try:
            async with httpx.AsyncClient(follow_redirects=True) as client:
                response = await client.get(url, headers=headers, timeout=10.0)
                response.raise_for_status()
                
            soup = BeautifulSoup(response.text, 'html.parser')
            table = soup.find('table', class_='table-xsmb')
            if not table:
                return {"success": False, "date": target_date.isoformat(), "message": "No DaiPhat table found"}
                
            spans = table.find_all('span', class_=['special-prize-lg', 'number-black-bold', 'special-prize-sm'])
            nums = [s.text.strip() for s in spans if s.text.strip().isdigit()]
            
            if len(nums) == 27:
                results = {
                    "DB": [nums[0]],
                    "G1": [nums[1]],
                    "G2": nums[2:4],
                    "G3": nums[4:10],
                    "G4": nums[10:14],
                    "G5": nums[14:20],
                    "G6": nums[20:23],
                    "G7": nums[23:27]
                }
                return {
                    "success": True,
                    "date": target_date.isoformat(),
                    "results": results
                }
            return {"success": False, "date": target_date.isoformat(), "message": "DaiPhat table structure mismatch"}
            
        except Exception as e:
            logger.error(f"[Crawler] Error fetching from DaiPhat {target_date}: {e}")
            return {"error": str(e), "success": False, "date": target_date.isoformat()}
