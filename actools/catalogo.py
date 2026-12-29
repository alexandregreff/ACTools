"""Dados iniciais de um banco novo. Preços em centavos.

tipo "faixa":  o preço unitário depende da quantidade (linhas: min, preco); com uma linha só, é preço único
tipo "opcoes": o cliente escolhe uma opção de preço fixo (linhas: rotulo, preco)
"""
from .lista_produtos import LISTA
from .servicos import SERVICOS, SUBSTITUIDOS

_CORES = ("rosa", "azul", "amarelo", "preto")
_CATEGORIAS = sorted({p[3] for p in LISTA})

PRODUTOS = [
    dict(codigo=codigo, ean=ean, nome=nome, detalhe=detalhe, categoria=categoria,
         cor=_CORES[_CATEGORIAS.index(categoria) % len(_CORES)], tipo="faixa",
         linhas=[{"min": 1, "preco": preco}], prazo="", pagamento="")
    for codigo, nome, detalhe, categoria, preco, ean in LISTA if codigo not in SUBSTITUIDOS
] + SERVICOS

LOJA = {
    "nome": "Arte Cópias Canoas",
    "telefone": "(51) 99133-3229",
    "email": "artecopiascanoas@gmail.com",
    "instagram": "@artecopiascanoass",
    "site": "artecopiascanoas.com.br",
    "endereco": "Rua Candido Machado, 298 - Centro - Canoas/RS",
    "validade_dias": 15,
}
