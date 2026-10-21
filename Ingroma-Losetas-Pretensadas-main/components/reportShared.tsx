import React from 'react';
import { createPortal } from 'react-dom';

// Piezas comunes de las memorias de cálculo (losetas y steel deck): estilos de impresión y tarjetas de recomendaciones.

// La memoria se monta directo en <body>: la regla de impresión oculta todos los hijos de body salvo .print-overlay,
// y dentro de #root quedaba oculta junto con el resto de la aplicación (se imprimía una hoja en blanco).
export const ReportPortal = ({ children }: { children: React.ReactNode }) => createPortal(children, document.body);

export const PRINT_STYLES = `
        @media print {
          /* 1. Global Page Settings */
          @page { margin: 15mm; size: A4 portrait; }
          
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
          p, h1, h2, h3, h4, li { break-inside: avoid; }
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
