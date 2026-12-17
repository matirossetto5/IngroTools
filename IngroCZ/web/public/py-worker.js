// Worker que corre el cálculo de IngroCZ (Python, vía Pyodide) sin trabar la pantalla.
// Mensajes: {id, fn, args} -> {id, resultado} | {id, error}. Al arrancar avisa {listo: true} o {falloArranque}.
/* global importScripts, loadPyodide */
importScripts('pyodide/pyodide.js');

let api = null;
const arranque = (async () => {
  const pyodide = await loadPyodide({ indexURL: 'pyodide/' });
  await pyodide.loadPackage('numpy'); // rueda propia (public/pyodide), sin salir a internet
  const zip = await (await fetch('py/ingrocz.zip')).arrayBuffer();
  pyodide.unpackArchive(zip, 'zip', { extractDir: '/home/pyodide/lib' });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/lib')");
  api = pyodide.pyimport('web_api');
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
