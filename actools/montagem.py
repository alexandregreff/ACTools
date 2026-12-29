"""Monta imagens em folhas A4 para impressão, com linhas de corte para a guilhotina. Medidas em centímetros."""
import base64
import io
import tempfile
from pathlib import Path

from PIL import ExifTags, Image, ImageCms, ImageOps
from reportlab import rl_config
from reportlab.lib.units import cm
from reportlab.pdfgen.canvas import Canvas

rl_config.useA85 = 0  # imagens gravadas direto, sem virar texto: PDF menor e mais rápido
LARG, ALT = 21.0, 29.7
DPI = 300
MODOS = ("preencher", "ajustar", "esticar", "original")
POSICOES = {"inicio": 0, "centro": .5, "fim": 1}
MAX_FOLHAS = 200


def _grade(colunas, fileiras, w, h):
    """Peças encostadas (um corte só entre elas), no centro da folha. Linhas de ponta a ponta."""
    x0, y0 = (LARG - colunas * w) / 2, (ALT - fileiras * h) / 2
    pecas = [(x0 + c * w, y0 + f * h, w, h) for f in range(fileiras) for c in range(colunas)]
    linhas = [(x0 + c * w, 0, x0 + c * w, ALT) for c in range(colunas + 1) if 0 < x0 + c * w < LARG]
    linhas += [(0, y0 + f * h, LARG, y0 + f * h) for f in range(fileiras + 1)]
    return pecas, linhas


def _marcador_6x15():
    """Cinco peças de 6x15 só cabem com quatro deitadas e uma em pé ao lado."""
    y0 = (ALT - 24) / 2
    pecas = [(0, y0 + 6 * i, 15, 6) for i in range(4)] + [(15, y0, 6, 15)]
    linhas = [(15, 0, 15, ALT), (0, y0, LARG, y0)]
    linhas += [(0, y0 + 6 * i, 15, y0 + 6 * i) for i in range(1, 5)] + [(15, y0 + 15, LARG, y0 + 15)]
    return pecas, linhas


BORDA = "Esta medida ocupa toda a largura da folha. A impressora pode deixar alguns milímetros em branco nas bordas laterais."


def _formato(grupo, nome, montagem, aviso=""):
    pecas, linhas = montagem
    return {"id": f"{grupo} {nome}", "grupo": grupo, "nome": nome, "pecas": pecas, "linhas": linhas, "aviso": aviso}


FORMATOS = [
    _formato("Tags", "3x3", _grade(6, 9, 3, 3)),
    _formato("Tags", "4x4", _grade(5, 7, 4, 4)),
    _formato("Tags", "5x5", _grade(4, 5, 5, 5)),
    _formato("Tags", "6x6", _grade(3, 4, 6, 6)),
    _formato("Tags", "7x7", _grade(2, 4, 7, 7)),
    _formato("Tags", "8x8", _grade(2, 3, 8, 8)),
    _formato("Fotos", "20x25", _grade(1, 1, 20, 25)),
    _formato("Fotos", "13x18", _grade(1, 2, 18, 13)),
    _formato("Fotos", "10x15", _grade(1, 2, 15, 10)),
    _formato("Fotos", "9x13", _grade(2, 2, 9, 13)),
    _formato("Fotos", "7,5x5,5", _grade(3, 3, 5.5, 7.5)),
    _formato("Fotos", "3x4", _grade(3, 2, 3, 4)),
    _formato("Marcadores de página", "6x21", _grade(1, 4, 21, 6), BORDA),
    _formato("Marcadores de página", "6x15", _marcador_6x15(),
             BORDA + " Na guilhotina, corte primeiro a linha vertical."),
]


def abrir_imagem(arquivo, lado=None):
    """Imagem na posição certa (fotos de celular), em RGB e com fundo branco no lugar da transparência.

    lado: menor tamanho que serve; as fotos JPEG já são lidas reduzidas, bem mais rápido.
    Devolve (imagem, dpi, tamanho original em pixels).
    """
    try:
        with Image.open(arquivo) as img:
            dpi = img.info.get("dpi", (0, 0))[0]
            perfil = img.info.get("icc_profile")
            tamanho = img.size[::-1] if img.getexif().get(ExifTags.Base.Orientation) in (5, 6, 7, 8) else img.size
            if lado:
                img.draft(None, (lado, lado))
            img = ImageOps.exif_transpose(img)
            if perfil and img.mode in ("RGB", "CMYK"):
                try:
                    img = ImageCms.profileToProfile(img, ImageCms.ImageCmsProfile(io.BytesIO(perfil)),
                                                    ImageCms.createProfile("sRGB"), outputMode="RGB")
                except ImageCms.PyCMSError:
                    pass  # perfil de cor com defeito: usa as cores como estão
            if img.has_transparency_data:
                img = img.convert("RGBA")
                fundo = Image.new("RGBA", img.size, "white")
                fundo.alpha_composite(img)
                img = fundo
            img = img.convert("RGB")
    except FileNotFoundError:
        raise ValueError(f"Não encontrei a imagem “{Path(arquivo).name}”. Ela foi movida ou apagada?") from None
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValueError(f"Não consegui abrir a imagem “{Path(arquivo).name}”.") from None
    return img, float(dpi) if dpi and dpi > 1 else float(DPI), tamanho  # sem resolução informada, considera 300 dpi


