# SPDX-License-Identifier: Apache-2.0
"""Add the pinned, pin-preserving guide pass to both inputs to detailed routing."""
import hashlib
from pathlib import Path
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from guides import stage
from rc1.inputs import BASIS, require

ORIGIN = "33cdce2e3d9819edf98f3d61df03607b8c1d1d65"
OVERLAY = "c20a00686ac31f416b3fc328b65fe8664f3e133f8a7a28584819546c2fc3ddbb"
PLUGIN = "src/librelane_plugin_mimic_repair.py"
SCRIPT = "verif/layout/obstacle.py"


def get(revision,name):
    return subprocess.check_output(["git","show",revision+":"+name],cwd=HERE)


def replace(s,a,b):
    require(s.count(a)==1,"Expected one occurrence of "+a[:44])
    return s.replace(a,b)


def plugin(base,guide):
    """Retain main's probe, planner parameters, Tcl, sizing and all checks."""
    old = base.decode()
    reference = guide.decode()
    entry = "@Step.factory.register()\nclass RepairRouting"
    first = reference.index("@Step.factory.register()\nclass AvoidSRAM")
    avoid = reference[first:reference.index(entry,first)]
    require("outputs = [DesignFormat.ODB]" in avoid and SCRIPT in avoid,
            "Wrong guide step")
    preamble = "from librelane.steps.openroad import GlobalRouting, OpenROADStep\n"
    src = replace(old,preamble,preamble+
                  "from librelane.steps.odb import OdbpyStep\nfrom shutil import copyfile\n")
    src = replace(src,entry,avoid+entry)
    probe = "    def probe(self, state, build):"
    src = replace(src,probe,'''    def guided(self, state, label):
        step = AvoidSRAM(self.config, state)
        return step.start(toolbox=self.toolbox, step_dir=str(Path(self.step_dir) / label))

    def finish(self, state, views):
        guided = self.guided(state, "guides-final")
        views[DesignFormat.ODB] = guided[DesignFormat.ODB]
        return views, {}

'''+probe)
    # Keep evidence that would disappear with the temporary probe, including on failure.
    src = replace(src,"            state = step.start(toolbox=self.toolbox, step_dir=str(directory))",
                  '''            try:
                state = step.start(toolbox=self.toolbox, step_dir=str(directory))
            finally:
                if cls in (OpenROAD.DetailedRouting, OpenROAD.STAPostPNR):
                    dest = Path(self.step_dir) / ("probe-" + directory.name)
                    dest.mkdir()
                    for pattern in ("state_*.json", "*.log", "config.json", "runtime.txt"):
                        for file in directory.glob(pattern):
                            copyfile(file, dest / file.name)''')
    src = replace(src,"            routed = self.probe(state_in, build)",
                  '''            probe_in = self.guided(state_in, "guides-probe")
            routed = self.probe(probe_in, build)''')
    src = replace(src,"                return {}, {}","                return self.finish(state_in, {})")
    src = replace(src,"            return {fmt: result[fmt] for fmt in self.outputs}, {}",
                  "            return self.finish(result, {fmt: result[fmt] for fmt in self.outputs})")
    require(src.count("plan(build, strengthen=True, hold=True, follow=True)")==1 and
            "reserve=True" not in src and "strength_setup" not in src and
            "verify_buffers(before, after, nets, sizes, delays)" in src and
            src.count("self.finish(")==2,"Changed repair policy or missed a return")
    compile(src,PLUGIN,"exec")
    return src.encode()


def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_release(work,saved):
    chip = work/"chip"
    out = work/"evidence"
    for name in ("source.sha256","config_merged.json","frozen.sha256","stage.txt","flow-revision"):
        if saved:
            require((out/name).read_bytes()==(saved/name).read_bytes(),"Different first input "+name)
    original = get(BASIS,PLUGIN)
    path = chip/PLUGIN
    require(path.read_bytes()==original and not (chip/SCRIPT).exists(),"Unexpected initial plugin")
    before = out/"source.sha256"
    table = {}
    for line in before.read_text().splitlines():
        sha,name = line.split("  ",1)
        require(name not in table and hashfile(chip/name)==sha,"Wrong baseline file "+name)
        table[name] = sha
    require(PLUGIN in table and SCRIPT not in table,"Different flow manifest")
    (out/"original.sha256").write_bytes(before.read_bytes())
    original_script = out/"original-obstacle.py"
    original_script.write_bytes(get(ORIGIN,SCRIPT))
    overlay = out/"guide-overlay"
    digest = stage.stage(original_script,overlay)
    require(digest["overlay"]==OVERLAY and digest==stage.stage(original_script,overlay,True),
            "Different guide definitions or guard")
    (chip/SCRIPT).write_bytes((overlay/"obstacle.py").read_bytes())
    path.write_bytes(plugin(original,get(ORIGIN,PLUGIN)))
    (out/"release-plugin.py").write_bytes(path.read_bytes())
    table[PLUGIN] = hashfile(path)
    table[SCRIPT] = hashfile(chip/SCRIPT)
    before.write_text("".join(sha+"  "+name+"\n" for name,sha in table.items()))
    for name,sha in table.items():
        require(hashfile(chip/name)==sha,"File changed after staging "+name)
    print("RELEASE INPUTS",json.dumps(dict(basis=BASIS,guide=ORIGIN,overlay=table[SCRIPT],
          plugin=table[PLUGIN],config=table["src/config_merged.json"],files=len(table),
          checked_against_saved=saved is not None)))


if __name__=="__main__":
    stage_release(Path(sys.argv[1]).resolve(),Path(sys.argv[2]) if len(sys.argv)>2 else None)
