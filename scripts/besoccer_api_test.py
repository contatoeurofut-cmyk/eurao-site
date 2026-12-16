"""Test BeSoccer's official API with the trial key (stored as the GitHub secret BESOCCER_KEY).

Prints a short summary of each response (status, top-level keys, Yamal's entry where relevant).
The key is never printed.
"""
import json
import os
import sys
import time

import requests

KEY = os.environ.get("BESOCCER_KEY", "").strip()
if not KEY:
    sys.exit("No BESOCCER_KEY secret set. Add it under Settings > Secrets and variables > Actions.")

BASE = "https://apiclient.besoccerapps.com/scripts/api/api.php"
YAMAL = "3189487"
BARCA = "429"
TESTS = [
    ("Squad, Barcelona, no year", {"req": "team_squad", "team": BARCA}),
    ("Squad, Barcelona, year=2027", {"req": "team_squad", "team": BARCA, "year": "2027"}),
    ("Squad, Barcelona, year=2027, category=1", {"req": "team_squad", "team": BARCA, "year": "2027", "category": "1"}),
    ("Team info, Barcelona", {"req": "team_info", "id": BARCA}),
    ("LaLiga stats (scorers/assists)", {"req": "league_stats", "league": "1"}),
    ("Player club info, Yamal", {"req": "get_players_club", "players": YAMAL}),
    # Level 3 names are not in the public docs; these are guesses to see what the trial allows.
    ("Probe: player", {"req": "player", "id": YAMAL}),
    ("Probe: player_info", {"req": "player_info", "id": YAMAL}),
    ("Probe: player_stats", {"req": "player_stats", "id": YAMAL}),
    ("Probe: player_career", {"req": "player_career", "id": YAMAL}),
]


def find_player(obj, pid):
    """Return the first dict anywhere in obj that looks like the player with id pid."""
    if isinstance(obj, dict):
        ids = {str(obj.get(k)) for k in ("id", "player_id", "playerId")}
        if pid in ids:
            return obj
        for v in obj.values():
            hit = find_player(v, pid)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = find_player(v, pid)
            if hit is not None:
                return hit
    return None


out = ["# BeSoccer API test", ""]
for name, params in TESTS:
    q = {"key": KEY, "format": "json", "tz": "Europe/Madrid", **params}
    try:
        r = requests.get(BASE, params=q, timeout=30)
        text = r.text
        try:
            data = r.json()
        except ValueError:
            data = None
    except Exception as exc:
        out.append(f"## {name}\nRequest failed: {type(exc).__name__}\n")
        continue
    out.append(f"## {name}")
    out.append(f"`req={params['req']}` · HTTP {r.status_code} · {len(text):,} characters")
    if isinstance(data, dict):
        out.append(f"Top-level keys: `{list(data.keys())[:15]}`")
    elif data is None:
        out.append(f"Not JSON. Start: `{text[:200]}`")
    hit = find_player(data, YAMAL) if data is not None else None
    if hit is not None:
        out.append("Yamal's entry:\n```json\n" + json.dumps(hit, ensure_ascii=False, indent=1)[:2500] + "\n```")
    elif data is not None:
        out.append("Sample:\n```json\n" + json.dumps(data, ensure_ascii=False)[:1200] + "\n```")
    out.append("")
    time.sleep(2)

report = "\n".join(out).replace(KEY, "***")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a", encoding="utf-8") as fh:
        fh.write(report)
print(report)
