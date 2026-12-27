import pytest

from packages.circuit_ir.native_design import plan


def test_auto_tree():
    sheet = plan(ldo_ma="120", boost_ma="20")
    assert len(sheet["parts"]) == 22
    assert sheet["pins"]["U2.4"] == "NC"
    assert sheet["pins"]["U3.5"] == "VOUT"
    assert sheet["pins"]["D1.1"] == "V12"
    assert sheet["pins"]["D1.2"] == "SW2"
    assert len(sheet["pins"]) == 54
    assert sheet["calculation"]["candidates"][0]["verdict"] == "UNKNOWN"


def test_series_and_budget():
    s = plan(ldo_ma="30", boost_ma="10", topology="cascade")
    for key in ("U3.5", "U3.4", "C9.1", "L2.1"):
        assert s["pins"][key] == "V33"
    with pytest.raises(ValueError, match="TREE_BLOCKED"):
        plan(ldo_ma="490", boost_ma="60", topology="cascade")
    with pytest.raises(ValueError, match="TREE_ARGUMENTS"):
        plan(ldo_ma="50")


# Calibrated pin positions from the native editor. Omit all project and primitive IDs.
PINS = {
    "U1.1": [310, 540],
    "U1.2": [310, 530],
    "U1.3": [310, 520],
    "U1.4": [410, 520],
    "U1.5": [410, 530],
    "U1.6": [410, 540],
    "C1.1": [150, 430],
    "C1.2": [150, 390],
    "C3.1": [470, 630],
    "C3.2": [470, 670],
    "L1.2": [540, 750],
    "L1.1": [500, 750],
    "R1.2": [600, 670],
    "R1.1": [600, 710],
    "R3.2": [740, 580],
    "R3.1": [740, 620],
    "R2.2": [740, 390],
    "R2.1": [740, 430],
    "C4.1": [800, 655],
    "C4.2": [800, 625],
    "C6.1": [900, 655],
    "C6.2": [900, 625],
    "C2.1": [990, 430],
    "C2.2": [990, 390],
    "C5.1": [1080, 430],
    "C5.2": [1080, 390],
    "U2.1": [155, 255],
    "U2.2": [155, 245],
    "U2.3": [155, 235],
    "U2.4": [225, 235],
    "U2.5": [225, 255],
    "C7.2": [60, 225],
    "C7.1": [60, 265],
    "C8.2": [320, 225],
    "C8.1": [320, 265],
    "U3.1": [515, 255],
    "U3.2": [515, 245],
    "U3.3": [515, 235],
    "U3.4": [585, 235],
    "U3.5": [585, 255],
    "L2.2": [420, 225],
    "L2.1": [420, 265],
    "D1.2": [695, 225],
    "D1.1": [695, 265],
    "C9.1": [320, 115],
    "C9.2": [320, 75],
    "C10.1": [795, 260],
    "C10.2": [795, 230],
    "R4.2": [895, 225],
    "R4.1": [895, 265],
    "R5.2": [995, 265],
    "R5.1": [995, 225],
    "C11.1": [1095, 265],
    "C11.2": [1095, 225],
}


@pytest.mark.parametrize("ldo,boost,topology", [("120", "20", "auto"), ("30", "10", "cascade")])
def test_native_wiring(ldo, boost, topology):
    from packages.circuit_ir.rails import routes
    from packages.circuit_ir.tb2_sheet import validate

    sheet = plan(ldo_ma=ldo, boost_ma=boost, topology=topology)
    validate(sheet, PINS)
    assert all(
        x % 5 == 0 and y % 5 == 0 and (x < 460 or y >= 190)
        for wire in routes(sheet, PINS)
        for x, y in wire["line"]
    )
    with pytest.raises(ValueError):
        validate(sheet, PINS | {"R5.2": [995, 290]})
