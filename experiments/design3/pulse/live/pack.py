# SPDX-License-Identifier: Apache-2.0
"""Build the offline pulse link only after verifying the two independent simulations."""
from argparse import ArgumentParser
from base64 import b64encode
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
MODEL = "e6cf1f1d6306cc5b21d405fe5e865169f45860f1439a5483f6c0ff3e1061b84e"


def read(name):
    return (HERE/name).read_text(encoding="utf-8")


def page(model, captures, live):
    receipt = json.loads(live.read_bytes())
    if sha256(model).hexdigest()!=MODEL or receipt["module"]!=MODEL:
        raise ValueError("Expected the compiled E1 package")
    pair = subprocess.run(["node",HERE/"pair.cjs","pack",captures,live],stdout=subprocess.PIPE,check=True)
    source = json.loads(pair.stdout)
    source["model"] = b64encode(compress(model,mtime=0)).decode()
    source["modelHash"] = MODEL
    source["worker"] = "\n".join(read(k+".js") for k in ("line","chips","receive","worker"))
    parts = {
        "BUNDLE":json.dumps(source,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c"),
        "CSS":read("link.css"),"CLIENT":read("client.js")
    }
    result = read("link.html.in")
    for name,text in parts.items():
        token = "@"+name+"@"
        if result.count(token)!=1 or "</script" in text.lower():
            raise ValueError("Unexpected page content")
        result = result.replace(token,text)
    return result.encode()


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("module",type=Path)
    p.add_argument("receiver",type=Path)
    p.add_argument("result",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    content=page(a.module.read_bytes(),a.receiver,a.result)
    with a.out.open("xb") as f:
        f.write(content)
    print(sha256(content).hexdigest(),len(content),a.out)
