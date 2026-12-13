"""Tests for the on-premise installable core (issue #208)."""

import pytest

from src.onpremise.package import (
    CORE_SERVICES,
    REQUIRED_SECRET_NAMES,
    DataArchitecture,
    OnPremisePackage,
    compose_services,
    install_checklist,
)


def _ready() -> OnPremisePackage:
    return OnPremisePackage(configured_secret_names=REQUIRED_SECRET_NAMES)


def test_default_package_has_all_core_services():
    package = OnPremisePackage()
    assert package.services == CORE_SERVICES
    assert package.missing_services == ()


def test_unknown_service_rejected():
    with pytest.raises(ValueError):
        OnPremisePackage(services=("api", "crypto_miner"))


def test_invalid_port_rejected():
    with pytest.raises(ValueError):
        OnPremisePackage(interface_port=70000)


def test_missing_secret_blocks_install():
    package = OnPremisePackage()
    assert not package.ready_to_install
    assert "missing_secret_names" in package.install_blockers()


def test_ready_when_secrets_configured_by_name():
    assert _ready().ready_to_install


def test_interface_local_only_by_default():
    assert OnPremisePackage().interface_is_local_only
    assert not OnPremisePackage(interface_host="0.0.0.0").interface_is_local_only


def test_data_architecture_valid_by_default():
    assert DataArchitecture().is_valid


def test_session_cache_must_be_erased_and_separate():
    arch = DataArchitecture(
        session_cache_erased_on_close=False,
        session_cache_separate_from_client_db=False,
    )
    assert not arch.is_valid
    assert "session_cache_must_be_erased" in arch.violations()
    assert "session_cache_must_be_separate" in arch.violations()


def test_local_database_must_persist_and_learn():
    arch = DataArchitecture(
        local_database_persistent=False, local_database_learns=False
    )
    assert "local_database_must_persist" in arch.violations()
    assert "local_database_must_learn" in arch.violations()


def test_compose_services_mirror_model_without_secret_values():
    services = compose_services()
    assert set(services) == set(CORE_SERVICES)
    assert services["api"]["environment_names"] == list(REQUIRED_SECRET_NAMES)
    assert services["local_interface"]["ports"] == ["127.0.0.1:8080:8080"]


def test_checklist_lists_only_what_is_missing():
    items = install_checklist(OnPremisePackage())
    assert items == ("configure_secret:LLM_API_KEY",)
    assert install_checklist(_ready()) == ("ready_to_install",)
