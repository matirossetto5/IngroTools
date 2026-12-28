import React from 'react';
import { objeto, soloTextos, texto } from './almacen';
import { confirmar } from './Dialogo';
import type { Documento } from './documento';
import { normalizarIdent, type Identificacion } from './obra';
import { Boton, Casilla, Numero, Seleccion, Texto } from './ui';

// Herramientas cuyo formulario sale de la especificación de `web_api.py`: tipologías con secciones, campos y condiciones.
export type Condicion = Record<string, string[]>;
export type Valores = Record<string, string>;

type Base = { etiqueta: string; si?: Condicion; ayuda?: string };
export type CampoComun =
  | (Base & { tipo: 'num'; k: string; unidad?: string })
  | (Base & { tipo: 'texto'; k: string })
  | (Base & { tipo: 'combo'; k: string; opciones: [string, string][]; unidad?: string })
  | (Base & { tipo: 'check'; k: string })
  | (Base & { tipo: 'nota' });

export type Seccion<C = CampoComun> = { titulo: string; abierta: boolean; campos: C[]; si?: Condicion; si_altura?: { min?: number; max?: number } };
export type Tipologia<C = CampoComun> = { id: string; titulo: string; subtitulo?: string; secciones: Seccion<C>[]; defectos: Valores };

// Una hipótesis de carga: tipo de acción, nombre y valores, todo como texto (igual que el escritorio).
export type Hipotesis = Record<string, string>;

export type EstadoTipologias = {
  tipologia: string;
  ident: Identificacion;
  datos: Record<string, Valores>;            // solo las tipologías tocadas (las demás usan los valores iniciales)
  hipotesis: Record<string, Hipotesis[]>;    // si falta, se usan las hipótesis iniciales
};

// Lo guardado se valida campo por campo: un archivo viejo o incompleto vuelve a los valores iniciales en lo que falte.
export const normalizarTipologias = (inicial: EstadoTipologias, g: unknown): EstadoTipologias => {
  const o = objeto(g);
  return {
    tipologia: texto(o.tipologia, inicial.tipologia),
    ident: normalizarIdent(o.ident),
    datos: Object.fromEntries(Object.entries(objeto(o.datos)).map(([t, d]) => [t, soloTextos(d)] as const).filter(([, d]) => Object.keys(d).length > 0)),
    hipotesis: Object.fromEntries(Object.entries(objeto(o.hipotesis))
      .filter((e): e is [string, unknown[]] => Array.isArray(e[1]) && e[1].length > 0).map(([t, f]) => [t, f.map(soloTextos)])),
  };
};

/** Lo que cuenta como dato: la pestaña elegida no. */
export const sinPestana = <E extends EstadoTipologias>({ tipologia: _, ...e }: E): Omit<E, 'tipologia'> => e;

export const valoresDe = (e: EstadoTipologias, t: Tipologia<unknown>): Valores => ({ ...t.defectos, ...e.datos[t.id] });

const sin = <T,>(o: Record<string, T>, clave: string): Record<string, T> => Object.fromEntries(Object.entries(o).filter(([k]) => k !== clave));

// Se guardan todos los valores de la tipología, no solo los que difieren de los iniciales: si en una versión futura cambia
// un valor inicial, un archivo viejo tiene que seguir dando lo mismo.
export const conValores = <E extends EstadoTipologias>(e: E, t: Tipologia<unknown>, nuevos: Valores): E => {
  const iguales = Object.keys({ ...t.defectos, ...nuevos }).every((k) => nuevos[k] === t.defectos[k]);
  return { ...e, datos: iguales ? sin(e.datos, t.id) : { ...e.datos, [t.id]: nuevos } };
};

export const conHipotesis = <E extends EstadoTipologias>(e: E, t: Tipologia<unknown>, filas: Hipotesis[]): E =>
  ({ ...e, hipotesis: { ...e.hipotesis, [t.id]: filas } });

export const cumple = (c: Condicion | undefined, v: Valores): boolean =>
  !c || Object.entries(c).every(([k, vals]) => vals.includes(v[k] ?? ''));

/** Número escrito con coma o punto; null si está vacío o no es un número. */
export const numero = (t: string | undefined): number | null => {
  const s = String(t ?? '').trim().replace(',', '.');
  const x = Number(s);
  return s === '' || Number.isNaN(x) ? null : x;
};

export const seccionVisible = (s: Seccion<unknown>, v: Valores): boolean => {
  if (!cumple(s.si, v)) return false;
  if (!s.si_altura) return true;
  const h = numero(v.altura);
  if (s.si_altura.max !== undefined) return h === null || h <= s.si_altura.max;
  if (s.si_altura.min !== undefined) return h !== null && h > s.si_altura.min;
  return true;
};

