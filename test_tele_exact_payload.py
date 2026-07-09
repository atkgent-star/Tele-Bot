import urllib.request
import json
import ssl

ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

msg = """📊 DESTINY-QUANT DAILY REPORT
━━━━━━━━━━━━━━━━━━━━━━━━
📅 Ngày: 2026-07-09
🎯 Top Pick (M4 Consensus): 46 (82.9%)
💰 Kelly Sizing: 20.19% vốn (~2,019,000₫)
⚠️ Drawdown: An toàn (0.0%)
━━━━━━━━━━━━━━━━━━━━━━━━
📈 M1 Match2: 59, 51, 58, 52
📈 M1 Top2:   49, 02, 42, 46
📈 M3 OnFly:  N/A"""

payload = {
    'chat_id': '-1003923551986', 
    'text': f"🚨 [DESTINY-QUANT ALERT]\n{msg}", 
    'parse_mode': 'HTML'
}

data = json.dumps(payload).encode('utf-8')
headers = {"Content-Type": "application/json", "Host": "api.telegram.org"}

url = f"https://149.154.167.220/bot8653429803:AAEDeDJM4jxX0awE1DadiLgHXX6gCm8-rhs/sendMessage"
req = urllib.request.Request(url, data=data, headers=headers)
try:
    resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=3)
    print("SUCCESS:", resp.read().decode())
except urllib.error.HTTPError as e:
    print(f"HTTPError: {e.code}")
    print(e.read().decode())
except Exception as e:
    print(f"Error: {e}")
