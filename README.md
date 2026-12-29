<div align="center">
  <img src="web/icon.png" width="120" alt="">
  <h1>ACTools</h1>
  <p><strong>Orçamentos e montagem de imagens para gráficas rápidas e papelarias.</strong></p>
  <p>
    <a href="https://github.com/alexandregreff/ACTools/releases/latest"><img src="https://img.shields.io/github/v/release/alexandregreff/ACTools?display_name=tag&label=vers%C3%A3o&color=ff3fb0" alt="Versão"></a>
    <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-29b6f0" alt="Windows 10 e 11">
    <img src="https://img.shields.io/badge/Python-3.14-ffe11a" alt="Python 3.14">
  </p>
  <p><a href="https://github.com/alexandregreff/ACTools/releases/latest"><strong>⬇️ Baixar o instalador</strong></a></p>
</div>

![Tela de novo orçamento](docs/orcamento.png)

## O que ele faz

- **Orçamentos em PDF:** escolha os produtos, aplique desconto, prazo e formas de pagamento, e gere um PDF com os dados da loja.
- **Preço por quantidade:** o valor unitário muda sozinho conforme a quantidade pedida.
- **Orçamentos salvos:** busque, edite e acompanhe o status de cada um.
- **Produtos:** cadastre, edite e importe ou exporte tudo por planilha do Excel.
- **Montagem de imagens:** organize tags, fotos e marcadores de página em folhas A4, já com as linhas de corte.

Funciona sem internet: os dados ficam só no seu computador.

## Telas

| Orçamentos salvos | Produtos |
|---|---|
| ![Orçamentos salvos](docs/salvos.png) | ![Produtos](docs/produtos.png) |

**Montagem de imagens**

![Montagem de imagens](docs/montagem.png)

## Instalação

1. Baixe o `ACTools-Instalador` na [página da última versão](https://github.com/alexandregreff/ACTools/releases/latest).
2. Abra o arquivo e siga os passos. Não precisa de senha de administrador.

O instalador não tem assinatura digital, então o Windows pode mostrar o aviso "O Windows protegeu o computador". Para continuar, clique em **Mais informações** e em **Executar assim mesmo**.

O programa já vem com a lista de produtos e os dados da loja Arte Cópias Canoas. Para usar em outra loja, troque os dados em **Opções › Minha loja** e os produtos em **Produtos › Gerenciar lista**.

### Onde ficam os arquivos

| O quê | Pasta |
|---|---|
| PDFs | `Documentos\ACTools` |
| Banco de dados | `%LOCALAPPDATA%\ACTools` |

Atualizar ou desinstalar o programa não apaga essas pastas. Para fazer uma cópia de segurança, guarde o arquivo `actools.db`.

## Para desenvolvedores

Com o Python 3.14 instalado, abra o `ACTools.bat`. Na primeira vez, ele prepara o ambiente sozinho.

```powershell
# testes
.venv\Scripts\python -m unittest discover -s tests

# programa e instalador na pasta dist (precisa do Inno Setup 6)
.\gerar.bat
```

| Pasta | Conteúdo |
|---|---|
| `actools/` | Banco de dados, PDFs, planilhas e montagem (Python) |
| `web/` | Telas (HTML, CSS e JavaScript) |
| `tests/` | Testes automáticos |

## Projetos usados

[Python](https://www.python.org), [pywebview](https://pywebview.flowrl.com), [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/), [SQLite](https://sqlite.org), [ReportLab](https://www.reportlab.com), [Pillow](https://python-pillow.github.io), [openpyxl](https://openpyxl.readthedocs.io), [Poppins](https://github.com/itfoundry/Poppins) e [Feather Icons](https://feathericons.com).

As licenças estão em [LICENCAS-DE-TERCEIROS.txt](LICENCAS-DE-TERCEIROS.txt).
