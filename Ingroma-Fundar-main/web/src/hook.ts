import { useEffect, useRef, useState } from 'react';
import { calcular } from './python';
import type { Hipotesis, Resultado } from './types';

export type EstadoCalculo = { estado: 'calculando' | 'listo'; resultado: Resultado | null };

// Calcula la fundación cada vez que cambian los datos o las hipótesis (con una pausa corta al tipear). Si llega una
// respuesta vieja mientras ya hay otra consulta en curso, se descarta.
export const useCalculo = (tipo: string, datos: Record<string, string>, hipotesis: Hipotesis[], habilitado: boolean): EstadoCalculo => {
  const [estado, setEstado] = useState<EstadoCalculo>({ estado: 'calculando', resultado: null });
  const turno = useRef(0);
  const clave = JSON.stringify([tipo, datos, hipotesis]);
  useEffect(() => {
    if (!habilitado) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, estado: 'calculando' }));
    const t = setTimeout(async () => {
      let resultado: Resultado;
      try { resultado = await calcular(tipo, datos, hipotesis); }
      catch (e) { resultado = { ok: false, error: e instanceof Error ? e.message : String(e) }; }
      if (mio === turno.current) setEstado({ estado: 'listo', resultado });
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, habilitado]);
  return estado;
};
