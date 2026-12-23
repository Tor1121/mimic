# Checking one staged circuit

**E1 passed all ten digital suites.** The [verified results](evidence/e1.json)
come from the [same run](https://github.com/Tor1121/mimic/actions/runs/51158753845)
on source tree `7239f6f4`. All ten ZIPs were read again from their
original bytes and checked against that frozen circuit.

| Circuit | Source tree | Suites | Latch tests | Flip-flop tests | Package tests | Link tests |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [E1, lead](evidence/e1.json) | `7239f6f4` | 10/10 | 58 | 58 | 73 | 10 |
| [C2, fallback](evidence/c2.json) | `5aa1621c` | 10/10 | 57 | 57 | 73 | 10 |
| [D2, comparison](evidence/d2.json) | `3e76f183` | 10/10 | 58 | 58 | 73 | 10 |

The [last two interface jobs](https://github.com/Tor1121/mimic/actions/runs/51189364602)
completed the digital evidence for C2 and D2. The reader reopened
all 30 ZIPs and included the separate C2 supplement described below.
All three circuits reached the same replay totals. D2 still
disagrees with [measured instruction timing](../pico). No further
D2 placements are planned.

| E1 replay | Passed | Expected failures | Models replayed | Recorded clocks |
| --- | ---: | ---: | ---: | ---: |
| Common | 2,820 | 32 | 7,116 | 105,554,445 |
| Device | 123 | 0 | 123 | 3,860,031 |
| Held out | 727 | 6 | 916 | 128,455,369 |

The three replays cover 237,869,845 clocks. The common suite
excludes 43 deliberately changed models. The device and held-out
replays exclude none. Separately, both storage implementations
passed 58 pin tests each. The package passed 73 tests, including
two page checks. All ten link tests passed. The emulator checked
2,303,768 instructions, stopping 4,911 trials at a known difference.
The remaining stops were 10,942 limits, 264 deadlocks and 283
starved trials. No compared prefix diverged. These tests do not
establish physical timing or post-layout behavior.

## Read back the evidence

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
cmp "$results/digital.json" checks/evidence/e1.json
python3 -B -m pytest -q checks/check_*.py
```

To verify either other circuit, substitute its variant name for
`e1` in the staging, readback and comparison commands. Use a fresh
staging directory for each circuit.

The first read is useful while other jobs are running and reports
`complete: false`. [The final comparison](../decision) always reopens
all ten folders. A missing result or unexpected failure aborts it.
The [layout checks](../layout) separately test the routed netlists.
