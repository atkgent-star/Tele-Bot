import numpy as np
import pandas as pd

M1_CAUSAL_EXTRA_FEATURES = (
    "mk_p_given_db",
    "mk_p_given_g1",
    "is_rev_t1_db",
    "is_rev_t1_any",
    "multihit_rate_30d",
    "multihit_rate_90d",
    "t1_hit_count",
)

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

    @staticmethod
    def build_bleed_over_index(draw_mn: dict, draw_mt: dict) -> dict:
        """Precompute per-day MN/MT exact & digit counts for O(1) per-number mapping (Sprint 59 T-59-D3).
        (Tiền tính tần suất đầu/đuôi/chính xác MN & MT trong ngày để ánh xạ O(1) cho từng số 00..99.)
        """
        mn_dau = [0] * 10
        mn_duoi = [0] * 10
        mn_exact = {}
        if draw_mn:
            for p_list in draw_mn.values():
                if not isinstance(p_list, list):
                    continue
                for x in p_list:
                    s = str(x).strip()
                    if len(s) >= 2 and s[-2:].isdigit():
                        l2 = s[-2:]
                        mn_dau[int(l2[0])] += 1
                        mn_duoi[int(l2[1])] += 1
                        mn_exact[l2] = mn_exact.get(l2, 0) + 1

        mt_dau = [0] * 10
        mt_duoi = [0] * 10
        mt_exact = {}
        if draw_mt:
            for p_list in draw_mt.values():
                if not isinstance(p_list, list):
                    continue
                for x in p_list:
                    s = str(x).strip()
                    if len(s) >= 2 and s[-2:].isdigit():
                        l2 = s[-2:]
                        mt_dau[int(l2[0])] += 1
                        mt_duoi[int(l2[1])] += 1
                        mt_exact[l2] = mt_exact.get(l2, 0) + 1

        return {
            "mn_dau": mn_dau,
            "mn_duoi": mn_duoi,
            "mn_exact": mn_exact,
            "mt_dau": mt_dau,
            "mt_duoi": mt_duoi,
            "mt_exact": mt_exact,
        }

    @staticmethod
    def build_causal_markov_and_multihit_features(
        draws_ordered,
        alpha: float = 20.0,
        prior: float = 0.27,
    ) -> dict:
        """Build 7 strictly causal T-1 Markov transition, reverse-pair, and multi-hit features per date.
        (Tính 7 đặc trưng Markov chuyển tiếp T-1, số đảo T-1 và tần suất đa nháy 30d/90d;
        truy vấn TRƯỚC khi cập nhật bảng bằng kết quả ngày T để đảm bảo 0% rò rỉ và parity Train-Inference.)
        """
        trans_db_hits = np.zeros((100, 100), dtype=np.float64)
        trans_db_n = np.zeros(100, dtype=np.float64)
        trans_g1_hits = np.zeros((100, 100), dtype=np.float64)
        trans_g1_n = np.zeros(100, dtype=np.float64)

        items = list(draws_ordered or [])
        hit_hist = np.zeros((len(items), 100), dtype=np.float32)
        parsed_days = []

        for item in items:
            if isinstance(item, tuple) and len(item) >= 2:
                d_str, payload = str(item[0]), item[1]
            elif isinstance(item, dict):
                d_str = str(item.get("date", ""))
                payload = item.get("prizes", item.get("all_prizes", item))
            else:
                continue

            vec = np.zeros(100, dtype=np.int32)
            db_num = -1
            g1_num = -1

            if isinstance(payload, dict):
                sp_raw = str(payload.get("special_prize") or "").strip()
                if len(sp_raw) >= 2 and sp_raw[-2:].isdigit():
                    db_num = int(sp_raw[-2:])
                g1_raw = str(payload.get("first_prize") or "").strip()
                if len(g1_raw) >= 2 and g1_raw[-2:].isdigit():
                    g1_num = int(g1_raw[-2:])

                rank_src = payload.get("prizes") if isinstance(payload.get("prizes"), dict) else payload
                for rk, p_list in rank_src.items():
                    if not isinstance(p_list, (list, tuple)):
                        continue
                    rk_l = str(rk).strip().lower()
                    is_db = ("đặc" in rk_l) or ("đb" in rk_l) or (rk_l == "db")
                    is_g1 = rk_l in ("g1", "giải nhất", "giai nhat", "first")
                    for p in p_list:
                        s = str(p).strip()
                        if len(s) >= 2 and s[-2:].isdigit():
                            n_val = int(s[-2:])
                            vec[n_val] += 1
                            if is_db and db_num < 0:
                                db_num = n_val
                            elif is_g1 and g1_num < 0:
                                g1_num = n_val
            elif isinstance(payload, (list, tuple)):
                for p in payload:
                    s = str(p).strip()
                    if len(s) >= 2 and s[-2:].isdigit():
                        vec[int(s[-2:])] += 1

            parsed_days.append((d_str, vec, db_num, g1_num))

        out_map = {}
        alpha_f = float(alpha)
        prior_f = float(prior)
        for idx, (d_str, vec, db_num, g1_num) in enumerate(parsed_days):
            hit_hist[idx] = vec
            if idx == 0:
                out_map[d_str] = {
                    "mk_p_given_db": np.full(100, prior_f, dtype=np.float32),
                    "mk_p_given_g1": np.full(100, prior_f, dtype=np.float32),
                    "is_rev_t1_db": np.zeros(100, dtype=np.float32),
                    "is_rev_t1_any": np.zeros(100, dtype=np.float32),
                    "multihit_rate_30d": np.zeros(100, dtype=np.float32),
                    "multihit_rate_90d": np.zeros(100, dtype=np.float32),
                    "t1_hit_count": np.zeros(100, dtype=np.float32),
                }
            else:
                _, prev_vec, prev_db, prev_g1 = parsed_days[idx - 1]
                if 0 <= prev_db < 100:
                    p_db = (trans_db_hits[prev_db] + alpha_f * prior_f) / (trans_db_n[prev_db] + alpha_f)
                    rev_db = (prev_db % 10) * 10 + (prev_db // 10)
                    is_rev_db = np.zeros(100, dtype=np.float32)
                    is_rev_db[rev_db] = 1.0
                else:
                    p_db = np.full(100, prior_f, dtype=np.float32)
                    is_rev_db = np.zeros(100, dtype=np.float32)

                if 0 <= prev_g1 < 100:
                    p_g1 = (trans_g1_hits[prev_g1] + alpha_f * prior_f) / (trans_g1_n[prev_g1] + alpha_f)
                else:
                    p_g1 = np.full(100, prior_f, dtype=np.float32)

                is_rev_any = np.zeros(100, dtype=np.float32)
                for n_i in np.flatnonzero(prev_vec > 0):
                    rev_n = (int(n_i) % 10) * 10 + (int(n_i) // 10)
                    is_rev_any[rev_n] = float(prev_vec[n_i])

                s30 = hit_hist[max(0, idx - 30):idx]
                s90 = hit_hist[max(0, idx - 90):idx]
                mh30 = (s30 >= 2).mean(axis=0).astype(np.float32) if len(s30) > 0 else np.zeros(100, dtype=np.float32)
                mh90 = (s90 >= 2).mean(axis=0).astype(np.float32) if len(s90) > 0 else np.zeros(100, dtype=np.float32)

                out_map[d_str] = {
                    "mk_p_given_db": p_db.astype(np.float32),
                    "mk_p_given_g1": p_g1.astype(np.float32),
                    "is_rev_t1_db": is_rev_db,
                    "is_rev_t1_any": is_rev_any,
                    "multihit_rate_30d": mh30,
                    "multihit_rate_90d": mh90,
                    "t1_hit_count": prev_vec.astype(np.float32),
                }

                # Strictly causal post-query update (only when Day T has actual draw results)
                if int(vec.sum()) > 0:
                    vec_f = vec.astype(np.float64)
                    if 0 <= prev_db < 100:
                        trans_db_hits[prev_db] += vec_f
                        trans_db_n[prev_db] += 1.0
                    if 0 <= prev_g1 < 100:
                        trans_g1_hits[prev_g1] += vec_f
                        trans_g1_n[prev_g1] += 1.0

        return out_map
