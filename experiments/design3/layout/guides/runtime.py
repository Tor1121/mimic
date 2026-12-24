# SPDX-License-Identifier: Apache-2.0
# stage.py appends this to the pinned standalone guide planner. No imports
# from the experiment checkout are needed in OpenROAD.
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


def file_hash(path):
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_audit(dest, report):
    # Publish the complete inventory atomically. Never replace prior evidence.
    data = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(mode="w", dir=dest.parent) as out:
        out.write(data)
        out.flush()
        os.fchmod(out.fileno(), 0o644)  # the host collecting a container's reports
        os.link(out.name, dest)


def box_coords(box):
    return box.xMin(), box.yMin(), box.xMax(), box.yMax()


def flag(value):
    if type(value) not in (bool, int) or value not in (0, 1):
        raise ValueError("Incomplete guide flags")
    return bool(value)


def guide_data(guide, box):
    return {"box": box, "layers": (guide.getLayer().getRoutingLevel(),
                                   guide.getViaLayer().getRoutingLevel()),
            "terminal": flag(guide.isConnectedToTerm()), "jumper": flag(guide.isJumper()),
            "congested": flag(guide.isCongested())}


def fingerprint(net):
    # Preserve multiplicity, including coincident guides with different flags.
    rows = [json.dumps(guide_data(g, box_coords(g.getBox())), sort_keys=True)
            for g in net.getGuides()]
    return sha256(json.dumps(sorted(rows)).encode()).hexdigest()


def inventory(block):
    sram, = (i for i in block.getInsts() if i.getMaster().isBlock())
    a, b, c, d = box_coords(sram.getBBox())
    grid = block.getGCellGrid()
    if grid is None:
        raise ValueError("No GCell grid. Use the repair input ODB after global routing")
    xs, ys = grid.getGridX(), grid.getGridY()
    if len(xs) < 2 or len(ys) < 2 or xs[-1] < c or ys[-1] < d:
        raise ValueError("Incomplete GCell grid")
    right = min(x for x in xs if x >= c)
    top = min(y for y in ys if y >= d)
    pitch = xs[1] - xs[0]
    if (xs[0] != 0 or ys[0] != 0 or not 0 <= a < pitch or not 0 <= b < pitch
            or right + 10*pitch >= xs[-1] or top + 16*pitch >= ys[-1]
            or any(v != i*pitch for axis in (xs, ys) for i, v in enumerate(axis[:-1]))):
        raise ValueError("Unsupported grid or SRAM location")
    geometry = dict(instance=sram.getName(), sram_box=(a, b, c, d),
                    dbu_per_micron=block.getDb().getTech().getDbUnitsPerMicron(),
                    right=right, top=top, pitch=pitch)
    counts = dict(outside=0, rim=0, detour=0, preserve=0, special=0, reject=0)
    names, records, allowed, frozen = set(), {}, [], {}
    guides = 0
    for net in block.getNets():
        name = net.getName()
        if not name or name in names:
            raise ValueError("Missing or duplicate net name")
        names.add(name)
        special = flag(net.isSpecial())
        kind = net.getSigType()
        if not isinstance(kind, str) or not kind:
            raise ValueError("Missing signal type")
        restricted = special or kind in ("POWER", "GROUND", "SUPPLY")
        rows = []
        for g in net.getGuides():
            guides += 1
            x, y, X, Y = box_coords(g.getBox())
            if x >= right or y >= top:
                continue
            row = guide_data(g, (x, y, X, Y))
            row["deep"] = x < c-pitch and y < d-pitch and X > a+pitch and Y > b+pitch
            rows.append(row)
        deep = any(row["deep"] for row in rows)
        protected = any(row["terminal"] or row["jumper"] for row in rows)
        if not rows:
            decision = "outside"
        elif restricted:
            decision = "reject" if deep else "special"
        elif protected:
            decision = "preserve"
        else:
            decision = "detour" if deep else "rim"
        if not (restricted or protected):
            allowed.append(net)
        counts[decision] += 1
        if rows:
            record = dict(kind=kind, special=special, action=decision, deep=deep,
                          iterms=sorted((t.getInst().getName(), t.getMTerm().getName())
                                        for t in net.getITerms()),
                          bterms=sorted(t.getName() for t in net.getBTerms()),
                          blocked=sorted(rows, key=lambda r: (r["box"], r["layers"],
                              r["terminal"], r["jumper"], r["congested"])))
            records[name] = record
            if protected or restricted:
                frozen[name] = net
                record["all_guides_sha256"] = fingerprint(net)
    if not guides or not names:
        raise ValueError("No global routing guides")
    return dict(geometry=geometry, counts=counts, net_count=len(names), guide_count=guides,
                records=records), allowed, frozen


class FilteredBlock:
    """Keep excluded nets out of both original passes, including nearby()."""
    def __init__(self, block, allowed):
        self.block = block
        self.allowed = tuple(allowed)

    def getNets(self):
        return self.allowed

    def __getattr__(self, name):
        return getattr(self.block, name)


def preflight(original, report):
    records, grid = report["records"], report["geometry"]
    rejected = sorted(k for k, r in records.items() if r["action"] == "reject")
    if rejected:
        raise ValueError(f"Deep special or supply nets: {rejected}")
    # The original loop would otherwise begin destroying guides before
    # discovering a bad crossing on a subsequent net.
    names = sorted(k for k, r in records.items() if r["action"] == "detour")
    for index, name in enumerate(names):
        shapes = [original.Guide(*r["layers"], *r["box"]) for r in records[name]["blocked"]]
        original.bridge(shapes, grid["right"], grid["top"], grid["pitch"], index)
    return len(names)


def run(original, source_hash, block, db, dest, inspect_only=False):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    report, allowed, frozen = inventory(block)
    report.update(original=source_hash, overlay=file_hash(Path(__file__)), input_odb=file_hash(db),
                  inspect_only=inspect_only)
    try:
        count = preflight(original, report)
        if not inspect_only:
            changed = original.detour(FilteredBlock(block, allowed))
            if changed != count:
                raise ValueError("Guide planner disagrees with the inventory")
        for name, net in frozen.items():
            if fingerprint(net) != report["records"][name]["all_guides_sha256"]:
                raise ValueError(f"Protected guide changed on {name}")
        report["status"] = "inspected" if inspect_only else "applied"
    except Exception as exc:
        report.update(status="refused", reason=str(exc))
        write_audit(dest, report)
        raise
    write_audit(dest, report)
    print("SRAM guide audit", report["status"], report["counts"], dest)


def main(original, source_hash):
    if sys.argv[1:2] == ["--inspect-only"]:
        # Use the same reader's Tech and Design API, without click_odb's
        # output writer. No script in the repair tree is imported here.
        db_name, expected, dest = sys.argv[2:]
        db = Path(db_name)
        if file_hash(db) != expected:
            raise ValueError("Input ODB digest mismatch")
        from openroad import Tech, Design
        tech = Tech()
        design = Design(tech)
        design.readDb(str(db))
        run(original, source_hash, tech.getDB().getChip().getBlock(), db, Path(dest), True)
        return

    import click
    from reader import click_odb

    @click.command()
    @click_odb
    def apply(reader, input_db):
        params = click.get_current_context().params
        if not params.get("output_odb") or params.get("output_def"):
            raise ValueError("Expected a single ODB output")
        out = Path(params["output_odb"])
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        run(original, source_hash, reader.block, Path(input_db), out.parent / "guide-audit.json")

    apply()