def miniatura(arquivo):
    """Dados para a tela: proporção, tamanho original em cm e uma cópia pequena."""
    img, dpi, (larg, alt) = abrir_imagem(arquivo, 1400)
    img.thumbnail((700, 700))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return {"nome": Path(arquivo).name, "larg": larg / dpi * 2.54, "alt": alt / dpi * 2.54,
            "src": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}


def encaixar(img, dpi, w, h, modo, posicao="centro", girar=False):
    """Prepara a imagem para uma peça de w x h. Devolve (imagem já cortada, (x, y, larg, alt) dentro da peça).

    A imagem deita ou levanta sozinha para acompanhar a peça; girar inverte essa escolha.
    """
    iw, ih = img.size
    deitar = ((iw - ih) * (w - h) < 0) != girar
    pw, ph = (h, w) if deitar else (w, h)
    if modo == "esticar":
        dw, dh = pw, ph
    elif modo == "original":
        dw, dh = iw / dpi * 2.54, ih / dpi * 2.54
    else:
        escala = (max if modo == "preencher" else min)(pw / iw, ph / ih)
        dw, dh = iw * escala, ih * escala
    p = POSICOES[posicao] if modo == "preencher" else .5
    dx, dy = (pw - dw) * p, (ph - dh) * p
    # só a parte que aparece na peça
    x0, y0, x1, y1 = max(dx, 0), max(dy, 0), min(dx + dw, pw), min(dy + dh, ph)
    caixa = ((x0 - dx) / dw * iw, (y0 - dy) / dh * ih, (x1 - dx) / dw * iw, (y1 - dy) / dh * ih)
    caixa = tuple(min(max(v, 0), lim) for v, lim in zip(caixa, (iw, ih, iw, ih)))
    tam = [max(1, round(min(b - a, cm_ / 2.54 * DPI)))
           for a, b, cm_ in ((caixa[0], caixa[2], x1 - x0), (caixa[1], caixa[3], y1 - y0))]
    img = img.resize(tam, Image.Resampling.LANCZOS, box=caixa)
    if not deitar:
        return img, (x0, y0, x1 - x0, y1 - y0)
    return img.transpose(Image.Transpose.ROTATE_270), (ph - y1, x0, y1 - y0, x1 - x0)


def gerar(formato_id, itens, arquivo):
    """itens: [{arquivo, qtd, modo, posicao, girar}]. Devolve o número de folhas."""
    formato = next((f for f in FORMATOS if f["id"] == formato_id), None)
    if not formato:
        raise ValueError("Escolha a medida.")
    if not itens:
        raise ValueError("Adicione pelo menos uma imagem.")
    for i in itens:
        if type(i["qtd"]) is not int or i["qtd"] < 1:
            raise ValueError("Confira a quantidade das imagens.")
        if i["modo"] not in MODOS or i["posicao"] not in POSICOES:
            raise ValueError("Encaixe inválido.")
    pecas = formato["pecas"]
    total = sum(i["qtd"] for i in itens)
    folhas = -(-total // len(pecas))
    if folhas > MAX_FOLHAS:
        raise ValueError(f"São {folhas} folhas. O máximo por PDF é {MAX_FOLHAS}.")

    with tempfile.TemporaryDirectory() as pasta:
        c = Canvas(str(arquivo), pagesize=(LARG * cm, ALT * cm))
        c.setTitle(f"Montagem {formato_id}")
        c.setViewerPreference("PrintScaling", "None")  # o leitor de PDF não deve reduzir a folha
        n = 0

        def fechar_folha():
            c.setLineWidth(.35)
            for x1, y1, x2, y2 in formato["linhas"]:
                c.line(x1 * cm, (ALT - y1) * cm, x2 * cm, (ALT - y2) * cm)
            c.showPage()

        for num, i in enumerate(itens):
            img, dpi, _ = abrir_imagem(i["arquivo"])
            prontas = {}  # a mesma imagem entra uma vez só no PDF, mesmo repetida
            for _ in range(i["qtd"]):
                x, y, w, h = pecas[n % len(pecas)]
                if (w, h) not in prontas:
                    pronta, onde = encaixar(img, dpi, w, h, i["modo"], i["posicao"], bool(i["girar"]))
                    jpg = str(Path(pasta) / f"{num}-{len(prontas)}.jpg")
                    pronta.save(jpg, "JPEG", quality=95, subsampling=0)
                    prontas[w, h] = jpg, onde
                jpg, (dx, dy, dw, dh) = prontas[w, h]
                c.drawImage(jpg, (x + dx) * cm, (ALT - y - dy - dh) * cm, dw * cm, dh * cm)
                n += 1
                if n % len(pecas) == 0:
                    fechar_folha()
        if n % len(pecas):
            fechar_folha()
        c.save()
    return folhas
