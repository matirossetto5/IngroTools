import { useEffect, useState } from 'react';
import { Cabecera, AvisoArchivo } from '@comun/Cabecera';
import { useCalculo } from '@comun/calculo';
import { useDocumento } from '@comun/documento';
import { DatosObra } from '@comun/obra';
import { useCatalogos } from '@comun/python';
import { ErrorCalculo, Memoria } from '@comun/resultado';
import { Pestanas } from '@comun/tipologias';
import { Boton, EstadoMotor } from '@comun/ui';
import { Canales } from './tabs/Canales';
import { Bajantes } from './tabs/Bajantes';
import { Conductales } from './tabs/Conductales';
import { Presion } from './tabs/Presion';
import { esquemasHtml, PanelResultado } from './components/Resultado';
import { calcular, exportar, memoriaCompleta, pedidoMemoria, type Parte } from './python';
import { DOCUMENTO } from './storage';
import { PESTANAS, type Catalogos, type Estado, type Pestana, type Resultado } from './types';

const usePestana = (id: Pestana, estado: Estado, listo: boolean) => {
  const datos = { ...estado[id], identificacion: estado.ident };
  return useCalculo<Resultado>(JSON.stringify(datos), listo, () => calcular(id, datos), 250);
};

export default function App() {
  const doc = useDocumento(DOCUMENTO);
  const { estado, cambiar } = doc;
  const { cat, error } = useCatalogos<Catalogos>();
  const [activa, setActiva] = useState<Pestana>('canales');
  const [completa, setCompleta] = useState<{ html: string; txt: string; partes: Parte[] } | null>(null);
  const [errorCompleta, setErrorCompleta] = useState('');

  const listo = cat !== null;
  const calculos = {
    canales: usePestana('canales', estado, listo),
    bajantes: usePestana('bajantes', estado, listo),
    conductales: usePestana('conductales', estado, listo),
    presion: usePestana('presion', estado, listo),
  };
  // Si cambia algún dato, la memoria completa que se estaba mirando ya no corresponde.
  useEffect(() => { setCompleta(null); setErrorCompleta(''); }, [estado]);
  const calculando = PESTANAS.some((p) => calculos[p.id].estado === 'calculando');

  const armarCompleta = async () => {
    const partes = PESTANAS.map((p) => ({ nombre: p.memoria, r: calculos[p.id].resultado })).filter((x): x is Parte => !!(x.r?.ok && x.r.segmentos));
    const r = await memoriaCompleta(pedidoMemoria(estado.ident, partes))
      .catch((e) => ({ ok: false, error: String(e?.message ?? e), memoria_html: '', memoria_txt: '' }));
    if (r.ok) setCompleta({ html: r.memoria_html!, txt: r.memoria_txt!, partes });
    else setErrorCompleta(r.error ?? 'No se pudo armar la memoria.');
  };

  const pest = PESTANAS.find((p) => p.id === activa)!;
  return (
    <div className="min-h-screen">
      <Cabecera nombre="Ingrohydra" detalle="desagües pluviales y presión" fondo="bg-[#1a3b5d]" doc={doc} />
      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <AvisoArchivo doc={doc} />
        <DatosObra ident={estado.ident} onChange={(ident) => cambiar((e) => ({ ...e, ident }))} />
        <Pestanas pestanas={PESTANAS.map((p) => ({ id: p.id, titulo: p.nombre }))} activa={activa} color="#1a3b5d" onElegir={(id) => setActiva(id as Pestana)} />
        <EstadoMotor listo={listo} error={error} megas={12} />

        {cat && (
          <div className="grid lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] gap-4 items-start">
            <div>
              {activa === 'canales' && <Canales d={estado.canales} cat={cat} onChange={(canales) => cambiar((e) => ({ ...e, canales }))} />}
              {activa === 'bajantes' && <Bajantes d={estado.bajantes} cat={cat} canales={calculos.canales.resultado?.porBajada} onChange={(bajantes) => cambiar((e) => ({ ...e, bajantes }))} />}
              {activa === 'conductales' && <Conductales d={estado.conductales} cat={cat} onChange={(conductales) => cambiar((e) => ({ ...e, conductales }))} />}
              {activa === 'presion' && <Presion d={estado.presion} cat={cat} onChange={(presion) => cambiar((e) => ({ ...e, presion }))} />}
            </div>
            <PanelResultado calculo={calculos[activa]} titulo={pest.nombre} archivo={`memoria_ingrohydra_${activa}`} obra={estado.ident.Obra}
              exportar={(f) => exportar(f, estado.ident, [{ nombre: pest.memoria, r: calculos[activa].resultado! }])} />
          </div>
        )}

        {cat && (
          <section className="space-y-3">
            <Boton variante="primario" disabled={calculando} onClick={armarCompleta}>Memoria completa (todas las pestañas calculadas)</Boton>
            {errorCompleta && <ErrorCalculo>{errorCompleta}</ErrorCalculo>}
            {completa && (
              <Memoria titulo="Memoria de cálculo — completa" obra={estado.ident.Obra} archivo="memoria_ingrohydra" html={completa.html} txt={completa.txt} figuras={() => completa.partes.map((x) => esquemasHtml(x.r.esquemas)).join('')}
                exportar={(f) => exportar(f, estado.ident, completa.partes)} />
            )}
          </section>
        )}
      </main>
    </div>
  );
}
