# PyInstaller spec — Pergunta aí PC (.exe nativo, janela própria) — #259
# Build (somente em Windows real, ainda NÃO executado/provado — #249):
#   pip install -r requirements.txt -r requirements-desktop.txt
#   pyinstaller packaging/windows/pergunta-ai.spec
# Resultado esperado: dist/PerguntaAi/PerguntaAi.exe (sem console).
# Assinatura de código e instalador: etapa futura, com aprovação do
# Vagner (custo/certificado nunca sem aprovação dele).
# -*- mode: python ; coding: utf-8 -*-
# Artes oficiais aplicadas: ícone .ico multirresolução, splash e
# imagens do instalador vivem codificadas em assets/branding/exe/*.b64
# (push do conector só aceita UTF-8) e são materializadas aqui, no
# build, com hash conferido pelo manifesto — nada redesenhado.
import base64 as _base64
import hashlib as _hashlib
import json as _json
import os as _os
from PyInstaller.utils.hooks import collect_submodules as _collect

_REPO = _os.path.abspath(_os.path.join(SPECPATH, "..", ".."))
_BUILD_ASSETS = _os.path.join(SPECPATH, "build-assets")
_MANIFEST = _json.loads(open(
    _os.path.join(_REPO, "assets", "branding", "manifesto-aplicado.json"),
    encoding="utf-8").read())
_datas = []
for _entry in _MANIFEST["artes"]:
    if _entry["grupo"] not in ("exe", "app"):
        continue
    _raw = _base64.b64decode(open(
        _os.path.join(_REPO, _entry["codificado"]), encoding="ascii").read())
    assert _hashlib.sha256(_raw).hexdigest() == _entry["sha256"], _entry["destino"]
    _target = _os.path.join(_BUILD_ASSETS, _entry["nome"])
    _os.makedirs(_BUILD_ASSETS, exist_ok=True)
    with open(_target, "wb") as _fh:
        _fh.write(_raw)
    _datas.append((_target, "assets/branding/" + _entry["grupo"]))
_ICON = _os.path.join(_BUILD_ASSETS, "pergunta-ai.ico")
# Telas reais do produto e manifesto de artes: sem frontend/ o .exe
# abriria sem a tela pergunta.html; sem o manifesto/.b64 as artes
# oficiais nao decodificam. Somente arquivos publicos da interface.
for _root, _dirs, _files in _os.walk(_os.path.join(_REPO, "frontend")):
    if "preview" in _dirs:
        _dirs.remove("preview")
    for _name in _files:
        _full = _os.path.join(_root, _name)
        _rel = _os.path.relpath(_root, _REPO)
        _datas.append((_full, _rel))
_datas.append((_os.path.join(_REPO, "assets", "branding",
                              "manifesto-aplicado.json"),
               "assets/branding"))
for _grupo in ("app", "exe"):
    _grupo_dir = _os.path.join(_REPO, "assets", "branding", _grupo)
    for _name in sorted(_os.listdir(_grupo_dir)):
        if _name.endswith(".b64"):
            _datas.append((_os.path.join(_grupo_dir, _name),
                           "assets/branding/" + _grupo))

assert _os.path.isfile(_os.path.join(_REPO, "frontend", "e2e-flow.css")), "frontend/e2e-flow.css ausente: atualize o clone (git pull)"
assert _os.path.isfile(_os.path.join(_REPO, "frontend", "pergunta.html"))
a = Analysis(
    ["../../src/desktop/launcher.py"],
    pathex=["../.."],
    binaries=[],
    datas=_datas,
    hiddenimports=_collect("src") + _collect("uvicorn") + ["src.api.app"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PerguntaAi",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # janela própria do app, sem janela de console
    icon=_ICON,  # arte oficial pergunta-ai.ico (16-256)
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PerguntaAi",
)
