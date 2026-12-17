import React, { useRef, useState } from 'react';
import { Boton } from '../ui';
import { descargar } from '../memoriaArchivo';
import type { EstadoCalculo } from '../hook';
import type { Oferta, Resultado } from '../types';

const miles = (v: number) => Math.round(v).toLocaleString('es-AR');
const un = (v: number, d = 1) => v.toLocaleString('es-AR', { maximumFractionDigits: d });

const Dato: React.FC<{ t: string; v: string }> = ({ t, v }) => (
  <div className="flex justify-between gap-2 text-xs border-b border-slate-100 py-1"><span className="text-slate-500">{t}</span><b className="tabular-nums text-slate-800">{v}</b></div>
);

const TarjetaOferta: React.FC<{ o: Oferta; activa: boolean; onElegir: () => void }> = ({ o, activa, onElegir }) => (
  <button type="button" onClick={onElegir} aria-pressed={activa}
    className={`text-left rounded-xl border p-3 bg-white min-w-0 ${activa ? 'border-[#4b5532] ring-2 ring-[#d1c033]' : 'border-slate-200'}`}>
    <div className="flex items-center gap-2 mb-1">
      <h3 className="text-sm font-semibold text-slate-800 mr-auto">{o.nombre}</h3>
      {o.recomendada && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#d1c033] text-[#333b21]">RECOMENDADA</span>}
    </div>
    <Dato t="Paneles" v={`${o.paneles} (${un(o.kwp, 2)} kWp)`} />
    <Dato t="Genera por año" v={`${miles(o.produccion_anual)} kWh`} />
    <Dato t="Cubre el consumo" v={`${un(o.cobertura * 100, 0)} %`} />
    <Dato t="Inversión" v={`US$ ${miles(o.inversion_usd)}`} />
    <Dato t="Ahorro por mes" v={`$ ${miles(o.ahorro_mensual)}`} />
    <Dato t="Se paga en" v={o.recupero_anios != null ? `${un(o.recupero_anios)} años` : 'no se recupera'} />
    {o.limitada_por_techo && <p className="text-[11px] text-amber-800 mt-1">Limitada por el techo disponible.</p>}
  </button>
);

export const PanelResultado: React.FC<{ calculo: EstadoCalculo; archivo: string; climaTexto: string }> = ({ calculo, archivo, climaTexto }) => {
  const r: Resultado | null = calculo.resultado;
  const [elegida, setElegida] = useState<string | null>(null);
  const marco = useRef<HTMLIFrameElement>(null);
  if (!r) return <p className="text-sm text-slate-500 p-4">{calculo.estado === 'calculando' ? 'Calculando…' : 'Completá los datos.'}</p>;
  if (!r.ok) return <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{r.error}</div>;
  const ofertas = r.ofertas ?? [];
  const oferta = ofertas.find((o) => o.nombre === elegida) ?? ofertas.find((o) => o.recomendada) ?? ofertas[0];
  const imprimir = () => { marco.current?.contentWindow?.focus(); marco.current?.contentWindow?.print(); };
  return (
    <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
      <div className={`rounded-xl border p-3 text-xs ${r.clima?.respaldo ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-slate-200 bg-white text-slate-600'}`}>
        <b>Clima:</b> {r.clima?.etiqueta}{climaTexto ? ` · ${climaTexto}` : ''} · inclinación óptima {un(r.inclinacion ?? 0, 0)}° · azimut {un(r.azimut ?? 0, 0)}° ·
        rendimiento {miles(r.rendimiento ?? 0)} kWh/kWp·año
      </div>
      {(r.advertencias ?? []).map((a, i) => <p key={i} className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">⚠ {a}</p>)}
      <div className="grid sm:grid-cols-3 gap-3">
        {ofertas.map((o) => <TarjetaOferta key={o.nombre} o={o} activa={o.nombre === oferta?.nombre} onElegir={() => setElegida(o.nombre)} />)}
      </div>
      {oferta && (
        <section className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-slate-700">Propuesta para el cliente — {oferta.nombre}</h2>
            <div className="flex gap-2">
              <Boton onClick={imprimir}>Imprimir / guardar PDF</Boton>
              <Boton onClick={() => descargar(`${archivo}_${oferta.nombre.toLowerCase().replace(/\s+/g, '_')}.html`, new Blob([oferta.propuesta_html], { type: 'text/html;charset=utf-8' }))}>Descargar HTML</Boton>
            </div>
          </div>
          <iframe ref={marco} title="Propuesta" sandbox="allow-same-origin allow-modals" srcDoc={oferta.propuesta_html}
            className="w-full h-[70vh] min-h-[28rem] rounded border border-slate-200 bg-white" />
        </section>
      )}
    </div>
  );
};
