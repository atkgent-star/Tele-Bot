import pytest
import os
import json
import logging
from unittest.mock import patch, MagicMock

from src.utils.security_masking import mask_token, mask_chat_id, redact_sensitive_text, SensitiveDataLogFilter
from src.notifications.telegram_notifier import get_telegram_targets, send_telegram_alert
from src.utils.crypto_utils import encrypt_value, decrypt_value

def test_mask_token():
    assert mask_token("8653429803:AAGYnF3u7_4917sampletoken123456789") == "86534***6789"
    assert mask_token("") == ""
    assert mask_token(None) == ""
    assert mask_token("short") == "***"

def test_mask_chat_id():
    assert mask_chat_id("-1003923551986") == "-1003***986"
    assert mask_chat_id(-1003923551986) == "-1003***986"
    assert mask_chat_id("12345678") == "12***678"
    assert mask_chat_id("") == ""
    assert mask_chat_id(None) == ""

def test_redact_sensitive_text():
    token = "8653429803:AAGYnF3u7_4917sampletoken123456789"
    cid = "-1003923551986"
    raw = f"Connecting to https://149.154.167.220/bot{token}/sendMessage for chat {cid}!"
    redacted = redact_sensitive_text(raw)
    
    assert token not in redacted
    assert cid not in redacted
    assert "[REDACTED_TOKEN]" in redacted
    assert "-1003***986" in redacted

def test_logging_filter_scrubs_records():
    log_filter = SensitiveDataLogFilter()
    token = "8653429803:AAGYnF3u7_4917sampletoken123456789"
    cid = "-1003923551986"
    
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg=f"Bot token {token} sent message to {cid}",
        args=(),
        exc_info=None
    )
    
    log_filter.filter(record)
    assert token not in record.msg
    assert cid not in record.msg

def test_multi_channel_get_telegram_targets(tmp_path, monkeypatch):
    test_cfg_path = tmp_path / "bot_config.json"
    
    token = "8653429803:AAGYnF3u7_4917sampletoken123456789"
    trade_cid = "-1001111111111"
    sys_cid = "-1002222222222"
    all_cid = "-1003333333333"
    
    cfg_data = {
        "TELEGRAM_BOT_TOKENS": encrypt_value(token),
        "TELEGRAM_CHAT_IDS": [encrypt_value(trade_cid), encrypt_value(sys_cid), encrypt_value(all_cid)],
        "TELEGRAM_CHAT_GROUPS": [
            {"id": "g1", "name": "Kênh Số Trade", "chat_id": encrypt_value(trade_cid), "purpose": "TRADE"},
            {"id": "g2", "name": "Kênh Sys_log", "chat_id": encrypt_value(sys_cid), "purpose": "SYS_LOG"},
            {"id": "g3", "name": "Kênh Tất Cả", "chat_id": encrypt_value(all_cid), "purpose": "ALL"}
        ]
    }
    with open(test_cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg_data, f)
        
    monkeypatch.setattr("os.path.join", lambda *args: str(test_cfg_path) if "bot_config.json" in args else os.path.join(*args))
    
    # 1. Test target TRADE
    tok, targets_trade = get_telegram_targets(purpose="TRADE")
    assert tok == token
    assert trade_cid in targets_trade
    assert all_cid in targets_trade
    assert sys_cid not in targets_trade
    
    # 2. Test target SYS_LOG
    tok, targets_sys = get_telegram_targets(purpose="SYS_LOG")
    assert tok == token
    assert sys_cid in targets_sys
    assert all_cid in targets_sys
    assert trade_cid not in targets_sys
    
    # 3. Test target ALL
    tok, targets_all = get_telegram_targets(purpose="ALL")
    assert tok == token
    assert trade_cid in targets_all
    assert sys_cid in targets_all
    assert all_cid in targets_all

def test_send_telegram_alert_dispatch(monkeypatch):
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps({"ok": True}).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp
    
    sent_payloads = []
    def fake_urlopen(req, *args, **kwargs):
        if hasattr(req, "data") and req.data:
            sent_payloads.append(json.loads(req.data.decode("utf-8")))
        return mock_resp
        
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("src.notifications.telegram_notifier.get_telegram_targets", 
                        lambda purpose="ALL": ("token_123", ["-1001111111111", "-1002222222222"]))
    
    success = send_telegram_alert("Thông báo kiểm thử hệ thống")
    assert success is True
    assert len(sent_payloads) == 2
    assert sent_payloads[0]["chat_id"] == "-1001111111111"
    assert sent_payloads[1]["chat_id"] == "-1002222222222"

