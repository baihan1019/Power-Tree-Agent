from decimal import Decimal
from zipfile import ZipFile

import pytest

from packages.simulation import chips, joint


def test_wrong_vendor_archive(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "work/ti"
    folder.mkdir(parents=True)
    with ZipFile(folder / "slim251a.zip", "w") as z:
        z.writestr("test.lib", "invalid")
    with pytest.raises(ValueError, match="MODEL_DRIFT"):
        chips.prepare(tmp_path)


def test_load_and_feed():
    for series, src in [(True, "v33"), (False, "v5")]:
        deck = joint._deck(joint.DEFAULT, series, Decimal(12), 39, "1")
        assert f"X3 {src} fb sw {src} 0 TPS61040_TRANS" in deck
        assert f"L2 {src} lx 10u" in deck and f"C9 {src} 0 4.7u" in deck
        assert deck.count("310u") == 3 and deck.count("610u") == 3


def test_reject_untrusted():
    with pytest.raises(ValueError):
        joint.study(joint.DEFAULT | {"minV": "9\\n.end"}, "parallel")
    with pytest.raises(ValueError):
        joint.study(joint.DEFAULT, "parallel", 499, "1")
    with pytest.raises(ValueError):
        joint.study(joint.DEFAULT | {"ldoMA": "500"}, "cascade")
