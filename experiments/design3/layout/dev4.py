# SPDX-License-Identifier: Apache-2.0
"""Stage the dev4 flow around a frozen circuit. Check its selection and retained evidence."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
VERSION = "3.1.0.dev4"
PDK = "ihp-sg13cmos5l"
RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
LEF = f"libs.ref/sg13cmos5l_sram/lef/{RAM}.lef"
GDS = f"libs.ref/sg13cmos5l_sram/gds/{RAM}.gds"
GDS_HASH = "1ed0af3f9cc3a3455f4c0beb08394502a875dda3c54bc03123357e397b26e929"
GRID = "design__power_grid_violation__count"
GUIDE = "verif/layout/obstacle.py"
GUIDE_SOURCE = "9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065"
GUIDE_DEV4 = "bd8c1270abc131885a434e77f1e3709062c1809b6357392772737893671ad89d"
STRENGTH = "verif/layout/strength.py"
SETUP = "verif/layout/strength_setup.py"
STRENGTH_SOURCE = "e5d9510159ed410e9efb81aa97bf7a5645455be500b522f0d540587db38933a8"
STRENGTH_DEV4 = "2112021632cc0deec825fbeb535cbefce2a42de31020e32fd452acc0e03097bb"
CORNER_COMMIT = "92d4f51b2362857a611aae35357acd9bb60b0630"
PLUGIN = "src/librelane_plugin_mimic_repair.py"
PLUGIN_BASE = "2f6a846c008f7c9bcdb46e0c68d898c844a17f2434b70adaa8f94e7d862a3386"
PLUGIN_PICK = "4a87e29fc6ef292f0b25e2d9bd484807870b169d6acbbc23e4c02e8d7c9a50ea"
# Result of applying the two plugin hunks to the candidate's SRAM-aware plugin.
PLUGIN_STAGED = "0c3def0daa2683e062a3083b9c86b91dbffff06ca2e9f5449d0688818d832697"
CORNER = "verif/layout/corner.tcl"
CORNER_FILES = {
    CORNER:"247b38656fb49bbe85851fc1478b947e15bcec0ffab95b5bfeed90cf562878f9",
    "verif/layout/test_corner.py":"f2e5d17f583a670354865f7be7c5eb849762c4f68d8c252d6cd08808ad66f7ae",
}
STRIPES = "+OpenROAD.GeneratePDN"
SUPPLY = "+Project.ExtendPowerStripes"
REPAIR = "-OpenROAD.DetailedRouting"
STEPS = {STRIPES: "Project.ExtendPowerStripes", SUPPLY: "Mimic.CheckPowerGrid",
         REPAIR: "Project.RepairRouting"}
OLD = {**STEPS, SUPPLY: "Mimic.SRAMCheckPowerGrid",
       "OpenROAD.IRDropReport": "Mimic.OpenROAD.IRDropReport",
       "Magic.SpiceExtraction": "Mimic.Magic.SpiceExtraction"}
RESUME = {**STEPS, REPAIR: "Project.RestoreObstructions",
          "+Project.RestoreObstructions": "Project.HoldReserve"}
FILES = {"librelane_plugin_mimic.py": "foundry.py", "flow/check_power_grid.tcl": "foundry.tcl"}
GROUP_FILES={"librelane_plugin_groups.py":"routing/groups_plugin.py",**{
    "mimic_hint/"+f:"routing/"+f for f in ("groups.tcl","seed.tcl","e1-49-bands.json",
        "e1-49-bands.part.gz","hints.py","balance.py","partition.py")}}
ORIGINAL = {"librelane_plugin_mimic.py": "8c2ebc59afc4184b43f8332a1f73516e7de9228ba8250392f187945fb52f0cf7",
            "flow/check_power_grid.tcl": "7ded7d099011750e628dbd74670adaa1194bb79552151e87ea78605aad6d4715"}
UNCHANGED = {"librelane_plugin_sram_pdn.py": "d29be95d737b7151113248f071aa2e28fe929db0a11f3c89978bfb2199ed2d89",
             "odb_stripes.py": "c063dcc45d375f23c25736def0ea2c3b535ea07a2fe178032270d2dab0582d8c"}


def identify():
    return dict(version=VERSION,
                image="sha256:0ee0c29375b52a4b4e5b567d18ce37f4e6d85207f5b27e6990fed347cd3e9b15",
                manifest="sha256:af2405f5d48d8fe14d406ecce913811177a95e365e3b625859677307cace2469",
                pdk="89d42ee6d2fd9b50b86a1aada6fee6673c3e6008",
                lef_sha256="a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dump(path, record):
    with path.open("x") as f:
        json.dump(record, f, indent=2, sort_keys=True)
        f.write("\n")


def load(path):
    return json.loads(path.read_bytes())


def kit(root):
    root = root.resolve()
    require(digest(root / PDK / LEF) == identify()["lef_sha256"], "Different SRAM LEF")
    require(digest(root / PDK / GDS) == GDS_HASH, "Different SRAM GDS")
    require((root / PDK / "libs.tech/librelane/config.tcl").is_file(), "Missing PDK")
    # The raw downloads have not been unpacked over an older kit.
    sources = {}
    for line in (HERE / "pdk.sha256").read_text().splitlines():
        expected, name = line.split()
        require(digest(root / name) == expected, f"Unexpected dev4 asset {name}")
        sources[name] = expected
    return dict(root=str(root), assets=sources, toolchain=identify())


def validate(config, *, resolved=False, resume=False, classify=False):
    """The native stop may be disabled only when we run the geometry check."""
    require(config["meta"]["flow"] == "Classic", "Different flow")
    steps=RESUME if resume else STEPS
    if config.get("PL_SKIP_INITIAL_PLACEMENT"):
        from grt_profile import GROUPS, SEED, SEEDED, CLUSTERS, identify as router
        require(classify and all(config.get(k)==v and type(config[k]) is type(v) for k,v in GROUPS.items())
                and config["PL_TIMING_DRIVEN"] is True and config["DRT_OPT_ITERS"]==60,
                "Unexpected placement group control")
        profile=router(config,resolved=resolved)
        require(profile in SEEDED,"Different group profile")
        if resolved:
            wanted=("Metal2",None) if profile=="groups8" else ("Metal1","Metal2")
            if profile in CLUSTERS:
                require(config.get("CTS_SINK_CLUSTERING_ENABLE") is True and
                        config.get("MAX_FANOUT_CONSTRAINT")==10 and
                        config.get("CTS_SINK_CLUSTERING_MAX_DIAMETER") is None,
                        "Unexpected sink configuration or fanout constraint")
            require(config["PL_ROUTABILITY_DRIVEN"] is True and
                    (config["RT_MIN_LAYER"],config["RT_CLOCK_MIN_LAYER"])==wanted and
                    config["RT_MAX_LAYER"]=="Metal4" and config["RT_CLOCK_MAX_LAYER"] is None,
                    "Unexpected group placement settings")
        steps=steps|SEED
    require(config["meta"]["substituting_steps"]==steps,"Unexpected step substitution")
    for key in ("EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER", "RUN_IRDROP_REPORT", "RUN_LVS",
                "ERROR_ON_PDN_VIOLATIONS"):
        require(config[key] is True, "Missing check " + key)
    require(config["ERROR_ON_ILLEGAL_OVERLAPS"] is (not classify), "Wrong overlap policy")
    if classify and resolved:
        for key in ("RUN_ANTENNA_REPAIR", "ERROR_ON_TR_DRC", "RUN_MAGIC_DRC", "ERROR_ON_LVS_ERROR"):
            require(config[key] is True, "Missing check " + key)
    require(config["CLOCK_PERIOD"] == 20.833333, "48 MHz required")
    require(list(config["MACROS"]) == [RAM], "Other SRAM")
    target = "pdk_dir::" + LEF
    if resolved:
        require(config["meta"]["librelane_version"] == VERSION and config["PDK"] == PDK,
                "Wrong LibreLane or PDK")
        target = str(Path(config["PDK_ROOT"]) / PDK / LEF)
        require(not config.get("EXTRA_LEFS"), "Unexpected extra LEF")
    require(config["MACROS"][RAM]["lef"] == [target], "Changed SRAM LEF path")


def fingerprint(chip):
    files = {k: digest(chip / k) for k in (*FILES, *UNCHANGED, "src/config.json",
                                          "librelane_plugin_route.py", "src/librelane_plugin_mimic_repair.py")}
    for k, v in UNCHANGED.items():
        require(files[k] == v, "Changed stripe code " + k)
    for k, v in FILES.items():
        require(files[k] == digest(HERE / v), "Changed checker " + k)
    if any((chip/k).exists() for k in GROUP_FILES):
        for k,v in GROUP_FILES.items():
            files[k]=digest(chip/k)
            require(files[k]==digest(HERE/v),"Changed group input "+k)
    if (chip / GUIDE).exists():
        current = digest(chip / GUIDE)
        require(current in (GUIDE_SOURCE, GUIDE_DEV4), "Changed guide planner")
        if current == GUIDE_DEV4:
            files[GUIDE] = current
    if files[PLUGIN]==PLUGIN_STAGED or any((chip/k).exists() for k in CORNER_FILES):
        require(files[PLUGIN]==PLUGIN_STAGED and not (chip/SETUP).exists(),
                "Different plugin or mixed timing readers")
        for key,sha in (CORNER_FILES|{STRENGTH:STRENGTH_SOURCE}).items():
            require((chip/key).is_file() and digest(chip/key)==sha,"Changed timing input "+key)
            files[key]=sha
    elif (chip/SETUP).exists() or ((chip/STRENGTH).exists() and digest(chip/STRENGTH)==STRENGTH_DEV4):
        # Historical runs that started before 92d4f51b. Never layer the two readers.
        require(digest(chip/STRENGTH)==STRENGTH_DEV4 and
                digest(chip/SETUP)==digest(HERE/"strength_setup.py"), "Different STA reader")
        files[STRENGTH]=STRENGTH_DEV4
        files[SETUP]=digest(chip/SETUP)
    return files


def add_groups(chip,evidence):
    """Install a measured placement hint only in the fresh build copy."""
    require((evidence/"variant.txt").read_text().strip()=="e1","Expected E1")
    cfg=load(chip/"src/config_merged.json")
    validate(cfg,classify=True)
    require(cfg.get("PL_SKIP_INITIAL_PLACEMENT") is True and cfg["PL_TARGET_DENSITY_PCT"]==49,
            "Expected group trial at 49 percent")
    require(fingerprint(chip)==load(evidence/"flow-inputs.json"),"Changed base flow")
    require(not any((chip/k).exists() for k in GROUP_FILES),"Already staged hints")
    old=evidence/"flow-inputs-before-groups.json"
    require(not old.exists(),"Existing group preparation")
    (chip/"mimic_hint").mkdir()
    for k,v in GROUP_FILES.items():
        shutil.copyfile(HERE/v,chip/k)
    (evidence/"flow-inputs.json").rename(old)
    dump(evidence/"flow-inputs.json",fingerprint(chip))


def guide_bytes(path):
    """Derive exactly one OpenDB accessor change from the original source."""
    src = path.read_bytes()
    require(hashlib.sha256(src).hexdigest() == GUIDE_SOURCE, "Expected the original guide planner")
    old = b"tech = block.getDb().getTech()"
    require(src.count(old) == 1, "Different OpenDB lookup")
    adapted = src.replace(old, b"tech = block.getTech()")
    require(hashlib.sha256(adapted).hexdigest() == GUIDE_DEV4, "Unexpected guide adaptation")
    return adapted


def adapt_guides(chip, evidence):
    """Only change the database lookup in the dev4 build copy."""
    before = fingerprint(chip)
    require(before == load(evidence / "flow-inputs.json"), "Different initial flow")
    old_inputs = evidence / "flow-inputs-before-guides.json"
    require(not old_inputs.exists(), "Existing guide preparation")
    path = chip / GUIDE
    path.write_bytes(guide_bytes(path))
    after = fingerprint(chip)
    require(after == before | {GUIDE: GUIDE_DEV4}, "Changed other flow inputs")
    (evidence / "flow-inputs.json").rename(old_inputs)
    dump(evidence / "flow-inputs.json", after)


def corner_bytes(plugin):
    """Use both changes from 92d4f51b while retaining AvoidSRAM and the hold reserve."""
    picked=HERE.parents[2]/PLUGIN
    require(digest(picked)==PLUGIN_PICK and digest(plugin)==PLUGIN_BASE,
            "Unexpected input to the corner patch")
    donor=picked.read_bytes()
    raw=plugin.read_bytes()
    anchor=b"from verif.layout.repair import plan, settings, verify_buffers\n"
    old=b"            step = cls(self.config, state)\n"
    start=donor.index(b"            config = self.config\n")
    end=donor.index(b"            directory = run /",start)
    result=raw.replace(anchor,b"import verif.layout.repair\n"+anchor).replace(old,donor[start:end])
    require(hashlib.sha256(result).hexdigest()==PLUGIN_STAGED,"Incorrect staged corner patch")
    return result


def corner_receipt():
    return dict(commit=CORNER_COMMIT,original=PLUGIN_BASE,staged=PLUGIN_STAGED,
                strength=STRENGTH_SOURCE,files=CORNER_FILES)


def check_corner(chip,evidence):
    before=load(evidence/"flow-inputs-before-corner.json")
    require(before.get(PLUGIN)==PLUGIN_BASE and not ({*CORNER_FILES,STRENGTH,SETUP}&before.keys()),
            "Different inputs before the corner patch")
    expected=before|CORNER_FILES|{PLUGIN:PLUGIN_STAGED,STRENGTH:STRENGTH_SOURCE}
    require(load(evidence/"corner.json")==corner_receipt() and
            load(evidence/"flow-inputs.json")==fingerprint(chip)==expected,
            "Different staged corner patch")


def add_corner(chip,evidence):
    before=fingerprint(chip)
    old=evidence/"flow-inputs-before-corner.json"
    receipt=evidence/"corner.json"
    require(before==load(evidence/"flow-inputs.json") and not old.exists() and not receipt.exists(),
            "Different or already adapted build")
    require(not (chip/SETUP).exists() and digest(chip/STRENGTH)==STRENGTH_SOURCE,
            "Need the original candidate sizing search")
    patched=corner_bytes(chip/PLUGIN)
    for key,sha in CORNER_FILES.items():
        require(not (chip/key).exists() and digest(HERE.parents[2]/key)==sha,
                "Different corner file "+key)
    tmp=chip/(PLUGIN+".new")
    with tmp.open("xb") as f:
        f.write(patched)
    for key in CORNER_FILES:
        shutil.copyfile(HERE.parents[2]/key,chip/key)
    tmp.replace(chip/PLUGIN)
    after=fingerprint(chip)
    require(after==before|CORNER_FILES|{PLUGIN:PLUGIN_STAGED,STRENGTH:STRENGTH_SOURCE},
            "Other layout input changed")
    (evidence/"flow-inputs.json").rename(old)
    dump(evidence/"flow-inputs.json",after)
    dump(receipt,corner_receipt())
    check_corner(chip,evidence)


def strength_bytes(path):
    """Only replace preparation of the original standalone STA session."""
    src=path.read_bytes()
    require(hashlib.sha256(src).hexdigest()==STRENGTH_SOURCE,"Different strength search")
    start=src.index(b"    setup = [line[2:]")
    end=src.index(b"proc slack {}",start)
    replacement=b'''    if __package__:
        from .strength_setup import setup
    else:
        from strength_setup import setup
    commands = setup(log, slow, nl, spef) + """
