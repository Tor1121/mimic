"""An independent description of one instruction. Generate the SAT reference too."""


# Each entry states which condition selects the second destination and
# which other action the instruction performs. A negative destination
# means a clock wait, with the watchdog still active.
OPS = [
    ("cs", 1, 0, ""),               # 0, idle
    ("", 2, 2, "start"),
    ("", 3, 3, "ones"),
    ("sck", 4, -1, ""),
    ("", 5, 5, "drive"),
    ("", 6, 6, "y0"),
    ("sck", -1, 7, ""),
    ("", 8, 8, "sample"),
    ("", 9, 9, "shift"),
    ("x", 10, 2, "dec_x"),
    ("available", 11, 25, ""),
    ("", 12, 12, "last"),           # 11, fifth word stays in the shift register
    ("", 13, 13, "y1"),
    ("sck", 14, -1, ""),
    ("", 15, 15, "x2"),
    ("", 21, 21, ""),
    ("cs", 17, 24, ""),             # 16, check select on timeout
    ("y", 6, 18, ""),
    ("different", 19, 3, ""),
    ("", 20, 20, "dec_y"),
    ("y", 12, 21, ""),
    ("", 22, 22, "y2"),
    ("sck", -1, 23, ""),
    ("", 23, 23, "release"),
    ("", 24, 24, "release"),
    ("", 26, 26, "push"),
    ("", 2, 2, "x31"),
]


def generate():
    """Emit a case for a comparison with the actual machine, including data."""
    actions = {
        "": "",
        "start": "nx = 31; oe = 1;",
        "x31": "nx = 31;",
        "x2": "nx = 2;",
        "y0": "ny = 0;",
        "y1": "ny = 1;",
        "y2": "ny = 2;",
        "dec_x": "nx = x - 1;",
        "dec_y": "ny = y - 1;",
        "drive": "drive = 1;",
        "sample": "ni = {isr[30:0], mosi}; nic = inc(ic);",
        "shift": "no = osr << 1; noc = inc(oc);",
        "ones": "ny = 32'hffffffff;",
        "push": "push = 1; ni = 0; nic = 0;",
        "last": "nx = 1; release_pin = 1;",
        "release": "release_pin = 1;",
    }
    lines = []
    for pc, (cond, a, b, effect) in enumerate(OPS):
        paths = [("wait_here = 1;" if v < 0 else f"npc = {v};") for v in (a, b)]
        if cond:
            rule = f"if ({cond} != 0) {paths[1]} else {paths[0]}"
        else:
            assert paths[0] == paths[1]
            rule = paths[0]
        lines.append(f"{pc}: begin {rule} {actions[effect]} end")
    return "\n".join(lines) + "\n"