@pytest.mark.asyncio
async def test_endpoint_get_and_save_bot_config(tmp_path, monkeypatch):
    from src.dinhso_engine import get_bot_config, save_bot_config, BotConfigRequest, ChatGroupItem
    
    test_cfg_path = tmp_path / "bot_config.json"
    token = "8653429803:AAGYnF3u7_4917sampletoken123456789"
    cid1 = "-1003923551986"
    
    cfg_data = {
        "TELEGRAM_BOT_TOKENS": encrypt_value(token),
        "TELEGRAM_CHAT_IDS": [encrypt_value(cid1)],
        "TELEGRAM_CHAT_GROUPS": [
            {"id": "cg_1", "name": "Kênh Số Trade", "chat_id": encrypt_value(cid1), "purpose": "TRADE"}
        ]
    }
    with open(test_cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg_data, f)
        
    monkeypatch.setattr("os.path.exists", lambda path: True if path == "bot_config.json" else os.path.exists(path))
    
    real_open = open
    def fake_open(file, mode="r", *args, **kwargs):
        if file == "bot_config.json":
            return real_open(test_cfg_path, mode, *args, **kwargs)
        return real_open(file, mode, *args, **kwargs)
        
    monkeypatch.setattr("builtins.open", fake_open)
    monkeypatch.setattr("src.dinhso_engine.start_bot_tasks", lambda tok: None)
    monkeypatch.setattr("src.dinhso_engine.stop_bot_tasks", lambda: None)
    
    # 1. Test GET config
    conf = get_bot_config()
    assert conf["has_token"] is True
    assert conf["TELEGRAM_BOT_TOKENS"] == mask_token(token)
    assert len(conf["TELEGRAM_CHAT_GROUPS"]) == 1
    assert conf["TELEGRAM_CHAT_GROUPS"][0]["purpose"] == "TRADE"
    
    # 2. Test POST config with masked token and new group
    cid2 = "-1008888888888"
    save_req = BotConfigRequest(
        token=conf["TELEGRAM_BOT_TOKENS"], # Gửi masked token
        chat_groups=[
            ChatGroupItem(id="cg_1", name="Kênh Số Trade", chat_id=cid1, purpose="TRADE"),
            ChatGroupItem(id="cg_2", name="Kênh Sys_log", chat_id=cid2, purpose="SYS_LOG")
        ]
    )
    save_res = await save_bot_config(save_req)
    assert save_res["success"] is True
    
    # Đọc lại và verify
    conf2 = get_bot_config()
    assert conf2["has_token"] is True
    assert len(conf2["TELEGRAM_CHAT_GROUPS"]) == 2
    assert conf2["TELEGRAM_CHAT_GROUPS"][0]["purpose"] == "TRADE"
    assert conf2["TELEGRAM_CHAT_GROUPS"][1]["purpose"] == "SYS_LOG"

@pytest.mark.asyncio
async def test_endpoint_test_bot_connection(monkeypatch):
    import src.dinhso_engine as engine
    from src.dinhso_engine import test_bot_connection, BotTestRequest
    
    mock_engine = MagicMock()
    mock_engine.enqueue_message = MagicMock()
    
    async def async_enqueue(target, msg, *args, **kwargs):
        return True
        
    mock_engine.enqueue_message.side_effect = async_enqueue
    monkeypatch.setattr(engine, "bot_broadcast_engine", mock_engine)
    
    # Test TRADE target
    res_trade = await test_bot_connection(BotTestRequest(target="TRADE"))
    assert res_trade["success"] is True
    assert mock_engine.enqueue_message.call_args[0][0] == "TRADE"
    assert "Số Trade" in mock_engine.enqueue_message.call_args[0][1]
    
    # Test SYS_LOG target
    res_sys = await test_bot_connection(BotTestRequest(target="SYS_LOG"))
    assert res_sys["success"] is True
    assert mock_engine.enqueue_message.call_args[0][0] == "SYS_LOG"
    assert "Sys_log" in mock_engine.enqueue_message.call_args[0][1]
