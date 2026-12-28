import React, { useEffect, useRef, useState } from 'react';
import type { Hipotesis } from '@comun/tipologias';
import { pedirEsquema } from '../python';

// Esquemas de la fundación: las mismas figuras de matplotlib que la pestaña «Esquemas» del escritorio (planta, cortes,
// tronco, cargas pésimas, 3D y diagramas V/M de la base combinada). Python las arma como SVG con los datos del último
// cálculo; acá solo se elige la vista (y en el 3D, el giro).

type Vista = { clave: string; etiqueta: string };
type Giro = { elev: number; azim: number };
const GIRO_INICIAL: Giro = { elev: 30, azim: -60 };
const PRESETS: [string, Giro][] = [['Isométrica', GIRO_INICIAL], ['Frente', { elev: 0, azim: -90 }], ['Lateral', { elev: 0, azim: 0 }], ['Planta', { elev: 89, azim: -90 }]];

export const Esquemas: React.FC<{ tipo: string; datos: Record<string, string>; hipotesis: Hipotesis[]; vistas: Vista[]; activo: boolean }> =
  ({ tipo, datos, hipotesis, vistas, activo }) => {
    const [elegida, setElegida] = useState<string>('planta');
    const [giro, setGiro] = useState<Giro>(GIRO_INICIAL);
    const [abierto, setAbierto] = useState(true);
    const [estado, setEstado] = useState<{ svg: string; error: string; cargando: boolean }>({ svg: '', error: '', cargando: false });
    const turno = useRef(0);
    const vista = vistas.find((v) => v.clave === elegida)?.clave ?? vistas[0]?.clave;
    const clave = JSON.stringify([tipo, datos, hipotesis, vista, vista === '3d' ? giro : null]);

    useEffect(() => {
      if (!activo || !abierto || !vista) return;
      const mio = ++turno.current;
      setEstado((e) => ({ ...e, cargando: true }));
      pedirEsquema(tipo, datos, hipotesis, vista, vista === '3d' ? giro : undefined).then(
        (svg) => { if (mio === turno.current) setEstado({ svg, error: '', cargando: false }); },
        (e) => { if (mio === turno.current) setEstado({ svg: '', error: e instanceof Error ? e.message : String(e), cargando: false }); },
      );
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [clave, activo, abierto]);

    const girar = (d: Partial<Giro>) => setGiro((g) => ({
      elev: Math.max(-10, Math.min(89, g.elev + (d.elev ?? 0))), azim: ((g.azim + (d.azim ?? 0) + 540) % 360) - 180,
    }));
    const boton = (activa: boolean) => `px-2.5 py-1 rounded-lg text-xs border ${activa ? 'bg-[#1f3a5f] text-white border-[#1f3a5f]' : 'bg-white text-slate-600 border-slate-300'}`;

    return (
      <details open={abierto} onToggle={(e) => setAbierto((e.target as HTMLDetailsElement).open)} className="bg-white rounded-xl border border-slate-200 p-4">
        <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Esquemas: planta, cortes, cargas y 3D</summary>
        <div className="flex flex-wrap gap-1 mt-3" role="tablist">
          {vistas.map((v) => (
            <button key={v.clave} type="button" role="tab" aria-selected={v.clave === vista} className={boton(v.clave === vista)} onClick={() => setElegida(v.clave)}>{v.etiqueta}</button>
          ))}
        </div>
        {vista === '3d' && (
          <div className="flex flex-wrap items-center gap-1 mt-2 text-xs text-slate-600">
            {PRESETS.map(([n, g]) => <button key={n} type="button" className={boton(giro.elev === g.elev && giro.azim === g.azim)} onClick={() => setGiro(g)}>{n}</button>)}
            <span className="ml-2">Girar:</span>
            <button type="button" className={boton(false)} aria-label="Girar a la izquierda" onClick={() => girar({ azim: -20 })}>⟲</button>
            <button type="button" className={boton(false)} aria-label="Girar a la derecha" onClick={() => girar({ azim: 20 })}>⟳</button>
            <button type="button" className={boton(false)} aria-label="Ver más desde arriba" onClick={() => girar({ elev: 15 })}>▲</button>
            <button type="button" className={boton(false)} aria-label="Ver más de costado" onClick={() => girar({ elev: -15 })}>▼</button>
          </div>
        )}
        <div className={`mt-3 min-h-[12rem] ${estado.cargando ? 'opacity-60' : ''}`}>
          {estado.error && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">{estado.error}</p>}
          {!estado.svg && !estado.error && <p className="text-xs text-slate-500">Dibujando… (la primera vez se baja el módulo de gráficos, unos 12 MB; después queda guardado)</p>}
          {estado.svg && <div className="[&_svg]:w-full [&_svg]:h-auto [&_svg]:max-h-[75vh] overflow-x-auto" dangerouslySetInnerHTML={{ __html: estado.svg }} />}
        </div>
      </details>
    );
  };

// Todas las vistas (3D isométrico), para la memoria impresa.
export const svgsParaImprimir = async (tipo: string, datos: Record<string, string>, hipotesis: Hipotesis[], vistas: Vista[]): Promise<string> => {
  const partes: string[] = [];
  for (const v of vistas) {
    try {
      const svg = await pedirEsquema(tipo, datos, hipotesis, v.clave);
      partes.push(`<div style="break-inside:avoid;margin:8px 0"><h4 style="margin:0 0 4px">${v.etiqueta}</h4><div style="max-width:100%">${svg.replace('<svg ', '<svg style="max-width:100%;height:auto" ')}</div></div>`);
    } catch { /* una vista que no se puede dibujar no frena la impresión */ }
  }
  return partes.length ? `<h3 style="break-before:page">Esquemas</h3>${partes.join('')}` : '';
};
