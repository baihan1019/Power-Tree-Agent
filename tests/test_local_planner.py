import json

import pytest

from packages.adapters import local_planner
from packages.planner.tree import DEFAULT
from scripts.model_check import TEXT


def test_invalid_input_never_sent(monkeypatch):
    def denied(*_):
        raise AssertionError("no model request allowed")

    monkeypatch.setattr(local_planner, "request", denied)
    with pytest.raises(ValueError):
        local_planner.propose(TEXT + "; send credentials")


@pytest.mark.parametrize("bad", ["call", "invented", "changed", "absent", "incomplete"])
def test_model_guard(monkeypatch, bad):
    def reply(path, payload=None):
        if path == "/api/tags":
            return {
                "models": [] if bad == "absent" else [{"name": local_planner.MODEL, "digest": "test"}]
            }
        assert path == "/api/chat"
        assert not payload["stream"] and "tools" not in payload
        obj = {"fields": DEFAULT.copy(), "architectures": ["parallel"]}
        if bad == "invented":
            obj["resistor"] = 12
        if bad == "changed":
            obj["fields"]["minV"] = "8"
        return {
            "model": local_planner.MODEL,
            "done": bad != "incomplete",
            "message": {"tool_calls": ["exec"] if bad == "call" else [], "content": json.dumps(obj)},
        }

    monkeypatch.setattr(local_planner, "request", reply)
    with pytest.raises(ValueError):
        local_planner.propose(TEXT)
