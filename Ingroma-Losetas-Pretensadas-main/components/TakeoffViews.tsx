import React from 'react';
import { ClipboardList } from 'lucide-react';
import { Takeoff, TakeoffItem } from '../utils/takeoff';
import { fmt } from '../utils/format';

const Rows = ({ items }: { items: TakeoffItem[] }) => (
  <>
    {items.map((it, i) => (
      <tr key={i} className="border-t border-slate-100">
        <td className="py-1.5 px-2">
          {it.item}
          {it.note && <div className="text-[11px] text-slate-400">{it.note}</div>}
        </td>
        <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{fmt(it.qty, it.decimals)}</td>
        <td className="py-1.5 px-2 whitespace-nowrap">{it.unit}</td>
      </tr>
    ))}
  </>
);

const Table = ({ takeoff }: { takeoff: Takeoff }) => (
  <table className="w-full text-sm border-collapse">
    <thead>
      <tr className="bg-slate-100 text-left">
        <th className="py-1 px-2">Por m² de entrepiso</th>
        <th className="py-1 px-2 text-right">Cantidad</th>
        <th className="py-1 px-2">Unidad</th>
      </tr>
    </thead>
    <tbody>
      <Rows items={takeoff.perM2} />
      {takeoff.perEdge.length > 0 && (
        <>
          <tr className="bg-slate-100 text-left"><th className="py-1 px-2" colSpan={3}>Por metro de borde de voladizo</th></tr>
          <Rows items={takeoff.perEdge} />
        </>
      )}
      <tr className="border-t-2 border-slate-300 font-bold">
        <td className="py-1.5 px-2">Total colocado en obra: hormigón y mortero / acero</td>
        <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap" colSpan={2}>
          {fmt(takeoff.concreteInSitu, 3)} m³/m² · {fmt(takeoff.steelInSitu, 2)} kg/m²
        </td>
      </tr>
    </tbody>
  </table>
);

const NOTE = 'Cantidades netas: sin desperdicios ni solapes de mallas. No incluye armadura negativa sobre apoyos, encadenados ni vigas.';

// Tarjeta del panel de resultados
export const TakeoffCard: React.FC<{ takeoff?: Takeoff }> = ({ takeoff }) => {
  if (!takeoff) return null;
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
      <div className="flex items-center gap-2 mb-4 border-b pb-2">
        <ClipboardList size={18} className="text-slate-600" />
        <h3 className="font-semibold text-slate-800">Cómputo de materiales por m²</h3>
      </div>
      <Table takeoff={takeoff} />
      <p className="text-[11px] text-slate-500 mt-2">{NOTE}</p>
    </div>
  );
};

// Sección de la memoria
export const TakeoffReportSection: React.FC<{ title: string; takeoff?: Takeoff }> = ({ title, takeoff }) => {
  if (!takeoff) return null;
  return (
    <section className="page-break-avoid">
      <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{title}</h3>
      <Table takeoff={takeoff} />
      <p className="text-xs text-slate-500 italic mt-2">* {NOTE}</p>
    </section>
  );
};
