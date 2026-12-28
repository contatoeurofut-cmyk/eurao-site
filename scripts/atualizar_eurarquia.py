"""Eurarquia: ranking de participações em gols (gols + assistências) da temporada 2026/27.

Busca na football-data.org (plano grátis) os artilheiros, com assistências, das 7 ligas e da
Champions League, soma os números dos jogadores de data/eurarquia-jogadores.json, junta as
competições extras de data/eurarquia-extras.json (atualizadas à mão uma vez por mês) e grava
data/eurarquia.json, que a página site/eurarquia/ lê.

Desempate: liga mais bem colocada no ranking da UEFA, depois mais G/A na Champions League,
depois ordem alfabética.

O arquivo guarda também os números do dia anterior ("ontem"), que a página usa na animação de
abertura e nas setas de subida e descida.

A chave da API fica no secret FOOTBALL_DATA_API_KEY e nunca é impressa.
"""
import datetime
import json
import os
import pathlib
import sys
import time
import unicodedata
import urllib.error
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
LISTA = RAIZ / "data" / "eurarquia-jogadores.json"
EXTRAS = RAIZ / "data" / "eurarquia-extras.json"
SAIDA = RAIZ / "data" / "eurarquia.json"
ROSTOS = RAIZ / "site" / "eurarquia" / "rostos"

TEMPORADA = 2026  # 2026/27 na football-data.org
# Ordem do ranking da UEFA: quem joga na liga mais acima vence o desempate.
LIGAS = [("PL", "Premier League"), ("SA", "Serie A"), ("PD", "LaLiga"), ("BL1", "Bundesliga"),
         ("FL1", "Ligue 1"), ("PPL", "Liga Portugal"), ("DED", "Eredivisie")]
CHAMPIONS = ("CL", "Champions League")
BRASILIA = datetime.timezone(datetime.timedelta(hours=-3))

BANDEIRAS = {
    "Albania": "al", "Algeria": "dz", "Argentina": "ar", "Australia": "au", "Austria": "at",
    "Belgium": "be", "Bosnia and Herzegovina": "ba", "Brazil": "br", "Burkina Faso": "bf",
    "Cameroon": "cm", "Canada": "ca", "Chile": "cl", "Colombia": "co", "Croatia": "hr",
    "Czech Republic": "cz", "Czechia": "cz", "Denmark": "dk", "DR Congo": "cd",
    "Congo DR": "cd", "Ecuador": "ec", "Egypt": "eg", "England": "gb-eng", "Finland": "fi",
    "France": "fr", "Gabon": "ga", "Georgia": "ge", "Germany": "de", "Ghana": "gh",
    "Greece": "gr", "Guinea": "gn", "Hungary": "hu", "Iceland": "is", "Iran": "ir",
    "Ireland": "ie", "Republic of Ireland": "ie", "Israel": "il", "Italy": "it",
    "Ivory Coast": "ci", "Côte d'Ivoire": "ci", "Jamaica": "jm", "Japan": "jp", "Kosovo": "xk",
    "Korea Republic": "kr", "South Korea": "kr", "Mali": "ml", "Mexico": "mx",
    "Montenegro": "me", "Morocco": "ma", "Netherlands": "nl", "Nigeria": "ng",
    "North Macedonia": "mk", "Northern Ireland": "gb-nir", "Norway": "no", "Paraguay": "py",
    "Peru": "pe", "Poland": "pl", "Portugal": "pt", "Romania": "ro", "Scotland": "gb-sct",
    "Senegal": "sn", "Serbia": "rs", "Slovakia": "sk", "Slovenia": "si", "South Africa": "za",
    "Spain": "es", "Sweden": "se", "Switzerland": "ch", "Tunisia": "tn", "Turkey": "tr",
    "Türkiye": "tr", "Ukraine": "ua", "United States": "us", "USA": "us", "Uruguay": "uy",
    "Venezuela": "ve", "Wales": "gb-wls", "Zambia": "zm",
}


def normalizar(texto):
    texto = (texto or "").lower().replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def buscar(codigo, chave):
    """Lista de artilheiros de uma competição, com até 4 tentativas se a API falhar."""
    url = (f"https://api.football-data.org/v4/competitions/{codigo}/scorers"
           f"?season={TEMPORADA}&limit=400")
    pedido = urllib.request.Request(url, headers={"X-Auth-Token": chave, "User-Agent": "eurao-site"})
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(pedido, timeout=40) as resposta:
                return json.load(resposta)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"A API recusou a chave (HTTP {e.code}). Confira o secret FOOTBALL_DATA_API_KEY.")
            if tentativa < 3 and e.code in (429, 500, 502, 503, 504):
                time.sleep(20 * (tentativa + 1))
                continue
            sys.exit(f"Erro HTTP {e.code} da football-data.org em {codigo}. Nada foi gravado.")
        except (urllib.error.URLError, TimeoutError) as e:
            if tentativa < 3:
                time.sleep(20 * (tentativa + 1))
                continue
            sys.exit(f"Não consegui falar com a football-data.org ({codigo}): {e}. Nada foi gravado.")
    return None


def data_brasilia(iso):
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRASILIA).date()


