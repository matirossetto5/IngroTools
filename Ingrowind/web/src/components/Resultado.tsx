import React from 'react';
import { Boton } from '../ui';
import { descargarTexto, imprimirMemoria, imprimirMemoriaDiferida } from '../memoriaArchivo';
import { pedirEsquema } from '../python';
import type { Vistas } from '../types';
import type { EstadoCalculo } from '../hook';
import { PanelVistas, limpiarSvg } from './Vistas';

// Todos los esquemas 2D de la tipología (con las opciones por defecto), para que vayan al final de la memoria impresa
// como en el escritorio. Uno que no se pueda dibujar se omite.
const esquemasParaImprimir = async (tipo: string, datos: Record<string, string>, vistas: Vistas): Promise<string> => {
  const ops = Object.fromEntries(vistas.opciones.map((o) => [o.k, o.valores[0]]));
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

export const Memoria: React.FC<{ titulo: string; archivo: string; html: string; txt: string; encabezado: string; figuras?: () => Promise<string> }> =
  ({ titulo, archivo, html, txt, encabezado, figuras }) => (
    <section className="bg-white rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="text-sm font-semibold text-slate-700">{titulo}</h2>
        <div className="flex gap-2">
          <Boton onClick={() => (figuras
            ? imprimirMemoriaDiferida(titulo, figuras().then((f) => encabezado + html + f))
            : imprimirMemoria(titulo, encabezado + html))}>Imprimir / guardar PDF</Boton>
          <Boton onClick={() => descargarTexto(`${archivo}.txt`, txt)}>Descargar texto</Boton>
        </div>
      </div>
      <div className="overflow-x-auto memoria" dangerouslySetInnerHTML={{ __html: html }} />
    </section>
  );

export const PanelResultado: React.FC<{ calculo: EstadoCalculo; tipo: string; datos: Record<string, string>; titulo: string; archivo: string; encabezado: string }> =
  ({ calculo, tipo, datos, titulo, archivo, encabezado }) => {
    const r = calculo.resultado;
    if (!r) return <p className="text-sm text-slate-500 p-4">{calculo.estado === 'calculando' ? 'Calculando…' : 'Completá los datos.'}</p>;
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
        {!r.ok && <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{r.error}</div>}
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
        {r.ok && r.avisos && r.avisos.length > 0 && (
          <ul className="rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-xs p-3 space-y-1">
            {r.avisos.map((a, i) => <li key={i}>⚠ {a}</li>)}
          </ul>
        )}
        {r.ok && r.vistas && r.vistas.casos3d.length > 0 && (
          <PanelVistas tipo={tipo} datos={datos} vistas={r.vistas} activo={calculo.estado === 'listo'} />
        )}
        {r.ok && r.comparacion_html && (
          <details className="bg-white rounded-xl border border-slate-200 p-4">
            <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Comparación 2005 / 2025</summary>
            <div className="overflow-x-auto mt-3 memoria" dangerouslySetInnerHTML={{ __html: r.comparacion_html }} />
          </details>
        )}
        {r.ok && r.memoria_html && r.memoria_txt && (
          <Memoria titulo={`Memoria de cálculo — ${titulo}`} archivo={archivo} html={r.memoria_html} txt={r.memoria_txt} encabezado={encabezado}
            figuras={r.vistas?.esquemas.length ? () => esquemasParaImprimir(tipo, datos, r.vistas!) : undefined} />
        )}
      </div>
    );
  };

