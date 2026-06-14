# -*- coding: utf-8 -*-
"""
津 結果HTML 日別スキップ対応 parse
------------------------------------------------------------
既存の tsu_parse_all.py は触らず、同じフォルダに置いて使うラッパー版。

動き:
  - data/tsu/YYYYMMDD/ 内のHTMLが、その日の daily CSV より新しければparse
  - HTML更新がなければ、その日付はスキップ
  - --force で全日付を強制parse
  - --date YYYYMMDD で対象日を限定

出力:
  output/daily/tsu_YYYYMMDD.csv
"""

from __future__ import annotations

import argparse
import glob
import os
from datetime import datetime

import tsu_parse_all as base


def parse_args():
    p = argparse.ArgumentParser(description="津 結果HTMLを日別更新チェック付きでparseします。")
    p.add_argument("--date", default="", help="対象日 YYYYMMDD。指定時はその日のみ処理。")
    p.add_argument("--force", action="store_true", help="更新日時に関係なく強制parse。")
    return p.parse_args()


def daily_output_path(date_str: str) -> str:
    return os.path.join(base.DAILY_DIR, f"tsu_{date_str}.csv")


def newest_mtime(paths):
    mtimes = []
    for path in paths:
        try:
            mtimes.append(os.path.getmtime(path))
        except OSError:
            pass
    return max(mtimes) if mtimes else None


def should_parse_day(date_dir: str, force: bool = False):
    date_str = os.path.basename(date_dir)
    files = sorted(glob.glob(os.path.join(date_dir, "*.html")))
    out_csv = daily_output_path(date_str)

    if force:
        return True, "force"
    if not files:
        return False, "no_html"
    if not os.path.exists(out_csv):
        return True, "daily_missing"

    newest_html = newest_mtime(files)
    csv_mtime = os.path.getmtime(out_csv)
    if newest_html is not None and newest_html > csv_mtime:
        return True, "html_newer"
    return False, "unchanged"


def main():
    args = parse_args()
    date_dirs = sorted(d for d in glob.glob(os.path.join(base.DATA_DIR, "*")) if os.path.isdir(d))

    if args.date:
        target_dir = os.path.join(base.DATA_DIR, str(args.date))
        date_dirs = [target_dir] if os.path.isdir(target_dir) else []

    print("対象日数:", len(date_dirs))
    print("mode: daily-skip parse result")
    print("force:", bool(args.force))

    parsed = 0
    skipped = 0

    for date_dir in date_dirs:
        date_str = os.path.basename(date_dir)
        do_parse, reason = should_parse_day(date_dir, force=bool(args.force))
        if not do_parse:
            skipped += 1
            print(f"[SKIP_DAY] {date_str} reason={reason}")
            continue

        parsed += 1
        print(f"[RUN_DAY] {date_str} reason={reason}")
        base.parse_one_day(date_dir)

    print("=" * 100)
    print("結果HTML 日別スキップparse完了")
    print("parsed_days:", parsed)
    print("skipped_days:", skipped)
    print("daily:", base.DAILY_DIR)
    print("log:", base.PARSE_LOG_PATH)


if __name__ == "__main__":
    main()
