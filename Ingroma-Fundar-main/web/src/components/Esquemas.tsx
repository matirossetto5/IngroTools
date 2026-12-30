import React, { useState } from 'react';
import type { Escena } from '@comun/camara3d';
import type { Hipotesis } from '@comun/tipologias';
import { Visor3D } from '@comun/Visor3D';
import { AyudaVisor, Pestanas3D, limpiarSvg, usePedido, type Pestana3D } from '@comun/vistas';
import { pedirEscena, pedirEsquema } from '../python';

// Modelo 3D y esquemas de la fundación, los mismos que el escritorio. El modelo lo arma Python y lo pinta el visor
// compartido con Ingrowind (no necesita matplotlib: aparece enseguida); los esquemas 2D son las figuras de matplotlib
// (planta, cortes, tronco, cargas pésimas y diagramas V/M de la base combinada) en SVG.

type Vista = { clave: string; etiqueta: string };
const COLOR = '#4b5a2a';

export const Esquemas: React.FC<{ tipo: string; datos: Record<string, string>; hipotesis: Hipotesis[]; vistas: Vista[]; activo: boolean }> =
  ({ tipo, datos, hipotesis, vistas, activo }) => {
    const [pestana, setPestana] = useState<Pestana3D>('3d');
    const [elegida, setElegida] = useState('planta');
    const [abierto, setAbierto] = useState(true);
    const planas = vistas.filter((v) => v.clave !== '3d');
    const vista = planas.find((v) => v.clave === elegida)?.clave ?? planas[0]?.clave;
    const entrada = JSON.stringify([activo, abierto, pestana, tipo, datos, hipotesis]);
    const escena = usePedido<Escena>(activo && abierto && pestana === '3d' ? () => pedirEscena(tipo, datos, hipotesis) : null, entrada);
    const esquema = usePedido<string>(activo && abierto && pestana === 'esquemas' && vista ? () => pedirEsquema(tipo, datos, hipotesis, vista) : null, entrada + vista);

    return (
      <details open={abierto} onToggle={(e) => setAbierto((e.target as HTMLDetailsElement).open)} className="bg-white rounded-xl border border-slate-200 p-4">
        <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Modelo 3D y esquemas</summary>
        <div className="mt-3 space-y-3">
          <Pestanas3D activa={pestana} color={COLOR} onElegir={setPestana} />
          {pestana === '3d' && (
            <>
              {escena.error && <p className="text-sm text-red-700">No se pudo armar el modelo: {escena.error}</p>}
              <Visor3D escena={escena.valor} cargando={escena.cargando || !activo} />
              <AyudaVisor>El hormigón va translúcido para ver la armadura.</AyudaVisor>
            </>
          )}
          {pestana === 'esquemas' && (
            <>
              <div className="flex flex-wrap gap-1" role="group" aria-label="Esquema">
                {planas.map((v) => (
                  <button key={v.clave} type="button" aria-pressed={v.clave === vista} onClick={() => setElegida(v.clave)} style={v.clave === vista ? { background: COLOR, borderColor: COLOR } : undefined}
                    className={`px-2.5 py-1 rounded-lg text-xs border ${v.clave === vista ? 'text-white' : 'bg-white text-slate-600 border-slate-300'}`}>{v.etiqueta}</button>
                ))}
              </div>
              <div className={`min-h-[240px] ${esquema.cargando ? 'opacity-60' : ''}`}>
                {esquema.error && <p className="text-sm text-red-700">No se pudo dibujar el esquema: {esquema.error}</p>}
                {!esquema.valor && !esquema.error && <p className="text-sm text-slate-500">Dibujando… (la primera vez se cargan los gráficos, unos 12 MB; después quedan guardados)</p>}
                {esquema.valor && <div className="overflow-x-auto [&>svg]:w-full [&>svg]:h-auto [&>svg]:max-h-[75vh]" dangerouslySetInnerHTML={{ __html: limpiarSvg(esquema.valor) }} />}
              </div>
            </>
          )}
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
