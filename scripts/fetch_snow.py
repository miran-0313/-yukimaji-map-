"""雪マジ対象スキー場の積雪・滑走状況を集めて data/snow.json に保存する。

GitHub Actions から1日数回実行される想定。手元で試すときは:
    pip install -r scripts/requirements.txt
    python scripts/fetch_snow.py

仕組み
1. SOURCES の一覧ページ(全国のスキー場が表で並んでいるページ)を取得し、
   「施設名」「積雪」を含む表を全部読む。
2. data/resorts.json のスキー場名と、表の施設名を名前のゆらぎを吸収して突き合わせる。
3. よく行くスキー場は COURSE_SOURCES(公式サイト)から滑走可能コース数を数える。
4. 何も取れなかったときは snow.json を上書きしない(前回のデータを残す)。
"""
from __future__ import annotations

import difflib
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RESORTS = ROOT / "data" / "resorts.json"
SNOW = ROOT / "data" / "snow.json"
UNMATCHED = ROOT / "data" / "unmatched.txt"
JST = timezone(timedelta(hours=9))

# 全国の一覧表があるページ。増やす・差し替えるときはここを編集する。
SOURCES = [
    "https://surfsnow.jp/open/",
    "https://surfsnow.jp/close/",
]

# 公式サイトから「滑走可能コース数」を数えるスキー場。
# key: resorts.json の name
# url: コース状況が載っているページ(HTMLに状況が直接書かれているもの)
# open: 滑走可を表す文字列(正規表現)  total: 全コースを表す文字列(省略可)
# ※公式サイトの多くはJavaScriptで後から表示するため、ここに書けるのは
#   「ページのソースを表示」で状況の文字が見えるサイトだけ。README参照。
COURSE_SOURCES: dict[str, dict] = {
    # "苗場スキー場": {
    #     "url": "https://www.princehotels.co.jp/ski/naeba/winter/coursemap/",
    #     "open": r"滑走可(?!否)",
    #     "closed": r"滑走不可|クローズ",
    # },
}

HEADERS = {"User-Agent": "yukimaji-map personal bot (1 req/source, a few times a day)"}


def norm(s: str) -> str:
    """名前の表記ゆれを吸収する。"""
    s = unicodedata.normalize("NFKC", s).lower()
    for w in ("スキー場", "スキーリゾート", "スノーリゾート", "スノーパーク", "スキーパーク",
              "リゾート", "ゲレンデ", "by星野リゾート", "星野リゾート"):
        s = s.replace(w.lower(), "")
    s = re.sub(r"[\s・･\-‐―〜~&＆()（）【】\[\]'’.,]", "", s)
    return s


def num(s: str | None) -> int | None:
    if not s:
        return None
    m = re.search(r"-?\d+", s.replace(",", ""))
    return int(m.group()) if m else None


def fetch(url: str) -> str | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or r.encoding
        return r.text
    except Exception as e:  # noqa: BLE001
        print(f"[warn] {url}: {e}", file=sys.stderr)
        return None


def parse_tables(html: str) -> list[dict]:
    """「施設名」と「積雪」の列がある表から行を取り出す。"""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for table in soup.find_all("table"):
        head = table.find("tr")
        if not head:
            continue
        cols = [c.get_text(strip=True) for c in head.find_all(["th", "td"])]
        if not any("施設名" in c for c in cols) or not any("積雪" in c for c in cols):
            continue
        idx = {k: next((i for i, c in enumerate(cols) if k in c), None)
               for k in ("施設名", "状況", "積雪", "雪質", "コース数", "リフト数")}
        for tr in table.find_all("tr")[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) < len(cols) - 1:
                continue
            g = lambda k: cells[idx[k]] if idx[k] is not None and idx[k] < len(cells) else None  # noqa: E731
            name = g("施設名")
            if not name:
                continue
            snow = g("積雪") or ""
            diff = re.search(r"\(([+-]?\d+)\s*cm\)", snow)
            out.append({
                "name": name,
                "status": None if g("状況") in (None, "", "ー", "-") else g("状況"),
                "snow": num(snow.split("(")[0]) if snow not in ("ー", "-", "") else None,
                "snow_diff": int(diff.group(1)) if diff else None,
                "quality": None if g("雪質") in (None, "", "ー", "-") else g("雪質"),
                "courses_total": num(g("コース数")),
            })
    return out


