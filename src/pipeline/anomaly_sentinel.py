import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

class AnomalySentinel:
    """
    Lính gác hệ thống (Sentinel).
    Chạy ngay sau khi lấy dữ liệu để phát hiện sự thay đổi cấu trúc của Match (Regime Shift/Rule Changes).
    Tránh trường hợp mô hình Champion bị đầu độc bởi dữ liệu đã thay đổi phân phối.
    """
    
    def __init__(self, baseline_cols_count: int = 70):
        # Số cột baseline kỳ vọng. Thực tế sẽ load từ metadata của Champion.
        self.baseline_cols_count = baseline_cols_count
        
    def detect_anomalies(self, df: pd.DataFrame) -> bool:
        """
        Quét DataFrame. Trả về True nếu phát hiện bất thường (Anomaly).
        AC2: (a) Đổi cột, (b) NaN > 20%, (c) Phân phối giá trị.
        """
        if df.empty:
            logger.warning("Sentinel: DataFrame rỗng!")
            self._alert_telegram("Dataframe rỗng, có thể lỗi kết nối API.")
            return True
            
        # (a) Kiểm tra số lượng cột thay đổi đột biến
        # Cho phép sai số nhỏ (e.g. sinh thêm feature) nhưng nếu rớt cột thì báo động.
        current_cols = len(df.columns)
        if current_cols < self.baseline_cols_count * 0.8 or current_cols > self.baseline_cols_count * 1.5:
            logger.error(f"Sentinel: Số lượng Feature thay đổi bất thường (Baseline: {self.baseline_cols_count}, Current: {current_cols})")
            self._alert_telegram(f"Số lượng Feature thay đổi đột biến: {current_cols} cột.")
            return True
            
        # (b) Kiểm tra tỷ lệ NaN
        total_cells = df.size
        nan_cells = df.isna().sum().sum()
        nan_ratio = nan_cells / total_cells if total_cells > 0 else 1.0
        
        if nan_ratio > 0.20:
            logger.error(f"Sentinel: Dữ liệu chứa quá nhiều NaN ({nan_ratio*100:.2f}%)")
            self._alert_telegram(f"Tỷ lệ NaN vượt mức an toàn: {nan_ratio*100:.2f}%. Dữ liệu có thể bị lỗi/nhà cái đổi format.")
            return True
            
        # (c) Phân phối giá trị lệch 3 Sigma (Chỉ quét cột số)
        # Mô phỏng: ta quét một vài cột trọng yếu (ví dụ 'gan' hoặc 'bazi_energy') nếu có.
        # Ở đây ta sẽ quét tổng quát các cột numeric.
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        if not numeric_cols.empty:
            # Lấy mẫu 1 cột ngẫu nhiên để kiểm tra hoặc mean toàn bộ matrix
            matrix_mean = df[numeric_cols].mean().mean()
            # Nếu matrix mean hoàn toàn chệch ra khỏi 0.0 - 100.0 (phổ bình thường)
            # Thực tế sẽ dùng Z-score so với dữ liệu lịch sử. Do không có lịch sử ở runtime này,
            # Ta dùng Heuristic: Nếu giá trị Max của matrix quá vô lý (e.g > 1e6 cho bài toán Match)
            if df[numeric_cols].max().max() > 1000000:
                logger.error("Sentinel: Outlier khổng lồ được phát hiện (> 1.000.000)")
                self._alert_telegram("Giá trị Outlier phi lý được phát hiện trong Feature Matrix.")
                return True

        logger.info("🛡️ Sentinel: Không phát hiện bất thường. Dữ liệu an toàn.")
        return False
        
    def _alert_telegram(self, message: str):
        """AC3: Gửi cảnh báo Telegram"""
        try:
            from src.telegram_bot.notifier import TelegramNotifier
            notifier = TelegramNotifier()
            notifier.send_message(f"🚨 **SENTINEL ALERT** 🚨\n{message}\nInference Pipeline đã bị ngắt để bảo vệ Model!")
        except Exception as e:
            logger.error(f"Không thể gửi Telegram Alert: {e}")