const campoComun = (c: CampoComun, i: number, valores: Valores, onChange: (k: string, v: string) => void): React.ReactNode => {
  switch (c.tipo) {
    case 'nota':
      return <p key={i} className="text-[11px] text-slate-500 leading-snug">{c.etiqueta}</p>;
    case 'num':
      return <Numero key={c.k} etiqueta={c.etiqueta} unidad={c.unidad} ayuda={c.ayuda} valor={valores[c.k] ?? ''} onChange={(v) => onChange(c.k, v)} />;
    case 'texto':
      return <Texto key={c.k} etiqueta={c.etiqueta} ayuda={c.ayuda} valor={valores[c.k] ?? ''} onChange={(v) => onChange(c.k, v)} />;
    case 'combo':
      return <Seleccion key={c.k} etiqueta={c.etiqueta} unidad={c.unidad} ayuda={c.ayuda} valor={valores[c.k] ?? ''} opciones={c.opciones} onChange={(v) => onChange(c.k, v)} />;
    case 'check':
      return <Casilla key={c.k} etiqueta={c.etiqueta} ayuda={c.ayuda} valor={valores[c.k] === '1'} onChange={(v) => onChange(c.k, v ? '1' : '')} />;
  }
};

type PropsFormulario<C> = {
  tipo: Tipologia<C>;
  valores: Valores;
  onChange: (k: string, v: string) => void;
  columnas?: 1 | 2;
  // Campos propios de la herramienta: devuelve undefined para los que se dibujan como siempre.
  propio?: (c: C) => React.ReactNode | undefined;
};

// Formulario genérico: lo dibuja a partir de la especificación de `web_api.py` (secciones, campos y condiciones).
export const Formulario = <C extends { tipo: string; si?: Condicion }>({ tipo, valores, onChange, columnas = 2, propio }: PropsFormulario<C>) => (
  <div className="space-y-3">
    {tipo.secciones.filter((s) => seccionVisible(s, valores)).map((s) => (
      <details key={`${tipo.id}-${s.titulo}`} open={s.abierta} className="bg-white rounded-xl border border-slate-200 p-4">
        <summary className="text-sm font-semibold text-slate-700 cursor-pointer select-none">{s.titulo}</summary>
        <div className={columnas === 1 ? 'space-y-2.5 mt-3'
          : 'grid grid-cols-2 gap-x-3 gap-y-2.5 mt-3 items-end [&>p]:col-span-2 [&>label:has(input[type=checkbox])]:col-span-2'}>
          {s.campos.map((c, i) => {
            if (!cumple(c.si, valores)) return null;
            const especial = propio?.(c);
            return especial !== undefined ? especial : campoComun(c as unknown as CampoComun, i, valores, onChange);
          })}
        </div>
      </details>
    ))}
  </div>
);

type PropsPestanas = { pestanas: { id: string; titulo: string }[]; activa: string; color: string; onElegir: (id: string) => void };

export const Pestanas: React.FC<PropsPestanas> = ({ pestanas, activa, color, onElegir }) => (
  <nav className="flex gap-1 overflow-x-auto border-b border-slate-300" role="tablist" style={{ '--c': color } as React.CSSProperties}>
    {pestanas.map((p) => (
      <button key={p.id} type="button" role="tab" aria-selected={activa === p.id} onClick={() => onElegir(p.id)}
        className={`px-3 py-2 text-sm font-medium whitespace-nowrap border-b-2 -mb-px ${activa === p.id
          ? 'border-[var(--c)] text-[var(--c)]' : 'border-transparent text-slate-500'}`}>
        {p.titulo}
      </button>
    ))}
  </nav>
);

export const BarraTipologia = <E extends EstadoTipologias>({ tipo, doc }: { tipo: Tipologia<unknown>; doc: Documento<E> }) => {
  const restablecer = async () => {
    if (await confirmar('Valores iniciales', `Se borra lo cargado en «${tipo.titulo}». Se puede recuperar con Deshacer.`, 'Volver a los iniciales')) {
      doc.cambiar((e) => ({ ...e, datos: sin(e.datos, tipo.id), hipotesis: sin(e.hipotesis, tipo.id) }));
    }
  };
  return (
    <div className="flex flex-wrap items-start gap-2">
      <p className="text-xs text-slate-500 mr-auto">{tipo.subtitulo} Se recalcula al editar.</p>
      <Boton onClick={restablecer}>Valores iniciales</Boton>
    </div>
  );
};
