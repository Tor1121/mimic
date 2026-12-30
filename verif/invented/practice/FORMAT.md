# Practice kit for a wire-level simulator

Use Python 3.10 or newer, standard library only. The commands below start in the
folder containing this file. Do not use `-O` or `-OO`. The self-tests use assertions.
The examples were run with Python 3.12. Use the same Python minor version when
comparing pseudorandom streams and event counts.

## 1. Reproduce four outcomes

After extracting practice.zip into an empty folder, run each command separately.
Two failures are deliberate. Lines starting with PASS return status 0. Lines
starting with FAIL return status 1.

```sh
python3 -B drive.py hidden-v2 1 701 -- python3 -B peer.py hidden-v2 1
python3 -B drive.py hidden-v2 1 701 -- python3 -B peer.py hidden-v2 1 bad_check
python3 -B drive.py hidden-v2 2 702 -- python3 -B peer.py hidden-v2 2
python3 -B drive.py hidden-v2 2 702 -- python3 -B peer.py silent
```

Expected output in order

```text
PASS 1 701 vary 40 requests, 8576 events
FAIL 1 701 vary request 1, answer mismatch
PASS 2 702 vary 40 requests, 2595 events
FAIL 2 702 vary request 1, missing answer
```

Run the packaged checks from the hidden directory. A successful self-test
returns 0. An assertion, exception or nonzero exit means the run needs review.

```sh
cd hidden-v2
python3 -B examples.py ../sheets-v2
python3 -B stress.py
python3 -B timing_audit.py
python3 -B sampled.py
python3 -B verify.py
cd ..
```

The last check prints 44 result lines. To compare a new log with batch1.log,
redirect the output to a separate file. Do not overwrite the supplied log.

## 2. Files and boundaries

| Path | Contents or use |
|---|---|
| FORMAT.md | This guide, including the outside process transport. |
| drive.py | A trusted controller that imports the selected hidden package, starts the peer, drives time, checks the capture and sets the exit status. |
| peer.py | A demonstration child process, with either a practice device or silence. Replace it with the simulator. |
| sheets-v2/INTERFACE.txt | The common callback contract. |
| sheets-v2/01_Practice_Lane.txt and 02_Practice_Ridge.txt | Standalone practice specifications. A form feed separates pages. Use at least 84 monospaced columns and 58 lines per page. |
| hidden-v2/README.txt | Short instructions and a Python example. |
| hidden-v2/changes.md | Practice package scope and differences. |
| hidden-v2/levels.py | Parallel lists `names` and `levels`. The index is ID minus one. |
| hidden-v2/batch1.py through batch4.py | Importing a batch registers its entries in `engine.specs`. Ten IDs fit each batch. The practice set uses only 1 and 2, so the last three modules register nothing. |
| hidden-v2/engine.py | Practice configurations, byte and state operations, wire encoders, decoders, closure tests and conversion from runs to edges. |
| hidden-v2/link.py | Trial generator, system clock, pin resolution, requester, reference and faulty devices, passive checker and `Failure`. |
| hidden-v2/examples.py | Reads the supplied sheets, checks page sizes, reconstructs the printed capture, checks it and replays events to the minimum-time reference. |
| hidden-v2/stress.py | Exercises both directions across lengths and byte values, invalid limits, opposite endpoint clocks, bad captures, silence, and applicable recovery and receipt cases. Optional positional batch numbers select batches. |
| hidden-v2/timing_audit.py | Checks timing separation including idle and deliberately malformed inputs. |
| hidden-v2/sampled.py | 48 MHz sampled endpoint and clock-phase trials. Run with no arguments for varied timing, or with the mode names vary min max. |
| hidden-v2/sampled.log | ID, seed, phase in ns, mode and outcome, followed by the number passing all schedules. The supplied log includes all three modes. |
| hidden-v2/verify.py | Runs the reference and five faults per schedule. With no argument it runs all batches. A single positional number selects a batch, not a seed. |
| hidden-v2/batch1.log through batch4.log | Output records from verify.py. A batch with no entries has a zero-byte log. |
| bundles/sheets-v2.zip and bundles/hidden-v2.zip | Byte-for-byte member copies of the two expanded practice directories. File names inside each ZIP are at its root. Keep these practice copies separate from scoring archives that have the same names. |

