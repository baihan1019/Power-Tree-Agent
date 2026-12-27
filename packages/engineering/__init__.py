import json
from hashlib import sha256
from pathlib import Path

from .buck import preview
from .types import CalculationResult as CalculationResult


def frozen(name, expected):
    data = json.loads(Path(__file__).with_name(name + ".json").read_bytes())
    if (
        sha256(
            json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        != expected
    ):
        raise ValueError("ENGINE_DATA_DRIFT: " + name)
    return data


def snapshots():
    profile, plan = (
        frozen("profile", "19fe52698de4cbe3381b879c56b74a701a076550193bafdb1b302bce6ceca028"),
        frozen("sweep", "b174f65744b72847076820435def63711e9c7a98c108df59eefa23a22e70c19e"),
    )

    frozen("template", profile["template"]["hash"])
    return profile, plan


def inspect_buck(design):
    return preview(design, *snapshots())
