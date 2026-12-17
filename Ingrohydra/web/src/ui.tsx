import React from 'react';

export const Grupo: React.FC<{ titulo: string; children: React.ReactNode }> = ({ titulo, children }) => (
  <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
    <h2 className="text-sm font-semibold text-slate-700">{titulo}</h2>
    {children}
  </section>
);

const comun = 'w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-sky-300';
const base = `${comun} read-only:bg-slate-100 read-only:text-slate-500`;

export const Campo: React.FC<{ etiqueta: string; unidad?: string; children: React.ReactNode; ayuda?: string }> = ({ etiqueta, unidad, children, ayuda }) => (
  <label className="block">
    <span className="flex items-baseline justify-between text-xs text-slate-600 mb-0.5">
      <span>{etiqueta}</span>{unidad && <span className="text-slate-400">{unidad}</span>}
    </span>
    {children}
    {ayuda && <span className="block text-[11px] text-slate-400 mt-0.5">{ayuda}</span>}
  </label>
);

export const Numero: React.FC<{ etiqueta: string; unidad?: string; valor: string; onChange: (v: string) => void; soloLectura?: boolean; ayuda?: string; placeholder?: string }> =
  ({ etiqueta, unidad, valor, onChange, soloLectura, ayuda, placeholder }) => (
    <Campo etiqueta={etiqueta} unidad={unidad} ayuda={ayuda}>
      <input type="text" inputMode="decimal" className={base} value={valor} readOnly={soloLectura} placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)} />
    </Campo>
  );

export const Texto: React.FC<{ etiqueta: string; valor: string; onChange: (v: string) => void; lista?: string; placeholder?: string }> =
  ({ etiqueta, valor, onChange, lista, placeholder }) => (
    <Campo etiqueta={etiqueta}>
      <input type="text" className={base} value={valor} list={lista} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </Campo>
  );

export const Seleccion: React.FC<{ etiqueta: string; valor: string; opciones: (string | [string, string])[]; onChange: (v: string) => void; ayuda?: string }> =
  ({ etiqueta, valor, opciones, onChange, ayuda }) => (
    <Campo etiqueta={etiqueta} ayuda={ayuda}>
      <select className={comun} value={valor} onChange={(e) => onChange(e.target.value)}>
        {opciones.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return <option key={v} value={v}>{t}</option>; })}
      </select>
    </Campo>
  );

export const Casilla: React.FC<{ etiqueta: string; valor: boolean; onChange: (v: boolean) => void }> = ({ etiqueta, valor, onChange }) => (
  <label className="flex items-center gap-2 text-sm text-slate-700">
    <input type="checkbox" checked={valor} onChange={(e) => onChange(e.target.checked)} />{etiqueta}
  </label>
);

export const Boton: React.FC<React.ButtonHTMLAttributes<HTMLButtonElement> & { variante?: 'primario' | 'borde' }> = ({ variante = 'borde', className = '', ...p }) => (
  <button {...p} className={`rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-40 ${variante === 'primario'
    ? 'bg-slate-900 text-white' : 'border border-slate-300 text-slate-700 bg-white'} ${className}`} />
);

export const Dos: React.FC<{ children: React.ReactNode }> = ({ children }) => <div className="grid grid-cols-2 gap-3">{children}</div>;

export const claseCelda = 'border border-slate-200 px-2 py-1';
