import json

class MacroBuilder:
    @staticmethod
    def extract_event_features(event_caches) -> dict:
        """Trích xuất dữ liệu sự kiện (Vĩ mô / Tin tức) từ DB."""
        event_dict = {}
        for cache in event_caches:
            try:
                event_dict[cache.date] = json.loads(cache.extracted_numbers) if cache.extracted_numbers else {}
            except:
                event_dict[cache.date] = {}
        return event_dict
