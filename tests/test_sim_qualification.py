import json
from pathlib import Path

from packages.simulation.qualification import assess


def test_real_gates():
    def read(key):
        return json.loads((Path("docs/milestones/M5") / (key + ".json")).read_text())

    warm = read("compensation") | {"refined": read("compensation-strict")}
    cold = [read(f"ef{v}") for v in (9, 12, 16)]
    protection = read("input-limit")["screen"]
    native = read("official-step")
    r = assess(warm, cold, protection, native)
    assert not r["passed"] and not r["productionReady"]
    assert r["errors"] == ["NATIVE_STEP"]
    assert assess(warm | {"refined": []}, cold[:2], protection[:-1], native)["errors"] == [
        "COMPENSATION",
        "STARTUP",
        "INPUT_LIMIT",
        "NATIVE_STEP",
    ]
    cold[0]["proposal"] = None
    assert "STARTUP" in assess(warm, cold, protection, native)["errors"]
