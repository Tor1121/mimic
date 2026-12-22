# SPDX-License-Identifier: Apache-2.0
"""The one-page comparison must agree with the archived board ledger."""
from hashlib import sha256
import pytest

import compare

LEDGER=compare.LAB/"pico/measured/rows.tsv"


def test_counts():
    evidence=compare.measurements()
    assert evidence["sha256"]==sha256(LEDGER.read_bytes()).hexdigest()
    assert (evidence["observations"],evidence["excluded"])==(644,300)
    expected={"main":(480,164,70,32,60),"candidate-A":(480,164,70,32,60),
              "C2":(557,87,3,31,72),"E1":(639,5,0,62,72),"D2":(551,93,3,44,72)}
    for k,v in expected.items():
        profile=evidence["profiles"][k]
        assert tuple(profile[m] for m in ("matched","different","unattended","interruptions","feedback"))==v


@pytest.mark.parametrize("fault",("double","raw-count","offset","value","classification"))
def test_damage(tmp_path,fault):
    lines=LEDGER.read_text().splitlines()
    target="D3T" if fault in ("raw-count","offset") else "D3"
    n=next(i for i,r in enumerate(lines) if r.split("\t")[1]==target)
    fields=lines[n].split("\t")
    if fault=="double":
        lines[n+1]=lines[n]
    elif fault=="raw-count":
        fields[5]="0 10 12 9 10"
    elif fault=="offset":
        fields[5]="0 10 11 10 11"
    elif fault=="value":
        fields[9]="00000000"
    else:
        fields[12]="-"
    lines[n]="\t".join(fields)
    path=tmp_path/"changed.tsv"
    path.write_text("\n".join(lines)+"\n")
    with pytest.raises(ValueError):
        compare.measurements(path)
