import pytest

from packages.guardrails.policy import authorize


@pytest.mark.parametrize("action", ["WRITE", "DELETE", "CHANGE_MODE", "INVOKE"])
def test_gate(action):
    with pytest.raises(PermissionError):
        authorize(action)
