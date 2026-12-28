"""Atualiza data/agenda.json a partir da planilha "Eurão Agenda" (Google Sheets).

Roda no GitHub Actions (workflow "Atualizar agenda"), a cada 15 minutos.

Como funciona:
1. Baixa a aba Agenda da planilha (link público em CSV, só leitura).
2. Para cada linha, lê a coluna "link". O script NÃO abre o Sofascore, o Flashscore
   nem o BeSoccer: ele só lê os nomes dos times escritos dentro do próprio link
   (ex.: .../arsenal-everton/...) ou no texto digitado ("Arsenal x Everton").
3. Procura esse jogo na lista de partidas da football-data.org (secret
   FOOTBALL_DATA_API_KEY) e preenche data, horário, times, escudos, competição e placar.
4. Linhas que não deram certo usam as colunas de reserva (data, hora, mandante...).
   Se nem isso existir, a linha vai para a lista "pendentes" (página /agenda/conferir).

O jogo encontrado para cada link fica guardado em "vinculos", então a linha nunca
"pula" para outro jogo entre os mesmos times (ex.: ida e volta de um mata-mata).

O arquivo só é regravado quando algo muda, para não criar commits à toa.

Teste local sem internet:
  python scripts/atualizar_agenda.py --arquivo planilha.csv partidas.json
"""
import csv
import io
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atualizar_tabela_pl import ForaDoAr, baixar  # mesma rotina de download, com limite de requisições

PLANILHA_CSV = (
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vQfUZ44Twd33pYtOozF4siSeNtgKHhlfgXT3HXsfRYbvLeD4m-CrE_TnfU0PmNuurzrdr0sLx5rqJcw"
    "/pub?gid=1439354221&single=true&output=csv"
)
URL_PARTIDAS = "https://api.football-data.org/v4/matches?dateFrom={de}&dateTo={ate}"
URL_POR_ID = "https://api.football-data.org/v4/matches?ids={ids}"
SAIDA = Path(__file__).resolve().parent.parent / "data" / "agenda.json"
BRASILIA = timezone(timedelta(hours=-3))  # o Brasil não tem horário de verão

# Janelas de no máximo 10 dias (limite da football-data.org por pedido), sobrepostas nas pontas
# para nenhum dia ficar de fora: de 12 dias atrás até 21 dias à frente.
JANELAS = [(-12, -3), (-3, 6), (6, 15), (15, 21)]

COMPETICOES = {
    "PL": "Premier League", "CL": "Champions League", "PD": "LaLiga", "SA": "Serie A",
    "BL1": "Bundesliga", "FL1": "Ligue 1", "DED": "Eredivisie", "PPL": "Liga Portugal",
    "ELC": "Championship", "BSA": "Brasileirão", "CLI": "Libertadores",
    "WC": "Copa do Mundo", "EC": "Eurocopa",
}
# Nomes curtos da API que ficam melhores por extenso no site
NOMES = {
    "Man City": "Manchester City", "Man United": "Manchester United", "Atleti": "Atlético de Madrid",
    "Barça": "Barcelona", "Brighton Hove": "Brighton", "Nottingham": "Nottingham Forest",
    "Wolverhampton": "Wolves", "Leverkusen": "Bayer Leverkusen", "Paris": "PSG",
}
# Palavras que não identificam um time (FC, Clube, de...)
GENERICAS = {
    "fc", "cf", "afc", "ac", "as", "sc", "ss", "ssc", "us", "cd", "ud", "rc", "rcd", "sd", "ca", "ec",
    "se", "cr", "club", "clube", "de", "del", "da", "do", "the", "and", "e", "sad", "bc", "ogc", "sv",
    "vfb", "vfl", "tsg", "fk", "sk", "bk", "if", "rb", "1", "cp", "sl", "esporte", "futebol", "football",
    "calcio", "futbol", "cfc", "acf", "ff",
}
# Palavras dos endereços dos sites que não são nomes de times
DO_LINK = {
    "www", "com", "br", "pt", "en", "es", "football", "futebol", "soccer", "match", "matches", "jogo",
    "partido", "partida", "summary", "match-summary", "id", "mid", "resumo", "lineups", "h2h", "x", "vs", "v",
}


