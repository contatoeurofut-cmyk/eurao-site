"""Monta o banco de jogadores da Escalação.

Fontes, em ordem de confiança para cada informação:
  - Elenco atual de cada clube: Wikipédia em inglês (seção "Current squad"/"First-team squad"),
    com a Wikipédia em português como reserva. A football-data.org confere; quando as duas
    discordam, vale a Wikipédia e o caso vai para o relatório.
  - Quem é o jogador (nascimento, nacionalidade, nome, fama, foto): Wikidata. Cada link de jogador
    na Wikipédia já aponta para o item certo do Wikidata, então não há adivinhação ali.
    Jogadores da football-data.org são ligados ao Wikidata por data de nascimento + nome.
  - Escudos: football-data.org. Fotos: Wikimedia Commons (com autor e licença guardados).
  - Além das 6 ligas, entram os jogadores mais famosos do Wikidata (inclusive aposentados),
    com o clube atual tirado da ficha da Wikipédia em inglês.

Saídas no site (site/escalacao/): dados/jogadores.json, dados/clubes.json, dados/creditos.json,
uma foto por jogador em rostos/ e um escudo por clube em escudos/. O relatório fica em
data/escalacao/relatorio.json. Roda no GitHub Actions toda semana.
"""
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

UA = "EuraoEscalacao/1.0 (https://eurao.com.br; contato via GitHub contatoeurofut-cmyk)"
LIGAS = ["BSA", "PL", "PD", "SA", "BL1", "FL1", "PPL", "DED"]
NOME_LIGA = {"BSA": "Brasileirão", "PL": "Premier League", "PD": "LaLiga", "SA": "Serie A", "BL1": "Bundesliga", "FL1": "Ligue 1", "PPL": "Liga Portugal", "DED": "Eredivisie"}
PAIS_LIGA = {"BSA": "Q155", "PL": "Q145", "PD": "Q29", "SA": "Q38", "BL1": "Q183", "FL1": "Q142", "PPL": "Q45", "DED": "Q55"}
CODIGOS_BANDEIRA = set()
ANO_ATUAL = time.gmtime().tm_year
FAMOSOS_MIN_LINKS = 40
FAMOSOS_MAX = 3000
DETECTOR = None
RESERVA = None
YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
VERSAO_RECORTE = 3
ROSTO = 128         # pixels de cada rosto (a imagem exportada usa até 116)
ESCUDO = 64
RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "escalacao"          # relatório (não vai para o site)
SITE = RAIZ / "site" / "escalacao"           # o que a página da Escalação carrega
CACHE = RAIZ / "cache-escalacao"   # guardado entre execuções pelo actions/cache, fora do repositório
FD = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
NOMES_COMUNS = set("""joao pedro lucas gabriel carlos jose juan luis luiz matheus mateus marcos marco bruno rafael
daniel diego felipe filipe guilherme gustavo henrique igor joel jorge julio leonardo leo lucas marcelo mario miguel
paulo ricardo rodrigo thiago tiago vitor victor vinicius andre alex alexandre antonio anderson eduardo fernando
francisco james john david michael mohamed mohammed ahmed ali jack harry thomas tom ben samuel sam kevin ryan
junior filho neto silva santos souza sousa oliveira pereira lima costa ferreira rodrigues alves gomes martins""".split())


# ---------------------------------------------------------------- rede
def get(url, headers=None, data=None, tentativas=5, bruto=False):
    h = {"User-Agent": UA}
    h.update(headers or {})
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=90) as r:
                corpo = r.read()
                return corpo if bruto else json.loads(corpo.decode("utf-8"))
        except urllib.error.HTTPError as e:
            espera = int(e.headers.get("Retry-After") or 0) if e.headers else 0
            if e.code == 404:
                return None
            print(f"  HTTP {e.code} em {url[:100]} (tentativa {t + 1})")
            time.sleep(max(espera, 5 * (t + 1)))
        except Exception as e:  # noqa
            print(f"  falha {e} em {url[:100]} (tentativa {t + 1})")
            time.sleep(5 * (t + 1))
    return None


