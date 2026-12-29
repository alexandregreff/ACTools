"""Importa e exporta os produtos em planilha do Excel (.xlsx).

Cada linha é um preço. Produto com mais de um preço ocupa várias linhas, repetindo o código e o nome.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation

from .banco import CORES, validar_produto

ABA = "Produtos"
# campo, título, largura, explicação
COLUNAS = (
    ("codigo", "Código", 11, "Código do produto. É por ele que o programa sabe qual produto atualizar."),
    ("nome", "Nome", 46, "Obrigatório."),
    ("detalhe", "Detalhe", 26, "Opcional. Aparece no orçamento, embaixo do nome."),
    ("categoria", "Categoria", 26, "Se ficar vazio, vai para “Outros”."),
    ("preco", "Preço", 12, "Obrigatório. Exemplo: 12,50"),
    ("min", "A partir de", 13, "Só para preço que muda com a quantidade. Use uma linha para cada quantidade."),
    ("rotulo", "Opção", 22, "Só para produto com opções (tamanho, acabamento). Use uma linha para cada opção."),
    ("ean", "Código de barras", 19, "Opcional."),
    ("prazo", "Prazo de entrega", 20, "Opcional. Prazo sugerido no orçamento."),
    ("pagamento", "Pagamento", 24, "Opcional. Pagamento sugerido no orçamento."),
    ("cor", "Cor", 11, "Opcional: rosa, azul, amarelo ou preto."),
)
EXEMPLOS = (
    {"codigo": "1001", "nome": "Caneta azul", "categoria": "Papelaria", "preco": 2.5},
    {"codigo": "1002", "nome": "Cartão de visita", "categoria": "Impressões", "preco": 0.5, "min": 100},
    {"codigo": "1002", "nome": "Cartão de visita", "categoria": "Impressões", "preco": 0.35, "min": 500},
    {"codigo": "1003", "nome": "Banner", "categoria": "Impressões", "preco": 45, "rotulo": "60 x 90 cm"},
    {"codigo": "1003", "nome": "Banner", "categoria": "Impressões", "preco": 80, "rotulo": "90 x 120 cm"},
)
TEXTOS = ("nome", "detalhe", "categoria", "ean", "prazo", "pagamento", "cor")


# --- exportar ---
def _tabela(aba, inicio, linhas):
    """Escreve o cabeçalho e as linhas (dicionários) a partir da linha `inicio`."""
    for col, (campo, titulo, largura, _) in enumerate(COLUNAS, 1):
        c = aba.cell(inicio, col, titulo)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="FF3FB0")
        c.alignment = Alignment(vertical="center")
        aba.column_dimensions[get_column_letter(col)].width = largura
    aba.row_dimensions[inicio].height = 22
    for n, linha in enumerate(linhas, inicio + 1):
        for col, (campo, *_) in enumerate(COLUNAS, 1):
            v = linha.get(campo)
            if v in (None, ""):
                continue
            c = aba.cell(n, col, v)
            if isinstance(v, str):
                c.data_type = "s"  # um nome começado com "=" não pode virar fórmula
                c.number_format = "@"
            elif campo == "preco":
                c.number_format = "#,##0.00"


def _aba_produtos(livro, linhas):
    aba = livro.active
    aba.title = ABA
    _tabela(aba, 1, linhas)
    aba.freeze_panes = "A2"
    campos = [c[0] for c in COLUNAS]
    for campo in ("codigo", "ean"):  # coluna de texto: o Excel não corta zeros nem troca por 7,89E+12
        aba.column_dimensions[get_column_letter(campos.index(campo) + 1)].number_format = "@"
    cor = get_column_letter(campos.index("cor") + 1)
    lista = DataValidation(type="list", formula1='"rosa,azul,amarelo,preto"', allow_blank=True)
    lista.add(f"{cor}2:{cor}10000")
    aba.add_data_validation(lista)
    return aba


def _gravar(livro, destino):
    try:
        livro.save(destino)
    except PermissionError:
        raise ValueError("Não consegui salvar. Se a planilha estiver aberta no Excel, feche e tente de novo.") from None


def exportar(produtos, destino):
    linhas = []
    for p in produtos:
        for l in p["linhas"]:
            unico = p["tipo"] == "faixa" and len(p["linhas"]) == 1 and l["min"] == 1
            linhas.append({**p, "preco": l["preco"] / 100, "min": None if unico else l.get("min"),
                           "rotulo": l.get("rotulo")})
    livro = Workbook()
    aba = _aba_produtos(livro, linhas)
    aba.auto_filter.ref = f"A1:{get_column_letter(len(COLUNAS))}{len(linhas) + 1}"
    _gravar(livro, destino)


def modelo(destino):
    livro = Workbook()
    _aba_produtos(livro, [])
    aba = livro.create_sheet("Como preencher")
    _tabela(aba, 1, EXEMPLOS)
    n = len(EXEMPLOS) + 3
    aba.cell(n, 1, f"Preencha a aba “{ABA}”. Esta aba é só explicação e não é importada.").font = Font(bold=True)
    for i, (_, titulo, _, explicacao) in enumerate(COLUNAS, n + 2):
        aba.cell(i, 1, titulo).font = Font(bold=True)
        aba.cell(i, 2, explicacao)
    _gravar(livro, destino)


# --- importar ---
def _simples(v):
    s = "".join(c for c in unicodedata.normalize("NFD", str(v or "").lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"\(.*?\)", "", s).split())


TITULOS = {_simples(titulo): campo for campo, titulo, *_ in COLUNAS}


def _texto(v):
    if isinstance(v, float) and v == int(v):
        v = int(v)  # o Excel guarda 38 como 38.0
    return "" if v is None else str(v).strip()


def _preco(v):
    """Centavos, ou None se não for um preço válido. Aceita número e textos como "R$ 1.234,50"."""
    if isinstance(v, bool) or v is None:
        return None
    s = re.sub(r"R\$|\s", "", str(v))
    if isinstance(v, str):
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif re.search(r"\.\d{3}(\.|$)", s):
            s = s.replace(".", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return int((d * 100).quantize(Decimal(1), "ROUND_HALF_UP")) if d.is_finite() and 0 <= d <= 10**8 else None


def _abrir(arquivo):
    """Devolve (colunas {campo: posição}, linhas [(número, valores)])."""
    try:
        livro = load_workbook(arquivo, data_only=True)
    except PermissionError:
        raise ValueError("Não consegui abrir. Feche a planilha no Excel e tente de novo.") from None
    except (InvalidFileException, BadZipFile, KeyError, OSError):
        raise ValueError("Não consegui ler este arquivo. Use uma planilha do Excel no formato .xlsx.") from None
    aba = livro[ABA] if ABA in livro.sheetnames else livro.worksheets[0]
    linhas = list(enumerate(aba.iter_rows(values_only=True), 1))
    for n, valores in linhas[:10]:
        colunas = {}
        for i, v in enumerate(valores):
            if _simples(v) in TITULOS:
                colunas.setdefault(TITULOS[_simples(v)], i)
        if "nome" in colunas and "preco" in colunas:
            return colunas, linhas[n:]
    raise ValueError("Não encontrei as colunas “Nome” e “Preço”. Use a planilha modelo como base.")


def ler(arquivo, produtos):
    """Compara a planilha com os produtos atuais, sem gravar nada.

    Devolve {"mudancas": [(id ou None, produto)], "novos", "alterados", "iguais", "erros": [textos]}.
    Colunas que não existem na planilha ficam como estão no programa.
    """
    colunas, linhas = _abrir(arquivo)
    chave_nome = [c for c in ("nome", "detalhe", "categoria") if c in colunas]
    erros, grupos = [], {}
    for n, valores in linhas:
        r = {campo: valores[i] for campo, i in colunas.items()}
        if all(_texto(v) == "" for v in r.values()):
            continue
        for campo in ("codigo", "rotulo", *TEXTOS):
            if campo in r:
                r[campo] = _texto(r[campo])
        if not r["nome"]:
            erros.append(f"Linha {n}: falta o nome.")
            continue
        preco = _preco(r["preco"])
        if preco is None:
            erros.append(f"Linha {n}: preço inválido em “{r['nome']}”.")
            continue
        minimo = _texto(r.get("min"))
        if minimo and not (minimo.isdecimal() and int(minimo) > 0):
            erros.append(f"Linha {n}: “A partir de” precisa ser um número inteiro.")
            continue
        r.update(preco=preco, min=int(minimo) if minimo else None, n=n)
        chave = ("codigo", r["codigo"]) if r.get("codigo") else tuple(_simples(r[c]) for c in chave_nome)
        grupos.setdefault(chave, []).append(r)

    por_codigo = {p["codigo"]: p for p in produtos if p.get("codigo")}
    por_nome = {}
    for p in produtos:
        por_nome.setdefault(tuple(_simples(p[c]) for c in chave_nome), []).append(p)

    mudancas, usados, novos, iguais = [], {}, 0, 0
    for grupo in grupos.values():
        r = grupo[0]
        onde = f"Linha {r['n']}" if len(grupo) == 1 else "Linhas " + ", ".join(str(g["n"]) for g in grupo)
        if len({_simples(g["nome"]) for g in grupo}) > 1:
            erros.append(f"{onde}: o código {r['codigo']} está em produtos com nomes diferentes.")
            continue
        atual = por_codigo.get(r.get("codigo"))
        if not atual:
            mesmos = por_nome.get(tuple(_simples(r[c]) for c in chave_nome), [])
            if r.get("codigo"):  # código novo: só pode ser de um produto que ainda não tinha código
                mesmos = [p for p in mesmos if not p.get("codigo")]
            if len(mesmos) > 1:
                erros.append(f"{onde}: há mais de um produto chamado “{r['nome']}”. Preencha o código.")
                continue
            atual = mesmos[0] if mesmos else None
        if atual and atual["id"] in usados:
            erros.append(f"{onde}: “{r['nome']}” já aparece em outra linha ({usados[atual['id']]}).")
            continue

        base = dict(atual or {})
        novo = {**base, **{c: r[c] for c in TEXTOS if c in r}}
        novo["codigo"] = r.get("codigo") or base.get("codigo", "")
        novo["cor"] = _simples(r.get("cor")) if _simples(r.get("cor")) in CORES else base.get("cor", "rosa")
        opcoes, faixas = [g.get("rotulo") for g in grupo], [g["min"] for g in grupo]
        if any(opcoes) and any(faixas):
            erros.append(f"{onde}: use “A partir de” ou “Opção” em “{r['nome']}”, não os dois.")
            continue
        if len(grupo) > 1 and not any(opcoes) and not any(faixas):
            erros.append(f"{onde}: “{r['nome']}” está repetido. Deixe uma linha só ou preencha “A partir de” ou “Opção”.")
            continue
        if "min" not in colunas and "rotulo" not in colunas and atual:
            if len(atual["linhas"]) > 1:
                erros.append(f"{onde}: “{r['nome']}” tem mais de um preço. A planilha precisa das colunas "
                             "“A partir de” e “Opção”.")
                continue
            novo["linhas"] = [{**atual["linhas"][0], "preco": r["preco"]}]
        elif any(opcoes):
            novo.update(tipo="opcoes", linhas=[{"rotulo": g["rotulo"], "preco": g["preco"]} for g in grupo])
        else:
            novo.update(tipo="faixa", linhas=[{"min": g["min"] or 1, "preco": g["preco"]} for g in grupo])
        try:
            novo = validar_produto(novo)
        except ValueError as e:
            erros.append(f"{onde}: {e}")
            continue
        if atual:
            usados[atual["id"]] = onde.lower()
            if novo == validar_produto(atual):
                iguais += 1
                continue
        else:
            novos += 1
        mudancas.append((atual["id"] if atual else None, novo))
    if not grupos and not erros:
        raise ValueError("A planilha não tem nenhum produto preenchido.")
    return {"mudancas": mudancas, "novos": novos, "alterados": len(mudancas) - novos, "iguais": iguais, "erros": erros}
