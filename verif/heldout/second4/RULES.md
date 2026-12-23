# Second attempts, not blind

Fixed before decoding these attempts. Use the same rules for every seed,
clock and mutation. The registered 4 of 8 stays frozen.

The pinned CLI's `decode --describe` documents bracketed raw sequences.
`list --normalform Epson Xiaomi 'Humax 4Phase'` gives their roles in
intro, repeat, ending order. Use `[]` for an empty introduction. Strict
matching has one slot for a repeat. For two identical repeats require
exact equality, save the complete flat capture and judge **each** repeat
in that slot, paired with the same measured ending if present. Require both
results. This represents every interval without choosing a preferred copy.

* Epson has a leader, 13 dibits (26 bits), and a trailer, all mark/space
  pairs. Cut every 30 durations. Require three groups. Present
  `[] [hold] [release]` for each hold.
* Xiaomi has a leader, ten dibits (20 bits) and a trailer with the
  residual space to 30 ms. Cut every 24 durations. Require two groups.
  Present `[] [frame]` for each.
* Humax 4Phase has a first iteration setting T for subsequent iterations.
  Cut on the space ending at 95 ms elapsed, require 190 ms total and
  present `[first] [second]`. Adjacent cells can merge.

Use only measured durations and the measured press frequency. No alternate
split, tolerance adjustment, generated timing, cleaning or repeat finding.

For pxx1 use IDs 55, 22, 62 in order, subtype zero, normal lower bank,
all flags zero and eight centred channels (1024). Use 8 µs low for zero,
16 µs low for one and 8 µs high, idle high. Use the zero-initialized
byte update and high CRC byte first. Additional official source for
`crc16tab_1189` at the same commit as the four registered files

    https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/crc.h
    commit 794b55ea24bb79e7c624d45c671dc0b588ba0e65
    SHA-256 4c2d71be4cc63a0fd9560270c896afa166eb188289b49dce9dd0cfe62917829a
