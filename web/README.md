# The page that runs the model in a browser

`index.html` and `worker.js` are the page. `runner.py` is the only Python
written for it: it hands the boxes of the page to the assembler, the model
and the host library in `sw/mimic`, which are used as they are. `presets/`
holds the examples (their programs are files of `sw/examples`).

To look at it on your own computer:

    mkdir /tmp/pyo && (cd /tmp/pyo && npm install pyodide@314.0.8)
    python3 web/build.py /tmp/site --pyodide /tmp/pyo/node_modules/pyodide
    python3 -m http.server --directory /tmp/site        # then open http://localhost:8000

`node web/check.mjs /tmp/site` runs every example under the page's own
Python without a browser. `sw/tests/test_web.py` runs `runner.py` under
ordinary Python. The build workflow publishes the page beside the layout
viewer (job `play` in `.github/workflows/gds.yaml`).

Pyodide (Python compiled to WebAssembly, MPL-2.0) is copied into the
published page from its npm package; it is not kept in this repository.
