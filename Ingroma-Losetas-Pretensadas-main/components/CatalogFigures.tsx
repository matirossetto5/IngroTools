import React, { useState } from 'react';
import { BookImage, X } from 'lucide-react';
import apoyosSimples from '../assets/ficha-shap/apoyos-simples.webp';
import apoyosVinculacion from '../assets/ficha-shap/apoyos-vinculacion.webp';
import juntas from '../assets/ficha-shap/juntas.webp';
import capaCompresion from '../assets/ficha-shap/capa-compresion.webp';
import voladizo from '../assets/ficha-shap/voladizo.webp';
import recortes from '../assets/ficha-shap/recortes.webp';
import paseInstalaciones from '../assets/ficha-shap/pase-instalaciones.webp';
import soporteRecortes from '../assets/ficha-shap/soporte-recortes.webp';
import cubierta from '../assets/ficha-shap/cubierta.webp';

// Dibujos de la ficha técnica SHAP LHP rev. 0.7, recortados del PDF del fabricante sin modificar.
export interface CatalogFigure {
  id: string;
  title: string;
  src: string;
  caption: string;
  when?: 'topping' | 'cantilever'; // solo si el caso tiene capa o voladizo
}

export const SHAP_FIGURES: CatalogFigure[] = [
  { id: 'apoyos-simples', title: 'Apoyos simples', src: apoyosSimples,
    caption: 'Losas simplemente apoyadas sobre encadenado: apoyo de 8 ± 1 cm (mínimo 7 cm), cabeza del encadenado encofrada.' },
  { id: 'apoyos-vinculacion', title: 'Apoyos con vinculación', src: apoyosVinculacion,
    caption: 'Vinculación entre losas (apoyo > 3,5 cm cada una, armadura en juntas), vinculación elástica a viga en muro (1 Ø10 por junta, malla doblada) y losas de techo en muro portante.' },
  { id: 'juntas', title: 'Juntas', src: juntas,
    caption: 'Junta longitudinal llena con mortero de cemento 1:3: transmite el esfuerzo entre losas contiguas por compatibilidad de deformaciones.' },
  { id: 'capa-compresion', title: 'Capa de compresión', src: capaCompresion, when: 'topping',
    caption: 'Llenar las juntas 72 h antes, pintar con adherente tipo Sikalátex, colocar malla Q131 o Q188 y hormigonar 4 a 6 cm.' },
  { id: 'voladizo', title: 'Voladizo', src: voladizo, when: 'cantilever',
    caption: 'Sector con capa de compresión y armadura de refuerzo; 1 Ø4,2 c/30 cm en la junta (opcional), 1 barra Ø6 en el borde y apuntalamiento del extremo.' },
  { id: 'recortes', title: 'Recortes', src: recortes,
    caption: 'Recortes de hasta el 35 % del ancho de la losa, sin límite de longitud, verificando la flexión de ese sector.' },
  { id: 'soporte-recortes', title: 'Soporte de recortes', src: soporteRecortes,
    caption: 'Recortes mayores al 35 % del ancho: soporte con chapa 100×200×9,5, planchuelas y varillas roscadas Ø10 que trasladan la carga a las losas contiguas.' },
  { id: 'pase-instalaciones', title: 'Pase de instalaciones', src: paseInstalaciones,
    caption: 'Pases sanitarios (desagües a máx. 0,20 m del borde y > 0,30 m entre sí) y eléctricos por los alvéolos (múltiplo de 0,10 m).' },
  { id: 'cubierta', title: 'Cubierta', src: cubierta,
    caption: 'Detalle de cubierta: contrapiso de pendiente con aislación térmica, membrana asfáltica y sellador elástico en el encuentro con el muro.' },
];

const SOURCE = 'Ficha técnica SHAP 30/60/120 «Losas huecas pretensadas», LHP rev. 0.7.';

const relevant = (f: CatalogFigure, hasTopping: boolean, hasCantilever: boolean) =>
  f.when === undefined || (f.when === 'topping' ? hasTopping : hasCantilever);

// Tarjeta del panel de resultados: miniaturas y la figura elegida en grande
export const CatalogFiguresCard: React.FC<{ hasTopping: boolean; hasCantilever: boolean }> = ({ hasTopping, hasCantilever }) => {
  const figures = SHAP_FIGURES.filter(f => relevant(f, hasTopping, hasCantilever));
  const [open, setOpen] = useState<CatalogFigure>();
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
      <div className="flex items-center gap-2 mb-4 border-b pb-2">
        <BookImage size={18} className="text-slate-600" />
        <h3 className="font-semibold text-slate-800">Detalles constructivos de la ficha SHAP</h3>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {figures.map(f => (
          <button key={f.id} onClick={() => setOpen(f)} className="text-left group">
            <div className="h-28 bg-white border border-slate-200 rounded flex items-center justify-center overflow-hidden group-hover:border-blue-400">
              <img src={f.src} alt={f.title} className="max-h-full max-w-full object-contain" />
            </div>
            <p className="text-xs font-medium text-slate-700 mt-1 group-hover:text-blue-700">{f.title}</p>
          </button>
        ))}
      </div>
      <p className="text-[11px] text-slate-500 mt-3">{SOURCE} Clic en un dibujo para verlo en grande.</p>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm" onClick={() => setOpen(undefined)}>
          <div className="bg-white rounded-xl shadow-2xl max-w-5xl w-full max-h-[92vh] flex flex-col" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between p-3 border-b border-slate-200">
              <h4 className="font-bold text-slate-800">{open.title}</h4>
              <button onClick={() => setOpen(undefined)} className="p-1 hover:bg-slate-200 rounded-full"><X size={20} className="text-slate-500" /></button>
            </div>
            <div className="p-4 overflow-auto flex justify-center">
              <img src={open.src} alt={open.title} className="max-w-full h-auto" />
            </div>
            <p className="px-4 pb-4 text-sm text-slate-600">{open.caption}</p>
          </div>
        </div>
      )}
    </div>
  );
};

// Sección de la memoria: los detalles que aplican al caso, con su leyenda
export const CatalogFiguresReport: React.FC<{ title: string; hasTopping: boolean; hasCantilever: boolean }> = ({ title, hasTopping, hasCantilever }) => {
  // En la memoria: los de apoyo y junta, más capa y voladizo si corresponden (los de instalaciones quedan en la ficha)
  const ids = ['apoyos-simples', 'apoyos-vinculacion', 'juntas', 'capa-compresion', 'voladizo'];
  const figures = SHAP_FIGURES.filter(f => ids.includes(f.id) && relevant(f, hasTopping, hasCantilever));
  return (
    <section className="page-break-always mt-8">
      <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{title}</h3>
      <div className="grid grid-cols-2 gap-4">
        {figures.map(f => (
          <figure key={f.id} className={`page-break-avoid ${f.id === 'capa-compresion' ? 'row-span-2' : ''}`}>
            <img src={f.src} alt={f.title} className="w-full h-auto border border-slate-200 rounded" />
            <figcaption className="text-[11px] text-slate-600 mt-1"><strong>{f.title}.</strong> {f.caption}</figcaption>
          </figure>
        ))}
      </div>
      <p className="text-xs text-slate-500 italic mt-2">* Dibujos de la {SOURCE}</p>
    </section>
  );
};
