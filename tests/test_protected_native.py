import csv
import json
from pathlib import Path

import pytest

from packages.circuit_ir.native_design import plan
from packages.circuit_ir.protected import bom_csv


def test_protected_binding():
    args = {"ldo_ma": "120", "boost_ma": "20", "topology": "parallel", "joint_group": "protected"}
    s = plan(**args)
    assert plan(**s["request"]) == s
    rows = list(csv.DictReader(bom_csv(s).splitlines()))
    assert all(r["Qty"] == "1" and r["Value"] for r in rows)
    assert next(r for r in rows if r["Ref"] == "R10")["Value"] == "66.5kΩ"
    assert len(rows) == len(s["parts"]) == 41
    assert {x["ref"]: x["code"] for x in s["parts"]} == {x["Ref"]: x["LCSC"] for x in rows}
    assert s["pins"]["U4.5"] == s["pins"]["C1.1"] == "VIN"
    assert s["pins"]["J1.1"] == s["pins"]["U4.3"] == s["pins"]["U4.4"] == "RAW"
    assert s["pins"]["U4.9"] == "GND" and s["pins"]["U1.5"] == "BUCK_EN"
    assert "J1.3" not in s["pins"] and s["pins"]["R11.1"] == "VIN"
    assert all(s["pins"][n] == "BUCK_EN" for n in ("R11.2", "R12.1", "C21.1"))
    assert s["pins"]["R12.2"] == s["pins"]["C21.2"] == "GND"
    assert s["pins"]["R10.2"] == s["pins"]["R3.2"]
    assert not any(i["x"] >= 460 and i["y"] <= 190 for i in s["parts"])
    smaller = plan(**args, load_ma="630")
    assert "C16.1" not in smaller["pins"] and smaller["changedValues"]["C4"] == "2.2nF"
    with pytest.raises(ValueError):
        plan(**(args | {"topology": "cascade"}))


def test_cascade_sheet():
    s = plan(ldo_ma="60", boost_ma="15", topology="cascade", joint_group="protected")
    assert s["calculation"]["candidates"][0]["id"] == "cascade"
    assert all(s["pins"][key] == "V33" for key in ("L2.1", "U3.4", "U3.5", "C9.1", "U2.5"))
    assert s["pins"]["U2.1"] == "VOUT" and len(s["parts"]) == 41
    assert s["pins"]["J1.2"] == "GND"
    assert not any(p.startswith("J1") and n == "BUCK_EN" for p, n in s["pins"].items())
    assert plan(**s["request"]) == s


def test_updated_evidence():
    def read(name):
        return json.loads(Path(f"docs/milestones/M5/protected{name}.json").read_bytes())

    warm = read("-warm")
    assert warm["transientPassed"] and len(warm["refined"]) == 2
    assert min(r["marginMV"] for r in warm["runs"]) >= 10
    for vin in (9, 12, 16):
        r = read(vin)
        assert r["vin"] == vin and r["passed"] and r["proposal"] == warm["proposal"]
