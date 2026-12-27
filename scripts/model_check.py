import json
from pathlib import Path

from packages.adapters.lcsc.catalog import digest
from packages.adapters.local_planner import propose
from packages.planner.tree import DEFAULT, parse, solve

TEXT = "输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA"


def main():
    record = propose(TEXT)
    fields = record["proposal"]["fields"]
    if fields != DEFAULT or parse(TEXT) != fields:
        raise ValueError("EXTRACTION")
    form = solve(DEFAULT)
    replay = solve(fields)
    if form != replay:
        raise ValueError("BUDGET_DRIFT")
    record.update(
        formDigest=digest(form),
        parsedDigest=digest(replay),
        sameResult=True,
        scope="TB5 fixture only; engineering decisions recomputed in Python",
    )
    out = Path("docs/milestones/M6/local-llm.json")
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
    print(record["model"], record["sameResult"])


if __name__ == "__main__":
    main()
