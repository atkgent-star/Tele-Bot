import re
from typing import Optional, Dict, Any, Tuple

# Supported standard stream types
KNOWN_STREAM_TYPES = {"match2", "top2", "top3", "match3", "combo2", "combo3"}

def extract_stream_key(name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
    """
    Chuẩn hóa và bóc tách stream key (SSoT) từ tên mô hình hoặc metadata.
    Hỗ trợ đa module m1-mN (m4_top2, m1_combo3,...), allocator, consensus.
    Tuyệt đối không fallback ngầm về m1_top2 khi gặp stream lạ.
    """
    # 1. Metadata-First: Kiểm tra threshold_meta hoặc stream field
    if metadata and isinstance(metadata, dict):
        tm_stream = metadata.get("stream") or metadata.get("stream_key") or metadata.get("stream_type")
        if tm_stream and isinstance(tm_stream, str):
            s_clean = tm_stream.strip().lower()
            if s_clean in ["a_allocator", "allocator"]:
                return "a_allocator"
            if s_clean in ["m8_consensus", "consensus"]:
                return "m8_consensus"
            # Format mX_streamType
            m = re.match(r'^(m\d+)_([a-z0-9]+)$', s_clean)
            if m:
                return f"{m.group(1)}_{m.group(2)}"
            if s_clean in KNOWN_STREAM_TYPES:
                # Nếu chỉ có stream type trong metadata, tiếp tục parse module từ tên
                pass

    if not name or not isinstance(name, str):
        return "unknown"

    n = name.strip().lower()

    # 2. Xử lý Specialized Systems: Allocator & Consensus
    if "allocator" in n:
        return "a_allocator"
    if "consensus" in n:
        return "m8_consensus"

    # 3. Regex Module Stream: Khớp mẫu m{digits}_{streamType} (ví dụ: m1_match2, m4_top2, m3_combo3)
    # Hỗ trợ cả tên file có prefix region: MB_m4_top2_win_... hoặc text đơn thuần m4_top2
    regex_pattern = r'(?:^|[^a-z0-9])(m\d+)_([a-z0-9]+)'
    matches = re.findall(regex_pattern, n)
    if matches:
        for mod, st in matches:
            if st in KNOWN_STREAM_TYPES:
                return f"{mod}_{st}"
        # Nếu st chưa trong known set nhưng có dạng stream hợp lệ, vẫn chấp nhận module_stream
        return f"{matches[0][0]}_{matches[0][1]}"

    # 4. Legacy Pattern Search: Tìm module m1..mN và stream type
    # Tìm module
    mod_match = re.search(r'(?:^|[^a-z0-9])(m\d+)(?:[^a-z0-9]|$)', n)
    detected_mod = mod_match.group(1) if mod_match else None

    # Tìm stream type
    detected_st = None
    for st in ["combo3", "combo2", "match3", "match2", "top3", "top2"]:
        if st in n:
            detected_st = st
            break
        elif st == "combo2" and "cb2" in n:
            detected_st = "combo2"
            break
        elif st == "combo3" and "cb3" in n:
            detected_st = "combo3"
            break

    if detected_st:
        # Nếu có module và stream type
        if detected_mod:
            return f"{detected_mod}_{detected_st}"
        return detected_st

    # 5. Nếu không khớp bất kỳ pattern nào, trả về unknown
    return "unknown"


def split_module_and_stream(stream_key: str) -> Tuple[str, str]:
    """
    Tách stream_key thành (module, stream) để gọi ModelRegistry hoặc Inference.
    Ví dụ: 'm4_top2' -> ('m4', 'top2'), 'a_allocator' -> ('a', 'allocator').
    """
    if not stream_key:
        return "unknown", "unknown"
    parts = stream_key.split("_", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return stream_key, stream_key


def is_combo_stream(stream_key: str) -> bool:
    """Kiểm tra stream có phải là Combo hay không."""
    if not stream_key:
        return False
    sk = stream_key.lower()
    return "combo" in sk or "cb" in sk


def is_3d_stream(stream_key: str) -> bool:
    """Kiểm tra stream dự đoán 3 chữ số (top3, match3)."""
    if not stream_key:
        return False
    sk = stream_key.lower()
    return any(k in sk for k in ["top3", "match3", "center_top3", "center_match3"])
