"""Desenha o orçamento em PDF (A4) com a identidade visual da loja."""
import re
from datetime import datetime, timedelta
from functools import cache

from PIL import Image
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .caminhos import WEB

rl_config.useA85 = 0  # imagens gravadas direto, sem virar texto: PDF menor e mais rápido
ROSA, AZUL, AMARELO, PRETO = map(HexColor, ("#ff3fb0", "#29b6f0", "#ffe11a", "#111111"))
ROSA_CLARO, CINZA, BRANCO = map(HexColor, ("#fff0f8", "#777777", "#ffffff"))
FUNDO = "#ffc3e5"  # rosa do cabeçalho
L, A = A4
M = 42           # margem
RODAPE = 78      # altura reservada para o rodapé
CONTATOS = (("telefone", "phone"), ("email", "email"), ("instagram", "instagram"), ("site", "website"))  # dado, ícone
X_QTD, X_UNIT, X_TOTAL = L - M - 190, L - M - 100, L - M - 16
LARG_DESC = X_QTD - 50 - (M + 16)


def reais(centavos):
    return "R$ " + f"{centavos / 100:,.2f}".translate(str.maketrans(",.", ".,"))


def _imagem(arquivo, cor_fundo):
    """Imagem já sobre a cor do fundo: com transparência, os leitores de PDF deixam a borda serrilhada."""
    with Image.open(WEB / arquivo) as img:
        img = img.convert("RGBA")
    fundo = Image.new("RGBA", img.size, cor_fundo)
    fundo.alpha_composite(img)
    return ImageReader(fundo.convert("RGB"))


def observacoes(orc):
    """Condições do orçamento escritas como frases, seguidas do que foi digitado em Observações."""
    validade = datetime.fromisoformat(orc["criado_em"]) + timedelta(days=orc["validade_dias"])
    frases = [f"Esse orçamento é válido até {validade:%d/%m/%Y}"]
    prazo = orc["prazo"].strip()
    if prazo and prazo.lower() != "sem entrega":
        tempo = re.fullmatch(r"(?:até\s+)?(\d+\s+(?:dia|hora|semana|m[eê]s).*)", prazo, re.I)
        frases.append(f"O prazo de entrega é de até {tempo[1]}" if tempo else f"Prazo de entrega: {prazo}")
    formas = [f for f in orc["pagamento"].split(", ") if f]
    if formas:
        nomes = [f.lower() if f in ("Cartão de crédito", "Cartão de débito", "Dinheiro") else f for f in formas]
        lista = " ou ".join(filter(None, (", ".join(nomes[:-1]), nomes[-1])))
        frases.append(("Formas de pagamento aceitas: " if " ou " in lista else "Forma de pagamento aceita: ") + lista)
    if "Cartão de crédito" in formas:
        frases.append("No cartão de crédito, compras acima de R$ 100,00 podem ser parceladas em até 3 vezes")
    if orc["obs"]:
        frases.append(orc["obs"])
    return frases


def _quebrar(s, fonte, tam, larg):
    """Divide em linhas; uma palavra maior que a linha (um link, por exemplo) também é quebrada."""
    linhas = []
    for linha in simpleSplit(s, fonte, tam, larg):
        while pdfmetrics.stringWidth(linha, fonte, tam) > larg:
            n = len(linha) - 1
            while n > 1 and pdfmetrics.stringWidth(linha[:n], fonte, tam) > larg:
                n -= 1
            linhas.append(linha[:n])
            linha = linha[n:]
        linhas.append(linha)
    return linhas


@cache
def _fontes():  # uma vez só: ler as fontes é metade do tempo de gerar o PDF
    for peso in ("Regular", "Medium", "SemiBold", "Bold"):
        pdfmetrics.registerFont(TTFont(f"P-{peso}", str(WEB / "fonts" / f"Poppins-{peso}.ttf")))


