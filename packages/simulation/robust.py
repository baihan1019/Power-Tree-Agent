"""Correlated sensitivity points for screened three-rail candidates, not yield estimates."""

import json
from decimal import Decimal as D
from subprocess import TimeoutExpired

from packages.planner.tree import DEFAULT, solve
from packages.simulation.bias import corner_uf, summary
from packages.simulation.joint import _deck, _measure
from packages.simulation.precision import strict


def stressed(vin, side):
    if side not in (-1, 0, 1) or vin not in (9, 16):
        raise ValueError("STRESS_CASE")
    return _stress(_deck(DEFAULT, False, int(vin), 2200, "4.7"), side, 2200, "4.7")


def _stress(deck, side, pf, uf):
    s = D(int(side))

    def scale(x, t):
        return D(x) * (1 + s * D(t))

    ref = D(".596") + s * D(".015")
    changes = {
        "(.596-v(bfb))": f"({ref}-v(bfb))",
        "14k": f"{scale(14, '-.0005')}k",
        "11.5k": f"{scale('11.5', '-.01')}k",
        f" {2 * pf}p": f" {scale(2 * pf, '.05')}p",
        "ln 47u": f"ln {scale(47, '.2')}u",
        "ln v5 .08": "ln v5 .12",
    }
    if pf == 3300:
        changes["103.74k"] = f"{scale(100, '.0005') + scale('3.74', '.01')}k"
        changes.update(
            {
                "lx 22u": f"lx {scale(22, '.2')}u",
                "lx sw .24": "lx sw .36",
                "Rsn sw ns 22": f"Rsn sw ns {scale(22, '.01')}",
                "Csn nx 0 1000p": f"Csn nx 0 {scale(1000, '.05')}p",
            }
        )
    else:
        changes["103.4k"] = f"{scale('103.4', '.0005')}k"
        changes.update({"lx 10u": f"lx {scale(10, '.2')}u", "lx sw .12": "lx sw .18"})
    for name, node, c in [
        ("Cout", "v5", 188 if "Cout v5 0 188u" in deck else 88 if "Cout v5 0 88u" in deck else 44),
        ("C8", "v33", uf),
        ("C10", "out", 10),
    ]:
        value = corner_uf(side) if name == "Cout" and c == 188 else scale(c, ".2")
        changes[f"{name} {node} 0 {c}u"] = (
            f"R{name} {node} e{name} 10m\nL{name} e{name} n{name} 1n\n{name} n{name} 0 {value}u"
        )
    for old, new in changes.items():
        if deck.count(old) != (2 if old.startswith("(") else 1):
            raise ValueError("DECK_DRIFT")
        deck = deck.replace(old, new)
    return deck


def check(fields=DEFAULT, topology="parallel", group="reserve"):
    from packages.simulation.recipes import GROUPS, recheck

    if group not in GROUPS or topology not in ("parallel", "cascade"):
        raise ValueError("STRESS_CASE")
    pf, uf = GROUPS[group]
    plan = solve(fields, topology)
    candidate = plan["candidates"][0]
    fields = plan["fields"]
    lo, hi = D(fields["minV"]), D(fields["maxV"])
    if candidate["errors"] or candidate["warnings"] or not 9 <= lo <= hi <= 16:
        raise ValueError("STATIC_BLOCK")
    if pf == 3300:
        recheck(fields, topology == "cascade")
    bank = "wide" if group == "wide" else group == "buffered"
    runs = []
    for vin in sorted({lo, hi}):
        deck = _deck(fields, topology == "cascade", vin, pf, uf, bank=bank)
        for side in (0, -1, 1):
            try:
                run = _measure(_stress(deck, side, pf, uf), vin)
            except (RuntimeError, TimeoutExpired) as exc:
                run = {
                    "vin": str(vin),
                    "errors": ["TIMEOUT" if isinstance(exc, TimeoutExpired) else str(exc)],
                }
            runs.append(dict(run, side=side))
    reviews = []
    if all(not x["errors"] for x in runs) and pf == 3300:
        critical = min(
            runs, key=lambda x: min(x["metrics"]["v5low"] - 4.75, 5.25 - x["metrics"]["v5high"])
        )
        vin, side = D(critical["vin"]), critical["side"]
        deck = _stress(_deck(fields, topology == "cascade", vin, pf, uf, bank=bank), side, pf, uf)
        reviews = refine(deck, vin, side)
        if len(reviews) == 2 and all(not r["errors"] for r in reviews):
            reviews.extend(strict(deck, vin, side))
    return {
        "bias": summary() if group == "wide" else None,
        "reviews": reviews,
        "model": "PWM surrogate + TI TLV75533P + TI TPS61040",
        "fields": fields,
        "group": group,
        "topology": topology,
        "corners": runs,
        "passed": (pf != 3300 or len(reviews) == 4) and all(not x["errors"] for x in runs + reviews),
        "productionReady": False,
    }


def refine(deck, vin, side):
    """Repeat the limiting 5 V case. Retry solver failures only, never electrical failures."""
    if deck.count("reltol=.005") != 1:
        raise ValueError("DECK_DRIFT")
    results = []
    for rel in (".003", ".0025"):
        for fallback in (False, True):
            settings = "reltol=" + rel + (" itl4=100 gmin=1e-10" if fallback else "")
            source = deck
            if fallback and rel == ".0025":
                source = deck.replace("cshunt=1e-13", "")
                settings = "reltol=.0025 itl4=120 cshunt=1e-14"
            try:
                result = _measure(source.replace("reltol=.005", settings), vin, fine=rel == ".0025")
            except (RuntimeError, TimeoutExpired) as exc:
                if (
                    isinstance(exc, TimeoutExpired) or str(exc) == "CHIP_NONCONVERGENCE"
                ) and not fallback:
                    continue
                result = {
                    "vin": str(vin),
                    "errors": ["TIMEOUT" if isinstance(exc, TimeoutExpired) else str(exc)],
                }
            results.append(dict(result, side=side, settings=settings))
            break
        if results[-1]["errors"]:
            break
    return results


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
