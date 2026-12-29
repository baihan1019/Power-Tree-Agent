from packages.circuit_ir.native_design import plan


def test_damped_bindings():
    sheet = plan(ldo_ma="120", boost_ma="20", topology="parallel", joint_group="damped")
    assert plan(**sheet["request"]) == sheet
    c = sheet["calculation"]["candidates"][0]
    assert c["boost"] == c["dampedRecheck"]["boostByUH"]["22"]
    assert c["netlist"]["snubber"] == ["R6.2", "C12.1"]
    assert sheet["pins"]["R6.1"] == "SW2" and sheet["pins"]["C12.2"] == "GND"
    codes = {x["ref"]: x["code"] for x in c["bom"]}
    assert len(codes) == 24 and codes["L2"] == "C167883" and codes["R3"] == "C23016"
    assert codes["R6"] == "C23345" and codes["C12"] == "C1636"
    assert all(x["code"] == codes[x["ref"]] for x in sheet["parts"])
