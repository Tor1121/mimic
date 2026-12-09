// The page's worker: Python (Pyodide) with this repository's model in it.
// Everything it loads comes from the page's own folder.
import { loadPyodide } from "./pyodide/pyodide.mjs";

let runner = null;

async function boot() {
  const py = await loadPyodide({ indexURL: new URL("./pyodide/", import.meta.url).href });
  const zip = await (await fetch(new URL("./mimic.zip", import.meta.url))).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/mimic" });
  py.runPython('import sys\nsys.path.insert(0, "/mimic/web")');
  runner = py.pyimport("runner");
  runner.progress = (n) => postMessage({ type: "progress", clocks: n });
  postMessage({
    type: "ready",
    presets: JSON.parse(runner.presets_json()),
    python: py.runPython("import sys\nsys.version.split()[0]"),
  });
}

onmessage = (ev) => {
  const m = ev.data;
  let result;
  const t0 = performance.now();
  try {
    if (m.type === "run") result = JSON.parse(runner.run_json(m.source, m.script));
    else if (m.type === "demo") result = JSON.parse(runner.demo_json(m.name));
    else if (m.type === "vcd") { postMessage({ type: "vcd", text: runner.vcd() }); return; }
    else return;
  } catch (e) {
    result = { ok: false, out: "", rows: [], spans: [], clocks: 0, samples: 0, clk_hz: 40e6,
               error: { where: "page", line: null, message: String(e) } };
  }
  result.seconds = (performance.now() - t0) / 1000;
  postMessage({ type: "result", result });
};

boot().catch((e) => postMessage({ type: "failed", message: String(e) }));
