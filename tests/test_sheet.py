import pytest

from packages.circuit_ir.tb2_sheet import PLACEMENTS, build, validate


def geometry():
    pins = {
        "U1." + str(i): p
        for i, p in enumerate([(310, 440), (310, 430), (310, 420), (410, 420), (410, 430), (410, 440)], 1)
    }
    for ref, (x, y, rot) in PLACEMENTS.items():
        if ref == "U1":
            continue
        d = 15 if ref in ("C4", "C6") else 20
        for p in (1, 2):
            offset = d if p == 1 else -d
            pins[ref + "." + str(p)] = (
                (x - offset, y) if not rot else (x, y + offset * (1 if rot == 270 else -1))
            )
    return pins


def test_pin_coverage():
    sheet = build()
    validate(sheet, geometry())
    assert len(sheet["parts"]) == 11
    assert len(set(sheet["pins"].values())) == 8


def test_refuse_drift():
    plan = build()
    with pytest.raises(ValueError, match="PIN_MISSED"):
        validate(plan, geometry() | {"C4.1": (813, 555)})
    plan["parts"][0]["mpn"] = "changed"
    with pytest.raises(ValueError, match="PLAN_CHANGED"):
        validate(plan, geometry())
