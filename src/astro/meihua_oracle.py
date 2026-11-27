"""
Meihua Oracle — Port from Vanly meihuaEngine.ts
Mai Hoa Dịch Số: Gieo quẻ theo thời gian hoặc dữ liệu thị trường.
Tính Thể/Dụng, Sinh Khắc, Score (15-90).

Source: e:/GrowMindset/Vanly/src/engines/meihuaEngine.ts
"""
import logging
from datetime import datetime, date
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)

# ─── Bảng Tiên Thiên Bát Quái ────────────────────────────────────────
# Index 1-8: Càn, Đoài, Ly, Chấn, Tốn, Khảm, Cấn, Khôn
TRIGRAM_NAMES   = ["", "Càn", "Đoài", "Ly", "Chấn", "Tốn", "Khảm", "Cấn", "Khôn"]
TRIGRAM_ELEMENT = ["", "Kim", "Kim", "Hỏa", "Mộc", "Mộc", "Thủy", "Thổ", "Thổ"]
TRIGRAM_NATURE  = ["", "Trời", "Đầm", "Lửa", "Sấm", "Gió", "Nước", "Núi", "Đất"]

# Trigram index → 3-bit binary (từ dưới lên trên: Sơ → Thượng)
TRIGRAM_TO_BIN = ["000", "111", "011", "101", "001", "110", "010", "100", "000"]

# ─── Ngũ Hành Sinh Khắc ──────────────────────────────────────────────
SHENG = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
KE    = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}

# ─── 18 Loại Chiêm Bốc ──────────────────────────────────────────────
DIVINATION_KB = {
    "Giao Dịch": {
        "ti_meaning": "Người mua/bán",
        "yong_meaning": "Hàng/Đối tác",
        "principle": "Thể Dụng sinh hợp = thành",
        "special": "Hỗ quái = trung gian/môi giới",
    },
    "Tài Vận": {
        "ti_meaning": "Bản thân",
        "yong_meaning": "Tiền/Tài sản",
        "principle": "Thể khắc Dụng = kiếm được tiền",
        "special": "Thủy = tiền lưu thông, Hỏa = tiêu hao",
    },
    "Mưu Vọng": {
        "ti_meaning": "Người mưu tính",
        "yong_meaning": "Mục tiêu",
        "principle": "Quẻ tổng hợp cho Có nên...không?",
        "special": "Hỗ quái = quá trình, Biến quái = kết quả",
    },
}


def _get_relationship(ti_element: str, yong_element: str) -> Dict[str, Any]:
    """Xác định quan hệ Sinh Khắc giữa Thể và Dụng."""
    if ti_element == yong_element:
        return {"type": "Tỷ Hòa", "meaning": "Thể và Dụng cùng hành — bình ổn, thuận lợi vừa phải.", "score": 60}

    if SHENG.get(yong_element) == ti_element:
        return {"type": "Dụng sinh Thể", "meaning": "Sự việc HỖ TRỢ bạn — ĐẠI CÁT, rất thuận lợi.", "score": 90}
    if SHENG.get(ti_element) == yong_element:
        return {"type": "Thể sinh Dụng", "meaning": "Bạn phải BỎ SỨC cho sự việc — hao tổn, mệt nhọc.", "score": 40}
    if KE.get(ti_element) == yong_element:
        return {"type": "Thể khắc Dụng", "meaning": "Bạn KIỂM SOÁT được sự việc — thành công nhưng vất vả.", "score": 70}
    if KE.get(yong_element) == ti_element:
        return {"type": "Dụng khắc Thể", "meaning": "Sự việc GÂY KHÓ cho bạn — ĐẠI HUNG, nên tránh.", "score": 15}

    return {"type": "Không xác định", "meaning": "Quan hệ chưa rõ.", "score": 50}


