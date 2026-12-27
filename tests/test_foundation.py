import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.src.main import Design, app


@pytest.fixture
def data():
    return json.loads(Path("examples/tb2.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("case", ["missing", "unit", "extra", "cycle"])
def test_invalid(case, data):
    s = data["requirements"]["source"]
    if case == "missing":
        del s["voltage"]
    if case == "unit":
        s["voltage"]["min"]["unit"] = "A"
    if case == "extra":
        s["invented"] = 12
    if case == "cycle":
        data["tree"]["edges"][-1]["to"]["nodeId"] = "n_buck"
    with pytest.raises(ValueError):
        Design.model_validate(data)


def test_reopen(data, tmp_path, monkeypatch):
    monkeypatch.setenv("PT_HOME", str(tmp_path))
    c = TestClient(app)
    p = "/api/v1/projects"

    def headers():
        return {
            "Origin": "http://testserver",
            "X-PT-Token": c.get("/api/v1/session").json()["token"],
            "Idempotency-Key": uuid.uuid4().hex,
        }

    assert c.post(p, json={"name": "test"}).status_code == 403
    h = headers()
    a = c.post(p, json={"name": "test"}, headers=h).json()
    assert a == c.post(p, json={"name": "test"}, headers=h).json()
    u = p + "/" + a["id"] + "/design"
    r = c.put(u, json=data, headers={**headers(), "If-Match": '"r1"'})
    assert r.status_code == 200, r.text
    assert c.put(u, json=data, headers={**headers(), "If-Match": '"r1"'}).status_code == 412
    assert TestClient(app).get(u).json()["payload"] == data
    assert c.post(p + "/" + a["id"] + "/writes", headers=headers(), json={}).status_code in [
        403,
        404,
        405,
    ]
