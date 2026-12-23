# Receiver follow-up

Freeze the labels and first scores at 18cffad. Run split.py against plan.tsv.
Within each origin, sort by protocol then SHA-256 then inventory ID and
alternate files starting with choose. Identical hashes stay with their first
assignment. Use only choose for developing and selecting new fixes. Count
gains as new full hardware files, with losses reported separately. Prioritize
the six requested families by recoverable hardware files on choose. Maintain
the same ordered-event comparison, rates, pin assignments and clock limits.

Before changing a receiver, commit a test that fails on the old implementation.
Keep the original interfaces available. Commit the proposed implementation
and selection before evaluating. Reject an entire change if a previous full
file loses full status on either half, including other origins. Require that
partial reads retain their ordered events or become full. Do not tune on
evaluation outcomes. Report attempted regressions even for rejected changes.
Carry files with no input or no reference through the denominator. Assign one
primary cause per hardware miss after evaluation, marking inferred causes
and distinguishing missing harness support from measured receiver failures.

This is a file split for new work. Earlier published attempts already used
both halves. Related devices, snippets and different exports can overlap.
It cannot estimate performance on unseen devices.