def main():
    chave = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
    if not chave:
        sys.exit("Falta o secret FOOTBALL_DATA_API_KEY (Settings > Secrets and variables > Actions).")

    lista = json.loads(LISTA.read_text(encoding="utf-8"))["jogadores"]
    extras_arq = json.loads(EXTRAS.read_text(encoding="utf-8"))
    extras = extras_arq.get("jogadores", {})

    # 1. Números de cada jogador em cada competição.
    numeros = {}  # id do jogador -> dados
    for ordem, (codigo, nome_comp) in enumerate(LIGAS + [CHAMPIONS]):
        dados = buscar(codigo, chave)
        for s in dados.get("scorers", []):
            pid = s["player"]["id"]
            reg = numeros.setdefault(pid, {"jogador": s["player"], "comps": {}, "liga": None})
            reg["comps"][codigo] = {
                "g": s.get("goals") or 0, "a": s.get("assists") or 0, "j": s.get("playedMatches") or 0,
                "time": s["team"],
            }
            if codigo != "CL":
                atual = reg["liga"]
                jogos = s.get("playedMatches") or 0
                # Quem trocou de liga no meio da temporada fica com a liga onde mais jogou.
                if atual is None or jogos > reg["comps"][LIGAS[atual][0]]["j"]:
                    reg["liga"] = ordem
        print(f"{nome_comp}: {len(dados.get('scorers', []))} jogadores")
        time.sleep(7)  # plano grátis: 10 pedidos por minuto

    # 2. Encontra cada jogador da lista.
    jogadores, faltando = [], []
    for item in lista:
        pid = item.get("id")
        if pid is None and item.get("busca"):
            alvo = normalizar(item["busca"])
            achados = [k for k, v in numeros.items() if alvo in normalizar(v["jogador"]["name"])]
            pid = achados[0] if len(achados) == 1 else None
            if pid:
                print(f"Encontrado pelo nome: {item['nome']} = id {pid}")
        reg = numeros.get(pid)
        if reg is None or reg["liga"] is None:
            faltando.append(item["nome"])
            continue
        liga_cod, liga_nome = LIGAS[reg["liga"]]
        time_atual = reg["comps"][liga_cod]["time"]
        extra = extras.get(str(pid), {})
        g = sum(c["g"] for c in reg["comps"].values()) + int(extra.get("gols", 0))
        a = sum(c["a"] for c in reg["comps"].values()) + int(extra.get("assist", 0))
        j = sum(c["j"] for c in reg["comps"].values()) + int(extra.get("jogos", 0))
        cl = reg["comps"].get("CL", {"g": 0, "a": 0})
        nacionalidade = reg["jogador"].get("nationality") or ""
        jogadores.append({
            "id": pid,
            "nome": item["nome"],
            "clube": time_atual.get("shortName") or time_atual.get("name"),
            "escudo": time_atual.get("crest"),
            "liga": liga_nome,
            "ligaOrdem": reg["liga"],
            "pais": nacionalidade,
            "bandeira": item.get("bandeira") or BANDEIRAS.get(nacionalidade),
            "gols": g, "assist": a, "ga": g + a, "jogos": j,
            "gaCL": cl["g"] + cl["a"],
            "rosto": (ROSTOS / f"{pid}.png").exists(),
        })

    if len(jogadores) < len(lista) // 2:
        sys.exit(f"Só encontrei {len(jogadores)} de {len(lista)} jogadores; algo está errado. Nada foi gravado.")
    if faltando:
        print("Sem números nas 7 ligas (fora do ranking): " + ", ".join(faltando))

    # 3. Ordem: G/A, liga no ranking da UEFA, G/A na Champions, ordem alfabética.
    jogadores.sort(key=lambda p: (-p["ga"], p["ligaOrdem"], -p["gaCL"], normalizar(p["nome"])))
    for i, p in enumerate(jogadores, 1):
        p["pos"] = i

    # 4. "Ontem": os números da última gravação de um dia anterior.
    agora = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    hoje = agora.astimezone(BRASILIA).date()
    ontem, ontem_data = {}, None
    if SAIDA.exists():
        anterior = json.loads(SAIDA.read_text(encoding="utf-8"))
        if anterior.get("atualizado") and data_brasilia(anterior["atualizado"]) < hoje:
            ontem = {str(p["id"]): {"pos": p["pos"], "gols": p["gols"], "assist": p["assist"],
                                    "jogos": p["jogos"], "ga": p["ga"]} for p in anterior.get("jogadores", [])}
            ontem_data = data_brasilia(anterior["atualizado"]).isoformat()
        else:  # nova rodada no mesmo dia: mantém a comparação com o dia anterior
            ontem, ontem_data = anterior.get("ontem", {}), anterior.get("ontemData")

    saida = {
        "atualizado": agora.isoformat().replace("+00:00", "Z"),
        "temporada": "2026/27",
        "fonte": "football-data.org",
        "extrasAtualizado": extras_arq.get("atualizado"),
        "jogadores": jogadores,
        "ontem": ontem,
        "ontemData": ontem_data,
    }
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for p in jogadores[:15]:
        print(f"{p['pos']:>2}. {p['nome']} ({p['clube']}): {p['gols']} + {p['assist']} = {p['ga']}")


if __name__ == "__main__":
    main()
