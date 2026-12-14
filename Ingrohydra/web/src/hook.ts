import { useEffect, useRef, useState } from 'react';
import { calcular } from './python';
import type { Identificacion, Pestana, Resultado } from './types';
import type { EstadoCalculo } from './components/Resultado';

// Calcula la pestaña cada vez que cambian los datos (con una pausa corta al tipear). Si llega una respuesta vieja
// mientras ya hay otra consulta en curso, se descarta.
export const useCalculo = (pestana: Pestana, datos: unknown, ident: Identificacion, habilitado: boolean): EstadoCalculo => {
  const [estado, setEstado] = useState<EstadoCalculo>({ estado: 'calculando', resultado: null });
  const turno = useRef(0);
  const clave = JSON.stringify([datos, ident]);
  useEffect(() => {
    if (!habilitado) return;
    const mio = ++turno.current;
    setEstado((e) => ({ ...e, estado: 'calculando' }));
    const t = setTimeout(async () => {
      let resultado: Resultado;
      try { resultado = await calcular(pestana, { ...(datos as object), identificacion: ident }); }
      catch (e) { resultado = { ok: false, error: e instanceof Error ? e.message : String(e) }; }
      if (mio === turno.current) setEstado({ estado: 'listo', resultado });
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, habilitado, pestana]);
  return estado;
};
