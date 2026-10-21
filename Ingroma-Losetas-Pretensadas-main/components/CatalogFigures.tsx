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
import aSeccion from '../assets/alcor75/seccion.webp';
import aFijacionMetalica from '../assets/alcor75/fijacion-viga-metalica.webp';
import aFijacionHormigon from '../assets/alcor75/fijacion-viga-hormigon.webp';
import aSeccionEntrepiso from '../assets/alcor75/seccion-entrepiso.webp';
import aCosido from '../assets/alcor75/cosido.webp';
import aConectores from '../assets/alcor75/conectores-viga.webp';
import aApuntalamiento from '../assets/alcor75/apoyo-apuntalamiento.webp';
import aApuntalamientoBordes from '../assets/alcor75/apuntalamiento-bordes.webp';
import aArmaduraSuperior from '../assets/alcor75/armadura-superior.webp';
import aVoladizo from '../assets/alcor75/voladizo-transversal.webp';
import aPases from '../assets/alcor75/pases.webp';
import aGuia from '../assets/alcor75/guia-rapida.webp';

// Dibujos de los catálogos de los fabricantes, recortados de sus PDF sin modificar (solo se quitó el rótulo del plano).
export interface CatalogFigure {
  id: string;
  title: string;
  src: string;
  caption: string;
  report?: boolean; // va en la memoria (los demás quedan solo en el panel)
}

export interface FigureSet {
  title: string; // título de la tarjeta del panel
  source: string; // de dónde salen los dibujos
  figures: CatalogFigure[];
}

// Ficha técnica SHAP LHP rev. 0.7. Capa y voladizo solo si el caso los tiene.
export const shapFigureSet = (hasTopping: boolean, hasCantilever: boolean): FigureSet => ({
  title: 'Detalles constructivos de la ficha SHAP',
  source: 'Ficha técnica SHAP 30/60/120 «Losas huecas pretensadas», LHP rev. 0.7.',
  figures: [
    { id: 'apoyos-simples', title: 'Apoyos simples', src: apoyosSimples, report: true,
      caption: 'Losas simplemente apoyadas sobre encadenado: apoyo de 8 ± 1 cm (mínimo 7 cm), cabeza del encadenado encofrada.' },
    { id: 'apoyos-vinculacion', title: 'Apoyos con vinculación', src: apoyosVinculacion, report: true,
      caption: 'Vinculación entre losas (apoyo > 3,5 cm cada una, armadura en juntas), vinculación elástica a viga en muro (1 Ø10 por junta, malla doblada) y losas de techo en muro portante.' },
    { id: 'juntas', title: 'Juntas', src: juntas, report: true,
      caption: 'Junta longitudinal llena con mortero de cemento 1:3: transmite el esfuerzo entre losas contiguas por compatibilidad de deformaciones.' },
    ...(hasTopping ? [{ id: 'capa-compresion', title: 'Capa de compresión', src: capaCompresion, report: true,
      caption: 'Llenar las juntas 72 h antes, pintar con adherente tipo Sikalátex, colocar malla Q131 o Q188 y hormigonar 4 a 6 cm.' }] : []),
    ...(hasCantilever ? [{ id: 'voladizo', title: 'Voladizo', src: voladizo, report: true,
      caption: 'Sector con capa de compresión y armadura de refuerzo; 1 Ø4,2 c/30 cm en la junta (opcional), 1 barra Ø6 en el borde y apuntalamiento del extremo.' }] : []),
    { id: 'recortes', title: 'Recortes', src: recortes,
      caption: 'Recortes de hasta el 35 % del ancho de la losa, sin límite de longitud, verificando la flexión de ese sector.' },
    { id: 'soporte-recortes', title: 'Soporte de recortes', src: soporteRecortes,
      caption: 'Recortes mayores al 35 % del ancho: soporte con chapa 100×200×9,5, planchuelas y varillas roscadas Ø10 que trasladan la carga a las losas contiguas.' },
    { id: 'pase-instalaciones', title: 'Pase de instalaciones', src: paseInstalaciones,
      caption: 'Pases sanitarios (desagües a máx. 0,20 m del borde y > 0,30 m entre sí) y eléctricos por los alvéolos (múltiplo de 0,10 m).' },
    { id: 'cubierta', title: 'Cubierta', src: cubierta,
      caption: 'Detalle de cubierta: contrapiso de pendiente con aislación térmica, membrana asfáltica y sellador elástico en el encuentro con el muro.' },
  ],
});

