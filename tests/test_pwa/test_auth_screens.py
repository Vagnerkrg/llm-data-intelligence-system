"""Tests for the PWA auth screens model (issue #202)."""

from src.pwa.auth_screens import (
    AUTH_SCREENS,
    GENERIC_LOGIN_ERROR,
    GENERIC_RECOVERY_MESSAGE,
    LOGIN_SCREEN,
    RECOVERY_SCREEN,
    REGISTER_SCREEN,
    RESET_SCREEN,
    map_api_error,
    screen_for_route,
)


def test_all_screens_validate_clean():
    for screen in AUTH_SCREENS:
        assert screen.validate() == [], screen.key


def test_routes_are_unique_and_login_matches_shell():
    routes = [s.route for s in AUTH_SCREENS]
    assert len(routes) == len(set(routes))
    assert LOGIN_SCREEN.route == "/login"


def test_screen_for_route():
    assert screen_for_route("/cadastro") is REGISTER_SCREEN
    assert screen_for_route("/recuperar-senha") is RECOVERY_SCREEN
    assert screen_for_route("/nao-existe") is None


def test_register_rejects_short_password_and_mismatch():
    errors = REGISTER_SCREEN.validate_submission(
        {"display_name": "Ana", "email": "ana@exemplo.com",
         "password": "curta", "password_confirm": "outra123"}
    )
    assert any("pelo menos 8" in e for e in errors)
    assert any("nao conferem" in e for e in errors)


def test_register_accepts_valid_submission():
    errors = REGISTER_SCREEN.validate_submission(
        {"display_name": "Ana", "email": "ana@exemplo.com",
         "password": "senha-forte", "password_confirm": "senha-forte"}
    )
    assert errors == []


def test_invalid_email_is_rejected_everywhere():
    for screen in (REGISTER_SCREEN, LOGIN_SCREEN, RECOVERY_SCREEN):
        values = {f.name: "x" for f in screen.fields}
        values["email"] = "sem-arroba"
        assert any("e-mail valido" in e for e in screen.validate_submission(values))


def test_required_fields_are_enforced():
    errors = LOGIN_SCREEN.validate_submission({})
    assert len(errors) == 2


def test_payload_never_includes_confirmation():
    payload = REGISTER_SCREEN.payload(
        {"display_name": " Ana ", "email": "ana@exemplo.com",
         "password": "senha-forte", "password_confirm": "senha-forte"}
    )
    assert payload == {
        "display_name": "Ana",
        "email": "ana@exemplo.com",
        "password": "senha-forte",
    }


def test_login_error_is_generic_no_enumeration():
    for status in (400, 401, 403):
        assert map_api_error("login", status) == GENERIC_LOGIN_ERROR


def test_recovery_message_is_always_generic():
    for status in (200, 400, 404, 500):
        assert map_api_error("recovery", status) == GENERIC_RECOVERY_MESSAGE


def test_reset_requires_token_and_matching_password():
    errors = RESET_SCREEN.validate_submission(
        {"token": "", "new_password": "senha-forte", "password_confirm": "diferente"}
    )
    assert any("obrigatorio" in e for e in errors)
    assert any("nao conferem" in e for e in errors)


def test_api_paths_are_versioned():
    for screen in AUTH_SCREENS:
        assert screen.api_path.startswith("/api/v1/auth/")
        assert screen.api_method == "POST"
