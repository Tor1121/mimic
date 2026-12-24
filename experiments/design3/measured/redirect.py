# SPDX-License-Identifier: Apache-2.0
"""E2 must be exactly E1 with the abandoned delay set to zero on a measured timeout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from prove_off import cut, match, port
from stage import spec


def run(root, name, script):
    (root/(name+".ys")).write_text(script)
    log=root/(name+".log")
    with log.open("wb") as out:
        subprocess.run(["yosys","-Q","-T",name+".ys"],cwd=root,check=True,
                       stdout=out,stderr=subprocess.STDOUT)
    return log.read_text().splitlines()


def design(root, sm, variant):
    folder=root/variant
    folder.mkdir()
    tree=spec(variant)["src"]
    for name in ["mimic_sm.v","mimic_regs.vh"]:
        source=subprocess.check_output(["git","show",tree+":"+name],cwd=LAB)
        (folder/name).write_bytes(source)
    run(folder,"read",f"""read_verilog mimic_sm.v
chparam -set SM_ID {sm} -set MRX {int(sm==0)} -set SUPPORT_COMPAT 1 mimic_sm
hierarchy -check -top mimic_sm
proc
flatten
opt_clean
check -assert
rename mimic_sm mimic_core
write_json machine.json
""")
    return cut(folder/"machine.json")


def prove(out, sm):
    root=out/f"sm{sm}"
    root.mkdir()
    old, new = [design(root,sm,name) for name in ("e1","e2")]
    pairs=match(old,new)
    assert len(pairs)==len(new[1]) and len(pairs)>250
    def bits(mod,name):
        return mod["netnames"][name]["bits"]
    a, b=old[0],new[0]
    names="delay pc phase exec_valid forced wait_index exec_instr".split()
    q=[v for n in names for v in bits(a,n)]
    assert len(q)==len(set(q))==32
    assert [pairs[j] for j in q]==[v for n in names for v in bits(b,n)]
    q+=sorted(set(pairs)-set(q))
    for unit,order in ((old,q),(new,[pairs[j] for j in q])):
        m,storage,_=unit
        port(m,"s0","input",order)
        port(m,"s1","output",[storage[j][0] for j in order])
        port(m,"divider_tick","output",bits(m,"tick"))
    assert a["ports"].keys()==b["ports"].keys()
    inputs=[]
    wires=[]
    first=[]
    second=[]
    equality=[]
    for name,item in a["ports"].items():
        other=b["ports"][name]
        n=len(item["bits"])
        assert len(other["bits"])==n and item["direction"]==other["direction"]
        if item["direction"]=="input":
            inputs.append(f"input [{n-1}:0] {name}")
            first.append(f".{name}({name})")
            second.append(first[-1])
        else:
            assert item["direction"]=="output"
            wires.append(f"wire [{n-1}:0] a_{name}, b_{name};")
            first.append(f".{name}(a_{name})")
            second.append(f".{name}(b_{name})")
            if name!="s1":
                equality.append(f"(a_{name} == b_{name})")
    code=["module transition(",
          ",\n".join(inputs+["output correct, poll, force_wait, released, identical"])+");",
          *wires, "before_sm a("+", ".join(first)+");",
          "after_sm b("+", ".join(second)+");",
          "wire redirect = pio_options[2] && a_wdt_fire;",
          "wire outputs = "+" &&\n".join(equality)+";",
          "wire [4:0] want = redirect ? 5'd0 : a_s1[4:0];",
          "assign identical = a_s1 == b_s1;",
          "wire states = (a_s1 >> 5 == b_s1 >> 5) && b_s1[4:0] == want;",
          # A new force written on this exact clock can refill the slot.
          "wire vector_ok = !redirect || restart || (b_s1[9:5] == cfg_extctrl[21:17] &&",
          "                 !b_s1[10] && (force_valid || b_s1[12:11] == 0));",
          "wire polling = pio_options[2] && !s0[12] && s0[10] && en && a_divider_tick;",
          "wire selected = irq[s0[15:13]];",
          "wire clear_tick = polling && !restart && !selected;",
          "wire release_ok = !clear_tick || (!a_wdt_fire && !b_s1[10] && b_s1[9:0] == s0[9:0]);",
          "wire blocked = polling && !restart && selected && !a_wdt_fire;",
          "wire retention = !blocked || (b_s1[10:0] == s0[10:0] && b_s1[15:13] == s0[15:13]);",
          "assign correct = outputs && states && vector_ok && release_ok && retention;",
          "wire late = redirect && !restart && !force_valid && s0[4:0] == 31;",
          "assign poll = late && polling && !s0[11];",
          "assign force_wait = late && s0[12] && s0[11] && !en && s0[31:16] == 16'h20c4 && irq == 8'h40;",
          "assign released = clear_tick && !force_valid && s0[4:0] == 31 && s0[15:13] == 4 && irq == 8'hef;",
          "endmodule"]
    module="\n".join(code)+"\n"
    (root/"transition.v").write_text(module)
    (root/"cores.json").write_text(json.dumps({"modules":{"before_sm":a,"after_sm":b}}))
    for fill in ("zero","one"):
        log=run(root,fill,f"""read_json cores.json
read_verilog transition.v
hierarchy -check -top transition
proc
flatten
check -assert
setundef -{fill}
opt -full
sat -set rst_n 1 -prove correct 1 -verify
sat -set rst_n 1 -set poll 1 -prove identical 1 -falsify
sat -set rst_n 1 -set force_wait 1 -prove identical 1 -falsify
sat -set rst_n 1 -set released 1 -prove identical 0 -falsify
""")
        results=[s.split()[-1] for s in log if s.startswith("SAT proof finished")]
        assert results==["SUCCESS!","FAIL!","FAIL!","FAIL!"], results
        print("SM",sm,fill,"identical outside measured redirect, all three witnesses reached",flush=True)
    return dict(state=len(q),outputs=len(equality)-1,proof=sha256(module.encode()).hexdigest(),
                fills=["zero","one"],witnesses_per_fill=["poll","forced WAIT 1 IRQ4 with IRQ6 high",
                                                         "release IRQ4 with all others high"])


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--sm",nargs="+",choices=range(4),type=int,default=list(range(4)))
    args=p.parse_args()
    base=args.out.resolve()
    base.mkdir()
    data={key:spec(key)["src"] for key in ("e1","e2")}
    data["machines"]={sm:prove(base,sm) for sm in args.sm}
    (base/"proof.json").write_text(json.dumps(data,indent=2)+"\n")
