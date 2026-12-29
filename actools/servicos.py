"""Serviços da tabela de preços da loja (referencias/paginas, 28/12/2026). Preços em centavos.

Faixa: o preço unitário muda sozinho conforme a quantidade. Opções: cada opção tem preço fechado.
Quem substitui um item da lista antiga fica com o código dele; os outros não têm código."""

CATEGORIA = "Impressões e serviços"

# Códigos da lista antiga que esta tabela substitui (inclui os reaproveitados abaixo).
SUBSTITUIDOS = {
    "34", "38", "45", "102", "103", "104", "343",  # impressão e xerox A4 preto e branco
    "42", "141", "625", "626",  # A4 colorida
    "627", "628", "87",  # A3
    "51", "631", "635", "636", "91",  # 120 g e 180 g
    "55", "632", "634",  # couché
    "60", "92", "633",  # adesiva e fotográfica
    "50", "215", "68", "88", "89", "90",  # plastificação e encadernação
    "46", "47", "49", "57", "325", "657", "159", "393",  # contratos, scanner, corte, panfletos, currículo e digitação
}

_PRODUCAO = dict(prazo="6/7 dias úteis", pagamento="50% de entrada e restante na entrega")


def _produto(nome, detalhe, codigo, tipo, linhas, prazo="", pagamento=""):
    return dict(codigo=codigo, ean="", nome=nome, detalhe=detalhe, categoria=CATEGORIA, cor="amarelo",
                tipo=tipo, linhas=linhas, prazo=prazo, pagamento=pagamento)


def _faixa(nome, detalhe, minimos, precos, codigo=""):
    linhas = [{"min": m, "preco": p} for m, p in zip(minimos, precos, strict=True)]
    return _produto(nome, detalhe, codigo, "faixa", linhas)


def _unico(nome, preco, detalhe="", codigo=""):
    return _faixa(nome, detalhe, [1], [preco], codigo)


def _opcoes(nome, detalhe, opcoes, codigo="", **k):
    return _produto(nome, detalhe, codigo, "opcoes", [{"rotulo": r, "preco": p} for r, p in opcoes], **k)


def _tiragens(nome, detalhe, tabela):
    """tabela: (unidades, preço só frente, preço frente e verso); None = não é feito."""
    opcoes = [(f"{un} un · {lado}", preco) for un, frente, verso in tabela
              for lado, preco in (("somente frente", frente), ("frente e verso", verso)) if preco is not None]
    return _opcoes(nome, detalhe, opcoes, **_PRODUCAO)


_PB = (1, 20, 50, 100, 500, 1001)  # a tabela repete o 500 em duas faixas: vale o preço menor
_COR = (1, 20, 30, 100)
_ESPECIAL = (1, 10, 20, 30, 40, 50)
_FOTO = (1, 11, 21, 61)
_FOLHAS = (1, 5, 10, 20)
_PLAST = (1, 10, 20, 30)


def _plastificacao(sem, com):
    return [("Sem plastificação", sem), ("Com plastificação", com)]


