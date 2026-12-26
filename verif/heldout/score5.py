"""Per-case comparisons after delivery. Inputs are JSON lines, not protocol code."""
from pool5 import messages


def same(actual, expected):
    """JSON value equality without treating booleans as numbers."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(same(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(same(a, e) for a, e in zip(actual, expected)))
    return actual == expected and isinstance(actual, bool) == isinstance(expected, bool)


def sent(stdout, number, field, value, intended):
    """All reports must be for this protocol and carry the intended fields."""
    if field in ("time", "protocol", "model") or not intended.get("model"):
        raise ValueError("need a model and a payload field")
    if field not in intended or not same(intended[field], value):
        raise ValueError("unseeded expectation")
    actual = messages(stdout)
    return bool(actual) and all(
        event.get("protocol") == number
        and all(k in event and same(event[k], v) for k, v in intended.items())
        for event in actual)


def received(readings, published):
    expected = messages(published)
    if not expected or any("model" not in event for event in expected):
        raise ValueError("missing published answer")
    return same(readings, expected)
