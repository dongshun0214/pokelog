"""Snack Nap 團體戰 Boss 清單 -> data/raids.json（由 GitHub Actions 定時執行）
輸出格式跟 LeekDuck 版（scrape_leekduck_raids.py）相同，app 兩種都讀得懂。
解析不靠 class 名稱：每個 Boss 是連到 /pokedex/pokemon/{編號} 的連結，
所屬階級取自連結上方最近的「N Raid Bosses」區塊標題。"""
import json, re, sys, datetime, pathlib
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup, NavigableString

URL = "https://www.snacknap.com/raids"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "raids.json"
TYPES = "normal fire water electric grass ice fighting poison ground flying psychic bug rock ghost dragon dark steel fairy".split()


def tier_of(label):
    t = (label or "").lower()
    if "mega" in t or "primal" in t:
        return "Mega Raids"
    if "legendary" in t or "mythic" in t or "ultra" in t:
        return "5-Star Raids"
    m = re.search(r"(\d)", t)
    n = m.group(1) if m else ""
    return {"1": "1-Star Raids", "3": "3-Star Raids", "5": "5-Star Raids"}.get(n, "")


def section_label(a):
    """往上找最近的「N Raid Bosses」，回傳那個標題區塊的文字（含圖片 alt）"""
    s = a.find_previous(string=re.compile(r"\d+\s+Raid\s+Bosses?", re.I))
    if s is None:
        return ""
    parts = []
    node = s.parent
    for _ in range(4):
        if node is None:
            break
        txt = " ".join(x for x in node.stripped_strings)
        alts = " ".join(i.get("alt", "") for i in node.find_all("img"))
        parts = [txt, alts]
        if re.sub(r"\d+\s+Raid\s+Bosses?", "", txt + alts, flags=re.I).strip():
            break
        node = node.parent
    return " ".join(parts)


def parse(html, base=URL):
    soup = BeautifulSoup(html, "html.parser")
    items, seen = [], set()
    for a in soup.find_all("a", href=re.compile(r"/pokedex/pokemon/\d+")):
        text = a.get_text(" ", strip=True)
        if "CP" not in text:
            continue
        title = (a.get("title") or "").strip()
        head = text.split("CP")[0].strip()
        if not title:
            continue
        m = re.search(r"((?:Shadow |Shiny |Mega |Primal )*)" + re.escape(title) + r"((?: [XY])?(?: \([^)]*\))?)", head)
        pre = m.group(1) if m else ""
        suf = m.group(2) if m else ""
        imgs = a.find_all("img")
        meta = " ".join((i.get("src") or "") + " " + (i.get("data-src") or "") + " " + (i.get("alt") or "") for i in imgs).lower()
        sec = section_label(a).lower()
        shiny = "Shiny" in pre or "is_shiny" in meta
        if "shadow" in meta or "shadow" in sec:
            pre += "Shadow "
        name = ("Shadow " if "Shadow" in pre else "") + ("Mega " if "Mega" in pre else "") + ("Primal " if "Primal" in pre else "") + title + suf
        tier = tier_of(section_label(a))
        if not tier:
            continue
        types = [w for w in head.lower().split() if w in TYPES]
        for i in imgs:
            for k in ("alt", "title", "src", "data-src"):
                v = (i.get(k) or "").lower().rsplit("/", 1)[-1]
                if "is_shiny" in v or v.startswith("icon-") or "sprites" in (i.get(k) or ""):
                    continue
                for w in re.split(r"[^a-z]+", v):
                    if w in TYPES:
                        types.append(w)
        cps = [(int(x), int(y)) for x, y in re.findall(r"CP\s*(\d+)\s*-\s*(\d+)", text)]
        sprite = ""
        for i in imgs:
            for k in ("src", "data-src", "data-lazy-src"):
                v = i.get(k) or ""
                if "sprites" in v:
                    sprite = v
                    break
            if sprite:
                break
        if not sprite:
            dm = re.search(r"/pokedex/pokemon/(\d+)", a.get("href", ""))
            if dm:
                sprite = f"https://www.raids.nl/assets/img/sprites-v2/webp/{dm.group(1)}.webp"
        key = (tier, name)
        if key in seen:
            continue
        seen.add(key)
        items.append({
            "name": name, "tier": tier, "canBeShiny": shiny,
            "types": [{"name": t} for t in dict.fromkeys(types)],
            "combatPower": {
                "normal": {"min": cps[0][0], "max": cps[0][1]} if cps else {"min": -1, "max": -1},
                "boosted": {"min": cps[1][0], "max": cps[1][1]} if len(cps) > 1 else {"min": -1, "max": -1},
            },
            "boostedWeather": [],
            "image": urljoin(base, sprite) if sprite else "",
        })
    return items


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
