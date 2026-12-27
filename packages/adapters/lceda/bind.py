from packages.adapters.lcsc.catalog import digest


def bind(p, rows, reference):
    key = p.part
    found = [a for r in rows if r["id"] == key.lcscId for a in r["list"]]
    b = {
        "state": "AMBIGUOUS" if found else "UNMATCHED",
        "pins": [],
        "evidenceIds": [p.datasheetId],
        **dict.fromkeys(
            ["libraryUuid", "symbolUuid", "footprintUuid", "deviceUuid", "libraryVersion", "geometryHash"]
        ),
    }
    if len(found) != 1:
        return b
    m = found[0]
    b["state"] = "MISMATCH"
    if (m.get("code"), m.get("mpn"), m.get("package"), m.get("brand", "").split("(")[0]) != (
        key.lcscId,
        key.mpn,
        key.package,
        key.manufacturer,
    ):
        return b
    expected = (
        {"1": "GND", "2": "SW", "3": "VIN", "4": "FB", "5": "EN", "6": "BOOT"}
        if p.category == "IC"
        else {"1": "1", "2": "2"}
    )
    pads = m.get("pads", [])
    pins = m.get("pins", [])
    if (
        sorted(a["padNumber"] for a in pads) != sorted(expected)
        or len(pins) != len(expected)
        or dict(pins) != expected
    ):
        return b
    if not all(a["width"] > 0 and a["height"] > 0 for a in pads):
        return b
    if not all(
        [
            m.get("library"),
            m.get("uuid"),
            m.get("symbol", {}).get("uuid"),
            m.get("footprint", {}).get("uuid"),
        ]
    ):
        return b
    if reference.get(key.lcscId) != digest(m):
        return b
    b.update(
        state="VERIFIED",
        libraryUuid=m["library"],
        deviceUuid=m["uuid"],
        symbolUuid=m["symbol"]["uuid"],
        footprintUuid=m["footprint"]["uuid"],
        libraryVersion=digest(m),
        geometryHash=digest([pads, pins]),
        pins=[
            {
                "number": n,
                "name": v,
                "role": v if p.category == "IC" else {"1": "A", "2": "B"}[n],
                "pad": n,
                "ncAllowed": v == "EN",
            }
            for n, v in sorted(pins)
        ],
    )
    return b
