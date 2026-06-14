import os
import glob
import re
import csv
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup

# ======================
# 設定
# ======================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_racelist")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DAILY_DIR = os.path.join(OUTPUT_DIR, "daily_racelist")
LOG_DIR = os.path.join(OUTPUT_DIR, "logs")

os.makedirs(DAILY_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

PARSE_LOG_PATH = os.path.join(LOG_DIR, "parse_racelist_log.csv")
VENUE = "tsu"


# ======================
# ログ出力
# ======================


def write_parse_log(row):
    file_exists = os.path.exists(PARSE_LOG_PATH)

    fieldnames = [
        "date",
        "race_no",
        "file_path",
        "status",
        "error_message",
        "logged_at",
    ]

    with open(PARSE_LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


# ======================
# 補助
# ======================


def clean_text(text):
    if text is None:
        return ""

    # parse_three_line_stats などで一度 float 化した値が、
    # 後段の parse_int_like に渡るケースがある。
    # 例: motor_no=28.0 -> clean_text(28.0) で落ちないようにする。
    try:
        if pd.isna(text):
            return ""
    except Exception:
        pass

    text = str(text)
    return text.replace("\xa0", " ").replace("\u3000", " ").strip()


def to_space_text(tag):
    if tag is None:
        return ""
    return clean_text(tag.get_text(" ", strip=True))


def parse_float_like(text):
    text = clean_text(text)
    if text in ["", "-", "--"]:
        return None
    text = text.replace(",", "")
    try:
        return float(text)
    except Exception:
        return None


def parse_int_like(text):
    if text is None:
        return None

    try:
        if pd.isna(text):
            return None
    except Exception:
        pass

    # 28.0 のような float が来たらそのまま int 化
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        try:
            return int(text)
        except Exception:
            return None

    text = clean_text(text)
    if text in ["", "-", "--"]:
        return None

    m = re.search(r"-?\d+", text)
    if not m:
        return None
    try:
        return int(m.group(0))
    except Exception:
        return None


def parse_age_text(text):
    text = clean_text(text)
    m = re.search(r"(\d+)歳", text)
    return int(m.group(1)) if m else None


def parse_weight_text(text):
    text = clean_text(text)
    m = re.search(r"([\d.]+)kg", text)
    return float(m.group(1)) if m else None


def extract_race_no_from_filename(file_path):
    basename = os.path.basename(file_path)

    m = re.search(r"_(\d+)_racelist\.html$", basename)
    if m:
        return int(m.group(1))

    m = re.search(r"_(\d+)\.html$", basename)
    if m:
        return int(m.group(1))

    m = re.search(r"(\d+)(?=\.html$)", basename)
    if m:
        return int(m.group(1))

    return None


def extract_title_meta(soup, race):
    title_box = soup.select_one("div.title16__add2020")
    if not title_box:
        return

    title_detail = title_box.select_one("h3.title16_titleDetail__add2020")
    if title_detail:
        raw = " ".join(title_detail.get_text(" ", strip=True).split())
        span = title_detail.find("span")
        distance_text = clean_text(span.get_text(strip=True)) if span else ""
        main_text = raw.replace(distance_text, "").strip() if distance_text else raw
        race["race_name"] = main_text if main_text else None
        race["race_distance_m"] = parse_int_like(distance_text.replace("m", "")) if distance_text else None

    labels = [clean_text(x.get_text(strip=True)) for x in title_box.select("div.title16_titleLabels__add2020 span")]
    labels = [x for x in labels if x]
    race["title_labels"] = "|".join(labels) if labels else None
    race["stable_board_flag"] = 1 if any("安定板使用" in x for x in labels) else 0


def is_racelist_page(soup):
    text = soup.get_text(" ", strip=True)
    if "出走表" not in text:
        return False
    if "全国" not in text or "当地" not in text:
        return False
    if "モーター" not in text or "ボート" not in text:
        return False
    if "平均ST" not in text or "ボートレーサー" not in text:
        return False
    return True


# ======================
# 1艇分パース
# ======================


def parse_profile_cell(cell):
    divs = cell.find_all("div", recursive=False)

    toban = None
    grade = None
    racer_name = None
    branch = None
    hometown = None
    age = None
    body_weight = None

    if len(divs) >= 1:
        txt = to_space_text(divs[0])
        m = re.search(r"(\d+)\s*/\s*([AB]\d)", txt)
        if m:
            toban = m.group(1)
            grade = m.group(2)

    if len(divs) >= 2:
        racer_name = clean_text(divs[1].get_text(strip=True))

    if len(divs) >= 3:
        third = to_space_text(divs[2])
        parts = [clean_text(x) for x in third.split() if clean_text(x)]
        if parts:
            loc = parts[0]
            if "/" in loc:
                branch, hometown = [clean_text(x) for x in loc.split("/", 1)]
        if len(parts) >= 2:
            age = parse_age_text(parts[1])
            body_weight = parse_weight_text(parts[1])

    return {
        "toban": toban,
        "grade": grade,
        "racer": racer_name,
        "branch": branch,
        "hometown": hometown,
        "age": age,
        "body_weight": body_weight,
    }


def parse_f_l_avgst(cell):
    lines = [clean_text(x) for x in cell.get_text("\n", strip=True).splitlines() if clean_text(x)]
    f_count = None
    l_count = None
    avg_st = None
    if len(lines) >= 1:
        m = re.search(r"F(\d+)", lines[0])
        if m:
            f_count = int(m.group(1))
    if len(lines) >= 2:
        m = re.search(r"L(\d+)", lines[1])
        if m:
            l_count = int(m.group(1))
    if len(lines) >= 3:
        avg_st = parse_float_like(lines[2])
    return f_count, l_count, avg_st


def parse_three_line_stats(cell):
    lines = [clean_text(x) for x in cell.get_text("\n", strip=True).splitlines() if clean_text(x)]
    a = parse_float_like(lines[0]) if len(lines) >= 1 else None
    b = parse_float_like(lines[1]) if len(lines) >= 2 else None
    c = parse_float_like(lines[2]) if len(lines) >= 3 else None
    return a, b, c


def parse_series_triplet(cells):
    race_no_text = to_space_text(cells[0]) if len(cells) >= 1 else ""
    course_text = to_space_text(cells[1]) if len(cells) >= 2 else ""
    st_text = to_space_text(cells[2]) if len(cells) >= 3 else ""
    finish_text = to_space_text(cells[3]) if len(cells) >= 4 else ""

    return {
        "race_no": race_no_text if race_no_text else None,
        "course": course_text if course_text else None,
        "st": parse_float_like(st_text.replace(".", "0.") if st_text.startswith(".") else st_text),
        "finish": finish_text if finish_text else None,
    }


def parse_boat_tbody(tbody, race):
    rows = tbody.find_all("tr", recursive=False)
    if len(rows) < 4:
        return

    r1 = rows[0].find_all("td", recursive=False)
    r2 = rows[1].find_all("td", recursive=False)
    r3 = rows[2].find_all("td", recursive=False)
    r4 = rows[3].find_all("td", recursive=False)

    if len(r1) < 9:
        return

    boat = clean_text(r1[0].get_text(strip=True)).replace("１", "1").replace("２", "2").replace("３", "3").replace("４", "4").replace("５", "5").replace("６", "6")
    if boat not in ["1", "2", "3", "4", "5", "6"]:
        return

    profile = parse_profile_cell(r1[2])
    f_count, l_count, avg_st = parse_f_l_avgst(r1[3])
    nat_win, nat_2ren, nat_3ren = parse_three_line_stats(r1[4])
    local_win, local_2ren, local_3ren = parse_three_line_stats(r1[5])
    motor_no, motor_2ren, motor_3ren = parse_three_line_stats(r1[6])
    boat_no, boat_2ren, boat_3ren = parse_three_line_stats(r1[7])

    race[f"{boat}_toban"] = profile["toban"]
    race[f"{boat}_grade"] = profile["grade"]
    race[f"{boat}_racer"] = profile["racer"]
    race[f"{boat}_branch"] = profile["branch"]
    race[f"{boat}_hometown"] = profile["hometown"]
    race[f"{boat}_age"] = profile["age"]
    race[f"{boat}_weight"] = profile["body_weight"]

    race[f"{boat}_f_count"] = f_count
    race[f"{boat}_l_count"] = l_count
    race[f"{boat}_avg_st"] = avg_st

    race[f"{boat}_national_win_rate"] = nat_win
    race[f"{boat}_national_2ren_rate"] = nat_2ren
    race[f"{boat}_national_3ren_rate"] = nat_3ren

    race[f"{boat}_local_win_rate"] = local_win
    race[f"{boat}_local_2ren_rate"] = local_2ren
    race[f"{boat}_local_3ren_rate"] = local_3ren

    race[f"{boat}_motor_no"] = parse_int_like(motor_no)
    race[f"{boat}_motor_2ren_rate"] = motor_2ren
    race[f"{boat}_motor_3ren_rate"] = motor_3ren

    race[f"{boat}_boat_no"] = parse_int_like(boat_no)
    race[f"{boat}_boat_2ren_rate"] = boat_2ren
    race[f"{boat}_boat_3ren_rate"] = boat_3ren

    # 今節成績（最大14枠）
    # row1=レースNo, row2=進入, row3=ST, row4=着順
    series_r1 = r1[9:-1] if len(r1) > 10 else []
    series_r2 = r2[:] if len(r2) > 0 else []
    series_r3 = r3[:] if len(r3) > 0 else []
    series_r4 = r4[:] if len(r4) > 0 else []

    slot_count = max(len(series_r1), len(series_r2), len(series_r3), len(series_r4))
    non_empty_slots = 0

    for idx in range(slot_count):
        cells = [
            series_r1[idx] if idx < len(series_r1) else None,
            series_r2[idx] if idx < len(series_r2) else None,
            series_r3[idx] if idx < len(series_r3) else None,
            series_r4[idx] if idx < len(series_r4) else None,
        ]
        triplet = parse_series_triplet(cells)
        slot_no = idx + 1
        if any(v not in [None, ""] for v in triplet.values()):
            non_empty_slots += 1
        race[f"{boat}_series{slot_no:02}_race_no"] = triplet["race_no"]
        race[f"{boat}_series{slot_no:02}_course"] = triplet["course"]
        race[f"{boat}_series{slot_no:02}_st"] = triplet["st"]
        race[f"{boat}_series{slot_no:02}_finish"] = triplet["finish"]

    race[f"{boat}_series_count"] = non_empty_slots


# ======================
# 1ファイルパース
# ======================


def parse_one_file(file_path, date_str):
    with open(file_path, encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    if not is_racelist_page(soup):
        raise ValueError("出走表ページではないHTML")

    race = {
        "date": date_str,
        "venue": VENUE,
        "race_no": extract_race_no_from_filename(file_path),
        "race_title": soup.title.text.strip() if soup.title else "",
        "source_file": os.path.basename(file_path),
        "parse_status": "success",
    }

    extract_title_meta(soup, race)

    # メインテーブル候補
    target_table = None
    for table in soup.find_all("table"):
        header_text = " ".join(table.get_text(" ", strip=True).split())
        if (
            "全国" in header_text and
            "当地" in header_text and
            "モーター" in header_text and
            "ボート" in header_text and
            "平均ST" in header_text and
            "ボートレーサー" in header_text
        ):
            target_table = table
            break

    if target_table is None:
        raise ValueError("出走表メインテーブルが見つかりません")

    tbodies = target_table.find_all("tbody", recursive=False)
    if not tbodies:
        raise ValueError("出走表の艇別tbodyが見つかりません")

    for tbody in tbodies:
        parse_boat_tbody(tbody, race)

    return race


# ======================
# 1日分パース
# ======================


def parse_one_day(date_dir):
    date_str = os.path.basename(date_dir)
    files = sorted(glob.glob(os.path.join(date_dir, "*.html")))

    if not files:
        print(f"[SKIP] {date_str} HTMLなし")
        return

    rows = []
    print("=" * 100)
    print(f"[PARSE_START] racelist {date_str} files={len(files)}")

    for file_path in files:
        race_no = extract_race_no_from_filename(file_path)
        try:
            row = parse_one_file(file_path, date_str)
            rows.append(row)

            write_parse_log({
                "date": date_str,
                "race_no": race_no,
                "file_path": file_path,
                "status": "success",
                "error_message": "",
                "logged_at": datetime.now().isoformat(timespec="seconds"),
            })
        except Exception as e:
            print(f"[PARSE_FAIL] {os.path.basename(file_path)} : {e}")
            write_parse_log({
                "date": date_str,
                "race_no": race_no,
                "file_path": file_path,
                "status": "failed",
                "error_message": str(e),
                "logged_at": datetime.now().isoformat(timespec="seconds"),
            })

    if not rows:
        print(f"[NO_ROWS] {date_str} 有効データなし")
        return

    df = pd.DataFrame(rows)
    if "race_no" in df.columns:
        df = df.sort_values(["date", "race_no"], na_position="last")

    output_file = os.path.join(DAILY_DIR, f"tsu_racelist_{date_str}.csv")
    df.to_csv(output_file, index=False, encoding="utf-8-sig")
    print(f"[PARSE_DONE] racelist {date_str} rows={len(df)} -> {output_file}")


# ======================
# 全日処理
# ======================


def main():
    date_dirs = sorted(
        d for d in glob.glob(os.path.join(DATA_DIR, "*"))
        if os.path.isdir(d)
    )

    print("対象日数:", len(date_dirs))

    for date_dir in date_dirs:
        parse_one_day(date_dir)

    print("=" * 100)
    print("出走表 全日パース完了")
    print("daily:", DAILY_DIR)
    print("log:", PARSE_LOG_PATH)


if __name__ == "__main__":
    main()