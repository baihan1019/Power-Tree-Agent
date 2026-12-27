"""No EDA mutation capability is issued by M1."""


def authorize(action: str) -> None:
    if action not in {
        "READ_SYMBOL",
        "READ_CATALOG_SNAPSHOT",
        "RC_BENCH",
        "CAPACITOR_BENCH",
        "AVERAGE_BENCH",
    }:
        raise PermissionError("OWNERSHIP_DENIED")