def sparql(q):
    time.sleep(0.8)
    r = get("https://query.wikidata.org/sparql", {"Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode({"query": q}).encode())
    return r["results"]["bindings"] if r else []


def api(host, **p):
    p.setdefault("format", "json")
    p.setdefault("formatversion", "2")
    time.sleep(0.15)
    return get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(p)) or {}


def fd(path):
    time.sleep(6.5)
    return get("https://api.football-data.org/v4/" + path, {"X-Auth-Token": FD}) or {}


v = lambda b, k: b[k]["value"] if k in b else None
qid = lambda u: u.rsplit("/", 1)[-1] if u else None


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def toks(s):
    return set(w for w in re.split(r"[^a-z]+", norm(s)) if len(w) >= 3)


def limpo(t, maximo=40):
    """Texto que parece lixo de ficha da Wikipédia (|, =, colchetes, links) não é mostrado."""
    t = (t or "").strip()
    if not t or len(t) > maximo or re.search(r"[|=\[\]{}<>]|https?:|\bwww\.", t):
        return None
    return t


def limpa_titulo(t):
    return re.sub(r"\s*\(.*?\)\s*$", "", t or "").strip()


def ano(data):
    m = re.match(r"^(-?\d{4})", data or "")
    return int(m.group(1)) if m else None


def lotes(xs, n):
    xs = list(xs)
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


# ---------------------------------------------------------------- 1. football-data.org
def baixar_ligas():
    clubes, elencos = {}, {}
    for liga in LIGAS:
        r = fd(f"competitions/{liga}/teams")
        times = r.get("teams", [])
        print(f"{liga}: {len(times)} clubes, {sum(len(t.get('squad') or []) for t in times)} jogadores na football-data.org")
        for t in times:
            k = f"fd{t['id']}"
            clubes[k] = {"liga": liga, "fd": t["id"], "curto": t.get("shortName") or t.get("name"), "nome": t.get("name"),
                         "tla": t.get("tla") or (t.get("shortName") or "")[:3].upper(), "crest": t.get("crest")}
            elencos[k] = t.get("squad") or []
    return clubes, elencos


# ---------------------------------------------------------------- 2. clube -> item do Wikidata
def achar_item_clube(c):
    cands = []
    for termo in {c["curto"], c["nome"]}:
        for lang in ("en", "pt"):
            r = api("www.wikidata.org", action="wbsearchentities", search=termo, language=lang, type="item", limit=10)
            for e in r.get("search", []):
                if e["id"] not in cands:
                    cands.append(e["id"])
    if not cands:
        return None
    vals = " ".join("wd:" + x for x in cands[:30])
    b = sparql(f"""SELECT ?c (COUNT(DISTINCT ?p) AS ?n) WHERE {{ VALUES ?c {{ {vals} }}
      ?c wdt:P17 wd:{PAIS_LIGA[c['liga']]} . ?p p:P54/ps:P54 ?c ; wdt:P106 wd:Q937857 . }} GROUP BY ?c ORDER BY DESC(?n) LIMIT 1""")
    return qid(v(b[0], "c")) if b else None


# ---------------------------------------------------------------- 3. elenco atual na Wikipédia
SEC = {"en": re.compile(r"^(current squad|first[- ]team squad|first team|squad|current roster|first[- ]team)$", re.I),
       "pt": re.compile(r"^(elenco atual|elenco|elenco principal|elenco masculino|plantel atual|plantel)$", re.I)}
EMPRESTIMO = re.compile(r"loan|empr[eé]st|cedidos", re.I)


def jogadores_por_link(host, titulo, secao):
    r = api(host, action="parse", page=titulo, section=secao, prop="links", redirects=1)
    titulos = [l["title"] for l in r.get("parse", {}).get("links", []) if l.get("ns") == 0 and l.get("exists")]
    mapa = {}
    for lote in lotes(titulos, 50):
        q = api(host, action="query", prop="pageprops", ppprop="wikibase_item", redirects=1, titles="|".join(lote)).get("query", {})
        ren = {}
        for n in q.get("normalized", []) + q.get("redirects", []):
            ren[n["from"]] = n["to"]
        pag = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])}
        for t in lote:
            alvo = ren.get(ren.get(t, t), ren.get(t, t))
            if pag.get(alvo):
                mapa[t] = pag[alvo]
    return [mapa[t] for t in titulos if t in mapa]


def elenco_wikipedia(item, sitelinks):
    for lang in ("en", "pt"):
        titulo = (sitelinks.get(f"{lang}wiki") or {}).get("title")
        if not titulo:
            continue
        host = f"{lang}.wikipedia.org"
        secs = api(host, action="parse", page=titulo, prop="sections", redirects=1).get("parse", {}).get("sections", [])
        atual = [s for s in secs if SEC[lang].match(s["line"].strip())]
        if not atual:
            continue
        nivel = atual[0]["level"]
        idx = secs.index(atual[0])
        emprest = []
        for s in secs[idx + 1:]:
            if int(s["level"]) <= int(nivel) and not EMPRESTIMO.search(s["line"]):
                break
            if EMPRESTIMO.search(s["line"]):
                emprest.append(s)
        cands = jogadores_por_link(host, titulo, atual[0]["index"])
        fora = set()
        for s in emprest:
            fora |= set(jogadores_por_link(host, titulo, s["index"]))
        # Seção pai (ex.: "Squad") pode conter a subseção de empréstimos: tira quem está emprestado
        lista = [q for q in dict.fromkeys(cands) if q not in fora]
        if len(lista) >= 11:
            return lista, f"{lang}:{atual[0]['line']}", sorted(fora)
    return [], None, []


# ---------------------------------------------------------------- 4. Wikidata
def so_jogadores(qids):
    ok = set()
    for lote in lotes(sorted(set(qids)), 300):
        vals = " ".join("wd:" + q for q in lote)
        for b in sparql(f"SELECT ?p WHERE {{ VALUES ?p {{ {vals} }} ?p wdt:P106 wd:Q937857 . }}"):
            ok.add(qid(v(b, "p")))
    return ok