# Apelidos digitados -> palavra do nome oficial
APELIDOS = {
    "spurs": "tottenham", "barca": "barcelona", "atleti": "atletico", "utd": "united", "gunners": "arsenal",
    "mengao": "flamengo", "verdao": "palmeiras", "timao": "corinthians", "peixe": "santos", "fogao": "botafogo",
    "bayer": "leverkusen", "juve": "juventus", "bvb": "dortmund",
}


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", texto).split()


def palavras_do_link(link):
    """As palavras do link (ou do texto digitado) que podem ser nomes de times, na ordem."""
    link = (link or "").strip()
    if link.lower().startswith(("http://", "https://")):
        u = urlparse(link)
        link = " ".join([u.path, u.fragment])
    return [APELIDOS.get(p, p) for p in normalizar(link) if p not in DO_LINK]


def formas_do_time(time_, unicas):
    """Jeitos de reconhecer um time: nome completo, nome curto, sigla e uma palavra única."""
    formas = []
    for campo in ("name", "shortName"):
        chave = [p for p in normalizar(time_.get(campo)) if p not in GENERICAS]
        if chave:
            formas.append((tuple(chave), len(chave) * 2))
    if time_.get("tla"):
        formas.append(((time_["tla"].lower(),), 2))
    for p in sorted((p for p in normalizar(time_.get("name")) if p not in GENERICAS), key=len, reverse=True):
        if unicas.get(p) == 1 and len(p) >= 5:
            formas.append(((p,), 1))
            break
    return formas


def posicao(palavras, forma):
    """Posição da primeira palavra da forma se TODAS as palavras dela estão no texto, senão None."""
    if all(p in palavras for p in forma):
        return min(palavras.index(p) for p in forma)
    return None


def melhor_forma(palavras, formas):
    melhor = None
    for forma, peso in formas:
        pos = posicao(palavras, forma)
        if pos is not None and (melhor is None or peso > melhor[0]):
            melhor = (peso, pos)
    return melhor


