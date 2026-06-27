import os
import httpx
import asyncio
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Lấy URL của Vanly từ biến môi trường (mặc định localhost:5173 khi dev để tránh lỗi IPv6)
VANLY_API_URL = os.getenv("VANLY_API_URL", "http://localhost:5173/api/metaphysics")

async def fetch_qimen(payload: Dict[str, Any], client: httpx.AsyncClient):
    try:
        response = await client.post(f"{VANLY_API_URL}/qimen", json=payload, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"[VanlyClient] Lỗi Qimen: {e}")
        return {"error": str(e), "success": False}

async def fetch_fengshui(payload: Dict[str, Any], client: httpx.AsyncClient):
    try:
        response = await client.post(f"{VANLY_API_URL}/fengshui", json=payload, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"[VanlyClient] Lỗi Fengshui: {e}")
        return {"error": str(e), "success": False}

async def fetch_stellium(payload: Dict[str, Any], client: httpx.AsyncClient):
    try:
        response = await client.post(f"{VANLY_API_URL}/stellium", json=payload, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"[VanlyClient] Lỗi Stellium: {e}")
        return {"error": str(e), "success": False}

async def fetch_all_vanly_engines(
    year: int, month: int, day: int, hour: int, minute: int,
    lat: float, lng: float, tz: float, gender: str = "male", degree: int = 0
) -> Dict[str, Any]:
    
    qimen_payload = {"year": year, "month": month, "day": day, "hour": hour, "minute": minute}
    fengshui_payload = {"year": year, "gender": gender, "degree": degree}
    stellium_payload = {
        "year": year, "month": month, "day": day, "hour": hour, "minute": minute,
        "latitude": lat, "longitude": lng, "timezone": tz, "name": "AI Trading Asset"
    }

    async with httpx.AsyncClient() as client:
        qimen_res, fengshui_res, stellium_res = await asyncio.gather(
            fetch_qimen(qimen_payload, client),
            fetch_fengshui(fengshui_payload, client),
            fetch_stellium(stellium_payload, client)
        )

    return {
        "qimen": qimen_res,
        "fengshui": fengshui_res,
        "stellium": stellium_res
    }

def get_vanly_engines_sync(
    year: int, month: int, day: int, hour: int, minute: int,
    lat: float, lng: float, tz: float, gender: str = "male", degree: int = 0
) -> Dict[str, Any]:
    def _run():
        return asyncio.run(fetch_all_vanly_engines(year, month, day, hour, minute, lat, lng, tz, gender, degree))
        
    try:
        loop = asyncio.get_running_loop()
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(_run).result()
    except RuntimeError:
        return _run()