def por_nascimento(datas):
    res = defaultdict(dict)
    for lote in lotes(sorted(set(d for d in datas if d)), 40):
        vals = " ".join(f'"{d}T00:00:00Z"^^xsd:dateTime' for d in lote)
        for b in sparql(f"""SELECT ?p ?d ?l WHERE {{ VALUES ?d {{ {vals} }} ?p wdt:P569 ?d ; wdt:P106 wd:Q937857 .
            OPTIONAL {{ ?p rdfs:label|skos:altLabel ?l FILTER(LANG(?l) IN ("pt", "en", "es", "fr", "de", "it")) }} }}"""):
            e = res[v(b, "d")[:10]].setdefault(qid(v(b, "p")), set())
            if v(b, "l"):
                e.add(v(b, "l"))
    return res


ESPECIAIS = {"Q21": "gb-eng", "Q22": "gb-sct", "Q25": "gb-wls", "Q26": "gb-nir", "Q1246": "xk", "Q15180": "su", "Q36704": "yu"}


def fichas(qids):
    out = {}
    for lote in lotes(sorted(set(qids)), 120):
        vals = " ".join("wd:" + q for q in lote)
        for b in sparql(f"""SELECT ?p ?morte ?fim WHERE {{ VALUES ?p {{ {vals} }}
            OPTIONAL {{ ?p wdt:P570 ?morte }} OPTIONAL {{ ?p wdt:P2032 ?fim }} FILTER(BOUND(?morte) || BOUND(?fim)) }}"""):
            f = out.setdefault(qid(v(b, "p")), {"pais": [], "pos": []})
            f["encerrou"] = True
        for b in sparql(f"""SELECT ?p ?pt ?en ?dob ?img ?links ?ptw ?enw WHERE {{ VALUES ?p {{ {vals} }}
            OPTIONAL {{ ?p rdfs:label ?pt FILTER(LANG(?pt) = "pt") }} OPTIONAL {{ ?p rdfs:label ?en FILTER(LANG(?en) = "en") }}
            OPTIONAL {{ ?p wdt:P569 ?dob }} OPTIONAL {{ ?p wdt:P18 ?img }} OPTIONAL {{ ?p wikibase:sitelinks ?links }}
            OPTIONAL {{ ?a schema:about ?p ; schema:isPartOf <https://pt.wikipedia.org/> ; schema:name ?ptw }}
            OPTIONAL {{ ?c schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?enw }} }}"""):
            f = out.setdefault(qid(v(b, "p")), {"pais": [], "pos": []})
            for k in ("pt", "en", "ptw", "enw"):
                if v(b, k) and k not in f:
                    f[k] = v(b, k)
            if v(b, "dob") and "dob" not in f and re.match(r"^-?\d{4}-", v(b, "dob")):
                f["dob"] = v(b, "dob")[:10]
            if v(b, "img") and "img" not in f:
                f["img"] = urllib.parse.unquote(v(b, "img").rsplit("/", 1)[-1])
            f["links"] = int(v(b, "links") or 0)
        for b in sparql(f"""SELECT ?p ?tipo ?pais ?iso ?posL WHERE {{ VALUES ?p {{ {vals} }}
            {{ ?p wdt:P1532 ?pais . BIND("esporte" AS ?tipo) OPTIONAL {{ ?pais wdt:P297 ?iso }} }}
            UNION {{ ?p wdt:P27 ?pais . BIND("cidadania" AS ?tipo) OPTIONAL {{ ?pais wdt:P297 ?iso }} }}
            UNION {{ ?p wdt:P413 ?pos . ?pos rdfs:label ?posL FILTER(LANG(?posL) = "en") }} }}"""):
            f = out.setdefault(qid(v(b, "p")), {"pais": [], "pos": []})
            if v(b, "posL"):
                f["pos"].append(v(b, "posL"))
            elif v(b, "pais"):
                p = qid(v(b, "pais"))
                cod = ESPECIAIS.get(p) or (v(b, "iso") or "").lower() or None
                if cod:
                    f["pais"].append((v(b, "tipo"), cod))
    return out


def pais_de(f, fd_nac=None, nomes_paises=None):
    esporte = [c for t, c in f.get("pais", []) if t == "esporte"]
    if esporte:
        return esporte[0]
    cid = list(dict.fromkeys(c for t, c in f.get("pais", []) if t == "cidadania"))
    if fd_nac and nomes_paises:
        c = nomes_paises.get(norm(fd_nac))
        if c and (c in cid or not cid):
            return c
    return cid[0] if cid else None


def posicao(textos):
    t = norm(" ".join(x for x in textos if x))
    if "keeper" in t or "goleiro" in t:
        return "GOL"
    if "midfield" in t or "meia" in t or "volante" in t or "wing half" in t:
        return "MEI"
    if "back" in t or "defen" in t or "zagueiro" in t or "lateral" in t:
        return "DEF"
    if "wing" in t or "forward" in t or "offence" in t or "striker" in t or "attack" in t or "ponta" in t:
        return "ATA"
    return None


