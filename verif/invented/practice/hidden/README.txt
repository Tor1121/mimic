PRACTICE ONLY     |     Python 3.10 or newer, standard library

From this directory run these commands without optimization.

    python3 -B examples.py ../sheets-v2
    python3 -B stress.py
    python3 -B verify.py

The full instructions and external process examples are in ../FORMAT.md.
Run the external controller from the parent directory. It accepts either
this directory or the practice copy at bundles/hidden-v2.zip.

For a single run from Python in this directory use

    import batch1
    from engine import specs
    from link import Requester, Device, run, check
    a = specs[1]
    seed = 701
    r = Requester(a, seed)
    trace, end = run(a, r, Device(a, seed))
    assert check(a, trace, end) == [y for kind,x,y in r.cases]

Replace Device(a, seed) with your endpoint. Reset both sides per run.
Use specs[2] for Practice Ridge. Only batch1 contains entries. The other
batch modules and logs intentionally hold no entries.

The simulation consumes trusted Python source. Use only practice material
when developing the adapter. A real scoring installation must keep the
controller, hidden files and expected answers away from the candidate.

SAMPLING CHECKS

Run python3 timing_audit.py for the 100 ns separation checks.
Run python3 sampled.py for five seeds (0 through 4) at three phases
(0, 7 and 14 ns). Run python3 sampled.py vary min max to include both
timing endpoints. Each result line before the summary gives numeric ID,
seed, phase in ns, timing mode and PASS or the first rejection reason.

Sampled(a, phase) in sampled.py is a wire endpoint. It sees only sampled
levels. Its clock uses floor(phase + cycle * 125/6) in whole ns. Coincident
changes are visible at that edge. No period rounding accumulates. A run
gets 42 ns of receive tolerance on either side. Where applicable a single
calibration compatible with the sampled leader must explain the retained
frame. The endpoint drives only at clock edges inside the exact limits.
Neither the scheduler nor the passive checker adds an output tolerance.
