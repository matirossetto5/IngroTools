import React from 'react';
import { guardarLocal, leerLocal, objeto, texto } from './almacen';
import { escaparHtml } from './memoriaArchivo';
import { Campo, claseEntrada } from './ui';

// Datos de la obra: van al encabezado de las memorias. Los últimos cargados quedan a mano para las demás herramientas del
// portal (comparten el almacenamiento del navegador), así no hay que volver a escribirlos en cada una.
export const CAMPOS_IDENT = ['Obra', 'Comitente', 'Ubicación', 'Profesional', 'Revisión'] as const;
export type Identificacion = Record<(typeof CAMPOS_IDENT)[number], string>;
export const IDENT_VACIA: Identificacion = { Obra: '', Comitente: '', Ubicación: '', Profesional: '', Revisión: '' };

const CLAVE = 'ingrotools-obra-v1';

export const normalizarIdent = (x: unknown): Identificacion => {
  const o = objeto(x);
  return Object.fromEntries(CAMPOS_IDENT.map((c) => [c, texto(o[c], '')])) as Identificacion;
};
const vacia = (i: Identificacion) => CAMPOS_IDENT.every((c) => !i[c].trim());

export const ultimaObra = (): Identificacion => normalizarIdent(leerLocal(CLAVE));
export const recordarObra = (i: Identificacion): void => { if (i.Obra.trim()) guardarLocal(CLAVE, i); };

/** Para `empezar` de un documento: sin datos de obra, trae los de la última. */
export const conUltimaObra = <E extends { ident: Identificacion }>(e: E): E => {
  if (!vacia(e.ident)) return e;
  const u = ultimaObra();
  return vacia(u) ? e : { ...e, ident: u };
};

export const encabezadoObra = (ident: Identificacion): string => {
  const con = CAMPOS_IDENT.filter((c) => ident[c].trim());
  return con.length
    ? `<table style="border-collapse:collapse;margin-bottom:12px;font-size:12px">${con.map((c) =>
      `<tr><td style="padding:2px 10px 2px 0;color:#555">${c}</td><td style="padding:2px 0"><b>${escaparHtml(ident[c])}</b></td></tr>`).join('')}</table>`
    : '';
};

type PropsObra = { ident: Identificacion; onChange: (i: Identificacion) => void; children?: React.ReactNode }; // children: campos propios de la herramienta

export const DatosObra: React.FC<PropsObra> = ({ ident, onChange, children }) => {
  const u = ultimaObra();
  const otra = u.Obra.trim() && u.Obra.trim() !== ident.Obra.trim() ? u : null;
  const poner = (i: Identificacion) => { recordarObra(i); onChange(i); };
  return (
    <details className="bg-white rounded-xl border border-slate-200 p-4">
      <summary className="text-sm font-semibold text-slate-700 cursor-pointer">
        Datos de la obra {ident.Obra.trim() ? <span className="font-normal text-slate-500">— {ident.Obra}</span> : <span className="font-normal text-slate-500">(van al encabezado de la memoria)</span>}
      </summary>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-3">
        {CAMPOS_IDENT.map((c) => (
          <Campo key={c} etiqueta={c}>
            <input className={claseEntrada} value={ident[c]} onChange={(e) => poner({ ...ident, [c]: e.target.value })} />
          </Campo>
        ))}
        {children}
      </div>
      {otra && (
        <button type="button" className="mt-2 text-xs underline text-slate-600" onClick={() => onChange(otra)}>
          Usar los datos de «{otra.Obra}» (última obra cargada)
        </button>
      )}
    </details>
  );
};