def _get_lunar_values(dt: datetime) -> Tuple[int, int, int, int, bool]:
    """
    Lấy giá trị Âm Lịch (Năm Chi theo Mồng 1 Tết, Tháng, Ngày, Giờ Chi, có nhuận không).
    CẤM fallback sang Dương Lịch (Fail-closed để tránh gieo quẻ sai 100%).
    """
    try:
        # Thử import lunardate (pip install lunardate)
        from lunardate import LunarDate
        ld = LunarDate.fromSolarDate(dt.year, dt.month, dt.day)
        # Tính Zhi Index từ Lunar Year (Tý=1, Sửu=2, ..., Hợi=12 — đổi năm tại Mồng 1 Tết)
        year_val = ((ld.year - 4) % 12) + 1  # Tý bắt đầu năm 4 AD
        month_val = ld.month
        day_val = ld.day
        is_leap = bool(getattr(ld, "isLeapMonth", False))
    except ImportError as exc:
        # Fail-closed: tuyệt đối không fallback Dương Lịch gây sai toàn bộ quẻ
        raise RuntimeError(
            "[MeihuaOracle] Thiếu thư viện 'lunardate'. "
            "Hãy chạy bằng .venv của dự án Dinh so hoặc cài đặt 'pip install lunardate'. "
            "Từ chối fallback Dương Lịch để bảo toàn độ chính xác."
        ) from exc

    # Giờ Chi: Tý=1 (23h-1h), Sửu=2 (1h-3h), ..., Thân=9 (15h-17h), Dậu=10 (17h-19h)
    hour_val = ((dt.hour + 1) // 2) % 12 + 1

    return year_val, month_val, day_val, hour_val, is_leap


class MeihuaOracle:
    """
    Mai Hoa Dịch Số — Khởi quẻ theo thời gian hoặc dữ liệu thị trường.
    Port 1:1 từ Vanly meihuaEngine.ts.
    """

    @staticmethod
    def cast_by_time(dt: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Khởi quẻ Mai Hoa theo thời gian (Năm, Tháng, Ngày, Giờ Âm Lịch).

        Returns: Dict chứa upper/lower trigram idx, changing line, ti/yong idx.
        """
        if dt is None:
            dt = datetime.now()

        year_val, month_val, day_val, hour_val, is_leap = _get_lunar_values(dt)
        day_param = year_val + month_val + day_val

        # Thượng Quái: (Năm + Tháng + Ngày) % 8
        upper_trigram = day_param % 8
        if upper_trigram == 0:
            upper_trigram = 8

        # Hạ Quái: (Năm + Tháng + Ngày + Giờ) % 8
        lower_trigram = (day_param + hour_val) % 8
        if lower_trigram == 0:
            lower_trigram = 8

        # Hào Động: (Năm + Tháng + Ngày + Giờ) % 6
        changing_line = (day_param + hour_val) % 6
        if changing_line == 0:
            changing_line = 6

        # Quẻ Chủ (binary)
        upper_bin = TRIGRAM_TO_BIN[upper_trigram]
        lower_bin = TRIGRAM_TO_BIN[lower_trigram]
        original_binary = lower_bin + upper_bin  # 6 bits

        # Quẻ Biến (đảo hào động)
        char_array = list(original_binary)
        target_idx = changing_line - 1
        char_array[target_idx] = "0" if char_array[target_idx] == "1" else "1"
        changed_binary = "".join(char_array)

        # Thể - Dụng
        if changing_line <= 3:
            ti_idx = upper_trigram
            yong_idx = lower_trigram
        else:
            ti_idx = lower_trigram
            yong_idx = upper_trigram

        return {
            "original_hexagram_idx": int(original_binary[::-1], 2),
            "changed_hexagram_idx": int(changed_binary[::-1], 2),
            "upper_trigram_idx": upper_trigram,
            "lower_trigram_idx": lower_trigram,
            "changing_line": changing_line,
            "ti_idx": ti_idx,
            "yong_idx": yong_idx,
            "timestamp": dt.isoformat(),
            "lunar_meta": {
                "year_val": year_val,
                "month_val": month_val,
                "day_val": day_val,
                "hour_val": hour_val,
                "day_param": day_param,
                "is_leap_month": is_leap,
                "lunar_date_str": f"{day_val}/{month_val}{' (Nhuận)' if is_leap else ''}",
            },
        }

    @staticmethod
    def cast_by_market_data(
        high: float, low: float, close: float,
        volume: float, timestamp: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Khởi quẻ Mai Hoa bằng dữ liệu thị trường.
        Biến giá và khối lượng thành số gieo quẻ (deterministic).

        Args:
            high: Giá cao nhất.
            low: Giá thấp nhất.
            close: Giá đóng cửa.
            volume: Khối lượng giao dịch.
            timestamp: Thời điểm giao dịch.
        """
        if timestamp is None:
            timestamp = datetime.now()

        # Price numerology: Tổng giá → số
        price_sum = int(abs(high + low + close) * 100)
        vol_int = int(abs(volume))

        # Lấy thêm giá trị giờ Chi
        hour_val = ((timestamp.hour + 1) // 2) % 12 + 1

        # Thượng Quái
        upper_trigram = (price_sum + hour_val) % 8
        if upper_trigram == 0:
            upper_trigram = 8

        # Hạ Quái
        lower_trigram = (vol_int + hour_val) % 8
        if lower_trigram == 0:
            lower_trigram = 8

        # Hào Động
        changing_line = (price_sum + vol_int + hour_val) % 6
        if changing_line == 0:
            changing_line = 6

        # Binary
        upper_bin = TRIGRAM_TO_BIN[upper_trigram]
        lower_bin = TRIGRAM_TO_BIN[lower_trigram]
        original_binary = lower_bin + upper_bin

        char_array = list(original_binary)
        target_idx = changing_line - 1
        char_array[target_idx] = "0" if char_array[target_idx] == "1" else "1"
        changed_binary = "".join(char_array)

        if changing_line <= 3:
            ti_idx = upper_trigram
            yong_idx = lower_trigram
        else:
            ti_idx = lower_trigram
            yong_idx = upper_trigram

        return {
            "original_hexagram_idx": int(original_binary[::-1], 2),
            "changed_hexagram_idx": int(changed_binary[::-1], 2),
            "upper_trigram_idx": upper_trigram,
            "lower_trigram_idx": lower_trigram,
            "changing_line": changing_line,
            "ti_idx": ti_idx,
            "yong_idx": yong_idx,
            "timestamp": timestamp.isoformat(),
            "market_input": {"high": high, "low": low, "close": close, "volume": volume},
        }

    @staticmethod
    def analyze(result: Dict[str, Any]) -> Dict[str, Any]:
        """Phân tích quẻ: Thể/Dụng, Sinh Khắc, Score."""
        ti_idx = result["ti_idx"]
        yong_idx = result["yong_idx"]
        upper_idx = result["upper_trigram_idx"]
        lower_idx = result["lower_trigram_idx"]

        ti_element = TRIGRAM_ELEMENT[ti_idx]
        yong_element = TRIGRAM_ELEMENT[yong_idx]
        relationship = _get_relationship(ti_element, yong_element)

        return {
            "ti": {"name": TRIGRAM_NAMES[ti_idx], "element": ti_element, "nature": TRIGRAM_NATURE[ti_idx]},
            "yong": {"name": TRIGRAM_NAMES[yong_idx], "element": yong_element, "nature": TRIGRAM_NATURE[yong_idx]},
            "upper": {"name": TRIGRAM_NAMES[upper_idx], "element": TRIGRAM_ELEMENT[upper_idx]},
            "lower": {"name": TRIGRAM_NAMES[lower_idx], "element": TRIGRAM_ELEMENT[lower_idx]},
            "changing_line": result["changing_line"],
            "relationship": relationship,
        }

    @staticmethod
    def generate_prompt_context(
        result: Dict[str, Any],
        question: Optional[str] = None,
        divination_type: str = "Giao Dịch"
    ) -> str:
        """Sinh prompt context cho LLM Agent."""
        analysis = MeihuaOracle.analyze(result)
        lines = [
            "【Mai Hoa Dịch Số — Kết Quả Khởi Quẻ】",
            "",
        ]

        if question:
            lines.append(f"- Câu hỏi: {question}")
        lines.append(f"- Loại chiêm bốc: {divination_type}")
        lines.append("- Phương pháp: Khởi quẻ theo thời gian (Tiên Thiên)")
        lines.append("")

        lines.append("## Cấu trúc Quẻ")
        lines.append(f"- Thượng Quái: {analysis['upper']['name']} ({analysis['upper']['element']})")
        lines.append(f"- Hạ Quái: {analysis['lower']['name']} ({analysis['lower']['element']})")
        cl = analysis["changing_line"]
        lines.append(f"- Hào Động: Hào {cl} ({'Hạ Quái' if cl <= 3 else 'Thượng Quái'})")
        lines.append("")

        lines.append("## Thể - Dụng")
        ti = analysis["ti"]
        yong = analysis["yong"]
        lines.append(f"- Thể (Bản thân): {ti['name']} — Ngũ Hành: {ti['element']} — Vạn Vật: {ti['nature']}")
        lines.append(f"- Dụng (Sự việc): {yong['name']} — Ngũ Hành: {yong['element']} — Vạn Vật: {yong['nature']}")
        lines.append("")

        rel = analysis["relationship"]
        lines.append("## Sinh Khắc")
        lines.append(f"- Quan hệ: **{rel['type']}** ({ti['element']} ↔ {yong['element']})")
        lines.append(f"- Ý nghĩa: {rel['meaning']}")
        lines.append(f"- Điểm cát hung: {rel['score']}/100")

        # Inject KB context theo loại chiêm bốc
        kb = DIVINATION_KB.get(divination_type)
        if kb:
            lines.append("")
            lines.append(f"## Hướng dẫn luận giải chuyên đề: {divination_type}")
            lines.append(f"- Thể đại diện: {kb['ti_meaning']}")
            lines.append(f"- Dụng đại diện: {kb['yong_meaning']}")
            lines.append(f"- Nguyên tắc: {kb['principle']}")
            if kb.get("special"):
                lines.append(f"- Lưu ý đặc biệt: {kb['special']}")

        return "\n".join(lines)
