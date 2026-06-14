# -*- coding: utf-8 -*-
"""
津 beforeinfo daily CSV merge
------------------------------------------------------------
安全版:
  - asset側の venue も beforeinfo_venue にprefixする
  - 既存の *_dup 列を落としてから再mergeする
  - date/race_no の型を揃える
"""

import os
import glob
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DAILY_DIR = os.path.join(OUTPUT_DIR, "daily_beforeinfo")
MASTER_DIR = os.path.join(OUTPUT_DIR, "master")

os.makedirs(MASTER_DIR, exist_ok=True)

BEFOREINFO_MASTER_FILE = os.path.join(MASTER_DIR, "tsu_beforeinfo_master.csv")
RESULT_MASTER_FILE = os.path.join(MASTER_DIR, "tsu_master.csv")
JOINED_MASTER_FILE = os.path.join(MASTER_DIR, "tsu_master_with_beforeinfo.csv")

KEY_COLS = ["date", "race_no"]
KEEP_AS_IS = set(KEY_COLS)  # venue も beforeinfo_venue にする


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


def build_beforeinfo_master():
    files = sorted(glob.glob(os.path.join(DAILY_DIR, "tsu_beforeinfo_*.csv")))
    print("対象 beforeinfo CSV数:", len(files))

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
        print("beforeinfo 結合対象がありません")
        return None

    merged = pd.concat(dfs, ignore_index=True)
    merged = normalize_keys(merged)

    sort_cols = [c for c in ["date", "race_no"] if c in merged.columns]
    if sort_cols:
        merged = merged.sort_values(sort_cols, na_position="last")

    merged.to_csv(BEFOREINFO_MASTER_FILE, index=False, encoding="utf-8-sig")

    print("=" * 100)
    print("beforeinfo master 作成完了")
    print("rows:", len(merged))
    print("file:", BEFOREINFO_MASTER_FILE)
    return merged


def prefix_beforeinfo_columns(df_beforeinfo):
    rename_map = {}
    for col in df_beforeinfo.columns:
        if col not in KEEP_AS_IS:
            rename_map[col] = f"beforeinfo_{col}"
    return df_beforeinfo.rename(columns=rename_map)


def join_with_result_master(df_beforeinfo):
    if df_beforeinfo is None:
        return

    if not os.path.exists(RESULT_MASTER_FILE):
        print("result master が見つかりません:", RESULT_MASTER_FILE)
        return

    df_result = pd.read_csv(RESULT_MASTER_FILE)
    df_result = normalize_keys(drop_dup_columns(df_result))
    df_beforeinfo = normalize_keys(prefix_beforeinfo_columns(df_beforeinfo))

    joined = df_result.merge(
        df_beforeinfo,
        on=KEY_COLS,
        how="left",
        suffixes=("", "_dup"),
    )
    joined = drop_dup_columns(joined)

    joined.to_csv(JOINED_MASTER_FILE, index=False, encoding="utf-8-sig")

    matched_rows = joined["beforeinfo_source_file"].notna().sum() if "beforeinfo_source_file" in joined.columns else 0

    print("=" * 100)
    print("result master との結合作成完了")
    print("rows:", len(joined))
    print("beforeinfo match rows:", int(matched_rows))
    print("file:", JOINED_MASTER_FILE)


def main():
    df_beforeinfo = build_beforeinfo_master()
    join_with_result_master(df_beforeinfo)


if __name__ == "__main__":
    main()
