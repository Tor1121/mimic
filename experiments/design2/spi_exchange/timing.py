"""Check the stated timing and show where a tighter requirement breaks."""
from formal.sweep import Late, run


def report():
    complete = run(half=8, lead=3, first=12)
    limit = run(half=7, lead=2, first=12)
    missed = []
    for half, lead in [(8, 4), (7, 3), (6, 2)]:
        try:
            run(half=half, lead=lead, first=12)
        except Late as exc:
            index, previous = exc.args
            missed.append(dict(half=half, lead=lead, rises=index, pc=previous.pc))
        else:
            raise AssertionError("A shorter half period passed")
    return dict(complete=complete, limit=limit, missed=missed)


if __name__ == "__main__":
    import json

    print(json.dumps(report(), indent=2))
