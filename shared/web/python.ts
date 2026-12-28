// Cliente del worker de Python (Pyodide): el cálculo es el mismo código que la aplicación de escritorio.
import { useEffect, useState } from 'react';

type Espera = { resolve: (v: string) => void; reject: (e: Error) => void };

export class ClientePython {
  private worker: Worker | null = null;
  private esperas = new Map<number, Espera>();
  private siguiente = 1;
  private listoOk!: () => void;
  private listoMal!: (e: Error) => void;
  readonly listo = new Promise<void>((ok, mal) => { this.listoOk = ok; this.listoMal = mal; });

  constructor(private crear: () => Worker) {}

  iniciar(): void {
    if (this.worker) return;
    this.worker = this.crear();
    this.worker.onmessage = (ev) => {
      const d = ev.data;
      if (d.listo) return this.listoOk();
      if (d.falloArranque) return this.fallar(new Error(`No se pudo iniciar el motor de cálculo: ${d.falloArranque}`));
      const espera = this.esperas.get(d.id);
      if (!espera) return;
      this.esperas.delete(d.id);
      if (d.error) espera.reject(new Error(d.error)); else espera.resolve(d.resultado);
    };
    this.worker.onerror = (e) => this.fallar(new Error(e.message || 'Error del motor de cálculo'));
  }

  // Si el worker se cae, nadie va a contestar lo pendiente: se avisa en vez de quedar «Calculando…» para siempre.
  private fallar(e: Error): void {
    this.listoMal(e);
    this.esperas.forEach((x) => x.reject(e));
    this.esperas.clear();
  }

  llamar(fn: string, ...args: string[]): Promise<string> {
    this.iniciar();
    return new Promise((resolve, reject) => {
      const id = this.siguiente++;
      this.esperas.set(id, { resolve, reject });
      this.worker!.postMessage({ id, fn, args });
    });
  }

  async json<T>(fn: string, ...args: string[]): Promise<T> {
    return JSON.parse(await this.llamar(fn, ...args)) as T;
  }
}

export const python = new ClientePython(() => new Worker(`${import.meta.env.BASE_URL}py-worker.js`));

/** Arranca Python y trae los catálogos de la herramienta (`web_api.catalogos`). */
export const useCatalogos = <C,>(): { cat: C | null; error: string } => {
  const [cat, setCat] = useState<C | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    python.iniciar();
    python.listo.then(() => python.json<C>('catalogos')).then(setCat).catch((e) => setError(String(e?.message ?? e)));
  }, []);
  return { cat, error };
};
