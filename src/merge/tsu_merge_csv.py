import os
import glob
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DAILY_DIR = os.path.join(OUTPUT_DIR, "daily")
MASTER_DIR = os.path.join(OUTPUT_DIR, "master")

os.makedirs(MASTER_DIR, exist_ok=True)

MASTER_FILE = os.path.join(MASTER_DIR, "tsu_master.csv")

def main():
    files = sorted(glob.glob(os.path.join(DAILY_DIR, "tsu_*.csv")))

    print("対象CSV数:", len(files))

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
        print("結合対象がありません")
        return

    merged = pd.concat(dfs, ignore_index=True)

    sort_cols = [c for c in ["date", "race_no"] if c in merged.columns]
    if sort_cols:
        merged = merged.sort_values(sort_cols, na_position="last")

    merged.to_csv(MASTER_FILE, index=False, encoding="utf-8-sig")

    print("=" * 100)
    print("統合CSV作成完了")
    print("rows:", len(merged))
    print("file:", MASTER_FILE)

if __name__ == "__main__":
    main()