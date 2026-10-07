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
    logger.debug("Bắt đầu gọi send_telegram_alert bằng chuẩn urllib đa IP")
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
                        logger.info(f"✅ Đã gửi thành công alert vào Telegram qua IP: {ip}")
                        _telegram_real_ip = ip
                        return True
                    else:
                        logger.warning(f"=> Lỗi API Telegram từ IP {ip}: {result}")
            except urllib.error.HTTPError as e:
                resp_body = e.read().decode('utf-8') if e.fp else str(e)
                last_error = f"HTTP {e.code}: {e.reason} - {resp_body}"
                logger.warning(f"Lỗi kết nối tới IP {ip}: {last_error}")
                if e.code == 400 and "can't parse entities" in resp_body:
                    try:
                        # Fallback gửi Plain Text không qua HTML parser để bảo đảm tin nhắn luôn đến tay người dùng
                        fallback_payload = {
                            "chat_id": chat_id,
                            "text": f"🚨 [DESTINY-QUANT ALERT]\n{msg}"
                        }
                        fallback_data = json.dumps(fallback_payload).encode("utf-8")
                        fallback_req = urllib.request.Request(url, data=fallback_data, headers=headers)
                        with urllib.request.urlopen(fallback_req, timeout=5, context=ssl_ctx) as fb_resp:
                            fb_res = json.loads(fb_resp.read().decode("utf-8"))
                            if fb_res.get("ok"):
                                logger.info(f"✅ Đã gửi thành công alert qua Plain Text fallback (IP: {ip})")
                                _telegram_real_ip = ip
                                return True
                    except Exception as fb_err:
                        logger.warning(f"Lỗi gửi fallback plain text tới IP {ip}: {fb_err}")
            except Exception as e:
                last_error = str(e)
                logger.warning(f"Lỗi kết nối tới IP {ip}: {e}")
                continue
                
        logger.error(f"Failed to send Telegram alert to all IPs. Last error: {last_error}")
        _telegram_real_ip = None
        return False
                
    except Exception as e:
        logger.error(f"Critical Error in send_telegram_alert: {e}", exc_info=True)
        return False


def send_telegram_document(file_path: str, caption: str = "") -> bool:
    """
    Gửi file tài liệu (.md, .html, .json, .csv) trực tiếp vào Telegram qua endpoint sendDocument.
    Sử dụng cơ chế DoH đa IP bypass và bảo đảm truyền tải toàn vẹn.
    """
    if not os.path.exists(file_path):
        logger.warning(f"File không tồn tại để gửi Telegram: {file_path}")
        return False

    try:
        token, chat_id = get_telegram_config()
        if not token or not chat_id:
            logger.warning(f"Telegram Config missing. Không thể gửi file: {file_path}")
            return False

        ips = resolve_telegram_ips()
        filename = os.path.basename(file_path)

        with open(file_path, "rb") as f:
            file_bytes = f.read()

        boundary = "----TelegramBoundary" + os.urandom(16).hex()
        body = []
        body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode('utf-8'))
        if caption:
            body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode('utf-8'))
        
        content_type = "text/markdown" if file_path.endswith(".md") else ("text/html" if file_path.endswith(".html") else "application/octet-stream")
        body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'.encode('utf-8'))
        body.append(file_bytes)
        body.append(f'\r\n--{boundary}--\r\n'.encode('utf-8'))

        data = b"".join(body)
        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(data)),
            "Host": "api.telegram.org"
        }

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        global _telegram_real_ip
        for ip in ips:
            url = f"https://{ip}/bot{token}/sendDocument"
            req = urllib.request.Request(url, data=data, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=15, context=ssl_ctx) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    if result.get("ok"):
                        logger.info(f"✅ Đã gửi thành công file [{filename}] vào Telegram qua IP: {ip}")
                        _telegram_real_ip = ip
                        return True
                    else:
                        logger.warning(f"=> Lỗi API sendDocument từ IP {ip}: {result}")
            except Exception as e:
                logger.debug(f"Thử IP {ip} thất bại cho sendDocument: {e}")
                continue

        logger.error(f"Failed to send Telegram document {filename} to all IPs.")
        return False

    except Exception as e:
        logger.error(f"❌ Lỗi khi gửi file vào Telegram: {e}")
        return False

