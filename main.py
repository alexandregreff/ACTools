import ctypes
import os
import socket
from ctypes import wintypes

import webview

from actools.api import Api
from actools.caminhos import WEB


FUNDO = "#FFC3E5"  # o mesmo --fundo de web/style.css
LARGURA, ALTURA = 1120, 650  # tamanho ao sair do maximizado


def centro():
    """Posição que centraliza a janela na área livre da tela (sem a barra de tarefas)."""
    r = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    return max(r.left, (r.left + r.right - LARGURA) // 2), max(r.top, (r.top + r.bottom - ALTURA) // 2)


def porta_livre():
    """Porta dada pelo Windows (49152 em diante). O pywebview sorteia qualquer uma, e o Edge se recusa a abrir
    algumas, como a 5061: o programa abria com uma página de erro."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pintar_barra(window):
    """Barra de título na cor do programa (Windows 11; no 10 o Windows ignora e fica a barra comum)."""
    window.native.is_dark_theme = lambda: False  # com o Windows no modo escuro, os botões ficariam brancos no rosa
    alca = wintypes.HWND(window.native.Handle.ToInt64())
    cores = {20: 0, 34: FUNDO, 35: FUNDO, 36: "#111111"}  # modo escuro, contorno, barra, texto
    for atributo, cor in cores.items():
        valor = ctypes.c_int(int(cor[5:7] + cor[3:5] + cor[1:3], 16) if cor else 0)  # o Windows usa BGR
        ctypes.windll.dwmapi.DwmSetWindowAttribute(alca, atributo, ctypes.byref(valor), 4)
    # esconde o nome (1) e o ícone (2) só na barra; na barra de tarefas e no Alt+Tab eles continuam
    opcoes = (wintypes.DWORD * 2)(1 | 2, 1 | 2)  # valores, máscara
    ctypes.windll.uxtheme.SetWindowThemeAttribute(alca, 1, ctypes.byref(opcoes), ctypes.sizeof(opcoes))


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ACTools")
    if os.environ.get("ACTOOLS_DEPURAR"):  # porta usada só pelos testes da tela
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["ACTOOLS_DEPURAR"])
    api = Api()
    x, y = centro()  # ao abrir maximizado, o Windows não centraliza sozinho
    api._janela = webview.create_window(
        "ACTools", str(WEB / "index.html"), js_api=api, width=LARGURA, height=ALTURA,
        x=x, y=y, min_size=(1040, 640), maximized=True, background_color=FUNDO, text_select=True,
        localization={"global.quitConfirmation": "Há alterações que não foram salvas. Sair mesmo assim?"})
    api._janela.events.before_show += pintar_barra
    webview.start(http_port=porta_livre(), icon=str(WEB / "icon.ico"))


if __name__ == "__main__":
    main()
