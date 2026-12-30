"""Local native Cadence bundle. Never publish model bytes or execute imported decks."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from packages.simulation.bias import corner_uf
from packages.simulation.official import library, verify
from packages.simulation.pspice import BENCH, print_nodes, read_trace


def cases():
    result = {"nominal": BENCH}
    for name, uf in [("typical", corner_uf(0)), ("low", corner_uf(-1)), ("charge", 211)]:
        result[name] = BENCH.replace("188u", f"{uf}u")
    return result


def export():
    data = library()
    circuits = {key: print_nodes(deck) for key, deck in cases().items()}
    path = Path("outputs/TPS54202-bias-bench.zip")
    path.parent.mkdir(exist_ok=True)
    report = verify(data) | {
        "cases": {k: hashlib.sha256(v.encode("ascii")).hexdigest() for k, v in circuits.items()}
    }
    with ZipFile(path, "x") as z:
        z.writestr("TPS54202_TRANS.LIB", data)
        for key, deck in circuits.items():
            z.writestr(key + ".cir", deck)
        z.writestr("status.json", json.dumps(report, indent=2))
    with ZipFile(path) as z:
        verify(z.read("TPS54202_TRANS.LIB"))
        for key, deck in circuits.items():
            if z.read(key + ".cir") != deck.encode("ascii"):
                raise ValueError("BENCH_DRIFT")
    return report


def read_results(folder):
    # Externally generated traces have no trusted chain of custody.
    verify((folder / "TPS54202_TRANS.LIB").read_bytes())
    records = {}
    for key, deck in cases().items():
        if (folder / (key + ".cir")).read_text(encoding="ascii") not in (deck, print_nodes(deck)):
            raise ValueError("BENCH_DRIFT")
        records[key] = read_trace(folder / (key + ".out"))
    return {"origin": "EXTERNAL_UNVERIFIED", "traces": records, "productionReady": False}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--read", type=Path)
    args = parser.parse_args()
    print(json.dumps(read_results(args.read) if args.read else export(), indent=2))
