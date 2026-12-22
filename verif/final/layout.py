"""Extract routed signal nets from SG13CMOS5L GDS and compare pin graphs."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import igraph
import klayout.db as k

METAL = (8, 10, 30, 50)
VIAS = (19, 29, 49)
RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
TOP = "tt_um_tor1121_mimic"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def bridge(path, output):
    """Draw a Metal4 short on a copy, then let the normal reader reopen it."""
    layout = k.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    ports = {s.text.string: k.Point(s.text.x, s.text.y)
             for s in top.shapes(layout.layer(50, 25)).each()}
    top.shapes(layout.layer(50, 0)).insert(k.Box(ports["clk"], ports["rst_n"]).enlarged(100))
    layout.write(str(output))


def extract(path):
    layout = k.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    require(top.name == TOP and layout.dbu == 0.001, "unexpected top or grid")
    # Keep the SRAM abstract. Retain only its pin rectangles and labels.
    ram = layout.cell(RAM)
    ram.clear_insts()
    for layer in METAL + VIAS:
        shapes = ram.shapes(layout.layer(layer, 0))
        shapes.clear()
        shapes.insert(ram.shapes(layout.layer(layer, 2)))

    labels = {m: k.Texts() for m in METAL}
    pins = []
    cells = []

    def add(cell, trans):
        idx = len(cells)
        cells.append([cell.name, {}])
        for layer in METAL:
            for shape in cell.shapes(layout.layer(layer, 25)).each():
                text = shape.text
                name = text.string.replace("<", "[").replace(">", "]")
                if name in ("VDD", "VSS", "VDD!", "VSS!", "VDDARRAY!"):
                    continue
                point = trans * k.Point(text.x, text.y)
                labels[layer].insert(k.Text(str(len(pins)), point.x, point.y))
                pins.append((idx, name))

    add(top, k.Trans())
    for inst in top.each_inst():
        cell = inst.cell
        if cell.name.startswith("VIA_"):
            continue
        require(cell.name == RAM or cell.name.startswith("sg13cmos5l_"), cell.name)
        require(not inst.is_regular_array() and not inst.is_complex(), str(inst))
        add(cell, inst.trans)

    l2n = k.LayoutToNetlist(TOP, layout.dbu)
    layers = {}
    for m in METAL + VIAS:
        region = k.Region(top.begin_shapes_rec(layout.layer(m, 0))).merged()
        layers[m] = region
        l2n.register(region, str(m))
        l2n.connect(region)
    for layer, texts in labels.items():
        l2n.register(texts, f"labels{layer}")
        l2n.connect(layers[layer], texts)
    for lo, via, hi in zip(METAL, VIAS, METAL[1:]):
        l2n.connect(layers[lo], layers[via])
        l2n.connect(layers[via], layers[hi])
    l2n.extract_netlist()
    seen = set()
    for number, net in enumerate(l2n.netlist().top_circuit().each_net()):
        if not net.name:
            continue
        for token in net.name.split(","):
            idx, pin = pins[int(token)]
            seen.add(int(token))
            require(pin not in cells[idx][1], f"duplicate pin {idx} {pin}")
            cells[idx][1][pin] = number
    require(len(seen) == len(pins), f"unconnected labels {len(pins)-len(seen)}")
    ports = cells[0][1]
    for rail in ("VPWR", "VGND"):
        n = ports.pop(rail)
        require(all(n not in p.values() for _, p in cells), f"short to {rail}")
    return cells


def read_verilog(path):
    # Strict flat named-port subset emitted by the router. Vector connections
    # on the SRAM are concatenations in descending bit order.
    ports = {}
    cells = [[TOP, ports]]
    for statement in Path(path).read_text().split(";"):
        s = statement.strip()
        if s.startswith(("module " + TOP + " ", "wire ")) or s == "endmodule":
            continue
        decl = re.fullmatch(r"(input|output) (\[7:0\] )?(\w+)", s)
        if decl:
            for suffix in ([f"[{i}]" for i in range(8)] if decl[2] else [""]):
                ports[decl[3] + suffix] = decl[3] + suffix
            continue
        cell = re.fullmatch(r"(\w+)\s+\S+\s+\((.*)\)", s, re.S)
        require(cell, s[:120])
        pins = {}
        for conn in re.split(r",\s*(?=\.)", cell[2]) if cell[2] else []:
            m = re.fullmatch(r"\.(\w+)\(([^()]+)\)", conn)
            require(m, conn)
            nets = m[2].strip("{}").split(",")
            for i, net in enumerate(reversed(nets)):
                name = m[1] + (f"[{i}]" if len(nets) > 1 else "")
                require(name not in pins and net.strip(), conn)
                pins[name] = net.strip()
        # Clock-tree ballast omits the floating output in Verilog. Each
        # such output must still be an isolated net in the extracted graph.
        if re.match(r"sg13cmos5l_(inv|buf)_\d+ clkload\d+ ", s) and set(pins) == {"A"}:
            pins["Y" if "_inv_" in cell[1] else "X"] = ("open", len(cells))
        cells.append([cell[1], pins])
    return cells


def graph(cells, colors):
    vertices, edges, nets = [], [], {}

    def vertex(label):
        vertices.append(colors.setdefault(label, len(colors)))
        return len(vertices) - 1

    for kind, pins in cells:
        if not pins:
            require(re.fullmatch(r"sg13cmos5l_(fill|decap)_\d+", kind), kind)
            continue
        cell = vertex(("cell", kind))
        for pin, net in pins.items():
            if net not in nets:
                nets[net] = vertex("net")
            terminal = vertex(("pin", pin))
            edges.extend([(cell, terminal), (terminal, nets[net])])
    return igraph.Graph(len(vertices), edges), vertices, len(nets)


def compare(a, b):
    def inventory(cells):
        return Counter((kind, tuple(sorted(pins))) for kind, pins in cells)

    left, right = inventory(a), inventory(b)
    require(left == right, f"cell/pin mismatch {left-right} {right-left}")
    colors = {}
    g, gc, n = graph(a, colors)
    h, hc, m = graph(b, colors)
    require(n == m, f"net count mismatch {n} vs {m}")
    require(g.isomorphic_bliss(h, color1=gc, color2=hc), "connectivity mismatch")
    return f"{n} signal nets, {sum(bool(p) for _, p in a)-1} cells, {len(a[0][1])} ports"


if __name__ == "__main__":
    actual = extract(sys.argv[1])
    Path("extracted.json").write_text(json.dumps(actual))
    print(compare(actual, read_verilog(sys.argv[2])))
