import React from 'react';

// Índice fijo de la columna de resultados: salta a cada sección sin recorrer toda la página
export const SectionNav: React.FC<{ sections: { id: string; label: string }[] }> = ({ sections }) => (
  <nav className="sticky top-0 z-20 -mx-1 px-1 py-2 bg-slate-100/95 backdrop-blur-sm flex flex-wrap gap-1.5">
    {sections.map(s => (
      <button
        key={s.id}
        type="button"
        onClick={() => document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
        className="px-2.5 py-1 text-xs font-medium rounded-full border border-slate-200 bg-white text-slate-600 hover:text-blue-700 hover:border-blue-300"
      >
        {s.label}
      </button>
    ))}
  </nav>
);

// Destino de un enlace del índice (deja lugar para el encabezado y el índice fijos)
export const Anchor: React.FC<{ id: string; children: React.ReactNode }> = ({ id, children }) => (
  <div id={id} className="scroll-mt-14 space-y-6">{children}</div>
);
