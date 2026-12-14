# Run the web examples locally

From the repository root, use Python 3, Node 22 and npm with access to
the npm registry. Install Pyodide (Python for the browser) in a fresh
temporary directory. Build the page there, then test its examples in Node.

```sh
work=$(mktemp -d)
(cd "$work" && npm install pyodide@314.0.8)
python3 web/build.py "$work/site" --pyodide "$work/node_modules/pyodide"
node web/check.mjs "$work/site"
```

To view the page, run this in the same shell and open
[localhost:8000](http://localhost:8000/).

```sh
python3 -m http.server --bind 127.0.0.1 --directory "$work/site"
```

[The play job](../.github/workflows/gds.yaml) builds and tests the page.
[The Python tests](../sw/tests/test_web.py) also run the examples under
ordinary Python.
