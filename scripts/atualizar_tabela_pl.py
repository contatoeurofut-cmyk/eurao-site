"""Atualiza data/pl-tabela.json com a classificação da Premier League 2026/27.

Roda no GitHub Actions (workflow "Atualizar tabela da Premier League"), uma vez por hora.
A chave da API fica no secret FOOTBALL_DATA_API_KEY e nunca é impressa.

A cada execução o arquivo guarda o horário da verificação; "atualizado" só muda quando a classificação muda. Se algo der errado
(chave inválida, time não reconhecido, resposta estranha), o script para com erro
e o arquivo antigo continua no ar.

Teste local sem a API:  python scripts/atualizar_tabela_pl.py --arquivo resposta.json
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://api.football-data.org/v4/competitions/PL/standings?season=2026"
SAIDA = Path(__file__).resolve().parent.parent / "data" / "pl-tabela.json"
TENTATIVAS = 3
ESPERA_MAXIMA = 90  # segundos

# Os 20 clubes da previsão: código usado no site -> pedaço do nome na API
CLUBES = {
    "ARS": "arsenal", "AVL": "aston villa", "BOU": "bournemouth", "BRE": "brentford",
    "BHA": "brighton", "CHE": "chelsea", "COV": "coventry", "CRY": "crystal palace",
    "EVE": "everton", "FUL": "fulham", "HUL": "hull", "IPS": "ipswich",
    "LEE": "leeds", "LIV": "liverpool", "MCI": "manchester city", "MUN": "manchester united",
    "NEW": "newcastle", "NFO": "nottingham", "SUN": "sunderland", "TOT": "tottenham",
}


def baixar(chave):
    """Busca a classificação respeitando o limite de requisições da football-data.org.

    A API informa nos cabeçalhos X-RequestsAvailable (quantas requisições ainda restam)
    e X-RequestCounter-Reset (em quantos segundos o contador zera). Se não restar nenhuma,
    ou se a API responder 429, esperamos o tempo indicado antes de tentar de novo.
    """
    pedido = urllib.request.Request(URL, headers={"X-Auth-Token": chave, "User-Agent": "eurao-site"})
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as r:
                restantes = r.headers.get("X-RequestsAvailable") or r.headers.get("X-Requests-Available-Minute")
                zera = r.headers.get("X-RequestCounter-Reset")
                print(f"Resposta 200. Requisições restantes: {restantes}, contador zera em {zera}s.")
                limites = {k: v for k, v in r.headers.items() if "request" in k.lower()}
                print(f"Cabeçalhos de limite recebidos: {limites}")
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            zera = e.headers.get("X-RequestCounter-Reset") if e.headers else None
            if e.code == 429 and tentativa < TENTATIVAS:
                espera = min(int(zera or 60) + 1, ESPERA_MAXIMA)
                print(f"Limite atingido (429). Esperando {espera}s antes de tentar de novo.")
                time.sleep(espera)
                continue
            if e.code in (400, 401, 403):
                sys.exit(f"A API recusou a chave (HTTP {e.code}). Confira o secret FOOTBALL_DATA_API_KEY.")
            sys.exit(f"Erro HTTP {e.code} da football-data.org.")
        except urllib.error.URLError as e:
            if tentativa < TENTATIVAS:
                print(f"Falha de conexão ({e.reason}). Tentando de novo em 20s.")
                time.sleep(20)
                continue
            sys.exit(f"Não consegui falar com a football-data.org: {e.reason}")
    sys.exit("Desisti depois de várias tentativas.")


def codigo_do_time(nome):
    nome = nome.lower()
    achados = [cod for cod, trecho in CLUBES.items() if trecho in nome]
    return achados[0] if len(achados) == 1 else None


def montar(resposta):
    temporada = resposta.get("season") or {}
    if not str(temporada.get("startDate", "")).startswith("2026"):
        sys.exit(f"A API devolveu outra temporada ({temporada.get('startDate')}). Nada foi alterado.")
    total = next((s for s in resposta.get("standings", []) if s.get("type") == "TOTAL"), None)
    if not total or len(total.get("table", [])) != 20:
        sys.exit("A classificação veio incompleta. Nada foi alterado.")

    times = []
    for linha in total["table"]:
        time_ = linha["team"]
        cod = codigo_do_time(time_.get("name", "")) or codigo_do_time(time_.get("shortName", ""))
        if not cod:
            sys.exit(f"Não reconheci o time '{time_.get('name')}'. Nada foi alterado.")
        times.append({
            "cod": cod,
            "pos": linha["position"],
            "pts": linha["points"],
            "j": linha["playedGames"],
            "sg": linha.get("goalDifference"),
            "escudo": time_.get("crest") or "",
        })

    codigos = sorted(t["cod"] for t in times)
    if codigos != sorted(CLUBES):
        sys.exit("A lista de times não bate com os 20 clubes da previsão. Nada foi alterado.")
    if sorted(t["pos"] for t in times) != list(range(1, 21)):
        sys.exit("As posições não vão de 1 a 20. Nada foi alterado.")

    times.sort(key=lambda t: t["pos"])
    return {
        "temporada": "2026/27",
        "rodada": temporada.get("currentMatchday"),
        "final": all(t["j"] == 38 for t in times),
        "times": times,
    }


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--arquivo":
        resposta = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    else:
        chave = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
        if not chave:
            sys.exit("Falta o secret FOOTBALL_DATA_API_KEY (Settings > Secrets and variables > Actions).")
        resposta = baixar(chave)

    novo = montar(resposta)

    antigo = None
    if SAIDA.exists():
        try:
            antigo = json.loads(SAIDA.read_text(encoding="utf-8"))
        except ValueError:
            antigo = None
    agora = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    campos = ("rodada", "final", "times")
    mudou = not (antigo and all(antigo.get(c) == novo[c] for c in campos))
    # "atualizado": quando a classificação mudou pela última vez.
    # "verificado": quando a classificação foi conferida pela última vez (toda hora). É o horário que o site mostra.
    novo["atualizado"] = agora if mudou else antigo.get("atualizado", agora)
    novo["verificado"] = agora
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lider = novo["times"][0]["cod"]
    if not mudou:
        print("A classificação não mudou. Só o horário da verificação foi salvo.")
        return
    print(f"Tabela salva: rodada {novo['rodada']}, líder {lider}, final={novo['final']}.")


if __name__ == "__main__":
    main()
