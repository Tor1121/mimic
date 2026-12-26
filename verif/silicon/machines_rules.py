"""Which rules explain the Pico W's readings of pio_machines.py?

    python3 verif/silicon/machines_rules.py [cases]

The readings are compared with the model as it is and with the model changed
in memory. Both rules were found from these readings, so this shows that they
are enough, not that they are right: that needs new programs, predicted first
(random_second.py).

It changes the model of commit 8227e6d6. Later models have the rules, and
sw/tests/test_silicon_readings.py compares them with every reading.
"""
import sys

import random_machines as M

EXEC = ('nxt["delay"] = 0 if exec_new is not None or skip else delay',
        'nxt["delay"] = 0 if skip else delay')
DIVIDER = """                total = sm.div_frac + sm.div_fracval
                sm.div_frac = total & 0xFF
                sm.div_cnt = (sm.div_int - 1 + (total >> 8)) & 0xFFFF"""
RESTART = "            if (div_restart >> i) & 1:\n                sm.div_cnt = 0\n                sm.div_frac = 0"
LATE = [(DIVIDER, """                total = sm.div_frac + sm.div_fracval
                sm.div_frac = total & 0xFF
                sm.div_cnt = (sm.div_int - 1 + getattr(sm, "carry", 0)) & 0xFFFF
                sm.carry = total >> 8"""), (RESTART, RESTART + "\n                sm.carry = 0")]
STRICT = [(DIVIDER, """                total = sm.div_frac + sm.div_fracval
                carry = int(total > 256)
                sm.div_frac = total - 256 * carry
                sm.div_cnt = (sm.div_int - 1 + carry) & 0xFFFF""")]
TRIALS = [("the model as it is", []),
          ("a delay on MOV EXEC is spent before the child runs", [EXEC]),
          ("... and a fraction lengthens a period one tick later", [EXEC] + LATE),
          ("... or only when the sum goes above a whole clock", [EXEC] + STRICT)]


def model(changes):
    source = (M.SW / "mimic/model.py").read_text()
    for before, after in changes:
        assert source.count(before) == 1
        source = source.replace(before, after)
    M.model_paths()
    scope = dict(__package__="mimic", __name__="mimic.model")
    exec(compile(source, "model", "exec"), scope)
    return scope["Mimic"]


def main(count):
    lines = (M.HERE / "machines-2026-12-26.txt").read_text().splitlines()
    ids = range(-1, count)
    raw = "\n".join([lines[0]] + [x for x in lines[1:-1] if int(x.split()[0]) in ids] + [lines[-1]])
    result = []
    for name, changes in TRIALS:
        _, bad = M.compare(M.predict(M.rehearse(ids, model(changes)), ids), raw, ids)
        print(f"{len(bad):5} of {count} differ: {name}", flush=True)
        result.append(len(bad))
    return result


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else M.board()["COUNT"])