// Detalles constructivos Alcor 75 (rev. 22) y guía rápida de instalación (2022 rev. 01). Conectores, puntales y
// voladizo solo si el caso los tiene.
export const alcorFigureSet = (o: { connectors: boolean; shored: boolean; cantilever: boolean }): FigureSet => ({
  title: 'Detalles constructivos Alcor 75',
  source: 'Detalles constructivos Placa Colaborante Alcor 75 (rev. 22) y Guía rápida de instalación (edición 2022 rev. 01).',
  figures: [
    { id: 'seccion', title: 'Sección de la placa', src: aSeccion, report: true,
      caption: 'Detalle 1. Nervio de 75 mm, paso de 286 mm entre crestas y avance útil de 850 mm; bordes con pestaña macho y hembra.' },
    { id: 'seccion-entrepiso', title: 'Sección del entrepiso', src: aSeccionEntrepiso, report: true,
      caption: 'Detalle 4. Malla de retracción sobre soportes, con 25 mm de recubrimiento mínimo; hormigón f\'c = 210 kg/cm² (H21) como mínimo.' },
    { id: 'fijacion-viga-metalica', title: 'Fijación a viga metálica', src: aFijacionMetalica, report: true,
      caption: 'Detalle 2. Fijar en cada valle con punto de soldadura, tornillo autorroscante o clavo de disparo.' },
    { id: 'fijacion-viga-hormigon', title: 'Fijación a viga de hormigón', src: aFijacionHormigon,
      caption: 'Detalle 23. Taco de fijación rápida o clavo de disparo: en vigas transversales uno por valle, en longitudinales uno cada 40 cm como máximo.' },
    { id: 'cosido', title: 'Cosido longitudinal', src: aCosido, report: true,
      caption: 'Detalle 5. Unión entre placas con tornillo autorroscante cada 30 cm como máximo.' },
    ...(o.connectors ? [{ id: 'conectores-viga', title: 'Conectores en viga transversal', src: aConectores, report: true,
      caption: 'Detalle 16. Un perno de corte Ø 3/4" por valle, solo en las vigas de apoyo (3 por metro), con 9.750 kg de resistencia al corte y al menos 38 mm sobre la cresta: condición de la Tabla N° 3 «con conectores».' }] : []),
    ...(o.shored ? [{ id: 'apoyo-apuntalamiento', title: 'Apuntalamiento temporal', src: aApuntalamiento, report: true,
      caption: 'Detalle 14. Apuntalamiento temporal al centro de la luz con tabla de 300 mm; pisada de 50 mm como mínimo de cada placa sobre el apoyo.' }] : []),
    { id: 'apuntalamiento-bordes', title: 'Apuntalamiento de bordes', src: aApuntalamientoBordes,
      caption: 'Detalle 15. Sin perfil de borde longitudinal, colocar una línea de apuntalamiento temporal antes de hormigonar y retirarla con el hormigón fraguado.' },
    { id: 'armadura-superior', title: 'Armadura superior', src: aArmaduraSuperior, report: true,
      caption: 'Detalle 25. Armadura negativa sobre los apoyos según cálculo; en voladizos la placa es solo encofrado perdido y la armadura superior se diseña como hormigón armado.' },
    ...(o.cantilever ? [{ id: 'voladizo-transversal', title: 'Borde en voladizo', src: aVoladizo, report: true,
      caption: 'Detalle 6. Borde transversal en voladizo con moldura frontera y rienda de fijación; consultar al fabricante el voladizo máximo sin apuntalar.' }] : []),
    { id: 'pases', title: 'Pases de losa', src: aPases,
      caption: 'Detalle 26. Pases no previstos: disco diamantado para el hormigón y disco de corte para la placa. Prohibido perforar con herramientas de impacto.' },
    { id: 'guia-rapida', title: 'Guía rápida de instalación', src: aGuia,
      caption: '1: fijar en cada valle; 2: hilo de referencia al eje de los apoyos ocultos; 3: cosido longitudinal; 4: no acumular el hormigón en el centro del tramo; 5: volcar sobre los apoyos y circular sobre tablones; 6: bombear a 30 cm de la placa como máximo.' },
  ],
});

// Tarjeta del panel de resultados: miniaturas y la figura elegida en grande
export const CatalogFiguresCard: React.FC<{ set: FigureSet }> = ({ set }) => {
  const [open, setOpen] = useState<CatalogFigure>();
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
      <div className="flex items-center gap-2 mb-4 border-b pb-2">
        <BookImage size={18} className="text-slate-600" />
        <h3 className="font-semibold text-slate-800">{set.title}</h3>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {set.figures.map(f => (
          <button key={f.id} onClick={() => setOpen(f)} className="text-left group">
            <div className="h-28 bg-white border border-slate-200 rounded flex items-center justify-center overflow-hidden group-hover:border-blue-400">
              <img src={f.src} alt={f.title} className="max-h-full max-w-full object-contain" />
            </div>
            <p className="text-xs font-medium text-slate-700 mt-1 group-hover:text-blue-700">{f.title}</p>
          </button>
        ))}
      </div>
      <p className="text-[11px] text-slate-500 mt-3">{set.source} Clic en un dibujo para verlo en grande.</p>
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

// Sección de la memoria: los detalles marcados para la memoria, con su leyenda
export const CatalogFiguresReport: React.FC<{ title: string; set: FigureSet }> = ({ title, set }) => (
  <section className="page-break-always mt-8">
    <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{title}</h3>
    <div className="grid grid-cols-2 gap-4">
      {set.figures.filter(f => f.report).map(f => (
        <figure key={f.id} className={`page-break-avoid ${f.id === 'capa-compresion' ? 'row-span-2' : ''}`}>
          <img src={f.src} alt={f.title} className="w-full h-auto border border-slate-200 rounded" />
          <figcaption className="text-[11px] text-slate-600 mt-1"><strong>{f.title}.</strong> {f.caption}</figcaption>
        </figure>
      ))}
    </div>
    <p className="text-xs text-slate-500 italic mt-2">* Dibujos de: {set.source}</p>
  </section>
);
