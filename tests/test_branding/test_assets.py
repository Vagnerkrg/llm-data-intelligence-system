"""Artes oficiais aplicadas: integridade, manifest, telas e .exe."""
import hashlib
import struct
from pathlib import Path

from src.branding.assets import asset_bytes, catalog, materialize_assets
from src.pwa.manifest import PwaConfig
from src.pwa.screens_html import render_pc_login, render_pwa_login

REPO = Path(__file__).resolve().parents[2]


def test_catalog_covers_app_exe_and_og():
    groups = {}
    for entry in catalog():
        groups.setdefault(entry["grupo"], []).append(entry["nome"])
    assert len(groups["app"]) == 11
    assert len(groups["exe"]) == 12
    assert groups["redes"] == ["og-1200x630.png"]


def test_every_asset_decodes_with_matching_hash_and_size():
    for entry in catalog():
        raw = asset_bytes(entry["nome"])
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
        assert len(raw) == entry["bytes"]


def test_png_dimensions_match_manifest():
    for entry in catalog():
        if not entry["nome"].endswith(".png"):
            continue
        raw = asset_bytes(entry["nome"])
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", raw[16:24])
        assert (width, height) == (entry["largura"], entry["altura"])


def test_ico_and_bmp_headers():
    assert asset_bytes("pergunta-ai.ico")[:4] == b"\x00\x00\x01\x00"
    assert asset_bytes("favicon.ico")[:4] == b"\x00\x00\x01\x00"
    assert asset_bytes("instalador-boas-vindas-164x314.bmp")[:2] == b"BM"
    assert asset_bytes("instalador-cabecalho-150x57.bmp")[:2] == b"BM"


def test_materialize_writes_real_files(tmp_path):
    written = materialize_assets(tmp_path, groups=("app", "exe"))
    assert "assets/branding/app/pwa-512.png" in written
    assert "assets/branding/exe/pergunta-ai.ico" in written
    icon = tmp_path / "assets/branding/exe/pergunta-ai.ico"
    assert icon.read_bytes() == asset_bytes("pergunta-ai.ico")


def test_manifest_uses_official_name_and_icons():
    manifest = PwaConfig().manifest()
    assert manifest["name"] == "Pergunta aí"
    assert manifest["short_name"] == "Pergunta aí"
    srcs = {icon["src"] for icon in manifest["icons"]}
    assert "/assets/branding/app/pwa-192.png" in srcs
    assert "/assets/branding/app/pwa-maskable-512.png" in srcs
    assert any(i.get("purpose") == "maskable" for i in manifest["icons"])


def test_screens_head_links_applied_artes():
    for page in (render_pwa_login(), render_pc_login()):
        assert 'rel="manifest" href="/manifest.webmanifest"' in page
        assert "/assets/branding/app/favicon-32.png" in page
        assert "/assets/branding/app/apple-touch-180.png" in page
        assert "/assets/branding/redes/og-1200x630.png" in page
        assert 'name="theme-color"' in page


def test_windows_spec_consumes_official_icon_and_datas():
    spec = (REPO / "packaging/windows/pergunta-ai.spec").read_text(
        encoding="utf-8")
    assert "icon=_ICON" in spec
    assert "pergunta-ai.ico" in spec
    assert "datas=_datas" in spec
    assert "manifesto-aplicado.json" in spec
