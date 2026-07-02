import time
import logging
import asyncio

logger = logging.getLogger(__name__)

class CircuitBreaker:
    def __init__(self, max_failures: int = 5, reset_timeout: int = 60, call_timeout: float = 30.0):
        self.max_failures = max_failures
        self.reset_timeout = reset_timeout
        self.call_timeout = call_timeout
        
        self.failures = 0
        self.last_failure_time = 0
        self.state = "CLOSED" # Trạng thái: CLOSED (Bình thường), OPEN (Chặn), HALF_OPEN (Thử nghiệm)
        
    async def call(self, func, *args, **kwargs):
        """
        Thực thi hàm qua Circuit Breaker và Timeout Wrapper (US-014).
        """
        if self.state == "OPEN":
            if time.time() - self.last_failure_time > self.reset_timeout:
                self.state = "HALF_OPEN"
                logger.info("Circuit Breaker chuyển sang HALF_OPEN")
            else:
                raise Exception("Circuit is OPEN")
                
        try:
            # Wrap call với timeout
            result = await asyncio.wait_for(func(*args, **kwargs), timeout=self.call_timeout)
            
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failures = 0
                logger.info("Circuit Breaker chuyển sang CLOSED (Phục hồi thành công)")
                
            return result
            
        except (Exception, asyncio.TimeoutError) as e:
            self.failures += 1
            self.last_failure_time = time.time()
            if self.failures >= self.max_failures:
                self.state = "OPEN"
                logger.error(f"Circuit Breaker MỞ! Vượt quá {self.max_failures} lỗi.")
            raise e

# Global instance bảo vệ các cuộc gọi sang Host App
host_app_breaker = CircuitBreaker(max_failures=5, reset_timeout=60, call_timeout=25.0)
