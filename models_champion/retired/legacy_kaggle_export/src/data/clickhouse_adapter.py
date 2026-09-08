import logging
import pandas as pd
from datetime import date as Date
from clickhouse_driver import Client
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Cache Key Parser
# ---------------------------------------------------------------------------

def _extract_stream_date_from_key(cache_key: str) -> tuple[str | None, str | None]:
    """
    Placeholder: Trong production, cache_key là MD5 hash — không parse được ngược.
    Trả về (None, None) để adapter dùng thuộc tính stream_name/target_date
    được thiết lập qua constructor.
    """
    return None, None


class ClickHouseAdapter:
    """
    Adapter cho ClickHouse với interface tương thích FeatureCacheManager.
    Truy vấn dữ liệu được lọc theo stream_name và target_date.
    
    [GAP-N1 FIXED] Thêm WHERE clause dựa vào stream_name và target_date
    thay vì SELECT * toàn bộ bảng.
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 9000,
        user: str = "default",
        password: str = "",
        database: str = "default",
        stream_name: Optional[str] = None,
        target_date: Optional[Date] = None,
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.stream_name = stream_name
        self.target_date = target_date
        self._client: Optional[Client] = None

    def _is_port_open(self, host: str, port: int, timeout: float = 0.5) -> bool:
        """Fast-fail check để tránh stack trace dài dòng từ clickhouse_driver khi CH chưa bật."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            try:
                s.connect((host, port))
                return True
            except (socket.timeout, ConnectionRefusedError, OSError):
                return False

    def _get_client(self) -> Client:
        """Lazy-init client với timeout theo NFR-R01."""
        if not self._is_port_open(self.host, self.port):
            raise ConnectionError(f"ClickHouse không chạy trên {self.host}:{self.port}")
            
        if self._client is None:
            self._client = Client(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                connect_timeout=3,      # Timeout 3 giây — NFR-R01
                send_receive_timeout=3,
            )
        return self._client

    def get_cache(self, cache_key: str) -> Optional[pd.DataFrame]:
        """
        Lấy dữ liệu từ ClickHouse.
        Sử dụng stream_name và target_date (được đặt qua constructor)
        để tạo WHERE clause chính xác theo từng stream và ngày.
        """
        try:
            client = self._get_client()
            logger.info(
                f"[CLICKHOUSE] Fetching stream={self.stream_name} date={self.target_date}..."
            )

            # [GAP-N1 FIXED] WHERE clause dựa vào stream và ngày cụ thể
            if self.stream_name and self.target_date:
                date_str = self.target_date.strftime("%Y-%m-%d")
                df = client.query_dataframe(
                    "SELECT * FROM feature_matrix "
                    "WHERE stream = %(stream)s AND date = %(date)s",
                    {"stream": self.stream_name, "date": date_str},
                )
            else:
                # Fallback không có filter — không nên dùng trong production
                logger.warning(
                    "[CLICKHOUSE] Không có stream_name/target_date — query toàn bộ bảng (UNSAFE)."
                )
                df = client.query_dataframe("SELECT * FROM feature_matrix")

            if df is None or df.empty:
                return None
            return df

        except Exception as e:
            logger.warning(f"[CLICKHOUSE] Timeout hoặc lỗi kết nối: {e}")
            return None
