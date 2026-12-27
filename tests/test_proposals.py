import json

import pytest

from packages.planner.proposals import extract
from packages.planner.tree import DEFAULT

TEXT = "输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA"


def test_replay():
    obj = {"fields": DEFAULT, "architectures": ["parallel", "cascade"]}
    assert extract(TEXT, lambda _: json.dumps(obj)) == obj
    with pytest.raises(ValueError, match="SOURCE_MISMATCH"):
        extract(TEXT.replace("800", "900"), lambda _: json.dumps(obj))


@pytest.mark.parametrize(
    "answer", [None, "not-json", '{"exec":"shell"}', '{"fields":{},"architectures":[]}', '{"a":1,"a":2}']
)
def test_refuse(answer):
    with pytest.raises(ValueError):
        extract(TEXT, lambda _: answer)


def test_timeout():
    def timeout(_):
        raise TimeoutError

    with pytest.raises(ValueError, match="TIMEOUT"):
        extract(TEXT, timeout)