def gerar(orc, loja, destino):
    _fontes()
    c = Canvas(str(destino), pagesize=A4)
    numero = f"{orc['id']:04d}"
    c.setTitle(f"Orçamento {numero} - {loja['nome']}")
    c.setAuthor(loja["nome"])

    icones = {dado: _imagem(f"icons/{icone}.png", "#111111") for dado, icone in CONTATOS}

    def texto(x, y, s, fonte="Regular", tam=10, cor=PRETO, lado="e"):
        c.setFont(f"P-{fonte}", tam)
        c.setFillColor(cor)
        {"e": c.drawString, "d": c.drawRightString, "c": c.drawCentredString}[lado](x, y, s)

    def caixa(x, y, w, h, cor, raio=None):
        c.setFillColor(cor)
        c.roundRect(x, y, w, h, min(raio or h / 2, h / 2), stroke=0, fill=1)

    def ajustar(s, fonte, tam):
        while tam > 5 and pdfmetrics.stringWidth(s, f"P-{fonte}", tam) > L - 2 * M - 30:
            tam -= 0.25
        return tam

    def rodape():
        contatos = [(k, loja[k]) for k, _ in CONTATOS if loja[k]]
        caixa(M, 30, L - 2 * M, 28, PRETO)
        # medidas proporcionais à letra, para tudo encolher junto quando não couber
        icone, folga, entre = 1.5, 0.5, 1.9
        largs = [icone + folga + pdfmetrics.stringWidth(s, "P-Medium", 1) for _, s in contatos]
        total = sum(largs) + entre * (len(largs) - 1)
        tam = min(8.5, (L - 2 * M - 30) / total) if contatos else 0
        x = (L - total * tam) / 2
        for (k, s), larg in zip(contatos, largs):
            c.drawImage(icones[k], x, 44 - icone * tam / 2, icone * tam, icone * tam)
            texto(x + (icone + folga) * tam, 44 - 0.35 * tam, s, "Medium", tam, BRANCO)
            x += (larg + entre) * tam
        if loja["endereco"]:
            texto(L / 2, 64, loja["endereco"], "Regular", ajustar(loja["endereco"], "Regular", 8.5), PRETO, "c")

    def cabecalho_tabela(y):
        for x, s, lado in ((M + 16, "DESCRIÇÃO", "e"), (X_QTD, "QTD.", "d"),
                           (X_UNIT, "UNITÁRIO", "d"), (X_TOTAL, "TOTAL", "d")):
            texto(x, y, s, "SemiBold", 7.5, CINZA, lado)
        return y - 10

    def nova_pagina():  # o rodapé vai só na última página
        c.showPage()
        texto(M, A - 50, f"Orçamento {numero}", "Bold", 12)
        texto(L - M, A - 50, "continuação", "Regular", 9, CINZA, "d")
        return A - 78

    # cabeçalho
    c.setFillColor(HexColor(FUNDO))
    c.rect(0, A - 128, L, 128, stroke=0, fill=1)
    c.drawImage(_imagem("icon.png", FUNDO), M - 6, A - 106, 82, 82)
    x = M + 88
    texto(x, A - 66, "Orçamento", "Bold", 28)
    texto(x, A - 86, loja["nome"], "SemiBold", 11.5)
    caixa(L - M - 92, A - 70, 92, 28, AMARELO)
    texto(L - M - 46, A - 60.5, f"Nº {numero}", "Bold", 12, PRETO, "c")
    criado = datetime.fromisoformat(orc["criado_em"])
    texto(L - M - 46, A - 86, f"{criado:%d/%m/%Y}", "Medium", 9.5, PRETO, "c")

    y = A - 160
    if orc["cliente"] or orc["telefone"]:
        texto(M + 16, y, "CLIENTE" if orc["cliente"] else "TELEFONE", "SemiBold", 7.5, CINZA)
        if orc["cliente"] and orc["telefone"]:
            texto(X_TOTAL, y, "TELEFONE", "SemiBold", 7.5, CINZA, "d")
        for i, linha in enumerate(_quebrar(orc["cliente"] or orc["telefone"], "P-SemiBold", 14, L - 2 * M - 150)):
            y -= 18
            texto(M + 16, y, linha, "SemiBold", 14)
            if i == 0 and orc["cliente"] and orc["telefone"]:
                texto(X_TOTAL, y, orc["telefone"], "Medium", 10, PRETO, "d")
        y -= 32

    # itens
    y = cabecalho_tabela(y)
    for n, item in enumerate(orc["itens"]):
        desc = _quebrar(item["descricao"], "P-Medium", 10, LARG_DESC)
        det = _quebrar(item["detalhe"], "P-Regular", 8.5, LARG_DESC)
        h = 18 + 13 * len(desc) + 11 * len(det)
        if y - h < M:  # os totais vêm depois e reservam o espaço do rodapé
            y = cabecalho_tabela(nova_pagina())
        if n % 2 == 0:
            caixa(M, y - h, L - 2 * M, h, ROSA_CLARO, 16)
        ty = y - 18.5
        for linha in desc:
            texto(M + 16, ty, linha, "Medium", 10)
            ty -= 13
        for linha in det:
            texto(M + 16, ty + 1, linha, "Regular", 8.5, CINZA)
            ty -= 11
        meio = y - h / 2 - 3.5
        texto(X_QTD, meio, f"{item['qtd']:,}".replace(",", "."), "Medium", 10, PRETO, "d")
        texto(X_UNIT, meio, reais(item["preco"]), "Regular", 10, PRETO, "d")
        texto(X_TOTAL, meio, reais(item["qtd"] * item["preco"]), "Bold", 10, PRETO, "d")
        y -= h + 2

    # totais
    if y - (104 if orc["desconto"] else 60) < RODAPE:
        y = nova_pagina()
    y -= 14
    if orc["desconto"]:
        rotulo = "Desconto"
        if orc["desconto_tipo"] == "percentual":
            rotulo += f" ({min(orc['desconto_valor'], 10000) / 100:g}%)".replace(".", ",")
        for r, v in (("Subtotal", reais(orc["subtotal"])), (rotulo, "- " + reais(orc["desconto"]))):
            y -= 14
            texto(X_UNIT, y, r, "Regular", 10, CINZA, "d")
            texto(X_TOTAL, y, v, "Medium", 10, PRETO, "d")
            y -= 4
        y -= 8
    valor = reais(orc["total"])
    larg = max(230, pdfmetrics.stringWidth(valor, "P-Bold", 17) + 100)
    caixa(L - M - larg, y - 38, larg, 38, ROSA)
    texto(L - M - larg + 20, y - 24, "Total", "SemiBold", 12, BRANCO)
    texto(X_TOTAL, y - 25, valor, "Bold", 17, BRANCO, "d")
    y -= 62

    # observações
    if y - 34 < RODAPE:
        y = nova_pagina()
    texto(M + 16, y - 8, "OBSERVAÇÕES", "SemiBold", 7.5, CINZA)
    y -= 18
    for n, frase in enumerate(observacoes(orc)):
        for i, linha in enumerate(_quebrar(frase, "P-Regular", 9.5, L - 2 * M - 48)):
            if y - 16 < RODAPE:
                y = nova_pagina()
            if i == 0:
                c.setFillColor((AMARELO, AZUL, ROSA, PRETO)[n % 4])
                c.circle(M + 20, y - 7, 4, stroke=0, fill=1)
            texto(M + 32, y - 10.5, linha, "Regular", 9.5)
            y -= 14
        y -= 5
    rodape()
    c.save()
