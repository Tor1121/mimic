# Organiser checks · 22 December 2026

Start with the [eight original heads](../ORGANISER.md), the
[registration and draw](../README.md), and the two result pages for
[infrared](../../../../docs/held-out-4.md#results) and
[wire protocols](../../../../docs/held-out-4b.md#results).
The [independent review](../REVIEW.md)
agrees with all eight verdicts. Complete chat records and exact start
times are unavailable, so the writers’ isolation cannot be certified.

## Inputs and provenance

- [Provenance log](provenance.txt) records the original commit parents,
  file lists, catalogue checks, reference hashes, judge binaries and
  PXX1 load. The first SHA is the organiser's checkout at verification.
  Each head was checked in its own detached worktree. Both registered
  verification commands passed. For every submission a Git comparison
  also confirmed the same complete src tree, the four hashed software
  files, Sim, recorder and replay top and loop as the verified checkout.
  This checks both contents and membership of the RTL group.
- [Seed ledger](seeds.tsv) lists the exact strings, SHA-256 digests,
  moduli, lower bounds and independent decimal reductions. Each string
  was hashed without a line break. Starting with zero, multiply the
  running remainder by 256, add the next digest byte and take the
  remainder again. After the last byte add the lower bound. No duplicates
  occur in the first three inputs of any task.
- The [four entries](protocols.txt) come from the pinned jar's list
  command. See its [raw input description](decode-help.txt) and
  [strict option](decode-options.txt). The test files contain the
  conversion and comparison used for each press. All captures start
  at a measured first mark and stop at the chip's own done signal.
  No expected field supplies a measured duration.
- The DSView adapter came from the registered build in the draw
  workspace, using the pinned checkout, default options, checked
  Debian GLib headers and CPython 3.12.14. Each run used a copy of the same executable
  and the same unmodified decoder directory. The pinned sender files
  served only as wire references for FSI and PXX1.

## Logs by delivery

| Name | Unchanged pytest with recorder | Per-test Verilog comparison | Missing judge | Archived judge inputs |
| --- | --- | --- | --- | --- |
| Epson | [test](epson/test.txt) | [replay](epson/replay.tsv) | [error](epson/no-judge.txt) | [12 flat lines](epson/captures.tar.gz) |
| Xiaomi | [test](xiaomi/test.txt) | [replay](xiaomi/replay.tsv) | [error](xiaomi/no-judge.txt) | [6 flat lines](xiaomi/captures.tar.gz) |
| XMP | [test](xmp/test.txt) | [replay](xmp/replay.tsv) | [error](xmp/no-judge.txt) | [12 flat and 12 grouped lines](xmp/captures.tar.gz) |
| Humax 4Phase | [default order](humax_4phase/test.txt) · [receiver first](humax_4phase/receiver-first.txt) | [default order](humax_4phase/replay.tsv) · [receiver first](humax_4phase/receiver-first.tsv) | [error](humax_4phase/no-judge.txt) | [12 flat lines](humax_4phase/captures.tar.gz) |
| iec | [test](iec/test.txt) | [replay](iec/replay.tsv) | [failure](iec/no-judge.txt) | [12 captures and raw output](iec/captures.tar.gz) |
| mipi_rffe | [test](mipi_rffe/test.txt) | [replay](mipi_rffe/replay.tsv) | [failure](mipi_rffe/no-judge.txt) | [6 captures, enables and raw output](mipi_rffe/captures.tar.gz) |
| fsi | [test](fsi/test.txt) | [replay](fsi/replay.tsv) | [failure](fsi/no-judge.txt) | [15 captures and raw output](fsi/captures.tar.gz) |
| pxx1 | [Reference stop](../../runs4b/pxx1/REPORT.md) | No test | No comparison | Load only, no samples |

Unpack each archive in its own empty directory. All DSView sample hashes
match the original reports. The binary manifests for [iec](iec/captures.sha256),
[mipi_rffe](mipi_rffe/captures.sha256) and [fsi](fsi/captures.sha256)
can be checked with `sha256sum -c` there. Each archived sample file was
also decoded again in a fresh process. The [iec](iec/reread.tsv),
[mipi_rffe](mipi_rffe/reread.tsv) and [fsi](fsi/reread.tsv) logs list
relative file, chip Hz, stdout SHA-256 and stderr SHA-256. Both streams
matched byte for byte. The single space in IEC's unmarked flag rows is
significant. Use the raw files in the archive when comparing bytes.

## Reproduction

Use the original delivery SHA or the archived run. Work from the root.
As in the linked registrations, use Java 21 with the checked IRP_JAR
for infrared, or set CAPTURE_DIR and DECODERS with the registered
build for DSView. Give each test file a fresh process so imports of
driver.py stay local. Set test_file to the path of one delivered test,
and scratch to a fresh absolute path outside the checkout. The runs used
PyPy 7.3.19 (Python 3.11.11), pytest 8.4.2, OpenJDK 21.0.13 and Verilator
5.049 devel (v5.048-166-ge965fb92d).

```sh
make -C verif/replay
export PYTHONPATH=sw:verif/replay PYTHONDONTWRITEBYTECODE=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export REPLAY_SIM="$PWD/verif/replay/obj_dir/Vreplay_top"
REPLAY_LOG="$scratch/replay.tsv" python3 -u -m pytest -p no:cacheprovider \
  -p recorder -v -s -rA --tb=short --basetemp="$scratch/traces" "$test_file"
```

The recorder runs the original model test and feeds the same clock
inputs to compiled Verilog. Its columns are node, simulated chip count,
clock count and comparison. A row with zero chips can reuse captures
made by another test's fixture. A matching replay establishes agreement
on pads, output enables and host reads. It cannot make a failed strict
decode pass.

For the missing-judge check, repeat the single comparison node named
in each log without the recorder. Point IRP_JAR at a nonexistent file
or CAPTURE_DIR at an empty directory with no capture4. Each run exited
1 with FileNotFoundError at the judge dependency. These probes test
whether the judge is required. Only a successfully invoked judge can
supply negative-control evidence.

A second 4B probe kept the working transport and supplied an empty
decoder directory. The adapter exited 1 in all three cases. See
[iec](iec/no-decoder.txt), [mipi_rffe](mipi_rffe/no-decoder.txt)
and [fsi](fsi/no-decoder.txt). The last two logs include the adapter's
saved error text. IEC stops before writing that stream to disk.

### Humax fixture lifetime

In default order the module-scoped fixture builds and runs two models
for each input and clock. The first test checks the pads, then
[the recorder](../../../replay/recorder.py) closes every simulation.
The next test still has both live Python hosts and reads their RX FIFOs.
That starts new Verilog simulations with no setup. Their first cycle
compares reset against the model's asserted DONE bit. The default log
keeps these differences, including the 3,360 readback clocks per pair.

To replay each model continuously, give pytest the same three functions
in this order, with the same options and fresh scratch paths.

```sh
REPLAY_LOG="$scratch/receiver-first.tsv" python3 -u -m pytest -p no:cacheprovider \
  -p recorder -v -s -rA --tb=short --basetemp="$scratch/receiver-first" \
  "$test_file::test_receiver" "$test_file::test_pads" "$test_file::test_judge"
```

The receiver now reads back before the first test ends. The other two
tests consume saved data and take no further model steps. No change to
the fixture, tests, host, recorder or chip is needed. The comparison is
against the same 18 test nodes. Count the continuous replay once.

### Standalone model runs

The model-only runs use the same test files, one process per delivery,
without `-p recorder`. The three 4B reruns used CPython 3.12.14. The
infrared reruns used the same PyPy environment as replay. Separate
scratch directories kept all runs independent.

| Round | Model-only pytest output |
| --- | --- |
| 4 | [Epson](epson/model.txt) · [Xiaomi](xiaomi/model.txt) · [XMP](xmp/model.txt) · [Humax 4Phase](humax_4phase/model.txt) |
| 4B | [iec](iec/model.txt) · [mipi_rffe](mipi_rffe/model.txt) · [fsi](fsi/model.txt) |

The 4B standalone artifacts matched the replay artifacts byte for byte,
including the data, enables where saved, annotations and stderr.

All six default-order Humax receiver nodes reported a clock-zero
difference. The [continuous run](humax_4phase/receiver-first.tsv)
matched on all 55,806,720 clocks across 12 chips. It had the same 12
passes and six strict comparison failures as the standalone run. All
12 Humax judge inputs were byte-identical across the three runs.

The [XMP comparison](../../runs4/xmp/test_xmp.py#L102-L129) retained
all flat misses. Independently removing the four delimiters and their
separating spaces restored the complete original flat file byte for
byte in all 12 cases. Every grouped original gave one named result
and every grouped control gave only a line feed. This check uses
the writer's delivered files and precedes the separate diagnostic.

The [combined replay record](../../../replay/heldout4-2026-12-22.tsv)
uses continuous traces only. Every nonzero chip count has a matching
Verilog run. For the later diagnostic, the mapping from the exact
archived flat files to the frequencies originally passed to the jar is
in [Epson](epson/frequency.tsv), [Xiaomi](xiaomi/frequency.tsv) and
[Humax](humax_4phase/frequency.tsv). Epson filenames end in 0 for the
original and 1 for the fault. In Humax directory names, the first digit
after the last hyphen is the seed index and the final zero is pytest's
directory suffix. XMP used 37,992 Hz throughout.

All archived infrared inputs matched the standalone model reruns
byte for byte as well. The [original console logs](transcripts.tar.gz)
retain all trailing whitespace. The text copies here omit trailing blanks.
Capture archives preserve the actual files supplied to each judge.
