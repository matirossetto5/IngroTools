import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Boton } from './ui';
import { Formulario } from './components/Formulario';
import { PanelResultado } from './components/Resultado';
import { useCalculo } from './hook';
import { cargarCatalogos, python } from './python';
import { pedirClima, type OrigenClima, type Tmy } from './clima';
import { descargar } from './memoriaArchivo';
import { guardarEstado, leerEstado, normalizarEstado } from './storage';
import type { Catalogos, Estado } from './types';

export default function App() {
  const [estado, setEstado] = useState<Estado>(leerEstado);
  const [cat, setCat] = useState<Catalogos | null>(null);
  const [errorPython, setErrorPython] = useState('');
  const [clima, setClima] = useState<{ tmy: Tmy | null; origen: OrigenClima; id: string; buscando: boolean }>({ tmy: null, origen: 'ninguno', id: '', buscando: true });
  const archivo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    python.iniciar();
    python.listo.then(() => cargarCatalogos()).then(setCat).catch((e) => setErrorPython(String(e.message ?? e)));
  }, []);
  useEffect(() => guardarEstado(estado), [estado]);

  const tipo = cat?.tipologias.find((t) => t.id === estado.tipologia) ?? cat?.tipologias[0];
  const valores = useMemo(() => ({ ...(tipo?.defectos ?? {}), ...(tipo ? estado.datos[tipo.id] : {}) }), [tipo, estado.datos]);
  // Ubicación: una ciudad de la lista (con su clima incluido) o coordenadas propias (clima pedido en el momento).
  const ubicacion = useMemo(() => {
    if (!cat) return undefined;
    if (valores.ciudad === 'coordenadas') {
      const lat = Number((valores.lat ?? '').replace(',', '.'));
      const lon = Number((valores.lon ?? '').replace(',', '.'));
      const valida = valores.lat?.trim() && valores.lon?.trim() && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
      return valida ? { clave: `${lat.toFixed(3)},${lon.toFixed(3)}`, lat, lon, archivo: undefined as string | undefined } : undefined;
    }
    const c = cat.ciudades.find((x) => x.etiqueta === valores.ciudad);
    return c ? { clave: c.etiqueta, lat: c.lat, lon: c.lon, archivo: c.clima } : undefined;
  }, [cat, valores.ciudad, valores.lat, valores.lon]);

  // El clima se pide al cambiar de lugar, no en cada tecla: con coordenadas se espera a que se deje de tipear.
  useEffect(() => {
    if (!cat) return;
    // Sin lugar válido (coordenadas incompletas, ciudad de un archivo viejo): se calcula igual y Python avisa qué falta.
    if (!ubicacion) return setClima({ tmy: null, origen: 'ninguno', id: `sin-lugar|${valores.ciudad}`, buscando: false });
    let vigente = true;
    setClima((c) => ({ ...c, buscando: true }));
    const t = setTimeout(() => {
      pedirClima(ubicacion.lat, ubicacion.lon, ubicacion.archivo)
        .then((r) => { if (vigente) setClima({ ...r, id: `${ubicacion.clave}|${r.origen}`, buscando: false }); });
    }, ubicacion.archivo ? 0 : 800);
    return () => { vigente = false; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cat, ubicacion?.clave]);

  const calculo = useCalculo(tipo?.id ?? '', valores, clima.tmy, clima.id, !!tipo && !clima.buscando);

  const cambiar = (k: string, v: string) => {
    if (!tipo) return;
    const nuevos = { ...valores, [k]: v };
    const propios = Object.fromEntries(Object.entries(nuevos).filter(([c, x]) => x !== tipo.defectos[c]));
    setEstado((e) => ({ ...e, datos: { ...e.datos, [tipo.id]: propios } }));
  };
  const restablecer = () => {
    if (tipo && confirm(`¿Volver a los valores iniciales de «${tipo.titulo}»?`)) {
      setEstado((e) => { const { [tipo.id]: _d, ...datos } = e.datos; return { ...e, datos }; });
    }
  };

  const guardarDatos = () => descargar('solar.datos.json', new Blob([JSON.stringify({ app: 'solar', version: 1, ...estado }, null, 2)], { type: 'application/json' }));
  const abrirDatos = async (f: File | undefined) => {
    if (!f) return;
    try { setEstado(normalizarEstado(JSON.parse(await f.text()))); } catch { alert('El archivo no es un archivo de datos de Ingroma Solar.'); }
    if (archivo.current) archivo.current.value = '';
  };

  const climaTexto = clima.buscando ? 'buscando el clima del lugar…' : clima.origen === 'red' ? 'descargado ahora' : clima.origen === 'incluido' ? 'incluido en la app' : clima.origen === 'guardado' ? 'guardado en este dispositivo' : 'sin conexión a PVGIS';

  return (
    <div className="min-h-screen">
      <header className="bg-[#4b5532] text-white border-b-4 border-[#d1c033]">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center gap-3">
          <img src="./icons/icon-192.png" alt="" className="h-8 w-8 rounded bg-white p-0.5" />
          <h1 className="text-lg font-semibold mr-auto">Solar <span className="text-white/70 font-normal text-sm">· cotización rápida</span></h1>
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={guardarDatos}>Guardar datos</Boton>
          <Boton className="!bg-transparent !text-white !border-white/40" onClick={() => archivo.current?.click()}>Abrir datos</Boton>
          <input ref={archivo} type="file" accept=".json,application/json" hidden onChange={(e) => abrirDatos(e.target.files?.[0])} />
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        {errorPython && <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{errorPython}</div>}
        {!cat && !errorPython && <p className="text-sm text-slate-500">Iniciando el motor de cálculo… (la primera vez baja unos 60 MB; después queda guardado y funciona sin conexión)</p>}

        {cat && tipo && (
          <>
            <div className="flex flex-wrap items-start gap-2">
              <p className="text-xs text-slate-500 mr-auto">Se recalcula al editar. El clima de cada ciudad es el año típico de PVGIS y queda guardado para usarlo sin conexión.</p>
              <Boton onClick={restablecer}>Valores iniciales</Boton>
            </div>
            <div className="grid lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)] gap-4 items-start">
              <div className="space-y-3 min-w-0">
                <Formulario tipo={tipo} valores={valores} onChange={cambiar} />
              </div>
              <PanelResultado calculo={calculo} archivo="propuesta_solar" climaTexto={climaTexto} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
