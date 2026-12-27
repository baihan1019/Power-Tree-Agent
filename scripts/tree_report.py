from decimal import Decimal as D
from pathlib import Path

from packages.planner.tree import DEFAULT, affected, boost, check_proposal, ldo, parse, solve
from scripts.studies import save


def main():
    root = Path("docs/milestones/M6")
    text = "输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA"
    budget = solve(parse(text))
    save(root / "budget.json", budget)
    save(
        root / "invalidation.json",
        {k: affected(k) for k in ("load", "part", "price", "stock", "move", "expiry")},
    )
    save(
        root / "requirements.json",
        {"text": text, "fields": parse(text), "provider": "LOCAL_RULES", "external": "BLOCKED"},
    )
    cases = {
        "TB3_TI_eq9": {
            "package": "DRV",
            "thetaJA": "100.2",
            "ambientMaxC": str(D(125) - D("100.2") * (D("4.3") - D("3.3")) * D(".25")),
        },
        "TB3_reference": ldo(D("4.3"), D("4.3"), D(".25"), 70),
        "TB3_application": ldo(D(5), D(5), D(".12"), 50),
        "TB4_reference": boost(D("1.8"), D(6), D(18), D(".01")),
        "TB4_application": boost(D(5), D(5), D(12), D(".02")),
        "TB5": [[c["id"], c["busA"], c["errors"]] for c in budget["candidates"]],
        "TB7": [c["errors"] for c in solve(DEFAULT | {"directMA": "2100"})["candidates"]],
    }
    for kind in ["BUCK", "BOOST"]:
        try:
            check_proposal({"topology": kind, "targetV": "12"}, DEFAULT)
        except ValueError as e:
            cases["TB6_" + kind] = str(e)
    save(root / "cases.json", cases)
    print(cases["TB5"])


if __name__ == "__main__":
    main()
