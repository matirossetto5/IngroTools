// Salidas desde el navegador: imprimir / guardar como PDF y descargar archivos.
const ESTILO = `body{font-family:'Segoe UI',Arial,sans-serif;font-size:13px;color:#222;margin:18mm 16mm}
@page{size:A4;margin:12mm} table{break-inside:avoid}`;

export const escaparHtml = (t: string): string => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));

const pagina = (titulo: string, cuerpo: string) =>
  `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${escaparHtml(titulo)}</title><style>${ESTILO}</style></head><body>${cuerpo}</body></html>`;

// La ventana se abre en el mismo clic (si no, el navegador la bloquea) y se completa cuando llega el contenido: los
// esquemas, por ejemplo, se dibujan recién al imprimir. `titulo` es el nombre que el navegador propone para el PDF.
export const imprimirMemoria = async (titulo: string, html: string | Promise<string>): Promise<void> => {
  const w = window.open('', '_blank');
  if (!w) { alert('El navegador bloqueó la ventana de impresión. Permití las ventanas emergentes para este sitio.'); return; }
  let cuerpo: string;
  if (typeof html === 'string') cuerpo = html;
  else {
    w.document.write('<p style="font-family:sans-serif;color:#555">Preparando la memoria…</p>');
    try { cuerpo = await html; } catch (e) { w.close(); alert(`No se pudo preparar la memoria: ${e instanceof Error ? e.message : String(e)}`); return; }
    if (w.closed) return;
  }
  w.document.open();
  w.document.write(pagina(titulo, cuerpo));
  w.document.close();
  w.focus();
  setTimeout(() => { if (!w.closed) w.print(); }, 300);
};

/** Nombre de archivo (sin extensión) con la obra al final. */
export const nombreArchivo = (archivo: string, obra: string): string =>
  (obra.trim() ? `${archivo}_${obra.trim().replace(/[^\p{L}\p{N}]+/gu, '_')}` : archivo);

export const descargarTexto = (nombre: string, contenido: string): void => {
  descargar(nombre, new Blob([contenido], { type: 'text/plain;charset=utf-8' }));
};

export const descargar = (nombre: string, blob: Blob): void => {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
