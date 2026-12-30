# Practice version 2 timing correction

The 100 ns separation and 42 ns sampling rules are in INTERFACE.txt.
Lane uses 1400 ns for its damaged pulse. Ridge already met the input
separation requirement. Updated the late fault and out-of-bounds probes
for both, without moving any output deadline. Added the sampling model,
trial log and timing audit. The nested practice directories and archive
names remain unchanged for adapter compatibility.

# Practice package record

This is a separate training set. IDs 1 and 2 are local to this set. All names,
examples, operations and wire grammars here belong to the practice exercises.

The package retains the endpoint contract, scheduling order, seeded trial plan,
fault labels, capture shape, result comparison, batch numbering and tool names.
The registry has only two entries. Batches 2–4 and their logs are empty.

The practice engine defines a separate encoder and decoder for each exercise.
Practice Ridge adds a reverse reply. Its requester schedules the receipt and
its passive checker verifies it. The candidate still implements just one
endpoint. The supplemental checks exercise the additional receipt and
recovery paths. The example controller and subprocess transport are provided
outside the hidden directory. They need no edits to a scoring bundle.
