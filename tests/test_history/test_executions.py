import pytest

from src.history.executions import ExecutionRecord, list_executions


def rec(eid, account="acc-1", status="completed", created="2026-12-13T10:00:00"):
    return ExecutionRecord(eid, account, status, created)


RECORDS = [
    rec("e1", created="2026-12-13T09:00:00"),
    rec("e2", status="failed", created="2026-12-13T11:00:00"),
    rec("e3", created="2026-12-13T10:00:00"),
    rec("other", account="acc-2", created="2026-12-13T12:00:00"),
]


def test_lists_only_own_account_newest_first():
    out = list_executions(RECORDS, account_id="acc-1")
    assert [i["execution_id"] for i in out["items"]] == ["e2", "e3", "e1"]
    assert out["count"] == 3 and out["next_cursor"] is None


def test_status_filter():
    out = list_executions(RECORDS, account_id="acc-1", status="failed")
    assert [i["execution_id"] for i in out["items"]] == ["e2"]


def test_unknown_status_rejected():
    with pytest.raises(ValueError):
        list_executions(RECORDS, account_id="acc-1", status="done")


def test_account_required():
    with pytest.raises(ValueError):
        list_executions(RECORDS, account_id="")


def test_page_size_bounds():
    with pytest.raises(ValueError):
        list_executions(RECORDS, account_id="acc-1", page_size=0)
    with pytest.raises(ValueError):
        list_executions(RECORDS, account_id="acc-1", page_size=101)


def test_cursor_pagination():
    first = list_executions(RECORDS, account_id="acc-1", page_size=2)
    assert [i["execution_id"] for i in first["items"]] == ["e2", "e3"]
    assert first["next_cursor"] == "e3"
    second = list_executions(
        RECORDS, account_id="acc-1", page_size=2, cursor=first["next_cursor"]
    )
    assert [i["execution_id"] for i in second["items"]] == ["e1"]
    assert second["next_cursor"] is None


def test_cursor_from_other_account_rejected():
    with pytest.raises(ValueError):
        list_executions(RECORDS, account_id="acc-1", cursor="other")


def test_empty_history_is_empty_not_error():
    out = list_executions([], account_id="acc-1")
    assert out == {"items": [], "count": 0, "next_cursor": None}


def test_summary_has_no_bodies_or_secrets():
    r = ExecutionRecord(
        "e9", "acc-1", "completed", "2026-12-13T10:00:00",
        question_preview="x" * 300, has_sources=True,
    )
    row = list_executions([r], account_id="acc-1")["items"][0]
    assert len(row["question_preview"]) == 120
    assert set(row) == {
        "execution_id", "status", "created_at", "finished_at",
        "dataset_name", "question_preview", "has_sources",
    }


def test_same_timestamp_tiebreak_is_stable():
    records = [rec("a"), rec("b")]
    out = list_executions(records, account_id="acc-1")
    assert [i["execution_id"] for i in out["items"]] == ["b", "a"]