'''
    raw=src[:start]+replacement+src[end:]
    require(hashlib.sha256(raw).hexdigest()==STRENGTH_DEV4,"Unexpected STA command adaptation")
    return raw


def adapt_strength(chip,evidence):
    """Keep the original search, reference-slack assertion, chosen repairs and checks."""
    before=fingerprint(chip)
    require(CORNER not in before,"Do not mix the two timing readers")
    require(load(evidence/"flow-inputs.json")==before,"Different earlier inputs")
    old=evidence/"flow-inputs-before-strength.json"
    require(not old.exists() and not (chip/SETUP).exists(),"Existing STA preparation")
    new=strength_bytes(chip/STRENGTH)
    tmp=chip/(STRENGTH+".new")
    with tmp.open("xb") as f:
        f.write(new)
    shutil.copyfile(HERE/"strength_setup.py",chip/SETUP)
    tmp.replace(chip/STRENGTH)
    after=fingerprint(chip)
    require(after==before|{STRENGTH:STRENGTH_DEV4,SETUP:digest(HERE/"strength_setup.py")},
            "Changed other flow inputs")
    (evidence/"flow-inputs.json").rename(old)
    dump(evidence/"flow-inputs.json",after)


def adapt(chip, evidence=None, *, classify=False):
    """Only the build copy changes. Keep source identities and old test fixtures intact."""
    path = chip / "src/config.json"
    cfg = load(path)
    require(cfg["meta"]["substituting_steps"] == OLD, "Unknown input flow")
    for key, original in ORIGINAL.items():
        require(digest(chip / key) == original, "Unexpected input " + key)
    for key, value in UNCHANGED.items():
        require(digest(chip / key) == value, "Unexpected stripe step")
    for key in ("RUN_IRDROP_REPORT", "RUN_LVS", "ERROR_ON_PDN_VIOLATIONS", "ERROR_ON_ILLEGAL_OVERLAPS"):
        require(key not in cfg, "Unexpected input control " + key)
        cfg[key] = not (classify and key == "ERROR_ON_ILLEGAL_OVERLAPS")
    cfg["meta"]["substituting_steps"] = STEPS
    # The tool that merges the config assigns the submission clock.
    validate(dict(cfg, CLOCK_PERIOD=20.833333), classify=classify)
    cfg.pop("//", None)
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    for dest, src in FILES.items():
        shutil.copyfile(HERE / src, chip / dest)
    if evidence:
        dump(evidence / "toolchain.json", identify())
        dump(evidence / "flow-inputs.json", fingerprint(chip))


def verify(work, *, require_feedback=False):
    """Called on the original or independently reconstructed reports and final views."""
    from power import check
    evidence = work / "evidence"
    require(load(evidence / "toolchain.json") == identify(), "Different toolchain")
    require(load(evidence / "flow-inputs.json") == fingerprint(work / "chip"), "Altered flow input")
    if CORNER in load(evidence/"flow-inputs.json") or (evidence/"corner.json").exists():
        check_corner(work/"chip",evidence)
    config = load(evidence / "config_merged.json")
    require(bool(config.get("PL_SKIP_INITIAL_PLACEMENT"))==
            ("librelane_plugin_groups.py" in load(evidence/"flow-inputs.json")),
            "Mismatched placement plugin")
    classify = require_feedback or config["ERROR_ON_ILLEGAL_OVERLAPS"] is False
    validate(config, classify=classify)
    power = check(work, classify=classify)
    require(load(evidence / "power.json") == power, "Power or layout evidence changed")
    if classify:
        status = load(evidence / "collection.json")
        require(status.get("overlaps") == status.get("power") == 0 and
                digest(evidence / "overlaps.log") == power["overlap_review"]["log_sha256"],
                "Missing or mismatched extraction feedback check")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("adapt","guides","pins","kit","verify","config","groups","corner"))
    p.add_argument("path", nargs="?", type=Path)
    p.add_argument("--evidence", type=Path)
    a = p.parse_args()
    if a.action == "pins":
        profile = identify()
        print(profile["pdk"], profile["image"], profile["manifest"])
    elif a.action == "kit":
        print(json.dumps(kit(a.path), indent=2, sort_keys=True))
    elif a.action == "adapt":
        adapt(a.path, a.evidence, classify=True)
    elif a.action == "guides":
        adapt_guides(a.path, a.evidence)
    elif a.action=="groups":
        add_groups(a.path,a.evidence)
    elif a.action=="corner":
        add_corner(a.path,a.evidence)
    elif a.action == "verify":
        verify(a.path, require_feedback=True)
    else:
        validate(load(a.path), classify=True)
