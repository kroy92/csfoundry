"""Reading Dataverse rows (dataverse.py): GET only, signed in as [dataverse] says, kept in the recording and read
back in a replay. A fake answers for Dataverse, so nothing is called."""

from types import SimpleNamespace

import pytest
import requests
from chat_fakes import new_run
from sign_in_fakes import fake_azure_sign_in

import csfoundryevals as cf
from csfoundryevals import dataverse, recordings, run

SETTINGS = {"schema": 1, "agents": {}, "dataverse": {"url": "env:DATAVERSE_URL"}}
ROWS = [{"cr123_name": "Test User", "cr123_score": 9}]


def fake_dataverse(monkeypatch, status, body):
    """Dataverse answers every GET with this status and body. Gives back what it was asked."""
    asked = []

    def get(url, headers, timeout):
        asked.append([url, headers])

        def read_json():
            return body

        return SimpleNamespace(status_code=status, text=str(body), json=read_json)

    monkeypatch.setattr(dataverse, "requests", SimpleNamespace(get=get, RequestException=requests.RequestException))
    monkeypatch.setenv("DATAVERSE_URL", "https://org1.crm.example.com/")
    fake_azure_sign_in(monkeypatch)
    return asked


def test_rows_are_read_with_a_get_and_replayed_from_the_recording(monkeypatch, tmp_path):
    asked = fake_dataverse(monkeypatch, 200, {"value": ROWS})
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    assert cf.read_rows("cr123_results?$top=1") == ROWS
    url = "https://org1.crm.example.com/api/data/v9.2/cr123_results?$top=1"
    assert asked == [[url, {"Authorization": "Bearer token-1", "Accept": "application/json"}]]
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())

    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    assert cf.read_rows("cr123_results?$top=1") == ROWS
    assert len(asked) == 1  # the replay asked Dataverse nothing
    with pytest.raises(RuntimeError, match="^setup: Dataverse read 2 is not in the recording; record the test again"):
        cf.read_rows("cr123_results?$top=1")


def test_a_replay_must_read_the_same_table(monkeypatch, tmp_path):
    fake_dataverse(monkeypatch, 200, {"value": ROWS})
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.read_rows("cr123_results?$top=1")
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    with pytest.raises(
        RuntimeError, match="^setup: Dataverse read 1 is of accounts, but the recording read cr123_results"
    ):
        cf.read_rows("accounts?$top=1")


def test_a_replay_must_ask_the_same_query(monkeypatch, tmp_path):
    fake_dataverse(monkeypatch, 200, {"value": ROWS})
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    cf.read_rows("cr123_results?$filter=cr123_order eq '1001'")
    recordings.save(recordings.path_of(tmp_path, run.test_name()), run.current())
    new_run(monkeypatch, "replay", tmp_path, SETTINGS)
    # The rows of order 1001 are no answer for order 1002.
    asked = "asks cr123_results\\?\\$filter=cr123_order eq '1002', but the recording asked cr123_results"
    with pytest.raises(RuntimeError, match="^setup: Dataverse read 1 " + asked):
        cf.read_rows("cr123_results?$filter=cr123_order eq '1002'")
    # A recording made before queries were kept has only the table, and replays as before.
    recording = recordings.load(recordings.path_of(tmp_path, run.test_name()))
    del recording["dataverse"][0]["query"]
    run.current()["recording"] = recording
    run.current()["dataverse"] = []
    assert cf.read_rows("cr123_results?$filter=cr123_order eq '1002'") == ROWS


def test_dataverse_problems_have_kinds(monkeypatch, tmp_path):
    fake_dataverse(monkeypatch, 403, {"error": {"message": "made-up refusal"}})
    new_run(monkeypatch, "live", tmp_path, SETTINGS)
    with pytest.raises(RuntimeError, match="^sign-in: Dataverse answered 403 when reading accounts: "):
        cf.read_rows("accounts?$top=1")
    new_run(monkeypatch, "live", tmp_path, {"schema": 1, "agents": {}})
    with pytest.raises(
        RuntimeError, match=r"^setup: reading Dataverse needs a \[dataverse\] table in csfoundryevals.toml$"
    ):
        cf.read_rows("accounts?$top=1")
