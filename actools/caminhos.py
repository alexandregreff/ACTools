import ctypes
import os
import sys
from pathlib import Path

RAIZ = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
WEB = RAIZ / "web"


def pasta_dados() -> Path:
    """Desenvolvimento: ./dados. Instalado: pasta do usuário no Windows."""
    if os.environ.get("ACTOOLS_DADOS"):
        p = Path(os.environ["ACTOOLS_DADOS"])
    elif getattr(sys, "frozen", False):
        p = Path(os.environ["LOCALAPPDATA"]) / "ACTools"
    else:
        p = RAIZ / "dados"
    p.mkdir(parents=True, exist_ok=True)
    return p


def documentos() -> Path:
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)  # 5 = Documentos
    return Path(buf.value or Path.home() / "Documents")


def pasta_pdfs(nome="Orçamentos") -> Path:
    if os.environ.get("ACTOOLS_DADOS"):
        p = pasta_dados() / ("pdfs" if nome == "Orçamentos" else nome)
    else:
        p = documentos() / "ACTools" / nome
    p.mkdir(parents=True, exist_ok=True)
    return p
