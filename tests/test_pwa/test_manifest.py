import json

import pytest

from src.pwa import APP_TECHNOLOGY_DECISION, PwaConfig


def test_default_config_is_valid():
    assert PwaConfig().validate() == []


def test_manifest_has_installability_fields():
    manifest = PwaConfig().manifest()
    for key in ("name", "short_name", "start_url", "display", "icons"):
        assert manifest[key]
    assert manifest["display"] == "standalone"
    assert manifest["lang"] == "pt-BR"


def test_manifest_json_roundtrip():
    parsed = json.loads(PwaConfig().manifest_json())
    assert parsed["name"] == "LLM Data Intelligence"


def test_invalid_display_is_rejected():
    errors = PwaConfig(display="windowed").validate()
    assert any("display" in error for error in errors)


def test_start_url_outside_scope_is_rejected():
    errors = PwaConfig(start_url="/app", scope="/admin/").validate()
    assert any("scope" in error for error in errors)


def test_missing_icon_sizes_are_rejected():
    config = PwaConfig(icons=({"src": "/i.png", "sizes": "64x64"},))
    assert any("icons" in error for error in config.validate())


def test_manifest_raises_on_invalid_config():
    with pytest.raises(ValueError):
        PwaConfig(name="").manifest()


def test_approved_decision_is_pwa_first():
    assert APP_TECHNOLOGY_DECISION["approach"] == "pwa_first"
    assert APP_TECHNOLOGY_DECISION["stores"] == "later"
    assert APP_TECHNOLOGY_DECISION["pricing_currency"] == "BRL"
