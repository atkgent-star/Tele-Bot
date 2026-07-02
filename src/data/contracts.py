import json
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, ValidationError, Field

logger = logging.getLogger(__name__)

# --- Pydantic Data Contracts ---

class Epic0ValidationReportSchema(BaseModel):
    """Data Contract cho Epic 0 Validation Report"""
    # Không thể thiếu các trường bắt buộc
    schema_version: str = Field(default="v2.1_strict")
    target_stream: str
    verdict: str
    metrics: Dict[str, Any]
    
class PredictionResultSchema(BaseModel):
    """Data Contract cho kết quả dự đoán của Model trước khi vào DB/Queue"""
    stream_name: str
    predicted_numbers: list[str]
    confidence_scores: Dict[str, float]
    model_version: Optional[str] = None


class DataContractValidator:
    """
    Cổng kiểm soát chất lượng dữ liệu.
    Bắt buộc dữ liệu phải khớp Pydantic schema trước khi cho phép ghi đè/commit.
    """
    
    @staticmethod
    def validate_and_write_json(file_path: str, data: dict, schema_class) -> bool:
        """
        Validate data theo schema. Nếu đúng thì lưu JSON, nếu sai thì Alert và Drop (trả về False).
        """
        try:
            # Validate qua Pydantic
            validated_data = schema_class(**data)
            
            # Ghi file nếu hợp lệ
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(validated_data.model_dump(), f, ensure_ascii=False, indent=4)
                
            logger.info(f"✅ Data Contract Passed: {file_path}")
            return True
            
        except ValidationError as e:
            # Drop record + Gửi Alert (giả lập Telegram)
            logger.error(f"❌ Data Contract Violation in {file_path}! Bỏ qua ghi file.")
            logger.error(f"Lỗi Pydantic: {e.errors()}")
            
            from src.telegram_bot.notifier import TelegramNotifier
            notifier = TelegramNotifier()
            notifier.send_message(
                f"🚨 **DATA CONTRACT VIOLATION** 🚨\nFile: `{file_path}`\nReason: Malformed schema detected. Record dropped to protect DB."
            )
            return False
        except Exception as e:
            logger.error(f"Lỗi IO khi ghi file {file_path}: {e}")
            return False

