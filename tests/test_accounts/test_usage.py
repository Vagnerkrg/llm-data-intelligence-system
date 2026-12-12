from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.accounts.usage import InvalidUsageEventError, UsageLedger

JAN = datetime(2026, 1, 15, tzinfo=timezone.utc)
FEB = datetime(2026, 2, 2, tzinfo=timezone.utc)


def test_record_assigns_sequence_and_hash_chain():
    ledger = UsageLedger(clock=lambda: JAN)
    first = ledger.record("acc-1", "question")
    second = ledger.record("acc-1", "question", user_id="user-1")
    assert (first.sequence, second.sequence) == (1, 2)
    assert second.previous_hash == first.event_hash
    assert ledger.verify_chain()


def test_totals_per_account_and_kind():
    ledger = UsageLedger(clock=lambda: JAN)
    ledger.record("acc-1", "question", quantity=3)
    ledger.record("acc-1", "file_bytes", quantity=100)
    ledger.record("acc-2", "question", quantity=5)
    assert ledger.total("acc-1", "question") == 3
    assert ledger.total("acc-1", "file_bytes") == 100
    assert ledger.total("acc-2", "question") == 5


def test_monthly_total_respects_calendar_month():
    ledger = UsageLedger()
    ledger.record("acc-1", "question", quantity=2, occurred_at=JAN)
    ledger.record("acc-1", "question", quantity=7, occurred_at=FEB)
    assert ledger.monthly_total("acc-1", "question", 2026, 1) == 2
    assert ledger.monthly_total("acc-1", "question", 2026, 2) == 7


def test_invalid_events_rejected():
    ledger = UsageLedger()
    with pytest.raises(InvalidUsageEventError):
        ledger.record("", "question")
    with pytest.raises(InvalidUsageEventError):
        ledger.record("acc-1", "")
    with pytest.raises(InvalidUsageEventError):
        ledger.record("acc-1", "question", quantity=0)
    with pytest.raises(InvalidUsageEventError):
        ledger.record("acc-1", "question", quantity=-1)
    assert len(ledger) == 0


def test_tampering_breaks_chain_verification():
    ledger = UsageLedger(clock=lambda: JAN)
    ledger.record("acc-1", "question")
    ledger.record("acc-1", "question")
    tampered = [replace(ledger.events()[0], quantity=999), ledger.events()[1]]
    assert not ledger.verify_chain(tampered)


def test_events_filter_by_account_kind_and_window():
    ledger = UsageLedger()
    ledger.record("acc-1", "question", occurred_at=JAN)
    ledger.record("acc-1", "file_upload", occurred_at=FEB)
    assert len(ledger.events(account_id="acc-1", kind="question")) == 1
    assert len(ledger.events(since=FEB)) == 1
    assert len(ledger.events(until=FEB)) == 1


def test_metadata_is_copied_not_shared():
    ledger = UsageLedger(clock=lambda: JAN)
    metadata = {"source": "pwa"}
    event = ledger.record("acc-1", "question", metadata=metadata)
    metadata["source"] = "changed"
    assert event.metadata == {"source": "pwa"}
    assert ledger.verify_chain()
