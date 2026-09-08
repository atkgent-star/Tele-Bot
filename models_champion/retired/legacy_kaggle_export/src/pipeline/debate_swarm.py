import logging
import re
from typing import Dict, Any
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

# --- Pydantic Data Contracts ---

class DebateResultSchema(BaseModel):
    """
    Schema Validate Output của Judge Agent.
    Bảo vệ hệ thống khỏi Hallucination của LLM.
    """
    original_probas: Dict[str, float] = Field(..., description="Xác suất gốc không được thay đổi")
    divergence_score: float = Field(..., description="Độ lệch phân kỳ đầu vào")
    xai_explanation: str = Field(..., description="Đoạn giải thích XAI bằng tiếng Việt")
    is_hallucinated: bool = Field(default=False)


class JudgeAgent:
    """
    Hội đồng Biện luận (Debate Swarm).
    Sử dụng LLM để giải thích các tín hiệu định lượng khi có sự bất đồng.
    """
    
    def __init__(self):
        # Mock LLM Client (Thực tế sẽ gọi LangChain / OpenAI / Gemini)
        pass
        
    def debate_signals(self, probas: Dict[str, float], features: Dict[str, float], divergence: float) -> DebateResultSchema:
        """
        Gửi tín hiệu cho LLM để Debate và lấy XAI.
        Nếu Divergence < 0.3, có thể chỉ cần sinh báo cáo cơ bản.
        """
        # Giả lập phản hồi từ LLM
        if divergence > 0.3:
            explanation = (
                f"Sự bất đồng cao giữa M1 và M2. M1 thiên về {max(probas, key=probas.get)} do "
                f"Feature GAN_A đạt ngưỡng {features.get('gan_a', 0)}. Trong khi đó, M2 cảnh báo "
                f"rủi ro do Freq_7 chỉ đạt {features.get('freq_7', 0)}."
            )
        else:
            explanation = "Các mô hình đồng thuận cao. Tín hiệu ổn định."
            
        # Parse output và Validate qua Pydantic
        try:
            result = DebateResultSchema(
                original_probas=probas,
                divergence_score=divergence,
                xai_explanation=explanation
            )
            
            # Kiểm tra Grounding Rate, whitelist các số dự đoán (probas.keys())
            if not self._check_grounding(result.xai_explanation, features, list(probas.keys())):
                logger.error("❌ XAI Grounding Check Failed: Giải thích chứa thông tin bịa đặt!")
                result.is_hallucinated = True
                result.xai_explanation = "Hệ thống phát hiện AI Hallucination. Báo cáo giải thích bị từ chối."
                
            return result
        except ValidationError as e:
            logger.error(f"❌ XAI Pydantic Validation Failed: {e}")
            # Fallback
            return DebateResultSchema(
                original_probas=probas, 
                divergence_score=divergence, 
                xai_explanation="Lỗi hệ thống khi sinh báo cáo XAI.",
                is_hallucinated=True
            )

    def _check_grounding(self, explanation: str, actual_features: Dict[str, float], whitelisted_numbers: list[str] = None) -> bool:
        """
        Đo Grounding Rate:
        Trích xuất tất cả các con số trong text. Nếu con số đó KHÔNG nằm trong
        tập hợp các giá trị Feature thực tế (hoặc danh sách whitelist), đánh dấu là Bịa Đặt (Hallucinated).
        """
        if whitelisted_numbers is None:
            whitelisted_numbers = []
            
        # Parse whitelisted strings to float for comparison
        whitelisted_floats = []
        for w in whitelisted_numbers:
            try:
                whitelisted_floats.append(float(w))
            except ValueError:
                pass
                
        # Tìm tất cả các số (int/float) đứng độc lập trong chuỗi giải thích
        numbers_in_text = re.findall(r"(?<![a-zA-Z_])[-+]?\d*\.?\d+(?![a-zA-Z_])", explanation)
        numbers_in_text = [float(num) for num in numbers_in_text]
        
        # Nếu không có số nào thì mặc định Pass Grounding
        if not numbers_in_text:
            return True
            
        valid_values = set(float(v) for v in actual_features.values())
        
        for num in numbers_in_text:
            # Bỏ qua nếu số nằm trong whitelist (sai số < 1e-5)
            if any(abs(num - w) < 1e-5 for w in whitelisted_floats):
                continue
                
            # Cho phép sai số khi float so sánh
            is_valid = any(abs(num - val) < 1e-5 for val in valid_values)
            if not is_valid:
                # Phát hiện số lạ! Bịa đặt!
                logger.warning(f"Hallucination Detected: Con số '{num}' không có trong dataset thực tế!")
                return False
                
        return True
