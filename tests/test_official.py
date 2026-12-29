import pytest

from packages.simulation.official import DECK, verify


def test_unknown_model_blocked():
    with pytest.raises(ValueError, match="UNREVIEWED"):
        verify(b"")
    assert "Xbuck 0 sw vin fb en boot TPS54202_TRANS" in DECK
    assert "STEADY_STATE=0" in DECK
