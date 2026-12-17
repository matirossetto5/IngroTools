// Worker que corre el cálculo de Ingroma Solar (Python, vía Pyodide) sin trabar la pantalla.
// Mensajes: {id, fn, args} -> {id, resultado} | {id, error}. Al arrancar avisa {listo: true} o {falloArranque}.
/* global importScripts, loadPyodide */
importScripts('pyodide/pyodide.js');

let api = null;
const arranque = (async () => {
  const pyodide = await loadPyodide({ indexURL: 'pyodide/' });
  // Ruedas propias (public/pyodide, copiadas de vendor/): sin salir a internet. pvlib es Python puro y no viene con Pyodide.
  await pyodide.loadPackage(['numpy', 'pandas', 'scipy', 'h5py', 'pydantic', 'requests', 'tzdata']);
  const pvlib = await (await fetch('pyodide/pvlib-0.16.1-py3-none-any.whl')).arrayBuffer();
  pyodide.unpackArchive(pvlib, 'wheel');
  const zip = await (await fetch('py/solar.zip')).arrayBuffer();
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
