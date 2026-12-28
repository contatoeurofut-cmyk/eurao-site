"""Teste temporário: o Wikidata tem os elencos atuais completos?

Compara o elenco de cada clube do Brasileirão (e da Premier League, como referência)
na football-data.org com o que o Wikidata diz, jogador por jogador.
Só imprime no log; não grava nada no repositório.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date

UA = "EuraoLineupTest/0.1 (https://eurao.com.br; contato via GitHub contatoeurofut-cmyk)"
HOJE = date.today().isoformat()
FD = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()


def get(url, headers=None, tentativas=4):
    h = {"User-Agent": UA}
    h.update(headers or {})
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa
            print(f"  (falha {e} em {url[:90]}, tentativa {t + 1})")
            time.sleep(8 * (t + 1))
    return None


def sparql(q):
    time.sleep(1.2)
    r = get("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q))
    return r["results"]["bindings"] if r else []


def wd_api(**params):
    params["format"] = "json"
    time.sleep(0.3)
    return get("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(params))


def v(b, k):
    return b[k]["value"] if k in b else None


def qid(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return set(w for w in re.split(r"[^a-z]+", s) if len(w) >= 3)


def fd(path):
    time.sleep(6.5)  # 10 por minuto no plano grátis
    return get("https://api.football-data.org/v4/" + path, {"X-Auth-Token": FD})


def achar_clube(time_fd, pais_qid):
    """Candidatos pela busca do Wikidata; fica com o que tem mais jogadores ligados."""
    cands = []
    for termo in [time_fd.get("shortName"), time_fd.get("name")]:
        if not termo:
            continue
        for lang in ("pt", "en"):
            r = wd_api(action="wbsearchentities", search=termo, language=lang, type="item", limit=10)
            for e in (r or {}).get("search", []):
                if e["id"] not in cands:
                    cands.append(e["id"])
    if not cands:
        return None, 0
    vals = " ".join("wd:" + c for c in cands[:25])
    q = f"""SELECT ?c (COUNT(DISTINCT ?p) AS ?n) WHERE {{ VALUES ?c {{ {vals} }}
      ?c wdt:P17 wd:{pais_qid} . ?p p:P54/ps:P54 ?c ; wdt:P106 wd:Q937857 . }} GROUP BY ?c ORDER BY DESC(?n) LIMIT 1"""
    b = sparql(q)
    if not b:
        return None, 0
    return qid(v(b[0], "c")), int(v(b[0], "n"))


def jogadores_ligados(clube):
    q = f"""SELECT ?p ?dob ?start ?end ?num ?img ?links ?tm ?ptl ?enl ?mod WHERE {{
      ?p p:P54 ?st . ?st ps:P54 wd:{clube} . ?p wdt:P569 ?dob . FILTER(YEAR(?dob) >= 1983)
      OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }} OPTIONAL {{ ?st pq:P1618 ?num }}
      OPTIONAL {{ ?p wdt:P18 ?img }} OPTIONAL {{ ?p wikibase:sitelinks ?links }} OPTIONAL {{ ?p wdt:P2446 ?tm }}
      OPTIONAL {{ ?p schema:dateModified ?mod }}
      OPTIONAL {{ ?p rdfs:label ?ptl FILTER(LANG(?ptl) = "pt") }} OPTIONAL {{ ?p rdfs:label ?enl FILTER(LANG(?enl) = "en") }}
    }}"""
    js = {}
    for b in sparql(q):
        p = qid(v(b, "p"))
        j = js.setdefault(p, {"q": p, "dob": v(b, "dob")[:10], "stints": [], "img": None, "links": 0, "tm": None,
                              "nome": v(b, "ptl") or v(b, "enl") or p, "mod": (v(b, "mod") or "")[:10]})
        st = (v(b, "start") and v(b, "start")[:10], v(b, "end") and v(b, "end")[:10], v(b, "num"))
        if st not in j["stints"]:
            j["stints"].append(st)
        j["img"] = j["img"] or v(b, "img")
        j["links"] = max(j["links"], int(v(b, "links") or 0))
        j["tm"] = j["tm"] or v(b, "tm")
    return js


def detalhes(qids):
    """Posição e nacionalidade (P1532 país esportivo, senão P27)."""
    out = {q: {"pos": set(), "nac": set(), "nac27": set()} for q in qids}
    lista = list(qids)
    for i in range(0, len(lista), 150):
        vals = " ".join("wd:" + q for q in lista[i:i + 150])
        q = f"""SELECT ?p ?posL ?nacL ?n27L WHERE {{ VALUES ?p {{ {vals} }}
          OPTIONAL {{ ?p wdt:P413 ?pos . ?pos rdfs:label ?posL FILTER(LANG(?posL) = "en") }}
          OPTIONAL {{ ?p wdt:P1532 ?nac . ?nac rdfs:label ?nacL FILTER(LANG(?nacL) = "en") }}
          OPTIONAL {{ ?p wdt:P27 ?n27 . ?n27 rdfs:label ?n27L FILTER(LANG(?n27L) = "en") }} }}"""
        for b in sparql(q):
            d = out[qid(v(b, "p"))]
            if v(b, "posL"): d["pos"].add(v(b, "posL"))
            if v(b, "nacL"): d["nac"].add(v(b, "nacL"))
            if v(b, "n27L"): d["nac27"].add(v(b, "n27L"))
    return out


def por_nascimento(datas):
    """Jogadores de futebol nascidos nessas datas, em qualquer clube."""
    res = {}
    datas = sorted(set(datas))
    for i in range(0, len(datas), 40):
        vals = " ".join(f'"{d}T00:00:00Z"^^xsd:dateTime' for d in datas[i:i + 40])
        q = f"""SELECT ?p ?d ?l ?img ?links WHERE {{ VALUES ?d {{ {vals} }} ?p wdt:P569 ?d ; wdt:P106 wd:Q937857 .
          OPTIONAL {{ ?p rdfs:label ?l FILTER(LANG(?l) IN ("pt", "en")) }} OPTIONAL {{ ?p wdt:P18 ?img }}
          OPTIONAL {{ ?p wikibase:sitelinks ?links }} }}"""
        for b in sparql(q):
            res.setdefault(v(b, "d")[:10], {}).setdefault(qid(v(b, "p")), {"nomes": set(), "img": None, "links": 0})
            e = res[v(b, "d")[:10]][qid(v(b, "p"))]
            if v(b, "l"): e["nomes"].add(v(b, "l"))
            e["img"] = e["img"] or v(b, "img")
            e["links"] = int(v(b, "links") or 0)
    return res


def aberto(st):
    return st[1] is None or st[1] >= HOJE


def analisar(liga, pais_qid, detalhar):
    times = (fd(f"competitions/{liga}/teams") or {}).get("teams", [])
    print(f"\n######## {liga}: {len(times)} clubes na football-data.org")
    resumo = []
    for t in times:
        elenco = t.get("squad") or []
        clube, n_lig = achar_clube(t, pais_qid)
        if not clube:
            print(f"T|{liga}|{t.get('shortName')}|CLUBE NAO ACHADO")
            continue
        logo = sparql(f"SELECT ?l WHERE {{ wd:{clube} wdt:P154 ?l }}")
        js = jogadores_ligados(clube)
        abertos = {q for q, j in js.items() if any(aberto(s) for s in j["stints"])}
        cat = Counter()
        linhas, sem_link, achados = [], [], set()
        for f in elenco:
            dob = (f.get("dateOfBirth") or "")[:10]
            nomes = norm(f.get("name"))
            m = [j for j in js.values() if j["dob"] == dob and (norm(j["nome"]) & nomes or len([x for x in js.values() if x["dob"] == dob]) == 1)]
            if m:
                j = m[0]
                achados.add(j["q"])
                c = "atual" if j["q"] in abertos else "ligado_mas_encerrado"
                cat[c] += 1
                linhas.append((f, c, j))
            else:
                sem_link.append(f)
        if sem_link:
            glob = por_nascimento([(f.get("dateOfBirth") or "")[:10] for f in sem_link if f.get("dateOfBirth")])
            for f in sem_link:
                dob = (f.get("dateOfBirth") or "")[:10]
                cands = glob.get(dob, {})
                hit = [(q, e) for q, e in cands.items() if any(norm(n) & norm(f.get("name")) for n in e["nomes"])]
                if hit:
                    q, e = hit[0]
                    cat["existe_em_outro_clube"] += 1
                    linhas.append((f, "existe_em_outro_clube", {"q": q, "nome": sorted(e["nomes"])[0], "img": e["img"], "links": e["links"], "stints": []}))
                else:
                    cat["nao_existe"] += 1
                    linhas.append((f, "nao_existe", None))
        sobra = abertos - achados
        det = detalhes({j["q"] for _, _, j in linhas if j})
        com_foto = sum(1 for _, _, j in linhas if j and j.get("img"))
        com_pos = sum(1 for _, _, j in linhas if j and det.get(j["q"], {}).get("pos"))
        com_nac = sum(1 for _, _, j in linhas if j and (det.get(j["q"], {}).get("nac") or det.get(j["q"], {}).get("nac27")))
        com_num = sum(1 for _, c, j in linhas if c == "atual" and any(s[2] for s in j["stints"] if aberto(s)))
        com_tm = sum(1 for _, _, j in linhas if j and j.get("tm"))
        r = {"liga": liga, "clube": t.get("shortName"), "qid": clube, "elenco_fd": len(elenco), **cat,
             "sobra_wd_aberto": len(sobra), "foto": com_foto, "posicao": com_pos, "nacionalidade": com_nac,
             "numero": com_num, "transfermarkt": com_tm, "escudo_wd": bool(logo)}
        resumo.append(r)
        print("T|" + json.dumps(r, ensure_ascii=False))
        if detalhar:
            for f, c, j in linhas:
                d = det.get(j["q"], {}) if j else {}
                print("P|" + json.dumps({"clube": t.get("shortName"), "fd_nome": f.get("name"), "fd_pos": f.get("position"),
                    "fd_nac": f.get("nationality"), "dob": f.get("dateOfBirth"), "cat": c,
                    "wd_nome": j and j["nome"], "wd_q": j and j["q"], "foto": bool(j and j.get("img")),
                    "links": j and j.get("links"), "pos": sorted(d.get("pos", [])), "nac": sorted(d.get("nac", []) or d.get("nac27", [])),
                    "stints": j and j.get("stints")}, ensure_ascii=False))
            for q in sorted(sobra):
                j = js[q]
                print("S|" + json.dumps({"clube": t.get("shortName"), "wd_nome": j["nome"], "q": q, "dob": j["dob"],
                                         "stints": j["stints"], "mod": j["mod"]}, ensure_ascii=False))
    return resumo


def busca_fama(termo):
    r = wd_api(action="wbsearchentities", search=termo, language="pt", type="item", limit=50)
    ids = [e["id"] for e in (r or {}).get("search", [])]
    if not ids:
        return
    vals = " ".join("wd:" + i for i in ids)
    b = sparql(f"""SELECT ?p ?l ?links WHERE {{ VALUES ?p {{ {vals} }} ?p wdt:P106 wd:Q937857 ; wikibase:sitelinks ?links .
      OPTIONAL {{ ?p rdfs:label ?l FILTER(LANG(?l) = "pt") }} }} ORDER BY DESC(?links)""")
    print(f"F|{termo}|" + json.dumps([(v(x, "l"), int(v(x, "links"))) for x in b[:12]], ensure_ascii=False))


if __name__ == "__main__":
    if not FD:
        sys.exit("sem chave")
    for termo in ["Thiago", "Gabriel", "Pedro", "Arrascaeta", "Vini"]:
        busca_fama(termo)
    total = analisar("BSA", "Q155", True) + analisar("PL", "Q145", False)
    print("\nFIM")
