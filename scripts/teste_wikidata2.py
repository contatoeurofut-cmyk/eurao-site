"""Teste temporário 2: para cada jogador dos elencos (football-data.org), acha o item no Wikidata
(por nascimento e por nome), lista todos os clubes dele no Wikidata, os nomes disponíveis
e a licença da foto. Só imprime no log."""
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request

UA = "EuraoLineupTest/0.2 (https://eurao.com.br; contato via GitHub contatoeurofut-cmyk)"
FD = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()


def get(url, headers=None, data=None, tentativas=4):
    h = {"User-Agent": UA}
    h.update(headers or {})
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=h, data=data)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa
            print(f"  (falha {e} em {url[:80]}, tentativa {t + 1})")
            time.sleep(8 * (t + 1))
    return None


def sparql(q):
    time.sleep(1.0)
    r = get("https://query.wikidata.org/sparql", {"Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode({"query": q}).encode())
    return r["results"]["bindings"] if r else []


def api(base, **p):
    p["format"] = "json"
    time.sleep(0.25)
    return get(base + "?" + urllib.parse.urlencode(p))


WD = "https://www.wikidata.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
v = lambda b, k: b[k]["value"] if k in b else None
qid = lambda u: u.rsplit("/", 1)[-1] if u else None


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return set(w for w in re.split(r"[^a-z]+", s) if len(w) >= 3)


def fd(path):
    time.sleep(6.5)
    return get("https://api.football-data.org/v4/" + path, {"X-Auth-Token": FD})


def por_nascimento(datas):
    res = {}
    datas = sorted(set(d for d in datas if d))
    for i in range(0, len(datas), 40):
        vals = " ".join(f'"{d}T00:00:00Z"^^xsd:dateTime' for d in datas[i:i + 40])
        for b in sparql(f"""SELECT ?p ?d ?l WHERE {{ VALUES ?d {{ {vals} }} ?p wdt:P569 ?d ; wdt:P106 wd:Q937857 .
            OPTIONAL {{ ?p rdfs:label|skos:altLabel ?l FILTER(LANG(?l) IN ("pt", "en", "es")) }} }}"""):
            e = res.setdefault(v(b, "d")[:10], {}).setdefault(qid(v(b, "p")), set())
            if v(b, "l"): e.add(v(b, "l"))
    return res


def por_nome(nome, dob):
    """Busca textual do Wikidata (acha palavras no meio do nome também) + filtro de jogador."""
    r = api(WD, action="query", list="search", srsearch=f'{nome} haswbstatement:P106=Q937857', srlimit=8)
    ids = [x["title"] for x in (r or {}).get("query", {}).get("search", [])]
    if not ids:
        return None, "sem_resultado"
    vals = " ".join("wd:" + i for i in ids)
    b = sparql(f"SELECT ?p ?d WHERE {{ VALUES ?p {{ {vals} }} OPTIONAL {{ ?p wdt:P569 ?d }} }}")
    datas = {qid(v(x, "p")): (v(x, "d") or "")[:10] for x in b}
    for i in ids:
        if dob and datas.get(i) == dob:
            return i, "nome+data"
    for i in ids:
        if dob and datas.get(i, "")[:4] == dob[:4]:
            return i, "nome+ano"
    return None, "nome_sem_data"


def fichas(qids):
    out = {}
    lista = list(qids)
    for i in range(0, len(lista), 60):
        vals = " ".join("wd:" + q for q in lista[i:i + 60])
        for b in sparql(f"""SELECT ?p ?clube ?cpt ?cen ?ini ?fim ?emp WHERE {{ VALUES ?p {{ {vals} }}
            ?p p:P54 ?st . ?st ps:P54 ?clube .
            OPTIONAL {{ ?st pq:P580 ?ini }} OPTIONAL {{ ?st pq:P582 ?fim }} OPTIONAL {{ ?st pq:P1642 ?emp }}
            OPTIONAL {{ ?clube rdfs:label ?cpt FILTER(LANG(?cpt) = "pt") }} OPTIONAL {{ ?clube rdfs:label ?cen FILTER(LANG(?cen) = "en") }} }}"""):
            f = out.setdefault(qid(v(b, "p")), {"stints": [], "nomes": {}})
            s = [qid(v(b, "clube")), v(b, "cpt") or v(b, "cen"), (v(b, "ini") or "")[:10] or None,
                 (v(b, "fim") or "")[:10] or None, qid(v(b, "emp"))]
            if s not in f["stints"]:
                f["stints"].append(s)
        for b in sparql(f"""SELECT ?p ?pt ?en ?curto ?apelido ?img ?ptwiki ?enwiki ?links WHERE {{ VALUES ?p {{ {vals} }}
            OPTIONAL {{ ?p rdfs:label ?pt FILTER(LANG(?pt) = "pt") }} OPTIONAL {{ ?p rdfs:label ?en FILTER(LANG(?en) = "en") }}
            OPTIONAL {{ ?p wdt:P1813 ?curto }} OPTIONAL {{ ?p wdt:P1449 ?apelido }} OPTIONAL {{ ?p wdt:P18 ?img }}
            OPTIONAL {{ ?a schema:about ?p ; schema:isPartOf <https://pt.wikipedia.org/> ; schema:name ?ptwiki }}
            OPTIONAL {{ ?b schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?enwiki }}
            OPTIONAL {{ ?p wikibase:sitelinks ?links }} }}"""):
            f = out.setdefault(qid(v(b, "p")), {"stints": [], "nomes": {}})
            n = f["nomes"]
            for k in ("pt", "en", "curto", "apelido", "ptwiki", "enwiki"):
                if v(b, k): n.setdefault(k, v(b, k))
            if v(b, "img"): f["img"] = v(b, "img").rsplit("/", 1)[-1]
            f["links"] = int(v(b, "links") or 0)
    return out


def licencas(arquivos):
    res = {}
    arquivos = [urllib.parse.unquote(a) for a in arquivos]
    for i in range(0, len(arquivos), 40):
        r = api(COMMONS, action="query", prop="imageinfo", iiprop="extmetadata|size",
                titles="|".join("File:" + a for a in arquivos[i:i + 40]))
        for pg in (r or {}).get("query", {}).get("pages", {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]
            m = ii.get("extmetadata", {})
            res[pg.get("title", "")[5:]] = {"lic": (m.get("LicenseShortName") or {}).get("value"),
                                            "data": ((m.get("DateTimeOriginal") or {}).get("value") or "")[:40],
                                            "w": ii.get("width"), "h": ii.get("height")}
    return res


if __name__ == "__main__":
    # Tamanho do universo: jogadores nascidos de 1985 em diante, com e sem foto
    for rot, q in [("total_jogadores_1985+", "SELECT (COUNT(*) AS ?n) WHERE { ?p wdt:P106 wd:Q937857 ; wdt:P569 ?d . FILTER(?d >= \"1985-01-01\"^^xsd:dateTime) }"),
                   ("com_foto_1985+", "SELECT (COUNT(*) AS ?n) WHERE { ?p wdt:P106 wd:Q937857 ; wdt:P569 ?d ; wdt:P18 ?i . FILTER(?d >= \"1985-01-01\"^^xsd:dateTime) }")]:
        b = sparql(q)
        print(f"U|{rot}|{v(b[0], 'n') if b else 'timeout'}")
    todos_imgs = set()
    for liga in ("BSA", "PL"):
        times = (fd(f"competitions/{liga}/teams") or {}).get("teams", [])
        elenco = [(t.get("shortName"), t.get("name"), f) for t in times for f in (t.get("squad") or [])]
        nasc = por_nascimento([(f.get("dateOfBirth") or "")[:10] for _, _, f in elenco])
        achados = []
        for curto, longo, f in elenco:
            dob = (f.get("dateOfBirth") or "")[:10]
            cands = nasc.get(dob, {})
            q, como = None, None
            hit = [k for k, ns in cands.items() if any(norm(n) & norm(f.get("name")) for n in ns)]
            if hit:
                q, como = hit[0], "data+nome"
            else:
                q, como = por_nome(f.get("name"), dob)
            achados.append((curto, longo, f, q, como))
        fx = fichas({a[3] for a in achados if a[3]})
        for curto, longo, f, q, como in achados:
            ficha = fx.get(q, {}) if q else {}
            if ficha.get("img"): todos_imgs.add(ficha["img"])
            print("J|" + json.dumps({"liga": liga, "clube": curto, "clube_longo": longo, "fd_nome": f.get("name"),
                  "dob": f.get("dateOfBirth"), "fd_pos": f.get("position"), "fd_nac": f.get("nationality"),
                  "q": q, "como": como, "stints": ficha.get("stints", []), "nomes": ficha.get("nomes", {}),
                  "img": ficha.get("img"), "links": ficha.get("links")}, ensure_ascii=False))
    for a, d in licencas(sorted(todos_imgs)).items():
        print("L|" + json.dumps({"arq": a, **d}, ensure_ascii=False))
    print("FIM")
