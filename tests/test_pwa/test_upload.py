"""Tests for the PWA upload model (issue #203)."""

import pytest

from src.accounts.plans import DEFAULT_PLANS
from src.pwa.upload import (
    ACCEPT_ATTRIBUTE,
    UploadCandidate,
    UploadProgress,
    check_plan_limits,
)


def test_accepted_formats():
    assert UploadCandidate("vendas.csv", 100).validate() == []
    assert UploadCandidate("relatorio.PDF", 100).validate() == []
    assert ".csv" in ACCEPT_ATTRIBUTE


def test_rejected_format_and_empty():
    assert UploadCandidate("foto.png", 100).validate()
    assert UploadCandidate("sem-extensao", 100).validate()
    assert UploadCandidate("vazio.csv", 0).validate()
    assert UploadCandidate("", 100).validate()


def test_plan_size_limit_precheck():
    basic = DEFAULT_PLANS["basic"]
    big = UploadCandidate("grande.csv", basic.max_file_bytes + 1)
    errors = check_plan_limits(big, basic, active_files=0)
    assert errors and "limite do plano" in errors[0]
    ok = UploadCandidate("pequeno.csv", 1024)
    assert check_plan_limits(ok, basic, active_files=0) == []


def test_plan_active_files_limit_precheck():
    basic = DEFAULT_PLANS["basic"]
    cand = UploadCandidate("novo.csv", 1024)
    errors = check_plan_limits(cand, basic, active_files=basic.max_active_files)
    assert errors and "arquivos ativos" in errors[0]


def test_unlimited_plan_dimension():
    pro = DEFAULT_PLANS["professional"]
    assert pro.max_active_files is None
    cand = UploadCandidate("novo.csv", 1024)
    assert check_plan_limits(cand, pro, active_files=10_000) == []


def test_progress_percent_and_done():
    up = UploadProgress(UploadCandidate("a.csv", 200))
    up.start()
    assert up.advance(50) == 25
    assert up.advance(100) == 75
    assert up.state == "uploading"
    assert up.advance(50) == 100
    assert up.state == "done"
    assert up.finished


def test_progress_never_exceeds_total():
    up = UploadProgress(UploadCandidate("a.csv", 100))
    up.start()
    assert up.advance(10_000) == 100
    assert up.sent_bytes == 100


def test_advance_requires_uploading_and_positive_chunk():
    up = UploadProgress(UploadCandidate("a.csv", 100))
    with pytest.raises(ValueError):
        up.advance(10)
    up.start()
    with pytest.raises(ValueError):
        up.advance(0)


def test_cancel_and_retry_resets():
    up = UploadProgress(UploadCandidate("a.csv", 100))
    up.start()
    up.advance(40)
    up.cancel()
    assert up.view()["can_retry"] is True
    up.retry()
    assert up.state == "queued"
    assert up.sent_bytes == 0
    assert up.percent == 0


def test_fail_keeps_message_and_allows_retry():
    up = UploadProgress(UploadCandidate("a.csv", 100))
    up.start()
    up.fail("Sem conexao.")
    assert up.state == "error"
    assert up.view()["error"] == "Sem conexao."
    up.retry()
    up.start()
    assert up.advance(100) == 100


def test_view_shape():
    up = UploadProgress(UploadCandidate("a.csv", 100))
    view = up.view()
    assert view["name"] == "a.csv"
    assert view["percent"] == 0
    assert view["can_cancel"] is True
    assert view["can_retry"] is False


def test_invalid_state_rejected():
    with pytest.raises(ValueError):
        UploadProgress(UploadCandidate("a.csv", 100), state="voando")
