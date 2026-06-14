from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from bs4 import BeautifulSoup

from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs
import time
import random
import os
import csv

# ======================
# 設定
# ======================

END_DATE = "20230310"
DAYS = 120

JCD = "09"

COLLECT_RACERESULT = True
COLLECT_RACELIST = True
COLLECT_ODDS2T = True
COLLECT_BEFOREINFO = True
COLLECT_ODDS3T = False  # 3連単
COLLECT_ODDSK = False    # 拡連複

SKIP_EXISTING = True
MAX_RETRY_PER_RACE = 2

ELEMENT_WAIT = 15
PAGE_LOAD_TIMEOUT = 40

BASE_URL = "https://www.boatrace.jp"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

RESULT_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu")
RACELIST_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_racelist")
ODDS2T_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_odds2t")
BEFOREINFO_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_beforeinfo")
ODDS3T_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_odds3t")
ODDSK_DATA_DIR = os.path.join(BASE_DIR, "data", "tsu_oddsk")

OUTPUT_DIR = os.path.join(BASE_DIR, "output")
LOG_DIR = os.path.join(OUTPUT_DIR, "logs")
FAILED_RESULT_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html")
FAILED_RACELIST_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html_racelist")
FAILED_ODDS2T_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html_odds2t")
FAILED_BEFOREINFO_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html_beforeinfo")
FAILED_ODDS3T_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html_odds3t")
FAILED_ODDSK_HTML_DIR = os.path.join(OUTPUT_DIR, "failed_html_oddsk")

for d in [
    RESULT_DATA_DIR,
    RACELIST_DATA_DIR,
    ODDS2T_DATA_DIR,
    ODDS3T_DATA_DIR,
    ODDSK_DATA_DIR,
    BEFOREINFO_DATA_DIR,
    OUTPUT_DIR,
    LOG_DIR,
    FAILED_RESULT_HTML_DIR,
    FAILED_RACELIST_HTML_DIR,
    FAILED_ODDS2T_HTML_DIR,
    FAILED_ODDS3T_HTML_DIR,
    FAILED_ODDSK_HTML_DIR,
    FAILED_BEFOREINFO_HTML_DIR,
]:
    os.makedirs(d, exist_ok=True)

RESULT_LOG_PATH = os.path.join(LOG_DIR, "collect_log.csv")
RACELIST_LOG_PATH = os.path.join(LOG_DIR, "collect_racelist_log.csv")
ODDS2T_LOG_PATH = os.path.join(LOG_DIR, "collect_odds2t_log.csv")
BEFOREINFO_LOG_PATH = os.path.join(LOG_DIR, "collect_beforeinfo_log.csv")
ODDS3T_LOG_PATH = os.path.join(LOG_DIR, "collect_odds3t_log.csv")
ODDSK_LOG_PATH = os.path.join(LOG_DIR, "collect_oddsk_log.csv")

ASSET_CONFIG = {
    "raceresult": {
        "collect_flag_name": "COLLECT_RACERESULT",
        "data_dir": RESULT_DATA_DIR,
        "failed_dir": FAILED_RESULT_HTML_DIR,
        "log_path": RESULT_LOG_PATH,
        "suffix": "",
    },
    "racelist": {
        "collect_flag_name": "COLLECT_RACELIST",
        "data_dir": RACELIST_DATA_DIR,
        "failed_dir": FAILED_RACELIST_HTML_DIR,
        "log_path": RACELIST_LOG_PATH,
        "suffix": "_racelist",
    },
    "odds3t": {
        "collect_flag_name": "COLLECT_ODDS3T",
        "data_dir": ODDS3T_DATA_DIR,
        "failed_dir": FAILED_ODDS3T_HTML_DIR,
        "log_path": ODDS3T_LOG_PATH,
        "suffix": "_odds3t",
    },
    "oddsk": {
        "collect_flag_name": "COLLECT_ODDSK",
        "data_dir": ODDSK_DATA_DIR,
        "failed_dir": FAILED_ODDSK_HTML_DIR,
        "log_path": ODDSK_LOG_PATH,
        "suffix": "_oddsk",
    },
    "odds2t": {
        "collect_flag_name": "COLLECT_ODDS2T",
        "data_dir": ODDS2T_DATA_DIR,
        "failed_dir": FAILED_ODDS2T_HTML_DIR,
        "log_path": ODDS2T_LOG_PATH,
        "suffix": "_odds2t",
    },
    "beforeinfo": {
        "collect_flag_name": "COLLECT_BEFOREINFO",
        "data_dir": BEFOREINFO_DATA_DIR,
        "failed_dir": FAILED_BEFOREINFO_HTML_DIR,
        "log_path": BEFOREINFO_LOG_PATH,
        "suffix": "_before",
    },
}