No other source files, packages, services, or environment variables are needed.
The expanded directories and nested ZIPs are alternative ways to use the same
practice files. Run the sheet and batch tools from the expanded directories.
For the driver you may point BUNDLE at either a hidden directory or its ZIP.

### Reading a sheet

The two-digit prefix is the local numeric ID. The first line gives ID, name,
level, section and page count. Use the rules for pin order, idle, start and end,
timing, group order, checks, state and recovery. Ordinary numbers are decimal.
The worked payload and coded byte lists are hexadecimal in transmission order
at their respective stages of packing. A payload is a list of unsigned integers
0 through 255. Coded bytes include framing information and check bytes as
specified on the sheet. Operations use Python 3 integer semantics. A state
marked None means no persistent state. An example's `time/pins` entry is an
absolute time and the **entire** set of physical pins held low until the next
entry. A dash means none. The time range identifies the first edge and final
release. A delay is measured from the preceding frame's end. These entries
are converted to changes by taking the symmetric difference of adjacent sets.

## 3. Connect an outside simulation

The trusted controller can load a hidden ZIP directly with Python's ZIP importer.
It needs no write access to that ZIP. Use one fresh process per bundle, ID and
trial to avoid stale module registrations. The driver accepts

```text
python3 -B drive.py BUNDLE ID SEED [--mode vary|min|max] [--trace FILE] -- COMMAND ARG...
```

BUNDLE is a path. ID is a positive, one-based decimal integer. SEED is a
signed decimal integer. MODE defaults to vary. FILE is an optional new capture
path. Everything after the literal double hyphen is the peer command, without
shell interpretation. Pick a fresh path since the capture option replaces an
existing file. An example using ZIP imports and a separate trace is

```sh
python3 -B drive.py bundles/hidden-v2.zip 2 -17 --mode max --trace sample.json -- python3 -B peer.py bundles/hidden-v2.zip 2
```

For a real comparison only the trusted controller receives the bundle, ID and
seed. Replace the command after `--` with the simulator executable and its own
configuration. The demonstration peer loads a reference directly and uses a
fixed independent timing seed of 91. Its positional arguments are bundle, ID
and optional fault label, or the single argument `silent`. Do not give that
reference configuration to a candidate. The subprocess example separates
messages, not filesystem permissions. For blind testing run the simulation
with no access to the hidden directory, archives, parent command line, logs
or controller memory. Use a separate account, sandbox or machine as appropriate.
Only pass it the wire callbacks. Keep grading output on the trusted side.

### Child process transport

The controller writes one UTF-8 JSON array per line to the child's standard
input, flushes, and waits for exactly one JSON array followed by a newline on
standard output. Use standard error for diagnostics. Flush each reply. End
cleanly with exit code 0 when input closes. Use a supervisor timeout for peers
that can hang. The simulated event limit does not interrupt a blocked pipe.

| Array | Position | Type and meaning |
|---|---:|---|
| Controller to peer | 0 | `now_ns`, absolute nonnegative integer time from power-up. |
| | 1 | `changes`, object containing only physical pins that changed level and their new integer 0 or 1 levels. |
| | 2 | `wake`, Boolean true for a due timer, false for a resolved change. |
| Peer to controller | 0 | `drive`, object containing updated output commands. A value 0 sinks a pin and JSON null releases it. Omission preserves the old command. |
| | 1 | `next_ns`, absolute integer strictly later than now, or null to disarm. Each reply replaces the old alarm. |

For example, a peer that wants to drive a pulse could exchange these independent
request and response lines. They demonstrate the callback order only.

