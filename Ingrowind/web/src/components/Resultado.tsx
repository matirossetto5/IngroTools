import React from 'react';
import type { EstadoCalculo } from '@comun/calculo';
import { pedirArchivo, type Formato } from '@comun/exportar';
import type { Identificacion } from '@comun/obra';
import { Avisos, ErrorCalculo, Memoria, SinResultado } from '@comun/resultado';
import { pedirEscena, pedirEsquema } from '../python';
import type { Resultado, Vistas } from '../types';
import { limpiarSvg } from '@comun/vistas';
import { PanelVistas } from './Vistas';
import { escenaAPng } from '@comun/Visor3D';

const opcionesDefecto = (vistas?: Vistas) => Object.fromEntries((vistas?.opciones ?? []).map((o) => [o.k, o.valores[0]]));

// La memoria en PDF o Word: las vistas 3D se pintan acá (el visor es del navegador) y Python arma el documento.
const exportarMemoria = async (formato: Formato, tipo: string, datos: Record<string, string>, ident: Identificacion, vistas?: Vistas): Promise<Blob> => {
  const opciones = opcionesDefecto(vistas);
  const png: Record<string, string> = {};
  for (const caso of vistas?.casos3d ?? []) {
    const escena = await pedirEscena(tipo, datos, caso, opciones);
    if (escena.caras.length) png[caso] = escenaAPng(escena);
  }
  return pedirArchivo(formato, { tipo, datos, ident, opciones, vistas: png });
};

// Todos los esquemas 2D de la tipología (con las opciones por defecto), para que vayan al final de la memoria impresa
// como en el escritorio. Uno que no se pueda dibujar se omite.
const esquemasParaImprimir = async (tipo: string, datos: Record<string, string>, vistas: Vistas): Promise<string> => {
  const ops = opcionesDefecto(vistas);
  const partes: string[] = [];
  for (const caso of vistas.esquemas) {
    try {
      const svg = limpiarSvg(await pedirEsquema(tipo, datos, caso, ops));
      partes.push(`<figure style="break-inside:avoid;margin:12px 0"><div style="max-width:100%">${svg.replace('<svg', '<svg style="width:100%;height:auto"')}</div>`
        + `<figcaption style="font-size:11px;color:#555;text-align:center">${caso.replace(/[<&]/g, '')}</figcaption></figure>`);
    } catch { /* sin este esquema */ }
  }
  return partes.length ? `<h2 style="break-before:page">Esquemas</h2>${partes.join('')}` : '';
};

export const PanelResultado: React.FC<{ calculo: EstadoCalculo<Resultado>; tipo: string; datos: Record<string, string>; titulo: string; archivo: string; ident: Identificacion; encabezado: string }> =
  ({ calculo, tipo, datos, titulo, archivo, ident, encabezado }) => {
    const r = calculo.resultado;
    if (!r) return <SinResultado calculando={calculo.estado === 'calculando'} />;
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
        {!r.ok && <ErrorCalculo>{r.error}</ErrorCalculo>}
        {r.ok && r.tarjetas && (
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
            {r.tarjetas.map((t, i) => (
              <div key={t.titulo} className={`rounded-xl border p-3 ${i === 0 ? 'bg-[#1a3b5d] text-white border-[#1a3b5d]' : 'bg-white border-slate-200'}`}>
                <div className={`text-[11px] uppercase tracking-wide ${i === 0 ? 'text-white/70' : 'text-slate-500'}`}>{t.titulo}</div>
                <div className="text-lg font-semibold tabular-nums leading-tight mt-0.5">{t.valor}</div>
                {t.sub && <div className={`text-[11px] mt-0.5 ${i === 0 ? 'text-white/70' : 'text-slate-500'}`}>{t.sub}</div>}
              </div>
            ))}
          </div>
        )}
        {r.ok && <Avisos avisos={r.avisos} />}
        {r.ok && r.vistas && r.vistas.casos3d.length > 0 && (
          <PanelVistas tipo={tipo} datos={datos} vistas={r.vistas} activo={calculo.estado === 'listo'} />
        )}
        {r.ok && r.comparacion_html && (
          <details className="bg-white rounded-xl border border-slate-200 p-4">
            <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Comparación 2005 / 2025</summary>
            <div className="overflow-x-auto mt-3" dangerouslySetInnerHTML={{ __html: r.comparacion_html }} />
          </details>
        )}
        {r.ok && r.memoria_html && r.memoria_txt && (
          <Memoria titulo={`Memoria de cálculo — ${titulo}`} obra={ident.Obra} archivo={archivo} html={r.memoria_html} txt={r.memoria_txt} encabezado={encabezado}
            figuras={r.vistas?.esquemas.length ? () => esquemasParaImprimir(tipo, datos, r.vistas!) : undefined}
            exportar={(f) => exportarMemoria(f, tipo, datos, ident, r.vistas)} />
        )}
      </div>
    );
  };

