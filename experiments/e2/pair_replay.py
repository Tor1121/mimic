#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Feed exactly the same recorder input to E1 and E2 in primary mode."""
import os
import subprocess
import sys

data = sys.stdin.buffer.read()
if not data or len(data) % 16:
    sys.exit("Empty or partial trace")
for binary in ("E1_SIM", "E2_SIM"):
    output = subprocess.check_output([os.environ[binary]], input=data)
    if output != f"{len(data)//16} clocks identical\n".encode():
        sys.exit("Wrong replay of " + binary)
sys.stdout.buffer.write(output)
