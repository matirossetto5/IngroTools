import React, { useEffect, useRef, useState } from 'react';
import { Boton, Campo } from './ui';
import { Formulario } from './components/Formulario';
import { PanelResultado } from './components/Resultado';
import { useCalculo } from './hook';
import { cargarCatalogos, python } from './python';
import { descargar } from './memoriaArchivo';
import { conCiudad } from './formulario';
import { guardarEstado, leerEstado, normalizarEstado } from './storage';
import { CAMPOS_IDENT, type Catalogos, type Estado } from './types';

const esc = (t: string) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));

export default function App() {
  const [estado, setEstado] = useState<Estado>(leerEstado);
  const [cat, setCat] = useState<Catalogos | null>(null);
  const [errorPython, setErrorPython] = useState('');
  const archivo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    python.iniciar();
    python.listo.then(() => cargarCatalogos()).then(setCat).catch((e) => setErrorPython(String(e.message ?? e)));
  }, []);
  useEffect(() => guardarEstado(estado), [estado]);

  const tipo = cat?.tipologias.find((t) => t.id === estado.tipologia) ?? cat?.tipologias[0];
  const valores = { ...(tipo?.defectos ?? {}), ...(tipo ? estado.datos[tipo.id] : {}) };
  const datosCalculo = { ...valores, _unidad: estado.unidad };
  const calculo = useCalculo(tipo?.id ?? '', datosCalculo, !!tipo);
  const derivados = calculo.resultado?.derivados ?? {};

  const cambiar = (k: string, v: string) => {
    if (!tipo || !cat) return;
    // Al cambiar el modo de alturas de la nave, los valores calculados quedan escritos (como en el escritorio).
    let nuevos = k === 'modo_alturas' ? { ...valores, ...derivados, [k]: v } : { ...valores, [k]: v };
    nuevos = conCiudad(nuevos, k, cat);
    const propios = Object.fromEntries(Object.entries(nuevos).filter(([c, x]) => x !== tipo.defectos[c]));
    setEstado({ ...estado, datos: { ...estado.datos, [tipo.id]: propios } });
  };
  const restablecer = () => {
    if (tipo && confirm(`¿Volver a los valores iniciales de «${tipo.titulo}»?`)) {
      const { [tipo.id]: _, ...resto } = estado.datos;
      setEstado({ ...estado, datos: resto });
    }
  };

  const guardarDatos = () => descargar('ingrowind.datos.json', new Blob([JSON.stringify({ app: 'ingrowind', version: 1, ...estado }, null, 2)], { type: 'application/json' }));
  const abrirDatos = async (f: File | undefined) => {
    if (!f) return;
    try { setEstado(normalizarEstado(JSON.parse(await f.text()))); } catch { alert('El archivo no es un archivo de datos de Ingrowind.'); }
    if (archivo.current) archivo.current.value = '';
  };

  const ident = CAMPOS_IDENT.filter((c) => estado.ident[c].trim());
  const encabezado = ident.length
    ? `<table style="border-collapse:collapse;margin-bottom:12px;font-size:12px">${ident.map((c) =>
      `<tr><td style="padding:2px 10px 2px 0;color:#555">${c}</td><td style="padding:2px 0"><b>${esc(estado.ident[c])}</b></td></tr>`).join('')}</table>`
    : '';

  return (
    <div className="min-h-screen">
      <header className="bg-[#1a3b5d] text-white">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center gap-3">
          <img src="./icons/icon-192.png" alt="" className="h-8 w-8 rounded bg-white p-0.5" />
          <h1 className="text-lg font-semibold mr-auto">Ingrowind <span className="text-white/60 font-normal text-sm">· viento CIRSOC 102</span></h1>
          {cat && (
            <select aria-label="Unidad de presión" value={estado.unidad} onChange={(e) => setEstado({ ...estado, unidad: e.target.value })}
              className="rounded-lg bg-transparent border border-white/40 px-2 py-1.5 text-sm [&>option]:text-slate-900">
              {cat.unidades.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          )}
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={guardarDatos}>Guardar datos</Boton>
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={() => archivo.current?.click()}>Abrir datos</Boton>
          <input ref={archivo} type="file" accept=".json,application/json" hidden onChange={(e) => abrirDatos(e.target.files?.[0])} />
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <details className="bg-white rounded-xl border border-slate-200 p-4">
          <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Datos de la obra (van al encabezado de la memoria impresa)</summary>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-3">
            {CAMPOS_IDENT.map((c) => (
              <Campo key={c} etiqueta={c}>
                <input className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" value={estado.ident[c]}
                  onChange={(e) => setEstado({ ...estado, ident: { ...estado.ident, [c]: e.target.value } })} />
              </Campo>
            ))}
          </div>
        </details>

        {errorPython && <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{errorPython}</div>}
        {!cat && !errorPython && <p className="text-sm text-slate-500">Iniciando el motor de cálculo… (la primera vez baja unos 12 MB; después queda guardado y funciona sin conexión)</p>}

        {cat && tipo && (
          <>
            <nav className="flex gap-1 overflow-x-auto border-b border-slate-300" role="tablist">
              {cat.tipologias.map((t) => (
                <button key={t.id} role="tab" aria-selected={tipo.id === t.id} onClick={() => setEstado({ ...estado, tipologia: t.id })}
                  className={`px-3 py-2 text-sm font-medium whitespace-nowrap border-b-2 -mb-px ${tipo.id === t.id ? 'border-[#1a3b5d] text-[#1a3b5d]' : 'border-transparent text-slate-500'}`}>
                  {t.titulo}
                </button>
              ))}
            </nav>
            <div className="flex flex-wrap items-start gap-2">
              <p className="text-xs text-slate-500 mr-auto">{tipo.subtitulo} Se recalcula al editar.</p>
              <Boton onClick={restablecer}>Valores iniciales</Boton>
            </div>
            <div className="grid lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] gap-4 items-start">
              <Formulario tipo={tipo} cat={cat} valores={valores} derivados={derivados} onChange={cambiar} />
              <PanelResultado calculo={calculo} tipo={tipo.id} datos={datosCalculo} titulo={tipo.titulo} archivo={`memoria_ingrowind_${tipo.id}`} encabezado={encabezado} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
