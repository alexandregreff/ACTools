# Gera a pasta dist/ACTools com o programa: .venv\Scripts\pyinstaller ACTools.spec --noconfirm
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

VERSAO = "1.0.0"
numeros = tuple(map(int, VERSAO.split("."))) + (0,)
textos = {"FileDescription": "ACTools", "ProductName": "ACTools", "FileVersion": VERSAO, "ProductVersion": VERSAO,
          "OriginalFilename": "ACTools.exe"}
versao = VSVersionInfo(ffi=FixedFileInfo(filevers=numeros, prodvers=numeros), kids=[
    StringFileInfo([StringTable("041604B0", [StringStruct(k, v) for k, v in textos.items()])]),
    VarFileInfo([VarStruct("Translation", [0x416, 1200])])])

a = Analysis(["main.py"], datas=[("web", "web"), ("LICENCAS-DE-TERCEIROS.txt", ".")],
             excludes=["tkinter", "unittest", "pytest", "numpy", "lxml"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="ACTools", icon="web/icon.ico", console=False,
          upx=False, version=versao)
COLLECT(exe, a.binaries, a.datas, name="ACTools", upx=False)
