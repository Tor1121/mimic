# SPDX-License-Identifier: Apache-2.0
"""The first detailed pass is diagnostic only. Watch only its own database."""
import gzip
from hashlib import sha256
import pytest
import probe_first as p


def event(name, mask=8, wd=2):
    data = name + b"\0" * (16 - len(name)%16)
    return p.HEADER.pack(wd, mask, 0, len(data)) + data


def test_close_write():
    name = b"test.odb"
    other = event(name+b".tmp") + event(b"test.drc")
    assert not p.closed(other+event(name,256), 2, name)
    assert p.closed(other+event(name), 2, name)
    for payload in (event(name)[:-1],event(name,8,3),event(name,0x400),event(name,0x4000)):
        with pytest.raises(ValueError):
            p.closed(payload, 2, name)


def test_late_observer(tmp_path):
    path = tmp_path/"test.odb"
    path.write_bytes(b"still writing")
    with pytest.raises(ValueError,match="before"):
        p.wait_for_db(path)


def setup():
    return dict(PDK="ihp-sg13cmos5l", CLOCK_PERIOD=20.833333, RT_MIN_LAYER="Metal2",
                RT_MAX_LAYER="Metal4", GRT_OVERFLOW_ITERS=50, DRT_OPT_ITERS=60,
                DRT_ANTENNA_REPAIR_ITERS=6, DESIGN_NAME="example", PDK_ROOT="/p/"+p.PDK,
                CTS_APPLY_NDR="none", PL_TARGET_DENSITY_PCT=49, RUN_IRDROP_REPORT=True,
                RUN_ANTENNA_REPAIR=True, ERROR_ON_ILLEGAL_OVERLAPS=False)


@pytest.mark.parametrize("key",list(setup()))
def test_wrong_flow(key):
    cfg = setup()
    p.check_config(cfg,cfg,"ndr-none")
    p.check_config(dict(cfg,CTS_APPLY_NDR="half"),cfg,"original")
    with pytest.raises(ValueError):
        p.check_config(cfg|{key:None},cfg,"ndr-none")
    with pytest.raises(ValueError):
        p.check_config(cfg,cfg,"original")


def test_keep_only_first(tmp_path):
    src = tmp_path/"run"/"drt-run-0"
    src.mkdir(parents=True)
    files = dict(odb=src/"test.odb", drc=src/"test.drc")
    files["odb"].write_bytes(bytes(range(256))*4113)
    files["drc"].touch()
    copy = tmp_path/"saved"
    saved = p.save(files,copy)
    for key,path in files.items():
        data = path.read_bytes()
        assert gzip.decompress((copy/(key+".gz")).read_bytes()) == data
        assert saved[key] == dict(bytes=len(data),sha256=sha256(data).hexdigest(),source=str(path))
    with pytest.raises(FileExistsError):
        p.save(files,copy)
