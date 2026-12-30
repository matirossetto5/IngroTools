// La memoria en PDF y en Word: los arma el mismo motor de Python que en el escritorio (`web_api.exportar` de cada herramienta).
import React, { useState } from 'react';
import { descargar } from './memoriaArchivo';
import { python } from './python';
import { Boton } from './ui';

export type Formato = 'pdf' | 'docx';
export type Exportar = (formato: Formato) => Promise<Blob>;

const TIPOS: Record<Formato, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
};

/** Pide el archivo a Python. `pedido` es lo que necesita `web_api.exportar(formato, pedido)` de la herramienta. */
export const pedirArchivo = async (formato: Formato, pedido: unknown): Promise<Blob> => {
  const r = await python.json<{ ok: boolean; error?: string; base64: string }>('exportar', formato, JSON.stringify(pedido));
  if (!r.ok) throw new Error(r.error);
  return new Blob([Uint8Array.from(atob(r.base64), (c) => c.charCodeAt(0))], { type: TIPOS[formato] });
};

/** Dibuja una imagen (SVG o dirección) sobre blanco y la devuelve como PNG (`data:`), para insertarla en el PDF o el Word. */
export const aPng = async (origen: { svg: string } | { src: string }, ancho = 1500): Promise<string> => {
  const img = new Image();
  if ('svg' in origen) {
    const svg = new DOMParser().parseFromString(origen.svg, 'image/svg+xml').documentElement;
    svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    const caja = svg.getAttribute('viewBox')?.trim().split(/[\s,]+/).map(Number);
    // Sin medidas en píxeles algunos navegadores no saben qué tamaño darle.
    if (caja?.length === 4) { svg.setAttribute('width', String(caja[2])); svg.setAttribute('height', String(caja[3])); }
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(svg))}`;
  } else img.src = origen.src;
  await img.decode();
  const lienzo = document.createElement('canvas');
  lienzo.width = ancho;
  lienzo.height = Math.max(1, Math.round((ancho * img.naturalHeight) / img.naturalWidth));
  const ctx = lienzo.getContext('2d')!;
  ctx.fillStyle = 'white';
  ctx.fillRect(0, 0, lienzo.width, lienzo.height);
  ctx.drawImage(img, 0, 0, lienzo.width, lienzo.height);
  return lienzo.toDataURL('image/png');
};

const ETIQUETAS: [Formato, string][] = [['pdf', 'PDF'], ['docx', 'Word']];

/** «Descargar PDF» y «Descargar Word». `nombre` va sin extensión. */
export const BotonesExportar: React.FC<{ nombre: string; exportar: Exportar }> = ({ nombre, exportar }) => {
  const [armando, setArmando] = useState<Formato | null>(null);
  const [error, setError] = useState('');
  const pedir = async (formato: Formato) => {
    setArmando(formato);
    setError('');
    try { descargar(`${nombre}.${formato}`, await exportar(formato)); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    setArmando(null);
  };
  return (
    <>
      {ETIQUETAS.map(([formato, texto]) => (
        <Boton key={formato} variante="primario" disabled={armando !== null} onClick={() => void pedir(formato)}>
          {armando === formato ? `Preparando ${texto}…` : `Descargar ${texto}`}
        </Boton>
      ))}
      {armando && <p role="status" className="basis-full text-xs text-slate-500">La primera vez tarda un poco más: se baja el armador de documentos.</p>}
      {error && <p role="alert" className="basis-full text-xs text-red-700">No se pudo armar el archivo: {error}</p>}
    </>
  );
};