SERVICOS = [
    # páginas 1 e 2
    _faixa("Impressão A4 preto e branco", "Impressão ou xerox", _PB, (100, 70, 60, 45, 35, 25), "38"),
    _faixa("Impressão A4 colorida", "Impressão ou xerox", _COR, (260, 200, 180, 120), "42"),
    _faixa("Impressão A3 preto e branco", "Impressão ou xerox", _PB, (350, 300, 250, 200, 150, 100), "627"),
    _faixa("Impressão A3 colorida", "Impressão ou xerox", _COR, (500, 450, 400, 350), "628"),
    # páginas 3 e 4
    _faixa("Impressão A4 120 g / 180 g", "", _ESPECIAL, (350, 300, 260, 200, 180, 140), "51"),
    _faixa("Impressão A4 couché", "", _ESPECIAL, (500, 450, 400, 350, 300, 250), "55"),
    _faixa("Impressão A3 120 g / 180 g", "", _ESPECIAL, (700, 600, 500, 400, 300, 200), "91"),
    _faixa("Impressão A3 couché", "", _ESPECIAL, (1000, 950, 900, 850, 800, 750), "634"),
    _faixa("Impressão A4 adesiva", "", _ESPECIAL, (800, 700, 660, 500, 400, 300), "60"),
    _faixa("Impressão A3 adesiva", "", _ESPECIAL, (1600, 1500, 1400, 1300, 1200, 1100), "92"),
    _faixa("Impressão A4 fotográfica", "", _ESPECIAL, (600, 550, 500, 450, 400, 350), "633"),
    # página 5
    _faixa("Foto 20x25 cm", "Papel fotográfico", _FOTO, (500, 450, 400, 350)),
    _faixa("Foto 13x18 cm", "Papel fotográfico", _FOTO, (400, 350, 300, 250)),
    _faixa("Foto 10x15 cm", "Papel fotográfico", _FOTO, (350, 300, 250, 200)),
    _faixa("Foto 9x13 cm", "Papel fotográfico", _FOTO, (300, 250, 200, 150)),
    _faixa("Foto 7,5x5,5 cm", "Papel fotográfico", _FOTO, (250, 200, 150, 100)),
    _unico("Foto 3x4 cm", 1000, "Pacote com 6 fotos"),
    # página 6
    _faixa("Tag adesiva com corte", "Valor por folha", _FOLHAS, (1300, 1200, 1100, 1000)),
    _faixa("Tag adesiva sem corte", "Valor por folha", _FOLHAS, (800, 750, 700, 600)),
    _faixa("Tag 180 g com corte", "Valor por folha", _FOLHAS, (1000, 900, 800, 700)),
    _faixa("Tag 180 g sem corte", "Valor por folha", _FOLHAS, (750, 700, 650, 600)),
    # página 7
    _opcoes("Encadernação", "", [("Até 100 páginas", 750), ("Até 200 páginas", 1000), ("Até 300 páginas", 1500),
                                 ("Corte + encadernação de livro", 2000)], "88"),
    _faixa("Plastificação A4", "", _PLAST, (800, 700, 650, 600), "50"),
    _faixa("Plastificação A3", "", _PLAST, (1600, 1500, 1450, 1400), "215"),
    _unico("Plastificação metade", 550, "Pequenos documentos, carteirinhas etc.", "68"),
    # página 8
    _unico("Corte comum", 100, "Valor por folha", "57"),
    _unico("Corte complexo", 250, "Menores que 10 cm · valor por folha"),
    _unico("Furo", 50, "Valor por folha"),
    _unico("Arredondamento de cantos", 50, "Valor por folha"),
    # páginas 9 e 10
    _tiragens("Cartão de visita", "9x5 cm", [
        (100, 8500, 9900), (250, 9000, 10500), (500, 10200, 14800), (1000, 14500, 17500), (3000, 36000, 41875)]),
    _unico("Confecção de arte", 3000, "Cartão de visita ou panfleto"),
    _tiragens("Panfleto 7x10 cm", "", [
        (250, 10900, None), (500, 14100, None), (1000, None, 23540), (5000, None, 45200),
        (10000, None, 63215), (20000, None, 108100)]),
    _tiragens("Panfleto 10x14 cm", "", [
        (50, 14100, 14990), (100, 14900, 16000), (250, 22400, 28100), (500, 30300, 38700), (1000, 34500, 41100)]),
    _tiragens("Panfleto 10x15 cm", "", [
        (100, 11300, 14100), (250, 19000, 25700), (500, 26800, 34410), (1000, 27700, 36000), (2500, 53295, 60310)]),
    _tiragens("Panfleto 14x20 cm", "", [
        (50, 14800, 16400), (100, 22400, 27000), (250, 31500, 37500), (500, 44300, 48800),
        (1000, 58700, 75100), (2500, 96100, 105300)]),
    # página 11
    _opcoes("Comanda preto e branco", "Bloco com 100 folhas",
            [("Pequena (9x13)", 2500), ("Média (13x18)", 3600), ("Grande (A4)", 5000)]),
    _opcoes("Comanda colorida", "Bloco com 100 folhas",
            [("Pequena (9x13)", 5000), ("Média (13x18)", 9500), ("Grande (A4)", 12500)]),
    _opcoes("Ficha 4x6,5 cm", "Pacote com 50 unidades", _plastificacao(3500, 6500)),
    _opcoes("Marcador de páginas 6x21 cm", "Pacote com 50 unidades", _plastificacao(7100, 13000)),
    _opcoes("Marcador de páginas 6x15 cm", "Pacote com 50 unidades", _plastificacao(5500, 10000)),
    # página 12
    _opcoes("Placa pequena", "", _plastificacao(350, 900)),
    _opcoes("Placa média", "", _plastificacao(550, 1400)),
    _opcoes("Placa grande", "", _plastificacao(900, 2500)),
    # página 13 (na digitalização o preço é do serviço todo, não por página)
    _opcoes("Digitalização", "Scanner", [
        ("1 até 10 páginas (valor total)", 250), ("11 até 20 páginas (valor total)", 500),
        ("21 até 30 páginas (valor total)", 750), ("31 até 40 páginas (valor total)", 1000),
        ("41 até 50 páginas (valor total)", 1250), ("51 ou mais páginas (valor total)", 1500)], "49"),
    _unico("Contrato de aluguel", 3000, "", "47"),
    _unico("Contrato de compra e venda", 4000, "", "46"),
    _unico("Currículo simples", 1000),
    _unico("Currículo elaborado", 2000),
    _unico("Digitação simples", 800),
    _unico("Edição de arquivos", 500, "Valor a partir de, conforme a complexidade"),
    # página 14
    _unico("Consulta de boletos", 100, "Impressão à parte"),
    _unico("Acesso/assinatura gov.br", 500),
    _unico("Documentação de táxi", 800, "Impressão à parte"),
    _unico("Envio de e-mail", 500),
    _unico("Passar documento para pendrive", 500),
    _unico("Baixar arquivos para pendrive", 1000),
    _unico("Solicitações, cadastros e acesso a portais", 2000, "Valor a partir de, conforme a complexidade"),
    _unico("Formatação de textos", 250),
    # página 15
    _faixa("Polaroid com corte", "Valor por folha", _FOLHAS, (1000, 900, 800, 700)),
    _faixa("Polaroid sem corte", "Valor por folha", _FOLHAS, (750, 700, 650, 600)),
]
