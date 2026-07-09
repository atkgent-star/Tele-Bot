import urllib.request
import json
import ssl

ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

payload = {
    'chat_id': '-1003923551986', 
    'text': '🚨 [DESTINY-QUANT ALERT]\n📊 DESTINY-QUANT DAILY REPORT\n━━━━━━━━━━━━━━━━━━━━━━━━\n📅 Ngày: 2026-07-09\n🎯 Top Pick (M4 Consensus): N/A (0.0%)\n💰 Kelly Sizing: 15.0% vốn (Mặc định)\n⚠️ Drawdown: An toàn (0.0%)\n━━━━━━━━━━━━━━━━━━━━━━━━\n📈 M1 Match2: N/A\n📈 M1 Top2:   N/A\n📈 M3 OnFly:  N/A', 
    'parse_mode': 'HTML'
}

data = json.dumps(payload).encode('utf-8')
headers = {"Content-Type": "application/json", "Host": "api.telegram.org"}

ips = ["149.154.167.220", "149.154.167.197", "149.154.166.110"]
for ip in ips:
    print(f"Testing IP: {ip}")
    url = f"https://{ip}/bot8653429803:AAEDeDJM4jxX0awE1DadiLgHXX6gCm8-rhs/sendMessage"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=3)
        print("SUCCESS:", resp.read().decode())
    except urllib.error.HTTPError as e:
        print(f"HTTPError: {e.code}")
        print(e.read().decode())
    except Exception as e:
        print(f"Error: {e}")
