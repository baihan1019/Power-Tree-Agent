"""TB2 library-space layout study. No physical units or editor operations."""

import json
from pathlib import Path

from .diagnostic import digest, project

SNAPSHOT = "08c5d80ed6226c057d0a65b02570dd3e2ca705c7e026da34c94b48ee1b3d1df1"
POSITIONS = {
    ref: (135 + 270 * col, 50 + 85 * row)
    for col, refs in enumerate((("U1", "C1", "C3"), ("L1", "C2", "C5", "C4"), ("R1", "R3", "R2", "C6")))
    for row, ref in enumerate(refs)
}


def load_symbols():
    captured = json.loads(Path("examples/symbols-m35.json").read_bytes())
    if digest(captured) != SNAPSHOT or captured["sessionClosed"] is not True:
        raise ValueError("SYMBOL_SNAPSHOT_DRIFT")
    return captured["rows"]


def place(data, rows, positions=POSITIONS):
    model = project(data)
    symbols = {r["id"]: r["geometry"] for r in rows}
    items = data["selection"]["items"]
    if len(rows) != len(symbols) or set(symbols) != {i["binding"]["symbolUuid"] for i in items}:
        raise ValueError("SYMBOL_SET")
    nets = {pin: n["name"] for n in model["nets"] for pin in n["endpoints"]}
    nets.update(dict.fromkeys(model["nc"], "NC"))
    parts = []
    occupied = []
    for item in items:
        ref = item["refdes"]
        cx, cy = positions[ref]
        # Reserve a full label and lead corridor, including the reference above the body.
        if not 130 <= cx <= 680 or not 40 <= cy <= 310:
            raise ValueError("BOUNDS")
        if any(abs(cx - x) < 260 and abs(cy - y) < 80 for x, y in occupied):
            raise ValueError("OVERLAP")
        occupied.append((cx, cy))
        binding = item["binding"]
        uid = binding["symbolUuid"]
        g = symbols[uid]
        if g["uuid"] != uid or g["textAnchors"] or g.get("subPartName"):
            raise ValueError("SYMBOL_IDENTITY")
        expected = sorted((p["number"], p["name"]) for p in binding["pins"])
        if sorted((p["pinNumber"], p["pinName"]) for p in g["pins"]) != expected:
            raise ValueError("PIN_IDENTITY")
        box = g["bodyBBox"]
        full = g["fullBBox"]
        if not (
            -50 <= full["minX"] <= box["minX"] < box["maxX"] <= full["maxX"] <= 50
            and -20 <= full["minY"] <= box["minY"] < box["maxY"] <= full["maxY"] <= 20
        ):
            raise ValueError("SYMBOL_EXTENT")
        pins = []
        for pin in g["pins"]:
            x, y = pin["x"], pin["y"]
            left = pin["side"] == "left"
            if not (
                (left and x == full["minX"] < box["minX"])
                or (pin["side"] == "right" and x == full["maxX"] > box["maxX"])
            ):
                raise ValueError("PIN_SIDE")
            if not full["minY"] <= y <= full["maxY"] or (cx + x) % 5 or (cy - y) % 5:
                raise ValueError("PIN_GRID")
            if any(abs(cy - y - p["y"]) < 10 and p["side"] == pin["side"] for p in pins):
                raise ValueError("PIN_OVERLAP")
            endpoint = ref + "." + pin["pinNumber"]
            net = nets[endpoint]
            pins.append(
                {
                    "endpoint": endpoint,
                    "name": pin["pinName"],
                    "net": net,
                    "side": pin["side"],
                    "x": cx + x,
                    "y": cy - y,
                    "endX": None if net == "NC" else cx + (-65 if left else 65),
                }
            )
        parts.append(
            {
                "ref": ref,
                "symbol": uid,
                "geometryHash": digest(g),
                "cx": cx,
                "cy": cy,
                "body": {
                    "x": cx + box["minX"],
                    "y": cy - box["maxY"],
                    "width": box["maxX"] - box["minX"],
                    "height": box["maxY"] - box["minY"],
                },
                "pins": pins,
            }
        )
    return {
        "kind": "LIBRARY_LAYOUT_ONLY",
        "selectionId": model["selectionId"],
        "snapshotHash": SNAPSHOT,
        "unit": "LIBRARY_RAW",
        "grid": 5,
        "parts": parts,
    }


def study(data):
    try:
        return place(data, load_symbols())
    except (OSError, KeyError, TypeError, ValueError):
        return None
