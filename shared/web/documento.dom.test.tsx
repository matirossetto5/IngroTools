// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Cabecera } from './Cabecera';
import { Dialogos } from './Dialogo';
import { useDocumento, type Definicion, type Documento } from './documento';

type E = { obra: string; largo: string; pestana: string };
const INICIAL: E = { obra: '', largo: '10', pestana: 'a' };
const DEF: Definicion<E> = {
  app: 'ingrohydra', clave: 'prueba', inicial: INICIAL, normalizar: (g) => { const { obra, largo, pestana } = { ...INICIAL, ...(g as object) }; return { pestana, largo, obra }; }, // otro orden que INICIAL
  obra: (e) => e.obra, contenido: ({ obra, largo }) => ({ obra, largo }),
};

let doc: Documento<E>;
let raiz: Root;
const App = () => { doc = useDocumento(DEF); return <><Cabecera nombre="Prueba" fondo="" doc={doc} /><Dialogos /></>; };
const montar = async () => {
  document.body.innerHTML = '<div id="r"></div>';
  raiz = createRoot(document.getElementById('r')!);
  await act(async () => raiz.render(<App />));
};
const boton = (texto: string) => [...document.querySelectorAll('button')].filter((b) => b.textContent === texto).at(-1)!;
const tocar = (texto: string) => act(async () => boton(texto).click());
const cambiar = (p: Partial<E>) => act(async () => doc.cambiar((e) => ({ ...e, ...p })));
const archivo = (contenido: object, nombre = 'a.json') => ({ name: nombre, text: async () => JSON.stringify(contenido) }) as File;
const cerrarPestana = () => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; };

beforeEach(async () => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  window.localStorage.clear();
  HTMLDialogElement.prototype.showModal ??= function abrir(this: HTMLDialogElement) { this.open = true; };
  URL.createObjectURL = vi.fn(() => 'blob:x'); URL.revokeObjectURL = vi.fn();
  HTMLAnchorElement.prototype.click = vi.fn();
  await montar();
});
afterEach(async () => { await act(async () => raiz.unmount()); });

describe('documento', () => {
  it('sabe si hay cambios sin guardar, y no cuenta la pestaña ni lo que se vuelve a dejar igual', async () => {
    expect(doc.hayCambios).toBe(false);
    await cambiar({ pestana: 'b' });
    expect(doc.hayCambios).toBe(false);
    await cambiar({ largo: '12' });
    expect(doc.hayCambios).toBe(true);
    expect(cerrarPestana()).toBe(true); // el navegador pregunta antes de cerrar
    await cambiar({ largo: '10' });
    expect(doc.hayCambios).toBe(false);
    expect(cerrarPestana()).toBe(false);
  });

  it('guardar baja el archivo con el nombre de la obra, y se acuerda al volver a entrar', async () => {
    await cambiar({ obra: 'Nave 1', largo: '12' });
    await tocar('Guardar');
    expect(doc.archivo).toBe('Nave_1.ingrohydra.json');
    expect(doc.hayCambios).toBe(false);
    await act(async () => raiz.unmount());
    await montar();
    expect(doc.estado.largo).toBe('12');
    expect(doc.archivo).toBe('Nave_1.ingrohydra.json');
    expect(doc.hayCambios).toBe(false);
  });

  it('abrir con cambios pregunta; Cancelar no toca nada y No guardar abre', async () => {
    await cambiar({ largo: '12' });
    const f = archivo({ app: 'ingrohydra', version: 1, largo: '33' }, 'otro.json');
    await act(async () => { void doc.abrir(f); });
    await tocar('Cancelar');
    expect(doc.estado.largo).toBe('12');
    await act(async () => { void doc.abrir(f); });
    await tocar('No guardar');
    expect(doc.estado.largo).toBe('33');
    expect(doc.archivo).toBe('otro.json');
    expect(doc.hayCambios).toBe(false);
    await act(async () => doc.deshacer!());
    expect(doc.estado.largo).toBe('12'); // lo reemplazado se recupera
  });

  it('un archivo de otra herramienta no reemplaza los datos', async () => {
    await cambiar({ largo: '12' });
    await act(async () => doc.abrir(archivo({ app: 'ingrowind', version: 1 })));
    expect(doc.estado.largo).toBe('12');
    expect(doc.aviso?.error).toBe(true);
    expect(doc.aviso?.texto).toContain('Ingrowind');
  });

  it('nuevo vuelve a los valores iniciales', async () => {
    await cambiar({ largo: '12' });
    await act(async () => { void doc.nuevo(); });
    await tocar('No guardar');
    expect(doc.estado).toEqual(INICIAL);
    expect(doc.hayCambios).toBe(false);
  });

  it('Ctrl+Z deshace y Ctrl+Y rehace', async () => {
    await cambiar({ largo: '12' });
    const tecla = (key: string) => act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key, ctrlKey: true, cancelable: true })));
    await tecla('z');
    expect(doc.estado.largo).toBe('10');
    await tecla('y');
    expect(doc.estado.largo).toBe('12');
  });
});
