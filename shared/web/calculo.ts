import { useEffect, useRef, useState } from 'react';

export type EstadoCalculo<R> = { estado: 'calculando' | 'listo'; resultado: R | null };
export type ConError = { ok: boolean; error?: string };

// Recalcula cada vez que cambian los datos (`clave` los identifica), con una pausa corta al tipear. Si llega una respuesta
// vieja mientras ya hay otra consulta en curso, se descarta.
export const useCalculo = <R extends ConError>(clave: string, habilitado: boolean, calcular: () => Promise<R>, pausa = 300): EstadoCalculo<R> => {
  const [estado, setEstado] = useState<EstadoCalculo<R>>({ estado: 'calculando', resultado: null });
  const turno = useRef(0);
  const vigente = useRef(calcular);
  vigente.current = calcular;
  useEffect(() => {
    if (!habilitado) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, estado: 'calculando' }));
    const t = setTimeout(async () => {
      let resultado: R;
      try { resultado = await vigente.current(); }
      catch (e) { resultado = { ok: false, error: e instanceof Error ? e.message : String(e) } as R; }
      if (mio === turno.current) setEstado({ estado: 'listo', resultado });
    }, pausa);
    return () => clearTimeout(t);
  }, [clave, habilitado, pausa]);
  return estado;
};
