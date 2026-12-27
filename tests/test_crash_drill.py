from scripts.crash_drill import drill


def test_disposable_writer_crash():
    evidence = drill()
    assert evidence["childExit"] == 71 and evidence["duplicateBlocked"]
    assert evidence["restart"] == "WRITE_UNKNOWN"
    assert evidence["reconciliation"] == "PARTIAL"
    assert evidence["newCopyVerified"] and evidence["partialPreserved"]
    assert not evidence["edaVerified"]
