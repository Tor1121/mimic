"""Mimic: toolchain and reference model for the Mimic protocol-emulator chip."""
__version__ = "0.1.0"

# MicroPython has no TimeoutError, and a name that is not there is only
# missed when it is needed: on the board, the first time something really
# timed out. (It did: sw/board/talk_demo.py on a Pico, December 8.)
import builtins

if not hasattr(builtins, "TimeoutError"):
    class _TimeoutError(OSError):
        pass
    builtins.TimeoutError = _TimeoutError
