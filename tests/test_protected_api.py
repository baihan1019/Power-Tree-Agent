from fastapi.testclient import TestClient

from apps.api.src import main
from packages.planner.tree import DEFAULT, solve


def test_export_binding(monkeypatch):
    client = TestClient(main.app)
    headers = {"origin": "http://testserver", "x-pt-token": main.token, "idempotency-key": "protected"}

    def post(path, **extra):
        payload = {
            "fields": DEFAULT,
            "lock": "auto",
            "revision": solve(DEFAULT)["revision"],
            "candidate": "parallel",
        }
        return client.post("/api/v1/tree/" + path, json=payload | extra, headers=headers)

    assert post("protected", candidate="cascade").status_code == 422
    assert post("protected", revision="stale").status_code == 409
    fields = DEFAULT | {"ldoMA": "60", "boostMA": "15"}
    args = {"candidate": "cascade", "fields": fields, "revision": solve(fields)["revision"]}
    cascade = post("protected", **args).json()
    assert cascade["autoEnable"]["earliestMS"] > 2
    assert "U3.4" in cascade["candidate"]["netlist"]["V33"]
    assert "J1.3" not in cascade["candidate"]["netlist"]["BUCK_EN"]
    assert post("native", ticket=cascade["ticket"]).status_code == 409
    result = post("protected").json()
    assert "TPS259570DSGR" in result["bomCsv"] and len(result["candidate"]["bom"]) == 41
    assert result["ticket"].startswith("draft-") and not result["productionReady"]
    ticket = result["ticket"]
    assert post("native", ticket=ticket, candidate="cascade").status_code == 422
    monkeypatch.setattr(main, "export_native", lambda req, options: main.JSONResponse(options))
    assert post("native", ticket=ticket).json()["joint_group"] == "protected"
    old = main.joint_results[ticket]
    monkeypatch.setitem(main.joint_results, ticket, (*old[:3], "other BOM"))
    assert post("native", ticket=ticket).status_code == 409
