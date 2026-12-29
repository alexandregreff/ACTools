import base64
import io
import os
import tempfile
import unittest
from pathlib import Path

from unittest import mock

from openpyxl import Workbook, load_workbook

from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from actools import catalogo, montagem, pdf, planilha, servicos
from actools.api import Api
from actools.banco import Banco, calcular, validar_produto

TOTAL = len(catalogo.PRODUTOS)


def orc(**k):
    return {"cliente": "Ana", "validade_dias": 7, "itens": [{"descricao": "Foto", "qtd": 3, "preco": 350}], **k}


class Testes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.b = Banco(self.pasta / "t.db")

    def test_calculo_desconto(self):
        itens = [{"qtd": 3, "preco": 333}]
        self.assertEqual(calcular(itens, "valor", 100), (999, 100, 899))
        self.assertEqual(calcular(itens, "percentual", 1000), (999, 100, 899))
        self.assertEqual(calcular(itens, "valor", 99999), (999, 999, 0))

    def test_salvar_editar_excluir(self):
        id = self.b.salvar_orcamento(orc())
        self.assertEqual(self.b.orcamento(id)["total"], 1050)
        self.b.salvar_orcamento(orc(id=id, desconto_valor=50))
        self.assertEqual(self.b.orcamentos()[0]["total"], 1000)
        self.assertEqual(len(self.b.orcamento(id)["itens"]), 1)
        self.b.excluir_orcamento(id)
        self.assertEqual(self.b.orcamentos(), [])
        self.assertGreater(self.b.salvar_orcamento(orc()), id)  # número nunca se repete

    def test_status(self):
        id = self.b.salvar_orcamento(orc())
        self.assertEqual(self.b.orcamentos()[0]["status"], "")
        self.b.mudar_status(id, "Venda concluída")
        self.b.salvar_orcamento(orc(id=id, status=""))  # editar o orçamento não mexe no status
        self.assertEqual(self.b.orcamentos()[0]["status"], "Venda concluída")
        for ruim in ((id, "outro"), (999, "Venda concluída")):
            with self.assertRaises(ValueError):
                self.b.mudar_status(*ruim)

    def test_banco_antigo_ganha_status(self):
        id = self.b.salvar_orcamento(orc())
        with self.b._con() as c:
            c.execute("ALTER TABLE orcamentos DROP COLUMN status")
        antigo = Banco(self.b.arquivo)
        self.assertEqual((antigo.orcamentos()[0]["id"], antigo.orcamentos()[0]["status"]), (id, ""))

    def test_validacao(self):
        for ruim in (orc(itens=[]), orc(itens=[{"descricao": "x", "qtd": 0, "preco": 1}]),
                     orc(itens=[{"descricao": "x", "qtd": 1, "preco": None}]), orc(validade_dias=None)):
            with self.assertRaises(ValueError):
                self.b.salvar_orcamento(ruim)

    def test_catalogo_nao_volta_depois_de_excluir(self):
        total = len(self.b.produtos())
        for p in self.b.produtos()[:3]:
            self.assertEqual(p["id"], self.b.salvar_produto(p))
            self.b.excluir_produto(p["id"])
        self.assertEqual(len(Banco(self.b.arquivo).produtos()), total - 3)

    def test_lista_da_loja(self):
        ps = self.b.produtos()
        self.assertEqual(len(ps), TOTAL)
        codigos = [p["codigo"] for p in ps if p["codigo"]]
        self.assertEqual(len(set(codigos)), len(codigos))
        self.assertTrue(all(p["nome"] and p["linhas"][0]["preco"] > 0 for p in ps))

    def test_tabela_de_servicos(self):
        ps = {p["nome"]: p for p in self.b.produtos()}

        def preco(nome, qtd):
            return [l["preco"] for l in ps[nome]["linhas"] if l["min"] <= qtd][-1]
        for qtd, valor in ((1, 100), (5, 100), (19, 100), (20, 70), (45, 70), (50, 60), (100, 45), (499, 45),
                           (500, 35), (1000, 35), (1001, 25)):
            self.assertEqual(preco("Impressão A4 preto e branco", qtd), valor, qtd)
        self.assertEqual([preco("Foto 10x15 cm", q) for q in (10, 11, 20, 21, 60, 61)], [350, 300, 300, 250, 250, 200])
        self.assertNotIn("Impressão 20 a 49 págs", ps)
        for s in servicos.SERVICOS:
            self.assertEqual(validar_produto(s), s)
            if s["tipo"] == "faixa":  # quanto mais, mais barato
                precos = [l["preco"] for l in s["linhas"]]
                self.assertEqual(precos, sorted(precos, reverse=True), s["nome"])

    def test_servicos_principais_primeiro(self):
        nomes = [p["nome"].split()[0] for p in self.b.produtos()]
        principais = [n for n in nomes if n in ("Impressão", "Encadernação", "Plastificação")]
        self.assertEqual(nomes[:len(principais)], sorted(
            principais, key=["Impressão", "Encadernação", "Plastificação"].index))

    def test_editar_produto(self):
        p = next(p for p in self.b.produtos() if p["codigo"] == "902")
        self.b.salvar_produto({**p, "nome": "Novo nome", "linhas": [{"min": 1, "preco": 700}]})
        q = next(q for q in self.b.produtos() if q["id"] == p["id"])
        self.assertEqual((q["nome"], q["codigo"], q["linhas"][0]["preco"]), ("Novo nome", "902", 700))
        with self.assertRaises(ValueError):  # código repetido
            self.b.salvar_produto({**p, "id": None})

    def test_observacoes_do_pdf(self):
        def frases(**k):
            return pdf.observacoes({"criado_em": "2026-12-28T10:00:00", "validade_dias": 15,
                                    "prazo": "", "pagamento": "", "obs": "", **k})[1:]
        self.assertEqual(frases(prazo="Sem entrega"), [])
        self.assertEqual(frases(prazo="5 dias úteis"), ["O prazo de entrega é de até 5 dias úteis"])
        self.assertEqual(frases(prazo="até 30 dias"), ["O prazo de entrega é de até 30 dias"])
        self.assertEqual(frases(prazo="a combinar"), ["Prazo de entrega: a combinar"])
        self.assertEqual(frases(pagamento="Pix"), ["Forma de pagamento aceita: Pix"])
        self.assertEqual(frases(pagamento="Pix, Cartão de débito, Dinheiro"),
                         ["Formas de pagamento aceitas: Pix, cartão de débito ou dinheiro"])
        credito = frases(pagamento="Pix, Cartão de crédito", obs="Oi")
        self.assertEqual(credito[0], "Formas de pagamento aceitas: Pix ou cartão de crédito")
        self.assertIn("até 3 vezes", credito[1])
        self.assertEqual(credito[2], "Oi")

    def test_pdf_varias_paginas(self):
        itens = [{"descricao": f"Item {i} " + "texto longo " * (i % 9), "detalhe": "d", "qtd": 1000, "preco": 123456}
                 for i in range(60)]
        id = self.b.salvar_orcamento(orc(itens=itens, desconto_tipo="percentual", desconto_valor=1250, obs="obs " * 900))
        pdf.gerar(self.b.orcamento(id), catalogo.LOJA, self.pasta / "a.pdf")
        self.assertTrue((self.pasta / "a.pdf").read_bytes().startswith(b"%PDF"))
        self.assertEqual(pdf.reais(123456789), "R$ 1.234.567,89")


    def test_rodape_so_na_ultima_pagina(self):
        textos = []  # (página, y, texto)

        class Espia(pdf.Canvas):
            def drawString(self, x, y, s, *a, **k):
                textos.append((self.getPageNumber(), y, s))
                super().drawString(x, y, s, *a, **k)
        with mock.patch.object(pdf, "Canvas", Espia):
            for n in range(1, 75):
                textos.clear()
                itens = [{"descricao": f"Item {i}", "qtd": 1, "preco": 100} for i in range(n)]
                id = self.b.salvar_orcamento(orc(itens=itens, desconto_valor=n % 2, obs="obs " * (n * 9)))
                pdf.gerar(self.b.orcamento(id), catalogo.LOJA, self.pasta / "a.pdf")
                ultima = max(p for p, _, _ in textos)
                fones = [(p, y) for p, y, s in textos if s == catalogo.LOJA["telefone"]]
                self.assertEqual([p for p, _ in fones], [ultima])
                contatos = {v for v in catalogo.LOJA.values() if isinstance(v, str)}
                self.assertGreater(min(y for p, y, s in textos if p == ultima and s not in contatos), 72)  # nada em cima
                self.assertGreaterEqual(min(y for _, y, s in textos if s not in contatos), pdf.M)
        self.assertGreater(ultima, 2)

    # --- planilha ---
    def planilha(self, *linhas):
        livro = Workbook()
        for l in linhas:
            livro.active.append(l)
        livro.save(self.pasta / "p.xlsx")
        return planilha.ler(self.pasta / "p.xlsx", self.b.produtos())

    def test_exportar_e_importar_de_volta(self):
        base = {"categoria": "X", "cor": "azul", "prazo": "2 dias", "pagamento": "Pix"}
        self.b.salvar_produto({**base, "nome": "=Faixa", "tipo": "faixa", "linhas": [{"min": 1, "preco": 115}, {"min": 10, "preco": 29}]})
        self.b.salvar_produto({**base, "nome": "Banner", "codigo": "007x", "tipo": "opcoes",
                               "linhas": [{"rotulo": "P", "preco": 1}, {"rotulo": "G", "preco": 123456}]})
        planilha.exportar(self.b.produtos(), self.pasta / "e.xlsx")
        r = planilha.ler(self.pasta / "e.xlsx", self.b.produtos())
        self.assertEqual((r["erros"], r["mudancas"], r["iguais"]), ([], [], TOTAL + 2))
        vazio = planilha.ler(self.pasta / "e.xlsx", [])  # em outro computador
        self.assertEqual((vazio["erros"], vazio["novos"]), ([], TOTAL + 2))

    def test_importar_novos_e_alterados(self):
        antes = next(p for p in self.b.produtos() if p["codigo"] == "306")
        r = self.planilha(["Minha tabela"], ["PRECO (R$)", "Nome", "Código"], ["R$ 1.234,50", antes["nome"], 306.0],
                          [None, None, None], [2.675, "Novo", "n1"])
        self.assertEqual((r["novos"], r["alterados"], r["erros"]), (1, 1, []))
        self.b.importar_produtos(r["mudancas"])
        self.assertEqual(len(self.b.produtos()), TOTAL + 1)
        ps = {p["codigo"]: p for p in self.b.produtos()}
        self.assertEqual(ps["306"], {**antes, "linhas": [{"min": 1, "preco": 123450}]})  # o resto não muda
        self.assertEqual((ps["n1"]["linhas"], ps["n1"]["categoria"]), ([{"min": 1, "preco": 268}], "Outros"))
        self.assertEqual(len(Banco(self.pasta / "actools-antes-da-importacao.db").produtos()), TOTAL)

    def test_importar_com_erros(self):
        cab = ["Código", "Nome", "Preço", "A partir de", "Opção"]
        for linhas, trecho in (
                ([["a", None, 1]], "falta o nome"), ([["a", "A", "x"]], "preço inválido"), ([["a", "A", -1]], "preço inválido"),
                ([["a", "A", 1], ["a", "A", 2]], "repetido"), ([["a", "A", 1], ["a", "B", 2]], "nomes diferentes"),
                ([["a", "A", 1, 2, "P"]], "não os dois"), ([["a", "A", 1, 1.5]], "número inteiro"),
                ([["a", "A", 1, 5], ["a", "A", 2, 5]], "mesma quantidade")):
            erros = self.planilha(cab, *linhas)["erros"]
            self.assertEqual(len(erros), 1, linhas)
            self.assertIn(trecho, erros[0])
        for ruim in ([["Nome"], ["A"]], [cab]):
            with self.assertRaises(ValueError):
                self.planilha(*ruim)
        (self.pasta / "x.xlsx").write_text("não é planilha")
        with self.assertRaises(ValueError):
            planilha.ler(self.pasta / "x.xlsx", [])

    def test_modelo(self):
        planilha.modelo(self.pasta / "m.xlsx")
        with self.assertRaises(ValueError):  # a aba de explicação não é importada
            planilha.ler(self.pasta / "m.xlsx", [])
        livro = load_workbook(self.pasta / "m.xlsx")
        del livro["Produtos"]
        livro.save(self.pasta / "m2.xlsx")
        self.assertEqual(planilha.ler(self.pasta / "m2.xlsx", [])["novos"] >= 3, True)  # os exemplos são válidos

    def test_apagar_todos_os_produtos(self):
        id = self.b.salvar_orcamento(orc())
        self.b.apagar_produtos()
        self.b.apagar_produtos()  # sem produtos, não cria outra cópia
        self.assertEqual(Banco(self.b.arquivo).produtos(), [])  # não voltam ao abrir de novo
        self.assertEqual(self.b.orcamento(id)["total"], 1050)
        copia, = self.pasta.glob("actools-antes-de-apagar-*.db")
        self.assertEqual(len(Banco(copia).produtos()), TOTAL)

    def test_medidas_da_montagem(self):
        esperado = {"3x3": 54, "4x4": 35, "5x5": 20, "6x6": 12, "7x7": 8, "8x8": 6, "20x25": 1, "13x18": 2, "10x15": 2,
                    "9x13": 4, "7,5x5,5": 9, "3x4": 6, "6x21": 4, "6x15": 5}
        self.assertEqual({f["nome"]: len(f["pecas"]) for f in montagem.FORMATOS}, esperado)
        for f in montagem.FORMATOS:
            medida = sorted(float(v.replace(",", ".")) for v in f["nome"].split("x"))
            for n, (x, y, w, h) in enumerate(f["pecas"]):
                self.assertEqual(sorted((w, h)), medida)
                self.assertTrue(x >= 0 and y >= 0 and x + w <= montagem.LARG and y + h <= montagem.ALT)
                for x2, y2, w2, h2 in f["pecas"][:n]:  # nenhuma peça fica sobre outra
                    self.assertFalse(min(x + w, x2 + w2) - max(x, x2) > 1e-6 and min(y + h, y2 + h2) - max(y, y2) > 1e-6)
                for a, b, c, d in f["linhas"]:  # nenhuma linha de corte passa por dentro de uma peça
                    cruza = (x + 1e-6 < a < x + w - 1e-6 and min(y + h, d) - max(y, b) > 1e-6 if a == c
                             else y + 1e-6 < b < y + h - 1e-6 and min(x + w, c) - max(x, a) > 1e-6)
                    self.assertFalse(cruza)

    def test_encaixe(self):
        img = Image.new("RGB", (400, 200), "red")
        img.paste("blue", (200, 0, 400, 200))
        def onde(*a, **k):
            return tuple(round(v, 3) for v in montagem.encaixar(img, 254, *a, **k)[1])
        self.assertEqual(onde(4, 4, "preencher"), (0, 0, 4, 4))
        self.assertEqual(onde(4, 4, "ajustar"), (0, 1, 4, 2))
        self.assertEqual(onde(4, 4, "esticar"), (0, 0, 4, 4))
        self.assertEqual(onde(8, 6, "original"), (2, 2, 4, 2))
        self.assertEqual(onde(3, 6, "ajustar"), (0, 0, 3, 6))  # deita sozinha para acompanhar a peça
        self.assertEqual(onde(3, 6, "ajustar", girar=True), (0, 2.25, 3, 1.5))
        for posicao, cor in (("inicio", (255, 0, 0)), ("fim", (0, 0, 255))):
            self.assertEqual(montagem.encaixar(img, 254, 2, 2, "preencher", posicao)[0].getpixel((99, 99)), cor)
        # girada no sentido do relógio: a esquerda vai para cima
        self.assertEqual(montagem.encaixar(img, 254, 3, 6, "preencher")[0].getpixel((50, 5)), (255, 0, 0))

    def test_miniatura_guarda_o_tamanho_original(self):
        foto = Image.effect_noise((3001, 2003), 40).convert("RGB")
        exif = Image.Exif()
        exif[0x0112] = 6  # foto de celular em pé
        foto.save(self.pasta / "f.jpg", dpi=(254, 254), exif=exif)
        foto.save(self.pasta / "f.png", dpi=(254, 254))
        jpg, png = montagem.miniatura(self.pasta / "f.jpg"), montagem.miniatura(self.pasta / "f.png")
        self.assertEqual([round(jpg[k], 1) for k in ("larg", "alt")], [20.0, 30.0])
        self.assertEqual([round(png[k], 1) for k in ("larg", "alt")], [30.0, 20.0])
        mini = Image.open(io.BytesIO(base64.b64decode(jpg["src"].split(",")[1])))
        self.assertEqual(mini.size, (467, 700))
        self.assertEqual(montagem.abrir_imagem(self.pasta / "f.jpg")[0].size, (2003, 3001))  # o PDF usa a foto inteira

    def test_abrir_pasta(self):
        with mock.patch.dict(os.environ, ACTOOLS_DADOS=str(self.pasta), ACTOOLS_SEM_ABRIR="1"):
            api = Api()
            self.assertEqual(Path(api.abrir_pasta("Montagens")), self.pasta / "Montagens")
            self.assertEqual(Path(api.abrir_pasta()), self.pasta / "pdfs")
            with self.assertRaises(ValueError):
                api.abrir_pasta("..")

    def test_gerar_montagem(self):
        Image.new("RGBA", (300, 200), (255, 0, 0, 90)).save(self.pasta / "a.png")
        item = {"arquivo": self.pasta / "a.png", "qtd": 7, "modo": "preencher", "posicao": "centro", "girar": False}
        for f in montagem.FORMATOS:
            for modo in montagem.MODOS:
                with mock.patch.object(Canvas, "drawImage", autospec=True, side_effect=Canvas.drawImage) as desenho:
                    folhas = montagem.gerar(f["id"], [{**item, "modo": modo}], self.pasta / "m.pdf")
                self.assertEqual(folhas, -(-7 // len(f["pecas"])))
                self.assertEqual(desenho.call_count, 7)
        (self.pasta / "ruim.png").write_text("x")
        for ruim in ([], [{**item, "qtd": 0}], [{**item, "qtd": 99999}], [{**item, "arquivo": self.pasta / "ruim.png"}],
                     [{**item, "arquivo": self.pasta / "sumiu.png"}]):
            with self.assertRaises(ValueError):
                montagem.gerar("Tags 3x3", ruim, self.pasta / "n.pdf")


if __name__ == "__main__":
    unittest.main()
