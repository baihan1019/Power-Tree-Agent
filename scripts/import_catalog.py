"""Offline diagnostics only. No provider credentials or writes to frozen examples."""

import argparse
import json
from pathlib import Path

from packages.adapters.lcsc.catalog import digest
from packages.components.procurement import export_csv
from packages.components.service import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    if args.snapshot.stat().st_size > 10_000_000:
        raise ValueError("CATALOG_TOO_LARGE")
    snap, data = run(revised=True, imported=args.snapshot.read_bytes())
    root = Path("work") / "m3-imports" / digest(data)
    root.mkdir(parents=True, exist_ok=True)
    for name, content in [("snapshot", snap.model_dump()), ("result", data)]:
        (root / (name + ".json")).write_text(json.dumps(content, ensure_ascii=False), encoding="utf8")
    (root / "draft.csv").write_bytes(
        export_csv(data["selection"]["items"], data["bom"]["procurement"], snap)
    )
    print(root, "DRAFT", data["bom"]["electrical"])


if __name__ == "__main__":
    main()
