// Runs every example of the page under Pyodide in Node, from a built folder:
//
//     node web/check.mjs OUT
//
// The same Python, the same archive and the same Pyodide files as the page
// uses; only the browser is missing. Stops with an error if an example does
// not end well.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const out = path.resolve(process.argv[2] || ".");
const { loadPyodide } = await import(pathToFileURL(path.join(out, "pyodide", "pyodide.mjs")).href);
const py = await loadPyodide({ indexURL: path.join(out, "pyodide") + path.sep });
py.unpackArchive(new Uint8Array(fs.readFileSync(path.join(out, "mimic.zip"))).buffer, "zip", { extractDir: "/mimic" });
py.runPython('import sys\nsys.path.insert(0, "/mimic/web")');
const runner = py.pyimport("runner");
let bad = 0;
for (const p of JSON.parse(runner.presets_json())) {
  const t = Date.now();
  const r = JSON.parse(p.demo ? runner.demo_json(p.demo) : runner.run_json(p.source, p.script));
  const good = r.ok && !r.error && !r.note && r.rows.length > 0 && r.out.trim().length > 0;
  if (!good) bad++;
  console.log((good ? "ok   " : "FAIL ") + p.id.padEnd(14) + String(r.clocks).padStart(7) + " clocks  " +
              ((Date.now() - t) / 1000).toFixed(1) + " s" + (r.error ? "  " + r.error.message : ""));
}
if (runner.vcd().length < 100) { console.log("FAIL no waveform file"); bad++; }
process.exit(bad ? 1 : 0);
