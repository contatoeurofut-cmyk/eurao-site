"""Teste: a football-data.org (plano grátis) serve para a Eurarquia?

Busca a lista de artilheiros (com assistências) das 7 ligas e da Champions na temporada 2026/27
e mostra os números dos jogadores acompanhados, para comparar com o BeSoccer.
A chave fica no secret FOOTBALL_DATA_API_KEY e nunca é impressa.
"""
import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.request

KEY = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
if not KEY:
    sys.exit("Falta o secret FOOTBALL_DATA_API_KEY.")

COMPS = {"PL": "Premier League", "SA": "Serie A", "PD": "LaLiga", "BL1": "Bundesliga",
         "FL1": "Ligue 1", "PPL": "Liga Portugal", "DED": "Eredivisie", "CL": "Champions League"}
TRACKED = ["yamal", "pavlidis", "raphinha", "raphael dias", "kane", "mbappe", "olise", "prestianni",
           "weghorst", "arokodare", "malen", "thauvin", "fermin", "haaland", "nico paz", "orjasaeter",
           "orjasater", "schick", "nusa", "sinayoko", "luis suarez", "thierno barry", "varela",
           "douvikas", "fullkrug", "veiga", "weidmann", "evanilson"]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return s.replace("ø", "o")


def get(url):
    req = urllib.request.Request(url, headers={"X-Auth-Token": KEY, "User-Agent": "eurao-site"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


lines = ["# Teste Eurarquia: football-data.org", ""]
totals = {}
for code, name in COMPS.items():
    url = f"https://api.football-data.org/v4/competitions/{code}/scorers?season=2026&limit=200"
    try:
        data = get(url)
    except urllib.error.HTTPError as e:
        lines.append(f"## {name} ({code}): HTTP {e.code}\n")
        time.sleep(7)
        continue
    scorers = data.get("scorers", [])
    with_assists = sum(1 for s in scorers if s.get("assists") is not None)
    lines.append(f"## {name} ({code})")
    lines.append(f"{len(scorers)} jogadores na lista; {with_assists} com o campo de assistências preenchido.")
    if scorers:
        lines.append(f"Campos de cada jogador: `{sorted(scorers[0].keys())}`")
    for s in scorers:
        pname = s["player"]["name"]
        n = norm(pname)
        if any(t in n for t in TRACKED):
            g, a = s.get("goals") or 0, s.get("assists") or 0
            pm = s.get("playedMatches")
            lines.append(f"- {pname} | id {s['player']['id']} | {s['player'].get('nationality')} | {s['team']['shortName']} (id {s['team']['id']}) | crest {s['team'].get('crest')} | {g}+{a} em {pm}")
            t = totals.setdefault(pname, {"g": 0, "a": 0, "comps": []})
            t["g"] += g; t["a"] += a; t["comps"].append(code)
    lines.append("")
    time.sleep(7)  # plano grátis: 10 pedidos por minuto

lines.append("## Soma (7 ligas + Champions)")
for pname, t in sorted(totals.items(), key=lambda kv: -(kv[1]["g"] + kv[1]["a"])):
    lines.append(f"- {pname}: {t['g']} + {t['a']} = {t['g'] + t['a']} G/A ({', '.join(t['comps'])})")

report = "\n".join(lines) + "\n"
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a", encoding="utf-8") as fh:
        fh.write(report)
print(report)
