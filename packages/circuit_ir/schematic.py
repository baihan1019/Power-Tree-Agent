"""Standalone labelled schematic study, never EDA input."""

from html import escape

GROUPS = [
    ("01   BUCK", "U1 C1 C3 L1 C2 C5 R1 R3 R2 C4 C6", "#ffe3d3"),
    ("02   LDO", "U2 C7 C8", "#d4f6ee"),
    ("03   BOOST", "U3 C9 L2 D1 C10 R4 R5 C11", "#dbebff"),
]
CHIPS = {
    "U1": ["GND", "SW", "VIN", "FB", "EN", "BOOT"],
    "U2": ["IN", "GND", "EN", "NC", "OUT"],
    "U3": ["SW", "GND", "FB", "EN", "VIN"],
}
VALUES = {
    "L1": "47 µH",
    "L2": "10 µH",
    "C1": "22 µF",
    "C2": "22 µF",
    "C3": "100 nF",
    "C4": "39 pF",
    "C5": "22 µF",
    "C6": "39 pF",
    "R1": "100 kΩ",
    "R2": "14 kΩ",
    "R3": "3.4 kΩ",
    "C7": "1 µF",
    "C8": "1 µF",
    "C9": "4.7 µF",
    "C10": "10 µF",
    "C11": "10 pF",
    "R4": "100 kΩ",
    "R5": "11.5 kΩ",
    "D1": "SS14",
}
ICONS = {
    "R": "M-46 0H-20V-6H20V6H-20V0 M20 0H46",
    "C": "M-46 0H-4 M-4 -12V12 M4 -12V12 M4 0H46",
    "L": "M-46 0H-24 q6 -18 12 0 q6 -18 12 0 q6 -18 12 0 q6 -18 12 0H46",
    "D": "M-46 0H-9 M-9 -11V11 M-9 0L9 -11V11Z M9 0H46",
}


def draw(candidate):
    nodes = {p: n for n, pins in candidate["netlist"].items() for p in pins}
    nodes.update(dict.fromkeys(candidate["noConnects"], "NC"))
    seen = set()
    parts = {x["ref"]: x["mpn"] for x in candidate["bom"]}
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1350 1110" width="1350" height="1110">',
        '<rect width="1350" height="1110" fill="#faf9f4"/>',
        '<g fill="#202a32" font-family="Consolas,Microsoft YaHei,monospace" font-size="15">',
    ]

    def label(x, y, s, anchor="middle", size=15, color="#202a32"):
        out.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{color}">{escape(s)}</text>'
        )

    def terminal(ref, p, x, y, d):
        key = f"{ref}.{p}"
        if key in seen:
            raise ValueError("DUPLICATE_PIN")
        seen.add(key)
        net = nodes[key]
        color = "#00635a" if net.startswith("rail") else "#174db1" if net != "NC" else "#a72b28"
        label(x + 8 * d, y + 5, net, "start" if d == 1 else "end", 15, color)
        label(x - 6 * d, y - 5, str(p), size=11)
        out.append(f'<circle cx="{x}" cy="{y}" r="2.7" fill="{color}"/>')

    label(28, 40, "POWER TREE    /    TB5     " + candidate["id"].upper(), "start", 23)
    label(1320, 40, "仅供诊断 · 同名标签相连 · 未通过选料与实板审查", "end", 16, "#a72b28")
    for i, (title, refs, fill) in enumerate(GROUPS):
        x = 235 + i * 440
        out.append(f'<rect x="{x - 210}" y="65" width="420" height="42" rx="5" fill="{fill}"/>')
        label(x, 92, title, size=19)
        for j, ref in enumerate(refs.split()):
            if j == 0:
                label(x, 136, ref + "   " + parts[ref])
                out.append(
                    f'<rect x="{x - 67}" y="149" width="134" height="105" fill="white" stroke="#455565"/>'
                )
                for p, name in enumerate(CHIPS[ref], 1):
                    d = -1 if p <= 3 else 1
                    y = 171 + 30 * ((p - 1) % 3)
                    label(x + 39 * d, y + 5, name)
                    out.append(f'<path d="M{x + 67 * d} {y}h{24 * d}" stroke="#455565"/>')
                    terminal(ref, p, x + 91 * d, y, d)
            else:
                y = 241 + j * 76
                label(x, y - 22, ref + "   " + VALUES[ref])
                out.append(
                    f'<path transform="translate({x} {y})" d="{ICONS[ref[0]]}" fill="none" stroke="#455565" stroke-width="2"/>'
                )
                terminal(ref, 1, x - 46, y, -1)
                terminal(ref, 2, x + 46, y, 1)
    if seen != set(nodes) or len(seen) != sum(len(p) for p in candidate["netlist"].values()) + len(
        candidate["noConnects"]
    ):
        raise ValueError("CONNECTIVITY")
    label(30, 1070, " / ".join(candidate["errors"]) or "UNKNOWN", "start", 16, "#a72b28")
    label(1320, 1070, "DRAFT   ·   L1 等为参考值，禁用于采购和生产", "end")
    return "".join(out + ["</g></svg>"])


