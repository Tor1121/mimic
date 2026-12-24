# SPDX-License-Identifier: Apache-2.0
"""Generate a separate VPI build input and redirect the loader of a private image."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
SOURCE = "fc3424187506a59258148adb15ed98e88c24e3c25d4a9df2c4b602bfa54067cc"


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def indexed(source, stride):
    require(0 < stride <= 65536, "Bad stride")
    require(sha256(source).hexdigest() == SOURCE, "Unexpected SDF reader")
    text = source.decode()
    additions = f"#define D3_AUDIT_STRIDE {stride}\n" + (HERE / "lookup.h").read_text()
    call = "sdf_process_file(sdf_fd, fname);"
    inject = "void sdf_warn_file_line"
    for old, new in (
        ("find_scope(scope, buffer)", "d3_name(scope, buffer, 0)"),
        ("find_scope(scope, src)", "d3_name(scope, src, 0)"),
        ("vpi_handle_by_name(token, scope)", "d3_name(scope, token, 1)"),
        (call, "d3_begin();\n      " + call + "\n      d3_end();"),
        (inject, additions + "\n" + inject),
    ):
        require(text.count(old) == 1, "Reader changed")
        text = text.replace(old, new)
    return text.encode()


DIRECTIVE = re.compile(rb'^:vpi_module "(?:[^"\n]*/)?system\.vpi";$', re.M)


def redirect(image, library):
    """Keep instructions, stimulus, time precision and all other plugins identical."""
    require(library.is_file(), "Missing built library")
    name = str(library.resolve())
    require(re.fullmatch(r"[/a-zA-Z0-9_.+-]+", name), "Use a simple absolute plugin path")
    matches = list(DIRECTIVE.finditer(image))
    require(len(matches) == 1 and matches[0].start() < 1024, "Expected one system.vpi")
    m = matches[0]
    new = b':vpi_module "' + name.encode() + b'";'
    require(new != m[0], "Use a private plugin")
    return image[:m.start()] + new + image[m.end():]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    choices = p.add_mutually_exclusive_group(required=True)
    choices.add_argument("--library", type=Path, help="refer to this VPI library in a private image")
    choices.add_argument("--stride", type=int, help="generate lookup code with this audit stride")
    args = p.parse_args()
    raw = args.input.read_bytes()
    result = redirect(raw, args.library) if args.library else indexed(raw, args.stride)
    with args.output.open("xb") as f:
        f.write(result)
