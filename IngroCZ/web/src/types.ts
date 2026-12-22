// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

export type Condicion = Record<string, string[]>;

type Base = { etiqueta: string; si?: Condicion; ayuda?: string };
export type Campo =
  | (Base & { tipo: 'num'; k: string; unidad?: string })
  | (Base & { tipo: 'combo'; k: string; opciones: [string, string][]; unidad?: string })
  | (Base & { tipo: 'check'; k: string })
  | (Base & { tipo: 'nota' });

export type Seccion = { titulo: string; abierta: boolean; campos: Campo[]; si?: Condicion };

// Una hipótesis de carga: tipo de acción, nombre y las componentes (Rx, Ry, Rz, Mx, My, Mz; en la base combinada con
// sufijo de columna: Rx_1, …). Todo son textos, como en el escritorio.
export type Hipotesis = Record<string, string>;

export type Tipologia = { id: string; titulo: string; secciones: Seccion[]; defectos: Record<string, string>; hipotesis: Hipotesis[] };

export type Catalogos = { tipologias: Tipologia[]; tipos_accion: string[] };

export type Verificacion = { nombre: string; articulo: string; plano: string; demanda: string; capacidad: string; ratio: number; verifica: boolean };
export type Tramo = {
  clave: string; titulo: string; verifica: boolean; ratio: number; gobernante: string; articulo: string; advertencias: string[];
  verificaciones: Verificacion[]; solicitaciones: { nombre: string; valor: string }[]; propiedades: { nombre: string; valor: string }[];
};

export type Plano = { q: number; q_por_luz: number[] | null; x: number[]; M: number[]; V: number[]; d: number[]; reacciones: number[] };
export type Marca = { comb: number | null; x: number | null };
export type Diagramas = {
  geo: { luz: number; n_apoyos: number; n_luces: number; n_tillas: number; lu: number; condicion: string; pendiente: number;
    lateral: boolean; x_tillas: number[]; solapes: [number, number][] };
  seccion: { tipo: string; armado: string; lineas: [number, number][][]; H: number; B: number; B2: number; D: number; t: number; R: number; separacion: number };
  combinaciones: { nombre: string; ultima: boolean; fuerte: Plano; debil: Plano | null }[];
  gobernante: number;
  flecha_adm_mm: { fuerte: number; debil: number };
  marcas: Record<string, { rangos: [number, number][] | null; M_pos: Marca; M_neg: Marca; V: Marca }>;
};

export type Resultado = { ok: boolean; error?: string; verifica?: boolean; tramos?: Tramo[]; informe_html?: string; informe_txt?: string; diagramas?: Diagramas };

export const CAMPOS_IDENT = ['Obra', 'Comitente', 'Ubicación', 'Profesional', 'Revisión'] as const;
export type Identificacion = Record<(typeof CAMPOS_IDENT)[number], string>;

export type Estado = {
  tipologia: string;
  ident: Identificacion;
  datos: Record<string, Record<string, string>>; // solo lo que difiere de los valores iniciales
  hipotesis: Record<string, Hipotesis[]>; // si falta, se usan las hipótesis iniciales
};

export const ESTADO_INICIAL: Estado = {
  tipologia: 'cubierta',
  ident: { Obra: '', Comitente: '', Ubicación: '', Profesional: '', Revisión: '' },
  datos: {},
  hipotesis: {},
};