# ---------------------------------------------------------------- 5. clube atual dos famosos (ficha da Wikipédia em inglês)
def clube_atual_infobox(titulos):
    res = {}
    for lote in lotes(titulos, 50):
        r = api("en.wikipedia.org", action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1, titles="|".join(lote))
        q = r.get("query", {})
        ren = {n["from"]: n["to"] for n in q.get("normalized", []) + q.get("redirects", [])}
        por_titulo = {}
        for p in q.get("pages", []):
            txt = ((p.get("revisions") or [{}])[0].get("slots", {}).get("main", {}) or {}).get("content", "")
            m = re.search(r"\|[ \t]*current[_ ]?club[ \t]*=[ \t]*([^\n]*)", txt or "")
            val = re.split(r"\s\|\s", m.group(1).strip())[0] if m else ""
            if val and not val.startswith("|") and not val.startswith("}}"):
                link = re.search(r"\[\[([^\]|#]+)", val)
                por_titulo[p["title"]] = (link.group(1).strip() if link else None, re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", val).split("<")[0].split("{{")[0].strip())
            else:
                por_titulo[p["title"]] = (None, None)
        for t in lote:
            alvo = ren.get(ren.get(t, t), ren.get(t, t))
            res[t] = por_titulo.get(alvo, (None, None))
    return res


# ---------------------------------------------------------------- 6. imagens
def preparar_pil():
    global Image, cv2, np, cairosvg
    from PIL import Image  # noqa
    import cv2  # noqa
    import numpy as np  # noqa
    try:
        import cairosvg  # noqa
    except Exception:  # noqa
        cairosvg = None
    global DETECTOR
    DETECTOR = None
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        modelo = CACHE / "yunet-2023mar.onnx"
        if not modelo.exists():
            dados = get(YUNET_URL, bruto=True)
            if dados:
                modelo.write_bytes(dados)
        DETECTOR = cv2.FaceDetectorYN.create(str(modelo), "", (320, 320), 0.8, 0.3, 50)
    except Exception as e:  # noqa
        print(f"  YuNet indisponível: {e}")
        DETECTOR = None
    global RESERVA
    RESERVA = None
    if DETECTOR is None:
        try:
            RESERVA = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            RESERVA = None if RESERVA.empty() else RESERVA
        except Exception:  # noqa
            RESERVA = None
    print("Detector de rostos:", "YuNet" if DETECTOR is not None else ("reserva (Haar, mais rígido)" if RESERVA is not None else "nenhum"))


def recorte_rosto(dados):
    img = Image.open(io.BytesIO(dados)).convert("RGB")
    w, h = img.size
    arr = np.array(img)
    bons = []
    if DETECTOR is not None:
        DETECTOR.setInputSize((w, h))
        _, faces = DETECTOR.detect(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
        for f in (faces if faces is not None else []):
            fx, fy, fw, fh, conf = float(f[0]), float(f[1]), float(f[2]), float(f[3]), float(f[14])
            # rosto confiável, de tamanho razoável e na parte de cima da foto (não no meio do corpo)
            if conf >= 0.85 and fw >= w / 16 and fy + fh / 2 <= h * 0.62:
                bons.append((conf * fw * fh, fx, fy, fw, fh))
    if DETECTOR is None and RESERVA is not None:
        cinza = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        for fx, fy, fw, fh in RESERVA.detectMultiScale(cinza, scaleFactor=1.1, minNeighbors=8, minSize=(max(24, w // 12), max(24, w // 12))):
            if fy + fh / 2 <= h * 0.55:
                bons.append((fw * fh, fx, fy, fw, fh))
    if bons:
        _, fx, fy, fw, fh = max(bons)
        lado = int(fw * 2.4)
        cx = fx + fw / 2
        topo = fy - fh * 0.5
        achou = True
    else:
        lado = min(w, int(h * 0.75))
        cx, topo = w / 2, 0
        achou = False
    lado = max(16, min(lado, w, h))
    x0 = int(max(0, min(w - lado, cx - lado / 2)))
    y0 = int(max(0, min(h - lado, topo)))
    return img.crop((x0, y0, x0 + lado, y0 + lado)).resize((ROSTO, ROSTO), Image.LANCZOS), achou


def baixar_fotos(fotos):
    """fotos: {qid: arquivo do Commons}. Devolve {qid: (caminho no cache, achou_rosto)} e créditos."""
    CACHE.mkdir(parents=True, exist_ok=True)
    creditos, prontos = {}, {}
    arquivos = sorted(set(fotos.values()))
    info = {}
    for lote in lotes(arquivos, 50):
        r = api("commons.wikimedia.org", action="query", prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=330,
                iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl|Credit", titles="|".join("File:" + a for a in lote))
        q = r.get("query", {})
        ren = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for p in q.get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]
            m = ii.get("extmetadata", {})
            nome = ren.get(p["title"], p["title"])[5:]
            autor = re.sub(r"<[^>]+>", "", (m.get("Artist") or {}).get("value", "")).strip()
            info[nome] = {"thumb": ii.get("thumburl"), "pagina": ii.get("descriptionurl"),
                          "autor": autor[:120], "licenca": (m.get("LicenseShortName") or {}).get("value", "")}
    baixados = achados = 0
    for q, arq in fotos.items():
        i = info.get(arq) or info.get(arq.replace("_", " "))
        if not i or not i.get("thumb"):
            continue
        destino = CACHE / f"{q}.webp"
        meta = CACHE / f"{q}.json"
        if destino.exists() and meta.exists() and json.loads(meta.read_text()).get("arq") == arq and json.loads(meta.read_text()).get("v") == VERSAO_RECORTE:
            prontos[q] = (destino, json.loads(meta.read_text()).get("rosto"))
        else:
            dados = get(i["thumb"], bruto=True)
            time.sleep(0.05)
            if not dados:
                continue
            try:
                im, achou = recorte_rosto(dados)
            except Exception as e:  # noqa
                print(f"  foto ruim {arq}: {e}")
                continue
            im.save(destino, "WEBP", quality=82)
            meta.write_text(json.dumps({"arq": arq, "rosto": achou, "v": VERSAO_RECORTE}))
            prontos[q] = (destino, achou)
            baixados += 1
        achados += 1 if prontos[q][1] else 0
        creditos[q] = [arq, i["autor"], i["licenca"], i["pagina"]]
    print(f"Fotos: {len(prontos)} prontas ({baixados} baixadas agora), rosto detectado em {achados}")
    return prontos, creditos


def nome_arquivo(k):
    return re.sub(r"[^A-Za-z0-9_-]", "_", k)


def salvar_individuais(pasta, itens, qualidade):
    """itens: {chave: imagem PIL ou caminho}. Um arquivo .webp por item; arquivos de quem saiu do banco são apagados."""
    destino_pasta = SITE / pasta
    destino_pasta.mkdir(parents=True, exist_ok=True)
    nomes = {}
    for k, im in itens.items():
        if not hasattr(im, "size"):
            im = Image.open(im)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=qualidade, method=6)
        nome = nome_arquivo(k)
        destino = destino_pasta / f"{nome}.webp"
        if not destino.exists() or destino.read_bytes() != buf.getvalue():
            destino.write_bytes(buf.getvalue())
        nomes[k] = nome
    validos = {f"{n}.webp" for n in nomes.values()}
    for arq in destino_pasta.glob("*.webp"):
        if arq.name not in validos:
            arq.unlink()
    return nomes


def cores_do_escudo(im):
    im = im.convert("RGBA").resize((48, 48))
    px = [p[:3] for p in im.getdata() if p[3] > 200]
    cont = Counter()
    for r, g, b in px:
        mx, mn = max(r, g, b), min(r, g, b)
        if mx > 235 and mn > 215:      # branco
            continue
        cont[(r // 32 * 32 + 16, g // 32 * 32 + 16, b // 32 * 32 + 16)] += 1
    cores = ["#%02x%02x%02x" % c for c, _ in cont.most_common(6)]
    return cores[:2] or ["#8a8f9c"]


def baixar_escudos(clubes):
    itens, cores = {}, {}
    for k, c in clubes.items():
        url = c.get("crest")
        if not url:
            continue
        dados = get(url, bruto=True)
        if not dados:
            continue
        try:
            if url.lower().endswith(".svg") or dados.lstrip()[:5] in (b"<?xml", b"<svg "):
                if not cairosvg:
                    continue
                dados = cairosvg.svg2png(bytestring=dados, output_width=ESCUDO * 3)
            im = Image.open(io.BytesIO(dados)).convert("RGBA")
            im.thumbnail((ESCUDO - 4, ESCUDO - 4), Image.LANCZOS)
            quadro = Image.new("RGBA", (ESCUDO, ESCUDO), (0, 0, 0, 0))
            quadro.paste(im, ((ESCUDO - im.width) // 2, (ESCUDO - im.height) // 2), im)
            itens[k] = quadro
            cores[k] = cores_do_escudo(im)
        except Exception as e:  # noqa
            print(f"  escudo ruim {c['curto']}: {e}")
    return itens, cores


# ---------------------------------------------------------------- principal
def main():
    global CODIGOS_BANDEIRA
    CODIGOS_BANDEIRA = set(json.loads((RAIZ / "scripts" / "paises.json").read_text(encoding="utf-8")).values()) | set(ESPECIAIS.values()) | {
        c for c in "ad ae af ag ai al am ao ar at au az ba bb bd be bf bg bh bi bj bm bn bo br bs bt bw by bz ca cd cf cg ch ci cl cm cn co cr cu cv cw cy cz de dj dk dm do dz ec ee eg er es et fi fj fo fr ga gb gd ge gf gh gi gm gn gp gq gr gt gu gw gy hk hn hr ht hu id ie il in iq ir is it jm jo jp ke kg kh km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mg mk ml mm mn mo mq mr ms mt mu mv mw mx my mz na nc ne ng ni nl no np nz om pa pe pf pg ph pk pl pr ps pt py qa re ro rs ru rw sa sb sc sd se sg si sk sl sm sn so sr ss st sv sx sy sz tc td tg th tj tl tm tn to tr tt tw tz ua ug us uy uz vc ve vg vn vu ws xk ye za zm zw".split()}
    if not FD:
        sys.exit("Falta o secret FOOTBALL_DATA_API_KEY.")
    SAIDA.mkdir(parents=True, exist_ok=True)
    preparar_pil()
    nomes_paises = json.loads((RAIZ / "scripts" / "paises.json").read_text(encoding="utf-8"))
    relatorio = {"conflitos": [], "sem_wikidata": [], "clubes_sem_wikipedia": [], "ambiguos": []}

    clubes, elencos_fd = baixar_ligas()

    # Itens e artigos dos clubes
    for k, c in clubes.items():
        c["q"] = achar_item_clube(c)
    ent = {}
    for lote in lotes([c["q"] for c in clubes.values() if c["q"]], 50):
        ent.update(api("www.wikidata.org", action="wbgetentities", ids="|".join(lote), props="sitelinks", formatversion="1").get("entities", {}))
    elenco_wp, fonte_wp = {}, {}
    for k, c in clubes.items():
        sl = (ent.get(c["q"]) or {}).get("sitelinks", {}) if c["q"] else {}
        lista, fonte, _ = elenco_wikipedia(c["q"], sl)
        elenco_wp[k], fonte_wp[k] = lista, fonte
        if not fonte:
            relatorio["clubes_sem_wikipedia"].append(c["curto"])
        print(f"  {c['liga']} {c['curto']}: item {c['q']}, Wikipédia {fonte} com {len(lista)} links")
    validos = so_jogadores(q for l in elenco_wp.values() for q in l)
    for k in elenco_wp:
        elenco_wp[k] = [q for q in elenco_wp[k] if q in validos]

    # Ligar os jogadores da football-data.org ao Wikidata
    nasc = por_nascimento((p.get("dateOfBirth") or "")[:10] for l in elencos_fd.values() for p in l)
    fd_q = {}          # (clube, id fd) -> qid
    for k, lista in elencos_fd.items():
        no_wp = set(elenco_wp[k])
        for p in lista:
            dob = (p.get("dateOfBirth") or "")[:10]
            nt = toks(p.get("name"))
            cands = []
            for q, nomes in nasc.get(dob, {}).items():
                tt = set().union(*(toks(n) for n in nomes)) if nomes else set()
                comum = nt & tt
                forte = bool(comum - NOMES_COMUNS) or norm(p.get("name")) in {norm(n) for n in nomes}
                pontos = len(comum) + (3 if q in no_wp else 0) + (2 if forte else 0)
                if comum and (forte or q in no_wp):
                    cands.append((pontos, q))
            cands.sort(reverse=True)
            if cands and (len(cands) == 1 or cands[0][0] > cands[1][0]):
                fd_q[(k, p["id"])] = cands[0][1]
            elif cands:
                relatorio["ambiguos"].append([clubes[k]["curto"], p.get("name"), dob])

    # Clube de cada jogador: Wikipédia primeiro, football-data.org como reserva
    clube_de, origem = {}, {}
    for k, lista in elenco_wp.items():
        for q in lista:
            if q in clube_de and clube_de[q] != k:
                relatorio["conflitos"].append({"q": q, "wikipedia_em_dois": [clubes[clube_de[q]]["curto"], clubes[k]["curto"]]})
                continue
            clube_de[q], origem[q] = k, "wikipedia"
    fd_por_q = {}
    sem_q = []
    for k, lista in elencos_fd.items():
        for p in lista:
            q = fd_q.get((k, p["id"]))
            if not q:
                sem_q.append((k, p))
                continue
            fd_por_q[q] = (k, p)
            if q not in clube_de:
                clube_de[q], origem[q] = k, "football-data"
            elif clube_de[q] != k:
                relatorio["conflitos"].append({"q": q, "nome": p.get("name"), "wikipedia": clubes[clube_de[q]]["curto"], "football_data": clubes[k]["curto"]})
    for k, p in sem_q:
        relatorio["sem_wikidata"].append([clubes[k]["curto"], p.get("name"), (p.get("dateOfBirth") or "")[:10]])

    # Famosos fora das 6 ligas (e lendas)
    b = sparql(f"""SELECT ?p ?links WHERE {{ ?p wdt:P106 wd:Q937857 ; wikibase:sitelinks ?links .
      FILTER(?links >= {FAMOSOS_MIN_LINKS}) }} ORDER BY DESC(?links) LIMIT {FAMOSOS_MAX * 2}""")
    famosos = [qid(v(x, "p")) for x in b if qid(v(x, "p")) not in clube_de][:FAMOSOS_MAX]
    print(f"Famosos de fora das ligas: {len(famosos)}")

    todos = set(clube_de) | set(famosos)
    fx = fichas(todos)

    # Jogador da football-data.org sem ligação, mas que a Wikipédia já pôs no mesmo clube: é o mesmo
    sobrou = []
    por_clube = defaultdict(list)
    for q, k in clube_de.items():
        por_clube[k].append(q)
    for k, p in sem_q:
        nt, ano_fd = toks(p.get("name")), (p.get("dateOfBirth") or "")[:4]
        achado = None
        for q in por_clube.get(k, []):
            f = fx.get(q, {})
            nomes = set().union(*(toks(x) for x in [f.get("pt"), f.get("en"), f.get("ptw"), f.get("enw")] if x)) if f else set()
            if (nt & nomes) - NOMES_COMUNS and (not ano_fd or (f.get("dob") or "")[:4] == ano_fd) and q not in fd_por_q:
                achado = q
                break
        if achado:
            fd_por_q[achado] = (k, p)
        else:
            sobrou.append((k, p))
    relatorio["sem_wikidata"] = [x for x in relatorio["sem_wikidata"] if any(x[1] == p.get("name") for _, p in sobrou)]
    sem_q = sobrou

    # Clube atual dos famosos pela ficha da Wikipédia em inglês
    titulos = {fx[q]["enw"]: q for q in famosos if fx.get(q, {}).get("enw")}
    infobox = clube_atual_infobox(list(titulos))
    links_clubes = sorted({lk for lk, _ in infobox.values() if lk})
    q_clube = {}
    for lote in lotes(links_clubes, 50):
        q = api("en.wikipedia.org", action="query", prop="pageprops", ppprop="wikibase_item", redirects=1, titles="|".join(lote)).get("query", {})
        ren = {n["from"]: n["to"] for n in q.get("normalized", []) + q.get("redirects", [])}
        pag = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])}
        for t in lote:
            q_clube[t] = pag.get(ren.get(ren.get(t, t), ren.get(t, t)))
    clube_por_q = {c["q"]: k for k, c in clubes.items() if c["q"]}
    rotulos = {}
    for lote in lotes(sorted({x for x in q_clube.values() if x and x not in clube_por_q}), 50):
        for e in api("www.wikidata.org", action="wbgetentities", ids="|".join(lote), props="labels", languages="pt|en", formatversion="1").get("entities", {}).values():
            lb = e.get("labels", {})
            rotulos[e.get("id")] = [(lb.get(l) or {}).get("value") for l in ("pt", "en")]
    externos = {}
    for t, q in titulos.items():
        if fx.get(q, {}).get("encerrou"):
            continue   # carreira de jogador encerrada: o "clube atual" da ficha seria o time que ele treina
        link, texto = infobox.get(t, (None, None))
        cq = q_clube.get(link) if link else None
        if cq in clube_por_q:
            clube_de[q], origem[q] = clube_por_q[cq], "wikipedia-ficha"
        elif texto and texto.lower() not in ("", "free agent", "retired", "unattached"):
            opcoes = [limpa_titulo(x) for x in [limpo(texto)] + [limpo(r) for r in rotulos.get(cq, [])] if x]
            # seleção nacional não é clube (o "clube atual" de quem é técnico de seleção)
            if any(norm(x) in nomes_paises or re.search(r"national|sele[cç][aã]o|selecci", norm(x)) for x in opcoes):
                opcoes = []
            nome_clube = min(opcoes, key=len) if opcoes else None
            if nome_clube:
                ek = "wd" + (cq or re.sub(r"\W+", "", nome_clube)[:20])
                sigla = re.sub(r"[^A-Z]", "", unicodedata.normalize("NFD", nome_clube).upper())[:3] or nome_clube[:3].upper()
                externos.setdefault(ek, {"liga": None, "curto": nome_clube, "nome": nome_clube, "tla": sigla, "q": cq})
                clube_de[q], origem[q] = ek, "wikipedia-ficha"
        elif texto and texto.lower() == "free agent":
            origem[q] = "sem-clube"
    clubes.update(externos)

    # Fotos e escudos
    fotos = {q: fx[q]["img"] for q in todos if fx.get(q, {}).get("img")}
    prontos, creditos = baixar_fotos(fotos)
    # só fotos em que um rosto foi encontrado vão para o site
    pos_rosto = salvar_individuais("rostos", {q: c for q, (c, achou) in prontos.items() if achou}, 80)
    imgs_esc, cores = baixar_escudos({k: c for k, c in clubes.items() if c.get("crest")})
    pos_escudo = salvar_individuais("escudos", imgs_esc, 90)

    # Registros
    jogadores = []
    for q in sorted(todos):
        f = fx.get(q, {})
        k = clube_de.get(q)
        p = fd_por_q.get(q, (None, None))[1]
        bandeira = pais_de(f, p.get("nationality") if p else None, nomes_paises)
        br = bandeira in ("br", "pt")
        if p:
            nome = p.get("name")
            # a football-data.org às vezes tira os acentos: usa a grafia da Wikipédia quando é o mesmo nome
            for alt in (limpa_titulo(f.get("ptw")) if br else None, limpa_titulo(f.get("enw")), limpa_titulo(f.get("ptw")), f.get("pt"), f.get("en")):
                if alt and norm(alt) == norm(nome) and alt != nome:
                    nome = alt
                    break
        elif br and f.get("ptw"):
            nome = limpa_titulo(f["ptw"])
        else:
            nome = limpa_titulo(f.get("enw") or f.get("ptw") or f.get("en") or f.get("pt") or q)
        nome = limpo(nome) or limpo(limpa_titulo(f.get("enw"))) or limpo(f.get("en")) or limpo(f.get("pt"))
        if not nome:
            continue
        # O nome pelo qual o jogador é conhecido costuma ser o mais curto entre as fontes:
        # "Fernandinho" e não "Fernando Luiz Roza"; "William Gomes" e não "William da Silva".
        candidatos = [nome] + [limpo(x) for x in ((f.get("pt"), f.get("en"), limpa_titulo(f.get("ptw")), limpa_titulo(f.get("enw")))
                                                  if br else (f.get("en"), f.get("pt"), limpa_titulo(f.get("enw")), limpa_titulo(f.get("ptw"))))]
        candidatos = [x for x in candidatos if x and len(x) >= 2 and not re.search(r"\d", x)]
        menor = min(candidatos, key=lambda x: len(x.split())) if candidatos else nome
        if len(menor.split()) < len(nome.split()):
            nome = menor
        busca = " ".join(dict.fromkeys(x for x in [nome, f.get("pt"), f.get("en"), limpa_titulo(f.get("ptw")), limpa_titulo(f.get("enw"))] if limpo(x, 80)))
        reg = {"id": q, "n": nome, "c": k, "p": (posicao([p.get("position")]) if p else None) or posicao(f.get("pos", [])),
               "b": bandeira, "f": f.get("links", 0),
               "a": ano(f.get("dob"))}
        if norm(busca) != norm(nome):
            reg["s"] = busca
        if q in pos_rosto:
            reg["r"] = pos_rosto[q]   # nome do arquivo em rostos/
        if bandeira and bandeira not in CODIGOS_BANDEIRA:
            reg["b"] = None
        nasc = ano(f.get("dob"))
        if not k and origem.get(q) != "sem-clube":   # famoso sem clube atual: aposentado
            reg["ap"] = 1
        if origem.get(q) not in (None, "wikipedia"):
            reg["o"] = {"football-data": "fd", "wikipedia-ficha": "fi", "sem-clube": "sc"}[origem[q]]
        jogadores.append(reg)
    for k, p in sem_q:
        if not p.get("name"):
            continue
        jogadores.append({"id": f"fd{p['id']}", "n": p["name"], "c": k, "p": posicao([p.get("position")]),
                          "b": nomes_paises.get(norm(p.get("nationality") or "")), "f": 0,
                          "a": ano(p.get("dateOfBirth")), "o": "fd"})
    jogadores.sort(key=lambda j: -j["f"])

    saida_clubes = {}
    usados = {j["c"] for j in jogadores if j["c"]}
    for k in sorted(usados):
        c = clubes[k]
        saida_clubes[k] = {"n": c["curto"], "nome": c["nome"], "tla": c["tla"], "liga": c.get("liga"),
                           "cores": cores.get(k, ["#8a8f9c"]), **({"e": pos_escudo[k]} if k in pos_escudo else {})}   # nome do arquivo em escudos/

    dados = SITE / "dados"
    dados.mkdir(parents=True, exist_ok=True)
    (dados / "jogadores.json").write_text("[\n" + ",\n".join(json.dumps(j, ensure_ascii=False, separators=(",", ":")) for j in jogadores) + "\n]\n", encoding="utf-8")
    (dados / "clubes.json").write_text(json.dumps(saida_clubes, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    creditos = {q: c for q, c in creditos.items() if q in pos_rosto}
    (dados / "creditos.json").write_text(json.dumps(creditos, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    contagem = Counter(j.get("o", "wikipedia") for j in jogadores)
    relatorio["resumo"] = {
        "jogadores": len(jogadores), "com_foto": sum(1 for j in jogadores if "r" in j),
        "fotos_descartadas_sem_rosto": sum(1 for q, (_, achou) in prontos.items() if not achou),
        "com_bandeira": sum(1 for j in jogadores if j.get("b")), "com_posicao": sum(1 for j in jogadores if j.get("p")),
        "aposentados": sum(1 for j in jogadores if j.get("ap")),
        "clube_por_fonte": dict(contagem), "clubes": len(saida_clubes), "clubes_com_escudo": sum(1 for c in saida_clubes.values() if "e" in c),
        "por_liga": {NOME_LIGA[l]: sum(1 for j in jogadores if j["c"] and clubes[j["c"]].get("liga") == l) for l in LIGAS},
        "fonte_elenco_por_clube": {clubes[k]["curto"]: fonte_wp[k] for k in elenco_wp},
        "conflitos": len(relatorio["conflitos"]), "sem_wikidata": len(relatorio["sem_wikidata"]), "ambiguos": len(relatorio["ambiguos"]),
    }
    (SAIDA / "relatorio.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(relatorio["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
