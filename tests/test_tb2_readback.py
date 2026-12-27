import pytest

from packages.adapters.lceda.audit_tb2 import audit
from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.tb2_sheet import build


def snapshot():
    components = {}
    for ref, item in compile_tb2()["identities"].items():
        components[ref] = {
            "props": {
                "Designator": ref,
                "Supplier Part": item["lcscId"],
                "Manufacturer Part": item["mpn"],
                "Supplier Footprint": item["package"],
                "Footprint": "f",
                "Symbol": "s",
            },
            "pinInfoMap": {},
        }
    for key, net in build()["pins"].items():
        ref, n = key.split(".")
        components[ref]["pinInfoMap"][n] = {"number": n, "net": "" if net == "NC" else net}
    return {"net": {"components": components}, "drc": []}


def test_draft_only():
    data = snapshot()
    with pytest.raises(ValueError, match="DRC"):
        audit(data | {"drc": [{"type": "warn", "rule": "ATTRMATCHCODE"}]})
    report = audit(data)
    assert not report["productionReady"]
    assert (report["components"], report["nets"], report["connectedPins"]) == (11, 7, 25)


@pytest.mark.parametrize("fault", ["reference", "net", "nc", "part", "floating", "error"])
def test_bad_readback(fault):
    data = snapshot()
    u = data["net"]["components"]["U1"]
    if fault == "reference":
        u["props"]["Designator"] = "C1"
    elif fault == "net":
        u["pinInfoMap"]["1"]["net"] = "$1N9"
    elif fault == "nc":
        u["pinInfoMap"]["5"]["net"] = "VIN"
    elif fault == "part":
        u["props"]["Supplier Part"] = "C1"
    else:
        data["drc"].append(
            {
                "type": "warn" if fault == "floating" else "error",
                "rule": "SHOWFLOATING" if fault == "floating" else "ATTRMATCHCODE",
            }
        )
    with pytest.raises(ValueError):
        audit(data)
