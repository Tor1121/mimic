# SPDX-License-Identifier: Apache-2.0
"""Create the standalone two-chip bench from one fresh package.wasm."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

from inputs import HERE, blob, digest, stimulus


def text(name):
    return (HERE/name).read_text(encoding="utf-8")


def inline(data):
    return json.dumps(data, ensure_ascii=True, separators=(",",":")).replace("<","\\u003c")


def build(wasm, plan, sample, stream):
    worker = "\n".join(text(n+".js") for n in ("signals","clock","decode","worker"))
    payload = dict(model=blob(wasm),identity=digest(wasm),plan=plan,worker=worker,sample=sample,stream=stream)
    html = text("bench.html.in")
    for marker, data in (("STYLE",text("bench.css")),("CLIENT",text("client.js")),
                         ("BUNDLE",inline(payload))):
        if html.count("@"+marker+"@")!=1:
            raise ValueError("Template marker "+marker)
        html = html.replace("@"+marker+"@",data)
    return html.encode()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("wasm", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    plan = inline(stimulus())
    def record(file):
        task = subprocess.run(["node",str(HERE/file)],input=plan.encode(),
                              stdout=subprocess.PIPE,check=True)
        return json.loads(task.stdout)
    result = build(args.wasm.read_bytes(),plan,record("record.cjs"),record("record_stream.cjs"))
    with args.out.open("xb") as stream:
        stream.write(result)
    print(digest(result),args.out,len(result))


if __name__=="__main__":
    main()
