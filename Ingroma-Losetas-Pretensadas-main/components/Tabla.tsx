import React from 'react';

// Tabla de textos: la primera fila es el encabezado; las columnas con números van a la derecha.
const Tabla: React.FC<{ filas: string[][]; estilos?: string[] }> = ({ filas: [enc, ...filas], estilos }) => {
  const numerica = (i: number) => {
    const celdas = filas.map((f) => f[i]).filter((c) => c !== '' && c !== '—' && c !== 'sin precio');
    return i > 0 && celdas.length > 0 && celdas.every((c) => /^(\S{1,6} )?[−-]?\d[\d.,]*( |\/|$)/.test(c));
  };
  return (
    <table className="w-full text-sm border-collapse my-2">
      <thead>
        <tr className="bg-slate-100 text-left">
          {enc.map((c, i) => <th key={i} className={`py-1 px-2 ${numerica(i) ? 'text-right' : ''}`}>{c}</th>)}
        </tr>
      </thead>
      <tbody>
        {filas.map((f, k) => {
          const estilo = estilos?.[k + 1];
          return (
            <tr key={k} className={`border-t border-slate-200 ${estilo === 'destacado' ? 'font-bold bg-slate-50' : estilo === 'rubro' ? 'font-bold bg-slate-100' : ''}`}>
              {f.map((c, i) => <td key={i} className={`py-1 px-2 ${numerica(i) ? 'text-right whitespace-nowrap' : c.endsWith('VERIFICA') ? 'whitespace-nowrap' : ''}`}>{c}</td>)}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
};

export default Tabla;
