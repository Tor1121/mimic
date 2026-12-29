# The website

[front/](front/index.html) is the first page of the
[website](https://tor1121.github.io/mimic/). Everything it draws is in
`front/data.json`, which [make.py](front/make.py) computes with the chip's
model and copies from the readings of a real Pico. [Its
test](../sw/tests/test_front_page.py) computes a part again and compares. The
[website workflow](../.github/workflows/website.yaml) publishes all pages in a
few minutes, with the layout of a build that already passed.

## The page that runs the model in a browser

`index.html` and `worker.js` are the page. `runner.py` is the only Python
written for it: it hands the boxes of the page to the assembler, the model
and the host library in `sw/mimic`, which are used as they are. `presets/`
holds the examples (their programs are files of `sw/examples`).

### Build it and test it on your own computer

From the repository root, use Python 3, Node 22 and npm with access to
the npm registry. Install Pyodide (Python for the browser) in a fresh
temporary directory. Build the page there, then test its examples in Node.

```sh
work=$(mktemp -d)
(cd "$work" && npm install pyodide@314.0.8)
python3 web/build.py "$work/site" --pyodide "$work/node_modules/pyodide"
node web/check.mjs "$work/site"
```

The last line runs every example under the page's own Python without a
browser. [Software checks](../sw/tests/test_web.py) exercise the runner
and scan the page and worker for external loads. Neither command observes
network traffic in a browser. Keep this shell open because it holds `$work`.
Only the package installation changes directory inside parentheses.
To look at the page, run this in the same shell and open
[localhost:8000](http://localhost:8000/).

```sh
python3 -m http.server --bind 127.0.0.1 --directory "$work/site"
```

[The play job](../.github/workflows/gds.yaml) of the build workflow does
this on main after the viewer job. Branch builds skip it. The
workflow allows this job to fail, so check its output separately. [The Python tests](../sw/tests/test_web.py) run `runner.py`
under ordinary Python.

Pyodide (Python compiled to WebAssembly, MPL-2.0) is copied into the
published page from its npm package; it is not kept in this repository.