```text
in   [0,{},true]
out  [{},1000]
in   [1000,{},true]
out  [{"A":0},1600]
in   [1000,{"A":0},false]
out  [{},1600]
in   [1600,{},true]
out  [{"A":null},null]
in   [1600,{"A":1},false]
out  [{},null]
```

The labels in and out are explanatory. Only the arrays go on the pipe.
There is no setup record, driver identity, periodic tick, or separate finish
message. At power-up all pins are released and read high. Pin keys are capital
letters A through D as applicable. JSON null maps to Python None. Never use a
floating point clock or send a Boolean for an integer field.

### Sampling and exact output limits

Tests use either legal widths or deliberate errors at least 100 ns outside
the limit and at least 100 ns away from every other range meaningful there.
A device may ignore or accept a duration less than 100 ns outside a limit.
Ranges that must be distinguished by time, including idle, have at least
100 ns of separation. A sampling device may observe each change up to 42 ns
late. Keep the actual wire timestamps in the capture. The checker uses the
exact output timing rules, including start deadlines. The scheduling API
has no sampling adjustment.

The optional Sampled(a, phase) peer uses integer clock edges at
floor(phase + cycle * 125/6) ns. It samples on the first edge at or after
a change and adds 42 ns to each side of its input windows. It retains one
consistent calibration per frame. Output uses exact clock edges. The test
uses seeds 0 to 4 at phases 0, 7 and 14 ns, with 40 requests per trial.
The constructor takes the configuration and the phase in ns. The class
records accepted request payloads and any accepted receipts. The sampled
peer is a test implementation, not part of the outside API.

### Clock and open-drain resolution

1. Call each side once at time 0 with an empty update and wake true. Retain its
   current output commands and one pending alarm. Pick the earliest armed time.
2. At that time call all due sides with wake true and an empty change map. Apply
   all drives atomically. A simultaneous external input change participates in
   this same resolution when using a separate simulator clock.
3. Resolve each pin from the two retained commands according to the table below.
   Deliver one map of all resolved changes to **both** endpoints at the same
   time, including the sender, with wake false. No level change means no such
   callback. A notification must return an empty drive map. To retain an earlier
   future alarm, return its time again. A same-time wake followed by a change
   callback never advances physical time twice.
4. Repeat until both timers are disarmed. A simulated peer waiting for input
   returns null. The supplied scheduler defaults to 1,000,000 iterations.
   Endless internal clock wakes will hit this limit. The final observation
   extends at least one entire required idle interval after the last edge.

| Requester command | Device command | Resolved input | Cause |
|---|---|---:|---|
| null | null | 1 | Both released, pull-up supplies high. |
| 0 | null | 0 | Requester sinks. |
| null | 0 | 0 | Device sinks. |
| 0 | 0 | 0 | Both sink. Releasing one alone keeps it low. |

The supplies are 3.3 V with ideal digital pull-ups. Driving a 1 is illegal.
A 1 in a **change** map is a resolved high. A released pin can still read low.
Simultaneous sinking is physically representable. The receiver must release
during the peer's turn. A passive capture cannot detect a masked sink or
identify who caused an edge. A stuck low prevents a clean finish.

For a cycle-based simulator, keep separate input levels and output enables.
A low output with enable asserted maps to 0, a disabled output to null.
Advance internal cycles up to the requested time, preserving simultaneous
events. On a notification update all input pins together, including feedback
on driven pins. On a wake return commands due now. Schedule the earliest
future output or timer that could affect the interface. If needed, request
a wake for the next simulation step. Never skip an intervening output change,
round a deadline to the next callback, or respond with new drive commands
during a notification. A new input may require recomputing the pending wake.
If simulating beyond the default budget, use the Python API's explicit
`limit` argument or coalesce provably unobservable internal steps. Ensure
the peer can quiesce after traffic or use an externally bounded capture and
pass its actual end time to the checker.

## 4. Python entry points

