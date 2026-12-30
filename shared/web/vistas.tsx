import React, { useEffect, useRef, useState } from 'react';

// Piezas del panel «Modelo 3D y esquemas», iguales en todas las herramientas que lo tienen.

export type Pestana3D = '3d' | 'esquemas';

export const Pestanas3D: React.FC<{ activa: Pestana3D; color: string; onElegir: (p: Pestana3D) => void }> = ({ activa, color, onElegir }) => (
  <div className="flex gap-1 border-b border-slate-200" role="tablist">
    {([['3d', 'Modelo 3D'], ['esquemas', 'Esquemas 2D']] as const).map(([p, texto]) => (
      <button key={p} type="button" role="tab" aria-selected={activa === p} onClick={() => onElegir(p)} style={activa === p ? { color, borderColor: color } : undefined}
        className={`px-3 py-1.5 text-sm font-medium border-b-2 -mb-px ${activa === p ? '' : 'border-transparent text-slate-500'}`}>{texto}</button>
    ))}
  </div>
);

export const AyudaVisor: React.FC<{ children?: React.ReactNode }> = ({ children }) => (
  <p className="text-[11px] text-slate-500">
    Arrastrá para girar · dos dedos, Shift o botón derecho para desplazar · rueda o pellizco para acercar · doble clic restablece. {children}
  </p>
);

// Respuesta más nueva gana: si se pide otra cosa antes de que llegue la anterior, la vieja se descarta.
export const usePedido = <T,>(pedir: (() => Promise<T>) | null, clave: string) => {
  const [estado, setEstado] = useState<{ valor: T | null; error: string; cargando: boolean }>({ valor: null, error: '', cargando: false });
  const turno = useRef(0);
  useEffect(() => {
    if (!pedir) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, cargando: true }));
    pedir().then(
      (valor) => { if (mio === turno.current) setEstado({ valor, error: '', cargando: false }); },
      (e) => { if (mio === turno.current) setEstado({ valor: null, error: e instanceof Error ? e.message : String(e), cargando: false }); },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave]);
  return estado;
};

/** Saca el prólogo XML/DOCTYPE del SVG de matplotlib (dentro de HTML sobra) y lo deja escalable. */
export const limpiarSvg = (svg: string) => {
  const inicio = svg.indexOf('<svg');
  let s = inicio >= 0 ? svg.slice(inicio) : svg;
  s = s.replace(/<svg([^>]*?)\swidth="[^"]*"/, '<svg$1').replace(/<svg([^>]*?)\sheight="[^"]*"/, '<svg$1');
  return s;
};
