import React, { useEffect, useRef, useState } from 'react';
import { Boton } from './ui';

// Preguntas con botones propios (el `confirm` del navegador solo tiene Aceptar y Cancelar). `preguntar` devuelve el valor
// del botón elegido, o null si se canceló (Esc, clic afuera). Hace falta un <Dialogos /> montado (lo pone `arranque`).
type Pregunta = { titulo: string; texto: string; botones: { valor: string | null; texto: string; principal?: boolean }[] };
type Pendiente = Pregunta & { responder: (v: string | null) => void };

let mostrar: ((p: Pendiente | null) => void) | null = null;

export const preguntar = (p: Pregunta): Promise<string | null> => new Promise((resolver) => {
  if (!mostrar) { resolver(window.confirm(`${p.titulo}\n\n${p.texto}`) ? p.botones[p.botones.length - 2]?.valor ?? '' : null); return; }
  const poner = mostrar;
  poner({ ...p, responder: (v) => { poner(null); resolver(v); } });
});

export const confirmar = async (titulo: string, texto: string, si: string): Promise<boolean> =>
  await preguntar({ titulo, texto, botones: [{ valor: 'si', texto: si, principal: true }, { valor: null, texto: 'Cancelar' }] }) === 'si';

export const Dialogos: React.FC = () => {
  const [p, setP] = useState<Pendiente | null>(null);
  const caja = useRef<HTMLDialogElement>(null);
  useEffect(() => { mostrar = setP; return () => { mostrar = null; }; }, []);
  useEffect(() => { if (p) caja.current?.showModal(); }, [p]);
  if (!p) return null;
  return (
    <dialog ref={caja} aria-labelledby="dialogo-titulo" onCancel={(e) => { e.preventDefault(); p.responder(null); }}
      onClick={(e) => { if (e.target === caja.current) p.responder(null); }}
      className="rounded-xl p-0 w-[min(26rem,calc(100vw-2rem))] shadow-2xl backdrop:bg-slate-900/50 m-auto">
      <div className="p-5 space-y-3">
        <h2 id="dialogo-titulo" className="text-base font-semibold text-slate-800">{p.titulo}</h2>
        <p className="text-sm text-slate-600 leading-relaxed">{p.texto}</p>
        <div className="flex flex-wrap justify-end gap-2 pt-1">
          {p.botones.map((b) => (
            <Boton key={b.texto} autoFocus={b.principal} variante={b.principal ? 'primario' : 'borde'} onClick={() => p.responder(b.valor)}>{b.texto}</Boton>
          ))}
        </div>
      </div>
    </dialog>
  );
};
