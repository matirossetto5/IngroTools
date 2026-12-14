import React from 'react';
import { Casilla, Dos, Grupo, Numero, Seleccion, Texto } from '../ui';
import { PERSONALIZADO, type Catalogos, type DatosCanales } from '../types';

type P = { d: DatosCanales; onChange: (d: DatosCanales) => void; cat: Catalogos };

export const aviso = (cat: Catalogos, loc: string) => cat.localidades.find((l) => l.nombre === loc)?.estimada;

export const Canales: React.FC<P> = ({ d, onChange, cat }) => {
  const set = (p: Partial<DatosCanales>) => onChange({ ...d, ...p });
  const rect = (p: Partial<DatosCanales['rectangular']>) => set({ rectangular: { ...d.rectangular, ...p } });
  const trap = (p: Partial<DatosCanales['trapezoidal']>) => set({ trapezoidal: { ...d.trapezoidal, ...p } });
  const circ = (p: Partial<DatosCanales['circular']>) => set({ circular: { ...d.circular, ...p } });
  const ap = (p: Partial<DatosCanales['aporte']>) => set({ aporte: { ...d.aporte, ...p } });
  const personalizadoN = d.material === PERSONALIZADO;
  const loc = cat.localidades.find((l) => l.nombre === d.aporte.localidad);

  const elegirMaterial = (m: string) => {
    const n = cat.manning.find((x) => x.nombre === m)?.n;
    set({ material: m, n: n !== undefined ? String(n) : d.n });
  };
  const elegirLocalidad = (texto: string) => {
    const l = cat.localidades.find((x) => x.nombre === texto);
    ap({ localidad: texto, intensidad: l ? String(l.intensidad) : d.aporte.intensidad });
  };

  return (
    <div className="space-y-4">
      <Grupo titulo="Tipo de canal">
        <Seleccion etiqueta="Sección" valor={d.tipo} onChange={(v) => set({ tipo: v as DatosCanales['tipo'] })}
          opciones={[['rectangular', 'Rectangular'], ['trapezoidal', 'Trapezoidal'], ['circular', 'Circular']]} />
      </Grupo>

      <Grupo titulo="Geometría de la sección">
        {d.tipo === 'rectangular' && (
          <>
            <Numero etiqueta="Base b" unidad="m" valor={d.rectangular.base} onChange={(v) => rect({ base: v })} />
            <Casilla etiqueta="Misma altura en ambos lados" valor={d.rectangular.mismaAltura} onChange={(v) => rect({ mismaAltura: v })} />
            {d.rectangular.mismaAltura
              ? <Numero etiqueta="Altura de pared" unidad="m" valor={d.rectangular.altura} onChange={(v) => rect({ altura: v })} />
              : <Dos>
                  <Numero etiqueta="Altura pared izquierda" unidad="m" valor={d.rectangular.alturaIzq} onChange={(v) => rect({ alturaIzq: v })} />
                  <Numero etiqueta="Altura pared derecha" unidad="m" valor={d.rectangular.alturaDer} onChange={(v) => rect({ alturaDer: v })} />
                </Dos>}
            <Dos>
              <Numero etiqueta="Pestaña izquierda" unidad="m" valor={d.rectangular.pestanaIzq} onChange={(v) => rect({ pestanaIzq: v })} />
              <Numero etiqueta="Pestaña derecha" unidad="m" valor={d.rectangular.pestanaDer} onChange={(v) => rect({ pestanaDer: v })} />
            </Dos>
            <Numero etiqueta="Factor de capacidad" unidad="%" valor={d.rectangular.factorPct} onChange={(v) => rect({ factorPct: v })}
              ayuda="Hasta qué fracción de la altura llega el agua en diseño." />
          </>
        )}
        {d.tipo === 'trapezoidal' && (
          <>
            <Dos>
              <Numero etiqueta="Base b" unidad="m" valor={d.trapezoidal.base} onChange={(v) => trap({ base: v })} />
              <Numero etiqueta="Ancho superior T" unidad="m" valor={d.trapezoidal.anchoSuperior} onChange={(v) => trap({ anchoSuperior: v })} />
            </Dos>
            <Dos>
              <Numero etiqueta="Altura del canal" unidad="m" valor={d.trapezoidal.altura} onChange={(v) => trap({ altura: v })} />
              <Numero etiqueta="Factor de capacidad" unidad="%" valor={d.trapezoidal.factorPct} onChange={(v) => trap({ factorPct: v })} />
            </Dos>
          </>
        )}
        {d.tipo === 'circular' && (
          <>
            <Dos>
              <Numero etiqueta="Diámetro D" unidad="m" valor={d.circular.diametro} onChange={(v) => circ({ diametro: v })} />
              <Numero etiqueta="Grado de llenado y/D" valor={d.circular.llenado} onChange={(v) => circ({ llenado: v })} />
            </Dos>
            <Numero etiqueta="Factor de capacidad" unidad="%" valor={d.circular.factorPct} onChange={(v) => circ({ factorPct: v })}
              ayuda="Reduce el caudal por seguridad (100 % = sin reducción)." />
          </>
        )}
      </Grupo>

      <Grupo titulo="Hidráulica (Manning)">
        <Numero etiqueta="Pendiente S" unidad="m/m" valor={d.pendiente} onChange={(v) => set({ pendiente: v })} />
        <Seleccion etiqueta="Material" valor={d.material} onChange={elegirMaterial}
          opciones={[...cat.manning.map((m) => m.nombre), PERSONALIZADO]} />
        <Numero etiqueta="Coef. de Manning n" valor={d.n} soloLectura={!personalizadoN} onChange={(v) => set({ n: v })}
          ayuda={personalizadoN ? undefined : 'Tomado de la tabla del material; elegí «Personalizado» para editarlo.'} />
      </Grupo>

      <Grupo titulo="Aporte pluvial">
        <Seleccion etiqueta="Área de influencia" valor={d.aporte.modo} onChange={(v) => ap({ modo: v as 'directa' | 'faldon' })}
          opciones={[['directa', 'Área directa'], ['faldon', 'Medidas de faldón']]} />
        {d.aporte.modo === 'directa'
          ? <Numero etiqueta="Área A" unidad="m²" valor={d.aporte.area} onChange={(v) => ap({ area: v })} />
          : <Dos>
              <Numero etiqueta="Largo del faldón" unidad="m" valor={d.aporte.largo} onChange={(v) => ap({ largo: v })} />
              <Numero etiqueta="Ancho del faldón" unidad="m" valor={d.aporte.ancho} onChange={(v) => ap({ ancho: v })} />
            </Dos>}
        <Numero etiqueta="Cantidad de tramos (bajadas)" valor={d.aporte.nTramos} onChange={(v) => ap({ nTramos: v })} />
        <Texto etiqueta="Localidad (escribí para buscar)" valor={d.aporte.localidad} lista="localidades" onChange={elegirLocalidad} />
        <datalist id="localidades">{[...cat.localidades.map((l) => l.nombre), PERSONALIZADO].map((n) => <option key={n} value={n} />)}</datalist>
        {loc?.estimada && <p className="text-xs text-amber-700">Valor estimado por analogía regional: verificar contra la curva IDF local.</p>}
        <Numero etiqueta="Intensidad de diseño I" unidad="mm/h" valor={d.aporte.intensidad} soloLectura={!!loc} onChange={(v) => ap({ intensidad: v })}
          ayuda={loc ? 'Tomada de la localidad; escribí «Personalizado» para cargarla a mano.' : undefined} />
        <Numero etiqueta="Coef. de escurrimiento C" valor={d.aporte.coef} onChange={(v) => ap({ coef: v })} />
      </Grupo>
    </div>
  );
};
