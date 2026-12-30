"""Keep all real inputs available but deliberately omit the decoder binary."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

work = Path(sys.argv[1]).resolve()
held = Path(__file__).resolve().parent.parent
with TemporaryDirectory(dir=work) as tmp:
    tests = 'rtl_433_tests'
    (Path(tmp) / tests).symlink_to(work / 'judge' / tests, target_is_directory=True)
    for phase, script in [('first', 'judge5.py'), ('second', 'second5/judge5_second.py')]:
        p = subprocess.run([sys.executable, held / script, tmp, work / phase, 'acurite_th'],
                           capture_output=True, text=True)
        assert p.returncode and not p.stdout
        assert 'FileNotFoundError' in p.stderr and 'build/src/rtl_433' in p.stderr.splitlines()[-1]
        print(phase, 'acurite_th', 'missing rtl_433, exit', p.returncode, 'FileNotFoundError, no result')
