import os
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

# ======================
# 設定
# ======================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
MASTER_DIR = os.path.join(OUTPUT_DIR, "master")
ANALYSIS_DIR = os.path.join(OUTPUT_DIR, "analysis")
os.makedirs(MASTER_DIR, exist_ok=True)
os.makedirs(ANALYSIS_DIR, exist_ok=True)

INPUT_FILE = os.path.join(MASTER_DIR, "tsu_master_with_all_assets.csv")
OUTPUT_FILE = os.path.join(MASTER_DIR, "tsu_prerace_master.csv")
COVERAGE_FILE = os.path.join(ANALYSIS_DIR, "tsu_prerace_feature_coverage.csv")
TARGET_SUMMARY_FILE = os.path.join(ANALYSIS_DIR, "tsu_prerace_target_summary.csv")

BOATS = [1, 2, 3, 4, 5, 6]
HEAD_BOATS_CORE = [2, 3, 4]


# ======================
# 補助
# ======================

def safe_to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def exacta_to_boats(exacta: object) -> Tuple[Optional[int], Optional[int]]:
    if pd.isna(exacta):
        return None, None
    text = str(exacta).strip()
    m = re.match(r"^(\d)\s*[-–ー]\s*(\d)$", text)
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


def row_min_ignore_nan(values: Sequence[float]) -> Optional[float]:
    vals = [v for v in values if pd.notna(v)]
    return min(vals) if vals else None


def parse_odds_combo_cols(columns: Iterable[str], prefix: str = "odds2t_exacta_odds_") -> List[Tuple[str, int, int]]:
    out: List[Tuple[str, int, int]] = []
    for col in columns:
        if not col.startswith(prefix):
            continue
        m = re.match(rf"^{re.escape(prefix)}(\d)_(\d)$", col)
        if not m:
            continue
        out.append((col, int(m.group(1)), int(m.group(2))))
    return sorted(out)


def ensure_numeric_cols(df: pd.DataFrame, cols: Sequence[str]) -> None:
    for col in cols:
        if col in df.columns:
            df[col] = safe_to_numeric(df[col])


# ======================
# ラベル列
# ======================

def add_target_columns(df: pd.DataFrame) -> pd.DataFrame:
    winners = df["exacta"].apply(exacta_to_boats)
    df["winner_boat"] = winners.apply(lambda x: x[0])
    df["second_boat"] = winners.apply(lambda x: x[1])
    df["exacta_payout"] = safe_to_numeric(df.get("exacta_payout", pd.Series(dtype=float)))

    df["is_1_fly"] = df["winner_boat"].ne(1)
    df["is_1_head"] = df["winner_boat"].eq(1)
    df["is_3_head"] = df["winner_boat"].eq(3)
    df["is_4_head"] = df["winner_boat"].eq(4)
    df["is_5or6_head"] = df["winner_boat"].isin([5, 6])

    df["is_1_5"] = (df["winner_boat"] == 1) & (df["second_boat"] == 5)
    df["is_1_6"] = (df["winner_boat"] == 1) & (df["second_boat"] == 6)
    df["is_1_outer"] = (df["winner_boat"] == 1) & (df["second_boat"].isin([4, 5, 6]))

    def classify_head_type(winner: object) -> Optional[str]:
        if pd.isna(winner):
            return None
        boat = int(winner)
        if boat in [2, 3, 4]:
            return f"{boat}_head"
        return f"{boat}_head"

    df["head_type"] = df["winner_boat"].apply(classify_head_type)
    return df


# ======================
# 出走表系特徴量
# ======================

