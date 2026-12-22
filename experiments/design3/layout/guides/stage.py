# SPDX-License-Identifier: Apache-2.0
"""Build or verify a standalone read-only mount for the original ODB step."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ORIGINAL = "9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065"


def digest(data):
    return sha256(data).hexdigest()


def files(source):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected an original obstacle.py file")
    original = source.read_bytes()
    if digest(original) != ORIGINAL:
        raise ValueError("Unexpected original obstacle.py digest")
    runtime = (HERE / "runtime.py").read_bytes()
    # Reuse the exact definitions, replacing only the command-line entry.
    body, _ = original.split(b'if __name__ == "__main__":')
    entry = f'\n\nif __name__ == "__main__":\n    main(sys.modules[__name__], "{ORIGINAL}")\n'
    overlay = body + runtime + entry.encode()
    compile(overlay, "obstacle.py", "exec")
    manifest = {"original": ORIGINAL, "planner": digest(body), "runtime": digest(runtime),
                "generator": digest(Path(__file__).read_bytes()), "overlay": digest(overlay)}
    return {"obstacle.py": overlay, "manifest.json": (json.dumps(manifest, indent=2)+"\n").encode()}


def stage(source, dest, check=False):
    expected = files(source)
    if dest.is_symlink():
        raise ValueError("Refusing a symlink overlay directory")
    dest = dest.parent.resolve(strict=True) / dest.name
    if check:
        if {path.name for path in dest.iterdir()} != set(expected):
            raise ValueError("Incomplete or unexpected overlay contents")
        for name, data in expected.items():
            path = dest / name
            if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
                raise ValueError(f"Changed overlay file {name}")
    else:
        if dest.exists():
            raise FileExistsError(dest)
        if (HERE.parents[1] in dest.parents or ".git" in dest.parts
                or (source.parts[-3:] == ("verif", "layout", "obstacle.py")
                    and source.resolve().parents[2] in dest.parents)):
            raise ValueError("Use a scratch directory outside the chip and lab")
        with TemporaryDirectory(dir=dest.parent) as tmp:
            folder = Path(tmp)
            for name, data in expected.items():
                (folder / name).write_bytes(data)
            folder.rename(dest)
    return json.loads(expected["manifest.json"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--check", action="store_true")
    print(json.dumps(stage(**vars(p.parse_args())), indent=2))
