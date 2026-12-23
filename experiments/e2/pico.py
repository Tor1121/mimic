# SPDX-License-Identifier: Apache-2.0
"""Run E1 stimulus on the E2 model and compiled RTL, including D3Y."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PICO = HERE.parent / "design3/pico"
DATA = PICO / "measured"
sys.path.insert(0, str(DATA))
import combined
import matrix


def main(e1, e2, work):
    if not __debug__:
        raise RuntimeError("Assertions required")
    work.mkdir()
    spec = json.loads((HERE / "identity.json").read_bytes())
    old = json.loads((HERE.parent / "design3/identity.json").read_bytes())["variants"]["e1"]
    for root, tree in ((e1, old["tree"]), (e2, spec["layers"][0][2])):
        subprocess.run(["git", "diff", "--exit-code", tree, "--", "src", "sw/mimic", "verif/replay"],
                       check=True, cwd=root)
    replay = e2 / "verif/replay"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider",
               PYTHONPATH=os.pathsep.join(map(str, (e1 / "sw", replay, PICO))),
               D3_E2=str(e2), PICO_CHIP="E1", REPLAY_SIM=str(replay / "obj_dir/Vreplay_top"),
               NEW_TRACE=str(work / "trace"), REPLAY_LOG=str(work / "test.tsv"))
    subprocess.run([sys.executable, "-B", "-m", "pytest", "--noconftest", "--rootdir", DATA,
                    "-q", "-s", "-x", "-p", "recorder", "-p", "e2_check",
                    DATA / "replay_pico.py", DATA / "replay_older.py", DATA / "replay_d3y.py"],
                   check=True, env=env, cwd=work)
    ledger = (DATA / "all.tsv").read_text()
    recent = {c: {k: v for k, v in rows.items() if k[0] == "D3Y"}
              for c, rows in matrix.rows_from_table(ledger).items()}
    assert combined.ledger(recent)[0] == ledger
    expected = matrix.rows_from_table(ledger)["E1"]
    assert matrix.load_trace(work / "trace", "E1") == expected
    logs = [line.split("\t", 1)[1] for name in ("native.tsv", "d3y-native.tsv")
            for line in (DATA / name).read_text().splitlines() if line.startswith("E1\t")]
    assert sorted((work / "test.tsv").read_text().splitlines()) == sorted(logs)
    chips, clocks = json.loads((work / "models.json").read_bytes())
    assert [len(logs), chips, clocks, len(expected)] == [319, 353, 163603, 1036]
    rows = combined.E.archive() + combined.observations()
    differences = [f"{r.group}/{r.key}" for r in rows
                   if not combined.E.same(r.group, expected[r.group, r.key], r.observed)]
    result = dict(src=spec["src"], tests=len(logs), chips=chips, clocks=clocks,
                  observations=len(expected), ledger_sha256=sha256(ledger.encode()).hexdigest(),
                  board_differences=differences)
    (work / "pico.json").write_text(json.dumps(result, indent=2) + "\n")
    print(len(expected), "E1 values matched,", len(differences), "board differences")


if __name__ == "__main__":
    main(*(Path(p).resolve() for p in sys.argv[1:]))
