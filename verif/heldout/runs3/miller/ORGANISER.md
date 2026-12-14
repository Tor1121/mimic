# The organising session's messages to this run (`miller`)

Everything the organising session (Claude) did for this run that the
writer could see or that changed what the writer was given. Times are UTC,
December 14, 2026, and are approximate where they come from the owner's
messages.

## First task: stopped, the writer's machine had no way to the document (about 05:45)

The owner started the task with the text that
`python3 verif/heldout/round3.py task miller` prints. The writer's machine
allows only a list of sites, and the specification's site was not on it.
The task said so and stopped, as the brief tells it to. It wrote nothing
and pushed nothing. This happened to 22 of the 23 tasks at the same time;
the one whose document is kept on GitHub went on.

The owner then added the sites of the 23 specifications to the machine's
list and started the task again with the same text (about 06:05).

## Second task: stopped, the site refuses automated readers (about 06:07)

The task's words: "Google Patents blocked access to the specified patent
in both the terminal and browser, citing automated queries." Nothing
written, nothing pushed.

## The specification is replaced (06:10)

This is the case the registration provides for
([held-out-3.md](../../../../docs/held-out-3.md), "Who writes the
programs"): the organising session names another public specification.

- Was: `https://patents.google.com/patent/US3108261A/en`, the patent in
  which the code was first described.
- Is: `https://www.ti.com/lit/an/snla028/snla028.pdf`. National
  Semiconductor, Application Note 808, "Long Transmission Lines and Data
  Signal Quality", as kept by Texas Instruments under literature number
  SNLA028, May 2004: the passage on Delay Modulation, "sometimes referred
  to as Miller code", and its figure of the phase-encoded codes.

Why this one: it is on a site the writer's machine already allows, and
its text states the rule for a one and for a zero. The organising session
opened it and asked what it holds; it did not read it through. It is not
the maker's own document, so the page's count of those is one too high
from here on; the results will say so.

The third task is started with the same text as before but for the two
lines that name the specification.

*Everything above this line was written and pushed (commit `6b3f21e`,
06:10) before the third task was started. What follows was added when
the round was closed.*

## Third task: delivered (commit `3115239` at 06:22, pull request 99 opened at 06:23)

This task read the replaced specification and wrote the run.

## Messages after the start

None. The organising session sent this run nothing after the text below,
and answered no question. It read the run only after the pull request was
open.

## The text that started the first two tasks, whole

> Held-out round 3, protocol: miller
> Specification: https://patents.google.com/patent/US3108261A/en
> (A. Miller (Ampex), United States patent 3,108,261, "Recording and/or reproducing system", filed 11 April 1960, granted 22 October 1963: the document in which the code was first described)
>
> First run this, so that you have the repository as it is now:
>
> git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/miller origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com
>
> Then read verif/heldout/BRIEF3.md and do what it says for this protocol. That file is your whole brief: nothing else will be added and no question will be answered.

## The text that started the third task, whole

> Held-out round 3, protocol: miller
> Specification: https://www.ti.com/lit/an/snla028/snla028.pdf
> (National Semiconductor, Application Note 808, "Long Transmission Lines and Data Signal Quality", as kept by Texas Instruments under literature number SNLA028, May 2004: the passage on Delay Modulation, "sometimes referred to as Miller code", and its figure of the phase-encoded codes. This replaces the patent named in the repository's list, which its site would not show.)
>
> First run this, so that you have the repository as it is now:
>
> git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/miller origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com
>
> Then read verif/heldout/BRIEF3.md and do what it says for this protocol. That file is your whole brief: nothing else will be added and no question will be answered.
