"""Funções que a tela (web/app.js) chama através de window.pywebview.api."""
import os
import re
from datetime import date, datetime
from pathlib import Path

import webview

from .banco import Banco
from .caminhos import documentos, pasta_dados, pasta_pdfs

IMAGENS = ("Imagens (*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.tif;*.tiff;*.gif)",)
GITHUB = "https://github.com/alexandregreff"
EXCEL = ("Planilha do Excel (*.xlsx)",)


class Api:
    def __init__(self):
        self._banco = Banco(pasta_dados() / "actools.db")
        self._janela = None
        self._importacao = []
        self._imagens = {}  # id -> arquivo escolhido para a montagem

    def iniciar(self):
        return {"loja": self._banco.loja(), "produtos": self._banco.produtos()}

    def salvar_loja(self, dados):
        return self._banco.salvar_loja(dados)

    def salvar_produto(self, dados):
        self._banco.salvar_produto(dados)
        return self._banco.produtos()

    def excluir_produto(self, id):
        self._banco.excluir_produto(id)
        return self._banco.produtos()

    def apagar_produtos(self):
        self._banco.apagar_produtos()
        return self._banco.produtos()

    # planilha, pdf e montagem são importados só na hora do uso, para o programa abrir rápido
    # --- planilha ---
    def _onde_salvar(self, nome):
        r = self._janela.create_file_dialog(webview.FileDialog.SAVE, str(documentos()), save_filename=nome, file_types=EXCEL)
        if not r:
            return None
        arquivo = Path(r if isinstance(r, str) else r[0])
        return arquivo if arquivo.suffix.lower() == ".xlsx" else arquivo.with_name(arquivo.name + ".xlsx")

    def exportar_planilha(self):
        from . import planilha
        arquivo = self._onde_salvar(f"Produtos {date.today():%d-%m-%Y}.xlsx")
        if arquivo:
            planilha.exportar(self._banco.produtos(), arquivo)
            return arquivo.name

    def exportar_modelo(self):
        from . import planilha
        arquivo = self._onde_salvar("Modelo de produtos.xlsx")
        if arquivo:
            planilha.modelo(arquivo)
            return arquivo.name

    def abrir_planilha(self):
        """Lê a planilha escolhida e diz o que vai mudar. Só grava em confirmar_importacao."""
        from . import planilha
        self._importacao = []
        r = self._janela.create_file_dialog(webview.FileDialog.OPEN, str(documentos()), file_types=EXCEL)
        if not r:
            return None
        lido = planilha.ler(r[0], self._banco.produtos())
        mudancas = lido.pop("mudancas")
        if not lido["erros"]:
            self._importacao = mudancas
        return lido

    def confirmar_importacao(self):
        mudancas, self._importacao = self._importacao, []
        self._banco.importar_produtos(mudancas)
        return self._banco.produtos()

    def orcamentos(self):
        return self._banco.orcamentos()

    def orcamento(self, id):
        return self._banco.orcamento(id)

    def salvar_orcamento(self, dados):
        return self._banco.orcamento(self._banco.salvar_orcamento(dados))

    def mudar_status(self, id, status):
        self._banco.mudar_status(id, status)

    def excluir_orcamento(self, id):
        self._banco.excluir_orcamento(id)

    def gerar_pdf(self, id):
        from . import pdf
        orc = self._banco.orcamento(id)
        cliente = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", orc["cliente"])[:60].strip(" .")
        nome = f"Orçamento {id:04d}" + (f" - {cliente}" if cliente else "")
        # se o PDF anterior estiver aberto em outro programa, o Windows não deixa substituir
        for n in range(1, 50):
            arquivo = pasta_pdfs() / (f"{nome}.pdf" if n == 1 else f"{nome} ({n}).pdf")
            try:
                with open(arquivo, "ab"):
                    pass
            except PermissionError:
                continue
            pdf.gerar(orc, self._banco.loja(), arquivo)
            if not os.environ.get("ACTOOLS_SEM_ABRIR"):
                os.startfile(arquivo)
            return str(arquivo)
        raise ValueError("Não consegui salvar o PDF. Feche os PDFs abertos e tente de novo.")

    def abrir_pasta(self, nome="Orçamentos"):
        if nome not in ("Orçamentos", "Montagens"):
            raise ValueError("Pasta inválida.")
        pasta = pasta_pdfs(nome)
        if not os.environ.get("ACTOOLS_SEM_ABRIR"):
            os.startfile(pasta)
        return str(pasta)

    def abrir_github(self):
        if not os.environ.get("ACTOOLS_SEM_ABRIR"):
            os.startfile(GITHUB)  # abre no navegador padrão
        return GITHUB

    # --- montagem de imagens ---
    def formatos_montagem(self):
        from . import montagem
        return montagem.FORMATOS

    def escolher_imagens(self):
        from . import montagem
        r = self._janela.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=IMAGENS)
        imagens, erros = [], []
        for arquivo in r or ():
            try:
                img = montagem.miniatura(arquivo)
            except ValueError as e:
                erros.append(str(e))
                continue
            img["id"] = len(self._imagens) + 1
            self._imagens[img["id"]] = arquivo
            imagens.append(img)
        return {"imagens": imagens, "erros": erros}

    def gerar_montagem(self, formato, itens):
        from . import montagem
        itens = [{**i, "arquivo": self._imagens[i["id"]]} for i in itens]
        nome = f"{formato} - {datetime.now():%d-%m-%Y %Hh%Mm%S}"
        arquivo = pasta_pdfs("Montagens") / f"{nome}.pdf"
        montagem.gerar(formato, itens, arquivo)
        if not os.environ.get("ACTOOLS_SEM_ABRIR"):
            os.startfile(arquivo)
        return str(arquivo)

    def marcar_alterado(self, alterado):
        """Com alterações pendentes, o Windows pergunta antes de fechar a janela."""
        if self._janela:
            self._janela.confirm_close = bool(alterado)
