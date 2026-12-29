"""Banco de dados local (SQLite). Todos os valores em dinheiro são centavos inteiros."""
import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import catalogo

CORES = {"rosa", "azul", "amarelo", "preto"}
STATUS = ("", "Venda concluída", "Aguardando cliente", "Não houve interesse", "Cliente desistiu")  # "" = sem status

ESQUEMA = """
CREATE TABLE IF NOT EXISTS produtos (id INTEGER PRIMARY KEY AUTOINCREMENT, dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK (id = 1), dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orcamentos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, criado_em TEXT NOT NULL,
  cliente TEXT NOT NULL, telefone TEXT NOT NULL, validade_dias INTEGER NOT NULL,
  prazo TEXT NOT NULL, pagamento TEXT NOT NULL, obs TEXT NOT NULL,
  desconto_tipo TEXT NOT NULL, desconto_valor INTEGER NOT NULL, total INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS itens (
  id INTEGER PRIMARY KEY, orcamento_id INTEGER NOT NULL REFERENCES orcamentos(id) ON DELETE CASCADE,
  produto_id INTEGER, descricao TEXT NOT NULL, detalhe TEXT NOT NULL,
  qtd INTEGER NOT NULL, preco INTEGER NOT NULL, preco_manual INTEGER NOT NULL);
"""


def _texto(v):
    return str(v or "").strip()


# O que a loja mais orça aparece primeiro na lista, nesta ordem.
CATEGORIA_PRINCIPAL = "impressoes e servicos"
SERVICOS_PRINCIPAIS = ("impressao", "encadernacao", "plastificacao")


def _ordem(p):
    """Serviços principais primeiro; o resto por categoria e nome em ordem alfabética,
    sem acentos e com 2 antes de 10; "Outros" por último."""
    def simples(s):
        return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))

    def chave(s):
        s = simples(s)
        return [(0, int(t), "") if t.isdecimal() else (1, 0, t) for t in re.split(r"(\d+)", s) if t]
    principal = simples(p["categoria"]) == CATEGORIA_PRINCIPAL
    servico = len(SERVICOS_PRINCIPAIS)
    if principal:
        servico = next((i for i, s in enumerate(SERVICOS_PRINCIPAIS) if simples(p["nome"]).startswith(s)), servico)
    return not principal, p["categoria"] == "Outros", chave(p["categoria"]), servico, chave(p["nome"]), p["id"]


def _inteiro(v, minimo, msg):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not minimo <= v <= 10**11:
        raise ValueError(msg)
    return int(v)


def validar_produto(d):
    """Devolve só os campos do produto, limpos, ou explica o que está errado."""
    p = {k: _texto(d.get(k)) for k in ("codigo", "ean", "nome", "detalhe", "categoria", "prazo", "pagamento")}
    if not p["nome"]:
        raise ValueError("Informe o nome do produto.")
    p["categoria"] = p["categoria"] or "Outros"
    p["cor"] = d.get("cor") if d.get("cor") in CORES else "rosa"
    p["tipo"] = "faixa" if d.get("tipo") == "faixa" else "opcoes"
    linhas = []
    for l in d.get("linhas") or []:
        linha = {"preco": _inteiro(l.get("preco"), 0, "Confira os preços: há um valor inválido.")}
        if p["tipo"] == "faixa":
            linha["min"] = _inteiro(l.get("min"), 1, "Confira as quantidades da tabela.")
        else:
            linha["rotulo"] = _texto(l.get("rotulo"))
            if not linha["rotulo"]:
                raise ValueError("Dê um nome para cada opção de preço.")
        linhas.append(linha)
    if not linhas:
        raise ValueError("Informe pelo menos um preço.")
    if p["tipo"] == "faixa":
        linhas.sort(key=lambda l: l["min"])
        if len({l["min"] for l in linhas}) != len(linhas):
            raise ValueError("Há duas linhas com a mesma quantidade.")
    p["linhas"] = linhas
    return p


