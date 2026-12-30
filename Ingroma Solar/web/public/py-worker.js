// Worker que corre el cálculo de Solar (Python, vía Pyodide) sin trabar la pantalla.
// Generado por shared/web/preparar.mjs a partir de shared/web/plantillas/py-worker.js: no editar acá.
// Mensajes: {id, fn, args} -> {id, resultado} | {id, error}. Al arrancar avisa {listo: true} o {falloArranque}.
/* global importScripts, loadPyodide */
const CONFIG = {"paquetes":["numpy","pandas","scipy","h5py","pydantic","requests","tzdata"],"ruedas":["pvlib-0.16.1-py3-none-any.whl"],"diferidos":{"exportar":["matplotlib","pillow","lxml","python_docx-1.2.0-py3-none-any.whl","typing_extensions-4.15.0-py3-none-any.whl"]},"zip":"solar.zip","modulo":"web_api"};
importScripts('pyodide/pyodide.js');

const bajar = async (ruta) => {
  const r = await fetch(ruta);
  if (!r.ok) throw new Error(`no se pudo bajar ${ruta} (${r.status})`);
  return r.arrayBuffer();
};

let api = null;
let pyodide = null;
const diferidos = {}; // paquetes que se cargan recién la primera vez que los pide una función (p. ej. matplotlib)
const arranque = (async () => {
  pyodide = await loadPyodide({ indexURL: 'pyodide/' });
  // Ruedas propias (public/pyodide, copiadas de vendor/), sin salir a internet.
  if (CONFIG.paquetes.length) await pyodide.loadPackage(CONFIG.paquetes);
  for (const r of CONFIG.ruedas) pyodide.unpackArchive(await bajar(`pyodide/${r}`), 'wheel');
  pyodide.unpackArchive(await bajar(`py/${CONFIG.zip}`), 'zip', { extractDir: '/home/pyodide/lib' });
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/lib')");
  api = pyodide.pyimport(CONFIG.modulo);
  postMessage({ listo: true });
})().catch((e) => { postMessage({ falloArranque: String((e && e.message) || e) }); throw e; });

// Los nombres son paquetes de Pyodide (con lo que necesiten); los .whl, ruedas propias.
const cargar = async (paquetes) => {
  await pyodide.loadPackage(paquetes.filter((p) => !p.endsWith('.whl')));
  for (const r of paquetes) if (r.endsWith('.whl')) pyodide.unpackArchive(await bajar(`pyodide/${r}`), 'wheel');
};
const cargarDiferidos = (fn) => {
  const paquetes = CONFIG.diferidos[fn];
  return paquetes && (diferidos[fn] ??= cargar(paquetes).catch((e) => { diferidos[fn] = null; throw e; }));
};

self.onmessage = async (ev) => {
  const { id, fn, args } = ev.data;
  try {
    await arranque;
    await cargarDiferidos(fn);
    postMessage({ id, resultado: api[fn](...args) });
  } catch (e) {
    postMessage({ id, error: String((e && e.message) || e) });
  }
};
