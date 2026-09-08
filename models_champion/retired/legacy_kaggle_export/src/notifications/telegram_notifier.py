import sys
import io
import os
import json
import logging
import urllib.request
import ssl

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

logger = logging.getLogger("Telegram-Notifier")

def get_telegram_config():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    config_path = os.path.join(project_root, "bot_config.json")
    
    from src.utils.crypto_utils import decrypt_value
    
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                json_token = config.get("TELEGRAM_BOT_TOKENS")
                if json_token:
                    token = decrypt_value(json_token)
                
                chat_ids = config.get("TELEGRAM_CHAT_IDS", [])
                json_chat_id = chat_ids[0] if isinstance(chat_ids, list) and chat_ids else config.get("TELEGRAM_CHAT_ID")
                if json_chat_id:
                    chat_id = decrypt_value(json_chat_id)
        except Exception:
            pass
    return token, chat_id

_telegram_real_ip = None

def resolve_telegram_ips():
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    doh_providers = [
        ("https://dns.google/resolve?name=api.telegram.org&type=A", "Answer"),
        ("https://cloudflare-dns.com/dns-query?name=api.telegram.org&type=A", "Answer"),
    ]

    ips = []
    for doh_url, answer_key in doh_providers:
        try:
            req = urllib.request.Request(doh_url, headers={
                "Accept": "application/dns-json", 
                "User-Agent": "DestinyQuant-Bot/1.0"
            })
            with urllib.request.urlopen(req, timeout=3, context=ssl_ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                answers = data.get(answer_key, [])
                for ans in answers:
                    if ans.get("type") == 1 and ans.get("data"):
                        ips.append(ans.get("data"))
        except Exception:
            continue

    fallback_ips = ["149.154.167.220", "149.154.167.197", "149.154.166.110", "149.154.167.92", "149.154.167.50"]
    if not ips:
        ips = fallback_ips
    else:
        ips.extend(fallback_ips)
    
    # Loại bỏ trùng lặp và đưa IP đã lưu (nếu có) lên đầu
    ips = list(set(ips))
    global _telegram_real_ip
    if _telegram_real_ip in ips:
        ips.remove(_telegram_real_ip)
        ips.insert(0, _telegram_real_ip)
        
    return ips

def send_telegram_alert(msg: str):
    print("[NOTIFIER DEBUG] Bắt đầu gọi send_telegram_alert bằng chuẩn urllib đa IP")
    try:
        token, chat_id = get_telegram_config()
        if not token or not chat_id:
            logger.warning(f"Telegram Config missing. Cảnh báo nội bộ: {msg}")
            return False
            
        ips = resolve_telegram_ips()
        
        payload = {
            "chat_id": chat_id,
            "text": f"🚨 [DESTINY-QUANT ALERT]\n{msg}",
            "parse_mode": "HTML"
        }
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "Host": "api.telegram.org"}
        
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        
        last_error = ""
        global _telegram_real_ip
        
        # Thử IP thật trước, nếu lỗi thì fallback sang mảng IP cứng
        for ip in ips:
            url = f"https://{ip}/bot{token}/sendMessage"
            req = urllib.request.Request(url, data=data, headers=headers)
            
            try:
                with urllib.request.urlopen(req, timeout=5, context=ssl_ctx) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    if result.get("ok"):
                        print(f"✅ ĐÃ GỬI THÀNH CÔNG VÀO TELEGRAM qua IP: {ip}")
                        _telegram_real_ip = ip
                        return True
                    else:
                        print(f"=> LỖI API TỪ IP {ip}: {result}")
            except urllib.error.HTTPError as e:
                resp_body = e.read().decode('utf-8') if e.fp else str(e)
                last_error = f"HTTP {e.code}: {e.reason} - {resp_body}"
                print(f"⚠️ Lỗi kết nối tới IP {ip}: {last_error}")
            except Exception as e:
                last_error = str(e)
                print(f"⚠️ Lỗi kết nối tới IP {ip}: {e}")
                continue
                
        print(f"❌ Failed to send Telegram alert to all IPs. Last error: {last_error}")
        _telegram_real_ip = None
        return False
                
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"❌ Critical Error in send_telegram_alert: {e}")
        return False
