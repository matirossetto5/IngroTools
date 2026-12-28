import React from 'react';
import { createPortal } from 'react-dom';
import type { ProjectInfo } from '../utils/projectFile';

// Piezas comunes de las memorias de cálculo (losetas y steel deck): estilos de impresión y tarjetas de recomendaciones.

// La memoria se monta directo en <body>: la regla de impresión oculta todos los hijos de body salvo .print-overlay,
// y dentro de #root quedaba oculta junto con el resto de la aplicación (se imprimía una hoja en blanco).
export const ReportPortal = ({ children }: { children: React.ReactNode }) => createPortal(children, document.body);

export const PRINT_STYLES = `
        @media print {
          /* 1. Global Page Settings */
          @page {
            margin: 15mm;
            size: A4 portrait;
            @bottom-right {
              content: "Página " counter(page) " de " counter(pages);
              font-size: 8pt;
              color: #64748b;
            }
          }

          /* Fondos y colores de los recuadros (VERIFICA, fórmulas) también en papel */
          * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }

          html, body {
            height: auto !important;
            overflow: visible !important;
            background: white !important;
          }

          /* 2. Hide all body children that are NOT the print overlay */
          body > *:not(.print-overlay) {
            display: none !important;
          }
          
          /* 3. Target our overlay wrapper to be the print root */
          .print-overlay {
            visibility: visible !important;
            position: absolute !important;
            left: 0 !important;
            top: 0 !important;
            width: 100% !important;
            height: auto !important;
            margin: 0 !important;
            padding: 0 !important;
            background: white !important;
            display: block !important;
            overflow: visible !important;
            z-index: 9999 !important;
            inset: 0 !important;
          }

          /* 4. Target the inner content card */
          .print-content {
            visibility: visible !important;
            position: relative !important;
            width: 100% !important;
            max-width: none !important;
            box-shadow: none !important;
            border: none !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: visible !important;
            height: auto !important;
          }
          
          /* 5. Ensure all children are visible */
          .print-content * {
            visibility: visible !important;
          }

          /* 6. Hide UI elements explicitly */
          .print-hidden {
            display: none !important;
          }
          
          /* 7. Page Break logic */
          .page-break-avoid { break-inside: avoid; page-break-inside: avoid; }
          .page-break-always { break-before: always; page-break-before: always; }
          
          /* Prevent cutting text in half */
          p, h1, h2, h3, h4, li, tr { break-inside: avoid; }

          /* Un título nunca queda solo al pie de la hoja, separado de su contenido */
          h1, h2, h3, h4 { break-after: avoid; page-break-after: avoid; }
          p, li { orphans: 3; widows: 3; }
        }
`;

export const RecommendationCard = ({ icon: Icon, title, children }: { icon: any, title: string, children?: React.ReactNode }) => (
    <div className="page-break-avoid border border-slate-200 rounded-lg p-4 bg-slate-50/50 mb-4 break-inside-avoid">
        <div className="flex items-center gap-3 mb-3 border-b border-slate-200 pb-2">
            <div className="bg-slate-800 text-white p-1.5 rounded-md">
                <Icon size={16} />
            </div>
            <h4 className="font-bold text-slate-900 text-sm uppercase tracking-wide">{title}</h4>
        </div>
        <div className="text-xs text-slate-700 leading-relaxed pl-1">
            {children}
        </div>
    </div>
);

// Encabezado con los datos del proyecto (solo los campos cargados)
export const ProjectBlock = ({ project }: { project?: ProjectInfo }) => {
    if (!project) return null;
    const rows: [string, string][] = ([
        ['Obra', project.obra], ['Comitente', project.comitente], ['Ubicación', project.ubicacion],
        ['Profesional', project.profesional], ['Matrícula', project.matricula],
        ['Revisión', project.revision],
    ] as [string, string][]).filter(([, v]) => v.trim() !== '');
    if (rows.length === 0) return null;
    return (
        <div className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm mb-4 page-break-avoid">
            {rows.map(([k, v]) => <p key={k}><span className="font-bold">{k}:</span> {v}</p>)}
        </div>
    );
};

// Cierre de la memoria con el espacio para la firma del profesional
export const SignatureBlock = ({ project }: { project?: ProjectInfo }) => (
    <section className="mt-16 page-break-avoid flex justify-end">
        <div className="w-72 text-center text-sm">
            <div className="border-t border-slate-800 pt-2">Firma y sello</div>
            {project?.profesional && <p className="font-bold">{project.profesional}</p>}
            {project?.matricula && <p>Mat. {project.matricula}</p>}
        </div>
    </section>
);
