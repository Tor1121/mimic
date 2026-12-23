# SPDX-License-Identifier: Apache-2.0
"""Check the supplied corner recorder on the branch and inside a frozen build."""
from hashlib import sha256
import json
import shutil
import subprocess

import pytest

import dev4
from check_strength_setup import stage
import restore


def candidate(tmp_path):
    # Rebuild the layout part of the candidate even in a shallow checkout.
    chip,meta=stage(tmp_path)
    plugin=chip/dev4.PLUGIN
    original=plugin.read_bytes()
    assert sha256(original).hexdigest()==dev4.PLUGIN_PICK
    start=original.index(b"            config = self.config\n")
    end=original.index(b"            directory = run /",start)
    root=original[:start]+b"            step = cls(self.config, state)\n"+original[end:]
    plugin.write_bytes(root.replace(b"import verif.layout.repair\n",b""))
    prior=dev4.HERE.parents[1]/"design2"
    subprocess.run(["git","apply","--include="+dev4.PLUGIN,str(prior/"timing/edge.patch")],
                   cwd=chip,check=True)
    # The guide hunk changed both neighbours of the independent one-line reserve edit.
    reserve=(prior/"combined/reserve.patch").read_bytes().splitlines(keepends=True)
    old,=[s[1:] for s in reserve if s.startswith(b"-            nets, sizes, delays = plan(")]
    new,=[s[1:] for s in reserve if s.startswith(b"+            nets, sizes, delays = plan(")]
    assert plugin.read_bytes().count(old)==1
    plugin.write_bytes(plugin.read_bytes().replace(old,new))
    assert dev4.digest(plugin)==dev4.PLUGIN_BASE
    inputs=meta/"flow-inputs.json"
    inputs.write_text(json.dumps(dev4.fingerprint(chip)))
    return chip,meta


def test_integration(tmp_path):
    chip,evidence=candidate(tmp_path)
    original=dev4.fingerprint(chip)
    sizing=(chip/dev4.STRENGTH).read_bytes()
    dev4.add_corner(chip,evidence)
    dev4.check_corner(chip,evidence)
    assert dev4.load(evidence/"flow-inputs-before-corner.json")==original
    assert dev4.fingerprint(chip)==original|dev4.CORNER_FILES|{
        dev4.PLUGIN:dev4.PLUGIN_STAGED,dev4.STRENGTH:dev4.STRENGTH_SOURCE}
    assert (chip/dev4.STRENGTH).read_bytes()==sizing
    assert not (chip/dev4.SETUP).exists()
    assert b"Expected units, a corner and three libraries" in sizing and b"> .0002:" in sizing
    assert b'balance_paths [follow_paths' in sizing
    plugin=(chip/dev4.PLUGIN).read_text()
    assert "guides = AvoidSRAM(self.config, state_in)" in plugin
    assert "hold=True, follow=True, reserve=True" in plugin
    assert plugin.count("STA_EXTRA_CORNER_TCL_FILE=")==1
    assert plugin.count("config = self.config")==1
    assert "if cls is OpenROAD.STAPostPNR:" in plugin
    for key in dev4.CORNER_FILES:
        assert (chip/key).read_bytes()==(dev4.HERE.parents[2]/key).read_bytes()
    subprocess.run(["python3","-B","verif/layout/test_corner.py"],cwd=chip,check=True)
    with pytest.raises(ValueError):
        dev4.add_corner(chip,evidence)
    with pytest.raises(ValueError):
        dev4.adapt_strength(chip,evidence)
    dev4.check_corner(chip,evidence)


@pytest.mark.parametrize("name",[dev4.PLUGIN,dev4.STRENGTH,*dev4.CORNER_FILES,
                                 "corner.json","flow-inputs-before-corner.json","flow-inputs.json"])
def test_changed_file_stops_the_build(tmp_path,name):
    chip,evidence=candidate(tmp_path)
    dev4.add_corner(chip,evidence)
    if name.endswith(".json"):
        (evidence/name).write_text("{}")
    else:
        with (chip/name).open("ab") as out:
            out.write(b"\n")
    with pytest.raises(ValueError):
        dev4.check_corner(chip,evidence)


def test_never_overlay_the_earlier_reader(tmp_path):
    chip,evidence=candidate(tmp_path)
    dev4.adapt_strength(chip,evidence)
    previously=dev4.fingerprint(chip)
    with pytest.raises(ValueError):
        dev4.add_corner(chip,evidence)
    assert dev4.fingerprint(chip)==previously


def test_restored_reports_require_matching_receipts(tmp_path):
    chip,evidence=candidate(tmp_path)
    dev4.add_corner(chip,evidence)
    (evidence/"image.txt").write_text(dev4.identify()["image"])
    old=tmp_path/"reports"
    shutil.copytree(evidence,old)
    assert restore.profile(evidence,old)==dev4.identify()
    for key in ("corner.json","flow-inputs-before-corner.json"):
        target=old/key
        target.write_text("{}")
        with pytest.raises(ValueError):
            restore.profile(evidence,old)
        shutil.copyfile(evidence/key,target)
