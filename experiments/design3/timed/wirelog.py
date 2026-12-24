# SPDX-License-Identifier: Apache-2.0
"""Pair raw SDF wires with verbose Icarus records, including aliases, bits and delay indices."""
from hashlib import sha256
import re


def require(ok, message):
    if not ok:
        raise ValueError(message)


class WireLog:
    """Walk both files in source order without materializing the verbose simulator log."""
    def __init__(self, log, aliases, corner):
        self.log = log
        self.alias = {value: key for key, value in aliases.items()}
        self.side = {"fast": 0, "slow": -1}[corner]
        self.digest = sha256()
        self.events = self._events()
        self.wires = self.assignments = self.last_line = 0

    def _events(self):
        pattern = re.compile(rb"SDF INFO: trial\.sdf:(\d+): (.+)")
        for line in self.log:
            self.digest.update(line)
            if not any(label in line for label in (b"INTERCONNECT", b"vpiInterModPath",
                                                    b"Substituting vpiPort", b"Putting delay:")):
                continue
            match = pattern.fullmatch(line.rstrip())
            require(match, f"Malformed wire record {line[:160]!r}")
            yield int(match[1]), match[2].decode("ascii")

    def _port(self, raw):
        label, dot, name = raw.rpartition(".")
        found = re.fullmatch(r"(\w+)(?:\[(\d+)\])?", name)
        require(found, "Unsupported SDF pin " + raw)
        port = self.alias.get(label, label) + dot + found[1]
        return f"{port} index = {found[2] or '0'}", found[2] is not None

    def _expect(self, number, action):
        seen = next(self.events, None)
        require(seen == (number, action), f"At SDF line {number} expected {action}, got {seen}")

    def wire(self, number, src, dst, values):
        a, bus1 = self._port(src)
        b, bus2 = self._port(dst)
        self._expect(number, f"INTERCONNECT with port1 = {a}, port2 = {b}")
        allowed = {f"Substituting vpiPort with vpiPortBit for port{i}"
                   for i, bus in enumerate((bus1, bus2), 1) if bus}
        seen = next(self.events, None)
        while seen and seen[0] == number and seen[1] in allowed:
            allowed.remove(seen[1])
            seen = next(self.events, None)
        require(seen == (number, "Created a vpiInterModPath"),
                f"Missing path creation at SDF line {number}, got {seen}")
        require(len(values) in (1, 2), f"Unexpected delay count at SDF line {number}")
        for index, raw in enumerate(values):
            value = float(raw.strip("()").split(":")[self.side] or "0")
            self._expect(number, f"Putting delay: {value:.6f} for index {index}")
            self.assignments += 1
        self.wires += 1
        self.last_line = number

    def finish(self):
        require(self.wires, "No wire records")
        for line, action in self.events:
            # Verbose model path assignments outside the wire section are
            # checked by the separate specify-path reader in the simulation.
            require(line > self.last_line and action.startswith("Putting delay:"),
                    f"Extra wire record at SDF line {line}")
        return self.digest.hexdigest()
