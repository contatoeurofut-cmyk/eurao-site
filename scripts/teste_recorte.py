"""Teste temporário: recorta (tira o fundo) de algumas fotos do Commons. Não mexe no site."""
import io, urllib.request, urllib.parse
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from rembg import remove, new_session

FOTOS = {
    "mbappe": "Kylian Mbappe France v Senegal 16 June 2026-391 (cropped).jpg",
    "raphinha": "Raphinha Brazil V Morocco 13 June 2026-133 (cropped).jpg",
    "rice": "Declan Rice England v Ghana 23 June 2026-150 (cropped).jpg",
    "yamal": "Lamine Yamal Argentina v Spain 19 July 2026-214 (new cropped).jpg",
    "bellingham": "Jude Bellingham England v Ghana 23 June 2026-061 (second cropped).jpg",
    "guler": "Arda Güler 2025 (cropped).jpg",
    "vuskovic": "Luka Vuskovic Croatia v Portugal 2 July 2026-020.jpg",
    "valverde": "Federico Valverde 2021 (cropped).jpg",
}
UA = "EuraoEscalacao/1.0 (https://eurao.com.br; contato via GitHub contatoeurofut-cmyk)"
SAIDA = Path("recortes"); SAIDA.mkdir(exist_ok=True)
modelo = Path("yunet.onnx")
modelo.write_bytes(urllib.request.urlopen("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx").read())
sessao = new_session("birefnet-portrait")
for nome, arq in FOTOS.items():
    url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(arq.replace(" ", "_")) + "?width=800"
    img = Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA})).read())).convert("RGB")
    corte = remove(img, session=sessao)                      # RGBA sem fundo
    bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    det = cv2.FaceDetectorYN.create(str(modelo), "", (w, h), 0.8, 0.3, 50)
    _, faces = det.detect(bgr)
    if faces is None:
        print(nome, "sem rosto"); continue
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])[:4]
    # cabeça e ombros: 3,1 rostos de largura, começando um pouco acima da testa
    lado = fw * 3.1
    cx = x + fw / 2
    x0, y0 = cx - lado / 2, y - fh * 0.75
    caixa = (int(x0), int(y0), int(x0 + lado), int(y0 + lado * 1.05))
    final = Image.new("RGBA", (caixa[2] - caixa[0], caixa[3] - caixa[1]), (0, 0, 0, 0))
    final.paste(corte.crop(caixa), (0, 0))
    final = final.resize((300, int(300 * 1.05)), Image.LANCZOS)
    buf = io.BytesIO(); final.save(buf, "WEBP", lossless=True)
    import base64
    print("IMG", nome, base64.b64encode(buf.getvalue()).decode())
