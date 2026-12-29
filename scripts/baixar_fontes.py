"""Baixa as fontes da Escalação do Google Fonts para o site (roda uma vez no GitHub Actions)."""
import json
import re
import urllib.request
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "site" / "escalacao" / "fontes"
URL = ("https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900"
       "&family=Montserrat:wght@600;800;900&family=Barlow+Condensed:wght@600;800"
       "&family=Saira+Semi+Condensed:wght@600;800&family=Outfit:wght@600;800;900&display=swap")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60).read()


PASTA.mkdir(parents=True, exist_ok=True)
css = get(URL).decode()
blocos = re.findall(r"/\* ([\w-]+) \*/\s*@font-face \{(.*?)\}", css, re.S)
saida, manifesto, baixados = [], [], {}
for subset, corpo in blocos:
    if subset not in ("latin", "latin-ext"):
        continue
    prop = dict(re.findall(r"\s*([\w-]+):\s*([^;]+);", corpo))
    fam = prop["font-family"].strip("'\"")
    url = re.search(r"url\((.*?)\)", prop["src"]).group(1)
    if url not in baixados:
        nome = re.sub(r"[^a-z0-9]+", "-", fam.lower()) + "-" + subset + "-" + str(len(baixados)) + ".woff2"
        (PASTA / nome).write_bytes(get(url))
        baixados[url] = nome
    nome = baixados[url]
    item = {"familia": fam, "peso": prop.get("font-weight"), "largura": prop.get("font-stretch"),
            "estilo": prop.get("font-style", "normal"), "faixa": prop.get("unicode-range"), "arquivo": nome}
    manifesto.append(item)
    linhas = [f"  font-family: '{fam}';", f"  font-style: {item['estilo']};", f"  font-weight: {item['peso']};"]
    if item["largura"]:
        linhas.append(f"  font-stretch: {item['largura']};")
    linhas += ["  font-display: swap;", f"  src: url({nome}) format('woff2');", f"  unicode-range: {item['faixa']};"]
    saida.append("@font-face {\n" + "\n".join(linhas) + "\n}")
(PASTA / "fontes.css").write_text("/* Fontes do Google Fonts (licença OFL), servidas pelo próprio site */\n" + "\n".join(saida) + "\n")
(PASTA / "fontes.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1))
print(len(manifesto), "faces,", len(baixados), "arquivos")