def add_racelist_strength_features(df: pd.DataFrame) -> pd.DataFrame:
    numeric_cols: List[str] = []
    metrics = [
        "national_win_rate", "national_2ren_rate", "national_3ren_rate",
        "local_win_rate", "local_2ren_rate", "local_3ren_rate",
        "motor_2ren_rate", "motor_3ren_rate",
        "boat_2ren_rate", "boat_3ren_rate",
        "avg_st", "age", "weight", "f_count", "l_count",
    ]
    for boat in BOATS:
        for metric in metrics:
            numeric_cols.append(f"racelist_{boat}_{metric}")
    ensure_numeric_cols(df, numeric_cols)

    # 1号艇に対する相対差（プラスなら challenger 優位に寄せる）
    challengers = [2, 3, 4, 5, 6]
    plus_metric_names = [
        "national_win_rate", "national_2ren_rate", "national_3ren_rate",
        "local_win_rate", "local_2ren_rate", "local_3ren_rate",
        "motor_2ren_rate", "motor_3ren_rate",
        "boat_2ren_rate", "boat_3ren_rate",
    ]
    for challenger in challengers:
        for metric in plus_metric_names:
            c_col = f"racelist_{challenger}_{metric}"
            i_col = f"racelist_1_{metric}"
            if c_col in df.columns and i_col in df.columns:
                df[f"pre_{challenger}_vs1_{metric}_gap"] = (df[c_col] - df[i_col]).round(3)

        # 平均STは小さいほど良いので向きを逆にする
        c_col = f"racelist_{challenger}_avg_st"
        i_col = "racelist_1_avg_st"
        if c_col in df.columns and i_col in df.columns:
            df[f"pre_{challenger}_vs1_avg_st_gap"] = (df[i_col] - df[c_col]).round(3)

    # 3頭/4頭用の相対差
    pairs = [(3, 2), (3, 1), (4, 3), (4, 2), (4, 1)]
    for a, b in pairs:
        for metric in ["local_win_rate", "national_win_rate", "motor_2ren_rate", "boat_2ren_rate"]:
            a_col = f"racelist_{a}_{metric}"
            b_col = f"racelist_{b}_{metric}"
            if a_col in df.columns and b_col in df.columns:
                df[f"pre_{a}_vs{b}_{metric}_gap"] = (df[a_col] - df[b_col]).round(3)
        a_col = f"racelist_{a}_avg_st"
        b_col = f"racelist_{b}_avg_st"
        if a_col in df.columns and b_col in df.columns:
            df[f"pre_{a}_vs{b}_avg_st_gap"] = (df[b_col] - df[a_col]).round(3)

    # 内艇平均 vs 外艇
    if all(f"racelist_{b}_local_win_rate" in df.columns for b in [1, 2]):
        df["pre_inner12_local_win_rate_avg"] = df[["racelist_1_local_win_rate", "racelist_2_local_win_rate"]].mean(axis=1).round(3)
    if all(f"racelist_{b}_local_win_rate" in df.columns for b in [1, 2, 3]):
        df["pre_inner123_local_win_rate_avg"] = df[["racelist_1_local_win_rate", "racelist_2_local_win_rate", "racelist_3_local_win_rate"]].mean(axis=1).round(3)

    if "pre_inner12_local_win_rate_avg" in df.columns and "racelist_3_local_win_rate" in df.columns:
        df["pre_3_vs_inner12_local_win_rate_gap"] = (df["racelist_3_local_win_rate"] - df["pre_inner12_local_win_rate_avg"]).round(3)
    if "pre_inner123_local_win_rate_avg" in df.columns and "racelist_4_local_win_rate" in df.columns:
        df["pre_4_vs_inner123_local_win_rate_gap"] = (df["racelist_4_local_win_rate"] - df["pre_inner123_local_win_rate_avg"]).round(3)

    return df


# ======================
# 直前情報系特徴量
# ======================

def add_rank_columns(
    df: pd.DataFrame,
    value_suffix: str,
    rank_prefix: str,
    fastest_col: str,
    diff_prefix: Optional[str] = None,
) -> pd.DataFrame:
    value_cols = [f"beforeinfo_{boat}_{value_suffix}" for boat in BOATS]
    missing = [c for c in value_cols if c not in df.columns]
    if missing:
        return df

    values = df[value_cols].apply(pd.to_numeric, errors="coerce")

    row_min = values.min(axis=1)
    tied_count = values.eq(row_min, axis=0).sum(axis=1)
    df[f"{rank_prefix}_tie_count"] = tied_count.where(row_min.notna(), np.nan)
    df[f"{rank_prefix}_has_unique_fastest"] = tied_count.eq(1)

    ranks = values.rank(axis=1, method="min", ascending=True)
    for boat in BOATS:
        src = f"beforeinfo_{boat}_{value_suffix}"
        df[f"{rank_prefix}_{boat}"] = ranks[src]

    def find_fastest(row: pd.Series) -> Optional[int]:
        if row[f"{rank_prefix}_has_unique_fastest"] != True:
            return None
        for boat in BOATS:
            if row.get(f"{rank_prefix}_{boat}") == 1:
                return boat
        return None

    df[fastest_col] = df.apply(find_fastest, axis=1)

    if diff_prefix is not None:
        avg_vals = values.mean(axis=1)
        median_vals = values.median(axis=1)
        df[f"{diff_prefix}_avg"] = avg_vals.round(3)
        df[f"{diff_prefix}_median"] = median_vals.round(3)
        for boat in BOATS:
            src = f"beforeinfo_{boat}_{value_suffix}"
            df[f"{diff_prefix}_{boat}"] = (values[src] - avg_vals).round(3)
            df[f"{diff_prefix}_{boat}_vs_median"] = (values[src] - median_vals).round(3)

    return df


