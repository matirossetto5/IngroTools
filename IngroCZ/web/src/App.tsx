import { AvisoArchivo, Cabecera } from '@comun/Cabecera';
import { useCalculo } from '@comun/calculo';
import { useDocumento } from '@comun/documento';
import { DatosObra, encabezadoObra } from '@comun/obra';
import { useCatalogos } from '@comun/python';
import { BarraTipologia, conHipotesis, conValores, Formulario, Pestanas, valoresDe, type Valores } from '@comun/tipologias';
import { EstadoMotor } from '@comun/ui';
import { TablaHipotesis } from './components/Hipotesis';
import { PanelResultado } from './components/Resultado';
import { calcular, exportar } from './python';
import { DOCUMENTO } from './storage';
import type { Catalogos, Resultado } from './types';

const COLOR = '#1f3a5f';

export default function App() {
  const doc = useDocumento(DOCUMENTO);
  const { estado, cambiar } = doc;
  const { cat, error } = useCatalogos<Catalogos>();

  const tipo = cat?.tipologias.find((t) => t.id === estado.tipologia) ?? cat?.tipologias[0];
  const valores: Valores = tipo ? valoresDe(estado, tipo) : {};
  const hipotesis = (tipo && estado.hipotesis[tipo.id]) || tipo?.hipotesis || [];
  const calculo = useCalculo<Resultado>(JSON.stringify([tipo?.id, valores, hipotesis]), !!tipo, () => calcular(tipo!.id, valores, hipotesis), 350);

  return (
    <div className="min-h-screen">
      <Cabecera nombre="IngroCZ" detalle="correas C y Z · CIRSOC 303" fondo="bg-[#1f3a5f]" doc={doc} />
      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <AvisoArchivo doc={doc} />
        <DatosObra ident={estado.ident} onChange={(ident) => cambiar((e) => ({ ...e, ident }))} />
        <EstadoMotor listo={!!cat} error={error} megas={15} />
        {cat && tipo && (
          <>
            <Pestanas pestanas={cat.tipologias} activa={tipo.id} color={COLOR} onElegir={(tipologia) => cambiar((e) => ({ ...e, tipologia }))} />
            <BarraTipologia tipo={tipo} doc={doc} />
            <div className="grid lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] gap-4 items-start">
              <div className="space-y-3 min-w-0">
                <Formulario tipo={tipo} valores={valores} onChange={(k, v) => cambiar((e) => conValores(e, tipo, { ...valoresDe(e, tipo), [k]: v }))} />
                <TablaHipotesis tiposAccion={cat.tipos_accion} filas={hipotesis} onChange={(filas) => cambiar((e) => conHipotesis(e, tipo, filas))} />
              </div>
              <PanelResultado calculo={calculo} titulo={tipo.titulo} archivo={`memoria_ingrocz_${tipo.id}`} obra={estado.ident.Obra}
                encabezado={encabezadoObra(estado.ident)} exportar={(f) => exportar(f, tipo.id, valores, hipotesis, estado.ident)} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
