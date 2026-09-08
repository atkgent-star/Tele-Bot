import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

class InteractionFeatureGenerator:
    """
    Trình tạo đặc trưng tương tác (Interaction Features).
    Nhân các cặp đặc trưng với nhau để tìm kiếm các quy luật phi tuyến tính (Conditional patterns).
    """
    
    def __init__(self, mi_threshold: float = 0.05):
        self.mi_threshold = mi_threshold
        # Giả lập kết quả MI Screening từ Epic 0.
        # Trong hệ thống thật, dict này sẽ được load từ epic0_validation_report.json
        self.approved_interactions = {
            "gan_freq7": 0.08,
            "bazi_tail": 0.06,
            "m1_hot_cold_label_m1_combo_2_hits": 0.055
        }
        
    def generate_interactions(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Tạo tương tác giữa các cột và trả về DataFrame mới đã được gắn thêm cột.
        AC3: Append vào matrix.
        AC4: Không bùng nổ chiều (kiểm soát số lượng).
        """
        if df.empty:
            return df
            
        original_cols = len(df.columns)
        new_cols = {}
        
        # Ví dụ 1: gan x freq_7 (Nếu tồn tại trong DataFrame)
        # Vì đây là ví dụ, ta sẽ rà soát các cột có chứa từ khóa
        # Thực tế sẽ dùng cột chính xác
        
        for interaction, mi_score in self.approved_interactions.items():
            if mi_score > self.mi_threshold:
                # Phân tích cú pháp đơn giản cho ví dụ (có thể phức tạp hơn tùy tên feature)
                if interaction == "gan_freq7" and "gan" in df.columns and "freq_7" in df.columns:
                    # Ép kiểu float trước khi nhân để tránh lỗi
                    new_cols["gan_x_freq7"] = df["gan"].astype(float) * df["freq_7"].astype(float)
                    
                elif interaction == "bazi_tail" and "bazi_energy" in df.columns and "tail_group" in df.columns:
                    new_cols["bazi_x_tail"] = df["bazi_energy"].astype(float) * df["tail_group"].astype(float)
        
        # Nếu có sinh ra cột mới, ghép vào DataFrame
        if new_cols:
            df_new = pd.DataFrame(new_cols, index=df.index)
            # AC4: Đảm bảo số lượng cột không tăng gấp đôi
            if len(df_new.columns) > original_cols:
                logger.warning(f"Bùng nổ chiều dữ liệu! Rút gọn số features interaction.")
                # Cắt bớt nếu cần thiết (giữ top N)
                df_new = df_new.iloc[:, :original_cols]
                
            df = pd.concat([df, df_new], axis=1)
            logger.info(f"✨ InteractionFeatureGenerator: Thêm {len(df_new.columns)} feature tương tác.")
        else:
            logger.info("ℹ️ InteractionFeatureGenerator: Không có tổ hợp interaction nào thỏa mãn dữ liệu hiện tại.")
            
        return df

