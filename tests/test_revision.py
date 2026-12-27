import uuid

import pytest
from fastapi.testclient import TestClient

from apps.api.src.main import app
from packages.contracts import Q


@pytest.mark.parametrize(
    "value,unit,result,expected",
    [
        ("800", "mA", "0.8", "A"),
        ("0.10", "µF", "0.0000001", "F"),
        ("1", "ms", "0.001", "s"),
        ("-0.0", "degC", "0", "degC"),
    ],
)
def test_units(value, unit, result, expected):
    assert Q(value=value, unit=unit).model_dump() == {"value": result, "unit": expected}


def test_concurrent_draft(tmp_path, monkeypatch):
    monkeypatch.setenv("PT_HOME", str(tmp_path))
    client = TestClient(app)

    def auth():
        return {
            "Origin": "http://testserver",
            "X-PT-Token": client.get("/api/v1/session").json()["token"],
            "Idempotency-Key": uuid.uuid4().hex,
        }

    root = "/api/v1/projects"
    create = auth()
    pid = client.post(root, json={"name": "sample"}, headers=create).json()["id"]
    assert client.post(root, json={"name": "another"}, headers=create).status_code == 409
    path = root + "/" + pid + "/draft"
    res = client.get(path)
    assert res.status_code == 204 and not res.content
    draft = {
        "draftRev": 1,
        "baseRevision": 1,
        "fields": [{"path": "/source/voltage/min", "raw": "9", "unit": "V"}],
        "notes": None,
    }
    assert client.put(path, json=draft, headers=auth()).status_code == 428
    assert client.put(path, json=draft, headers={**auth(), "If-None-Match": "*"}).status_code == 200
    etag = client.get(path).headers["etag"]
    assert client.put(path, json=draft, headers={**auth(), "If-Match": etag}).json()["draftRev"] == 2
    assert client.put(path, json=draft, headers={**auth(), "If-Match": etag}).status_code == 412
    assert client.get(path).json()["fields"] == draft["fields"]
