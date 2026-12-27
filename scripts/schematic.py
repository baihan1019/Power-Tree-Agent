import json
from pathlib import Path

from packages.circuit_ir.schematic import draw

if __name__ == "__main__":
    root = Path("docs/milestones/M6")
    for c in json.loads((root / "budget.json").read_bytes())["candidates"]:
        (root / (c["id"] + ".svg")).write_text(draw(c), encoding="utf8")