def encontrar(link, partidas, agora):
    palavras = palavras_do_link(link)
    if not palavras:
        return None
    # Em quantos CLUBES diferentes cada palavra aparece (um clube joga várias vezes na janela)
    clubes = {m[lado].get("name") for m in partidas for lado in ("homeTeam", "awayTeam")}
    contagem = {}
    for nome_clube in clubes:
        for p in set(p for p in normalizar(nome_clube) if p not in GENERICAS):
            contagem[p] = contagem.get(p, 0) + 1
    candidatos = []
    for m in partidas:
        casa = melhor_forma(palavras, formas_do_time(m["homeTeam"], contagem))
        fora = melhor_forma(palavras, formas_do_time(m["awayTeam"], contagem))
        if not casa or not fora:
            continue
        nota = casa[0] + fora[0] + (1 if casa[1] < fora[1] else 0)
        distancia = abs((datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")) - agora).total_seconds())
        candidatos.append((-nota, distancia, m))
    if not candidatos:
        return None
    candidatos.sort(key=lambda c: (c[0], c[1]))
    return candidatos[0][2]


def nome(time_):
    curto = time_.get("shortName") or time_.get("name") or ""
    return NOMES.get(curto, curto)


def jogo_da_api(m):
    placar = (m.get("score") or {}).get("fullTime") or {}
    encerrado = m.get("status") in ("FINISHED", "AWARDED")
    comp = m.get("competition") or {}
    return {
        "id": m["id"],
        "inicio": m["utcDate"].replace("+00:00", "Z"),
        "mandante": nome(m["homeTeam"]),
        "visitante": nome(m["awayTeam"]),
        "siglaMandante": m["homeTeam"].get("tla") or "",
        "siglaVisitante": m["awayTeam"].get("tla") or "",
        "escudoMandante": m["homeTeam"].get("crest") or "",
        "escudoVisitante": m["awayTeam"].get("crest") or "",
        "competicao": COMPETICOES.get(comp.get("code"), comp.get("name") or ""),
        "encerrado": encerrado,
        "aoVivo": m.get("status") in ("IN_PLAY", "PAUSED"),
        "situacao": m.get("status") or "",
        "golsMandante": placar.get("home") if encerrado else None,
        "golsVisitante": placar.get("away") if encerrado else None,
    }


def jogo_manual(linha):
    data, hora = (linha.get("data") or "").strip(), (linha.get("hora") or "").strip() or "00:00"
    casa, fora = (linha.get("mandante") or "").strip(), (linha.get("visitante") or "").strip()
    if not (data and casa and fora):
        return None
    try:
        partes = [int(x) for x in re.split(r"[/.-]", data)]
        dia, mes = partes[0], partes[1]
        ano = partes[2] if len(partes) > 2 else datetime.now(BRASILIA).year
        ano = ano + 2000 if ano < 100 else ano
        h, mi = [int(x) for x in hora.replace("h", ":").split(":")[:2]]
        inicio = datetime(ano, mes, dia, h, mi, tzinfo=BRASILIA).astimezone(timezone.utc)
    except (ValueError, IndexError):
        return None
    gm, gv = (linha.get("gols_mandante") or "").strip(), (linha.get("gols_visitante") or "").strip()
    encerrado = gm.isdigit() and gv.isdigit()
    return {
        "id": None,
        "inicio": inicio.isoformat().replace("+00:00", "Z"),
        "mandante": casa, "visitante": fora, "siglaMandante": "", "siglaVisitante": "",
        "escudoMandante": "", "escudoVisitante": "",
        "competicao": (linha.get("competicao") or "").strip(),
        "encerrado": encerrado, "aoVivo": False,
        "golsMandante": int(gm) if encerrado else None,
        "golsVisitante": int(gv) if encerrado else None,
    }


def ler_planilha(texto):
    leitor = csv.DictReader(io.StringIO(texto))
    linhas = []
    for n, linha in enumerate(leitor, start=2):
        linha = {(k or "").strip().lower(): (v or "").strip() for k, v in linha.items()}
        if any(linha.get(c) for c in ("link", "mandante", "visitante")):
            linha["_n"] = n
            linhas.append(linha)
    return linhas


def baixar_planilha():
    pedido = urllib.request.Request(PLANILHA_CSV, headers={"User-Agent": "eurao-site"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            texto = r.read().decode("utf-8-sig")
    except urllib.error.URLError as e:
        sys.exit(f"Não consegui baixar a planilha: {e}. Nada foi alterado.")
    if "link" not in texto.splitlines()[0].lower():
        sys.exit("A planilha não tem a coluna 'link' na linha 1. Nada foi alterado.")
    return texto


def baixar_por_id(chave, ids):
    """Busca direto pelo número os jogos já ligados a linhas da planilha (placar e situação atuais)."""
    achados = {}
    ids = sorted(set(ids))
    for i in range(0, len(ids), 50):
        lote = ids[i:i + 50]
        try:
            resposta = baixar(chave, URL_POR_ID.format(ids=",".join(str(x) for x in lote)))
        except SystemExit as e:
            print(f"Busca pelo número falhou ({e}); tentando um por um.")
            resposta = {"matches": []}
            for x in lote[:8]:
                try:
                    resposta["matches"].append(baixar(chave, f"https://api.football-data.org/v4/matches/{x}"))
                except SystemExit as e2:
                    print(f"Jogo {x}: {e2}")
        for m in resposta.get("matches", []):
            if m.get("id"):
                achados[m["id"]] = m
    print(f"{len(achados)} de {len(ids)} jogos ligados atualizados pelo número.")
    return achados


def baixar_partidas(chave, hoje):
    partidas = {}
    for de, ate in JANELAS:
        url = URL_PARTIDAS.format(de=(hoje + timedelta(days=de)).isoformat(), ate=(hoje + timedelta(days=ate)).isoformat())
        for m in baixar(chave, url).get("matches", []):
            partidas[m["id"]] = m
    print(f"{len(partidas)} partidas na janela de busca.")
    return list(partidas.values())


def main():
    agora = datetime.now(timezone.utc)
    chave_api = None
    if len(sys.argv) == 4 and sys.argv[1] == "--arquivo":
        planilha = Path(sys.argv[2]).read_text(encoding="utf-8")
        partidas = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")).get("matches", [])
    else:
        chave = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
        if not chave:
            sys.exit("Falta o secret FOOTBALL_DATA_API_KEY (Settings > Secrets and variables > Actions).")
        planilha = baixar_planilha()
        partidas = baixar_partidas(chave, agora.date())
        chave_api = chave

    antigo = {}
    if SAIDA.exists():
        try:
            antigo = json.loads(SAIDA.read_text(encoding="utf-8"))
        except ValueError:
            antigo = {}
    vinculos = dict(antigo.get("vinculos", {}))
    por_id = {m["id"]: m for m in partidas}
    # Jogos ligados que ficaram fora da janela de datas e ainda não têm resultado final
    guardados_antes = {j["id"]: j for j in antigo.get("jogos", []) if j.get("id")}
    faltando = [i for i in vinculos.values() if i not in por_id and not guardados_antes.get(i, {}).get("encerrado")]
    if faltando and chave_api:
        por_id.update(baixar_por_id(chave_api, faltando))
    guardados = {j["id"]: j for j in antigo.get("jogos", []) if j.get("id")}

    jogos, pendentes, usados = [], [], {}
    for linha in ler_planilha(planilha):
        link = linha.get("link", "")
        chave_link = " ".join(palavras_do_link(link)) or link
        jogo = None
        if link:
            id_ = vinculos.get(chave_link)
            if id_ and id_ in por_id:
                jogo = jogo_da_api(por_id[id_])
                velho = guardados.get(id_)
                if velho and velho.get("encerrado") and not jogo["encerrado"] and not jogo["aoVivo"]:
                    # Um jogo que já terminou nunca volta a "não terminado" por oscilação da API
                    for campo in ("encerrado", "golsMandante", "golsVisitante"):
                        jogo[campo] = velho[campo]
            elif id_ and id_ in guardados:
                jogo = dict(guardados[id_])  # jogo antigo, fora da janela: mantém o que já sabíamos
            else:
                achado = encontrar(link, partidas, agora)
                if achado:
                    jogo = jogo_da_api(achado)
                    vinculos[chave_link] = achado["id"]
        if not jogo:
            jogo = jogo_manual(linha)
        if not jogo:
            pendentes.append({"linha": linha["_n"], "link": link, "motivo": "jogo não encontrado; preencha as colunas cinzas"})
            continue
        status = linha.get("status", "").lower()
        jogo["status"] = "confirmado" if status.startswith("conf") else "planejado"
        jogo["video"] = linha.get("video", "")
        jogo["linha"] = linha["_n"]
        if jogo["id"] and jogo["id"] in usados:
            pendentes.append({"linha": linha["_n"], "link": link, "motivo": f"mesmo jogo da linha {usados[jogo['id']]}"})
            continue
        if jogo["id"]:
            usados[jogo["id"]] = linha["_n"]
            print(f"Linha {linha['_n']}: {jogo['mandante']} x {jogo['visitante']} -> {jogo.get('situacao', '?')} "
                  f"{jogo['golsMandante']}-{jogo['golsVisitante']}")
        jogos.append(jogo)

    # Esquece vínculos de links que saíram da planilha
    vivos = {" ".join(palavras_do_link(l.get("link", ""))) for l in ler_planilha(planilha)}
    vinculos = {k: v for k, v in vinculos.items() if k in vivos}

    novo = {"jogos": jogos, "pendentes": pendentes, "vinculos": vinculos}
    if all(antigo.get(c) == novo[c] for c in novo):
        print(f"Nada mudou ({len(jogos)} jogos, {len(pendentes)} pendentes).")
        return
    novo["atualizado"] = agora.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Agenda salva: {len(jogos)} jogos, {len(pendentes)} pendentes.")
    for p in pendentes:
        print(f"  Pendente, linha {p['linha']}: {p['link'] or '(sem link)'} -> {p['motivo']}")


if __name__ == "__main__":
    try:
        main()
    except ForaDoAr as e:
        # Instabilidade passageira da football-data.org: a agenda atual continua no ar
        # e a execução seguinte (15 min depois) tenta de novo, sem e-mail de falha.
        print(f"{e} Nada foi alterado; a próxima execução tenta de novo.")
        sys.exit(0)
