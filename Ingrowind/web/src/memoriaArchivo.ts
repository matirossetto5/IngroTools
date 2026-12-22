// Salidas de la memoria desde el navegador: imprimir / guardar como PDF y descargar texto.
const ESTILO = `body{font-family:'Segoe UI',Arial,sans-serif;font-size:13px;color:#222;margin:18mm 16mm}
@page{size:A4;margin:12mm} table{break-inside:avoid}`;

export const imprimirMemoria = (titulo: string, html: string): void => {
  const w = window.open('', '_blank');
  if (!w) { alert('El navegador bloqueó la ventana de impresión. Permití las ventanas emergentes para este sitio.'); return; }
  w.document.write(`<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${titulo.replace(/[<&]/g, '')}</title><style>${ESTILO}</style></head><body>${html}</body></html>`);
  w.document.close();
  w.focus();
  setTimeout(() => w.print(), 300);
};

// Igual que `imprimirMemoria`, pero el cuerpo llega después (p. ej. los esquemas que dibuja Python): la ventana se
// abre en el mismo clic, para que el navegador no la bloquee, y se completa al llegar el contenido.
export const imprimirMemoriaDiferida = async (titulo: string, html: Promise<string>): Promise<void> => {
  const w = window.open('', '_blank');
  if (!w) { alert('El navegador bloqueó la ventana de impresión. Permití las ventanas emergentes para este sitio.'); return; }
  w.document.write('<p style="font-family:sans-serif;color:#555">Preparando la memoria con los esquemas…</p>');
  const cuerpo = await html;
  w.document.open();
  w.document.write(`<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${titulo.replace(/[<&]/g, '')}</title><style>${ESTILO}</style></head><body>${cuerpo}</body></html>`);
  w.document.close();
  w.focus();
  setTimeout(() => w.print(), 300);
};

export const descargarTexto = (nombre: string, texto: string): void => {
  descargar(nombre, new Blob([texto], { type: 'text/plain;charset=utf-8' }));
};

export const descargar = (nombre: string, blob: Blob): void => {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
