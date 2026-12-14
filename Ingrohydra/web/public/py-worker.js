// Worker que corre el cálculo de Ingrohydra (Python, vía Pyodide) sin trabar la pantalla.
// Mensajes: {id, fn, args} -> {id, resultado} | {id, error}. Al arrancar avisa {listo: true} o {falloArranque}.
/* global importScripts, loadPyodide */
importScripts('pyodide/pyodide.js');

let api = null;
const arranque = (async () => {
  const pyodide = await loadPyodide({ indexURL: 'pyodide/' });
  const zip = await (await fetch('py/ingrohydra.zip')).arrayBuffer();
  pyodide.unpackArchive(zip, 'zip', { extractDir: '/home/pyodide/lib' });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/lib')");
  api = pyodide.pyimport('ingrohydra.web_api');
  postMessage({ listo: true });
})().catch((e) => { postMessage({ falloArranque: String(e && e.message || e) }); throw e; });

self.onmessage = async (ev) => {
  const { id, fn, args } = ev.data;
  try {
    await arranque;
    postMessage({ id, resultado: api[fn](...args) });
  } catch (e) {
    postMessage({ id, error: String((e && e.message) || e) });
  }
};
