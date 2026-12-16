"""One-off test: can GitHub's servers read BeSoccer, and what do the pages contain?

Answers three questions:
1. Does BeSoccer answer requests from GitHub's servers?
2. Are the 2026/27 season tables in the page HTML itself (no JavaScript needed)?
3. Which player-photo sizes does BeSoccer's image server return?

Writes test-output/report.md (also shown on the GitHub run page) and saves the raw pages.
"""
import io
import os
import time

import requests
from bs4 import BeautifulSoup
from PIL import Image

HEADERS = {
    "User-Agent": "EuraoBot/0.1 (+https://github.com/contatoeurofut-cmyk/eurao-site)",
    "Accept-Language": "en,pt-BR;q=0.8",
}
PLAYER_ID = 3189487  # Lamine Yamal
PAGES = {
    "career": "https://www.besoccer.com/player/career-path/l-nasraoui-3189487",
    "profile": "https://www.besoccer.com/player/l-nasraoui-3189487",
}
PHOTOS = {
    "medium 120x (what the page uses)": f"https://cdn.resfu.com/img_data/players/medium/{PLAYER_ID}.jpg?size=120x&lossy=1",
    "medium 300x": f"https://cdn.resfu.com/img_data/players/medium/{PLAYER_ID}.jpg?size=300x",
    "medium 600x": f"https://cdn.resfu.com/img_data/players/medium/{PLAYER_ID}.jpg?size=600x",
    "medium, no size": f"https://cdn.resfu.com/img_data/players/medium/{PLAYER_ID}.jpg",
    "big, no size": f"https://cdn.resfu.com/img_data/players/big/{PLAYER_ID}.jpg",
}
BLOCK_SIGNS = ["captcha", "cf-challenge", "challenge-platform", "access denied", "are you a robot"]

OUT = "test-output"
os.makedirs(OUT, exist_ok=True)
lines = ["# BeSoccer test run", ""]

lines += ["## 1-2. Pages", ""]
for name, url in PAGES.items():
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
    except Exception as exc:  # network error
        lines.append(f"- **{name}**: request failed: {exc}")
        continue
    html = r.text
    with open(os.path.join(OUT, f"{name}.html"), "w", encoding="utf-8") as fh:
        fh.write(html)
    low = html.lower()
    blocked = [s for s in BLOCK_SIGNS if s in low]
    lines.append(f"- **{name}**: HTTP {r.status_code}, {len(html):,} characters, "
                 f"block signs: {blocked or 'none'}, contains '2026/27': {'2026/27' in html}")
    soup = BeautifulSoup(html, "html.parser")
    rows = [tr for tr in soup.find_all("tr") if "2026/27" in tr.get_text()]
    if rows:
        lines.append(f"  - Season rows found in the raw HTML (no JavaScript): {len(rows)}")
        tr = rows[0]
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        lines.append(f"  - First season row cells: `{cells}`")
        nxt = tr.find_next_sibling("tr")
        if nxt is not None:
            cells = [c.get_text(" ", strip=True) for c in nxt.find_all(["td", "th"])]
            lines.append(f"  - Row after it: `{cells}`")
        header = tr.find_parent("table")
        if header is not None:
            heads = []
            for th in header.find_all("th")[:16]:
                img = th.find("img")
                icon = th.find(attrs={"title": True})
                heads.append(th.get_text(strip=True) or (img.get("alt") if img else None)
                             or (icon.get("title") if icon else None) or str(th.get("class")))
            lines.append(f"  - Table header cells (text, icon alt/title or class): `{heads}`")
    else:
        lines.append("  - No season rows in the raw HTML: tables are probably loaded by JavaScript.")
    time.sleep(5)

lines += ["", "## 3. Photo sizes", ""]
for name, url in PHOTOS.items():
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        size = "not an image"
        if r.ok and r.headers.get("content-type", "").startswith("image"):
            img = Image.open(io.BytesIO(r.content))
            size = f"{img.width}x{img.height}"
            img.save(os.path.join(OUT, f"photo {name}.png".replace("/", "-")))
        lines.append(f"- **{name}**: HTTP {r.status_code}, {len(r.content):,} bytes, {size}")
    except Exception as exc:
        lines.append(f"- **{name}**: request failed: {exc}")
    time.sleep(2)

report = "\n".join(lines) + "\n"
with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
    fh.write(report)
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a", encoding="utf-8") as fh:
        fh.write(report)
print(report)
