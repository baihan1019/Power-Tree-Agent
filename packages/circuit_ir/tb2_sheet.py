"""A4 drawing in native JLCEDA Pro 4.1.126 schematic coordinates, Y up."""

import itertools

from packages.circuit_ir.candidate import compile_tb2

# For vertical passives, pin 1 faces up (270 degrees).
PLACEMENTS = {
    "U1": (360, 430, 0),
    "C1": (150, 310, 270),
    "C3": (470, 550, 90),
    "L1": (520, 650, 0),
    "R1": (600, 590, 270),
    "R3": (740, 500, 270),
    "R2": (740, 310, 270),
    "C4": (800, 540, 270),
    "C6": (900, 540, 270),
    "C2": (990, 310, 270),
    "C5": (1080, 310, 270),
}

# Each Source wire group needs its own net even at coincident vertices.
GROUPS = [
    ("VIN", [[(310, 420), (150, 420), (150, 330)]]),
    (
        "GND",
        [
            [(150, 290), (150, 230), (740, 230), (990, 230), (1080, 230), (1080, 290)],
            [(740, 290), (740, 230)],
            [(990, 290), (990, 230)],
        ],
    ),
    ("GND", [[(250, 490), (290, 490), (290, 440), (310, 440)]]),
    (
        "N_BUCK_SW",
        [
            [(220, 650), (470, 650), (500, 650)],
            [(220, 650), (220, 430), (310, 430)],
            [(470, 650), (470, 570)],
        ],
    ),
    ("N_BUCK_BOOT", [[(410, 440), (470, 440), (470, 530)]]),
    (
        "VOUT",
        [
            [(540, 650), (600, 650), (800, 650), (900, 650), (990, 650), (1080, 650), (1080, 330)],
            [(600, 650), (600, 610)],
            [(800, 650), (800, 555)],
            [(900, 650), (900, 555)],
            [(990, 650), (990, 330)],
        ],
    ),
    ("N_BUCK_FB_MID", [[(600, 570), (740, 570), (740, 520)]]),
    (
        "N_BUCK_FB",
        [
            [(410, 420), (740, 420), (800, 420), (900, 420), (900, 525)],
            [(740, 330), (740, 420), (740, 480)],
            [(800, 525), (800, 420)],
        ],
    ),
]
# Visible annotations for legacy symbols whose Value field is hidden.
NOTES = {"C3": (486, 540, "100nF"), "R3": (756, 490, "3.4k\u03a9"), "R2": (756, 300, "14k\u03a9")}
TEXTS = [
    (85, 755, "POWER TREE    /    TB2     +5 V   0.8 A     |     ENGINEERING DRAFT"),
    (85, 715, "01     9 - 16 V DC INPUT"),
    (410, 715, "02     TPS54202  /  BUCK"),
    (790, 715, "03     OUTPUT  /  FEEDBACK"),
    (85, 155, "DRAFT ONLY    /    NOT FOR PRODUCTION"),
    (85, 120, "VIN and VOUT are external nets. EN floats by design."),
    (85, 85, "Check capacitor bias, thermal limits and loop response."),
]


def build():
    candidate = compile_tb2()
    names = {i["id"]: i["refdes"] for i in candidate["ir"]["instances"]}
    expected = {
        names[e["instanceId"]] + "." + e["pin"]: n["name"]
        for n in candidate["ir"]["nets"]
        for e in n["endpoints"]
    }
    expected["U1.5"] = "NC"
    if set(names.values()) != set(PLACEMENTS):
        raise ValueError("UNSUPPORTED_GROUP")
    parts = []
    for ref, (x, y, rotation) in PLACEMENTS.items():
        identity = candidate["identities"][ref]
        parts.append(
            {
                "ref": ref,
                "x": x,
                "y": y,
                "rotation": rotation,
                "mpn": identity["mpn"],
                "code": identity["lcscId"],
            }
        )
    wires = [{"name": net, "line": [list(q) for q in line]} for net, paths in GROUPS for line in paths]
    return {"kind": "TB2_DRAFT", "parts": parts, "wires": wires, "pins": expected, "texts": TEXTS}


def validate(sheet, observed):
    from .native_design import plan

    expected = plan(**sheet["request"]) if "request" in sheet else build()
    if sheet != expected:
        raise ValueError("PLAN_CHANGED")
    if set(observed) != set(sheet["pins"]):
        raise ValueError("PIN_SET")
    from .rails import routes

    occupied = {}
    for wire in routes(sheet, observed):
        points = wire["line"]
        for (x, y), (u, v) in itertools.pairwise(points):
            if (x == u) == (y == v):
                raise ValueError("NOT_ORTHOGONAL")
            length = abs(u - x) + abs(v - y)
            for i in range(length + 1):
                pt = x + i * (u - x) // length, y + i * (v - y) // length
                if occupied.setdefault(pt, wire["name"]) != wire["name"]:
                    raise ValueError("NET_SHORT")
    for pin, point in observed.items():
        if occupied.get(tuple(point), "NC") != sheet["pins"][pin]:
            raise ValueError("PIN_MISSED " + pin)
