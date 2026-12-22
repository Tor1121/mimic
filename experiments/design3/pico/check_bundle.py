# SPDX-License-Identifier: Apache-2.0
"""Use synthetic transcripts only. Never open a serial port in a host check."""
import subprocess

import pytest

import probe


def synthetic():
    rows = ["D3I RP2040 1 20002927 125000000", "D3I Synthetic RP2040", "D3I Test firmware"]
    for tag, expected, width in (("D3", probe.main.predictions(), 3),
                                  ("D3S", probe.status.predictions(), 2),
                                  ("D3E", probe.edges.predictions(), 3)):
        rows.append(f"{tag} RP2040 1")
        for i, (key, value) in enumerate(expected.items(), 1):
            values = value if isinstance(value, tuple) else (value,)
            data = " ".join(f"{v:08x}" for v in values)
            rows.append(f"{tag} {i:0{width}d} {key} {data}")
        rows.append(f"{tag} END {len(expected):0{width}d}")
    rows.append("D3T RP2040 1")
    rows.extend(f"D3T {i:02d} 0 8 9 8 9" for i in range(16))
    rows.append("D3T END 16")
    return ("\r\n".join(rows) + "\r\n").encode()


def test_capture(tmp_path, monkeypatch, capsys):
    root = tmp_path / "new capture"
    data = synthetic()

    def run(cmd, stdout, stderr, timeout):
        expected = ["test-only", "connect", "unused"]
        for i, file in enumerate(probe.SCRIPTS):
            if i >= 2:
                expected += ["+", "soft-reset"]
            expected += ["+", "run", str(root / file)]
            assert (root / file).is_file()
        assert cmd == expected
        stdout.write(data)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(probe.shutil, "which", lambda name: "test-only")
    monkeypatch.setattr(probe.subprocess, "run", run)
    probe.capture(root, "unused")
    with pytest.raises(FileExistsError):
        probe.capture(root, "unused")
    raw = root / "raw.txt"
    assert raw.read_bytes() == data
    assert probe.check(root) == 0
    assert "same offset" in capsys.readouterr().out
    raw.write_bytes(data.replace(b"hold-mov 00000002", b"hold-mov 00000003"))
    with pytest.raises(ValueError, match="changed"):
        probe.check(root)
    (root / "SHA256SUMS").write_text(probe.digest(root))
    assert probe.check(root) == 1
    assert "hold-mov  predicted 00000002  observed 00000003" in capsys.readouterr().out
    for broken in (data[:-18], data + b"extra\r\n", data.replace(b"20002927", b"20003927"),
                   data.replace(b"0 8 9 8 9", b"0 8 9 7 9", 1)):
        raw.write_bytes(broken)
        (root / "SHA256SUMS").write_text(probe.digest(root))
        with pytest.raises(ValueError):
            probe.check(root)
        capsys.readouterr()


def test_timeout(tmp_path, monkeypatch):
    root = tmp_path / "interrupted"

    def interrupt(cmd, stdout, stderr, timeout):
        stdout.write(b"partial")
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(probe.shutil, "which", lambda name: "test-only")
    monkeypatch.setattr(probe.subprocess, "run", interrupt)
    with pytest.raises(subprocess.TimeoutExpired):
        probe.capture(root, "unused")
    assert (root / "raw.txt").read_bytes() == b"partial"
    assert (root / "SHA256SUMS").read_text() == probe.digest(root)
    with pytest.raises(ValueError):
        probe.check(root)


@pytest.mark.parametrize("immediate", (False, True))
def test_interruptions(tmp_path, monkeypatch, capsys, immediate):
    root = tmp_path / "extended"
    base, timing = synthetic().split(b"D3T RP2040")
    rows = ["D3X RP2040 1"]
    for i, (key, value) in enumerate(probe.force.predictions(immediate).items(), 1):
        rows.append(f"D3X {i:03d} {key} {value:08x}")
    assert len(rows) == 63
    rows += ["D3X END 062", ""]
    data = base + "\r\n".join(rows).encode() + b"D3T RP2040" + timing

    def run(cmd, stdout, stderr, timeout):
        assert str(root / probe.EXTRA) in cmd
        assert cmd.count("soft-reset") == 4
        stdout.write(data)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(probe.shutil, "which", lambda name: "test-only")
    monkeypatch.setattr(probe.subprocess, "run", run)
    probe.capture(root, "unused", interruptions=True)
    assert probe.check(root) == 0
    expect = "next-clock issue 21, direct issue 0" if immediate else "next-clock issue 0, direct issue 21"
    assert expect in capsys.readouterr().out
    (root / "raw.txt").write_bytes(data.replace(b"nop-blocked 80000000", b"nop-blocked 00000000"))
    (root / "SHA256SUMS").write_text(probe.digest(root))
    assert probe.check(root) == 1
    assert "nop-blocked" in capsys.readouterr().out
