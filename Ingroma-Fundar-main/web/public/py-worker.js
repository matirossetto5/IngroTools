// Worker que corre el cálculo de Fundar (Python, vía Pyodide) sin trabar la pantalla.
// Mensajes: {id, fn, args} -> {id, resultado} | {id, error}. Al arrancar avisa {listo: true} o {falloArranque}.
/* global importScripts, loadPyodide */
importScripts('pyodide/pyodide.js');

let api = null;
let pyodide = null;
let graficos = null; // matplotlib se carga recién con el primer esquema (el cálculo no lo necesita)
const arranque = (async () => {
  pyodide = await loadPyodide({ indexURL: 'pyodide/' });
  await pyodide.loadPackage('numpy'); // rueda propia (public/pyodide), sin salir a internet
  const zip = await (await fetch('py/fundar.zip')).arrayBuffer();
  pyodide.unpackArchive(zip, 'zip', { extractDir: '/home/pyodide/lib' });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/lib')");
  api = pyodide.pyimport('web_api');
  postMessage({ listo: true });
})().catch((e) => { postMessage({ falloArranque: String(e && e.message || e) }); throw e; });

self.onmessage = async (ev) => {
  const { id, fn, args } = ev.data;
  try {
    await arranque;
    if (fn === 'esquema') await (graficos ??= pyodide.loadPackage(['matplotlib']).catch((e) => { graficos = null; throw e; }));
    postMessage({ id, resultado: api[fn](...args) });
  } catch (e) {
    postMessage({ id, error: String((e && e.message) || e) });
  }
};
