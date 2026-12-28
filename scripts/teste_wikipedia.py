"""Teste temporário: os elencos atuais da Wikipédia (pt e en) estão certos?
Para cada clube, lê as seções de elenco do artigo (com predefinições já expandidas),
transforma cada link de jogador no item do Wikidata e imprime no log."""
import json
import re
import time
import urllib.parse
import urllib.request

UA = "EuraoLineupTest/0.3 (https://eurao.com.br; contato via GitHub contatoeurofut-cmyk)"
CLUBES = {"Fluminense": "Q80987", "Mineiro": "Q270995", "Grêmio": "Q221695", "Paranaense": "Q506832", "Palmeiras": "Q80964",
          "Botafogo": "Q80958", "Cruzeiro": "Q188277", "Chapecoense": "Q2536715", "São Paulo": "Q38568", "Bahia": "Q198032",
          "Corinthians": "Q35933", "Vasco da Gama": "Q5014111", "Vitória": "Q274465", "Flamengo": "Q17479", "Coritiba": "Q478317",
          "Bragantino": "Q541744", "Clube do Remo": "Q2552872", "Mirassol": "Q2622870", "Internacional": "Q80845", "Santos": "Q80955",
          "Arsenal": "Q9617", "Aston Villa": "Q18711", "Chelsea": "Q9616", "Everton": "Q5794", "Fulham": "Q18708",
          "Liverpool": "Q1130849", "Man City": "Q50602", "Man United": "Q18656", "Newcastle": "Q18716", "Sunderland": "Q18739",
          "Tottenham": "Q18741", "Hull City": "Q19477", "Leeds United": "Q1128631", "Ipswich Town": "Q9653", "Nottingham": "Q19490",
          "Crystal Palace": "Q19467", "Brighton Hove": "Q19453", "Brentford": "Q19571", "Bournemouth": "Q19568", "Coventry City": "Q19580"}
QUERO = re.compile(r"elenco|plantel|squad|players|jogadores|empr[eé]st|loan", re.I)
NAO = re.compile(r"former|notable|hist[oó]r|[ií]dolo|antigo|record|t[eé]cnico|staff|comiss|feminin|women|under-|sub-|academy|base|retired|captain|capit|award|honou?r|statist|estat|transfer|contrat|top scorer|artilh|internacionais|selecionad|presiden|manager|coach", re.I)


def get(url, data=None):
    for t in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa
            print(f"  (falha {e}, tentativa {t + 1})")
            time.sleep(6 * (t + 1))
    return None


def api(host, **p):
    p["format"] = "json"
    p["formatversion"] = "2"
    time.sleep(0.2)
    return get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(p))


def qids_de(host, titulos):
    out = {}
    for i in range(0, len(titulos), 50):
        r = api(host, action="query", prop="pageprops", ppprop="wikibase_item", redirects=1, titles="|".join(titulos[i:i + 50]))
        q = (r or {}).get("query", {})
        mapa = {t: t for t in titulos[i:i + 50]}
        for n in q.get("normalized", []):
            mapa = {k: (n["to"] if v == n["from"] else v) for k, v in mapa.items()}
        for n in q.get("redirects", []):
            mapa = {k: (n["to"] if v == n["from"] else v) for k, v in mapa.items()}
        pag = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])}
        for k, v in mapa.items():
            if pag.get(v):
                out[k] = pag[v]
    return out


def jogadores(qids):
    ok = set()
    lista = sorted(set(qids))
    for i in range(0, len(lista), 200):
        vals = " ".join("wd:" + q for q in lista[i:i + 200])
        q = f"SELECT ?p WHERE {{ VALUES ?p {{ {vals} }} ?p wdt:P106 wd:Q937857 . }}"
        time.sleep(1)
        r = get("https://query.wikidata.org/sparql", urllib.parse.urlencode({"query": q, "format": "json"}).encode())
        for b in (r or {}).get("results", {}).get("bindings", []):
            ok.add(b["p"]["value"].rsplit("/", 1)[-1])
    return ok


if __name__ == "__main__":
    ent = api("www.wikidata.org", action="wbgetentities", ids="|".join(CLUBES.values()), props="sitelinks")
    for clube, q in CLUBES.items():
        sl = ((ent or {}).get("entities", {}).get(q, {}) or {}).get("sitelinks", {})
        for wiki, host in (("ptwiki", "pt.wikipedia.org"), ("enwiki", "en.wikipedia.org")):
            titulo = (sl.get(wiki) or {}).get("title")
            if not titulo:
                print(f"W|{json.dumps({'clube': clube, 'wiki': wiki, 'erro': 'sem artigo'}, ensure_ascii=False)}")
                continue
            secs = (api(host, action="parse", page=titulo, prop="sections", redirects=1) or {}).get("parse", {}).get("sections", [])
            rev = api(host, action="query", prop="revisions", rvprop="timestamp", titles=titulo, redirects=1)
            ultima = ((rev or {}).get("query", {}).get("pages", [{}])[0].get("revisions") or [{}])[0].get("timestamp")
            escolhidas = [s for s in secs if QUERO.search(s["line"]) and not NAO.search(s["line"])]
            print("H|" + json.dumps({"clube": clube, "wiki": wiki, "titulo": titulo, "ultima_edicao": ultima,
                                     "secoes": [s["line"] for s in escolhidas], "todas": [s["line"] for s in secs][:40]}, ensure_ascii=False))
            for s in escolhidas:
                r = api(host, action="parse", page=titulo, section=s["index"], prop="links", redirects=1)
                titulos = [l["title"] for l in (r or {}).get("parse", {}).get("links", []) if l.get("ns") == 0 and l.get("exists")]
                mapa = qids_de(host, titulos)
                jog = jogadores(mapa.values())
                lista = sorted({mapa[t] for t in titulos if mapa.get(t) in jog})
                print("W|" + json.dumps({"clube": clube, "wiki": wiki, "secao": s["line"], "nivel": s["level"], "qids": lista}, ensure_ascii=False))
    print("FIM")
