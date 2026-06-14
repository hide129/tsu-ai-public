# -*- coding: utf-8 -*-
"""
津 odds2t daily CSV merge
------------------------------------------------------------
安全版:
  - asset側の venue も odds2t_venue にprefixする
  - 既存の *_dup 列を落としてから再mergeする
  - date/race_no の型を揃える
"""

import os
import glob
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DAILY_DIR = os.path.join(OUTPUT_DIR, "daily_odds2t")
MASTER_DIR = os.path.join(OUTPUT_DIR, "master")

os.makedirs(MASTER_DIR, exist_ok=True)

ODDS2T_MASTER_FILE = os.path.join(MASTER_DIR, "tsu_odds2t_master.csv")
JOINED_MASTER_FILE = os.path.join(MASTER_DIR, "tsu_master_with_all_assets.csv")

BASE_MASTER_CANDIDATES = [
    os.path.join(MASTER_DIR, "tsu_master_with_beforeinfo_racelist.csv"),
    os.path.join(MASTER_DIR, "tsu_master_with_beforeinfo.csv"),
    os.path.join(MASTER_DIR, "tsu_master.csv"),
]

KEY_COLS = ["date", "race_no"]
KEEP_AS_IS = set(KEY_COLS)  # venue も odds2t_venue にする


def normalize_keys(df):
    df = df.copy()
    if "date" in df.columns:
        df["date"] = df["date"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(8)
    if "race_no" in df.columns:
        df["race_no"] = pd.to_numeric(df["race_no"], errors="coerce").astype("Int64")
    return df


def drop_dup_columns(df):
    dup_cols = [c for c in df.columns if str(c).endswith("_dup")]
    if dup_cols:
        print(f"[CLEAN] remove duplicate columns: {len(dup_cols)}")
        df = df.drop(columns=dup_cols)
    return df


def build_odds2t_master():
    files = sorted(glob.glob(os.path.join(DAILY_DIR, "tsu_odds2t_*.csv")))
    print("対象 odds2t CSV数:", len(files))

    dfs = []
    for file_path in files:
        try:
            df = pd.read_csv(file_path)
            if len(df) > 0:
                dfs.append(df)
                print(f"[OK] {os.path.basename(file_path)} rows={len(df)}")
            else:
                print(f"[SKIP_EMPTY] {os.path.basename(file_path)}")
        except Exception as e:
            print(f"[READ_FAIL] {os.path.basename(file_path)} : {e}")

    if not dfs:
        print("odds2t 結合対象がありません")
        return None

    merged = pd.concat(dfs, ignore_index=True)
    merged = normalize_keys(merged)

    sort_cols = [c for c in ["date", "race_no"] if c in merged.columns]
    if sort_cols:
        merged = merged.sort_values(sort_cols, na_position="last")

    merged.to_csv(ODDS2T_MASTER_FILE, index=False, encoding="utf-8-sig")

    print("=" * 100)
    print("odds2t master 作成完了")
    print("rows:", len(merged))
    print("file:", ODDS2T_MASTER_FILE)
    return merged


def prefix_asset_columns(df_asset):
    rename_map = {}
    for col in df_asset.columns:
        if col not in KEEP_AS_IS:
            rename_map[col] = f"odds2t_{col}"
    return df_asset.rename(columns=rename_map)


def detect_base_master():
    for path in BASE_MASTER_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def join_with_base_master(df_asset):
    if df_asset is None:
        return

    base_master = detect_base_master()
    if not base_master:
        print("結合元 master が見つかりません")
        return

    print("base master:", base_master)
    df_base = pd.read_csv(base_master)
    df_base = normalize_keys(drop_dup_columns(df_base))
    df_asset = normalize_keys(prefix_asset_columns(df_asset))

    joined = df_base.merge(
        df_asset,
        on=KEY_COLS,
        how="left",
        suffixes=("", "_dup"),
    )
    joined = drop_dup_columns(joined)

    joined.to_csv(JOINED_MASTER_FILE, index=False, encoding="utf-8-sig")

    matched_rows = joined["odds2t_source_file"].notna().sum() if "odds2t_source_file" in joined.columns else 0

    print("=" * 100)
    print("odds2t 結合作成完了")
    print("rows:", len(joined))
    print("odds2t match rows:", int(matched_rows))
    print("file:", JOINED_MASTER_FILE)


def main():
    df_asset = build_odds2t_master()
    join_with_base_master(df_asset)


if __name__ == "__main__":
    main()
