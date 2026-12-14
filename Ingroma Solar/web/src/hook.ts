import { useEffect, useRef, useState } from 'react';
import { calcular } from './python';
import type { Resultado } from './types';

export type EstadoCalculo = { estado: 'calculando' | 'listo'; resultado: Resultado | null };

// Recalcula la cotización cada vez que cambian los datos o llega el clima (con una pausa corta al tipear). Si llega
// una respuesta vieja mientras ya hay otra consulta en curso, se descarta. `climaId` identifica el clima vigente sin
// tener que comparar el año completo de datos.
export const useCalculo = (tipo: string, datos: Record<string, string>, clima: unknown, climaId: string, habilitado: boolean): EstadoCalculo => {
  const [estado, setEstado] = useState<EstadoCalculo>({ estado: 'calculando', resultado: null });
  const turno = useRef(0);
  const climaVigente = useRef(clima);
  climaVigente.current = clima;
  const clave = JSON.stringify([tipo, datos, climaId]);
  useEffect(() => {
    if (!habilitado) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, estado: 'calculando' }));
    const t = setTimeout(async () => {
      let resultado: Resultado;
      try { resultado = await calcular(tipo, datos, climaVigente.current); }
      catch (e) { resultado = { ok: false, error: e instanceof Error ? e.message : String(e) }; }
      if (mio === turno.current) setEstado({ estado: 'listo', resultado });
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, habilitado]);
  return estado;
};
