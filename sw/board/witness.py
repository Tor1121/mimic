"""A record of what ran: the first lines of a board script's printout say
which files were on the board, by their SHA-256, so that a printout kept
with the repository can be tied to the code that made it.

    >>> import witness
    >>> witness.files(("programs.py", "peer_demo.py"), print)
    sha256 5d0c1f0e9a3b7c42 programs.py
    sha256 91b7e3aa0c55d210 peer_demo.py

Sixteen hex digits of each are printed: enough to tell two versions of a
file apart, short enough to read. `sw/tests/test_witness.py` checks the
records in flow/fpga/de10_standard/witness/ against the repository.
"""
try:
    import hashlib
except ImportError:                 # MicroPython builds that name it differently
    import uhashlib as hashlib


def digest(path):
    """The first sixteen hex digits of a file's SHA-256, or None if the
    file is not there."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                block = f.read(512)
                if not block:
                    break
                h.update(block)
    except OSError:
        return None
    return "".join("%02x" % b for b in h.digest()[:8])


def files(names, log=print, root=""):
    """One line per file. `root`: where the files are, if not here (on a
    Pico they are in the top directory, which is "here")."""
    for name in names:
        d = digest(root + name)
        log("sha256 %s %s" % (d if d is not None else "(file not found)", name))
