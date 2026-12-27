"""Untrusted proposal boundary. No filesystem, credentials, network or execution."""

import json

from .tree import parse


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("DUPLICATE")
        obj[k] = v
    return obj


def extract(source, provider):
    if not isinstance(source, str) or len(source) > 256:
        raise ValueError("SIZE")
    try:
        response = provider(source)
    except TimeoutError as e:
        raise ValueError("TIMEOUT") from e
    if response is None:
        raise ValueError("REFUSED")
    if not isinstance(response, str) or len(response) > 4096:
        raise ValueError("SIZE")
    try:
        obj = json.loads(response, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError) as e:
        raise ValueError("NON_JSON") from e
    if not isinstance(obj, dict) or set(obj) != {"fields", "architectures"}:
        raise ValueError("UNAUTHORIZED_FIELD")
    options = obj["architectures"]
    if (
        not isinstance(options, list)
        or not 1 <= len(options) <= 3
        or any(o not in ("parallel", "cascade") for o in options)
        or len(set(options)) != len(options)
    ):
        raise ValueError("ARCHITECTURE")
    if obj["fields"] != parse(source):
        raise ValueError("SOURCE_MISMATCH")
    return obj
