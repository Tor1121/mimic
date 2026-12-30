"""Per-case comparisons. Invalid evidence raises and cannot reject a control."""
from decimal import Decimal
import json
from subprocess import CompletedProcess


def same(actual, expected):
    """Exact JSON equality, with decimal numbers compared by value."""
    if type(expected) is dict:
        return (type(actual) is dict and actual.keys() == expected.keys()
                and all(type(k) is str and same(actual[k], v) for k, v in expected.items()))
    if type(expected) is list:
        return (type(actual) is list and len(actual) == len(expected)
                and all(same(a, e) for a, e in zip(actual, expected)))
    numbers = (int, float, Decimal)
    if type(expected) in numbers and type(actual) in numbers:
        a, b = Decimal(str(actual)), Decimal(str(expected))
        return a.is_finite() and b.is_finite() and a == b
    return type(expected) in (str, bool, type(None)) and type(actual) is type(expected) and actual == expected


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def invalid(token):
    raise ValueError(f"invalid JSON number: {token}")


def reports(data):
    if type(data) is bytes:
        data = data.decode("utf-8")
    if type(data) is not str:
        raise ValueError("missing JSON stream")
    events = []
    for line in data.split("\n"):
        if line.strip(" \t\r"):
            event = json.loads(line, object_pairs_hook=unique, parse_float=Decimal,
                               parse_constant=invalid)
            if type(event) is not dict:
                raise ValueError("expected a JSON object")
            event.pop("time", None)
            events.append(event)
    return events


def check_answers(events):
    if type(events) is not list or not events:
        raise ValueError("missing expected messages")
    for event in events:
        if (type(event) is not dict or type(event.get("model")) is not str
                or not event["model"].strip() or len(event) < 2
                or "time" in event or "protocol" in event or not same(event, event)):
            raise ValueError("need model and payload without transport metadata")


def sent(result, number, field, value, intended):
    """Compare a completed judge process to all predeclared readings in order."""
    if not isinstance(result, CompletedProcess) or type(result.returncode) is not int:
        raise ValueError("missing judge result")
    result.check_returncode()
    check_answers(intended)
    if (type(number) is not int or number <= 0 or type(value) is not int
            or type(field) is not str or not field.strip() or field in ("time", "protocol", "model")
            or any(not same(e.get(field), value) for e in intended)):
        raise ValueError("invalid protocol or unseeded expectation")
    actual = reports(result.stdout)
    return (all(type(e.get("protocol")) is int for e in actual)
            and same(actual, [dict(e, protocol=number) for e in intended]))


def received(readings, published):
    expected = reports(published)
    check_answers(expected)
    if type(readings) is not list or any(type(e) is not dict or not same(e, e) for e in readings):
        raise ValueError("missing or malformed receiver result")
    return same(readings, expected)


def passes(cases, results):
    """One direction only. Bind all six comparisons to the three frozen case IDs."""
    if len(cases) != 3 or len(set(cases)) != 3 or type(results) is not dict:
        raise ValueError("need three distinct cases and a result map")
    if any(type(k) not in (int, str) or not k for k in [*cases, *results]):
        raise ValueError("invalid case ID")
    return (results.keys() == set(cases)
            and all(type(results[k]) is tuple and len(results[k]) == 2
                    and results[k][0] is True and results[k][1] is False for k in cases))


def check_capture(sim, *, levels=None, setup=0, drain=0):
    """Check a complete Sim trace before accepting either comparison."""
    n = len(sim.inp)
    if not n or not all(len(trace) == n for trace in (sim.out, sim.oe, sim.pc)):
        raise ValueError("missing or uneven traces")
    if levels is None:
        if any(sim.inp):
            raise ValueError("external input during send")
        return
    if (type(setup) is not int or type(drain) is not int or min(setup, drain) < 0
            or not levels or n != setup + len(levels) + drain
            or any(mask & 1 for mask in sim.oe)
            or any(sim.inp[i] for i in range(setup))
            or any(sim.inp[i] for i in range(n-drain, n))
            or any(x not in (0, 1) or sim.inp[i] != x for i, x in enumerate(levels, setup))):
        raise ValueError("invalid receive capture")