These imports are the common integration boundary. Supply an absolute path to
a trusted hidden ZIP or its extracted root. Run once per fresh interpreter.
The host supplies the device object. Its only required method is
`step(now_ns, changes, wake) -> (drive, next_ns)`, called positionally.

```python
def trial(path, number, seed, endpoint, mode='vary'):
    import sys, importlib
    sys.path.insert(0, str(path))
    from engine import specs
    from link import Requester, run, check, Failure
    importlib.import_module('batch%d' % ((number-1)//10+1))
    a = specs[number]
    source = Requester(a, seed, mode)
    trace, end = run(a, source, endpoint)
    actual = check(a, trace, end)
    expected = [y for kind, x, y in source.cases]
    if len(expected) != 40 or expected.count(None) != 12 or actual != expected:
        raise Failure('case results differ')
    return trace, end
```

A successful return means pass. Handle `link.Failure` as fail. Other errors
need investigation. The supplied drive.py uses this pattern and a child
endpoint. It imports only the selected batch. The built-in verification
command has fixed schedules. Use `Requester(a, seed, mode)` or drive.py for
an outside seed. There is no need to edit verify.py or inject a seed into
the candidate.

- `specs` maps the numeric ID to a protocol configuration. `a.id`, `a.name`,
  `a.level`, `a.hard`, `a.wires` and `a.quiet` are the numeric ID, display name,
  level string, hard flag, physical pin string and idle threshold in ns.
  Only the trusted host uses this object. A simulator never needs to decode it.
- `Requester(a, seed, mode='vary')` starts at power-up. `cases` is the ordered list
  of triples explained below. `index` counts requests started. `next` is the next
  alarm or None. `pick` chooses a value from inclusive bounds.
- `Device(a, seed=0, mode='vary', fault=None)` is the reference or a named faulty
  device. `state` is persistent operation state. `fault` is the selected fault.
  `last` is the last observed edge time, `spans` the buffered request runs,
  `done` the reception lock after a closing pulse, and `pick` its timing chooser.
- Both sources store `spec` (configuration), `bus` (resolved low mask),
  `drive` (local low mask) and `queue` (scheduled absolute time and full low mask
  pairs in reverse order, earliest last). These are private scheduler state.
- `run(a, requester, device, limit=1000000)` returns `(trace, end)`. `trace` is a
  list of `(now_ns, changes)` pairs. Times strictly increase. There is exactly one
  entry per nonempty resolved update. `end` is the integer observation horizon.
  The optional JSON capture has keys `trace` (pairs represented by two-element
  arrays) and `end_ns` (the horizon). No alarms or identities appear in it.
- `check(a, trace, end, count=40)` returns an ordered list of answer byte lists
  or None for silence, or raises `Failure`. For a single fresh exchange use
  `count=1`. For a stateful series supply the whole capture from power-up.
  The checker never receives the seed, intended messages or endpoint state.

### Practice engine fields

`Lane` and `Ridge` implement the internal Protocol helpers. `lead` and `seal`
are direction-indexed masks. `headers` gives inclusive leader durations and
`closing` the closing interval. `unknown` selects a deliberately undefined
duration. `illegal` is a deliberately invalid data width. `turn` is the base
answer interval. `window(x)` gives the actual interval. Directions 0 and 1
mean request and answer. The practice exercise with a receipt adds direction
2, `reverse` for its delay bounds and `marker` for erasure. None of these
internal timing constants should be hardcoded in a simulation adapter.

`initial()` returns fresh state. `apply(s,x)` gives answer and new state.
`receipt(y)` computes a practice receipt where applicable. `pack(x,d,bad)`
returns coded bytes. `unit` derives a timing unit, with 1 as the unused
placeholder for absolute timings. `runs` builds the frame interior.
`frame(x,d,pick,kind)` returns full `(physical_low_mask,duration_ns)` runs
without a trailing idle. `edges(start,spans)` yields absolute time and low
mask and appends a release. The physical mask uses bit zero for A, then B,
C and D. Each set bit sinks one pin. A sheet's logical order may differ from
the physical mask. Always connect by pin name. `read_header` recognizes the
leader and returns a unit, `terminal` recognizes candidate closure and
`decode` returns a payload or None. `unpack_runs` checks the interior.
`route_answer` converts a return pin order in either direction (identity here).
`relabel` lets the faulty endpoint accept an unknown request. Internal helpers
and codecs can differ across bundles. There is no stable configuration
serialization beyond the Python adapter and wire capture described above.

