# One step of any program

This is a separate contract for the new controls. It extends the
single-machine reference and comparison at the
[measured main revision](https://github.com/Tor1121/mimic/tree/21c88f7e7f1ed4f8cab09aa5172944507686d4cf/verif/formal/program).
The original tests are unchanged. C2 includes the output controls,
the MOV and forced-delay options and queued instruction issue.
D2 adds the choice of immediate issue.

## Scope

For each machine ID, choose **any** 16-bit program word at the current
PC. Also choose a host word and environment observations. The
[contract](contract.sv) predicts a clock of the machine from these
values and its architectural state. It has its own decoder. It cannot
read the machine's decode, branch decision, output value or next state.
There are two possible initial cases.

1. At reset the first edge must clear the program state, empty the
   output shift register and leave no held write live.
2. From any state satisfying the invariant, the edge must satisfy the
   contract and preserve the invariant. Both cases run in the same
   solver call. This is how a check using two solver frames applies
   after arbitrarily many instructions.

The [comparison](induction.sv) checks whether a word issues, stalls,
pops, pushes or sets or clears an IRQ. It checks the word, both
masks, all written bits, FIFO data when pushed, stall flags,
scratch registers, shift registers and counts, PC, divider, delay,
IRQ retry state, pending instruction, forced state and saved output.
An inactive instruction latch has no meaningful data. A saved output
matters when valid, even if the machine does not tick this clock.
A separate assertion keeps inactive extensions quiet. A saved write
is the raw 32-bit result and its map and direction, so a change of
the pin mapping on a later cycle is visible in the check.

The invariant limits both counts to 32, disallows a half symbol in
ordinary mode and checks the pending, forced, delay and waiting flags.
While retrying an IRQ, the suspended word must be the matching
instruction. Consecutive fetches at an unchanged PC read the same
word. A host can inject a word. It cannot simultaneously restart a
machine or inject a second word through the other path. Pin counts
and fractions must be legal and FIFO levels must fit the selected
join mode. The reset and preservation checks include these constraints.
The optional controls are otherwise independent.

Only the **ordinary** PIO instruction path is in this proof.
The line coder, CRC, Manchester receiver, watchdog and page commands
are disabled. Pin samples and FIFO inputs come from the environment.
This does not establish pad latency, contents of the store, resolution
between writers, electrical behaviour or the interpretation of a
reserved field on silicon. See also [fair service](../fair),
[compatibility](../../../docs/design3-compatibility.md) and
[physical probes](../pico).

## Reproduce

Start from the [staged trees](../README.md) with Yosys, yosys-smtbmc
and Bitwuzla on PATH. Use empty destinations. A full run checks four
machine IDs separately. The driver requires the second frame, checks
for satisfiable assumptions and records pre- and post-run hashes.

```sh
lab="$PWD/experiments/design3"
for v in c2 d2; do
    python3 -B "$lab/step/prove.py" "$work/$v" "$work/$v-step"
    python3 -B "$lab/step/controls.py" "$work/$v" "$work/$v-faults"
done
```

For one ID add `--machines 3` to the first command. Optionally restrict
the check to cleared option bits with `--legacy`. The
[negative controls](controls.py) use a separate copy in a scratch
directory. They start from reset. Each must pass unchanged and produce
a counterexample on precisely the same stimulus with one edit selected.
The nine common edits cover selection, transparency, directions,
mapping, data, replay, MOV and forced delays. Five more target immediate
issue, pending EXEC, IRQ retries, a paused delay and a stalled word.
These checks establish sensitivity to those mistakes. They do not
count as additional instructions proved.

## Evidence

[C2](c2.json) and [D2](d2.json) each passed 21 assertions on each
of the four IDs with the options free to change. C2 exposed all
nine applicable edits, D2 all 14. The
[reviewer](review.py) verifies the staged tree, machine parameters,
source hashes, assumption and assertion checks at both steps, the
unmodified and edited stimuli in order, and the actual selector in
each of the counterexamples. A legacy-only run cannot supply a
full receipt. For separate solver runs list the directories containing
sm0 through sm3 in any order, with no repetitions.

```sh
for v in c2 d2; do
    python3 -B "$lab/step/review.py" "$work/$v" "$work/$v-faults" "$work/$v-step" \
        > "$work/$v.json"
    cmp "$work/$v.json" "$lab/step/$v.json"
done
```
