import type { Catalogos, Hipotesis, Resultado } from './types';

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

export const calcular = async (tipo: string, datos: Record<string, string>, hipotesis: Hipotesis[]): Promise<Resultado> =>
  JSON.parse(await python.llamar('calcular', [tipo, JSON.stringify({ datos, hipotesis })]));

// Al cambiar la cantidad de columnas de la base combinada, completa las columnas nuevas (como el escritorio).
export const ajustar = async (tipo: string, datos: Record<string, string>, nAnterior: string): Promise<Record<string, string>> =>
  JSON.parse(await python.llamar('ajustar', [tipo, JSON.stringify(datos), nAnterior]));

// SVG de una vista de esquemas (la primera vez el worker carga matplotlib). En la vista 3D se puede girar el modelo.
export const pedirEsquema = async (tipo: string, datos: Record<string, string>, hipotesis: Hipotesis[], vista: string,
  giro?: { elev: number; azim: number }): Promise<string> => {
  const r = JSON.parse(await python.llamar('esquema', [tipo, JSON.stringify({ datos, hipotesis }), vista, JSON.stringify(giro ?? {})]));
  if (!r.ok) throw new Error(r.error);
  return r.svg as string;
};
