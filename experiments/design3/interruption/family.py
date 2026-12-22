# SPDX-License-Identifier: Apache-2.0
"""Exhaust the bounded policy family against the frozen observations.

A partial assignment is rerun when the model first needs a new switch.
A rejected prefix represents every extension of that assignment because
no unspecified field was consulted before its first mismatch.
"""
from collections import Counter
from dataclasses import fields
from itertools import product
import json

from check import SOURCES, observations, require
from predict import branches, cases, delay_pair, restart_pair
from rule import Bus, Rule

NAMES = tuple(f.name for f in fields(Rule))
DOMAINS = {k:((0, 1, 2, 3) if k == "restart_loss" else (False, True)) for k in NAMES}
GROUPS = ("D3X", "D3P", "timing")


class Unbound(Exception):
    pass


class Wrong(Exception):
    pass


class Partial:
    def __init__(self, values):
        self.values = values

    def __getattr__(self, name):
        require(name in DOMAINS, f"Unknown policy field {name}")
        if name not in self.values:
            raise Unbound(name)
        return self.values[name]


def trial(name, policy, data):
    """Compare every word in order, or reject at the first bad value."""
    expected = iter(data[name].items())

    def record(k, value):
        row = next(expected, None)
        require(row is not None and row[0] == k, f"Unexpected {name}/{k}")
        if value != row[1]:
            raise Wrong(f"{name}/{k}")

    if name == "timing":
        for i, value in enumerate(restart_pair(policy) + delay_pair(policy), 1):
            record(i, value)
    else:
        {"D3X":cases, "D3P":branches}[name](Bus(policy), record)
    require(next(expected, None) is None, f"Truncated {name}")


def enumerate_family(data):
    assigned = {}
    attempts = Counter()
    leaves = Counter()

    def finish(fixed, verdict):
        leaves[verdict] += 1
        for p in product(*[(fixed[k],) if k in fixed else DOMAINS[k] for k in NAMES]):
            require(p not in assigned, "Overlapping search leaves")
            assigned[p] = verdict

    def visit(stage, fixed):
        if stage == len(GROUPS):
            finish(fixed, "match")
            return
        name = GROUPS[stage]
        attempts[name] += 1
        try:
            trial(name, Partial(fixed), data)
        except Unbound as exc:
            key, = exc.args
            require(key not in fixed, "Repeated split")
            for value in DOMAINS[key]:
                visit(stage, {**fixed, key:value})
        except Wrong as exc:
            finish(fixed, str(exc))
        else:
            # Every group starts with a new bus. Earlier groups have
            # already passed without consulting any remaining fields.
            visit(stage + 1, fixed)

    visit(0, {})
    all_policies = set(product(*(DOMAINS[k] for k in NAMES)))
    require(len(all_policies) == 4096 and set(assigned) == all_policies, "Incomplete cover")
    return assigned, attempts, leaves


def concrete(p, data):
    policy = Rule(**dict(zip(NAMES, p, strict=True)))
    try:
        for name in GROUPS:
            trial(name, policy, data)
    except Wrong as exc:
        return str(exc)
    return "match"


def audit():
    data = observations()
    assigned, attempts, leaves = enumerate_family(data)
    fits = {p for p,v in assigned.items() if v == "match"}
    observed = Counter(assigned.values())
    checks = set(fits)
    for label in set(observed) - {"match"}:
        subset = [p for p,v in assigned.items() if v == label]
        checks.update([min(subset), max(subset)])
    for p in checks:
        require(concrete(p, data) == assigned[p], f"Concrete disagreement for {p}")

    # This Cartesian test catches interactions hidden by the marginal
    # values of individual fields, including jointly excluded choices.
    allowed = {k:sorted({p[i] for p in fits}) for i,k in enumerate(NAMES)}
    require(set(product(*(allowed[k] for k in NAMES))) == fits, "Coupled choices remain")
    for k in NAMES:
        if k in ("keep_irq", "release_poll", "charge_delay_tick"):
            require(allowed[k] == [False, True], f"Expected both alternatives for {k}")
        elif k == "restart_loss":
            require(allowed[k] == [1, 3], "Expected losses one and three")
        else:
            require(allowed[k] == [True], f"Expected a necessary choice for {k}")
    return dict(captures=SOURCES, policy_count=len(assigned), matching=len(fits),
                matching_cartesian_product=allowed,
                first_disagreement=dict(sorted(observed.items())),
                prefix_leaves=sum(leaves.values()), group_runs=dict(attempts),
                concrete_cross_checks=len(checks))


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
