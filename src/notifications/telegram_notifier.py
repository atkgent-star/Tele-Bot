import os
import json
import logging
import urllib.request
import ssl

logger = logging.getLogger("Telegram-Notifier")

def get_telegram_config():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    config_path = os.path.join(project_root, "bot_config.json")
    
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                if not token:
                    token = config.get("TELEGRAM_BOT_TOKENS", token)
                if not chat_id:
                    chat_ids = config.get("TELEGRAM_CHAT_IDS", [])
                    chat_id = chat_ids[0] if isinstance(chat_ids, list) and chat_ids else config.get("TELEGRAM_CHAT_ID", chat_id)
        except Exception:
            pass
    return token, chat_id

_telegram_real_ip = None

def resolve_telegram_ip():
    global _telegram_real_ip
    if _telegram_real_ip:
        return _telegram_real_ip

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    doh_providers = [
        ("https://dns.google/resolve?name=api.telegram.org&type=A", "Answer"),
        ("https://cloudflare-dns.com/dns-query?name=api.telegram.org&type=A", "Answer"),
    ]

    for doh_url, answer_key in doh_providers:
        try:
            req = urllib.request.Request(doh_url, headers={
                "Accept": "application/dns-json", 
                "User-Agent": "DestinyQuant-Bot/1.0"
            })
            with urllib.request.urlopen(req, timeout=5, context=ssl_ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                answers = data.get(answer_key, [])
                for ans in answers:
                    if ans.get("type") == 1:
                        ip = ans.get("data")
                        if ip:
                            _telegram_real_ip = ip
                            return ip
        except Exception:
            continue

    fallback_ips = ["149.154.167.220", "149.154.167.197", "149.154.166.110"]
    _telegram_real_ip = fallback_ips[0]
    return fallback_ips[0]

def send_telegram_alert(msg: str):
    print("[NOTIFIER DEBUG] Bắt đầu gọi send_telegram_alert bằng chuẩn urllib (giống AI Trading)")
    try:
        token, chat_id = get_telegram_config()
        if not token or not chat_id:
            logger.warning(f"Telegram Config missing. Cảnh báo nội bộ: {msg}")
            return False
            
        real_ip = resolve_telegram_ip()
        
        if real_ip:
            url = f"https://{real_ip}/bot{token}/sendMessage"
            host_header = "api.telegram.org"
        else:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            host_header = None
            
        payload = {
            "chat_id": chat_id,
            "text": f"🚨 [DESTINY-QUANT ALERT]\n{msg}",
            "parse_mode": "HTML"
        }
        
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if host_header:
            headers["Host"] = host_header
            
        req = urllib.request.Request(url, data=data, headers=headers)
        
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        
        with urllib.request.urlopen(req, timeout=15, context=ssl_ctx) as response:
            result = json.loads(response.read().decode("utf-8"))
            if result.get("ok"):
                print("✅ ĐÃ GỬI THÀNH CÔNG VÀO TELEGRAM!")
                return True
            else:
                print(f"=> LỖI API TELEGRAM: {result}")
                return False
                
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"❌ Failed to send Telegram alert: {e}")
        global _telegram_real_ip
        _telegram_real_ip = None
        return False
