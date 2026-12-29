from packages.simulation.compensate import optimize, transient_deck


def test_proposal():
    r = optimize()
    p = r["proposal"]
    assert p["minPM"] >= 50 and p["minGM"] >= 6 and p["eachPF"] == 3300 and p["bank"]["count"] == 6
    assert not r["productionReady"] and optimize(100)["proposal"] is None
    for s in (-1, 0, 1):
        deck = transient_deck(p, 9, s)
        assert "Rsn sw" in deck and "Cff v5 bfb" in deck
        assert str(p["bank"][("lowUF", "typicalUF", "highUF")[s + 1]]) + "u" in deck