The practice requester's `finish` is its last local release time and
`sending_receipt` flags the extra transmission. The device's `receipt_due`
is its answer release time and `receipts` records accepted receipt payloads.
An optional `inbox` on either side tracks a return turn. Its `a,d,at,window,
expected` are the configuration, direction, preceding end time, allowed delay
and predicted payload. `start,last,spans,closed` are first edge, last edge,
received runs and the closure flag. The external endpoint contract is the
same regardless of the number of turns.

## 5. How the seed chooses a trial

A trial has 40 requests with fresh power-up state at the start. Keep state
between requests. Each `source.cases` entry is `(kind, x, y)`.

| Field | Meaning |
|---|---|
| `kind` | `ok` for valid traffic, `repair` for a successful recovery, or a negative case label below. |
| `x` | Original list of 1 to 32 integer bytes before encoding or intentional damage. |
| `y` | Expected answer list after applying the operation, or None for required silence. It excludes check bytes and any practice receipt. |

Use the generator shipped with the selected bundle as the authority.
Here is the exact trial selection order, with zero-based positions. All
random draws below use a single `r = random.Random(seed)` unless stated otherwise.

1. Set all 40 kinds to ok. Protect positions 0, 1, 3, 5, 6, 8, 9, 12, 16, 24,
   28, 32, 35, 39. Call `r.sample(sorted(unprotected), 12)` once. In the
   returned order assign the labels `check, unknown, short, timing` repeated
   three times. With recovery enabled, change the fourth label in that list
   to `restart` and set positions 1, 8, 16, 24, 32 and 39 to `repair`.
2. For each position in order draw `r.randint(1,7)` even if the length will
   be replaced. At positions 0, 1, 3, 5, 6, 9, 12, 28, 35, 39 use lengths
   1, 2, 32, 3, 4, 8, 16, 1, 1, 5 respectively.
3. Draw `r.randrange(256)` once per byte of the resulting length, including
   bytes later overwritten. Replace position 0 with [53], position 5 with
   [0,255,0], position 9 with [85,170] repeated four times. Set the first
   byte at positions 12, 28 and 35 to 53.
4. Apply the operation once for each ok or repair in order. Each negative
   position leaves state untouched and expects silence. There are 28
   expected answers and 12 silences.

Timing draws are independent of payload draws. Mode `vary` uses inclusive
`randint` from `random.Random(seed ^ 12389)` for the requester. The reference
uses its own seed XOR 827737. XOR here is Python's integer `^`. In `min`
and `max`, each legal choice takes the corresponding endpoint. Deliberate
damage remains outside the legal rule being tested. The requester starts
on the earliest permitted idle boundary. Let the imported functions perform
the timing draws, including those for subsequently truncated runs. Changing
the driver's mode controls the requester. It does not force a timing choice
inside an outside simulation. Built-in verification sets both sides' modes.

## 6. What passes

**One outside trial passes** only when the scheduler completes, the checker
accepts the full capture, and all 40 returned results exactly equal the
source expectations, including order, lengths, bytes and the 12 silences.
Valid alternative timing is accepted. Matching the reference event count or
a byte-for-byte capture file is unnecessary.

The observer checks strictly increasing integer times within the observation
horizon, known pins, actual changes to binary levels, at least 250 ns between
edges of each pin, initial quiet, final released levels and final quiet. It
groups exchanges at idle intervals at least as long as the selected quiet
threshold, with equality starting a new group. It expects exactly `count`
groups. It locates the first request closure, reconstructs the request,
and checks any following activity. It also guards against a second answer
leader in a damaged request that has no separately identified reply. It
uses its own predicted state and accepts a substitution that forms a valid
request as observed. It does not know what the original sender intended.

