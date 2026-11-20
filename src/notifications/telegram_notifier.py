import sys
import io
import os
import json
import logging
import urllib.request
import ssl
from typing import Optional, List, Union

os.environ['PYTHONIOENCODING'] = 'utf-8'
if "pytest" not in sys.modules and not os.environ.get("PYTEST_CURRENT_TEST"):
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

from src.utils.security_masking import mask_chat_id, mask_token, redact_sensitive_text, SensitiveDataLogFilter

logger = logging.getLogger("Telegram-Notifier")
if not any(isinstance(f, SensitiveDataLogFilter) for f in logger.filters):
    logger.addFilter(SensitiveDataLogFilter())

def get_telegram_targets(purpose: str = "ALL"):
    """
    Trả về token và danh sách các chat_id tương ứng với mục đích (purpose):
    - TRADE: Khuyến nghị số trade (Daily Inference, Allocator 2.0...)
    - SYS_LOG: Nhật ký hệ thống / Cảnh báo vận hành
    - ALL: Tất cả các kênh
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    target_chat_ids: List[str] = []
    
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
                
                # 1. Đọc groups có phân loại mục đích
                groups = config.get("TELEGRAM_CHAT_GROUPS", [])
                p_upper = purpose.upper()
                for g in groups:
                    g_purpose = str(g.get("purpose", "ALL")).upper()
                    cid_raw = g.get("chat_id")
                    if not cid_raw:
                        continue
                    dec_cid = str(decrypt_value(cid_raw)).strip()
                    if p_upper == "ALL" or g_purpose == "ALL" or g_purpose == p_upper:
                        if dec_cid and dec_cid not in target_chat_ids:
                            target_chat_ids.append(dec_cid)

                # 2. Fallback nếu không có group nào hoặc config cũ chỉ có TELEGRAM_CHAT_IDS
                if not target_chat_ids:
                    chat_ids = config.get("TELEGRAM_CHAT_IDS", [])
                    if isinstance(chat_ids, list):
                        for cid in chat_ids:
                            dec = str(decrypt_value(cid)).strip()
                            if dec and dec not in target_chat_ids:
                                target_chat_ids.append(dec)
                    single_cid = config.get("TELEGRAM_CHAT_ID")
                    if single_cid:
                        dec = str(decrypt_value(single_cid)).strip()
                        if dec and dec not in target_chat_ids:
                            target_chat_ids.append(dec)
        except Exception as e:
            logger.error(f"Lỗi đọc config trong telegram_notifier: {redact_sensitive_text(str(e))}")
            
    # Fallback to env var if still empty
    if not target_chat_ids and os.getenv("TELEGRAM_CHAT_ID"):
        target_chat_ids.append(os.getenv("TELEGRAM_CHAT_ID").strip())
        
    return token, target_chat_ids

def get_telegram_config(purpose: str = "ALL"):
    """Hàm tương thích ngược trả về (token, primary_chat_id)."""
    token, targets = get_telegram_targets(purpose=purpose)
    primary_chat_id = targets[0] if targets else ""
    return token, primary_chat_id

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

def send_telegram_alert(msg: str, purpose: str = "SYS_LOG", chat_id: Optional[str] = None) -> bool:
    """
    Gửi cảnh báo / thông điệp vào Telegram với cơ chế phân phối theo mục đích (purpose)
    và bảo vệ Zero-Trust (che giấu hoàn toàn Token và Chat ID trên log).
    """
    logger.debug(f"Bắt đầu gọi send_telegram_alert (purpose={purpose})")
    try:
        token, configured_targets = get_telegram_targets(purpose=purpose)
        
        # Xác định danh sách target chat IDs
        if chat_id:
            targets = [str(chat_id).strip()]
        else:
            targets = configured_targets
            
        if not token or not targets:
            logger.warning("Telegram Config missing (chưa cấu hình Bot Token hoặc Chat ID).")
            return False
            
        ips = resolve_telegram_ips()
        
        # Định dạng text: Giữ nguyên header nếu đã có emoji tiêu đề chuẩn
        if any(msg.startswith(p) for p in ("📊", "🚨", "🏛️", "🔔", "✅", "⚠️", "💎", "🔥")):
            formatted_text = msg
        else:
            formatted_text = f"🚨 [DESTINY-QUANT ALERT]\n{msg}"
            
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        
        headers = {"Content-Type": "application/json", "Host": "api.telegram.org"}
        global _telegram_real_ip
        any_success = False

        for target_cid in targets:
            masked_cid = mask_chat_id(target_cid)
            payload = {
                "chat_id": target_cid,
                "text": formatted_text,
                "parse_mode": "HTML"
            }
            data = json.dumps(payload).encode("utf-8")
            sent_for_target = False
            last_error = ""

            for ip in ips:
                url = f"https://{ip}/bot{token}/sendMessage"
                req = urllib.request.Request(url, data=data, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=5, context=ssl_ctx) as response:
                        result = json.loads(response.read().decode("utf-8"))
                        if result.get("ok"):
                            logger.info(f"✅ Đã gửi thành công alert vào Telegram (Chat: {masked_cid}) qua IP: {ip}")
                            _telegram_real_ip = ip
                            sent_for_target = True
                            any_success = True
                            break
                        else:
                            logger.warning(f"=> Lỗi API Telegram từ IP {ip}: {redact_sensitive_text(str(result))}")
                except urllib.error.HTTPError as e:
                    resp_body = e.read().decode('utf-8') if e.fp else str(e)
                    last_error = f"HTTP {e.code}: {e.reason} - {resp_body}"
                    logger.warning(f"Lỗi kết nối tới IP {ip}: {redact_sensitive_text(last_error)}")
                    if e.code == 400 and "can't parse entities" in resp_body:
                        try:
                            # Fallback gửi Plain Text không qua HTML parser để bảo đảm tin nhắn luôn đến tay người dùng
                            fallback_payload = {
                                "chat_id": target_cid,
                                "text": formatted_text
                            }
                            fallback_data = json.dumps(fallback_payload).encode("utf-8")
                            fallback_req = urllib.request.Request(url, data=fallback_data, headers=headers)
                            with urllib.request.urlopen(fallback_req, timeout=5, context=ssl_ctx) as fb_resp:
                                fb_res = json.loads(fb_resp.read().decode("utf-8"))
                                if fb_res.get("ok"):
                                    logger.info(f"✅ Đã gửi alert thành công qua Plain Text fallback (Chat: {masked_cid})")
                                    _telegram_real_ip = ip
                                    sent_for_target = True
                                    any_success = True
                                    break
                        except Exception as fb_err:
                            logger.warning(f"Lỗi gửi fallback plain text tới IP {ip}: {redact_sensitive_text(str(fb_err))}")
                except Exception as e:
                    last_error = str(e)
                    logger.warning(f"Lỗi kết nối tới IP {ip}: {redact_sensitive_text(last_error)}")
                    continue
            
            if not sent_for_target:
                logger.error(f"Thất bại gửi alert đến Chat {masked_cid}. Lỗi cuối: {redact_sensitive_text(last_error)}")
                
        return any_success
                
    except Exception as e:
        logger.error(f"Critical Error in send_telegram_alert: {redact_sensitive_text(str(e))}", exc_info=True)
        return False


def send_telegram_document(file_path: str, caption: str = "", purpose: str = "SYS_LOG", chat_id: Optional[str] = None) -> bool:
    """
    Gửi file tài liệu (.md, .html, .json, .csv) trực tiếp vào Telegram qua endpoint sendDocument.
    Sử dụng cơ chế DoH đa IP bypass, che giấu log nhạy cảm và bảo đảm truyền tải toàn vẹn.
    """
    if not os.path.exists(file_path):
        logger.warning(f"File không tồn tại để gửi Telegram: {file_path}")
        return False

    try:
        token, configured_targets = get_telegram_targets(purpose=purpose)
        if chat_id:
            targets = [str(chat_id).strip()]
        else:
            targets = configured_targets

        if not token or not targets:
            logger.warning(f"Telegram Config missing. Không thể gửi file: {file_path}")
            return False

        ips = resolve_telegram_ips()
        filename = os.path.basename(file_path)

        with open(file_path, "rb") as f:
            file_bytes = f.read()

        content_type = "text/markdown" if file_path.endswith(".md") else ("text/html" if file_path.endswith(".html") else "application/octet-stream")
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        global _telegram_real_ip
        any_success = False

        for target_cid in targets:
            masked_cid = mask_chat_id(target_cid)
            boundary = "----TelegramBoundary" + os.urandom(16).hex()
            body = []
            body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{target_cid}\r\n'.encode('utf-8'))
            if caption:
                body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode('utf-8'))
            body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'.encode('utf-8'))
            body.append(file_bytes)
            body.append(f'\r\n--{boundary}--\r\n'.encode('utf-8'))

            data = b"".join(body)
            headers = {
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Content-Length": str(len(data)),
                "Host": "api.telegram.org"
            }

            sent_ok = False
            for ip in ips:
                url = f"https://{ip}/bot{token}/sendDocument"
                req = urllib.request.Request(url, data=data, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=15, context=ssl_ctx) as response:
                        result = json.loads(response.read().decode("utf-8"))
                        if result.get("ok"):
                            logger.info(f"✅ Đã gửi thành công file [{filename}] vào Telegram (Chat: {masked_cid}) qua IP: {ip}")
                            _telegram_real_ip = ip
                            sent_ok = True
                            any_success = True
                            break
                        else:
                            logger.warning(f"=> Lỗi API sendDocument từ IP {ip}: {redact_sensitive_text(str(result))}")
                except Exception as e:
                    logger.debug(f"Thử IP {ip} thất bại cho sendDocument: {redact_sensitive_text(str(e))}")
                    continue

            if not sent_ok:
                logger.error(f"Failed to send Telegram document {filename} to chat {masked_cid}.")

        return any_success

    except Exception as e:
        logger.error(f"❌ Lỗi khi gửi file vào Telegram: {redact_sensitive_text(str(e))}")
        return False
