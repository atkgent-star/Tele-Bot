def grade_3digit_signal(signal_number: str, actual_result: dict) -> dict:
    """
    Grade một tín hiệu 3 chữ số.

    Args:
        signal_number: chuỗi 3 ký tự, VD "423", "007" — LUÔN 3 ký tự
        actual_result: Draw ngày hôm đó dict có 'giai_db' (chuỗi) và 'all_prizes_3plus' (list)

    Returns:
        {"hit": bool, "type": "top3"|"match3"|"miss", "pnl": float}
    """
    # ⚠️ Validation bắt buộc trước khi grade
    assert len(signal_number) == 3, f"Signal phải đúng 3 ký tự, got: '{signal_number}'"
    assert signal_number.isdigit(), f"Signal phải là chữ số, got: '{signal_number}'"

    last2 = signal_number[1:]   # 2 số cuối
    dac_biet_3d = str(actual_result["giai_db"]).zfill(5)[-3:]

    if signal_number == dac_biet_3d:
        return {"hit": True, "type": "top3", "pnl": 400/23 - 1}   # 3-Digit payout
    elif any(str(v).endswith(last2) for v in actual_result["all_prizes_3plus"]):
        return {"hit": True, "type": "match3", "pnl": 4.5 - 1}    # Proxy payout
    else:
        return {"hit": False, "type": "miss", "pnl": -1.0}