def add_f_adjusted_start_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    直前展示STのF補正列を作る。
    raw STは残したまま、予想・検証用の safe ST を別列で作る。

    重要:
    - beforeinfo_{b}_start_exh_st は生値のまま残す
    - beforeinfo_{b}_safe_start_exh_st を追加する
    - 既存の add_rank_columns() に乗せるため、safe列も beforeinfo_ prefix にする
    """

    def f_depth_bin(depth):
        if pd.isna(depth) or depth <= 0:
            return "no_f"
        if depth <= 0.02:
            return "F01_02"
        if depth <= 0.04:
            return "F03_04"
        if depth <= 0.06:
            return "F05_06"
        return "F07_plus"

    def safe_st_from_f(raw_st, f_flag, f_depth):
        if pd.isna(raw_st):
            return np.nan

        if not bool(f_flag):
            return raw_st

        if pd.isna(f_depth):
            return 0.08

        if f_depth <= 0.02:
            return 0.02
        elif f_depth <= 0.04:
            return 0.03
        elif f_depth <= 0.06:
            return 0.06
        else:
            return 0.08

    def f_risk_score(f_flag, f_depth):
        if not bool(f_flag):
            return 0

        if pd.isna(f_depth):
            return 4

        if f_depth <= 0.02:
            return 1
        elif f_depth <= 0.04:
            return 2
        elif f_depth <= 0.06:
            return 3
        else:
            return 4

    def four_f_attack_score(f_flag, f_depth):
        if not bool(f_flag):
            return 0

        if pd.isna(f_depth):
            return 0

        if f_depth <= 0.02:
            return 1
        elif f_depth <= 0.04:
            return 2
        elif f_depth <= 0.06:
            return -1
        else:
            return 0

    f_flag_cols = []
    f_depth_cols = []

    for b in BOATS:
        raw_col = f"beforeinfo_{b}_start_exh_st"
        f_col = f"beforeinfo_{b}_start_exh_f_flag"

        if raw_col not in df.columns:
            continue

        df[raw_col] = pd.to_numeric(df[raw_col], errors="coerce")

        if f_col in df.columns:
            df[f_col] = pd.to_numeric(df[f_col], errors="coerce").fillna(0).astype(int)
        else:
            df[f_col] = (df[raw_col] < 0).astype(int)

        depth_col = f"pre_{b}_f_depth"
        bin_col = f"pre_{b}_f_depth_bin"
        safe_col = f"beforeinfo_{b}_safe_start_exh_st"
        risk_col = f"pre_{b}_f_risk_score"

        df[depth_col] = df[raw_col].where(df[raw_col] < 0).abs().fillna(0)
        df[bin_col] = df[depth_col].apply(f_depth_bin)

        df[safe_col] = [
            safe_st_from_f(raw_st, f_flag, f_depth)
            for raw_st, f_flag, f_depth in zip(df[raw_col], df[f_col], df[depth_col])
        ]

        df[risk_col] = [
            f_risk_score(f_flag, f_depth)
            for f_flag, f_depth in zip(df[f_col], df[depth_col])
        ]

        f_flag_cols.append(f_col)
        f_depth_cols.append(depth_col)

    if f_flag_cols:
        df["pre_f_count"] = df[f_flag_cols].sum(axis=1)
        df["pre_f_count_ge2"] = (df["pre_f_count"] >= 2).astype(int)
        df["pre_f_count_ge3"] = (df["pre_f_count"] >= 3).astype(int)

    if f_depth_cols:
        df["pre_f_max_depth"] = df[f_depth_cols].max(axis=1)
        df["pre_f_max_depth_bin"] = df["pre_f_max_depth"].apply(f_depth_bin)

        df["pre_f_shallow_count"] = sum(
            ((df[c] > 0) & (df[c] <= 0.02)).astype(int)
            for c in f_depth_cols
        )
        df["pre_f_mid_count"] = sum(
            ((df[c] >= 0.03) & (df[c] <= 0.04)).astype(int)
            for c in f_depth_cols
        )
        df["pre_f_05_06_count"] = sum(
            ((df[c] >= 0.05) & (df[c] <= 0.06)).astype(int)
            for c in f_depth_cols
        )
        df["pre_f_07_plus_count"] = sum(
            (df[c] >= 0.07).astype(int)
            for c in f_depth_cols
        )

    # 4専用の攻めスコア
    if "beforeinfo_4_start_exh_f_flag" in df.columns and "pre_4_f_depth" in df.columns:
        df["pre_4_f_attack_score"] = [
            four_f_attack_score(f_flag, f_depth)
            for f_flag, f_depth in zip(
                df["beforeinfo_4_start_exh_f_flag"],
                df["pre_4_f_depth"]
            )
        ]

    return df


def add_beforeinfo_features(df: pd.DataFrame) -> pd.DataFrame:
    numeric_cols: List[str] = []
    for boat in BOATS:
        numeric_cols.extend([
            f"beforeinfo_{boat}_exhibition_time",
            f"beforeinfo_{boat}_start_exh_st",
            f"beforeinfo_{boat}_tilt",
            f"beforeinfo_{boat}_weight",
            f"beforeinfo_{boat}_adjust_weight",
            f"beforeinfo_{boat}_parts_change_flag",
            f"beforeinfo_{boat}_prev_st",
            f"beforeinfo_{boat}_start_exh_f_flag",
            f"beforeinfo_{boat}_start_exh_l_flag",
        ])
    ensure_numeric_cols(df, numeric_cols)

    # 生の展示タイム順位
    df = add_rank_columns(
        df,
        value_suffix="exhibition_time",
        rank_prefix="pre_exh_rank",
        fastest_col="pre_exh_fastest_boat",
        diff_prefix="pre_exh_time_diff",
    )

    # 生の展示ST順位
    df = add_rank_columns(
        df,
        value_suffix="start_exh_st",
        rank_prefix="pre_start_rank",
        fastest_col="pre_start_fastest_boat",
        diff_prefix="pre_start_diff",
    )

    # F補正列を作る
    df = add_f_adjusted_start_features(df)

    # F補正後の展示ST順位
    df = add_rank_columns(
        df,
        value_suffix="safe_start_exh_st",
        rank_prefix="pre_safe_start_rank",
        fastest_col="pre_safe_start_fastest_boat",
        diff_prefix="pre_safe_start_diff",
    )

    # 相対ST差（生ST版・プラスなら target の方が速い）
    for a, b in [(3, 1), (3, 2), (4, 1), (4, 2), (4, 3), (2, 1)]:
        a_col = f"beforeinfo_{a}_start_exh_st"
        b_col = f"beforeinfo_{b}_start_exh_st"
        if a_col in df.columns and b_col in df.columns:
            df[f"pre_{a}_vs{b}_start_exh_gap"] = (df[b_col] - df[a_col]).round(3)

    # 相対ST差（F補正後safe ST版・プラスなら target の方が速い）
    for a, b in [(3, 1), (3, 2), (4, 1), (4, 2), (4, 3), (2, 1)]:
        a_col = f"beforeinfo_{a}_safe_start_exh_st"
        b_col = f"beforeinfo_{b}_safe_start_exh_st"
        if a_col in df.columns and b_col in df.columns:
            df[f"pre_{a}_vs{b}_safe_start_exh_gap"] = (df[b_col] - df[a_col]).round(3)

    # 相対展示タイム差（プラスなら target の方が良い）
    for a, b in [(3, 1), (3, 2), (4, 1), (4, 2), (4, 3), (2, 1)]:
        a_col = f"beforeinfo_{a}_exhibition_time"
        b_col = f"beforeinfo_{b}_exhibition_time"
        if a_col in df.columns and b_col in df.columns:
            df[f"pre_{a}_vs{b}_exh_time_gap"] = (df[b_col] - df[a_col]).round(3)

    # 内艇崩れ系（生ST版）
    inner12_start_cols = [c for c in ["beforeinfo_1_start_exh_st", "beforeinfo_2_start_exh_st"] if c in df.columns]
    inner123_start_cols = [c for c in ["beforeinfo_1_start_exh_st", "beforeinfo_2_start_exh_st", "beforeinfo_3_start_exh_st"] if c in df.columns]

    if len(inner12_start_cols) >= 2 and "beforeinfo_3_start_exh_st" in df.columns:
        inner12_avg = df[inner12_start_cols].mean(axis=1)
        df["pre_3_vs_inner12_start_exh_gap"] = (inner12_avg - df["beforeinfo_3_start_exh_st"]).round(3)
        df["pre_inner12_slow_count_vs3_ge003"] = (
            (df[inner12_start_cols].sub(df["beforeinfo_3_start_exh_st"], axis=0)) >= 0.03
        ).sum(axis=1)

    if len(inner123_start_cols) >= 3 and "beforeinfo_4_start_exh_st" in df.columns:
        inner123_avg = df[inner123_start_cols].mean(axis=1)
        df["pre_4_vs_inner123_start_exh_gap"] = (inner123_avg - df["beforeinfo_4_start_exh_st"]).round(3)
        df["pre_inner123_slow_count_vs4_ge003"] = (
            (df[inner123_start_cols].sub(df["beforeinfo_4_start_exh_st"], axis=0)) >= 0.03
        ).sum(axis=1)
        df["pre_inner123_slow_count_vs4_ge005"] = (
            (df[inner123_start_cols].sub(df["beforeinfo_4_start_exh_st"], axis=0)) >= 0.05
        ).sum(axis=1)

    # 内艇崩れ系（F補正後safe ST版）
    inner12_safe_cols = [c for c in ["beforeinfo_1_safe_start_exh_st", "beforeinfo_2_safe_start_exh_st"] if c in df.columns]
    inner123_safe_cols = [c for c in ["beforeinfo_1_safe_start_exh_st", "beforeinfo_2_safe_start_exh_st", "beforeinfo_3_safe_start_exh_st"] if c in df.columns]

    if len(inner12_safe_cols) >= 2 and "beforeinfo_3_safe_start_exh_st" in df.columns:
        inner12_safe_avg = df[inner12_safe_cols].mean(axis=1)
        df["pre_3_vs_inner12_safe_start_exh_gap"] = (
            inner12_safe_avg - df["beforeinfo_3_safe_start_exh_st"]
        ).round(3)
        df["pre_inner12_safe_slow_count_vs3_ge003"] = (
            (df[inner12_safe_cols].sub(df["beforeinfo_3_safe_start_exh_st"], axis=0)) >= 0.03
        ).sum(axis=1)

    if len(inner123_safe_cols) >= 3 and "beforeinfo_4_safe_start_exh_st" in df.columns:
        inner123_safe_avg = df[inner123_safe_cols].mean(axis=1)
        df["pre_4_vs_inner123_safe_start_exh_gap"] = (
            inner123_safe_avg - df["beforeinfo_4_safe_start_exh_st"]
        ).round(3)
        df["pre_inner123_safe_slow_count_vs4_ge003"] = (
            (df[inner123_safe_cols].sub(df["beforeinfo_4_safe_start_exh_st"], axis=0)) >= 0.03
        ).sum(axis=1)
        df["pre_inner123_safe_slow_count_vs4_ge005"] = (
            (df[inner123_safe_cols].sub(df["beforeinfo_4_safe_start_exh_st"], axis=0)) >= 0.05
        ).sum(axis=1)

    # 1頭の残り/飛び両対応の指標（生ST版）
    if all(c in df.columns for c in ["beforeinfo_1_start_exh_st", "beforeinfo_2_start_exh_st", "beforeinfo_3_start_exh_st", "beforeinfo_4_start_exh_st"]):
        df["pre_1_vs_best234_start_exh_gap"] = (
            df[["beforeinfo_2_start_exh_st", "beforeinfo_3_start_exh_st", "beforeinfo_4_start_exh_st"]].min(axis=1)
            - df["beforeinfo_1_start_exh_st"]
        ).round(3)

    # 1頭の残り/飛び両対応の指標（safe ST版）
    if all(c in df.columns for c in ["beforeinfo_1_safe_start_exh_st", "beforeinfo_2_safe_start_exh_st", "beforeinfo_3_safe_start_exh_st", "beforeinfo_4_safe_start_exh_st"]):
        df["pre_1_vs_best234_safe_start_exh_gap"] = (
            df[["beforeinfo_2_safe_start_exh_st", "beforeinfo_3_safe_start_exh_st", "beforeinfo_4_safe_start_exh_st"]].min(axis=1)
            - df["beforeinfo_1_safe_start_exh_st"]
        ).round(3)

    if all(c in df.columns for c in ["beforeinfo_1_exhibition_time", "beforeinfo_3_exhibition_time", "beforeinfo_4_exhibition_time"]):
        df["pre_1_vs_best34_exh_time_gap"] = (
            df[["beforeinfo_3_exhibition_time", "beforeinfo_4_exhibition_time"]].min(axis=1)
            - df["beforeinfo_1_exhibition_time"]
        ).round(3)

    # 同時最速フラグ（生ST版）
    if "pre_exh_fastest_boat" in df.columns and "pre_start_fastest_boat" in df.columns:
        df["pre_same_fastest_flag"] = (
            df["pre_exh_fastest_boat"].notna() &
            df["pre_start_fastest_boat"].notna() &
            df["pre_exh_fastest_boat"].eq(df["pre_start_fastest_boat"])
        ).astype(int)

    # 同時最速フラグ（safe ST版）
    if "pre_exh_fastest_boat" in df.columns and "pre_safe_start_fastest_boat" in df.columns:
        df["pre_same_safe_fastest_flag"] = (
            df["pre_exh_fastest_boat"].notna() &
            df["pre_safe_start_fastest_boat"].notna() &
            df["pre_exh_fastest_boat"].eq(df["pre_safe_start_fastest_boat"])
        ).astype(int)

    return df


# ======================
# オッズ系特徴量
# ======================

def add_odds_features(df: pd.DataFrame) -> pd.DataFrame:
    combo_cols = parse_odds_combo_cols(df.columns)
    if not combo_cols:
        return df

    ensure_numeric_cols(df, [c for c, _, _ in combo_cols])

    one_head_cols = [c for c, h, s in combo_cols if h == 1]
    non1_head_cols = [c for c, h, s in combo_cols if h != 1]
    head_cols_map: Dict[int, List[str]] = {boat: [c for c, h, s in combo_cols if h == boat] for boat in BOATS}

    if one_head_cols:
        df["market_exacta_1head_min_odds"] = df[one_head_cols].min(axis=1)
        df["market_exacta_1head_mean_odds"] = df[one_head_cols].mean(axis=1)
    if non1_head_cols:
        df["market_exacta_non1head_min_odds"] = df[non1_head_cols].min(axis=1)
        df["market_exacta_non1head_mean_odds"] = df[non1_head_cols].mean(axis=1)

    for boat in BOATS:
        cols = head_cols_map.get(boat, [])
        if cols:
            df[f"market_exacta_{boat}head_min_odds"] = df[cols].min(axis=1)
            df[f"market_exacta_{boat}head_mean_odds"] = df[cols].mean(axis=1)

    # 1-5, 1-6 は配当妙味確認用にそのまま持つ
    for sec in [5, 6]:
        col = f"odds2t_exacta_odds_1_{sec}"
        if col in df.columns:
            df[f"market_exacta_1_{sec}_odds"] = safe_to_numeric(df[col])
    cols_outer = [c for c in ["odds2t_exacta_odds_1_4", "odds2t_exacta_odds_1_5", "odds2t_exacta_odds_1_6"] if c in df.columns]
    if cols_outer:
        df["market_exacta_1_outer_min_odds"] = df[cols_outer].apply(pd.to_numeric, errors="coerce").min(axis=1)

    # 人気の偏り
    if {"market_exacta_1head_min_odds", "market_exacta_non1head_min_odds"}.issubset(df.columns):
        df["market_1head_bias_ratio"] = (df["market_exacta_non1head_min_odds"] / df["market_exacta_1head_min_odds"]).round(3)
        df["market_non1_vs_1head_gap"] = (df["market_exacta_non1head_min_odds"] - df["market_exacta_1head_min_odds"]).round(3)

    if {"market_exacta_3head_min_odds", "market_exacta_1head_min_odds"}.issubset(df.columns):
        df["market_3head_vs_1head_ratio"] = (df["market_exacta_1head_min_odds"] / df["market_exacta_3head_min_odds"]).round(3)
        df["market_3head_vs_1head_gap"] = (df["market_exacta_3head_min_odds"] - df["market_exacta_1head_min_odds"]).round(3)

    if {"market_exacta_4head_min_odds", "market_exacta_1head_min_odds"}.issubset(df.columns):
        df["market_4head_vs_1head_ratio"] = (df["market_exacta_1head_min_odds"] / df["market_exacta_4head_min_odds"]).round(3)
        df["market_4head_vs_1head_gap"] = (df["market_exacta_4head_min_odds"] - df["market_exacta_1head_min_odds"]).round(3)

    # 人気順位（最小オッズが小さいほど人気）
    head_min_cols = [f"market_exacta_{boat}head_min_odds" for boat in BOATS if f"market_exacta_{boat}head_min_odds" in df.columns]
    if head_min_cols:
        head_min_df = df[head_min_cols].copy()
        ranks = head_min_df.rank(axis=1, method="min", ascending=True)
        for boat in BOATS:
            src = f"market_exacta_{boat}head_min_odds"
            if src in ranks.columns:
                df[f"market_exacta_{boat}head_rank"] = ranks[src]

    return df


# ======================
# 安定板フラグ統合
# ======================

def unify_stable_board_flag(df: pd.DataFrame) -> pd.DataFrame:
    candidates = [c for c in [
        "racelist_stable_board_flag",
        "beforeinfo_stable_board_flag",
        "odds2t_stable_board_flag",
        "stable_board_flag",
    ] if c in df.columns]
    if not candidates:
        df["prerace_stable_board_flag"] = 0
        return df

    tmp = pd.DataFrame({c: safe_to_numeric(df[c]).fillna(0) for c in candidates})
    df["prerace_stable_board_flag"] = tmp.max(axis=1).astype(int)
    return df


# ======================
# サマリー
# ======================

def build_coverage(df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, object]] = []
    for col in df.columns:
        s = df[col]
        rows.append({
            "column": col,
            "non_null_count": int(s.notna().sum()),
            "non_null_rate": round(float(s.notna().mean()), 4),
            "dtype": str(s.dtype),
        })
    out = pd.DataFrame(rows).sort_values(["non_null_rate", "column"], ascending=[False, True])
    return out


def build_target_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    total = len(df)
    for col in ["is_1_head", "is_1_fly", "is_3_head", "is_4_head", "is_1_5", "is_1_6", "is_1_outer"]:
        if col not in df.columns:
            continue
        count = int(df[col].fillna(False).sum())
        rows.append({"target": col, "count": count, "rate": round(count / total, 4) if total else np.nan})
    if "winner_boat" in df.columns:
        vc = df["winner_boat"].value_counts(dropna=True).sort_index()
        for boat, count in vc.items():
            rows.append({"target": f"winner_{int(boat)}", "count": int(count), "rate": round(count / total, 4) if total else np.nan})
    return pd.DataFrame(rows)


# ======================
# メイン
# ======================

def main() -> None:
    if not os.path.exists(INPUT_FILE):
        raise FileNotFoundError(f"入力ファイルが見つかりません: {INPUT_FILE}")

    df = pd.read_csv(INPUT_FILE)
    df = add_target_columns(df)
    df = unify_stable_board_flag(df)
    df = add_racelist_strength_features(df)
    df = add_beforeinfo_features(df)
    df = add_odds_features(df)

    sort_cols = [c for c in ["date", "race_no"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols, na_position="last").reset_index(drop=True)

    df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

    coverage_df = build_coverage(df)
    coverage_df.to_csv(COVERAGE_FILE, index=False, encoding="utf-8-sig")

    target_df = build_target_summary(df)
    target_df.to_csv(TARGET_SUMMARY_FILE, index=False, encoding="utf-8-sig")

    print("=" * 100)
    print("事前予測用 master 作成完了")
    print("input:", INPUT_FILE)
    print("output:", OUTPUT_FILE)
    print("coverage:", COVERAGE_FILE)
    print("target summary:", TARGET_SUMMARY_FILE)
    print("rows:", len(df))
    print("=" * 100)


if __name__ == "__main__":
    main()
