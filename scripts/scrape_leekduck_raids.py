"""LeekDuck 團體戰 Boss 清單 -> data/raids.json（由 GitHub Actions 定時執行）
選擇器照 ScrapedDuck 的 pages/raids.js 移植，輸出格式相同（外面多包一層 updated）。"""
import json, re, sys, datetime, pathlib
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

URL = "https://leekduck.com/raid-bosses/"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "raids.json"
TIER_MAP = {"1": "1-Star Raids", "3": "3-Star Raids", "5": "5-Star Raids", "mega": "Mega Raids"}


def cp_pair(text):
    text = re.sub(r"^\s*CP\s*", "", text or "", flags=re.I).strip()
    nums = [int(x) for x in re.findall(r"\d+", text)]
    return {"min": nums[0] if nums else -1, "max": nums[1] if len(nums) > 1 else (nums[0] if nums else -1)}


def parse(html, base=URL):
    soup = BeautifulSoup(html, "html.parser")
    bosses = []
    for grid in soup.select("div.grid"):
        head = grid.find_previous_sibling(lambda t: t.name == "h2" and "header" in (t.get("class") or []))
        tier = head.get_text(" ", strip=True) if head else ""
        if not tier and head is not None:
            dt = (head.get("data-tier") or "").lower()
            tier = TIER_MAP.get(dt, dt)
        for card in grid.select("div.card"):
            name_el = card.select_one("p.name") or card.select_one(".identity .name")
            name = name_el.get_text(" ", strip=True) if name_el else ""
            if not name:
                continue
            img = card.select_one("div.boss-img img")
            types = []
            for im in card.select("div.boss-type img, div.boss-type .type img"):
                tn = im.get("title") or im.get("alt") or ""
                if tn:
                    types.append({"name": tn.lower(), "image": urljoin(base, im.get("src", ""))})
            cp = card.select_one("div.cp-range")
            bcp = card.select_one("div.boosted-cp-row .boosted-cp, div.boosted-cp-row span.boosted-cp")
            wbox = card.select_one("div.weather-boosted") or card.select_one("div.boss-3")
            weather = []
            if wbox:
                for im in wbox.select(".boss-weather img, .weather-pill img"):
                    w = (im.get("alt") or "").lower()
                    if not w and im.get("src"):
                        m = re.search(r"(\w+)\.png$", im["src"])
                        w = m.group(1).lower() if m else ""
                    if w:
                        weather.append({"name": w, "image": urljoin(base, im.get("src", ""))})
            bosses.append({
                "name": name, "tier": tier,
                "canBeShiny": bool(card.select_one("div.boss-img .shiny-icon")),
                "types": types,
                "combatPower": {"normal": cp_pair(cp.get_text() if cp else ""), "boosted": cp_pair(bcp.get_text() if bcp else "")},
                "boostedWeather": weather,
                "image": urljoin(base, img.get("src", "")) if img else "",
            })
    return bosses


def main():
    html = requests.get(URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (PokeLog personal tracker; GitHub Actions)"}).text
    items = parse(html)
    if not items:
        print("沒有解析到任何 Boss，保留舊檔")
        return 1
    OUT.parent.mkdir(exist_ok=True)
    if OUT.exists():
        try:
            if json.loads(OUT.read_text(encoding="utf-8")).get("items") == items:
                print("清單沒變，不更新")
                return 0
        except Exception:
            pass
    OUT.write_text(json.dumps({"source": URL, "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} 筆")
    return 0


if __name__ == "__main__":
    sys.exit(main())
