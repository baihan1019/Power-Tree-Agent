from fastapi.testclient import TestClient

from apps.api.src.main import app, token
from packages.adapters.lceda import draft
from packages.planner.tree import DEFAULT, solve


def test_native_click(monkeypatch, tmp_path):
    monkeypatch.setenv("PT_HOME", str(tmp_path))
    calls = []

    def fake(**opts):
        calls.append(opts)
        path = tmp_path / "draft.zip"
        path.write_bytes(b"PK")
        return path

    monkeypatch.setattr(draft, "generate", fake)
    client = TestClient(app)
    headers = {"origin": "http://testserver", "x-pt-token": token, "idempotency-key": "one"}
    payload = {
        "fields": DEFAULT,
        "lock": "auto",
        "revision": solve(DEFAULT)["revision"],
        "candidate": "parallel",
    }

    def post(**change):
        return client.post("/api/v1/tree/native", json=payload | change, headers=headers)

    assert post(revision="old").status_code == 409
    assert post(candidate="fake").status_code == 422
    assert post(path="test").status_code == 422
    assert not calls
    assert post().content == b"PK"
    assert post().status_code == 409
    assert len(calls) == 1 and calls[0]["topology"] == "parallel"
