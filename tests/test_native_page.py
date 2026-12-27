import json

import pytest

from packages.adapters.lceda.native_page import check_parent, finalize


def test_closed_page(tmp_path):
    def atom(kind, **data):
        return json.dumps({"type": kind}) + "||" + json.dumps(data) + "|"

    p = tmp_path / "P1.esch2"
    cfg = tmp_path / "S.ecfg"
    cfg.write_text(atom("DOCHEAD", docType="SCH", uuid="sch"))
    p.write_text(
        "\n".join(
            [
                atom("DOCHEAD", docType="DEVICE", uuid="dev"),
                atom(
                    "META",
                    attributes={"Name": "={Value}", "Value": "100nF", "Manufacturer Part": "model"},
                ),
                '{"type":"ATTR"}|||',
                atom("DOCHEAD", docType="SCH_PAGE", uuid="p1"),
                atom("META", schematic="sch"),
                atom("ATTR", key="Designator", value="C3", parentId="x", x=1, y=10),
                atom("ATTR", key="Device", value="dev", parentId="x"),
                atom("ATTR", key="Name", value="model", parentId="x"),
            ]
        )
    )
    old = p.read_bytes()
    with pytest.raises(ValueError, match="PAGE_ID"):
        finalize(tmp_path, tmp_path, "p2")
    assert p.read_bytes() == old
    finalize(tmp_path, tmp_path, "p1")
    rows, _, _ = check_parent(p)
    assert (tmp_path / "before.esch2").read_bytes() == old
    assert sum(h["type"] == "CANVAS" for h, _, _ in rows) == 1
    assert rows[-1][1]["value"] is None
    cfg.write_text(atom("DOCHEAD", docType="SCH", uuid="other"))
    with pytest.raises(ValueError, match="PARENT_UUID"):
        check_parent(p)
