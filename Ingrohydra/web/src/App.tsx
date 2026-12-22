import React, { useEffect, useRef, useState } from 'react';
import { Boton, Campo } from './ui';
import { Canales } from './tabs/Canales';
import { Bajantes } from './tabs/Bajantes';
import { Conductales } from './tabs/Conductales';
import { Presion } from './tabs/Presion';
import { esquemasHtml, Memoria, PanelResultado } from './components/Resultado';
import { useCalculo } from './hook';
import { cargarCatalogos, memoriaCompleta, python } from './python';
import { descargar } from './memoriaArchivo';
import { guardarEstado, leerEstado, normalizarEstado } from './storage';
import { PESTANAS, type Catalogos, type Estado, type Pestana } from './types';

const CAMPOS_IDENT = ['Obra', 'Comitente', 'Ubicación', 'Profesional', 'Revisión'] as const;

export default function App() {
  const [estado, setEstado] = useState<Estado>(leerEstado);
  const [cat, setCat] = useState<Catalogos | null>(null);
  const [errorPython, setErrorPython] = useState('');
  const [activa, setActiva] = useState<Pestana>('canales');
  const [completa, setCompleta] = useState<{ html: string; txt: string; figuras: string } | null>(null);
  const [errorCompleta, setErrorCompleta] = useState('');
  const archivo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    python.iniciar();
    python.listo.then(() => cargarCatalogos()).then(setCat).catch((e) => setErrorPython(String(e.message ?? e)));
  }, []);
  useEffect(() => guardarEstado(estado), [estado]);

  const listo = cat !== null;
  const cs = {
    canales: useCalculo('canales', estado.canales, estado.ident, listo),
    bajantes: useCalculo('bajantes', estado.bajantes, estado.ident, listo),
    conductales: useCalculo('conductales', estado.conductales, estado.ident, listo),
    presion: useCalculo('presion', estado.presion, estado.ident, listo),
  };
  // Si cambia algún dato, la memoria completa que se estaba mirando ya no corresponde.
  useEffect(() => setCompleta(null), [estado]);

  const armarCompleta = async () => {
    setErrorCompleta('');
    const memorias = PESTANAS.filter((p) => cs[p.id].resultado?.ok && cs[p.id].resultado?.segmentos).map((p) => [p.memoria, cs[p.id].resultado!.segmentos]);
    const r = await memoriaCompleta({ identificacion: estado.ident, memorias });
    const figuras = PESTANAS.filter((p) => cs[p.id].resultado?.ok).map((p) => esquemasHtml(cs[p.id].resultado!.esquemas)).join('');
    if (r.ok) setCompleta({ html: r.memoria_html!, txt: r.memoria_txt!, figuras }); else setErrorCompleta(r.error ?? 'No se pudo armar la memoria.');
  };

  const guardarDatos = () => descargar('ingrohydra.datos.json', new Blob([JSON.stringify({ app: 'ingrohydra', version: 1, ...estado }, null, 2)], { type: 'application/json' }));
  const abrirDatos = async (f: File | undefined) => {
    if (!f) return;
    try { setEstado(normalizarEstado(JSON.parse(await f.text()))); } catch { alert('El archivo no es un archivo de datos de Ingrohydra.'); }
    if (archivo.current) archivo.current.value = '';
  };

  const pest = PESTANAS.find((p) => p.id === activa)!;
  return (
    <div className="min-h-screen">
      <header className="bg-[#1a3b5d] text-white">
        <div className="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center gap-3">
          <img src="./icons/icon-192.png" alt="" className="h-8 w-8 rounded bg-white p-0.5" />
          <h1 className="text-lg font-semibold mr-auto">Ingrohydra</h1>
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={guardarDatos}>Guardar datos</Boton>
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={() => archivo.current?.click()}>Abrir datos</Boton>
          <input ref={archivo} type="file" accept=".json,application/json" hidden onChange={(e) => abrirDatos(e.target.files?.[0])} />
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-4 space-y-4">
        <details className="bg-white rounded-xl border border-slate-200 p-4" open={false}>
          <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Datos de la obra (van al encabezado de la memoria)</summary>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-3">
            {CAMPOS_IDENT.map((c) => (
              <Campo key={c} etiqueta={c}>
                <input className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" value={estado.ident[c]}
                  onChange={(e) => setEstado({ ...estado, ident: { ...estado.ident, [c]: e.target.value } })} />
              </Campo>
            ))}
          </div>
        </details>

        <nav className="flex gap-1 overflow-x-auto border-b border-slate-300" role="tablist">
          {PESTANAS.map((p) => (
            <button key={p.id} role="tab" aria-selected={activa === p.id} onClick={() => setActiva(p.id)}
              className={`px-4 py-2 text-sm font-medium whitespace-nowrap border-b-2 -mb-px ${activa === p.id ? 'border-[#1a3b5d] text-[#1a3b5d]' : 'border-transparent text-slate-500'}`}>
              {p.nombre}
            </button>
          ))}
        </nav>

        {errorPython && <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{errorPython}</div>}
        {!cat && !errorPython && <p className="text-sm text-slate-500">Iniciando el motor de cálculo… (la primera vez baja unos 12 MB; después queda guardado y funciona sin conexión)</p>}

        {cat && (
          <div className="grid lg:grid-cols-[minmax(0,26rem)_1fr] gap-4 items-start">
            <div>
              {activa === 'canales' && <Canales d={estado.canales} cat={cat} onChange={(canales) => setEstado({ ...estado, canales })} />}
              {activa === 'bajantes' && <Bajantes d={estado.bajantes} cat={cat} onChange={(bajantes) => setEstado({ ...estado, bajantes })} />}
              {activa === 'conductales' && <Conductales d={estado.conductales} cat={cat} onChange={(conductales) => setEstado({ ...estado, conductales })} />}
              {activa === 'presion' && <Presion d={estado.presion} cat={cat} onChange={(presion) => setEstado({ ...estado, presion })} />}
            </div>
            <PanelResultado calculo={cs[activa]} titulo={pest.nombre} archivo={`memoria_ingrohydra_${activa}`} />
          </div>
        )}

        {cat && (
          <section className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <Boton variante="primario" onClick={armarCompleta}>Memoria completa (todas las pestañas calculadas)</Boton>
              {errorCompleta && <span className="text-sm text-red-700">{errorCompleta}</span>}
            </div>
            {completa && <Memoria titulo="Memoria de cálculo — completa" archivo="memoria_ingrohydra" html={completa.html} txt={completa.txt} figuras={completa.figuras} />}
          </section>
        )}
      </main>
    </div>
  );
}
