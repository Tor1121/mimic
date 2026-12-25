No full reproduction yet. All six demos ran. The remaining checks are in progress.

| Step and command | Seconds | Passed / failed / skipped | Evidence |
| --- | ---: | --- | --- |
| `git clone https://github.com/<owner>/mimic` | 4.86 | — | Full history, default tip 979dd1c1 |
| `cd mimic && git checkout --detach 49fe66de15e1633b7c4ee00e29d21606865d1d35` | 0.052 | — | Required pin. `git rev-parse HEAD:src` returned `b0841dcb7fb8258fb819c07806b8d01dd1a71741`, matching build 51821489180. |
| `cd sw && python3 examples/demos.py` | 20.73 | 6 / 0 / 0 | Six ok lines, about six seconds over the README estimate. |
| `python3 - < ../../uart.py` | 0.326 | — | README Python block verbatim. Inspected TX transitions in uart.vcd. |
| `cd .. && python3 -m venv ../mimic-venv` | 2.63 | — | Private environment created. |
| `source ../mimic-venv/bin/activate` | 0.005 | — | Activated in Bash. |
| `python3 -m pip install pytest` | 2.82 | — | Installed pytest 9.2.0. |
