# SPDX-License-Identifier: Apache-2.0
"""Resume step 47 after the saved detailed route, in the original dev4 worker."""
import hashlib
import json
from pathlib import Path
import sys

from librelane import __version__
from librelane.common import GenericDictEncoder, Toolbox
from librelane.steps import OpenROAD
from src.librelane_plugin_mimic_repair import RepairRouting, _PROBE

CHIP = Path.cwd()
RUN = CHIP / "runs/wokwi"
STEP = RUN / "47-project-repairrouting"
SAVED = CHIP / "interrupted-sta"
ORIGINAL = SAVED / STEP.name


def need(condition, label):
    if not condition:
        raise ValueError(label)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def inputs():
    need(__version__ == "3.1.0.dev4", "Expected dev4")
    need(_PROBE[0] is OpenROAD.DetailedRouting and len(_PROBE) == 9, "Changed probe")
    need((SAVED / "exit.code").read_text().strip() == "1" and
         "Expected units, a corner and three libraries" in (SAVED / "flow.log").read_text(),
         "Unexpected failure")
    need(sha(RUN / "resolved.json") == sha(SAVED / "resolved.json"), "Resolved configuration")
    for relative in ("config.json", "state_in.json", "guides/state_out.json"):
        need(sha(STEP / relative) == sha(ORIGINAL / relative), relative)
    spec = load(SAVED / "probe.json")
    config = load(RUN / "resolved.json")
    need(spec["density"] == config["PL_TARGET_DENSITY_PCT"] and
         all(config[k] == v for k, v in spec["settings"].items()), "Clock or placement mismatch")
    for name, digest in spec["files"].items():
        need(sha(CHIP / name) == digest, name)
    nested, = STEP.glob("tmp*/runs/wokwi")
    first = nested / "01-openroad-detailedrouting"
    need(sha(first / "state_in.json") == sha(STEP / "guides/state_out.json"), "Guide handoff")
    root = config["PDK_ROOT"]
    repair = RepairRouting.load(ORIGINAL / "config.json", ORIGINAL / "state_in.json", root)
    saved = OpenROAD.DetailedRouting.load_finished(str(first), root)
    need(sha(Path(load(first / "state_out.json")["odb"])) == spec["odb_sha256"], "Routed DB")
    current = OpenROAD.DetailedRouting(repair.config, saved.state_in.result())
    need(dict(current.config) == dict(saved.config), "Different DetailedRouting configuration")
    return nested, repair, saved.state_out


def replay():
    nested, repair, state = inputs()
    toolbox = Toolbox(str(RUN / "tmp"))
    for i, cls in enumerate(_PROBE[1:], 2):
        child = cls(repair.config, state)
        directory = nested / f"{i:02}-{child.id.lower().replace('.', '-')}"
        need(not directory.exists(), directory)
        state = child.start(toolbox=toolbox, step_dir=str(directory))
    state.save_snapshot(str(nested / "final"))
    need(load(nested / "final/metrics.json") == load(ORIGINAL / "trial-metrics.json"),
         "Replayed metrics differ")
    print("All eight following steps completed with matching metrics.")


def check_serialization(repair):
    state = repair.state_in.result().dumps().encode()
    need(state == (ORIGINAL / "state_in.json").read_bytes(), "Changed step input")
    # Loading a step in isolation puts DESIGN_DIR first. Restore only
    # the key order, using the loader's typed values for every setting.
    old = load(ORIGINAL / "config.json")
    need(set(old) == set(repair.config) | {"meta"}, "Changed configuration keys")
    ordered = {k: repair.config[k] for k in old if k != "meta"}
    repair.config = type(repair.config)(ordered, meta=repair.config.meta)
    config = repair.config.to_raw_dict()
    config["meta"] = {"librelane_version": __version__, "step": repair.get_implementation_id()}
    encoded = json.dumps(config, cls=GenericDictEncoder, indent=4).encode()
    need(encoded == (ORIGINAL / "config.json").read_bytes(), "Changed step configuration")


class Resumed(RepairRouting):
    """Use the completed nested steps for the original run() and plan()."""

    def probe(self, state, build):
        nested, repair, routed = inputs()
        check_serialization(repair)
        previous = nested / "01-openroad-detailedrouting"
        need(state.dumps().encode() == (previous / "state_in.json").read_bytes(), "Changed guides")
        for i, cls in enumerate(_PROBE[1:], 2):
            directory = nested / f"{i:02}-{cls.id.lower().replace('.', '-')}"
            need(sha(directory / "state_in.json") == sha(previous / "state_out.json"), directory)
            saved = cls.load_finished(str(directory), self.config["PDK_ROOT"])
            need(dict(saved.config) == dict(cls(self.config, saved.state_in.result()).config),
                 "Changed configuration for " + cls.id)
            previous = directory
        results = load(nested / "final/metrics.json")
        need(results == load(previous / "state_out.json")["metrics"] ==
             load(ORIGINAL / "trial-metrics.json") == load(STEP / "trial-metrics.json"),
             "Different extracted results")
        (build / "runs").symlink_to(nested.parent, target_is_directory=True)
        return routed


def apply():
    need(not (STEP / "state_out.json").exists() and not (STEP / "apply").exists(),
         "Existing repair")
    root = load(RUN / "resolved.json")["PDK_ROOT"]
    step = Resumed.load(ORIGINAL / "config.json", ORIGINAL / "state_in.json", root)
    check_serialization(step)
    step.start(toolbox=Toolbox(str(RUN / "tmp")), step_dir=str(STEP))
    inputs()
    need((STEP / "state_out.json").is_file(), "Missing step output")


if __name__ == "__main__":
    if sys.argv[1:] == ["replay"]:
        replay()
    elif sys.argv[1:] == ["check"]:
        check_serialization(inputs()[1])
        print("Step configuration, state and route inputs match.")
    elif sys.argv[1:] == ["apply"]:
        apply()
    else:
        raise SystemExit("Expected check, replay or apply")
