import React, { useEffect, useRef, useState } from 'react';
import { pedirEscena, pedirEsquema } from '../python';
import type { Vistas as VistasDisponibles } from '../types';
import type { Escena } from '../visor3d';
import { Visor3D } from './Visor3D';

// Modelo 3D y esquemas 2D del resultado: los mismos que el escritorio. La escena y el SVG los arma Python con los
// mismos datos del cálculo (que reusa el último resultado); acá solo se elige el caso y se muestran.

type Pestaña = '3d' | 'esquemas';

const Selector: React.FC<{ etiqueta: string; valor: string; opciones: string[]; onChange: (v: string) => void }> =
  ({ etiqueta, valor, opciones, onChange }) => (
    <label className="flex items-center gap-1.5 text-xs text-slate-600">
      <span className="whitespace-nowrap">{etiqueta}</span>
      <select value={valor} onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs max-w-[16rem]">
        {opciones.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );

// Respuesta más nueva gana: si se pide otra cosa antes de que llegue la anterior, la vieja se descarta.
const usePedido = <T,>(pedir: (() => Promise<T>) | null, clave: string) => {
  const [estado, setEstado] = useState<{ valor: T | null; error: string; cargando: boolean }>({ valor: null, error: '', cargando: false });
  const turno = useRef(0);
  useEffect(() => {
    if (!pedir) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, cargando: true }));
    pedir().then(
      (valor) => { if (mio === turno.current) setEstado({ valor, error: '', cargando: false }); },
      (e) => { if (mio === turno.current) setEstado({ valor: null, error: e instanceof Error ? e.message : String(e), cargando: false }); },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave]);
  return estado;
};

// `activo` es falso mientras se recalcula: no se piden escenas con datos a medio escribir y queda la anterior.
export const PanelVistas: React.FC<{ tipo: string; datos: Record<string, string>; vistas: VistasDisponibles; activo: boolean }> =
  ({ tipo, datos, vistas, activo }) => {
  const [pestaña, setPestaña] = useState<Pestaña>('3d');
  const [caso3d, setCaso3d] = useState<Record<string, string>>({});
  const [casoEsq, setCasoEsq] = useState<Record<string, string>>({});
  const [opciones, setOpciones] = useState<Record<string, string>>({});
  const [abierto, setAbierto] = useState(true);
  const hayEsquemas = vistas.esquemas.length > 0;
  const actual = hayEsquemas ? pestaña : '3d';

  const c3 = vistas.casos3d.includes(caso3d[tipo]) ? caso3d[tipo] : vistas.casos3d[0];
  const ce = vistas.esquemas.includes(casoEsq[tipo]) ? casoEsq[tipo] : vistas.esquemas[0];
  const ops = Object.fromEntries(vistas.opciones.map((o) => [o.k, o.valores.includes(opciones[o.k]) ? opciones[o.k] : o.valores[0]]));
  const datosClave = JSON.stringify(datos);

  const escena = usePedido<Escena>(activo && abierto && actual === '3d' && c3 ? () => pedirEscena(tipo, datos, c3, ops) : null,
    JSON.stringify([activo, abierto, actual, tipo, datosClave, c3, ops]));
  const esquema = usePedido<string>(activo && abierto && actual === 'esquemas' && ce ? () => pedirEsquema(tipo, datos, ce, ops) : null,
    JSON.stringify([activo, abierto, actual, tipo, datosClave, ce, ops]));

  // Con un solo caso el selector no aporta; las opciones de la nave (GCpi, cubierta) solo cambian las presiones.
  const usaOpciones = vistas.opciones.length > 0 && (actual === 'esquemas' || c3 !== vistas.casos3d[0]);
  const pestañaBtn = (p: Pestaña, texto: string) => (
    <button type="button" role="tab" aria-selected={actual === p} onClick={() => setPestaña(p)}
      className={`px-3 py-1.5 text-sm font-medium border-b-2 -mb-px ${actual === p ? 'border-[#1a3b5d] text-[#1a3b5d]' : 'border-transparent text-slate-500'}`}>
      {texto}
    </button>
  );

  return (
    <details open={abierto} onToggle={(e) => setAbierto((e.target as HTMLDetailsElement).open)} className="bg-white rounded-xl border border-slate-200 p-4">
      <summary className="text-sm font-semibold text-slate-700 cursor-pointer">{hayEsquemas ? 'Modelo 3D y esquemas' : 'Modelo 3D'}</summary>
      <div className="mt-3 space-y-3">
        {hayEsquemas && (
          <div className="flex gap-1 border-b border-slate-200" role="tablist">
            {pestañaBtn('3d', 'Modelo 3D')}
            {pestañaBtn('esquemas', 'Esquemas 2D')}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {actual === '3d' && vistas.casos3d.length > 1 && (
            <Selector etiqueta="Caso" valor={c3} opciones={vistas.casos3d} onChange={(v) => setCaso3d({ ...caso3d, [tipo]: v })} />
          )}
          {actual === 'esquemas' && vistas.esquemas.length > 1 && (
            <Selector etiqueta="Caso" valor={ce} opciones={vistas.esquemas} onChange={(v) => setCasoEsq({ ...casoEsq, [tipo]: v })} />
          )}
          {usaOpciones && vistas.opciones.map((o) => (
            <Selector key={o.k} etiqueta={o.etiqueta} valor={ops[o.k]} opciones={o.valores} onChange={(v) => setOpciones({ ...opciones, [o.k]: v })} />
          ))}
        </div>
        {actual === '3d' && (
          <>
            {escena.error && <p className="text-sm text-red-700">No se pudo armar el modelo: {escena.error}</p>}
            <Visor3D escena={escena.valor} cargando={escena.cargando || !activo} />
            <p className="text-[11px] text-slate-500">
              Arrastrá para girar · dos dedos, Shift o botón derecho para desplazar · rueda o pellizco para acercar · doble clic restablece.
              Tocá o pasá sobre una cara para ver su presión. Es un esquema de presentación de los resultados: no agrega cálculo.
            </p>
          </>
        )}
        {actual === 'esquemas' && (
          <div className={`relative min-h-[240px] ${esquema.cargando ? 'opacity-60' : ''}`}>
            {esquema.error && <p className="text-sm text-red-700">No se pudo dibujar el esquema: {esquema.error}</p>}
            {!esquema.valor && esquema.cargando && (
              <p className="text-sm text-slate-500">Dibujando… (la primera vez se cargan los gráficos, unos 13 MB; después quedan guardados)</p>
            )}
            {esquema.valor && (
              <div className="esquema overflow-x-auto [&>svg]:w-full [&>svg]:h-auto [&>svg]:max-h-[75vh]" dangerouslySetInnerHTML={{ __html: limpiarSvg(esquema.valor) }} />
            )}
          </div>
        )}
      </div>
    </details>
  );
};

/** Saca el prólogo XML/DOCTYPE del SVG de matplotlib (dentro de HTML sobra) y lo deja escalable. */
export const limpiarSvg = (svg: string) => {
  const inicio = svg.indexOf('<svg');
  let s = inicio >= 0 ? svg.slice(inicio) : svg;
  s = s.replace(/<svg([^>]*?)\swidth="[^"]*"/, '<svg$1').replace(/<svg([^>]*?)\sheight="[^"]*"/, '<svg$1');
  return s;
};
