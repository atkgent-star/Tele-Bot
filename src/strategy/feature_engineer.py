import os

import json
import numpy as np
import pandas as pd

import logging

import datetime

from src.data.database import (

    SessionLocal,

    RegionalAstroCache,

    DailyDraw,

    DailyDrawMT,

    DailyDrawMN,

    EventFeatureCache,

)

from src.data.feature_cache import read_parquet_fast



from src.strategy.feature_builders.bazi_qimen_builder import BaziQimenBuilder

from src.strategy.feature_builders.lottery_tech_builder import (

    LotteryTechBuilder,
    M1_CAUSAL_EXTRA_FEATURES,

)

from src.strategy.feature_builders.macro_builder import MacroBuilder



logger = logging.getLogger(__name__)





class FeatureEngineer:

    """

    Biến đổi dữ liệu Raw từ DB (Thống kê & Huyền học) thành Feature Matrix (X) và Label (y) cho XGBoost.  # noqa: E501

    Sử dụng Facade Pattern để gọi các Builder.

    """



    @classmethod

    def _smart_downcast(cls, df: pd.DataFrame) -> pd.DataFrame:

        """Downcast an toàn: int64→int8/int16, float64→float32"""

        for col in df.select_dtypes(include="int64").columns:

            col_max = df[col].max()

            col_min = df[col].min()

            if col_min >= -128 and col_max <= 127:

                df[col] = df[col].astype("int8")

            elif col_min >= -32768 and col_max <= 32767:

                df[col] = df[col].astype("int16")

        for col in df.select_dtypes(include="float64").columns:

            df[col] = df[col].astype("float32")

        return df



    @classmethod
    def _attach_causal_m1_extra_if_missing(
        cls,
        df: pd.DataFrame,
        region_code: str = "MB",
    ) -> bool:
        """Lazily attach the 7 causal Markov/multi-hit/reverse M1 features to a cached matrix when missing.
        (Bổ sung 7 cột Markov/Multi-hit/Reverse nhân quả vào cache cũ nếu chưa có, giữ nguyên SCHEMA_VERSION.)
        """
        if df is None or df.empty or "date" not in df.columns or "number" not in df.columns:
            return False
        missing = [c for c in M1_CAUSAL_EXTRA_FEATURES if c not in df.columns]
        if not missing:
            return False

        draw_dict = {}
        db = None
        try:
            db = SessionLocal()
            if region_code == "MB":
                draws = db.query(DailyDraw).all()
            elif region_code == "MT":
                draws = db.query(DailyDrawMT).all()
            elif region_code == "MN":
                draws = db.query(DailyDrawMN).all()
            else:
                draws = db.query(DailyDraw).all()

            for draw in draws:
                d_str = str(draw.date)
                prizes = (
                    draw.get_all_prizes()
                    if hasattr(draw, "get_all_prizes")
                    else (json.loads(draw.all_prizes) if draw.all_prizes else {})
                )
                if d_str not in draw_dict:
                    draw_dict[d_str] = prizes if isinstance(prizes, dict) else {}
                elif isinstance(prizes, dict):
                    for k, v in prizes.items():
                        if k in draw_dict[d_str] and isinstance(v, list):
                            draw_dict[d_str][k].extend(v)
                        else:
                            draw_dict[d_str][k] = v
        except Exception as e:
            logger.warning(f"⚠️ Không thể đọc DB để bổ sung 7 cột M1 causal: {e}")
            draw_dict = {}
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    pass

        if not draw_dict:
            for col in missing:
                default_val = 0.27 if col in ("mk_p_given_db", "mk_p_given_g1") else 0.0
                df[col] = np.full(len(df), default_val, dtype=np.float32)
            return False

        all_dates = sorted(set(draw_dict.keys()) | set(df["date"].astype(str).unique()))
        extra_map = LotteryTechBuilder.build_causal_markov_and_multihit_features(
            [(d, draw_dict.get(d, {})) for d in all_dates]
        )
        d_arr = df["date"].astype(str).values
        n_arr = pd.to_numeric(df["number"], errors="coerce").fillna(0).astype(int).values
        for col in missing:
            default_val = 0.27 if col in ("mk_p_given_db", "mk_p_given_g1") else 0.0
            df[col] = np.array(
                [
                    extra_map[d][col][n] if (d in extra_map and 0 <= n < 100) else default_val
                    for d, n in zip(d_arr, n_arr)
                ],
                dtype=np.float32,
            )
        return True

    @classmethod

    def build_dataset(

        cls,

        start_date: str = None,

        end_date: str = None,

        region_code: str = "MB",

        mode: str = "train",

        use_cache: bool = True,

        skip_m2: bool = False,

        forced_inference_date: str = None,  # BUG FIX DRIFT-2026-09-24: Pin ngày Match mục tiêu từ caller

    ) -> pd.DataFrame:

        """

        Gộp tất cả dữ liệu lại thành 1 DataFrame siêu khổng lồ (365 ngày * 100 số = 36,500 rows)  # noqa: E501

        Chỉ lấy data của một miền cụ thể (Mặc định MB).

        Hỗ trợ filter qua start_date và end_date để tiết kiệm memory.

        """

        if use_cache:

            from src.data.feature_cache import FeatureCacheManager



            cache_mgr = FeatureCacheManager()

            cache_key = cache_mgr.generate_cache_key(

                start_date, end_date, region_code, mode, skip_m2=skip_m2

            )

            cached_df = cache_mgr.get_cache(cache_key)

            if cached_df is not None:

                # Merge 16-D Market Regime Vectors (T-1, Zero Data Leakage - Sprint 49/50)

                regime_cache_path = f"cache/regime_stats_12d_{region_code}.parquet"

                if os.path.exists(regime_cache_path):

                    try:

                        regime_df = pd.read_parquet(regime_cache_path)

                        regime_cols = [c for c in regime_df.columns if c == "date" or c.startswith("regime_dim_")]

                        reg_dim_cols = [c for c in regime_cols if c != "date"]

                        if reg_dim_cols:

                            existing_reg = [c for c in reg_dim_cols if c in cached_df.columns]

                            if existing_reg:

                                cached_df = cached_df.drop(columns=existing_reg)

                            cached_df = cached_df.merge(regime_df[["date"] + reg_dim_cols], on="date", how="left")

                            cached_df[reg_dim_cols] = cached_df[reg_dim_cols].ffill()

                    except Exception as e:

                        logger.warning(f"⚠️ Không thể merge Regime Vector Cache vào Cached DF: {e}")

                if any(c not in cached_df.columns for c in M1_CAUSAL_EXTRA_FEATURES):
                    attached_from_db = cls._attach_causal_m1_extra_if_missing(cached_df, region_code=region_code)
                    if attached_from_db and mode == "train" and start_date is None and end_date is None:
                        try:
                            cache_mgr.save_cache(cache_key, cached_df, start_date, end_date, region_code, mode)
                        except Exception as _save_err:
                            logger.warning(f"⚠️ Không thể cập nhật cache 7 cột M1 causal: {_save_err}")

                return cached_df



        logger.info(

            f"⏳ [CACHE MISS] Đang truy vấn DB và tính toán Feature Matrix ({region_code}, {mode})..."  # noqa: E501

        )

        db = SessionLocal()



        try:

            # 1. Lấy kết quả lottery draw (Label Y) theo Vùng Miền

            if region_code == "MB":

                draws = db.query(DailyDraw).all()

            elif region_code == "MT":

                draws = db.query(DailyDrawMT).all()

            elif region_code == "MN":

                draws = db.query(DailyDrawMN).all()

            else:

                draws = db.query(DailyDraw).all()



            # Gộp các giải của các đài trong cùng 1 ngày (Đặc biệt quan trọng với MT và MN)  # noqa: E501

            draw_dict = {}

            for draw in draws:

                date = draw.date

                prizes = (

                    draw.get_all_prizes()

                    if hasattr(draw, "get_all_prizes")

                    else (

                        json.loads(draw.all_prizes) if draw.all_prizes else {}

                    )

                )

                if date not in draw_dict:

                    draw_dict[date] = prizes

                else:

                    for k, v in prizes.items():

                        if k in draw_dict[date]:

                            draw_dict[date][k].extend(v)

                        else:

                            draw_dict[date][k] = v



            # Lấy trước dữ liệu giải của MT và MN để dùng cho Bleed-over (Chỉ cần thiết khi chạy cho MB)  # noqa: E501

            draw_dict_mt = {}

            draw_dict_mn = {}

            if region_code == "MB":

                mt_draws = db.query(DailyDrawMT).all()

                for draw in mt_draws:

                    prizes = (

                        draw.get_all_prizes()

                        if hasattr(draw, "get_all_prizes")

                        else (

                            json.loads(draw.all_prizes)

                            if draw.all_prizes

                            else {}

                        )

                    )

                    draw_dict_mt[draw.date] = prizes



                mn_draws = db.query(DailyDrawMN).all()

                for draw in mn_draws:

                    prizes = (

                        draw.get_all_prizes()

                        if hasattr(draw, "get_all_prizes")

                        else (

                            json.loads(draw.all_prizes)

                            if draw.all_prizes

                            else {}

                        )

                    )

                    draw_dict_mn[draw.date] = prizes



            # Lấy thư mục data

            data_dir = os.path.abspath(

                os.path.join(os.path.dirname(__file__), "../../docs/data")

            )



            # 2. Lấy dữ liệu Huyền học (Features X) theo Vùng Miền TỪ PARQUET

            astro_path = os.path.join(data_dir, "regional_astro_cache.parquet")

            astro_dict = {}
            qimen_cues_dict = {}
            ziwei_scores_dict = {}

            if os.path.exists(astro_path):

                astro_df = read_parquet_fast(astro_path)

                astro_df = astro_df[astro_df["region"] == region_code]

                for _, row in astro_df.iterrows():

                    bazi = (

                        json.loads(row["bazi_features"])

                        if isinstance(row["bazi_features"], str)

                        and row["bazi_features"]

                        else {}

                    )

                    qimen = (

                        json.loads(row["qimen_features"])

                        if isinstance(row["qimen_features"], str)

                        and row["qimen_features"]

                        else {}

                    )

                    ziwei = (

                        json.loads(row["ziwei_features"])

                        if isinstance(row["ziwei_features"], str)

                        and row["ziwei_features"]

                        else {}

                    )



                    features = {}

                    features.update(

                        BaziQimenBuilder.extract_bazi_features(bazi, date_str=str(row["date"]))

                    )

                    features.update(

                        BaziQimenBuilder.extract_qimen_features(qimen)

                    )

                    # Sprint 59 T-59-D2: Lưu cues Kỳ Môn 9 cung & điểm 14 Chính Tinh Tử Vi (majorStars camelCase)
                    qimen_cues_dict[row["date"]] = BaziQimenBuilder.extract_qimen_palace_cues(qimen)
                    ziwei_scores_dict[row["date"]] = BaziQimenBuilder.extract_ziwei_digit_scores(ziwei)

                    astro_dict[row["date"]] = features



            # Lấy Event News Cache

            event_caches = db.query(EventFeatureCache).all()

            event_dict = MacroBuilder.extract_event_features(event_caches)



            m2_path = os.path.join(data_dir, "table_user_vltk_signals.parquet")

            user_vltk_dict = {}

            all_m2_keys = set()

            if not skip_m2 and os.path.exists(m2_path):

                m2_df = read_parquet_fast(m2_path)

                m2_df = m2_df[m2_df["region"] == region_code]

                for _, row in m2_df.iterrows():

                    date = row["date"]

                    if date not in user_vltk_dict:

                        user_vltk_dict[date] = {}



                    raw = (

                        json.loads(row["signal_list"])

                        if row["signal_list"]

                        else []

                    )

                    sinh_count = 0

                    khac_count = 0



                    if isinstance(raw, dict):

                        signals_str = sorted(raw.keys())

                        for k, v in raw.items():

                            v_str = str(v)

                            if "SinhXuat" in v_str or "SinhNhap" in v_str:

                                sinh_count += 1

                            if "KhacXuat" in v_str or "KhacNhap" in v_str:

                                khac_count += 1

                    else:

                        signals_str = [str(x).zfill(2) for x in raw]



                    engine_name = str(row["engine"])

                    is_time_engine = engine_name.endswith("-Time")

                    key = (

                        f"m2_global_{engine_name}"

                        if is_time_engine

                        else f"m2_{row['user_id_hash']}_{engine_name}"

                    )

                    all_m2_keys.add(key)

                    user_vltk_dict[date][key] = signals_str

                    if not is_time_engine:

                        user_vltk_dict[date][f"{key}_sinh_count"] = sinh_count

                        user_vltk_dict[date][f"{key}_khac_count"] = khac_count

                    user_vltk_dict[date][f"{key}_hit_count"] = row["hit_count"]



            # Module 3: Lấy VLTK Signals (Autoregressive Feedback) TỪ PARQUET

            m3_path = os.path.join(data_dir, "table_vltk_signals.parquet")

            vltk_dict = {}
            vltk_roles_dict = {}  # Sprint 59 T-59-D1: {date: {m3_key: {num_str: sub_role}}}
            vltk_hits_dict = {}   # Sprint 59 T-59-D1: {date: {m3_key: (hit_count, sig_count)}}

            all_m3_keys = set()



            if os.path.exists(m3_path):

                m3_df = read_parquet_fast(m3_path)

                if "region" in m3_df.columns:

                    m3_df = m3_df[m3_df["region"] == region_code]

                for _, row in m3_df.iterrows():

                    date = row["date"]

                    if date not in vltk_dict:

                        vltk_dict[date] = {}
                        vltk_roles_dict[date] = {}
                        vltk_hits_dict[date] = {}



                    raw = (

                        json.loads(row["signal_list"])

                        if row["signal_list"]

                        else []

                    )

                    role_map = {}
                    if isinstance(raw, dict):

                        signals_str = sorted(raw.keys())
                        for _rk, _rv in raw.items():
                            _nk = str(_rk).zfill(2)
                            role_map[_nk] = _rv.get("s", "") if isinstance(_rv, dict) else str(_rv)

                    else:

                        signals_str = [str(x).zfill(2) for x in raw]



                    key = f"m3_{row['engine']}_{row['variant']}"

                    all_m3_keys.add(key)

                    vltk_dict[date][key] = signals_str
                    vltk_roles_dict[date][key] = role_map
                    _hc = int(row["hit_count"]) if ("hit_count" in row and pd.notna(row["hit_count"])) else -1
                    vltk_hits_dict[date][key] = (_hc, max(1, len(signals_str)))



            # Sắp xếp ngày từ cũ đến mới để tính Toán cuốn chiếu (Rolling Window)  # noqa: E501

            sorted_dates = sorted(draw_dict.keys())



            # HỖ TRỢ INFERENCE: Bổ sung các ngày tương lai từ astro_dict (chưa có draw_result)  # noqa: E501

            # BUG FIX: Đoạn mã cũ append toàn bộ 365 ngày tương lai gây OOM và lỗi ngày inference = 2027-07-03.  # noqa: E501

            # Chỉ cần append đúng 1 ngày inference ở logic phía dưới.



            if mode == "inference":

                if forced_inference_date:

                    # BUG FIX DRIFT-2026-09-24: Dùng ngày được pin bởi caller (deterministic)

                    inference_date = forced_inference_date

                    logger.info(f"[DRIFT-FIX] inference_date pin từ caller: {inference_date}")

                else:

                    # Fallback: logic cũ dựa trên datetime.date.today()

                    today_iso = datetime.date.today().isoformat()

                    if today_iso in draw_dict:

                        # Hôm nay đã lottery draw -> Dự báo ngày mai

                        inference_date = (

                            datetime.date.today() + datetime.timedelta(days=1)

                        ).isoformat()

                    else:

                        # Hôm nay chưa lottery draw -> Dự báo hôm nay

                        inference_date = today_iso



                if inference_date not in draw_dict:

                    draw_dict[inference_date] = {}  # Dòng trống không có giải

                if inference_date not in sorted_dates:

                    sorted_dates.append(inference_date)



            # Khởi tạo Trending Matrix với shift(1) chống Temporal Leakage

            all_prizes_dict = {}

            for date_str in sorted_dates:

                prizes = draw_dict.get(date_str, {})

                flat_prizes = []

                for p_list in prizes.values():

                    flat_prizes.extend(p_list)

                all_prizes_dict[date_str] = flat_prizes



            trending_matrix = LotteryTechBuilder.build_trending_matrix(

                pd.Series(all_prizes_dict), window=3

            )

            m1_causal_extra_map = LotteryTechBuilder.build_causal_markov_and_multihit_features(
                [(d, draw_dict.get(d, {})) for d in sorted_dates]
            )



            # 2.5 TÍNH TOÁN DỮ LIỆU THỐNG KÊ (GAN, FREQ) CHO TỪNG NGÀY

            # Bắt buộc phải tính dữ liệu của ngày hôm nay bằng cách nhìn vào N ngày TRƯỚC ĐÓ  # noqa: E501

            stat_features_all_days = {}

            all_numbers = [f"{i:02d}" for i in range(100)]

            history_buffer = []  # Lưu các cặp số đã xổ

            # Initialize with 1 to avoid div zero

            max_gan_tracker = {num: 1 for num in all_numbers}

            prev_de_winner = None
            prev_g1_winner = None  # Sprint 59 T-59-D3: Giải Nhất ngày T-1 cho Cầu G1
            from collections import deque
            last_hit_day_idx = {num: None for num in all_numbers}
            recent_hit_gaps = {num: deque(maxlen=10) for num in all_numbers}



            for day_step_idx, current_date in enumerate(sorted_dates):

                daily_stats = {

                    num: {

                        "gan": 0,

                        "max_gan": 0,

                        "gan_ratio": 0.0,

                        "freq_30": 0,

                        "freq_7": 0,

                        "freq_14": 0,

                        "freq_60": 0,

                        "freq_ratio_7_30": 1.0,

                        "nhip_mean": 4.0,

                        "nhip_std": 2.0,

                        "nhip_zscore": 0.0,

                        "is_g1_bridge": 0,

                        "is_drop": 0,

                        "head_freq_7": 0,

                        "tail_freq_7": 0,

                        "drop_count": 0,

                        "is_shadow_pos_top_2": 0,

                        "is_shadow_neg_top_2": 0,

                        "is_sub_100_top_2": 0,

                        "is_repeat_top_full": 0,

                        "is_repeat_top_head": 0,

                        "is_repeat_top_tail": 0,

                        "is_repeat_top_sum": 0,

                    }

                    for num in all_numbers

                }



                if history_buffer:

                    # Tính GAN (Số ngày chưa nổ)

                    for num in all_numbers:

                        gan_val = 0

                        for past_lo in reversed(history_buffer):

                            if num in past_lo:

                                break

                            gan_val += 1

                        daily_stats[num]["gan"] = gan_val



                        # Cập nhật Kỷ lục Gan (Max Gan)

                        if gan_val > max_gan_tracker[num]:

                            max_gan_tracker[num] = gan_val



                        daily_stats[num]["max_gan"] = max_gan_tracker[num]

                        daily_stats[num]["gan_ratio"] = round(

                            gan_val / max_gan_tracker[num], 3

                        )



                    # Tính Tần suất xuất hiện (Freq) 7, 14, 30, 60 ngày (Sprint 59 T-59-D3 — strictly causal T-1)

                    past_60 = history_buffer[-60:]
                    past_30 = history_buffer[-30:]
                    past_14 = history_buffer[-14:]
                    past_7 = history_buffer[-7:]

                    for past_lo in past_60:
                        for n in past_lo:
                            daily_stats[n]["freq_60"] += 1

                    for past_lo in past_30:

                        for n in past_lo:

                            daily_stats[n]["freq_30"] += 1

                    for past_lo in past_14:
                        for n in past_lo:
                            daily_stats[n]["freq_14"] += 1



                    head_counts = {str(d): 0 for d in range(10)}

                    tail_counts = {str(d): 0 for d in range(10)}



                    for past_lo in past_7:

                        for n in past_lo:

                            daily_stats[n]["freq_7"] += 1

                            head_counts[n[0]] += 1

                            tail_counts[n[1]] += 1



                    for num in all_numbers:

                        daily_stats[num]["head_freq_7"] = head_counts[num[0]]

                        daily_stats[num]["tail_freq_7"] = tail_counts[num[1]]
                        f7_rate = daily_stats[num]["freq_7"] / 7.0
                        f30_rate = daily_stats[num]["freq_30"] / 30.0
                        daily_stats[num]["freq_ratio_7_30"] = round(f7_rate / (f30_rate + 0.05), 4)
                        gaps = recent_hit_gaps[num]
                        if len(gaps) >= 2:
                            g_mean = sum(gaps) / len(gaps)
                            g_var = sum((x - g_mean) ** 2 for x in gaps) / len(gaps)
                            g_std = g_var ** 0.5
                        elif len(gaps) == 1:
                            g_mean = float(gaps[0])
                            g_std = 2.0
                        else:
                            g_mean, g_std = 4.0, 2.0
                        daily_stats[num]["nhip_mean"] = round(g_mean, 3)
                        daily_stats[num]["nhip_std"] = round(g_std, 3)
                        daily_stats[num]["nhip_zscore"] = round((daily_stats[num]["gan"] - g_mean) / (g_std + 1.0), 4)

                    # Sprint 59 T-59-D3: G1 bridge & shadow pos/neg from T-1 (Cầu rơi & cặp đối xứng Giải Nhất T-1)
                    if prev_g1_winner and len(prev_g1_winner) == 2:
                        g1_targets = {
                            prev_g1_winner,
                            prev_g1_winner[::-1],
                            LotteryTechBuilder.get_shadow_pos(prev_g1_winner),
                            LotteryTechBuilder.get_shadow_neg(prev_g1_winner),
                        }
                        for _gt in g1_targets:
                            if _gt in daily_stats:
                                daily_stats[_gt]["is_g1_bridge"] = 1



                    # Drop Check (Hôm qua nổ chưa?)

                    past_1 = history_buffer[-1]

                    for n in past_1:

                        daily_stats[n]["is_drop"] = 1

                        daily_stats[n]["drop_count"] += 1



                    # Calculate 9 Taxonomy Features based on previous Top_2

                    if prev_de_winner:

                        shadow_pos = LotteryTechBuilder.get_shadow_pos(

                            prev_de_winner

                        )

                        shadow_neg = LotteryTechBuilder.get_shadow_neg(

                            prev_de_winner

                        )

                        comp = LotteryTechBuilder.get_sub_100(prev_de_winner)

                        prev_de_tong = str(

                            (int(prev_de_winner[0]) + int(prev_de_winner[1]))

                            % 10

                        )



                        if shadow_pos in daily_stats:

                            daily_stats[shadow_pos]["is_shadow_pos_top_2"] = 1

                        if shadow_neg in daily_stats:

                            daily_stats[shadow_neg]["is_shadow_neg_top_2"] = 1

                        if comp in daily_stats:

                            daily_stats[comp]["is_sub_100_top_2"] = 1



                        if prev_de_winner in daily_stats:

                            daily_stats[prev_de_winner][

                                "is_repeat_top_full"

                            ] = 1



                        for num in all_numbers:

                            if num[0] == prev_de_winner[0]:

                                daily_stats[num]["is_repeat_top_head"] = 1

                            if num[1] == prev_de_winner[1]:

                                daily_stats[num]["is_repeat_top_tail"] = 1



                            num_tong = str((int(num[0]) + int(num[1])) % 10)

                            if num_tong == prev_de_tong:

                                daily_stats[num]["is_repeat_top_sum"] = 1



                stat_features_all_days[current_date] = daily_stats



                # Nạp draw_result ngày hôm nay vào Buffer để dùng cho ngày hôm sau  # noqa: E501

                prizes = draw_dict.get(current_date, {})

                daily_lo = []

                today_de_full = None  # Lưu 5 phân lớp (VD: '12345')
                today_g1_last2 = None



                for prize_name, p_list in prizes.items():

                    pname_low = prize_name.lower()
                    is_special = (

                        "đặc" in pname_low

                        or "đb" in pname_low

                        or "db" in pname_low

                    )
                    is_g1 = (pname_low in ("g1", "giải nhất", "giai nhat", "first"))

                    for p in p_list:

                        if len(p) >= 2:

                            last_2 = p[-2:]

                            daily_lo.append(last_2)

                            if is_special:

                                today_de_full = p  # Lấy toàn bộ 5 số
                            elif is_g1 and today_g1_last2 is None:
                                today_g1_last2 = last_2



                if daily_lo:

                    history_buffer.append(daily_lo)
                    # Cập nhật nhịp (khoảng cách giữa các kỳ về) sau khi chốt ngày hôm nay (dùng cho T+1 trở đi)
                    for _h_num in set(daily_lo):
                        if _h_num in last_hit_day_idx:
                            if last_hit_day_idx[_h_num] is not None:
                                recent_hit_gaps[_h_num].append(day_step_idx - last_hit_day_idx[_h_num])
                            last_hit_day_idx[_h_num] = day_step_idx

                if today_de_full:

                    # prev_de_winner chỉ lưu 2 số cuối để duy trì feature thống kê cũ  # noqa: E501

                    prev_de_winner = today_de_full[-2:]
                if today_g1_last2:
                    prev_g1_winner = today_g1_last2



                # Bổ sung 5 phân lớp vào daily_stats để sử dụng cho VLTK ở Layer ngoài (nếu cần export)  # noqa: E501

                daily_stats["_top_signal_5d"] = (

                    today_de_full if today_de_full else ""

                )



            # 3. Tạo Matrix (Mỗi số từ 00-99 là 1 dòng)

            rows = []

            chunks = []

            CHUNK_SIZE = 50_000

            # FIX B6: Xây bảng tra cứu index một lần, tránh O(n²) sorted_dates.index() trong vòng lặp  # noqa: E501

            # (Build index lookup table once to avoid O(n²) .index() call inside loop)  # noqa: E501

            date_to_idx = {d: i for i, d in enumerate(sorted_dates)}

            for date_str in sorted_dates:

                if start_date and date_str < start_date:

                    continue

                if end_date and date_str > end_date:

                    continue



                prizes = draw_dict.get(date_str, {})



                daily_lo_counts = {f"{i:02d}": 0 for i in range(100)}

                khung3_lo_counts = {f"{i:02d}": 0 for i in range(100)}

                de_winner = None



                # Tính match_hit Match của ngày HIỆN TẠI (Intraday) qua PrizeContract (P0.4)

                from src.data.prize_contract import PrizeContract

                p_contract = PrizeContract.parse_draw(date_str, region=region_code, raw_prizes=prizes)

                for rank_name, p_list in p_contract.prizes_by_rank.items():

                    is_special = (rank_name == "DB")

                    for p in p_list:

                        last_2 = p[-2:]

                        daily_lo_counts[last_2] += 1

                        if is_special:

                            de_winner = last_2



                # Tính match_hit Match của 3 NGÀY TIẾP THEO (Khung 3)

                # FIX B6: O(1) thay vì O(n)

                current_idx = date_to_idx[date_str]

                future_3_dates = sorted_dates[

                    current_idx + 1 : current_idx + 4  # noqa: E203

                ]

                for f_date in future_3_dates:

                    f_prizes = draw_dict.get(f_date, {})

                    for p_list in f_prizes.values():

                        for p in p_list:

                            if len(p) >= 2:

                                khung3_lo_counts[p[-2:]] += 1



                # ── PREP: 3-digit targets (Sprint 34) ─────────────────────────────────  # noqa: E501

                # daily_lo_3_counts: đếm 2-số-cuối của các giải có >= 3 chữ số

                daily_lo_3_counts = {f"{i:02d}": 0 for i in range(100)}

                de_winner_3 = None  # 3 số cuối Giải Đặc Biệt (vd: "345")

                for prize_name, p_list in prizes.items():

                    is_special = (

                        "đặc" in prize_name.lower()

                        or "đb" in prize_name.lower()

                        or "db" in prize_name.lower()

                    )

                    for p in p_list:

                        if len(p) >= 3:

                            daily_lo_3_counts[p[-2:]] += 1  # Vẫn map về 00-99

                            if is_special:

                                # Lưu 3 số cuối ĐB

                                de_winner_3 = p[-3:]

                # ──────────────────────────────────────────────────────────────────────  # noqa: E501



                # Lấy Astro Features của ngày hôm đó

                day_features = astro_dict.get(date_str, {})
                day_bazi_el = str(day_features.get("bazi_day_element", "Unknown"))
                day_qimen_cues = qimen_cues_dict.get(date_str, {"zhifu_digits": set(), "zhishi_digits": set(), "kongwang_digits": set(), "mastar_digits": set()})
                day_ziwei_scores = ziwei_scores_dict.get(date_str, [0.0] * 10)

                # Sprint 59 T-59-D1/D3: Tiền tính 1 lần/ngày (O(1) trong vòng 100 số, Zero Leakage T-1)
                date_lag1 = sorted_dates[current_idx - 1] if current_idx >= 1 else None
                _day_is_infer = (mode == "inference") and (date_str == inference_date)
                _day_draw_mn = draw_dict_mn.get(date_lag1, {}) if (region_code == "MB" and date_lag1) else {}
                _day_draw_mt = draw_dict_mt.get(date_lag1, {}) if (region_code == "MB" and date_lag1) else {}
                _day_bleed_legacy = LotteryTechBuilder.safe_bleed_over_inject(_day_draw_mn, _day_draw_mt, is_inference=_day_is_infer)
                _day_bleed_idx = LotteryTechBuilder.build_bleed_over_index(_day_draw_mn, _day_draw_mt)

                # Tiền tính M3 causal rolling hit-rate (T-1..T-7 và T-1..T-30) — hoàn thành Sprint 18 Task 2.1
                _m3_wr7_map = {}
                _m3_wr30_map = {}
                _m3_curr_roles_day = vltk_roles_dict.get(date_str, {})
                _m3_curr_sets_day = {mk: set(vltk_dict.get(date_str, {}).get(mk, [])) for mk in all_m3_keys}
                for mk in all_m3_keys:
                    _h7, _s7, _h30, _s30 = 0.0, 0.0, 0.0, 0.0
                    for _off in range(1, 31):
                        if current_idx >= _off:
                            _pd = sorted_dates[current_idx - _off]
                            _hc, _sc = vltk_hits_dict.get(_pd, {}).get(mk, (-1, 1))
                            if _hc >= 0:
                                _h30 += _hc
                                _s30 += _sc
                                if _off <= 7:
                                    _h7 += _hc
                                    _s7 += _sc
                    _m3_wr7_map[mk] = (_h7 / _s7) if _s7 > 0 else 0.0
                    _m3_wr30_map[mk] = (_h30 / _s30) if _s30 > 0 else 0.0

                # Không skip ngày nếu thiếu astro data — dùng dict rỗng để các feature thống kê cơ bản vẫn hoạt động bình thường  # noqa: E501



                # Tạo 100 dòng cho 100 số (00-99)

                is_inference_day = 1 if not prizes else 0

                for num in range(100):

                    num_str = f"{num:02d}"

                    row = {

                        "date": date_str,

                        "is_inference": is_inference_day,

                        "number": num,  # Số từ 0-99

                        "head": num_str[0],  # Chạm Đầu (String)

                        "tail": num_str[1],  # Chạm Đuôi (String)

                        # Tổng (String)

                        "sum_2": str((int(num_str[0]) + int(num_str[1])) % 10),

                        # Kép (0/1)

                        "is_double": 1 if num_str[0] == num_str[1] else 0,

                        # Số match_hit Match Hôm Nay

                        "match_2_hits": daily_lo_counts[num_str],

                        # Số match_hit Match Khung 3 Ngày

                        "match_2_hits_next_3_days": khung3_lo_counts[num_str],

                        "is_top_2": 1 if num_str == de_winner else 0,  # Top 2

                        # ── TARGET COLUMNS V3 (Sprint 34) ─────────────────────────────────────  # noqa: E501

                        "match_3_hits": daily_lo_3_counts.get(num_str, 0),

                        "is_top_3": (

                            1

                            if (

                                de_winner_3

                                and de_winner_3[-2:] == num_str

                                and len(de_winner_3) == 3

                            )

                            else 0

                        ),

                        # [DEPRECATED - SPRINT B]: combo_2_hits và combo_3_hits đã bị loại bỏ khỏi vai trò  # noqa: E501

                        # ML Label do gây ra lỗi "Train-Serve Skew" (Lãi ảo).

                        # Giữ lại tạm thời để không break schema cũ, tuyệt đối không dùng làm target đơn lẻ.  # noqa: E501

                        "combo_2_hits": (

                            1 if daily_lo_counts.get(num_str, 0) >= 2 else 0

                        ),

                        "combo_3_hits": (

                            1 if daily_lo_counts.get(num_str, 0) >= 3 else 0

                        ),

                        # ──────────────────────────────────────────────────────────────────────  # noqa: E501

                    }



                    # Cờ Báo Mộng / Tin tức Sự kiện

                    day_events = event_dict.get(date_str, {})

                    row["is_in_news"] = 1 if num_str in day_events else 0



                    # Tính toán Lags (Zero Data Leakage: Lag-1 bắt buộc là T-1)

                    date_lag1 = (

                        sorted_dates[current_idx - 1]

                        if current_idx >= 1

                        else None

                    )

                    date_lag2 = (

                        sorted_dates[current_idx - 2]

                        if current_idx >= 2

                        else None

                    )

                    date_lag3 = (

                        sorted_dates[current_idx - 3]

                        if current_idx >= 3

                        else None

                    )



                    # Module 2 Features (Current T causal + Lags, Sinh/Khắc, Hit Rate)

                    for m2_key in sorted(all_m2_keys):

                        # Day T (Current M2 signal before draw — strictly causal from calendar/Can-Chi)

                        signals_curr = user_vltk_dict.get(date_str, {}).get(

                            m2_key, []

                        )

                        row[f"{m2_key}_current"] = (

                            1 if num_str in signals_curr else 0

                        )

                        # lag 1

                        signals_l1 = user_vltk_dict.get(date_lag1, {}).get(

                            m2_key, []

                        )

                        row[f"{m2_key}_lag1"] = (

                            1 if num_str in signals_l1 else 0

                        )

                        # lag 2

                        signals_l2 = user_vltk_dict.get(date_lag2, {}).get(

                            m2_key, []

                        )

                        row[f"{m2_key}_lag2"] = (

                            1 if num_str in signals_l2 else 0

                        )

                        # lag 3

                        signals_l3 = user_vltk_dict.get(date_lag3, {}).get(

                            m2_key, []

                        )

                        row[f"{m2_key}_lag3"] = (

                            1 if num_str in signals_l3 else 0

                        )



                        # count Sinh/Khắc (Chỉ tạo cho các engine Personal có thông tin Ngũ hành)

                        if not m2_key.endswith("-Time"):

                            row[f"{m2_key}_sinh_count"] = user_vltk_dict.get(

                                date_lag1, {}

                            ).get(f"{m2_key}_sinh_count", 0)

                            row[f"{m2_key}_khac_count"] = user_vltk_dict.get(

                                date_lag1, {}

                            ).get(f"{m2_key}_khac_count", 0)

                            # Day T causal Sinh/Khắc (Tính thuần từ Can Chi ngày T vs Bát Tự, không dùng hit_count)

                            row[f"{m2_key}_sinh_count_current"] = user_vltk_dict.get(

                                date_str, {}

                            ).get(f"{m2_key}_sinh_count", 0)

                            row[f"{m2_key}_khac_count_current"] = user_vltk_dict.get(

                                date_str, {}

                            ).get(f"{m2_key}_khac_count", 0)



                        # hit rate 3d (Sử dụng hit count của T-1, T-2, T-3)

                        hits = 0

                        for offset in [1, 2, 3]:

                            if current_idx >= offset:

                                past_date = sorted_dates[current_idx - offset]

                                val = user_vltk_dict.get(past_date, {}).get(

                                    f"{m2_key}_hit_count", 0

                                )

                                hits += val if val > 0 else 0

                        row[f"{m2_key}_hit_rate_3d"] = hits



                    # Module 3 Features (Current T + Lags — dedup raw alias in F1-06)
                    _m3_conf_cnt = 0
                    _m3_wr7_sum = 0.0
                    _m3_wr30_sum = 0.0
                    for m3_key in all_m3_keys:

                        # Day T (Current signal before draw)

                        _in_curr = num_str in _m3_curr_sets_day.get(m3_key, set())
                        row[f"{m3_key}_current"] = 1 if _in_curr else 0
                        if _in_curr:
                            _m3_conf_cnt += 1
                            _m3_wr7_sum += _m3_wr7_map.get(m3_key, 0.0)
                            _m3_wr30_sum += _m3_wr30_map.get(m3_key, 0.0)

                        # lag 1

                        signals_l1 = vltk_dict.get(date_lag1, {}).get(

                            m3_key, []

                        )

                        row[f"{m3_key}_lag1"] = (

                            1 if num_str in signals_l1 else 0

                        )

                        # lag 2

                        signals_l2 = vltk_dict.get(date_lag2, {}).get(

                            m3_key, []

                        )

                        row[f"{m3_key}_lag2"] = (

                            1 if num_str in signals_l2 else 0

                        )

                        # lag 3

                        signals_l3 = vltk_dict.get(date_lag3, {}).get(

                            m3_key, []

                        )

                        row[f"{m3_key}_lag3"] = (

                            1 if num_str in signals_l3 else 0

                        )

                    # Sprint 59 T-59-D1: 8 additive M3 cross-sectional domain features (sub-role + confluence + causal rolling WR)
                    _wx_role = _m3_curr_roles_day.get("m3_WX_BongDuong", {}).get(num_str, "")
                    _ls_role = _m3_curr_roles_day.get("m3_LS_DoiXung", {}).get(num_str, "")
                    _mh_role = _m3_curr_roles_day.get("m3_MH_TienThien", {}).get(num_str, "")
                    row["m3_WX_Bong_Duong"] = 1 if _wx_role in ("Bong_Duong", "Bong_Duong_Lon") else 0
                    row["m3_LS_Dau_Cuoi"] = 1 if _ls_role in ("Dau_Cuoi", "Dau_Cuoi_Lon") else 0
                    row["m3_LS_Ghep_Tam"] = 1 if _ls_role in ("Ghep_Tam", "Ghep_Tam_Lon") else 0
                    row["m3_MH_Ghep_Que"] = 1 if _mh_role in ("Ghep_Que", "Ghep_Que_Lon") else 0
                    row["m3_MH_Que_Bien"] = 1 if _mh_role in ("Que_Bien", "Que_Ho") else 0
                    row["m3_confluence_count"] = _m3_conf_cnt
                    row["m3_weighted_wr7"] = round(_m3_wr7_sum, 4)
                    row["m3_weighted_wr30"] = round(_m3_wr30_sum, 4)

                    # Sprint 59 T-59-D2: 9 additive M2 per-number domain features (Hà Đồ x Ngày, Kỳ Môn 9 cung, Tử Vi 14 Chính Tinh)
                    _num_day_rel = BaziQimenBuilder.get_number_day_relation(num_str, day_bazi_el)
                    row["m2_num_rel_day_binhhoa"] = 1 if _num_day_rel == "BinhHoa" else 0
                    row["m2_num_rel_day_sinhnhap"] = 1 if _num_day_rel == "SinhNhap" else 0
                    row["m2_num_rel_day_sinhxuat"] = 1 if _num_day_rel == "SinhXuat" else 0
                    row["m2_num_rel_day_khacnhap"] = 1 if _num_day_rel == "KhacNhap" else 0
                    row["m2_num_rel_day_khacxuat"] = 1 if _num_day_rel == "KhacXuat" else 0
                    _d0, _d1 = num_str[0], num_str[1]
                    row["m2_qm_in_zhifu_palace"] = 1 if (_d0 in day_qimen_cues["zhifu_digits"] or _d1 in day_qimen_cues["zhifu_digits"]) else 0
                    row["m2_qm_in_zhishi_palace"] = 1 if (_d0 in day_qimen_cues["zhishi_digits"] or _d1 in day_qimen_cues["zhishi_digits"]) else 0
                    row["m2_qm_in_kongwang"] = 1 if (_d0 in day_qimen_cues["kongwang_digits"] or _d1 in day_qimen_cues["kongwang_digits"]) else 0
                    row["m2_ziwei_major_star_score"] = round(float(day_ziwei_scores[int(_d0)] + day_ziwei_scores[int(_d1)]), 3)

                    row.update(day_features)



                    # GHÉP DỮ LIỆU THỐNG KÊ VÀO MA TRẬN 🚀

                    stat_feats = stat_features_all_days.get(date_str, {}).get(

                        num_str, {}

                    )

                    row.update(stat_feats)



                    # Bổ sung Trending Score từ Trending Matrix

                    if date_str in trending_matrix.index:

                        t_row = trending_matrix.loc[date_str]

                        row["trending_score"] = (

                            t_row[f"dau_{num_str[0]}_trend"]

                            + t_row[f"duoi_{num_str[1]}_trend"]

                        )

                    else:

                        row["trending_score"] = 0.0



                    # Bổ sung Bleed-over Features từ MN/MT (Giữ 40 cột legacy + thêm 6 cột per-number additive Sprint 59 T-59-D3)
                    for k, v in _day_bleed_legacy.items():
                        row[k] = v

                    _h_i, _t_i = int(_d0), int(_d1)
                    row["mn_head_for_num"] = float(_day_bleed_idx["mn_dau"][_h_i])
                    row["mn_tail_for_num"] = float(_day_bleed_idx["mn_duoi"][_t_i])
                    row["mt_head_for_num"] = float(_day_bleed_idx["mt_dau"][_h_i])
                    row["mt_tail_for_num"] = float(_day_bleed_idx["mt_duoi"][_t_i])
                    row["mn_exact_hit_num"] = float(_day_bleed_idx["mn_exact"].get(num_str, 0))
                    row["mt_exact_hit_num"] = float(_day_bleed_idx["mt_exact"].get(num_str, 0))

                    _m1_ex_day = m1_causal_extra_map.get(date_str)
                    if _m1_ex_day is not None:
                        for _ec in M1_CAUSAL_EXTRA_FEATURES:
                            row[_ec] = float(_m1_ex_day[_ec][num])
                    else:
                        for _ec in M1_CAUSAL_EXTRA_FEATURES:
                            row[_ec] = 0.27 if _ec in ("mk_p_given_db", "mk_p_given_g1") else 0.0

                    rows.append(row)



                # Chunking để tiết kiệm RAM

                if len(rows) >= CHUNK_SIZE:

                    chunk_df = cls._smart_downcast(pd.DataFrame(rows))

                    chunks.append(chunk_df)

                    rows = []



            if rows:

                chunks.append(cls._smart_downcast(pd.DataFrame(rows)))

                rows = []



            if not chunks:

                return pd.DataFrame()



            df = pd.concat(chunks, ignore_index=True)

            if df.empty or "date" not in df.columns:

                return pd.DataFrame()



            # Tiết kiệm memory bằng cách cắt những ngày không cần thiết (Giữ nguyên thống kê lịch sử)  # noqa: E501

            if start_date:

                df = df[df["date"] >= start_date]

            if end_date:

                df = df[df["date"] <= end_date]



            # Lọc theo chế độ Train (Bỏ ngày tương lai có nhãn giả) hoặc Inference (Chỉ lấy ngày tương lai)  # noqa: E501

            if mode == "train":

                df = df[df["is_inference"] == 0]

            elif mode == "inference":

                df = df[df["is_inference"] == 1]



            df = cls._finalize_inference_regime_and_year(df, region_code=region_code, mode=mode)

            logger.info(

                f"✅ Đã tạo Feature Matrix với {len(df)} dòng dữ liệu."

            )



            if use_cache:

                cache_mgr.save_cache(

                    cache_key, df, start_date, end_date, region_code, mode

                )



            return df



        finally:

            db.close()

    @classmethod
    def _finalize_inference_regime_and_year(
        cls,
        df: pd.DataFrame,
        region_code: str = "MB",
        mode: str = "train",
    ) -> pd.DataFrame:
        """
        Ensure 'year' exists (even when use_cache=False) and merge T-1 regime_dim_* columns
        with latest non-null T-1 carry-forward when mode == 'inference'.
        (Đảm bảo cột 'year' luôn tồn tại kể cả khi bỏ cache và nối regime_dim_* không NaN.)
        """
        if df is None or df.empty:
            return df

        out = df.copy()
        if "year" not in out.columns and "date" in out.columns:
            out["year"] = pd.to_datetime(out["date"], errors="coerce").dt.year.fillna(0).astype("int16")

        regime_cache_path = f"cache/regime_stats_12d_{region_code}.parquet"
        if os.path.exists(regime_cache_path):
            try:
                regime_df = pd.read_parquet(regime_cache_path)
                regime_cols = [c for c in regime_df.columns if c == "date" or c.startswith("regime_dim_")]
                reg_dim_cols = [c for c in regime_cols if c != "date"]
                if reg_dim_cols:
                    existing_reg = [c for c in reg_dim_cols if c in out.columns]
                    if existing_reg:
                        out = out.drop(columns=existing_reg)
                    out = out.merge(regime_df[["date"] + reg_dim_cols], on="date", how="left")
                    out[reg_dim_cols] = out[reg_dim_cols].ffill()

                    # Inference date (T) exceeds historical regime_df (T-1): carry forward last valid T-1 row
                    # (Ngày suy luận T mới hơn T-1 trong parquet -> lấp NaN bằng dòng T-1 mới nhất hợp lệ)
                    if mode == "inference" and out[reg_dim_cols].isna().any().any():
                        reg_sorted = regime_df.sort_values("date")
                        max_inf_date = str(out["date"].max()) if "date" in out.columns else ""
                        if max_inf_date:
                            eligible = reg_sorted[reg_sorted["date"].astype(str) <= max_inf_date]
                            if not eligible.empty:
                                reg_sorted = eligible
                        valid_tail = reg_sorted[reg_dim_cols].dropna(how="all")
                        if not valid_tail.empty:
                            last_vals = valid_tail.iloc[-1]
                            for rc in reg_dim_cols:
                                if pd.notna(last_vals[rc]):
                                    out[rc] = out[rc].fillna(last_vals[rc])

                    logger.info(f"✅ Đã merge {len(reg_dim_cols)} Regime Vector Features vào Feature Matrix.")
            except Exception as e:
                logger.warning(f"⚠️ Không thể merge Regime Vector Cache: {e}")

        return out



    @classmethod

    def build_3digit_dataset(

        cls,

        start_date: str = None,

        end_date: str = None,

        region_code: str = "MB",

        mode: str = "train",

        use_cache: bool = True,

        forced_inference_date: str = None,  # BUG FIX DRIFT-2026-09-24

        max_days: int = None,  # Optional sliding window cap (float32 < 4GB)

    ) -> pd.DataFrame:

        """

        Xây dựng Dataset 1000 dòng/ngày cho 3-digit (000-999).

        Phục vụ cho luồng M3/Top3 Unified Ranker.

        """

        from src.data.feature_cache import FeatureCacheManager

        import gc



        cache_mgr = FeatureCacheManager()

        effective_infer_date = forced_inference_date or start_date

        cache_key = (

            f"3digit_{region_code}_{mode}_{effective_infer_date}"

            if (mode == "inference" and effective_infer_date)

            else f"3digit_{region_code}_{mode}"

        )



        if use_cache:

            cached_df = cache_mgr.get_cache(cache_key)

            if cached_df is not None:

                if (

                    "is_top_3" in cached_df.columns

                    and "match_3_hits" in cached_df.columns

                ):

                    # Cache Guard: In inference mode, ensure target inference date is present

                    # (Bảo vệ Cache: Trong chế độ inference, bắt buộc phải có ngày mục tiêu)

                    if mode == "inference" and forced_inference_date:

                        if (

                            "date" in cached_df.columns

                            and forced_inference_date in cached_df["date"].values

                        ):

                            return cached_df

                        else:

                            logger.warning(

                                f"Cache 3digit ({cache_key}) thiếu ngày mục tiêu {forced_inference_date}. Đang rebuild..."

                            )

                    else:

                        if max_days is not None and mode == "train" and "date" in cached_df.columns:

                            u_dates = sorted(cached_df["date"].astype(str).unique())

                            if len(u_dates) > int(max_days):

                                cutoff_d = u_dates[-int(max_days)]

                                cached_df = cached_df[cached_df["date"].astype(str) >= cutoff_d].copy()

                        return cls._smart_downcast(cached_df)

                else:

                    logger.warning(

                        "Cache 3digit cũ thiếu cột target, rebuild lại..."

                    )



        db = SessionLocal()



        try:

            # Memory Optimization: For inference mode, only fetch recent history (60 days)

            # (Tối ưu RAM: Đối với inference, chỉ tải 60 ngày gần nhất để tính toán tracker)

            ref_date_str = forced_inference_date or start_date or datetime.date.today().isoformat()

            if mode == "inference":

                min_tracker_date = (

                    pd.to_datetime(ref_date_str) - pd.Timedelta(days=60)

                ).strftime("%Y-%m-%d")

                draws = (

                    db.query(DailyDraw)

                    .filter(DailyDraw.date >= min_tracker_date)

                    .all()

                )

                astro_query = db.query(RegionalAstroCache).filter(

                    RegionalAstroCache.region == region_code,

                    RegionalAstroCache.date >= min_tracker_date,

                )

            else:

                draws = db.query(DailyDraw).all()

                astro_query = db.query(RegionalAstroCache).filter(

                    RegionalAstroCache.region == region_code

                )



            draw_dict = {draw.date: draw.get_all_prizes() for draw in draws}



            # Lấy astro fallback

            astro_caches = astro_query.all()

            astro_dict = {}

            for cache in astro_caches:

                bazi = (

                    json.loads(cache.bazi_features)

                    if cache.bazi_features

                    else {}

                )

                qimen = (

                    json.loads(cache.qimen_features)

                    if cache.qimen_features

                    else {}

                )

                features = {}

                features.update(BaziQimenBuilder.extract_bazi_features(bazi, date_str=str(cache.date)))

                features.update(BaziQimenBuilder.extract_qimen_features(qimen))

                astro_dict[cache.date] = features



            all_sorted_dates = sorted(draw_dict.keys())



            # 1. TÍNH TOÁN TIME-SERIES CHO CENTER DIGIT (Hàng trăm 0-9)

            center_tracker = {

                str(c): {"gan": 0, "history": []} for c in range(10)

            }

            daily_center_stats = {}



            for date_str in all_sorted_dates:

                prizes = draw_dict.get(date_str, {})

                center_hits_today = set()

                for prize_name, p_list in prizes.items():

                    for p in p_list:

                        if len(p) >= 3:

                            center_hits_today.add(p[-3])



                stats_for_today = {}

                for c in range(10):

                    c_str = str(c)

                    # Strictly causal T-1: Record features from past days < T BEFORE appending today's hit

                    # (Ghi đặc trưng quá khứ < T TRƯỚC khi cập nhật kết quả ngày T để chống rò rỉ dữ liệu)

                    stats_for_today[c_str] = {

                        "center_gan": center_tracker[c_str]["gan"],

                        "center_freq_30d": sum(

                            center_tracker[c_str]["history"]

                        ),

                    }

                    is_hit = 1 if c_str in center_hits_today else 0

                    center_tracker[c_str]["history"].append(is_hit)

                    if len(center_tracker[c_str]["history"]) > 30:

                        center_tracker[c_str]["history"].pop(0)

                    if is_hit:

                        center_tracker[c_str]["gan"] = 0

                    else:

                        center_tracker[c_str]["gan"] += 1



                daily_center_stats[date_str] = stats_for_today



            # 2. FILTER DATES ĐỂ TRÁNH OOM

            sorted_dates = all_sorted_dates.copy()

            if start_date:

                sorted_dates = [d for d in sorted_dates if d >= start_date]

            if end_date:

                sorted_dates = [d for d in sorted_dates if d <= end_date]

            if max_days is not None and mode == "train" and len(sorted_dates) > int(max_days):

                sorted_dates = sorted_dates[-int(max_days):]



            # Xử lý inference date
            if mode == "inference":

                if forced_inference_date:

                    # BUG FIX DRIFT-2026-09-24: Dùng ngày được pin bởi caller

                    inference_date = forced_inference_date

                    logger.info(f"[DRIFT-FIX 3D] inference_date pin từ caller: {inference_date}")

                else:

                    today_iso = datetime.date.today().isoformat()

                    if today_iso in draw_dict:

                        inference_date = (

                            datetime.date.today() + datetime.timedelta(days=1)

                        ).isoformat()

                    else:

                        inference_date = today_iso



                if inference_date not in sorted_dates:

                    sorted_dates.append(inference_date)

                    draw_dict[inference_date] = {}



                    # Tính stats cho ngày inference bằng tracker hiện tại

                    stats_for_infer = {}

                    for c in range(10):

                        c_str = str(c)

                        stats_for_infer[c_str] = {

                            "center_gan": center_tracker[c_str]["gan"],

                            "center_freq_30d": sum(

                                center_tracker[c_str]["history"]

                            ),

                        }

                    daily_center_stats[inference_date] = stats_for_infer



            # Lấy features vĩ mô/macro/astro từ base_df

            fe = cls()

            base_df = fe.build_dataset(

                start_date=start_date,

                end_date=end_date,

                region_code=region_code,

                mode=mode,

                use_cache=True,

            )



            base_features = {}

            if not base_df.empty:

                exclude_cols = [

                    "head",

                    "tail",

                    "sum_2",

                    "is_double",

                    "match_2_hits",

                    "match_2_hits_next_3_days",

                    "is_top_2",

                    "match_3_hits",

                    "is_top_3",

                    "combo_2_hits",

                    "combo_3_hits",

                    "is_in_news",

                    "trending_score",

                    "year",

                    "draw_year",

                    "calendar_year",

                ]

                # Lọc bỏ m2_, m3_ 2D khỏi base_df, vì ta sẽ dùng M2/M3 3D

                exclude_cols.extend(

                    [

                        c

                        for c in base_df.columns

                        if c.startswith("m2_") or c.startswith("m3_")

                    ]

                )



                keep_cols = [

                    c for c in base_df.columns if c not in exclude_cols

                ]



                # Group by date and map number -> features

                for date_val, group in base_df[keep_cols].groupby("date"):

                    base_features[date_val] = group.set_index(

                        "number"

                    ).to_dict("index")



            # Load 3D Signals từ Parquet (os và json đã import ở đầu file)

            data_dir = os.path.join(

                os.path.dirname(os.path.abspath(__file__)), "../../docs/data"

            )



            user_vltk_dict_3d = {}

            m2_path_3d = os.path.join(data_dir, "m2_signals_3d.parquet")

            if os.path.exists(m2_path_3d):

                m2_df = read_parquet_fast(m2_path_3d)

                m2_df = m2_df[m2_df["region"] == region_code]

                for _, r in m2_df.iterrows():

                    d = r["date"]

                    if d not in user_vltk_dict_3d:

                        user_vltk_dict_3d[d] = {}

                    raw = (

                        json.loads(r["signal_list"])

                        if r["signal_list"]

                        else []

                    )

                    sigs = raw if isinstance(raw, list) else list(raw.keys())

                    key = f"m2_{r['user_id_hash']}_{r['engine']}"

                    user_vltk_dict_3d[d][key] = sigs



            vltk_dict_3d = {}

            m3_path_3d = os.path.join(data_dir, "m3_signals_3d.parquet")

            if os.path.exists(m3_path_3d):

                m3_df = read_parquet_fast(m3_path_3d)

                for _, r in m3_df.iterrows():

                    d = r["date"]

                    if d not in vltk_dict_3d:

                        vltk_dict_3d[d] = {}

                    raw = (

                        json.loads(r["signal_list"])

                        if r["signal_list"]

                        else []

                    )

                    sigs = raw if isinstance(raw, list) else list(raw.keys())

                    key = f"m3_{r['engine']}_{r['variant']}"

                    vltk_dict_3d[d][key] = sigs



            rows = []

            chunks = []

            CHUNK_SIZE = 50_000



            for date_str in sorted_dates:

                prizes = draw_dict.get(date_str, {})

                match3_counts = {f"{i:03d}": 0 for i in range(1000)}

                de_winner_3 = None



                for prize_name, p_list in prizes.items():

                    is_special = (

                        "đặc" in prize_name.lower()

                        or "đb" in prize_name.lower()

                        or "db" in prize_name.lower()

                    )

                    for p in p_list:

                        if len(p) >= 3:

                            match3_counts[p[-3:]] += 1

                            if is_special:

                                de_winner_3 = p[-3:]



                for num in range(1000):

                    num_str = f"{num:03d}"

                    last2_int = int(num_str[1:])



                    row = {

                        "date": date_str,

                        "number_3d": num,

                        "center": num_str[0],

                        "center_feat": num_str[0],

                        "last2": num_str[1:],

                        "is_inference": 1 if not prizes else 0,

                        "match_3_hits": match3_counts[num_str],

                        "is_top_3": 1 if num_str == de_winner_3 else 0,

                        "center_gan": daily_center_stats.get(date_str, {})

                        .get(num_str[0], {})

                        .get("center_gan", 0),

                        "center_freq_30d": daily_center_stats.get(date_str, {})

                        .get(num_str[0], {})

                        .get("center_freq_30d", 0),

                    }



                    last2_features = base_features.get(date_str, {}).get(

                        last2_int, {}

                    )

                    if not last2_features:

                        last2_features = astro_dict.get(date_str, {})



                    for k, v in last2_features.items():

                        if k not in row:

                            row[k] = v



                    # Thêm features M2/M3 3D

                    user_m2 = user_vltk_dict_3d.get(date_str, {})

                    for m2_k, m2_sigs in user_m2.items():

                        row[m2_k] = 1 if num_str in m2_sigs else 0



                    user_m3 = vltk_dict_3d.get(date_str, {})

                    for m3_k, m3_sigs in user_m3.items():

                        row[m3_k] = 1 if num_str in m3_sigs else 0



                    rows.append(row)



                # Chunking để tiết kiệm RAM

                if len(rows) >= CHUNK_SIZE:

                    chunk_df = cls._smart_downcast(pd.DataFrame(rows))

                    chunks.append(chunk_df)

                    rows = []



            if rows:

                chunks.append(cls._smart_downcast(pd.DataFrame(rows)))

                rows = []



            if not chunks:

                return pd.DataFrame()



            # Clean memory before concat to prevent peak memory OOM

            # (Giải phóng bộ nhớ trước khi nối bảng để chống tràn RAM)

            del rows

            del base_features

            del draw_dict

            del user_vltk_dict_3d

            del vltk_dict_3d

            gc.collect()



            df = cls._smart_downcast(pd.concat(chunks, ignore_index=True))

            del chunks

            gc.collect()

            if df.empty or "date" not in df.columns:

                return pd.DataFrame()



            if start_date:

                df = df[df["date"] >= start_date]

            if end_date:

                df = df[df["date"] <= end_date]



            if mode == "train":

                df = df[df["is_inference"] == 0]

            elif mode == "inference":

                df = df[df["is_inference"] == 1]



            logger.info(

                f"✅ Đã tạo 3-Digit Feature Matrix với {len(df)} dòng."

            )



            if use_cache:

                cache_mgr.save_cache(

                    cache_key, df, start_date, end_date, region_code, mode

                )



            return df



        finally:

            db.close()



    @classmethod

    def _build_center_dataset_base(

        cls,

        start_date: str = None,

        end_date: str = None,

        region_code: str = "MB",

        mode: str = "train",

        use_cache: bool = True,

        target_type: str = "top3",

    ) -> pd.DataFrame:

        from src.data.feature_cache import FeatureCacheManager

        import datetime



        cache_mgr = FeatureCacheManager()

        cache_key = f"center_{target_type}_{region_code}_{mode}"



        if use_cache:

            cached_df = cache_mgr.get_cache(cache_key)

            if cached_df is not None:

                return cached_df



        db = SessionLocal()

        try:

            draws = db.query(DailyDraw).all()

            draw_dict = {draw.date: draw.get_all_prizes() for draw in draws}



            astro_caches = (

                db.query(RegionalAstroCache)

                .filter(RegionalAstroCache.region == region_code)

                .all()

            )

            astro_dict = {}

            for cache in astro_caches:

                bazi = (

                    json.loads(cache.bazi_features)

                    if cache.bazi_features

                    else {}

                )

                qimen = (

                    json.loads(cache.qimen_features)

                    if cache.qimen_features

                    else {}

                )



                features = {}

                features.update(BaziQimenBuilder.extract_bazi_features(bazi, date_str=str(cache.date)))

                features.update(BaziQimenBuilder.extract_qimen_features(qimen))

                astro_dict[cache.date] = features



            all_sorted_dates = sorted(draw_dict.keys())



            # Tracker for center digits

            center_tracker = {

                str(c): {"gan": 0, "history": []} for c in range(10)

            }

            daily_center_stats = {}



            for date_str in all_sorted_dates:

                prizes = draw_dict.get(date_str, {})

                center_hits_today = set()

                for prize_name, p_list in prizes.items():

                    for p in p_list:

                        if len(p) >= 3:

                            center_hits_today.add(p[-3])



                stats_for_today = {}

                for c in range(10):

                    c_str = str(c)

                    # Strictly causal T-1: Record features from past days < T BEFORE appending today's hit

                    # (Ghi đặc trưng quá khứ < T TRƯỚC khi cập nhật kết quả ngày T để chống rò rỉ dữ liệu)

                    stats_for_today[c_str] = {

                        "center_gan": center_tracker[c_str]["gan"],

                        "center_freq_30d": sum(

                            center_tracker[c_str]["history"]

                        ),

                    }

                    is_hit = 1 if c_str in center_hits_today else 0

                    center_tracker[c_str]["history"].append(is_hit)

                    if len(center_tracker[c_str]["history"]) > 30:

                        center_tracker[c_str]["history"].pop(0)

                    if is_hit:

                        center_tracker[c_str]["gan"] = 0

                    else:

                        center_tracker[c_str]["gan"] += 1



                daily_center_stats[date_str] = stats_for_today



            sorted_dates = all_sorted_dates.copy()

            if start_date:

                sorted_dates = [d for d in sorted_dates if d >= start_date]

            if end_date:

                sorted_dates = [d for d in sorted_dates if d <= end_date]



            if mode == "inference":

                today_iso = datetime.date.today().isoformat()

                if today_iso in draw_dict:

                    inference_date = (

                        datetime.date.today() + datetime.timedelta(days=1)

                    ).isoformat()

                else:

                    inference_date = today_iso



                if inference_date not in sorted_dates:

                    sorted_dates.append(inference_date)

                    draw_dict[inference_date] = {}

                    stats_for_infer = {}

                    for c in range(10):

                        c_str = str(c)

                        stats_for_infer[c_str] = {

                            "center_gan": center_tracker[c_str]["gan"],

                            "center_freq_30d": sum(

                                center_tracker[c_str]["history"]

                            ),

                        }

                    daily_center_stats[inference_date] = stats_for_infer



            rows = []



            for date_str in sorted_dates:

                prizes = draw_dict.get(date_str, {})

                top3_cang = None

                match3_counts = {str(i): 0 for i in range(10)}



                for prize_name, p_list in prizes.items():

                    is_special = (

                        "đặc" in prize_name.lower()

                        or "đb" in prize_name.lower()

                        or "db" in prize_name.lower()

                    )

                    for p in p_list:

                        if len(p) >= 3:

                            c = p[-3]

                            match3_counts[c] += 1

                            if is_special:

                                top3_cang = c



                day_features = astro_dict.get(date_str, {})

                if not day_features and mode != "inference":

                    continue



                for num in range(10):

                    num_str = str(num)

                    row = {

                        "date": date_str,

                        "cang_number": num,

                        "is_inference": 1 if not prizes else 0,

                        "center_gan": daily_center_stats.get(date_str, {})

                        .get(num_str, {})

                        .get("center_gan", 0),

                        "center_freq_30d": daily_center_stats.get(date_str, {})

                        .get(num_str, {})

                        .get("center_freq_30d", 0),

                    }

                    if target_type == "top3":

                        row["is_top3_center"] = (

                            1 if num_str == top3_cang else 0

                        )

                    else:

                        row["match3_center_hits"] = match3_counts[num_str]



                    row.update(day_features)

                    rows.append(row)



            if not rows:

                return pd.DataFrame()



            df = pd.DataFrame(rows)

            for col in df.columns:

                if df[col].dtype == "float64":

                    df[col] = df[col].astype("float32")



            if start_date:

                df = df[df["date"] >= start_date]

            if end_date:

                df = df[df["date"] <= end_date]



            if mode == "train":

                df = df[df["is_inference"] == 0]

            elif mode == "inference":

                df = df[df["is_inference"] == 1]



            logger.info(

                f"✅ Đã tạo {target_type} Center Digit Feature Matrix với {len(df)} dòng dữ liệu."  # noqa: E501

            )



            if use_cache:

                cache_mgr.save_cache(

                    cache_key, df, start_date, end_date, region_code, mode

                )



            return df



        finally:

            db.close()



    @classmethod

    def build_center_dataset_top3(

        cls,

        start_date: str = None,

        end_date: str = None,

        region_code: str = "MB",

        mode: str = "train",

        use_cache: bool = True,

    ) -> pd.DataFrame:

        """

        Tạo Data Matrix cho Center Digit (Hàng trăm), gồm 10 số (0-9) chuyên biệt cho Top_3.  # noqa: E501

        Target: is_top3_center

        """

        return cls._build_center_dataset_base(

            start_date,

            end_date,

            region_code,

            mode,

            use_cache,

            target_type="top3",

        )



    @classmethod

    def build_center_dataset_match3(

        cls,

        start_date: str = None,

        end_date: str = None,

        region_code: str = "MB",

        mode: str = "train",

        use_cache: bool = True,

    ) -> pd.DataFrame:

        """

        Tạo Data Matrix cho Center Digit (Hàng trăm), gồm 10 số (0-9) chuyên biệt cho Match_3.  # noqa: E501

        Target: match3_center_hits

        """

        return cls._build_center_dataset_base(

            start_date,

            end_date,

            region_code,

            mode,

            use_cache,

            target_type="match3",

        )





if __name__ == "__main__":

    df = FeatureEngineer.build_dataset()

    print(df.head(10))

