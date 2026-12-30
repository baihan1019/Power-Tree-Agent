import pytest

from packages.simulation.ti_tree import deck, private_helpers


def test_namespaced_library():
    data = b".SUBCKT IC IN OUT\nX1 IN OUT BUFF\n.ENDS\n.subckt buff a b\n.ends buff\n"
    renamed = private_helpers(data, "ldo")
    assert renamed.startswith(b".SUBCKT IC IN OUT") and renamed.count(b"ldo_buff") == 3
    with pytest.raises(ValueError):
        private_helpers(data + b"**$ENCRYPTED_LIB", "ldo")


@pytest.mark.parametrize("topology,feed", [("parallel", "out"), ("cascade", "v33")])
def test_tree_profiles(topology, feed):
    rail = deck(topology, 2200)
    other = deck(topology, 2200, "supply")
    assert rail.split(".PRINT")[0] == other.split(".PRINT")[0]
    assert rail.count(".LIB ") == 4 and "Vinput " not in rail
    assert "X4 dvdt uvlo flt 0 0 ilm vin raw raw TPS259570_TRANS" in rail
    assert "TLV75533P_TRANS" in rail and "TPS54202_TRANS" in rail
    assert f"X3 {feed} fb2 sw2 {feed} 0 TPS61040_TRANS" in rail
    assert f"L2 {feed} lx2 22u" in rail and rail.count("out fb 2200p") == 2
    assert rail.count("14.21m") == 3
    for source in (rail, other):
        assert len(source.split(".PRINT TRAN ")[1].splitlines()[0].split()) == 4
    with pytest.raises(ValueError):
        deck("other")
