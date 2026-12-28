import React, { useState } from 'react';

// Campos de formulario y botones de todas las herramientas web.
export const Grupo: React.FC<{ titulo: string; children: React.ReactNode }> = ({ titulo, children }) => (
  <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
    <h2 className="text-sm font-semibold text-slate-700">{titulo}</h2>
    {children}
  </section>
);

// En el celular el texto es de 16 px: con menos, el iPhone agranda la página al tocar un campo.
const comun = 'w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-base sm:text-sm bg-white focus:outline-none focus:ring-2 focus:ring-sky-300';
export const claseEntrada = `${comun} read-only:bg-slate-100 read-only:text-slate-500`;

// `nota` queda a la vista debajo del campo; `ayuda` se despliega con el botón «?» (en el celular no hay cursor que la muestre).
type Rotulo = { etiqueta: string; unidad?: string; ayuda?: string; nota?: string };

export const Campo: React.FC<Rotulo & { children: React.ReactNode }> = ({ etiqueta, unidad, children, ayuda, nota }) => {
  const [ver, setVer] = useState(false);
  return (
    <label className="block" title={ayuda || undefined}>
      <span className="flex items-baseline justify-between gap-1 text-xs text-slate-600 mb-0.5">
        <span>
          {etiqueta}
          {ayuda && (
            <button type="button" tabIndex={-1} aria-label={`Ayuda sobre ${etiqueta}`} aria-expanded={ver} onClick={(e) => { e.preventDefault(); setVer(!ver); }}
              className="ml-1 h-4 w-4 rounded-full bg-slate-200 text-slate-600 text-[10px] leading-4 text-center align-text-top">?</button>
          )}
        </span>
        {unidad && <span className="text-slate-400 whitespace-nowrap">{unidad}</span>}
      </span>
      {children}
      {ver && <span className="block text-[11px] text-slate-600 bg-slate-100 rounded px-2 py-1 mt-1">{ayuda}</span>}
      {nota && <span className="block text-[11px] text-slate-500 mt-0.5">{nota}</span>}
    </label>
  );
};

type Entrada = Rotulo & { valor: string; onChange: (v: string) => void };

export const Numero: React.FC<Entrada & { soloLectura?: boolean; placeholder?: string }> = ({ valor, onChange, soloLectura, placeholder, ...rotulo }) => (
  <Campo {...rotulo}>
    <input type="text" inputMode="decimal" className={claseEntrada} value={valor} readOnly={soloLectura} placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)} />
  </Campo>
);

export const Texto: React.FC<Entrada & { lista?: string; placeholder?: string }> = ({ valor, onChange, lista, placeholder, ...rotulo }) => (
  <Campo {...rotulo}>
    <input type="text" className={claseEntrada} value={valor} list={lista} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
  </Campo>
);

export const Seleccion: React.FC<Entrada & { opciones: (string | [string, string])[] }> = ({ valor, opciones, onChange, ...rotulo }) => (
  <Campo {...rotulo}>
    <select className={comun} value={valor} onChange={(e) => onChange(e.target.value)}>
      {opciones.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return <option key={v} value={v}>{t}</option>; })}
    </select>
  </Campo>
);

export const Casilla: React.FC<{ etiqueta: string; valor: boolean; onChange: (v: boolean) => void; ayuda?: string }> = ({ etiqueta, valor, onChange, ayuda }) => (
  <label className="flex items-center gap-2 text-sm text-slate-700" title={ayuda || undefined}>
    <input type="checkbox" checked={valor} onChange={(e) => onChange(e.target.checked)} />{etiqueta}
  </label>
);

const VARIANTES = {
  primario: 'bg-slate-900 text-white',
  borde: 'border border-slate-300 text-slate-700 bg-white hover:bg-slate-50',
  barra: 'border border-white/40 text-white hover:bg-white/10', // sobre la barra de color de la herramienta
};

export const Boton: React.FC<React.ButtonHTMLAttributes<HTMLButtonElement> & { variante?: keyof typeof VARIANTES }> = ({ variante = 'borde', className = '', ...p }) => (
  <button type="button" {...p} className={`rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-40 ${VARIANTES[variante]} ${className}`} />
);

export const Dos: React.FC<{ children: React.ReactNode }> = ({ children }) => <div className="grid grid-cols-2 gap-3">{children}</div>;

// Mientras arranca Python, o si no pudo arrancar.
export const EstadoMotor: React.FC<{ listo: boolean; error: string; megas: number }> = ({ listo, error, megas }) => {
  if (error) {
    return (
      <div role="alert" className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3 flex flex-wrap items-center gap-3">
        <span className="mr-auto">{error}</span><Boton onClick={() => window.location.reload()}>Reintentar</Boton>
      </div>
    );
  }
  return listo ? null : <p className="text-sm text-slate-500">Iniciando el motor de cálculo… (la primera vez baja unos {megas} MB; después queda guardado y funciona sin conexión)</p>;
};
