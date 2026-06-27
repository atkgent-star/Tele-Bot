import os
import json
import random
import requests
import logging
import urllib3

# Vô hiệu hoá cảnh báo InsecureRequestWarning khi dùng verify=False
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logger = logging.getLogger("Telegram-Notifier")

TELEGRAM_FALLBACK_IPS = [
    "149.154.167.220",
    "149.154.167.197",
    "149.154.166.110",
    "149.154.167.92",
    "149.154.167.50"
]

def resolve_telegram_ips():
    """
    Lớp 1 & Lớp 2: Lấy danh sách IP của api.telegram.org qua DNS-over-HTTPS (DoH).
    Nếu DoH bị lỗi (nghẽn mạng/timeout), tự động dùng list IP dự phòng.
    """
    ips = []
    try:
        # Thử Google DoH
        res = requests.get("https://dns.google/resolve?name=api.telegram.org&type=A", timeout=3)
        if res.status_code == 200:
            data = res.json()
            if "Answer" in data:
                ips.extend([record["data"] for record in data["Answer"] if record["type"] == 1])
    except Exception:
        pass
        
    try:
        # Thử Cloudflare DoH
        headers = {"accept": "application/dns-json"}
        res = requests.get("https://cloudflare-dns.com/dns-query?name=api.telegram.org&type=A", headers=headers, timeout=3)
        if res.status_code == 200:
            data = res.json()
            if "Answer" in data:
                ips.extend([record["data"] for record in data["Answer"] if record["type"] == 1])
    except Exception:
        pass
        
    # Lớp 2: Fallback (IP Cứng)
    if not ips:
        logger.debug("Using Hardcoded Fallback IP for Telegram")
        ips = TELEGRAM_FALLBACK_IPS.copy()
    
    # Loại bỏ trùng lặp và xáo trộn danh sách IP
    ips = list(set(ips))
    random.shuffle(ips)
    return ips

def get_telegram_config():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    
    if os.path.exists("bot_config.json"):
        try:
            with open("bot_config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
                if not token:
                    token = config.get("TELEGRAM_BOT_TOKENS", token)
                if not chat_id:
                    chat_ids = config.get("TELEGRAM_CHAT_IDS", [])
                    chat_id = chat_ids[0] if isinstance(chat_ids, list) and chat_ids else config.get("TELEGRAM_CHAT_ID", chat_id)
        except Exception:
            pass
    return token, chat_id

def send_telegram_alert(msg: str):
    """
    Lớp 3: Bắn trực tiếp qua IP trần, giả lập Host Header và Bypass SSL, thử nhiều IP nếu lỗi.
    """
    print("[NOTIFIER DEBUG] Bắt đầu gọi send_telegram_alert")
    try:
        token, chat_id = get_telegram_config()
        print(f"[NOTIFIER DEBUG] token lấy được: {bool(token)}, chat_id lấy được: {bool(chat_id)}")
        
        if not token or not chat_id:
            logger.warning(f"Telegram Config missing. Cảnh báo nội bộ: {msg}")
            print("[NOTIFIER DEBUG] Lỗi thiếu token hoặc chat_id")
            return False
            
        print("[NOTIFIER DEBUG] Chuẩn bị phân giải IP...")
        # Lấy danh sách IPs
        ips = resolve_telegram_ips()
        print(f"[NOTIFIER DEBUG] Danh sách IP khả dụng: {ips}")
        
        payload = {
            "chat_id": chat_id,
            "text": f"🚨 [DESTINY-QUANT ALERT]\n{msg}",
            "parse_mode": "HTML"
        }
        
        headers = {
            "Host": "api.telegram.org",
            "User-Agent": "DestinyQuant-Native-Bypass/1.0"
        }
        
        for ip in ips:
            url = f"https://{ip}/bot{token}/sendMessage"
            print(f"[NOTIFIER DEBUG] Bắt đầu request POST tới IP {ip}...")
            try:
                # Giảm timeout xuống 5s để nhanh chóng chuyển sang IP khác nếu bị block
                response = requests.post(url, json=payload, headers=headers, timeout=5, verify=False)
                
                logger.info(f"Telegram Direct Response ({response.status_code}) via {ip}")
                print(f"\n=> KẾT QUẢ TỪ MÁY CHỦ TELEGRAM (IP {ip}): {response.status_code}")
                if response.status_code == 200:
                    return True
                else:
                    print(f"=> LỖI: {response.text[:300]}\n")
            except Exception as e:
                print(f"[NOTIFIER DEBUG] ⚠️ Không thể kết nối tới {ip}: {str(e)}")
                continue # Thử IP tiếp theo
                
        # Nếu đã thử hết IP mà vẫn lỗi
        print("[NOTIFIER DEBUG] ❌ Đã thử hết toàn bộ IP nhưng đều thất bại!")
        return False
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        logger.error(f"Failed to send Telegram alert via Direct IP: {e}")
        return False
