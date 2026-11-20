import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from aiogram.types import Message, Chat, User
from aiogram.filters import CommandObject
from datetime import datetime

from src.services.pnl_calculator_service import PnLCalculatorService
from src.telegram_handler import DinhSoBotLogic
from src.telegram_bot.schemas import UnifiedDTO, MessageType

def test_parse_pnl_query_full():
    query = "/ds-pnl 2026-11-16 MB L: 14, 46 10d, Đ: 57 50k"
    parsed = PnLCalculatorService.parse_pnl_query(query)
    assert parsed["target_date"] == "2026-11-16"
    assert parsed["region"] == "MB"
    assert len(parsed["l_items"]) == 2
    assert parsed["l_items"][0] == {"number": "14", "volume": 10.0}
    assert parsed["l_items"][1] == {"number": "46", "volume": 10.0}
    assert len(parsed["d_items"]) == 1
    assert parsed["d_items"][0] == {"number": "57", "volume": 50000.0}
    assert parsed["is_empty"] is False

def test_parse_pnl_query_pair_expansion():
    query = "/ds-pnl cặp 686 10đ"
    parsed = PnLCalculatorService.parse_pnl_query(query)
    assert parsed["region"] == "MB"
    nums = [it["number"] for it in parsed["l_items"]]
    assert "68" in nums
    assert "86" in nums
    assert parsed["l_items"][0]["volume"] == 10.0

def test_parse_pnl_query_plain_numbers():
    query = "/pnl 14 46 10d"
    parsed = PnLCalculatorService.parse_pnl_query(query)
    assert parsed["region"] == "MB"
    assert len(parsed["l_items"]) == 2
    assert parsed["l_items"][0]["volume"] == 10.0

def test_calculate_pnl_win_and_loss():
    # Mock draw data: 14 hits once, 46 misses, special prize is 97403 (tail 03), 57 misses
    mock_draw = {
        "date": "2026-11-16",
        "region": "MB",
        "special_prize": "97403",
        "special_tail": "03",
        "all_tails": ["03", "14", "54", "48", "23", "32", "04", "91", "32", "06", 
                      "06", "45", "29", "32", "79", "12", "86", "07", "60", "26", 
                      "59", "41", "69", "47", "78", "97", "65"],
        "total_prizes": 27
    }
    parsed = {
        "target_date": "2026-11-16",
        "region": "MB",
        "l_items": [{"number": "14", "volume": 10.0}, {"number": "46", "volume": 10.0}],
        "d_items": [{"number": "57", "volume": 50000.0}],
        "is_empty": False
    }

    res = PnLCalculatorService.calculate_pnl(parsed, mock_draw)
    assert res["l_index"]["cap"] == 460000.0 # 20d * 23k
    assert res["l_index"]["hits"] == 1 # 14 hit once
    assert res["l_index"]["payout"] == 800000.0 # 10d * 80k
    assert res["l_index"]["net_pnl"] == 340000.0 # 800k - 460k

    assert res["d_index"]["cap"] == 50000.0
    assert res["d_index"]["hits"] == 0 # 57 != 03
    assert res["d_index"]["payout"] == 0.0
    assert res["d_index"]["net_pnl"] == -50000.0

    assert res["total_net_pnl"] == 290000.0 # 340k - 50k

    report = PnLCalculatorService.format_pnl_report(res)
    assert "PnL Report - Zone: MB" in report
    assert "Trans_date:" in report
    assert "97403 (03)" in report
    assert "Net PnL (L-Index):</b> +340.000₫ 🟢" in report
    assert "Net PnL (D-Index):</b> -50.000₫ 🔴" in report
    assert "TOTAL NET PNL:</b> +290.000₫ (<b>PROFIT 🟢</b>)" in report

def test_process_pnl_command_help():
    with patch.object(PnLCalculatorService, "evaluate_latest_system_signals", return_value=None):
        res = PnLCalculatorService.process_pnl_command("/ds-pnl")
        assert "HƯỚNG DẪN TÍNH PNL TỰ ĐỘNG" in res
        assert "/ds-pnl L:" in res

@pytest.mark.asyncio
async def test_telegram_handler_pnl_flow():
    bot_logic = DinhSoBotLogic()
    dto = UnifiedDTO(
        bot_token="test_token",
        telegram_id=12345,
        chat_id=12345,
        message_id=1,
        message_type=MessageType.TEXT,
        text="/ds-pnl 2026-11-16 L: 14, 46 10d, Đ: 57 50k"
    )

    outputs = []
    async for chunk in bot_logic.on_message(dto):
        outputs.append(chunk)

    full_output = "".join(outputs)
    assert "PnL Report - Zone: MB" in full_output
    assert "TOTAL NET PNL" in full_output

@pytest.mark.asyncio
async def test_ds_pnl_command_handler_direct():
    from src.telegram_bot.handlers import ds_pnl_command_handler
    
    mock_message = MagicMock(spec=Message)
    mock_message.answer = AsyncMock()
    
    cmd_obj = CommandObject(prefix="/", command="ds-pnl", args="2026-11-16 L: 14 10d")
    
    await ds_pnl_command_handler(mock_message, cmd_obj)
    
    assert mock_message.answer.called
    call_args = mock_message.answer.call_args
    sent_text = call_args[0][0]
    assert "PnL Report - Zone: MB" in sent_text
    assert "1️⃣ L-Index" in sent_text
    assert call_args[1].get("parse_mode") == "HTML"

def test_pnl_mt_region_pricing():
    # MT cost 14k/point, payout 70k/hit
    mock_draw_mt = {
        "date": "2026-11-16",
        "region": "MT",
        "special_prize": "123456",
        "special_tail": "56",
        "all_tails": ["56", "23", "45", "67", "89", "12", "34", "56", "78", "90",
                      "11", "22", "33", "44", "55", "66", "77", "88"],
        "total_prizes": 18
    }
    parsed = {
        "target_date": "2026-11-16",
        "region": "MT",
        "l_items": [{"number": "56", "volume": 10.0}],
        "d_items": [{"number": "56", "volume": 10000.0}],
        "is_empty": False
    }
    res = PnLCalculatorService.calculate_pnl(parsed, mock_draw_mt)
    assert res["region"] == "MT"
    assert res["l_index"]["cap"] == 140000.0 # 10d * 14k
    assert res["l_index"]["hits"] == 2 # '56' appears twice
    assert res["l_index"]["payout"] == 1400000.0 # 2 * 10 * 70k
    assert res["l_index"]["net_pnl"] == 1260000.0

    assert res["d_index"]["cap"] == 10000.0
    assert res["d_index"]["hits"] == 1 # 56 == 56
    assert res["d_index"]["payout"] == 700000.0 # 10k * 70
    assert res["d_index"]["net_pnl"] == 690000.0
