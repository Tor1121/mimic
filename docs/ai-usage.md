# Use of AI tools

The competition asks entrants to describe how AI tools were used. This file is
the running record.

## 2026-12-01: first implementation session

Tool: Claude (Anthropic), working as a coding agent with a shell.

In this session the AI produced, from Arsenii's brief and the architecture
discussion that preceded it:

- the architecture decisions recorded in `docs/architecture.md`,
- the assembler, reference model and host library in `sw/`,
- the RTL in `src/`,
- the lockstep, whole-chip and gate-level test infrastructure,
- the documents in `docs/`.

How the work was checked, so that it does not rest on the AI's say-so:

- the assembler is compared against the official `pioasm`, not against itself;
- the RTL is compared against the model every clock on random stimulus, and
  the comparison was shown to catch planted bugs;
- the same tests pass on a gate-level netlist with the foundry's cell models.

What has **not** been independently checked yet is listed in
`docs/verification.md` under "Not done yet".

Arsenii's role so far: project direction and scope, the decision to build on
PIO compatibility, review. To be updated as he takes over the RTL and the
physical flow after finals.
