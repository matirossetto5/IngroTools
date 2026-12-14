import type { Catalogos, Pestana, Resultado } from './types';

// Cliente del worker de Python (Pyodide): el cálculo es el mismo código que la aplicación de escritorio.
type Espera = { resolve: (v: string) => void; reject: (e: Error) => void };

class ClientePython {
  private worker: Worker | null = null;
  private esperas = new Map<number, Espera>();
  private siguiente = 1;
  private listoOk!: () => void;
  private listoMal!: (e: Error) => void;
  readonly listo = new Promise<void>((ok, mal) => { this.listoOk = ok; this.listoMal = mal; });

  iniciar(): void {
    if (this.worker) return;
    this.worker = new Worker(`${import.meta.env.BASE_URL}py-worker.js`);
    this.worker.onmessage = (ev) => {
      const d = ev.data;
      if (d.listo) return this.listoOk();
      if (d.falloArranque) return this.listoMal(new Error(`No se pudo iniciar Python: ${d.falloArranque}`));
      const espera = this.esperas.get(d.id);
      if (!espera) return;
      this.esperas.delete(d.id);
      if (d.error) espera.reject(new Error(d.error)); else espera.resolve(d.resultado);
    };
    this.worker.onerror = (e) => this.listoMal(new Error(e.message || 'Error del worker de Python'));
  }

  llamar(fn: string, args: string[]): Promise<string> {
    this.iniciar();
    return new Promise((resolve, reject) => {
      const id = this.siguiente++;
      this.esperas.set(id, { resolve, reject });
      this.worker!.postMessage({ id, fn, args });
    });
  }
}

export const python = new ClientePython();

export const cargarCatalogos = async (): Promise<Catalogos> => JSON.parse(await python.llamar('catalogos', []));

export const calcular = async (pestana: Pestana, datos: unknown): Promise<Resultado> =>
  JSON.parse(await python.llamar('calcular', [pestana, JSON.stringify(datos)]));

export const memoriaCompleta = async (datos: unknown): Promise<{ ok: boolean; error?: string; memoria_html?: string; memoria_txt?: string }> =>
  JSON.parse(await python.llamar('memoria', [JSON.stringify(datos)]));
