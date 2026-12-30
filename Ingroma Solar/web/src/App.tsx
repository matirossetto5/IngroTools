import { useEffect, useMemo, useState } from 'react';
import { AvisoArchivo, Cabecera } from '@comun/Cabecera';
import { useCalculo } from '@comun/calculo';
import { useDocumento } from '@comun/documento';
import { useCatalogos } from '@comun/python';
import { BarraTipologia, conValores, Formulario, numero, valoresDe, type Valores } from '@comun/tipologias';
import { EstadoMotor } from '@comun/ui';
import { PanelResultado } from './components/Resultado';
import { pedirClima, type OrigenClima, type Tmy } from './clima';
import { calcular, exportar } from './python';
import { DOCUMENTO } from './storage';
import type { Catalogos, Resultado } from './types';

const ORIGEN: Record<OrigenClima, string> = {
  red: 'descargado ahora', incluido: 'incluido en la app', guardado: 'guardado en este dispositivo', ninguno: 'sin conexión a PVGIS',
};

export default function App() {
  const doc = useDocumento(DOCUMENTO);
  const { estado, cambiar } = doc;
  const { cat, error } = useCatalogos<Catalogos>();
  const [clima, setClima] = useState<{ tmy: Tmy | null; origen: OrigenClima; id: string; buscando: boolean }>({ tmy: null, origen: 'ninguno', id: '', buscando: true });
  const [intento, setIntento] = useState(0);

  const tipo = cat?.tipologias.find((t) => t.id === estado.tipologia) ?? cat?.tipologias[0];
  const valores = useMemo<Valores>(() => (tipo ? valoresDe(estado, tipo) : {}), [tipo, estado]);
  // Ubicación: una ciudad de la lista (con su clima incluido) o coordenadas propias (clima pedido en el momento).
  const ubicacion = useMemo(() => {
    if (!cat) return undefined;
    if (valores.ciudad === 'coordenadas') {
      const lat = numero(valores.lat);
      const lon = numero(valores.lon);
      return lat !== null && lon !== null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
        ? { clave: `${lat.toFixed(3)},${lon.toFixed(3)}`, lat, lon, archivo: undefined } : undefined;
    }
    const c = cat.ciudades.find((x) => x.etiqueta === valores.ciudad);
    return c ? { clave: c.etiqueta, lat: c.lat, lon: c.lon, archivo: c.clima } : undefined;
  }, [cat, valores.ciudad, valores.lat, valores.lon]);

  // El clima se pide al cambiar de lugar, no en cada tecla: con coordenadas se espera a que se deje de tipear.
  useEffect(() => {
    if (!cat) return;
    // Sin lugar válido (coordenadas incompletas, ciudad de un archivo viejo): se calcula igual y Python avisa qué falta.
    if (!ubicacion) return setClima({ tmy: null, origen: 'ninguno', id: `sin-lugar|${valores.ciudad}`, buscando: false });
    let vigente = true;
    setClima((c) => ({ ...c, buscando: true }));
    const t = setTimeout(() => {
      pedirClima(ubicacion.lat, ubicacion.lon, ubicacion.archivo)
        .then((r) => { if (vigente) setClima({ ...r, id: `${ubicacion.clave}|${r.origen}`, buscando: false }); });
    }, ubicacion.archivo ? 0 : 800);
    return () => { vigente = false; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cat, ubicacion?.clave, intento]);

  // Sin conexión se calculó con cielo despejado: al volver internet se pide el clima de nuevo.
  useEffect(() => {
    if (clima.buscando || clima.origen !== 'ninguno' || !ubicacion) return;
    const reintentar = () => setIntento((n) => n + 1);
    window.addEventListener('online', reintentar);
    return () => window.removeEventListener('online', reintentar);
  }, [clima, ubicacion]);

  const calculo = useCalculo<Resultado>(JSON.stringify([tipo?.id, valores, clima.id]), !!tipo && !clima.buscando,
    () => calcular(tipo!.id, valores, clima.tmy), 350);

  return (
    <div className="min-h-screen">
      <Cabecera nombre="Solar" detalle="cotización rápida" fondo="bg-[#4b5532] border-b-4 border-[#d1c033]" doc={doc} />
      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <AvisoArchivo doc={doc} />
        <EstadoMotor listo={!!cat} error={error} megas={60} />
        {cat && tipo && (
          <>
            <BarraTipologia tipo={tipo} doc={doc} />
            <div className="grid lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)] gap-4 items-start">
              <Formulario tipo={tipo} valores={valores} onChange={(k, v) => cambiar((e) => conValores(e, tipo, { ...valoresDe(e, tipo), [k]: v }))} />
              <PanelResultado calculo={calculo} archivo="propuesta_solar" climaTexto={clima.buscando ? 'buscando el clima del lugar…' : ORIGEN[clima.origen]}
                exportar={(f, o) => exportar(f, valores, clima.tmy, o)} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