# ======================
# 人間っぽい待機
# ======================

def human_wait(a=1.2, b=3.0):
    time.sleep(random.uniform(a, b))


# ======================
# 日付生成
# ======================

def generate_target_dates(end_date_str, days):
    end_date = datetime.strptime(end_date_str, "%Y%m%d")
    start_date = end_date - timedelta(days=days - 1)

    dates = []
    current = start_date
    while current <= end_date:
        dates.append(current.strftime("%Y%m%d"))
        current += timedelta(days=1)

    return dates


# ======================
# HTML判定
# ======================

def soup_from_html(html):
    return BeautifulSoup(html or "", "html.parser")


def normalize_text(html):
    try:
        return " ".join(soup_from_html(html).get_text(" ", strip=True).split())
    except Exception:
        return html or ""


def get_active_tab_text(soup, selector):
    active = soup.select_one(selector)
    if not active:
        return ""
    return " ".join(active.get_text(" ", strip=True).split())


def is_raceresult_html(html):
    text = normalize_text(html)
    return (
        "ボートレーサー" in text and
        "スタート情報" in text and
        "勝式" in text
    )


def has_beforeinfo_main_table(soup):
    for table in soup.find_all("table"):
        header_text = " ".join(table.get_text(" ", strip=True).split())
        if (
            ("展示 タイム" in header_text or "展示タイム" in header_text) and
            "チルト" in header_text and
            "前走成績" in header_text and
            "体重" in header_text
        ):
            return True
    return False


def has_start_display_block(soup):
    title_ok = False
    for table in soup.find_all("table"):
        txt = " ".join(table.get_text(" ", strip=True).split())
        if "スタート展示" in txt and "コース" in txt and "並び" in txt and "ST" in txt:
            title_ok = True
            break

    times = soup.select("div.table1_boatImage1 span.table1_boatImage1Time")
    return title_ok and len(times) >= 6


def has_weather_block(soup):
    weather = soup.select_one("div.weather1")
    if not weather:
        return False
    txt = " ".join(weather.get_text(" ", strip=True).split())
    return (
        "水面気象情報" in txt and
        "気温" in txt and
        "風速" in txt and
        "水温" in txt and
        "波高" in txt
    )


def is_beforeinfo_html(html):
    soup = soup_from_html(html)
    text = normalize_text(html)
    active_text = get_active_tab_text(soup, "div.tab3 ul.tab3_tabs li.is-active")

    return (
        (("直前情報" in text) or ("直前情報" in active_text)) and
        has_beforeinfo_main_table(soup) and
        has_start_display_block(soup)
    ) or (
        ("直前情報" in active_text) and
        has_start_display_block(soup) and
        has_weather_block(soup)
    )


def is_racelist_html(html):
    soup = soup_from_html(html)
    text = normalize_text(html)
    active_text = get_active_tab_text(soup, "div.tab3 ul.tab3_tabs li.is-active")

    has_main_table = False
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
            has_main_table = True
            break

    return (
        (("出走表" in text) or ("出走表" in active_text)) and
        has_main_table
    )


def is_odds2t_html(html):
    soup = soup_from_html(html)
    text = normalize_text(html)
    top_active = get_active_tab_text(soup, "div.tab3 ul.tab3_tabs li.is-active")
    sub_active = get_active_tab_text(soup, "div.tab4 ul.tab4_tabs li.is-active")
    odds_points = soup.select("td.oddsPoint")

    return (
        (("オッズ" in text) or ("オッズ" in top_active)) and
        (("2連単・2連複" in text) or ("2連単・2連複" in sub_active)) and
        "締切時オッズ" in text and
        "2連単オッズ" in text and
        "2連複オッズ" in text and
        len(odds_points) >= 20
    )
def get_page_title_text(soup):
    return " ".join((soup.title.text if soup.title else "").split())


def get_odds_active_subtab_text(soup):
    """
    オッズのサブタブ active 文言を取る。
    重要:
    3連単ページにもタブ一覧として「拡連複」の文字が含まれるため、
    ページ全体textだけで判定しない。
    """
    return get_active_tab_text(soup, "div.tab4 ul.tab4_tabs li.is-active")


