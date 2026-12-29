import React from 'react';
import { AlertTriangle, CheckCircle, LucideIcon, XCircle } from 'lucide-react';
import type { VerificationCheck } from '../types';
import { ESTIMATED_CHECKS_NOTE, ESTIMATED_CHECKS_TITLE } from '../constants';
import { fmt, fmtCheck } from '../utils/format';

// Piezas de los paneles de resultados, iguales en los dos sistemas.

export const Tarjeta: React.FC<{ icono?: LucideIcon; titulo: string; derecha?: React.ReactNode; children: React.ReactNode }> = ({ icono: Icono, titulo, derecha, children }) => (
  <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
    <div className="flex items-center gap-2 mb-4 border-b pb-2">
      {Icono && <Icono size={18} className="text-slate-600" />}
      <h3 className="font-semibold text-slate-800 mr-auto">{titulo}</h3>
      {derecha}
    </div>
    {children}
  </div>
);

// Dato destacado: neutro, o verde/rojo según verifique
export const Dato: React.FC<{ titulo: string; valor: React.ReactNode; nota?: React.ReactNode; ok?: boolean }> = ({ titulo, valor, nota, ok }) => {
  const [caja, texto] = ok === undefined ? ['bg-blue-50 border-blue-100', 'text-blue-700']
    : ok ? ['bg-emerald-50 border-emerald-100', 'text-emerald-700'] : ['bg-red-50 border-red-100', 'text-red-700'];
  return (
    <div className={`p-4 rounded-xl border ${caja}`}>
      <p className={`text-xs font-semibold ${texto}`}>{titulo}</p>
      <p className="text-2xl font-bold text-slate-800 mt-1">{valor}</p>
      {nota && <p className="text-xs text-slate-500 mt-1">{nota}</p>}
    </div>
  );
};

export const Detalle: React.FC<{ titulo: string; valor: React.ReactNode; nota?: React.ReactNode; color?: string }> = ({ titulo, valor, nota, color = 'text-slate-800' }) => (
  <div className="bg-slate-50 p-3 rounded border border-slate-100">
    <p className="text-xs text-slate-500">{titulo}</p>
    <p className={`text-lg font-bold ${color}`}>{valor}</p>
    {nota && <p className="text-xs text-slate-500 mt-1">{nota}</p>}
  </div>
);

const Fila: React.FC<{ c: VerificationCheck }> = ({ c }) => {
  const Icono = c.passed ? CheckCircle : XCircle;
  const uso = c.limit > 0 ? Math.abs(c.value) / c.limit : undefined;
  return (
    <div className="flex items-center justify-between gap-3 p-3 border-b border-slate-100 last:border-0">
      <div className="flex gap-3">
        <Icono size={20} aria-label={c.passed ? 'Verifica' : 'No verifica'} className={`flex-none ${c.passed ? 'text-emerald-500' : 'text-red-500'}`} />
        <div>
          <span className="text-sm font-medium text-slate-700">{c.label}</span>
          {c.estimated && (
            <span title={ESTIMATED_CHECKS_NOTE} className="ml-2 text-[10px] font-bold uppercase tracking-wide text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">estimada</span>
          )}
          {c.info && <p className={`text-xs mt-0.5 ${c.passed ? 'text-slate-500' : 'font-semibold text-red-600'}`}>{c.info}</p>}
        </div>
      </div>
      <div className="text-right whitespace-nowrap text-sm">
        <span className={`font-bold ${c.passed ? 'text-slate-700' : 'text-red-600'}`}>{fmtCheck(c.value, c.unit)}</span>
        <span className="text-xs text-slate-500 ml-1">/ {fmtCheck(c.limit, c.unit)} {c.unit}</span>
        {uso !== undefined && <p className="text-xs text-slate-500">{fmt(uso * 100)} %</p>}
      </div>
    </div>
  );
};

export const Verificaciones: React.FC<{ id: string; pieza: string; checks: VerificationCheck[]; nota?: string }> = ({ id, pieza, checks, nota }) => (
  <>
    <div id={id} className="scroll-mt-14 bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
      <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex justify-between items-center gap-3">
        <h3 className="font-semibold text-slate-800">Verificaciones</h3>
        <span className="text-xs bg-slate-200 text-slate-600 px-2 py-1 rounded">{pieza}</span>
      </div>
      {checks.map((c) => <Fila key={c.label} c={c} />)}
      {nota && <p className="px-4 py-2 text-[11px] text-slate-500 bg-slate-50 border-t border-slate-100">{nota}</p>}
    </div>
    {checks.some((c) => c.estimated) && (
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-4" role="note">
        <p className="text-xs font-semibold text-amber-900 flex gap-2"><AlertTriangle size={14} className="flex-none mt-0.5" />{ESTIMATED_CHECKS_TITLE}</p>
        <p className="text-xs text-amber-800 mt-1 ml-6">{ESTIMATED_CHECKS_NOTE}</p>
      </div>
    )}
  </>
);

export const Avisos: React.FC<{ avisos: string[] }> = ({ avisos }) => (avisos.length === 0 ? null : (
  <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-1">
    {avisos.map((a) => <p key={a} className="text-xs text-amber-800 flex gap-2"><AlertTriangle size={14} className="flex-none mt-0.5" />{a}</p>)}
  </div>
));