A valid observed request must have one correctly timed and coded answer
equal to the computed value. The checker tests the complete return including
direction, pin mapping, widths, ordering and integrity. It rejects extra or
missing activity, including a wrong or missing required practice receipt.
A recognized invalid request must receive silence. Incomplete traffic is
discarded at idle timeout. A required reply never becomes optional because
the peer was silent. A bad answer never rolls back a valid request.

The observer assumes a trusted requester and the supported stimulus family.
A level-only recording cannot distinguish every possible change to a
request from interference, or tell that an extra driver held an already
low line. The host compares against the independent source expectations
after capture. An empty response list, an exception or truncated observation
is not proof of a pass.

### Negative requests and device faults

| Request kind | Injection | Expected result |
|---|---|---|
| check | Corrupt the check before sending a complete coded frame. | Silence |
| unknown | Send a leader outside the defined request types. | Silence |
| short | Release a partial request without a complete ending. | Silence |
| timing | Move one data duration outside its legal interval. | Silence |
| restart | Attempt a recovery without its required preceding context. | Silence |
| repair | Introduce recoverable damage and perform the legal recovery. | One correct answer |

Each named fault selects a separate device implementation mode. In a trusted
self-test pass it to `Device(a, seed, mode, fault)`. It must generate a trace
that the passive checker rejects. These labels are never passed to a real
candidate.

| Fault in log order | What to expect |
|---|---|
| wrong_value | Flip the low bit of the first answer byte and recompute the check. Payload comparison must catch it. |
| late | Begin 100 ns after the latest permitted start. |
| bad_check | Send the correct payload with an altered check. |
| accept_unknown | Respond to an undefined request type. |
| cut_answer | Stop before the complete frame ending. |

The separate silent peer tests a wholly missing reply. The practice stress
suite also checks rejection of damaged or missing receipts. A checker failure
message identifies the first error observed. It need not uniquely identify
the fault. The generator's indexes are zero-based. Human-facing request
numbers in failure messages start at one.

### Results, tools and log fields

- The driver prints `PASS ID SEED MODE N requests, E events` on success.
  N is the number of results and E counts timestamps with changed levels,
  including simultaneous changes only once. It prints `FAIL ID SEED MODE
  reason` for a grading failure. Exit status 2 means invocation, transport
  or other harness error. Do not score a harness error as a passing run.
- `verify.test((number, mode, seed))` returns five fields. Each log line is
  printed as ID, mode, signed seed, reference event count, then a Python
  list of five rejection strings in the table order above. Split on
  whitespace at most four times, then use `ast.literal_eval` on field five.
  An empty log is expected only for an empty practice batch.
- The default suite uses seeds 0 through 19 in vary mode, -1 in min mode
  and 1267650600228229401496703205377 in max mode. Each schedule must pass
  the reference trial and reject all five faults. A fault that crashes the
  scheduler does not qualify as a successful observer rejection.
- The examples tool reports ID, name and printed event count. Stress reports
  ID, name and PASS. A full practice check needs both IDs in both reports,
  44 completed verification rows, 44 passing reference trials and 220
  rejections. These are tests of the package. Grade a candidate with its
  own requested schedules using the outside trial rule above.

## 7. Hand-off to a scoring installation

Keep the adapter independent of the practice ID count, names, directions,
checks, timing bands, frame delimiters and state rules. It only needs
`step` and the common launch contract. Pin order, message length, recovery,
variable clock, timing offsets, pin reassignment and return validation
belong to the selected bundle and the device under test. Keep alarms in
integer ns. Never assume a fixed number of edges, a periodic input clock,
one wire per event, or an immediate end after the first reply. The same
driver can import a compatible sealed package in place, choose the batch
from its numeric ID and set the seed without modifying any package member.
