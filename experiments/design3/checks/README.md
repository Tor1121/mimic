# Checking one staged circuit

The project workflows at the root still exercise the original chip.
The experiment [workflow](../../../.github/workflows/design3.yaml)
builds a separate copy. Each test starts from [the same index](../identity.json)
for its variant. [dossier.py](dossier.py) checks that index, derives
test names from the staged source and reads the logs, TSVs and simulator
XML. A green job name is insufficient evidence.

Unpack each successful digital artifact into a **new directory**.
For example, place the contents of `e1-package-checks.zip` under
`$results/e1-package/`, with `receipt.json` directly inside the directory.
Keep older failures elsewhere. Here is the complete set.

| Replace V by e1, c2 or d2 | Evidence checked |
| --- | --- |
| V-common | Ordinary software replay, including expected failures and actual Verilog clocks |
| V-device | Decoder tests, plus four repeated with two pinned decoders required |
| V-heldout | 733 test IDs, including the exact six expected failures, 916 models and 128,455,369 clocks |
| V-formal | 43 layout tests, 54 proofs or covers, three deliberate failures and 11 program tests with 11 negative controls |
| V-examples | 16,400 emulator cases, including the stopping reasons, and 70 assembler comparisons |
| V-latch, V-ff | Lockstep and pin tests with each kind of storage |
| V-package | Original package, candidate features, page tests and additional programs |
| V-links | Both link directions, retries, timer, reply, recovery and board image |
| V-interface | Host networking, transfer hazards, fault cases, package controls, two board frequencies and the memory model |

The [pinned downloads](evidence/archives.json) list only jobs that
have been read back successfully. Use the original ZIPs with the
archive names in that file and a `.zip` extension. The reader checks
length and digest before extraction. With `--fetch` it can retrieve a
missing ZIP by ID through the authenticated GitHub CLI during the
retention period. Leave that flag out for an offline run. To select
a subset, append exact folder names after the destination.

```sh
python3 -B checks/archives.py checks/evidence/archives.json "$results" --cache "$zips" --fetch
```

Replay totals are per check. Some programs run more than once.
The [emulator](../../../docs/design3-compatibility.md) stops at known
differences. Zero mismatches in compared steps does not cover the
unexecuted steps after a stop. The four decoder repeats and four
pin-plan proofs are in the E1 and D2 jobs. Earlier C2 jobs lacked these
checks. Run [supplement.sh](supplement.sh) once on that same C2
staging, with the replay executable built and the pinned decoder tools
and `MIMIC_DECODERS` on the environment used by the device tests.
Use `$results/c2-supplement` as the second argument.

From the experiment directory, with Python 3.11 or later and an
empty destination for the staging command,

```sh
python3 -B stage.py --variant e1 "$trial"
python3 -B checks/dossier.py "$results" e1 "$trial" --only device interface links examples heldout latch formal common ff
python3 -B checks/dossier.py "$results" e1 "$trial" > "$results/digital.json"
python3 -B -m pytest -q checks/check_*.py
```

The first read is useful while other jobs are running and reports
`complete: false`. [The final comparison](../decision) always reopens
all ten folders. A missing result or unexpected failure aborts it.
The [layout checks](../layout) separately test the routed netlists.