def is_odds3t_html(html):
    soup = soup_from_html(html)
    text = normalize_text(html)
    top_active = get_active_tab_text(soup, "div.tab3 ul.tab3_tabs li.is-active")
    sub_active = get_odds_active_subtab_text(soup)
    title_text = get_page_title_text(soup)
    odds_points = soup.select("td.oddsPoint")

    # 明確に拡連複なら拒否
    if "オッズ（拡連複）" in title_text:
        return False
    if "拡連複" in sub_active and "3連単" not in sub_active:
        return False

    title_ok = "オッズ（3連単）" in title_text
    active_ok = "3連単" in sub_active

    return (
        (("オッズ" in text) or ("オッズ" in top_active))
        and (title_ok or active_ok)
        and "締切時オッズ" in text
        and len(odds_points) >= 80
    )


def is_oddsk_html(html):
    soup = soup_from_html(html)
    text = normalize_text(html)
    top_active = get_active_tab_text(soup, "div.tab3 ul.tab3_tabs li.is-active")
    sub_active = get_odds_active_subtab_text(soup)
    title_text = get_page_title_text(soup)
    odds_points = soup.select("td.oddsPoint")

    # 明確に3連単なら拒否
    if "オッズ（3連単）" in title_text:
        return False
    if "3連単" in sub_active and "拡連複" not in sub_active:
        return False

    title_ok = "オッズ（拡連複）" in title_text
    active_ok = "拡連複" in sub_active

    return (
        (("オッズ" in text) or ("オッズ" in top_active))
        and (title_ok or active_ok)
        and "締切時オッズ" in text
        and len(odds_points) >= 10
    )

def is_existing_asset_valid(asset_name, file_path):
    if not os.path.exists(file_path):
        return False

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            html = f.read()
    except Exception:
        return False

    if len(html) <= 1000:
        return False

    if asset_name == "raceresult":
        return is_raceresult_html(html)
    if asset_name == "racelist":
        return is_racelist_html(html)
    if asset_name == "odds2t":
        return is_odds2t_html(html)
    if asset_name == "beforeinfo":
        return is_beforeinfo_html(html)
    if asset_name == "odds3t":
        return is_odds3t_html(html)
    if asset_name == "oddsk":
        return is_oddsk_html(html)
    return False


# ======================
# セッション切れ判定
# ======================

def is_session_error_message(e):
    msg = str(e).lower()
    return (
        "invalid session id" in msg or
        "session deleted because of page crash" in msg or
        "chrome not reachable" in msg or
        "disconnected:" in msg or
        "target window already closed" in msg
    )


# ======================
# ログ出力
# ======================

