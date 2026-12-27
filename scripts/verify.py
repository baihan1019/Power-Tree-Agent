import argparse
import json
import subprocess
import sys
from pathlib import Path

from scripts.doctor import out, save

parser = argparse.ArgumentParser()
parser.add_argument("--milestone", choices=["M1", "M2", "M3", "M4", "M5", "M6"], required=True)
parser.add_argument("--mode", choices=["offline", "live"], required=True)
args = parser.parse_args()
subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
subprocess.run([sys.executable, "-m", "scripts.export_contracts", "--check"], check=True)
if args.milestone in ("M4", "M5", "M6"):
    from packages.circuit_ir.candidate import compile_tb2, verify
    from scripts.rehearse import exercise

    if verify(compile_tb2()) != 25 or exercise()["liveWrite"]:
        raise RuntimeError("STUDY_FAILURE")
    if args.milestone in ("M5", "M6"):
        subprocess.run([sys.executable, "-m", "scripts.studies"], check=True)
    if args.milestone == "M6":
        for module in ("scripts.tree_report", "scripts.schematic"):
            subprocess.run([sys.executable, "-m", module], check=True)
    if args.milestone == "M6" and args.mode == "live":
        subprocess.run([sys.executable, "-m", "scripts.model_check"], check=True)
    print("Release blocked: M3-A, real EDA, validated device models.")
    sys.exit(2)
if args.milestone == "M3":
    if args.mode == "live":
        subprocess.run([sys.executable, "-m", "packages.adapters.lceda.m3"], check=True)
    sys.exit(subprocess.call([sys.executable, "-m", "scripts.m3_report", "--gate"]))
if args.milestone == "M2":
    subprocess.run([sys.executable, "-m", "scripts.m2_report"], check=True)
    sys.exit(0)
if args.mode == "live":
    from packages.adapters.lceda.probe import probe

    probe()
item = json.loads(Path("examples/catalog.json").read_text())
eda = json.loads((out / "eda-readback.json").read_text())
assert eda["ok"] and len(eda["value"]) == 1
assert (
    eda["value"][0]["name"] == item["part"]["mpn"] == "TPS54202DDCR"
    and item["part"]["lcscId"] == "C191884"
)
assert len(eda["value"][0]["pins"]) == 6
save(
    "catalog-probe.json",
    {
        "snapshot": item,
        "identityMatch": True,
        "live": "BLOCKED",
        "reason": "No authorized commerce MCP provider",
    },
)
if args.mode == "live":
    subprocess.run([sys.executable, "-m", "scripts.doctor", "--test"], check=True)
    print("Live EDA readback complete. Live catalog authorization not available.")
    sys.exit(2)
