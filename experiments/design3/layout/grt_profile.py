# SPDX-License-Identifier: Apache-2.0
"""Router settings for the frozen dev4 circuit. Compare clock spacing on Metal2–4 only."""
from argparse import ArgumentParser
import json
from pathlib import Path

# The default pair is verified explicitly in the resolved configuration.
DEFAULTS = {"GRT_OVERFLOW_ITERS":50, "CTS_APPLY_NDR":"half"}
FLOOR = {"RT_MIN_LAYER":"Metal1","RT_CLOCK_MIN_LAYER":"Metal2"}
SEED = {"+Odb.ApplyDEFTemplate":"Mimic.SeedGroups"}
GROUPS = {"CTS_APPLY_NDR":"none","PL_SKIP_INITIAL_PLACEMENT":True,"DRT_SAVE_DRC_REPORT_ITERS":5}
SETUP = "GRT_RESIZER_SETUP_SLACK_MARGIN"
EARLY = "groups8-s7-t32"
PROBE = EARLY+"-p9"
LIMIT = "MIMIC_PROBE_END_ITERATION"
CLUSTERS = {"groups8-s7":7, EARLY:7, PROBE:7, **{f"groups8-m1-s{n}":n for n in (7,8)}}
STANDARD_LAYERS = {"groups8","groups8-s7",EARLY,PROBE}
SEEDED = {"groups8","groups8-m1",*CLUSTERS}
OPTIONS = {
    "original": {},
    "iters5": {"GRT_OVERFLOW_ITERS":5},
    "iters10": {"GRT_OVERFLOW_ITERS":10},
    "ndr-none": {"CTS_APPLY_NDR":"none"},
    "signal-m1": {"CTS_APPLY_NDR":"none",**FLOOR},
    "signal-m1-logs": {"CTS_APPLY_NDR":"none",**FLOOR,"DRT_SAVE_DRC_REPORT_ITERS":5},
    "groups8": GROUPS,
    "groups8-m1": {**GROUPS,**FLOOR},
    **{k:{**GROUPS,**({} if k in STANDARD_LAYERS else FLOOR),"CTS_SINK_CLUSTERING_SIZE":n}
       for k,n in CLUSTERS.items()},
}
OPTIONS[EARLY][SETUP] = 3.2
OPTIONS[PROBE] = OPTIONS[EARLY] | {LIMIT:9}


def require_timing(config):
    if (config.get("RUN_POST_GRT_RESIZER_TIMING") is not True or
            config.get("GRT_RESIZER_HOLD_SLACK_MARGIN") != 0.25 or
            config.get("GRT_RESIZER_ALLOW_SETUP_VIOS",False) is not False or
            config.get("GRT_RESIZER_FIX_HOLD_FIRST",False) is not False):
        raise ValueError("Different post-global-routing resizer settings")


def identify(config, *, resolved=False):
    observed = {k:config[k] for k in DEFAULTS if k in config}
    layers = {k:config[k] for k in FLOOR if k in config}
    if not (resolved and layers=={"RT_MIN_LAYER":"Metal2","RT_CLOCK_MIN_LAYER":None}):
        observed.update(layers)
    size=config.get("CTS_SINK_CLUSTERING_SIZE")
    if size is not None:
        observed["CTS_SINK_CLUSTERING_SIZE"]=size
        if (config.get("CTS_SINK_CLUSTERING_ENABLE",True) is not True or
            config.get("CTS_SINK_CLUSTERING_MAX_DIAMETER") is not None):
            raise ValueError("Different cluster controls")
    steps=config.get("meta",{}).get("substituting_steps",{})
    seeded=all(steps.get(k)==v for k,v in SEED.items())
    if seeded or config.get("PL_SKIP_INITIAL_PLACEMENT"):
        if not seeded:
            raise ValueError("Missing group placement step")
        observed.update({k:config.get(k) for k in GROUPS})
        if config.get(SETUP,1.2) != 1.2:
            require_timing(config)
            observed[SETUP] = config[SETUP]
    elif config.get("DRT_SAVE_DRC_REPORT_ITERS") is not None:
        observed["DRT_SAVE_DRC_REPORT_ITERS"]=config["DRT_SAVE_DRC_REPORT_ITERS"]
    if LIMIT in config:
        observed[LIMIT] = config[LIMIT]
    for name,patch in OPTIONS.items():
        expected = (DEFAULTS | patch) if resolved else patch
        if observed==expected and all(type(observed[k]) is type(v) for k,v in expected.items()):
            return name
    raise ValueError(f"Unrecognised router settings {observed}")


def prepare(source, name, dest=None):
    """Apply exactly the selected settings to the merged build copy."""
    raw = source.read_bytes()
    cfg = json.loads(raw)
    if identify(cfg)!="original":
        raise ValueError("Expected the original dev4 settings")
    if name not in OPTIONS:
        raise ValueError("Unknown router trial")
    if name in (EARLY,PROBE):
        require_timing(cfg)
        if cfg.get(SETUP) != 1.2:
            raise ValueError("Expected the original 1.20 ns setup margin")
    target=cfg|OPTIONS[name]
    if name in SEEDED:
        meta=cfg["meta"]
        target["meta"]=dict(meta,substituting_steps=meta["substituting_steps"]|SEED)
    if name!="original":
        raw = (json.dumps(target,indent=2,allow_nan=False)+"\n").encode()
    result = json.loads(raw)
    if identify(result)!=name or result!=target:
        raise ValueError("Unexpected change to the merged configuration")
    if dest is not None:
        with dest.open("xb") as f:
            f.write(raw)
    elif name!="original":
        source.write_bytes(raw)


def from_reports(reports):
    # The reports come from the same one archive as the rest of the restore.
    files = [p.with_name("config_merged.json") for p in reports.rglob("stage.txt")]
    if len(files)!=1:
        raise ValueError("Expected one merged layout input")
    return identify(json.loads(files[0].read_bytes()))


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    operations = p.add_subparsers(dest="action",required=True)
    put = operations.add_parser("set")
    put.add_argument("source",type=Path)
    put.add_argument("name",choices=list(OPTIONS))
    put.add_argument("--out",type=Path)
    for mode in ("reports","read","resolved"):
        operations.add_parser(mode).add_argument("input",type=Path)
    a = p.parse_args()
    if a.action=="set":
        prepare(a.source,a.name,a.out)
    elif a.action=="reports":
        print(from_reports(a.input))
    else:
        print(identify(json.loads(a.input.read_bytes()),resolved=a.action=="resolved"))