def write_asset_log(log_path, row):
    file_exists = os.path.exists(log_path)

    fieldnames = [
        "date",
        "race",
        "status",
        "file_path",
        "url",
        "title",
        "html_size",
        "attempt",
        "error_message",
        "logged_at",
    ]

    with open(log_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def write_log(asset_name, row):
    write_asset_log(ASSET_CONFIG[asset_name]["log_path"], row)


# ======================
# driver起動
# ======================

def create_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    return driver


def restart_driver():
    driver = create_driver()
    wait = WebDriverWait(driver, ELEMENT_WAIT)
    driver.get(BASE_URL)
    human_wait(2, 4)
    return driver, wait


# ======================
# クリック補助
# ======================

def safe_click(driver, element):
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
    human_wait(0.5, 1.2)
    try:
        element.click()
    except Exception:
        driver.execute_script("arguments[0].click();", element)


# ======================
# URL解析
# ======================

def get_link_params(href):
    if not href:
        return None, {}

    parsed = urlparse(href)
    path = parsed.path
    query = parse_qs(parsed.query)

    normalized = {}
    for k, v in query.items():
        normalized[k] = v[0] if v else ""

    return path, normalized


# ======================
# リンク探索
# ======================

def find_tsu_resultlist_link(driver, date_str):
    anchors = driver.find_elements(By.TAG_NAME, "a")

    for a in anchors:
        try:
            href = a.get_attribute("href")
            path, params = get_link_params(href)
            if not path:
                continue

            if (
                "/owpc/pc/race/resultlist" in path and
                params.get("jcd") == JCD and
                params.get("hd") == date_str
            ):
                return a
        except Exception:
            continue

    return None


def find_race_link(driver, path_keyword, date_str, race_no, selector=None, text_contains=None):
    race_no_str = str(race_no)
    elements = driver.find_elements(By.CSS_SELECTOR, selector) if selector else driver.find_elements(By.TAG_NAME, "a")

    for a in elements:
        try:
            href = a.get_attribute("href")
            path, params = get_link_params(href)
            txt = " ".join((a.text or "").split())
            if not path:
                continue
            if path_keyword not in path:
                continue
            if params.get("jcd") != JCD or params.get("hd") != date_str or params.get("rno") != race_no_str:
                continue
            if text_contains and text_contains not in txt:
                continue
            return a
        except Exception:
            continue

    return None


def find_raceresult_link(driver, date_str, race_no):
    return find_race_link(
        driver,
        "/owpc/pc/race/raceresult",
        date_str,
        race_no,
        selector='a[href*="/owpc/pc/race/raceresult"]'
    )


def find_racelist_tab_link(driver, date_str, race_no):
    return find_race_link(
        driver,
        "/owpc/pc/race/racelist",
        date_str,
        race_no,
        selector='div.tab3 ul.tab3_tabs a[href*="/owpc/pc/race/racelist"]'
    )


def find_beforeinfo_tab_link(driver, date_str, race_no):
    return find_race_link(
        driver,
        "/owpc/pc/race/beforeinfo",
        date_str,
        race_no,
        selector='div.tab3 ul.tab3_tabs a[href*="/owpc/pc/race/beforeinfo"]'
    )


def find_odds_top_tab_link(driver, date_str, race_no):
    return find_race_link(
        driver,
        "/owpc/pc/race/odds",
        date_str,
        race_no,
        selector='div.tab3 ul.tab3_tabs a[href*="/owpc/pc/race/odds"]',
        text_contains="オッズ"
    )


def find_odds2t_subtab_link(driver):
    links = driver.find_elements(By.CSS_SELECTOR, "div.tab4 ul.tab4_tabs a")
    for a in links:
        try:
            txt = " ".join((a.text or "").split())
            if "2連単・2連複" in txt:
                return a
        except Exception:
            continue
    return None


def is_odds2t_subtab_active(driver):
    try:
        active = driver.find_element(By.CSS_SELECTOR, "div.tab4 ul.tab4_tabs li.is-active")
        txt = " ".join((active.text or "").split())
        return "2連単・2連複" in txt
    except Exception:
        return False


def find_odds_subtab_link_by_text(driver, target_text):
    links = driver.find_elements(By.CSS_SELECTOR, "div.tab4 ul.tab4_tabs a")
    for a in links:
        try:
            txt = " ".join((a.text or "").split())
            if target_text in txt:
                return a
        except Exception:
            continue
    return None


def is_odds_subtab_active(driver, target_text):
    try:
        active = driver.find_element(By.CSS_SELECTOR, "div.tab4 ul.tab4_tabs li.is-active")
        txt = " ".join((active.text or "").split())
        return target_text in txt
    except Exception:
        return False


# ======================
# 画面遷移
# ======================

def open_tsu_result_list(driver, wait, date_str):
    day_url = f"{BASE_URL}/owpc/pc/race/index?hd={date_str}"
    driver.get(day_url)
    human_wait(2, 4)

    link = wait.until(lambda d: find_tsu_resultlist_link(d, date_str))
    if link is None:
        raise Exception("津の結果一覧リンクが見つかりません")

    safe_click(driver, link)
    human_wait(2, 4)


def open_race_result(driver, wait, date_str, race_no):
    if is_raceresult_html(driver.page_source):
        current_url = driver.current_url or ""
        if "/owpc/pc/race/raceresult" in current_url and f"rno={race_no}" in current_url and f"hd={date_str}" in current_url and f"jcd={JCD}" in current_url:
            return

    link = wait.until(lambda d: find_raceresult_link(d, date_str, race_no))
    if link is None:
        raise Exception(f"{race_no}R の結果リンクが見つかりません")

    safe_click(driver, link)
    human_wait(2, 4)
    wait.until(lambda d: is_raceresult_html(d.page_source))


def open_racelist_from_race_page(driver, wait, date_str, race_no):
    if is_racelist_html(driver.page_source) and "/racelist" in (driver.current_url or ""):
        return

    link = wait.until(lambda d: find_racelist_tab_link(d, date_str, race_no))
    if link is None:
        raise Exception(f"{race_no}R の出走表タブが見つかりません")

    safe_click(driver, link)
    human_wait(2, 4)
    wait.until(lambda d: "/racelist" in (d.current_url or ""))
    wait.until(lambda d: is_racelist_html(d.page_source))


def open_odds2t_from_race_page(driver, wait, date_str, race_no):
    if is_odds2t_html(driver.page_source):
        return

    top_link = wait.until(lambda d: find_odds_top_tab_link(d, date_str, race_no))
    if top_link is None:
        raise Exception(f"{race_no}R のオッズタブが見つかりません")

    safe_click(driver, top_link)
    human_wait(2, 4)
    wait.until(lambda d: "/owpc/pc/race/odds" in (d.current_url or ""))

    if not is_odds2t_subtab_active(driver):
        sub_link = wait.until(lambda d: find_odds2t_subtab_link(d))
        if sub_link is None:
            raise Exception(f"{race_no}R の2連単・2連複サブタブが見つかりません")
        safe_click(driver, sub_link)
        human_wait(2, 4)

    wait.until(lambda d: is_odds2t_html(d.page_source))

def open_odds3t_from_race_page(driver, wait, date_str, race_no):
    if is_odds3t_html(driver.page_source):
        return

    top_link = wait.until(lambda d: find_odds_top_tab_link(d, date_str, race_no))
    if top_link is None:
        raise Exception(f"{race_no}R のオッズタブが見つかりません")

    safe_click(driver, top_link)
    human_wait(2, 4)
    wait.until(lambda d: "/owpc/pc/race/odds" in (d.current_url or ""))

    if not is_odds_subtab_active(driver, "3連単"):
        sub_link = wait.until(lambda d: find_odds_subtab_link_by_text(d, "3連単"))
        if sub_link is None:
            raise Exception(f"{race_no}R の3連単サブタブが見つかりません")
        safe_click(driver, sub_link)
        human_wait(2, 4)

    wait.until(lambda d: is_odds3t_html(d.page_source))


def open_oddsk_from_race_page(driver, wait, date_str, race_no):
    if is_oddsk_html(driver.page_source):
        return

    top_link = wait.until(lambda d: find_odds_top_tab_link(d, date_str, race_no))
    if top_link is None:
        raise Exception(f"{race_no}R のオッズタブが見つかりません")

    safe_click(driver, top_link)
    human_wait(2, 4)
    wait.until(lambda d: "/owpc/pc/race/odds" in (d.current_url or ""))

    if not is_odds_subtab_active(driver, "拡連複"):
        sub_link = wait.until(lambda d: find_odds_subtab_link_by_text(d, "拡連複"))
        if sub_link is None:
            raise Exception(f"{race_no}R の拡連複サブタブが見つかりません")
        safe_click(driver, sub_link)
        human_wait(2, 4)

    wait.until(lambda d: is_oddsk_html(d.page_source))



def beforeinfo_ready(driver):
    html = driver.page_source
    url_ok = "/beforeinfo" in (driver.current_url or "")
    return url_ok and is_beforeinfo_html(html)


def open_beforeinfo_from_race_page(driver, wait, date_str, race_no):
    if is_beforeinfo_html(driver.page_source) and "/beforeinfo" in (driver.current_url or ""):
        return

    link = wait.until(lambda d: find_beforeinfo_tab_link(d, date_str, race_no))
    if link is None:
        raise Exception(f"{race_no}R の直前情報タブが見つかりません")

    safe_click(driver, link)
    human_wait(2.5, 4.0)

    wait.until(lambda d: "/beforeinfo" in (d.current_url or ""))
    human_wait(1.5, 2.5)
    wait.until(lambda d: beforeinfo_ready(d))


# ======================
# 保存関連
# ======================

def get_asset_file_path(asset_name, date_str, race_no):
    cfg = ASSET_CONFIG[asset_name]
    save_dir = os.path.join(cfg["data_dir"], date_str)
    os.makedirs(save_dir, exist_ok=True)
    return os.path.join(save_dir, f"{date_str}_{race_no:02}{cfg['suffix']}.html")


def save_failed_html(base_dir, date_str, filename, html):
    if not html:
        return

    failed_date_dir = os.path.join(base_dir, date_str)
    os.makedirs(failed_date_dir, exist_ok=True)
    failed_path = os.path.join(failed_date_dir, filename)

    with open(failed_path, "w", encoding="utf-8") as f:
        f.write(html)


def write_skip_log_if_needed(asset_name, date_str, race_no, file_path):
    row = {
        "date": date_str,
        "race": race_no,
        "status": "skipped_existing",
        "file_path": file_path,
        "url": "",
        "title": "",
        "html_size": "",
        "attempt": 0,
        "error_message": "",
        "logged_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_log(asset_name, row)


def write_success_log(asset_name, date_str, race_no, file_path, url, title, html, attempt):
    write_log(asset_name, {
        "date": date_str,
        "race": race_no,
        "status": "success",
        "file_path": file_path,
        "url": url,
        "title": title,
        "html_size": len(html) if html else "",
        "attempt": attempt,
        "error_message": "",
        "logged_at": datetime.now().isoformat(timespec="seconds"),
    })


def write_failed_log(asset_name, date_str, race_no, file_path, url, title, html, attempt, error_message):
    write_log(asset_name, {
        "date": date_str,
        "race": race_no,
        "status": "failed",
        "file_path": file_path,
        "url": url,
        "title": title,
        "html_size": len(html) if html else "",
        "attempt": attempt,
        "error_message": error_message,
        "logged_at": datetime.now().isoformat(timespec="seconds"),
    })


# ======================
# 1レース取得
# ======================

def collect_one_race_assets(driver, wait, date_str, race_no):
    file_paths = {asset: get_asset_file_path(asset, date_str, race_no) for asset in ASSET_CONFIG}

    statuses = {}
    for asset_name, cfg in ASSET_CONFIG.items():
        collect_flag = globals()[cfg["collect_flag_name"]]
        statuses[asset_name] = "not_requested" if not collect_flag else "pending"

    for asset_name, cfg in ASSET_CONFIG.items():
        collect_flag = globals()[cfg["collect_flag_name"]]
        if collect_flag and SKIP_EXISTING and is_existing_asset_valid(asset_name, file_paths[asset_name]):
            statuses[asset_name] = "skipped_existing"
            write_skip_log_if_needed(asset_name, date_str, race_no, file_paths[asset_name])

    need = {
        asset_name: globals()[cfg["collect_flag_name"]] and statuses[asset_name] == "pending"
        for asset_name, cfg in ASSET_CONFIG.items()
    }

    if not any(need.values()):
        print(f"[SKIP] {date_str} {race_no}R : 4資産ともに既存HTMLあり")
        return statuses

    for attempt in range(1, MAX_RETRY_PER_RACE + 1):
        current_url = ""
        current_title = ""
        html = ""

        try:
            for asset_name in ASSET_CONFIG:
                if need[asset_name] and is_existing_asset_valid(asset_name, file_paths[asset_name]):
                    need[asset_name] = False
                    if statuses[asset_name] == "pending":
                        statuses[asset_name] = "success"

            if not any(need.values()):
                return statuses

            open_tsu_result_list(driver, wait, date_str)
            open_race_result(driver, wait, date_str, race_no)

            if need["raceresult"]:
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_raceresult_html(html):
                    raise ValueError("raceresultページ判定NG")
                with open(file_paths["raceresult"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("raceresult", date_str, race_no, file_paths["raceresult"], current_url, current_title, html, attempt)
                statuses["raceresult"] = "success"
                need["raceresult"] = False
                print(f"[OK] {date_str} {race_no}R raceresult 保存完了")

            if need["racelist"]:
                open_racelist_from_race_page(driver, wait, date_str, race_no)
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_racelist_html(html):
                    raise ValueError("racelistページ判定NG")
                with open(file_paths["racelist"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("racelist", date_str, race_no, file_paths["racelist"], current_url, current_title, html, attempt)
                statuses["racelist"] = "success"
                need["racelist"] = False
                print(f"[OK] {date_str} {race_no}R racelist 保存完了")

            if need["odds2t"]:
                open_odds2t_from_race_page(driver, wait, date_str, race_no)
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_odds2t_html(html):
                    raise ValueError("odds2tページ判定NG")
                with open(file_paths["odds2t"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("odds2t", date_str, race_no, file_paths["odds2t"], current_url, current_title, html, attempt)
                statuses["odds2t"] = "success"
                need["odds2t"] = False
                print(f"[OK] {date_str} {race_no}R odds2t 保存完了")
            
            if need["odds3t"]:
                open_odds3t_from_race_page(driver, wait, date_str, race_no)
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_odds3t_html(html):
                    raise ValueError("odds3tページ判定NG")
                with open(file_paths["odds3t"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("odds3t", date_str, race_no, file_paths["odds3t"], current_url, current_title, html, attempt)
                statuses["odds3t"] = "success"
                need["odds3t"] = False
                print(f"[OK] {date_str} {race_no}R odds3t 保存完了")

            if need["oddsk"]:
                open_oddsk_from_race_page(driver, wait, date_str, race_no)
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_oddsk_html(html):
                    raise ValueError("oddskページ判定NG")
                with open(file_paths["oddsk"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("oddsk", date_str, race_no, file_paths["oddsk"], current_url, current_title, html, attempt)
                statuses["oddsk"] = "success"
                need["oddsk"] = False
                print(f"[OK] {date_str} {race_no}R oddsk 保存完了")

            if need["beforeinfo"]:
                open_beforeinfo_from_race_page(driver, wait, date_str, race_no)
                html = driver.page_source
                current_url = driver.current_url
                current_title = driver.title
                if not is_beforeinfo_html(html):
                    raise ValueError("beforeinfoページ判定NG")
                with open(file_paths["beforeinfo"], "w", encoding="utf-8") as f:
                    f.write(html)
                write_success_log("beforeinfo", date_str, race_no, file_paths["beforeinfo"], current_url, current_title, html, attempt)
                statuses["beforeinfo"] = "success"
                need["beforeinfo"] = False
                print(f"[OK] {date_str} {race_no}R beforeinfo 保存完了")

            return statuses

        except Exception as e:
            if is_session_error_message(e):
                raise

            try:
                html = driver.page_source
            except Exception:
                html = ""

            try:
                current_url = driver.current_url
            except Exception:
                current_url = ""

            try:
                current_title = driver.title
            except Exception:
                current_title = ""

            error_message = f"{type(e).__name__}: {e}"
            status = "retry" if attempt < MAX_RETRY_PER_RACE else "failed"

            for asset_name, cfg in ASSET_CONFIG.items():
                if not need[asset_name] or statuses[asset_name] != "pending":
                    continue

                failed_filename = f"{date_str}_{race_no:02}{cfg['suffix']}_attempt{attempt}.html"
                try:
                    save_failed_html(cfg["failed_dir"], date_str, failed_filename, html)
                except Exception:
                    pass

                if status == "failed":
                    write_failed_log(asset_name, date_str, race_no, file_paths[asset_name], current_url, current_title, html, attempt, error_message)
                    statuses[asset_name] = "failed"

            print(
                f"[{status.upper()}] {date_str} {race_no}R "
                f"result={statuses['raceresult']} "
                f"racelist={statuses['racelist']} "
                f"odds2t={statuses['odds2t']} "
                f"odds3t={statuses['odds3t']} "
                f"oddsk={statuses['oddsk']} "
                f"beforeinfo={statuses['beforeinfo']} "
                f"error={error_message}"
            )
            if attempt < MAX_RETRY_PER_RACE:
                human_wait(3, 6)

    return statuses


# ======================
# 1日取得
# ======================

def init_day_summary():
    return {
        "raceresult_success": 0,
        "raceresult_failed": 0,
        "raceresult_skipped_existing": 0,
        "racelist_success": 0,
        "racelist_failed": 0,
        "racelist_skipped_existing": 0,
        "odds2t_success": 0,
        "odds2t_failed": 0,
        "odds2t_skipped_existing": 0,
        "odds3t_success": 0,
        "odds3t_failed": 0,
        "odds3t_skipped_existing": 0,
        "oddsk_success": 0,
        "oddsk_failed": 0,
        "oddsk_skipped_existing": 0,
        "beforeinfo_success": 0,
        "beforeinfo_failed": 0,
        "beforeinfo_skipped_existing": 0,
        "no_tsu": 0,
    }


def add_asset_status_to_summary(summary, asset_name, status):
    if status == "success":
        summary[f"{asset_name}_success"] += 1
    elif status == "failed":
        summary[f"{asset_name}_failed"] += 1
    elif status == "skipped_existing":
        summary[f"{asset_name}_skipped_existing"] += 1


def write_day_row_all_logs(date_str, status, url="", title="", html_size="", error_message=""):
    row = {
        "date": date_str,
        "race": "DAY",
        "status": status,
        "file_path": "",
        "url": url,
        "title": title,
        "html_size": html_size,
        "attempt": 0,
        "error_message": error_message,
        "logged_at": datetime.now().isoformat(timespec="seconds"),
    }
    for asset_name in ASSET_CONFIG:
        write_log(asset_name, row)


def collect_one_day(driver, wait, date_str):
    print("\n" + "=" * 100)
    print(f"[日付開始] {date_str} all-assets-plus")
    print("=" * 100)

    day_url = f"{BASE_URL}/owpc/pc/race/index?hd={date_str}"
    summary = init_day_summary()

    try:
        driver.get(day_url)
        human_wait(2, 4)

        link = find_tsu_resultlist_link(driver, date_str)
        if link is None:
            print(f"[NO_TSU] {date_str} は津開催なし or 一覧ページ構造変化")
            write_day_row_all_logs(
                date_str,
                status="no_tsu",
                url=driver.current_url,
                title=driver.title,
                html_size=len(driver.page_source) if driver.page_source else "",
            )
            summary["no_tsu"] = 1
            return summary

    except Exception as e:
        if is_session_error_message(e):
            raise

        error_message = f"{type(e).__name__}: {e}"
        print(f"[DAY_FAILED] {date_str} 一覧ページ確認失敗: {error_message}")
        write_day_row_all_logs(date_str, status="day_page_failed", error_message=error_message)
        return summary

    for race_no in range(1, 13):
        statuses = collect_one_race_assets(driver, wait, date_str, race_no)
        for asset_name in ASSET_CONFIG:
            add_asset_status_to_summary(summary, asset_name, statuses[asset_name])
        human_wait(3, 6)

    print(f"[日付終了] {date_str} -> {summary}")
    return summary


# ======================
# メイン
# ======================

def main():
    dates = generate_target_dates(END_DATE, DAYS)

    print("対象日数:", len(dates))
    print("開始日:", dates[0])
    print("終了日:", dates[-1])
    print("collect_raceresult:", COLLECT_RACERESULT)
    print("collect_racelist:", COLLECT_RACELIST)
    print("collect_odds2t:", COLLECT_ODDS2T)
    print("collect_beforeinfo:", COLLECT_BEFOREINFO)
    print("collect_odds3t:", COLLECT_ODDS3T)
    print("collect_oddsk:", COLLECT_ODDSK)

    total = init_day_summary()

    driver, wait = restart_driver()

    try:
        idx = 0
        while idx < len(dates):
            date_str = dates[idx]

            try:
                day_summary = collect_one_day(driver, wait, date_str)

            except Exception as e:
                if is_session_error_message(e):
                    error_message = f"{type(e).__name__}: {e}"
                    print(f"[DRIVER_RESTART] {date_str} セッション切れ検知: {error_message}")
                    write_day_row_all_logs(date_str, status="driver_restart", error_message=error_message)

                    try:
                        driver.quit()
                    except Exception:
                        pass

                    driver, wait = restart_driver()
                    human_wait(2, 4)
                    continue

                error_message = f"{type(e).__name__}: {e}"
                print(f"[UNEXPECTED_DAY_ERROR] {date_str}: {error_message}")
                write_day_row_all_logs(date_str, status="unexpected_day_error", error_message=error_message)
                idx += 1
                continue

            for k in total:
                total[k] += day_summary.get(k, 0)

            idx += 1

        print("\n" + "=" * 100)
        print("[全体完了]")
        for asset_name in ASSET_CONFIG:
            print(f"{asset_name}_success:", total[f"{asset_name}_success"])
            print(f"{asset_name}_failed:", total[f"{asset_name}_failed"])
            print(f"{asset_name}_skipped_existing:", total[f"{asset_name}_skipped_existing"])
        print("no_tsu:", total["no_tsu"])
        print("result保存先:", RESULT_DATA_DIR)
        print("racelist保存先:", RACELIST_DATA_DIR)
        print("odds2t保存先:", ODDS2T_DATA_DIR)
        print("odds3t保存先:", ODDS3T_DATA_DIR)
        print("oddsk保存先:", ODDSK_DATA_DIR)
        print("odds3tログ:", ODDS3T_LOG_PATH)
        print("oddskログ:", ODDSK_LOG_PATH)
        print("beforeinfo保存先:", BEFOREINFO_DATA_DIR)
        print("resultログ:", RESULT_LOG_PATH)
        print("racelistログ:", RACELIST_LOG_PATH)
        print("odds2tログ:", ODDS2T_LOG_PATH)
        print("beforeinfoログ:", BEFOREINFO_LOG_PATH)
        print("=" * 100)

    finally:
        try:
            driver.quit()
        except Exception:
            pass


if __name__ == "__main__":
    main()
