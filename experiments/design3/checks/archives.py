# SPDX-License-Identifier: Apache-2.0
"""Extract a named set of workflow artifacts by ID and SHA-256, into a fresh tree."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import re
import stat
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def require(value, reason):
    if not value:
        raise ValueError(reason)


def validate(rows):
    require(isinstance(rows, list) and rows, "Empty manifest")
    revisions = {}
    for row in rows:
        for field in ("run", "id", "bytes"):
            require(type(row[field]) is int and row[field] > 0, "Invalid " + field)
        for field, count in (("head", 40), ("sha256", 64)):
            require(re.fullmatch("[a-f0-9]{%d}" % count, row[field]), "Invalid " + field)
        require(re.fullmatch(r"[A-Za-z0-9_-]+", row["name"]), "Invalid archive name")
        folder = row["folder"]
        require(re.fullmatch(r"[a-z0-9_-]+(/[a-z0-9_-]+)?", folder), "Invalid folder")
        require(revisions.setdefault(row["run"], row["head"]) == row["head"],
                "Two commits for the same run")
    for field in ("id", "folder", "name"):
        require(len(set(r[field] for r in rows)) == len(rows), "Duplicate " + field)
    folders = {r["folder"] for r in rows}
    for folder in folders:
        require(str(Path(folder).parent) not in folders, "Overlapping folders")
    return {r["folder"]: r for r in rows}


def unpack(row, archive, dest):
    require(archive.stat().st_size == row["bytes"], "Different archive length")
    with archive.open("rb") as raw:
        require(file_digest(raw, "sha256").hexdigest() == row["sha256"], "Different ZIP digest")
        raw.seek(0)
        with ZipFile(raw) as data:
            names = set()
            for item in data.infolist():
                name = item.filename
                parts = name.removesuffix("/").split("/")
                require(not {"", ".", ".."}.intersection(parts) and "\\" not in name
                        and ":" not in name and name == item.orig_filename, "Invalid member path")
                require(not stat.S_ISLNK(item.external_attr >> 16), "Unexpected symlink")
                require(name not in names, "Duplicate ZIP member")
                names.add(name)
            require(any(not n.endswith("/") for n in names), "Empty archive")
            dest.mkdir(parents=True)
            data.extractall(dest)


def restore(rows, dest, selected, cache, fetch):
    items = validate(rows)
    selected = selected or list(items)
    require(len(set(selected)) == len(selected) and set(selected) <= set(items),
            "Repeated or unknown folder")
    require(not dest.exists(), "Destination exists")
    with TemporaryDirectory(dir=dest.parent) as work:
        temporary = Path(work)
        for folder in selected:
            row = items[folder]
            archive = cache/(row["name"] + ".zip")
            if fetch and not archive.is_file():
                archive = temporary/(str(row["id"]) + ".zip")
                with archive.open("xb") as out:
                    subprocess.run(["gh", "api", f"repos/Tor1121/mimic/actions/artifacts/{row['id']}/zip"],
                                   check=True, stdout=out)
            unpack(row, archive, temporary/"results"/folder)
        (temporary/"results").rename(dest)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("dest", type=Path, help="New directory, with existing parent")
    p.add_argument("folders", nargs="*", help="Optional subset of exact folder names")
    p.add_argument("--cache", type=Path, default=Path.cwd(), help="Local original ZIPs")
    p.add_argument("--fetch", action="store_true", help="Use gh for missing files while available")
    args = p.parse_args()
    restore(json.loads(args.manifest.read_bytes()), args.dest, args.folders, args.cache, args.fetch)