def calcular(itens, desconto_tipo, desconto_valor):
    """desconto_valor: centavos se tipo 'valor'; centésimos de % se 'percentual' (10% = 1000)."""
    subtotal = sum(i["qtd"] * i["preco"] for i in itens)
    if desconto_tipo == "percentual":
        desconto = (subtotal * min(desconto_valor, 10000) + 5000) // 10000
    else:
        desconto = min(desconto_valor, subtotal)
    return subtotal, desconto, subtotal - desconto


class Banco:
    def __init__(self, arquivo):
        self.arquivo = str(arquivo)
        with self._con() as c:
            c.executescript(ESQUEMA)
            # bancos criados antes de existir o status
            if "status" not in [r["name"] for r in c.execute("PRAGMA table_info(orcamentos)")]:
                c.execute("ALTER TABLE orcamentos ADD COLUMN status TEXT NOT NULL DEFAULT ''")
            # config só existe depois do primeiro uso: serve de marca para não recriar produtos excluídos
            if not c.execute("SELECT 1 FROM config").fetchone():
                c.execute("INSERT INTO config VALUES (1, ?)", (json.dumps(catalogo.LOJA),))
                c.executemany("INSERT INTO produtos (dados) VALUES (?)",
                              [(json.dumps(p),) for p in catalogo.PRODUTOS])

    @contextmanager
    def _con(self):
        c = sqlite3.connect(self.arquivo, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        try:
            with c:
                yield c
        finally:
            c.close()

    # --- loja ---
    def loja(self):
        with self._con() as c:
            return {**catalogo.LOJA, **json.loads(c.execute("SELECT dados FROM config").fetchone()[0])}

    def salvar_loja(self, d):
        novo = {k: _texto(d.get(k)) for k in catalogo.LOJA if k != "validade_dias"}
        novo["validade_dias"] = _inteiro(d.get("validade_dias"), 1, "Informe a validade em dias.")
        if not novo["nome"]:
            raise ValueError("Informe o nome da loja.")
        with self._con() as c:
            c.execute("UPDATE config SET dados = ?", (json.dumps(novo),))
        return novo

    # --- produtos ---
    def produtos(self):
        with self._con() as c:
            lista = [{**json.loads(r["dados"]), "id": r["id"]} for r in c.execute("SELECT * FROM produtos")]
        return sorted(lista, key=_ordem)

    def salvar_produto(self, d):
        p = validar_produto(d)
        if p["codigo"]:
            for outro in self.produtos():
                if outro.get("codigo") == p["codigo"] and outro["id"] != d.get("id"):
                    raise ValueError(f"O código {p['codigo']} já é do produto “{outro['nome']}”.")
        with self._con() as c:
            if d.get("id"):
                c.execute("UPDATE produtos SET dados = ? WHERE id = ?", (json.dumps(p), d["id"]))
                return d["id"]
            return c.execute("INSERT INTO produtos (dados) VALUES (?)", (json.dumps(p),)).lastrowid

    def importar_produtos(self, mudancas):
        """Grava tudo de uma vez: [(id do produto ou None se for novo, produto já validado)]."""
        with self._con() as c:
            self._copiar(c, "actools-antes-da-importacao.db")  # só a da última importação
            for id, p in mudancas:
                if id:
                    c.execute("UPDATE produtos SET dados = ? WHERE id = ?", (json.dumps(p), id))
                else:
                    c.execute("INSERT INTO produtos (dados) VALUES (?)", (json.dumps(p),))

    def _copiar(self, c, nome):
        """Cópia de segurança do banco inteiro, na mesma pasta."""
        copia = sqlite3.connect(str(Path(self.arquivo).with_name(nome)))
        try:
            c.backup(copia)
        finally:
            copia.close()

    def apagar_produtos(self):
        """Apaga todos os produtos, guardando antes uma cópia do banco. Os orçamentos não mudam."""
        with self._con() as c:
            if not c.execute("SELECT 1 FROM produtos").fetchone():
                return
            self._copiar(c, f"actools-antes-de-apagar-{datetime.now():%Y-%m-%d-%H%M%S}.db")
            c.execute("DELETE FROM produtos")

    def excluir_produto(self, id):
        with self._con() as c:
            c.execute("DELETE FROM produtos WHERE id = ?", (id,))

    # --- orçamentos ---
    def orcamentos(self):
        with self._con() as c:
            return [dict(r) for r in c.execute(
                "SELECT id, criado_em, cliente, telefone, total, status, "
                "(SELECT group_concat(descricao, ', ') FROM itens WHERE orcamento_id = o.id) AS resumo "
                "FROM orcamentos o ORDER BY id DESC")]

    def orcamento(self, id):
        with self._con() as c:
            r = c.execute("SELECT * FROM orcamentos WHERE id = ?", (id,)).fetchone()
            if not r:
                raise ValueError("Orçamento não encontrado.")
            o = dict(r)
            o["itens"] = [dict(i) for i in c.execute("SELECT * FROM itens WHERE orcamento_id = ? ORDER BY id", (id,))]
        o["subtotal"], o["desconto"], o["total"] = calcular(o["itens"], o["desconto_tipo"], o["desconto_valor"])
        return o

    def salvar_orcamento(self, d):
        itens = []
        for i in d.get("itens") or []:
            descricao = _texto(i.get("descricao"))
            if not descricao:
                raise ValueError("Há um item sem descrição.")
            itens.append({
                "produto_id": i.get("produto_id"), "descricao": descricao, "detalhe": _texto(i.get("detalhe")),
                "qtd": _inteiro(i.get("qtd"), 1, f"Confira a quantidade de “{descricao}”."),
                "preco": _inteiro(i.get("preco"), 0, f"Confira o preço de “{descricao}”."),
                "preco_manual": int(bool(i.get("preco_manual"))),
            })
        if not itens:
            raise ValueError("Adicione pelo menos um item ao orçamento.")
        tipo = "percentual" if d.get("desconto_tipo") == "percentual" else "valor"
        valor = _inteiro(d.get("desconto_valor") or 0, 0, "Confira o desconto.")
        campos = {k: _texto(d.get(k)) for k in ("cliente", "telefone", "prazo", "pagamento", "obs")}
        campos["validade_dias"] = min(3650, _inteiro(d.get("validade_dias"), 1, "Confira a validade em dias."))
        campos.update(desconto_tipo=tipo, desconto_valor=valor, total=calcular(itens, tipo, valor)[2])
        with self._con() as c:
            id = d.get("id")
            if id:
                sets = ", ".join(f"{k} = :{k}" for k in campos)
                if not c.execute(f"UPDATE orcamentos SET {sets} WHERE id = :id", {**campos, "id": id}).rowcount:
                    raise ValueError("Orçamento não encontrado.")
                c.execute("DELETE FROM itens WHERE orcamento_id = ?", (id,))
            else:
                campos["criado_em"] = datetime.now().isoformat(timespec="seconds")
                id = c.execute(f"INSERT INTO orcamentos ({', '.join(campos)}) VALUES (:{', :'.join(campos)})",
                               campos).lastrowid
            c.executemany(
                "INSERT INTO itens (orcamento_id, produto_id, descricao, detalhe, qtd, preco, preco_manual) "
                "VALUES (:orc, :produto_id, :descricao, :detalhe, :qtd, :preco, :preco_manual)",
                [{**i, "orc": id} for i in itens])
        return id

    def mudar_status(self, id, status):
        if status not in STATUS:
            raise ValueError("Status inválido.")
        with self._con() as c:
            if not c.execute("UPDATE orcamentos SET status = ? WHERE id = ?", (status, id)).rowcount:
                raise ValueError("Orçamento não encontrado.")

    def excluir_orcamento(self, id):
        with self._con() as c:
            c.execute("DELETE FROM orcamentos WHERE id = ?", (id,))
