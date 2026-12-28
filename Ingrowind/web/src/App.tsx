import { AvisoArchivo, Cabecera } from '@comun/Cabecera';
import { useCalculo } from '@comun/calculo';
import { useDocumento } from '@comun/documento';
import { DatosObra, encabezadoObra } from '@comun/obra';
import { useCatalogos } from '@comun/python';
import { BarraTipologia, conValores, Pestanas, valoresDe, type Valores } from '@comun/tipologias';
import { EstadoMotor } from '@comun/ui';
import { Formulario } from './components/Formulario';
import { PanelResultado } from './components/Resultado';
import { conCiudad } from './formulario';
import { calcular } from './python';
import { DOCUMENTO } from './storage';
import type { Catalogos, Resultado } from './types';

export default function App() {
  const doc = useDocumento(DOCUMENTO);
  const { estado, cambiar } = doc;
  const { cat, error } = useCatalogos<Catalogos>();

  const tipo = cat?.tipologias.find((t) => t.id === estado.tipologia) ?? cat?.tipologias[0];
  const valores: Valores = tipo ? valoresDe(estado, tipo) : {};
  const datosCalculo = { ...valores, _unidad: estado.unidad };
  const calculo = useCalculo<Resultado>(JSON.stringify([tipo?.id, datosCalculo]), !!tipo, () => calcular(tipo!.id, datosCalculo), 250);
  const derivados = calculo.resultado?.derivados ?? {};

  const editar = (k: string, v: string) => {
    if (!tipo || !cat) return;
    // Al cambiar el modo de alturas de la nave, los valores calculados quedan escritos (como en el escritorio).
    const base = k === 'modo_alturas' ? { ...valores, ...derivados } : valores;
    cambiar((e) => conValores(e, tipo, conCiudad({ ...base, [k]: v }, k, cat)));
  };

  return (
    <div className="min-h-screen">
      <Cabecera nombre="Ingrowind" detalle="viento CIRSOC 102" fondo="bg-[#1a3b5d]" doc={doc}>
        {cat && (
          <select aria-label="Unidad de presión" value={estado.unidad} onChange={(e) => cambiar((x) => ({ ...x, unidad: e.target.value }))}
            className="rounded-lg bg-transparent border border-white/40 px-2 py-1.5 text-sm [&>option]:text-slate-900">
            {cat.unidades.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        )}
      </Cabecera>

      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <AvisoArchivo doc={doc} />
        <DatosObra ident={estado.ident} onChange={(ident) => cambiar((e) => ({ ...e, ident }))} />
        <EstadoMotor listo={!!cat} error={error} megas={12} />
        {cat && tipo && (
          <>
            <Pestanas pestanas={cat.tipologias} activa={tipo.id} color="#1a3b5d" onElegir={(tipologia) => cambiar((e) => ({ ...e, tipologia }))} />
            <BarraTipologia tipo={tipo} doc={doc} />
            <div className="grid lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] gap-4 items-start">
              <Formulario tipo={tipo} cat={cat} valores={valores} derivados={derivados} onChange={editar} />
              <PanelResultado calculo={calculo} tipo={tipo.id} datos={datosCalculo} titulo={tipo.titulo} archivo={`memoria_ingrowind_${tipo.id}`}
                obra={estado.ident.Obra} encabezado={encabezadoObra(estado.ident)} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
