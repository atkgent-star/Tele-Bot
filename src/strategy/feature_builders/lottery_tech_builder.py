import pandas as pd

class LotteryTechBuilder:
    @staticmethod
    def get_shadow_pos(num_str: str) -> str:
        """Positive Shadow (shadow dương)"""
        mapping = {'0': '5', '1': '6', '2': '7', '3': '8', '4': '9',
                   '5': '0', '6': '1', '7': '2', '8': '3', '9': '4'}
        if not num_str or len(num_str) != 2: return "99"
        return mapping[num_str[0]] + mapping[num_str[1]]

    @staticmethod
    def get_shadow_neg(num_str: str) -> str:
        """Negative Shadow (shadow âm)"""
        mapping = {'1': '4', '4': '1', '2': '9', '9': '2', '3': '6', 
                   '6': '3', '5': '8', '8': '5', '0': '7', '7': '0'}
        if not num_str or len(num_str) != 2: return "99"
        return mapping[num_str[0]] + mapping[num_str[1]]

    @staticmethod
    def get_sub_100(num_str: str) -> str:
        """Subtract 100 (Số bù) = 100 - X"""
        try:
            val = 100 - int(num_str)
            if val == 100: val = 0 # Bù của 00 là 00
            return f"{val:02d}"
        except:
            return "99"

    @staticmethod
    def build_trending_matrix(all_prizes_series: pd.Series, window: int = 3) -> pd.DataFrame:
        """Tách từng giải thành chuỗi số đơn và tính tần suất xuất hiện với Polars acceleration (Sprint 50)."""
        df_counts = pd.DataFrame(index=all_prizes_series.index)
        
        for digit in range(10):
            digit_str = str(digit)
            df_counts[f'dau_{digit}'] = all_prizes_series.apply(
                lambda prizes: sum(1 for p in prizes if len(p) >= 2 and p[-2] == digit_str) if isinstance(prizes, list) else 0
            )
            df_counts[f'duoi_{digit}'] = all_prizes_series.apply(
                lambda prizes: sum(1 for p in prizes if len(p) >= 2 and p[-1] == digit_str) if isinstance(prizes, list) else 0
            )
            
        try:
            import polars as pl
            # Vectorized Polars rolling expressions
            pl_counts = pl.from_pandas(df_counts)
            exprs = []
            for digit in range(10):
                exprs.append(pl.col(f'dau_{digit}').shift(1).rolling_mean(window_size=window).fill_null(0.0).alias(f'dau_{digit}_trend'))
                exprs.append(pl.col(f'duoi_{digit}').shift(1).rolling_mean(window_size=window).fill_null(0.0).alias(f'duoi_{digit}_trend'))
            trending_pl = pl_counts.select(exprs)
            trending = trending_pl.to_pandas()
            trending.index = all_prizes_series.index
        except Exception:
            trending = pd.DataFrame(index=all_prizes_series.index)
            for digit in range(10):
                trending[f'dau_{digit}_trend'] = df_counts[f'dau_{digit}'].shift(1).rolling(window).mean()
                trending[f'duoi_{digit}_trend'] = df_counts[f'duoi_{digit}'].shift(1).rolling(window).mean()
            trending = trending.fillna(0.0)
            
        return trending

    @staticmethod
    def safe_bleed_over_inject(draw_mn: dict, draw_mt: dict, is_inference: bool) -> dict:
        """Bleed-over Injection: Đưa tín hiệu nóng/lạnh của MN, MT vào MB."""
        bleed_features = {}
        for digit in range(10):
            digit_str = str(digit)
            mn_dau = sum(1 for p in draw_mn.values() for x in p if len(x) >= 2 and x[-2] == digit_str) if draw_mn else 0
            mn_duoi = sum(1 for p in draw_mn.values() for x in p if len(x) >= 2 and x[-1] == digit_str) if draw_mn else 0
            mt_dau = sum(1 for p in draw_mt.values() for x in p if len(x) >= 2 and x[-2] == digit_str) if draw_mt else 0
            mt_duoi = sum(1 for p in draw_mt.values() for x in p if len(x) >= 2 and x[-1] == digit_str) if draw_mt else 0
            
            bleed_features[f'mn_dau_{digit}'] = float(mn_dau)
            bleed_features[f'mn_duoi_{digit}'] = float(mn_duoi)
            bleed_features[f'mt_dau_{digit}'] = float(mt_dau)
            bleed_features[f'mt_duoi_{digit}'] = float(mt_duoi)
            
        return bleed_features
