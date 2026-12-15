# PyInstaller spec — Pergunta aí PC (.exe nativo, janela própria) — #259
# Build (somente em Windows real, ainda NÃO executado/provado — #249):
#   pip install -r requirements.txt -r requirements-desktop.txt
#   pyinstaller packaging/windows/pergunta-ai.spec
# Resultado esperado: dist/PerguntaAi/PerguntaAi.exe (sem console).
# Assinatura de código e instalador: etapa futura, com aprovação do
# Vagner (custo/certificado nunca sem aprovação dele).
# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ["../../src/desktop/launcher.py"],
    pathex=["../.."],
    binaries=[],
    datas=[],
    hiddenimports=["src.api.app", "uvicorn"],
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PerguntaAi",
)