def match(resorts: list[dict], rows: list[dict]) -> tuple[dict, list[str]]:
    """完全一致 → 部分一致 → あいまい一致 の順に、1行を1施設にだけ割り当てる。"""
    keyed = {}
    weak = (None, "シーズン終了")
    for row in rows:
        k = norm(row["name"])
        # 同じ施設が複数ページにあるときは、状況が書いてある方・シーズン中の方を使う
        if k not in keyed or (keyed[k]["status"] in weak and row["status"] not in weak):
            keyed[k] = row
    claimed: set[str] = set()
    hits: dict[str, str] = {}

    def cands(r):
        return [norm(c) for c in [*r.get("aliases", []), r["name"]]]  # aliasesを優先

    for r in resorts:  # 1) 完全一致
        k = next((n for n in cands(r) if n in keyed and n not in claimed), None)
        if k:
            hits[r["name"]] = k
            claimed.add(k)
    for r in resorts:  # 2) 部分一致(4文字以上)
        if r["name"] in hits:
            continue
        for n in cands(r):
            part = [k for k in keyed if k not in claimed and (n in k or k in n) and min(len(n), len(k)) >= 3]
            # 3文字の短い名前は、候補が1つだけのときに限る(誤一致を防ぐ)
            if len(n) < 4 and len(part) != 1:
                part = [k for k in part if min(len(n), len(k)) >= 4]
            if part:
                k = min(part, key=lambda k: abs(len(k) - len(n)))
                hits[r["name"]] = k
                claimed.add(k)
                break
    for r in resorts:  # 3) あいまい一致
        if r["name"] in hits:
            continue
        free = [k for k in keyed if k not in claimed]
        close = difflib.get_close_matches(norm(r["name"]), free, n=1, cutoff=0.85)
        if close:
            hits[r["name"]] = close[0]
            claimed.add(close[0])

    # 12〜2月の「シーズン終了」は取得元が昨季の情報のまま。状況不明として扱う
    stale = datetime.now(JST).month in (10, 11, 12, 1, 2)
    found = {}
    for name, k in hits.items():
        row = dict(keyed[k])
        if stale and row["status"] == "シーズン終了":
            row["status"] = None
        found[name] = {kk: v for kk, v in row.items() if kk != "name"} | {"matched": row["name"]}
    missing = [f'{r["pref"]}\t{r["name"]}' for r in resorts if r["name"] not in hits]
    return found, missing


def count_courses(cfg: dict) -> dict | None:
    html = fetch(cfg["url"])
    if not html:
        return None
    text = BeautifulSoup(html, "html.parser").get_text(" ")
    opened = len(re.findall(cfg["open"], text))
    closed = len(re.findall(cfg["closed"], text)) if cfg.get("closed") else None
    if opened == 0 and not closed:
        return None
    res = {"courses_open": opened}
    if closed is not None:
        res["courses_total_official"] = opened + closed
    return res


def main() -> int:
    resorts = json.loads(RESORTS.read_text(encoding="utf-8"))
    rows = []
    used = []
    for url in SOURCES:
        html = fetch(url)
        if html:
            got = parse_tables(html)
            print(f"{url}: {len(got)} rows")
            if got:
                rows += got
                used.append(url)
        time.sleep(3)

    found, missing = match(resorts, rows) if rows else ({}, [r["name"] for r in resorts])

    for name, cfg in COURSE_SOURCES.items():
        c = count_courses(cfg)
        if c:
            found.setdefault(name, {}).update(c)
        time.sleep(3)

    if not found:
        print("[error] 1件も取れませんでした。snow.json は更新しません。", file=sys.stderr)
        return 1

    SNOW.write_text(json.dumps({
        "updated": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "source": used,
        "resorts": found,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    # 一致しなかった施設 + 取得元に載っている施設名の一覧(aliases探し用)
    UNMATCHED.write_text(
        "\n".join(missing)
        + "\n\n----- 取得元に載っている施設名(aliasesに使う名前を探す用) -----\n"
        + "\n".join(sorted({r["name"] for r in rows})) + "\n",
        encoding="utf-8")
    print(f"matched {len(found)}/{len(resorts)}  (見つからなかった施設は data/unmatched.txt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
