"""Fixed correlated sensitivity points for the reserve BOM, not yield estimates."""

import json
from decimal import Decimal as D
from subprocess import TimeoutExpired

from packages.simulation.joint import DEFAULT, _deck, _measure


def stressed(vin, side):
    if side not in (-1, 0, 1) or vin not in (9, 16):
        raise ValueError("STRESS_CASE")
    deck = _deck(DEFAULT, False, int(vin), 2200, "4.7")
    s = D(int(side))

    def scale(x, t):
        return D(x) * (1 + s * D(t))

    ref = D(".596") + s * D(".015")
    changes = {
        "(.596-v(bfb))": f"({ref}-v(bfb))",
        "103.4k": f"{scale('103.4', '.0005')}k",
        "14k": f"{scale(14, '-.0005')}k",
        "11.5k": f"{scale('11.5', '-.01')}k",
        "4400p": f"{scale(4400, '.05')}p",
        "ln 47u": f"ln {scale(47, '.2')}u",
        "lx 10u": f"lx {scale(10, '.2')}u",
        "ln v5 .08": "ln v5 .12",
        "lx sw .12": "lx sw .18",
    }
    for name, node, c in [("Cout", "v5", 44), ("C8", "v33", "4.7"), ("C10", "out", 10)]:
        changes[f"{name} {node} 0 {c}u"] = (
            f"R{name} {node} e{name} 10m\nL{name} e{name} n{name} 1n\n{name} n{name} 0 {scale(c, '.2')}u"
        )
    for old, new in changes.items():
        if deck.count(old) != (2 if old.startswith("(") else 1):
            raise ValueError("DECK_DRIFT")
        deck = deck.replace(old, new)
    return deck


def check():
    runs = []
    for vin in (9, 16):
        for side in (0, -1, 1):
            try:
                run = _measure(stressed(vin, side), vin)
            except (RuntimeError, TimeoutExpired) as exc:
                run = {
                    "vin": str(vin),
                    "errors": ["TIMEOUT" if isinstance(exc, TimeoutExpired) else str(exc)],
                }
            runs.append(dict(run, side=side))
    return {
        "model": "PWM surrogate + TI TLV75533P + TI TPS61040",
        "fields": DEFAULT,
        "group": "reserve",
        "topology": "parallel",
        "corners": runs,
        "passed": all(not x["errors"] for x in runs),
        "productionReady": False,
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
